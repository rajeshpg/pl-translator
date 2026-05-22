import pytest
import json
from unittest.mock import patch
from agent import generate_code, review_code


def _make_stream_mock(lines: list[str]):
    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            for line in lines:
                yield line

    class _MockStreamCtx:
        async def __aenter__(self):
            return _MockResponse()
        async def __aexit__(self, *args):
            pass

    def _mock(*args, **kwargs):
        return _MockStreamCtx()

    return _mock


@pytest.mark.asyncio
async def test_generate_code_returns_accumulated_response():
    lines = [
        json.dumps({"response": "def fib(n):", "done": False}),
        json.dumps({"response": "\n    pass", "done": True}),
    ]
    with patch("httpx.AsyncClient.stream", _make_stream_mock(lines)):
        code = await generate_code("write fibonacci", "python", None, [])
    assert code == "def fib(n):\n    pass"


@pytest.mark.asyncio
async def test_generate_code_first_iteration_uses_simple_prompt():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield json.dumps({"response": "pass", "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await generate_code("fibonacci in python", "python", None, [])

    assert captured, "mock did not capture the json payload — check patch target"
    assert "fibonacci in python" in captured["prompt"]
    assert "previous" not in captured["prompt"].lower()


@pytest.mark.asyncio
async def test_generate_code_subsequent_iteration_includes_issues_and_previous_code():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield json.dumps({"response": "def fib(): pass", "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await generate_code("fibonacci", "python", "def fib(): ...", ["missing return"])

    assert captured, "mock did not capture the json payload — check patch target"
    assert "missing return" in captured["prompt"]
    assert "def fib(): ..." in captured["prompt"]


@pytest.mark.asyncio
async def test_review_code_returns_ok_true():
    lines = [json.dumps({"response": '{"ok": true}', "done": True})]
    with patch("httpx.AsyncClient.stream", _make_stream_mock(lines)):
        result = await review_code("def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_review_code_returns_ok_false_with_issues():
    payload = '{"ok": false, "issues": ["missing return statement"]}'
    lines = [json.dumps({"response": payload, "done": True})]
    with patch("httpx.AsyncClient.stream", _make_stream_mock(lines)):
        result = await review_code("def fib(): pass", "python")
    assert result["ok"] is False
    assert "missing return statement" in result["issues"]


@pytest.mark.asyncio
async def test_review_code_malformed_json_returns_parse_error():
    lines = [json.dumps({"response": "not valid json at all", "done": True})]
    with patch("httpx.AsyncClient.stream", _make_stream_mock(lines)):
        result = await review_code("def fib(): pass", "python")
    assert result["ok"] is False
    assert "reviewer parse error" in result["issues"]


@pytest.mark.asyncio
async def test_review_code_chunked_response_is_joined_before_parsing():
    lines = [
        json.dumps({"response": '{"ok":', "done": False}),
        json.dumps({"response": ' true}', "done": True}),
    ]
    with patch("httpx.AsyncClient.stream", _make_stream_mock(lines)):
        result = await review_code("def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_review_code_ollama_unavailable_returns_ok_true():
    import httpx as _httpx

    class _FailCtx:
        async def __aenter__(self):
            raise _httpx.ConnectError("connection refused")
        async def __aexit__(self, *args):
            pass

    with patch("httpx.AsyncClient.stream", lambda *a, **k: _FailCtx()):
        result = await review_code("def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_generate_code_http_error_propagates():
    import httpx as _httpx

    class _FailCtx:
        async def __aenter__(self):
            raise _httpx.ConnectError("connection refused")
        async def __aexit__(self, *args):
            pass

    with patch("httpx.AsyncClient.stream", lambda *a, **k: _FailCtx()):
        with pytest.raises(_httpx.ConnectError):
            await generate_code("fibonacci", "python", None, [])


@pytest.mark.asyncio
async def test_review_code_http_status_error_returns_ok_true():
    import httpx as _httpx

    class _ErrorResponse:
        def raise_for_status(self):
            raise _httpx.HTTPStatusError(
                "500 Internal Server Error",
                request=_httpx.Request("POST", "http://localhost:11434/api/generate"),
                response=_httpx.Response(500),
            )
        async def aiter_lines(self):
            return
            yield

    class _MockStreamCtx:
        async def __aenter__(self): return _ErrorResponse()
        async def __aexit__(self, *args): pass

    with patch("httpx.AsyncClient.stream", lambda *a, **k: _MockStreamCtx()):
        result = await review_code("def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}
