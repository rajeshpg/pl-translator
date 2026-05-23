import pytest
import json
from unittest.mock import patch
from agent import generate_code, review_code, refine_code


def _make_stream_mock(lines: list[str]):
    """Mock for /api/generate streaming (used by review_code)."""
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


def _make_chat_stream_mock(chunks: list[tuple[str, bool]]):
    """Mock for /api/chat streaming (used by generate_code). Each tuple is (content, done)."""
    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            for content, done in chunks:
                yield json.dumps({"message": {"role": "assistant", "content": content}, "done": done})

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
    code_json = json.dumps({"code": "def fib(n):\n    pass"})
    mid = len(code_json) // 2
    chunks = [(code_json[:mid], False), (code_json[mid:], True)]
    with patch("httpx.AsyncClient.stream", _make_chat_stream_mock(chunks)):
        code = await generate_code("write fibonacci", "python", None, [])
    assert code == "def fib(n):\n    pass"


@pytest.mark.asyncio
async def test_generate_code_first_iteration_uses_simple_prompt():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield json.dumps({"message": {"role": "assistant", "content": '{"code": "pass"}'}, "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await generate_code("fibonacci in python", "python", None, [])

    assert captured, "mock did not capture the json payload — check patch target"
    user_message = captured["messages"][-1]["content"]
    assert "fibonacci in python" in user_message
    assert "previous" not in user_message.lower()


@pytest.mark.asyncio
async def test_generate_code_subsequent_iteration_includes_issues_and_previous_code():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            yield json.dumps({"message": {"role": "assistant", "content": '{"code": "def fib(): pass"}'}, "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await generate_code("fibonacci", "python", "def fib(): ...", ["missing return"])

    assert captured, "mock did not capture the json payload — check patch target"
    user_message = captured["messages"][-1]["content"]
    assert "missing return" in user_message
    assert "def fib(): ..." in user_message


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
async def test_refine_code_returns_refined_code():
    code_json = '{"code": "def greet(name: str) -> str: return f\'Hello, {name}!\'"}'
    chunks = [(code_json, True)]
    with patch("httpx.AsyncClient.stream", _make_chat_stream_mock(chunks)):
        code = await refine_code("def greet(name): return f'Hello, {name}!'", "add type hints", "python")
    assert "def greet" in code


@pytest.mark.asyncio
async def test_refine_code_sends_prompt_and_code_to_model():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self): pass
        async def aiter_lines(self):
            yield json.dumps({"message": {"role": "assistant", "content": '{"code": "refined"}'}, "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await refine_code("def foo(): pass", "add error handling", "python")

    user_message = captured["messages"][-1]["content"]
    assert "add error handling" in user_message
    assert "def foo(): pass" in user_message


@pytest.mark.asyncio
async def test_refine_code_uses_json_format():
    captured: dict = {}

    class _MockResponse:
        def raise_for_status(self): pass
        async def aiter_lines(self):
            yield json.dumps({"message": {"role": "assistant", "content": '{"code": "pass"}'}, "done": True})

    class _MockStreamCtx:
        async def __aenter__(self): return _MockResponse()
        async def __aexit__(self, *args): pass

    def _mock(*args, **kwargs):
        captured.update(kwargs.get("json", {}))
        return _MockStreamCtx()

    with patch("httpx.AsyncClient.stream", _mock):
        await refine_code("def foo(): pass", "simplify", "python")

    assert "format" in captured
    assert captured["format"]["properties"]["code"]["type"] == "string"


@pytest.mark.asyncio
async def test_refine_code_http_error_propagates():
    import httpx as _httpx

    class _FailCtx:
        async def __aenter__(self):
            raise _httpx.ConnectError("connection refused")
        async def __aexit__(self, *args): pass

    with patch("httpx.AsyncClient.stream", lambda *a, **k: _FailCtx()):
        with pytest.raises(_httpx.ConnectError):
            await refine_code("def foo(): pass", "fix it", "python")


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
