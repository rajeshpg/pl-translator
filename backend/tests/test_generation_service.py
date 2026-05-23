import pytest
import httpx
from services.generation import GenerationService
from config import Settings

_SETTINGS = Settings(
    ollama_url="http://localhost:11434",
    model="test-model",
    timeout=10.0,
    max_agent_iterations=3,
    cache_backend="memory",
    cache_dir=".cache/chromadb",
    cors_origin="http://localhost:5173",
)


class _MockLlm:
    def __init__(self, chat_response: str = '{"code": "def fib(): pass"}', complete_response: str = '{"ok": true}'):
        self.chat_response = chat_response
        self.complete_response = complete_response
        self.chat_call_count = 0

    async def chat(self, messages, json_schema=None):
        self.chat_call_count += 1
        return self.chat_response

    async def complete(self, prompt, system):
        return self.complete_response


async def _collect(gen) -> list[dict]:
    return [event async for event in gen]


@pytest.mark.asyncio
async def test_generate_emits_iteration_then_done_on_first_ok():
    llm = _MockLlm(
        chat_response='{"code": "def fib(): pass"}',
        complete_response='{"ok": true}',
    )
    service = GenerationService(llm, _SETTINGS)
    events = await _collect(service.generate("fibonacci", "python"))

    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert len(iterations) == 1
    assert iterations[0] == {"event": "iteration", "n": 1, "code": "def fib(): pass", "issues": []}
    assert len(done) == 1
    assert done[0]["code"] == "def fib(): pass"
    assert done[0]["iterations"] == 1
    assert "warnings" not in done[0]


@pytest.mark.asyncio
async def test_generate_retries_max_iterations_on_failed_review():
    llm = _MockLlm(
        chat_response='{"code": "def fib(): pass"}',
        complete_response='{"ok": false, "issues": ["missing return"]}',
    )
    service = GenerationService(llm, _SETTINGS)
    events = await _collect(service.generate("fibonacci", "python"))

    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert llm.chat_call_count == 3
    assert len(iterations) == 3
    assert all(e["issues"] == ["missing return"] for e in iterations)
    assert len(done) == 1
    assert done[0]["iterations"] == 3
    assert done[0].get("warnings") == ["max iterations reached"]


@pytest.mark.asyncio
async def test_generate_empty_code_retries_and_warns():
    llm = _MockLlm(chat_response='{"code": "   "}')
    service = GenerationService(llm, _SETTINGS)
    events = await _collect(service.generate("fibonacci", "python"))

    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert llm.chat_call_count == 3
    assert len(iterations) == 3
    assert all(e["issues"] == ["generated empty output"] for e in iterations)
    assert done[0].get("warnings") == ["max iterations reached"]


@pytest.mark.asyncio
async def test_generate_yields_error_event_on_http_failure():
    class _FailLlm:
        async def chat(self, messages, json_schema=None):
            raise httpx.ConnectError("refused")
        async def complete(self, prompt, system):
            return '{"ok": true}'

    service = GenerationService(_FailLlm(), _SETTINGS)
    events = await _collect(service.generate("fibonacci", "python"))

    error_events = [e for e in events if e.get("event") == "error"]
    assert len(error_events) == 1
    assert "refused" in error_events[0]["error"]


@pytest.mark.asyncio
async def test_generate_respects_max_iterations_setting():
    two_iter_settings = Settings(
        ollama_url="http://localhost:11434",
        model="test-model",
        timeout=10.0,
        max_agent_iterations=2,
        cache_backend="memory",
        cache_dir=".cache/chromadb",
        cors_origin="http://localhost:5173",
    )
    llm = _MockLlm(complete_response='{"ok": false, "issues": ["error"]}')
    service = GenerationService(llm, two_iter_settings)
    events = await _collect(service.generate("fibonacci", "python"))

    iterations = [e for e in events if e.get("event") == "iteration"]
    assert llm.chat_call_count == 2
    assert len(iterations) == 2
