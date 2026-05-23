import json
import pytest
import httpx
from unittest.mock import patch
from llm.client import OllamaClient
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


def _stream_ctx(lines: list[str]):
    class _Resp:
        def raise_for_status(self): pass
        async def aiter_lines(self):
            for line in lines:
                yield line

    class _Ctx:
        async def __aenter__(self): return _Resp()
        async def __aexit__(self, *a): pass

    return lambda *a, **k: _Ctx()


@pytest.mark.asyncio
async def test_complete_assembles_response_chunks():
    lines = [
        json.dumps({"response": '{"ok":', "done": False}),
        json.dumps({"response": ' true}', "done": True}),
    ]
    client = OllamaClient(_SETTINGS)
    with patch("httpx.AsyncClient.stream", _stream_ctx(lines)):
        result = await client.complete("some code", "you are a reviewer")
    assert result == '{"ok": true}'


@pytest.mark.asyncio
async def test_chat_assembles_message_chunks():
    content = json.dumps({"code": "def fib(): pass"})
    mid = len(content) // 2
    lines = [
        json.dumps({"message": {"content": content[:mid]}, "done": False}),
        json.dumps({"message": {"content": content[mid:]}, "done": True}),
    ]
    client = OllamaClient(_SETTINGS)
    with patch("httpx.AsyncClient.stream", _stream_ctx(lines)):
        result = await client.chat(messages=[{"role": "user", "content": "write fibonacci"}])
    assert result == content


@pytest.mark.asyncio
async def test_chat_sends_json_schema_when_provided():
    captured: dict = {}

    class _Resp:
        def raise_for_status(self): pass
        async def aiter_lines(self):
            yield json.dumps({"message": {"content": '{"code":"pass"}'}, "done": True})

    class _Ctx:
        async def __aenter__(self): return _Resp()
        async def __aexit__(self, *a): pass

    def _mock(*a, **kw):
        captured.update(kw.get("json", {}))
        return _Ctx()

    schema = {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}
    client = OllamaClient(_SETTINGS)
    with patch("httpx.AsyncClient.stream", _mock):
        await client.chat(messages=[{"role": "user", "content": "test"}], json_schema=schema)
    assert captured.get("format") == schema


@pytest.mark.asyncio
async def test_generate_stream_yields_parsed_dicts():
    lines = [
        json.dumps({"response": "def", "done": False}),
        json.dumps({"response": " fib():", "done": False}),
        json.dumps({"response": "", "done": True, "eval_count": 10}),
    ]
    client = OllamaClient(_SETTINGS)
    chunks = []
    with patch("httpx.AsyncClient.stream", _stream_ctx(lines)):
        async for chunk in client.generate_stream("translate this", "you are a translator"):
            chunks.append(chunk)
    assert len(chunks) == 3
    assert chunks[0]["response"] == "def"
    assert chunks[2]["done"] is True


@pytest.mark.asyncio
async def test_complete_raises_on_connect_error():
    class _Fail:
        async def __aenter__(self): raise httpx.ConnectError("refused")
        async def __aexit__(self, *a): pass

    client = OllamaClient(_SETTINGS)
    with patch("httpx.AsyncClient.stream", lambda *a, **k: _Fail()):
        with pytest.raises(httpx.ConnectError):
            await client.complete("code", "system")


@pytest.mark.asyncio
async def test_chat_raises_on_connect_error():
    class _Fail:
        async def __aenter__(self): raise httpx.ConnectError("refused")
        async def __aexit__(self, *a): pass

    client = OllamaClient(_SETTINGS)
    with patch("httpx.AsyncClient.stream", lambda *a, **k: _Fail()):
        with pytest.raises(httpx.ConnectError):
            await client.chat([{"role": "user", "content": "test"}])
