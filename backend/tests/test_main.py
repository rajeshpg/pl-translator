import json
import pytest
import httpx
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch


@pytest.fixture
def app():
    from main import app
    return app


# --- /translate ---

@pytest.mark.asyncio
async def test_translate_empty_code_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={
            "source_lang": "python", "target_lang": "javascript", "code": ""
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_translate_missing_fields_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={"source_lang": "python"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_translate_same_language_streams_source(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={
            "source_lang": "python", "target_lang": "python", "code": "x = 1"
        })
    assert response.status_code == 200
    assert "x = 1" in response.text


@pytest.mark.asyncio
async def test_translate_ollama_unavailable_streams_error(app):
    import main as main_module

    async def _fail_stream(*a, **k):
        raise httpx.ConnectError("connection refused")
        yield  # pragma: no cover

    with patch.object(main_module._llm, "generate_stream", _fail_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/translate", json={
                "source_lang": "python", "target_lang": "javascript", "code": "x = 1"
            })
    assert response.status_code == 200
    assert "error" in response.text.lower() or "unavailable" in response.text.lower()


# --- /generate ---

@pytest.mark.asyncio
async def test_generate_empty_prompt_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/generate", json={"prompt": "", "source_lang": "java"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_generate_missing_source_lang_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/generate", json={"prompt": "fibonacci"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_generate_ollama_unavailable_streams_error(app):
    import main as main_module

    async def _fail_stream(*a, **k):
        raise httpx.ConnectError("connection refused")
        yield  # pragma: no cover

    with patch.object(main_module._llm, "generate_stream", _fail_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/generate", json={
                "prompt": "fibonacci", "source_lang": "java"
            })
    assert response.status_code == 200
    assert "error" in response.text.lower()


# --- /agent/generate ---

@pytest.mark.asyncio
async def test_agent_generate_empty_prompt_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/agent/generate", json={"prompt": "   ", "source_lang": "python"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_agent_generate_missing_source_lang_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/agent/generate", json={"prompt": "fibonacci"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_agent_generate_streams_iteration_and_done_on_first_ok(app):
    with patch("services.generation.generate_code", AsyncMock(return_value="def fib(): pass")):
        with patch("services.generation.review_code", AsyncMock(return_value={"ok": True, "issues": []})):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/agent/generate", json={
                    "prompt": "fibonacci", "source_lang": "python"
                })

    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert len(iterations) == 1
    assert iterations[0] == {"event": "iteration", "n": 1, "code": "def fib(): pass", "issues": []}
    assert len(done) == 1
    assert done[0]["code"] == "def fib(): pass"
    assert done[0]["iterations"] == 1
    assert "warnings" not in done[0]


@pytest.mark.asyncio
async def test_agent_generate_retries_and_emits_warnings_after_three_failures(app):
    gen_mock = AsyncMock(return_value="def fib(): pass")
    rev_mock = AsyncMock(return_value={"ok": False, "issues": ["missing return"]})

    with patch("services.generation.generate_code", gen_mock):
        with patch("services.generation.review_code", rev_mock):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/agent/generate", json={
                    "prompt": "fibonacci", "source_lang": "python"
                })

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert gen_mock.call_count == 3
    assert len(iterations) == 3
    assert all(e["issues"] == ["missing return"] for e in iterations)
    assert len(done) == 1
    assert done[0]["iterations"] == 3
    assert done[0].get("warnings") == ["max iterations reached"]


@pytest.mark.asyncio
async def test_agent_generate_empty_code_retries_and_emits_warnings(app):
    gen_mock = AsyncMock(return_value="   ")

    with patch("services.generation.generate_code", gen_mock):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/agent/generate", json={
                "prompt": "fibonacci", "source_lang": "python"
            })

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    iterations = [e for e in events if e.get("event") == "iteration"]
    done = [e for e in events if e.get("event") == "done"]

    assert gen_mock.call_count == 3
    assert all(e["issues"] == ["generated empty output"] for e in iterations)
    assert done[0].get("warnings") == ["max iterations reached"]


@pytest.mark.asyncio
async def test_agent_generate_streams_error_when_generator_raises(app):
    with patch("services.generation.generate_code", AsyncMock(side_effect=httpx.ConnectError("refused"))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/agent/generate", json={
                "prompt": "fibonacci", "source_lang": "python"
            })

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    error_events = [e for e in events if e.get("event") == "error"]
    assert len(error_events) == 1
    assert "refused" in error_events[0]["error"]


# --- /refine ---

@pytest.mark.asyncio
async def test_refine_empty_code_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/refine", json={
            "code": "", "prompt": "add type hints", "source_lang": "python"
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_refine_empty_prompt_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/refine", json={
            "code": "def foo(): pass", "prompt": "   ", "source_lang": "python"
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_refine_streams_done_event(app):
    with patch("main.refine_code", AsyncMock(return_value="def foo() -> None: pass")):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/refine", json={
                "code": "def foo(): pass", "prompt": "add return type", "source_lang": "python"
            })

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    done = [e for e in events if e.get("event") == "done"]
    assert len(done) == 1
    assert done[0]["code"] == "def foo() -> None: pass"
    assert done[0]["iterations"] == 1
    assert len([e for e in events if e.get("event") == "iteration"]) == 0
