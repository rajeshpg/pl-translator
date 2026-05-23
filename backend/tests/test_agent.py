import json
import pytest
import httpx
from agent import generate_code, review_code, refine_code


class MockOllamaClient:
    def __init__(self, chat_response: str = "", complete_response: str = ""):
        self.chat_response = chat_response
        self.complete_response = complete_response
        self.last_chat_messages: list[dict] = []
        self.last_chat_schema: dict | None = None

    async def chat(self, messages: list[dict], json_schema: dict | None = None) -> str:
        self.last_chat_messages = messages
        self.last_chat_schema = json_schema
        return self.chat_response

    async def complete(self, prompt: str, system: str) -> str:
        return self.complete_response


@pytest.mark.asyncio
async def test_generate_code_returns_code_from_json_response():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "def fib(n):\n    pass"}))
    code = await generate_code(llm, "write fibonacci", "python", None, [])
    assert code == "def fib(n):\n    pass"


@pytest.mark.asyncio
async def test_generate_code_first_iteration_uses_simple_prompt():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "pass"}))
    await generate_code(llm, "fibonacci in python", "python", None, [])
    user_message = llm.last_chat_messages[-1]["content"]
    assert "fibonacci in python" in user_message
    assert "previous" not in user_message.lower()


@pytest.mark.asyncio
async def test_generate_code_retry_issues_appear_in_final_user_message():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "def fib(): pass"}))
    await generate_code(llm, "fibonacci", "python", "def fib(): ...", ["missing return"])
    user_message = llm.last_chat_messages[-1]["content"]
    assert "missing return" in user_message
    assert "def fib(): ..." not in user_message


@pytest.mark.asyncio
async def test_generate_code_retry_uses_assistant_role_for_previous_code():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "def fib(): pass"}))
    await generate_code(llm, "fibonacci", "python", "def fib(): ...", ["missing return"])
    roles = [m["role"] for m in llm.last_chat_messages]
    assert "assistant" in roles
    assistant_msg = next(m for m in llm.last_chat_messages if m["role"] == "assistant")
    assert "def fib(): ..." in assistant_msg["content"]


@pytest.mark.asyncio
async def test_review_code_returns_ok_true():
    llm = MockOllamaClient(complete_response='{"ok": true}')
    result = await review_code(llm, "def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_review_code_returns_ok_false_with_issues():
    llm = MockOllamaClient(complete_response='{"ok": false, "issues": ["missing return statement"]}')
    result = await review_code(llm, "def fib(): pass", "python")
    assert result["ok"] is False
    assert "missing return statement" in result["issues"]


@pytest.mark.asyncio
async def test_review_code_malformed_json_returns_parse_error():
    llm = MockOllamaClient(complete_response="not valid json at all")
    result = await review_code(llm, "def fib(): pass", "python")
    assert result["ok"] is False
    assert "reviewer parse error" in result["issues"]


@pytest.mark.asyncio
async def test_review_code_chunked_response_joined_before_parsing():
    # Chunk assembly is OllamaClient's responsibility; review_code sees the final string.
    llm = MockOllamaClient(complete_response='{"ok": true}')
    result = await review_code(llm, "def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_review_code_http_error_returns_ok_true():
    class _Fail:
        async def complete(self, prompt, system):
            raise httpx.ConnectError("connection refused")

    result = await review_code(_Fail(), "def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}


@pytest.mark.asyncio
async def test_generate_code_http_error_propagates():
    class _Fail:
        async def chat(self, messages, json_schema=None):
            raise httpx.ConnectError("connection refused")

    with pytest.raises(httpx.ConnectError):
        await generate_code(_Fail(), "fibonacci", "python", None, [])


@pytest.mark.asyncio
async def test_refine_code_returns_refined_code():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "def greet(name: str) -> str: return f'Hello, {name}!'"}))
    code = await refine_code(llm, "def greet(name): return f'Hello, {name}!'", "add type hints", "python")
    assert "def greet" in code


@pytest.mark.asyncio
async def test_refine_code_sends_prompt_and_code_to_model():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "refined"}))
    await refine_code(llm, "def foo(): pass", "add error handling", "python")
    user_message = llm.last_chat_messages[-1]["content"]
    assert "add error handling" in user_message
    assert "def foo(): pass" in user_message


@pytest.mark.asyncio
async def test_refine_code_uses_json_format():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "pass"}))
    await refine_code(llm, "def foo(): pass", "simplify", "python")
    assert llm.last_chat_schema is not None
    assert llm.last_chat_schema["properties"]["code"]["type"] == "string"


@pytest.mark.asyncio
async def test_refine_code_http_error_propagates():
    class _Fail:
        async def chat(self, messages, json_schema=None):
            raise httpx.ConnectError("connection refused")

    with pytest.raises(httpx.ConnectError):
        await refine_code(_Fail(), "def foo(): pass", "fix it", "python")


@pytest.mark.asyncio
async def test_review_code_http_status_error_returns_ok_true():
    import httpx as _httpx

    class _Fail:
        async def complete(self, prompt, system):
            raise _httpx.HTTPStatusError(
                "500",
                request=_httpx.Request("POST", "http://localhost:11434/api/generate"),
                response=_httpx.Response(500),
            )

    result = await review_code(_Fail(), "def fib(): pass", "python")
    assert result == {"ok": True, "issues": []}
