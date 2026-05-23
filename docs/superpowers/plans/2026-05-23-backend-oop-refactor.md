# Backend OOP Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Eliminate 5× duplicated HTTP boilerplate by extracting `OllamaClient`, lift the agentic loop out of the route handler into `GenerationService`, and centralize scattered config into one `Settings` dataclass.

**Architecture:** Three sequential tasks each building on the last — Config → OllamaClient → GenerationService. Each task is independently tested and committed. The existing test suite is updated alongside each change, not after.

**Tech Stack:** Python 3.12, FastAPI, httpx, pytest-asyncio, chromadb. Tests run from `backend/` as root (`cd backend && uv run pytest`).

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `backend/config.py` | **Create** | `Settings` dataclass + `load_settings()` |
| `backend/llm/__init__.py` | **Create** | package marker (empty) |
| `backend/llm/client.py` | **Create** | `OllamaClient` — owns all httpx interaction |
| `backend/services/__init__.py` | **Create** | package marker (empty) |
| `backend/services/generation.py` | **Create** | `GenerationService` — generate/review/retry loop |
| `backend/agent.py` | **Modify** | functions accept `OllamaClient` as first arg; remove duplicated constants |
| `backend/main.py` | **Modify** | route handlers only; wire services from config; no httpx imports |
| `backend/tests/test_config.py` | **Create** | Settings defaults + env-var overrides |
| `backend/tests/test_ollama_client.py` | **Create** | OllamaClient methods |
| `backend/tests/test_generation_service.py` | **Create** | agent loop behaviour |
| `backend/tests/test_agent.py` | **Modify** | replace httpx patches with `MockOllamaClient` |
| `backend/tests/test_main.py` | **Modify** | patch at service/client level |

---

## Task 1: Centralize Config

**Files:**
- Create: `backend/config.py`
- Create: `backend/tests/test_config.py`
- Modify: `backend/main.py` (lines 12–15 and 26–27 — remove env-var reads and duplicate constants)
- `backend/cache.py` — no change needed (caller updated in main.py)

- [x] **Step 1: Write failing tests for Settings**

Create `backend/tests/test_config.py`:

```python
import pytest
from config import Settings, load_settings


def test_load_settings_uses_defaults():
    s = load_settings()
    assert s.ollama_url == "http://localhost:11434"
    assert s.model == "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"
    assert s.timeout == 120.0
    assert s.max_agent_iterations == 3
    assert s.cache_backend == "memory"
    assert s.cache_dir == ".cache/chromadb"
    assert s.cors_origin == "http://localhost:5173"


def test_load_settings_reads_env_vars(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://remote:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "60.0")
    monkeypatch.setenv("MAX_AGENT_ITERATIONS", "5")
    monkeypatch.setenv("CACHE_BACKEND", "disk")
    monkeypatch.setenv("CACHE_DIR", "/tmp/cache")
    monkeypatch.setenv("CORS_ORIGIN", "http://myapp:3000")
    s = load_settings()
    assert s.ollama_url == "http://remote:11434"
    assert s.model == "llama3"
    assert s.timeout == 60.0
    assert s.max_agent_iterations == 5
    assert s.cache_backend == "disk"
    assert s.cache_dir == "/tmp/cache"
    assert s.cors_origin == "http://myapp:3000"


def test_settings_is_immutable():
    s = load_settings()
    with pytest.raises((AttributeError, TypeError)):
        s.ollama_url = "something else"
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_config.py -v
```

Expected: `ModuleNotFoundError: No module named 'config'`

- [x] **Step 3: Create `backend/config.py`**

```python
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    model: str
    timeout: float
    max_agent_iterations: int
    cache_backend: str
    cache_dir: str
    cors_origin: str


def load_settings() -> Settings:
    return Settings(
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
        model=os.getenv("OLLAMA_MODEL", "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"),
        timeout=float(os.getenv("OLLAMA_TIMEOUT", "120.0")),
        max_agent_iterations=int(os.getenv("MAX_AGENT_ITERATIONS", "3")),
        cache_backend=os.getenv("CACHE_BACKEND", "memory"),
        cache_dir=os.getenv("CACHE_DIR", ".cache/chromadb"),
        cors_origin=os.getenv("CORS_ORIGIN", "http://localhost:5173"),
    )
```

- [x] **Step 4: Run tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_config.py -v
```

Expected: 3 PASSED

- [x] **Step 5: Update `backend/main.py` to use Settings**

Replace the top of `main.py` (imports + module-level setup) so it reads:

```python
import json
import sys
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import httpx

from agent import generate_code, review_code, refine_code
from cache import TranslationCache
from config import load_settings

_settings = load_settings()

_cache = TranslationCache(
    persist=_settings.cache_backend == "disk",
    path=_settings.cache_dir,
)

OLLAMA_URL = _settings.ollama_url
MODEL = _settings.model

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[_settings.cors_origin],
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)
```

Remove the old standalone lines:
- `OLLAMA_URL = "http://localhost:11434"` (line 26)
- `MODEL = "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"` (line 27)
- `_cache = TranslationCache(persist=os.getenv(...), path=os.getenv(...))` (lines 12–15)
- `import os` and `import httpx` — keep `httpx`, remove `os`

Note: `OLLAMA_URL` and `MODEL` local aliases are kept temporarily so nothing else breaks. They'll be removed in Task 2.

- [x] **Step 6: Run full test suite to verify nothing regressed**

```bash
cd backend && uv run pytest -v
```

Expected: all existing tests PASS

- [x] **Step 7: Commit**

```bash
cd backend && git add config.py tests/test_config.py main.py
git commit -m "feat(backend): centralize config into Settings dataclass"
```

---

## Task 2: Extract OllamaClient

**Files:**
- Create: `backend/llm/__init__.py` (empty)
- Create: `backend/llm/client.py`
- Create: `backend/tests/test_ollama_client.py`
- Modify: `backend/agent.py` — functions take `OllamaClient` as first arg; remove `OLLAMA_URL`, `MODEL`
- Modify: `backend/tests/test_agent.py` — replace httpx patches with `MockOllamaClient`
- Modify: `backend/main.py` — instantiate `OllamaClient`; use it in `/generate` and `/translate`

- [x] **Step 1: Write failing tests for OllamaClient**

Create `backend/tests/test_ollama_client.py`:

```python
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
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_ollama_client.py -v
```

Expected: `ModuleNotFoundError: No module named 'llm'`

- [x] **Step 3: Create `backend/llm/__init__.py` and `backend/llm/client.py`**

`backend/llm/__init__.py` — empty file.

`backend/llm/client.py`:

```python
import json
from typing import AsyncIterator

import httpx

from config import Settings


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self._url = settings.ollama_url
        self._model = settings.model
        self._timeout = settings.timeout

    async def generate_stream(self, prompt: str, system: str) -> AsyncIterator[dict]:
        """Yield raw /api/generate chunks for SSE forwarding."""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST",
                f"{self._url}/api/generate",
                json={"model": self._model, "prompt": prompt, "system": system, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue

    async def chat(self, messages: list[dict], json_schema: dict | None = None) -> str:
        """Stream /api/chat and return fully assembled content string."""
        payload: dict = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0},
        }
        if json_schema is not None:
            payload["format"] = json_schema

        full = ""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream("POST", f"{self._url}/api/chat", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    full += chunk.get("message", {}).get("content", "")
                    if chunk.get("done"):
                        break
        return full

    async def complete(self, prompt: str, system: str) -> str:
        """Stream /api/generate and return fully assembled response string."""
        full = ""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST",
                f"{self._url}/api/generate",
                json={"model": self._model, "prompt": prompt, "system": system, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    full += chunk.get("response", "")
                    if chunk.get("done"):
                        break
        return full
```

- [x] **Step 4: Run OllamaClient tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_ollama_client.py -v
```

Expected: 6 PASSED

- [x] **Step 5: Refactor `backend/agent.py` — inject OllamaClient, remove duplicate constants**

Replace the entire `backend/agent.py` with:

```python
import json
import re

from llm.client import OllamaClient


def _strip_fences(code: str) -> str:
    stripped = code.strip()
    stripped = re.sub(r"^```[^\n]*\n?", "", stripped)
    stripped = re.sub(r"\n?```\s*$", "", stripped)
    return stripped.strip()


_GENERATOR_SYSTEM = (
    "You are an expert programmer. "
    "Return a JSON object with a single key 'code' whose value is the raw source code string. "
    "The code value must be plain source code — no markdown fences, no backticks, no language tags. "
    "Write clean, idiomatic {source_lang} code."
)

_REVIEWER_SYSTEM = (
    "You are a code reviewer. Analyze the provided {source_lang} code for bugs, "
    "syntax errors, incomplete logic, and style issues. "
    "Respond with ONLY valid JSON — no prose, no markdown fences: "
    '{{"ok": true}} or {{"ok": false, "issues": ["issue 1", "issue 2"]}}'
)

_REFINER_SYSTEM = (
    "You are an expert programmer. "
    "Apply the requested changes to the provided code. "
    "Return a JSON object with a single key 'code' whose value is the modified source code string. "
    "The code value must be plain source code — no markdown fences, no backticks, no language tags."
)

_JSON_CODE_SCHEMA = {
    "type": "object",
    "properties": {"code": {"type": "string"}},
    "required": ["code"],
}


async def generate_code(
    llm: OllamaClient,
    prompt: str,
    source_lang: str,
    previous_code: str | None,
    issues: list[str],
) -> str:
    system = _GENERATOR_SYSTEM.format(source_lang=source_lang)
    if previous_code is not None and issues:
        issues_text = "\n".join(f"- {issue}" for issue in issues)
        user_prompt = (
            f"Write {source_lang} code for the following: {prompt}\n\n"
            f"Your previous attempt had these issues:\n{issues_text}\n\n"
            f"Previous attempt:\n{previous_code}\n\n"
            "Fix the issues and output only the corrected code."
        )
    else:
        user_prompt = f"Write {source_lang} code for the following: {prompt}"

    raw = await llm.chat(
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_prompt},
        ],
        json_schema=_JSON_CODE_SCHEMA,
    )
    try:
        return json.loads(raw)["code"]
    except (json.JSONDecodeError, KeyError):
        return _strip_fences(raw)


async def refine_code(llm: OllamaClient, code: str, prompt: str, source_lang: str) -> str:
    user_prompt = f"Refine this {source_lang} code: {prompt}\n\n{code}"
    raw = await llm.chat(
        messages=[
            {"role": "system", "content": _REFINER_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        json_schema=_JSON_CODE_SCHEMA,
    )
    try:
        return json.loads(raw)["code"]
    except (json.JSONDecodeError, KeyError):
        return _strip_fences(raw)


async def review_code(llm: OllamaClient, code: str, source_lang: str) -> dict:
    system = _REVIEWER_SYSTEM.format(source_lang=source_lang)
    try:
        raw = await llm.complete(prompt=code, system=system)
    except Exception:
        return {"ok": True, "issues": []}

    try:
        result = json.loads(raw)
        if result.get("ok"):
            return {"ok": True, "issues": []}
        return {"ok": False, "issues": result.get("issues", [])}
    except (json.JSONDecodeError, KeyError):
        return {"ok": False, "issues": ["reviewer parse error"]}
```

- [x] **Step 6: Replace `backend/tests/test_agent.py` to use MockOllamaClient**

Replace the entire file:

```python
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
async def test_generate_code_subsequent_iteration_includes_issues_and_previous_code():
    llm = MockOllamaClient(chat_response=json.dumps({"code": "def fib(): pass"}))
    await generate_code(llm, "fibonacci", "python", "def fib(): ...", ["missing return"])
    user_message = llm.last_chat_messages[-1]["content"]
    assert "missing return" in user_message
    assert "def fib(): ..." in user_message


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
```

- [x] **Step 7: Run agent tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_agent.py -v
```

Expected: all PASSED

- [x] **Step 8: Update `backend/main.py` to use OllamaClient**

The final `main.py` after this step (full file):

```python
import json
import sys

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import refine_code
from cache import TranslationCache
from config import load_settings
from llm.client import OllamaClient

_settings = load_settings()
_cache = TranslationCache(persist=_settings.cache_backend == "disk", path=_settings.cache_dir)
_llm = OllamaClient(_settings)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[_settings.cors_origin],
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = (
    "You are an expert code translator. "
    "Output ONLY the translated code with no explanation, no markdown fences, no commentary. "
    "Preserve the logic, idioms, and best practices of the target language."
)

GENERATE_SYSTEM_PROMPT = (
    "You are an expert programmer. "
    "Output ONLY the code with no explanation, no markdown fences, no commentary. "
    "Write clean, idiomatic code in the target language."
)


class TranslateRequest(BaseModel):
    source_lang: str = Field(min_length=1)
    target_lang: str = Field(min_length=1)
    code: str


class GenerateRequest(BaseModel):
    prompt: str
    source_lang: str = Field(min_length=1)


class RefineRequest(BaseModel):
    code: str
    prompt: str
    source_lang: str = Field(min_length=1)


def _log_metrics(chunk: dict, source_lang: str, target_lang: str) -> None:
    ns = 1e9
    total_ms = chunk.get("total_duration", 0) / 1e6
    load_ms = chunk.get("load_duration", 0) / 1e6
    prompt_tokens = chunk.get("prompt_eval_count", 0)
    prompt_ms = chunk.get("prompt_eval_duration", 0) / 1e6
    eval_tokens = chunk.get("eval_count", 0)
    eval_ns = chunk.get("eval_duration", 0)
    tokens_per_sec = eval_tokens / (eval_ns / ns) if eval_ns else 0
    print(
        f"ollama_metrics source={source_lang} target={target_lang} total_ms={total_ms:.0f} "
        f"load_ms={load_ms:.0f} prompt_tokens={prompt_tokens} prompt_ms={prompt_ms:.0f} "
        f"gen_tokens={eval_tokens} tokens_per_sec={tokens_per_sec:.1f}",
        file=sys.stderr,
        flush=True,
    )


@app.post("/generate")
async def generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    prompt = f"Write {request.source_lang} code for the following: {request.prompt}"

    async def _stream():
        try:
            async for chunk in _llm.generate_stream(prompt, GENERATE_SYSTEM_PROMPT):
                yield f"data: {json.dumps(chunk)}\n\n"
                if chunk.get("done"):
                    _log_metrics(chunk, request.source_lang, "generate")
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    from agent import generate_code, review_code

    async def _stream():
        code = ""
        issues: list[str] = []
        for n in range(1, _settings.max_agent_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(_llm, request.prompt, request.source_lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"
                if n == _settings.max_agent_iterations:
                    yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"
                continue

            result = await review_code(_llm, code, request.source_lang)
            issues = result.get("issues", [])
            yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"

            if result["ok"]:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n})}\n\n"
                return

            if n == _settings.max_agent_iterations:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/refine")
async def refine(request: RefineRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        try:
            code = await refine_code(_llm, request.code, request.prompt, request.source_lang)
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
            return
        yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': 1})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    if request.source_lang == request.target_lang:
        async def _same():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(_same(), media_type="text/event-stream")

    hit = _cache.get(request.source_lang, request.target_lang, request.code)
    if hit:
        async def _cached():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(_cached(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def _stream():
        full_response: list[str] = []
        try:
            async for chunk in _llm.generate_stream(prompt, SYSTEM_PROMPT):
                yield f"data: {json.dumps(chunk)}\n\n"
                if chunk.get("response"):
                    full_response.append(chunk["response"])
                if chunk.get("done"):
                    _log_metrics(chunk, request.source_lang, request.target_lang)
                    result = "".join(full_response)
                    if result:
                        _cache.set(request.source_lang, request.target_lang, request.code, result)
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
```

- [x] **Step 9: Update `backend/tests/test_main.py` — patch at OllamaClient level**

Replace the entire file:

```python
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
    import main as main_module

    with patch("agent.generate_code", AsyncMock(return_value="def fib(): pass")):
        with patch("agent.review_code", AsyncMock(return_value={"ok": True, "issues": []})):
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

    with patch("agent.generate_code", gen_mock):
        with patch("agent.review_code", rev_mock):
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

    with patch("agent.generate_code", gen_mock):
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
    with patch("agent.generate_code", AsyncMock(side_effect=httpx.ConnectError("refused"))):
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
```

- [x] **Step 10: Run full test suite**

```bash
cd backend && uv run pytest -v
```

Expected: all PASSED. No httpx patches on the internals remain in `test_agent.py`.

- [x] **Step 11: Commit**

```bash
cd backend && git add llm/__init__.py llm/client.py agent.py tests/test_ollama_client.py tests/test_agent.py tests/test_main.py main.py
git commit -m "feat(backend): extract OllamaClient — eliminate 5x duplicated HTTP boilerplate"
```

---

## Task 3: Extract GenerationService

**Files:**
- Create: `backend/services/__init__.py` (empty)
- Create: `backend/services/generation.py`
- Create: `backend/tests/test_generation_service.py`
- Modify: `backend/main.py` — `/agent/generate` delegates to `GenerationService`

- [x] **Step 1: Write failing tests for GenerationService**

Create `backend/tests/test_generation_service.py`:

```python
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
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_generation_service.py -v
```

Expected: `ModuleNotFoundError: No module named 'services'`

- [x] **Step 3: Create `backend/services/__init__.py` and `backend/services/generation.py`**

`backend/services/__init__.py` — empty file.

`backend/services/generation.py`:

```python
from typing import AsyncIterator

import httpx

from agent import generate_code, review_code
from config import Settings


class GenerationService:
    def __init__(self, llm, settings: Settings) -> None:
        self._llm = llm
        self._max_iterations = settings.max_agent_iterations

    async def generate(self, prompt: str, lang: str) -> AsyncIterator[dict]:
        code = ""
        issues: list[str] = []

        for n in range(1, self._max_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(self._llm, prompt, lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield {"event": "error", "error": str(exc)}
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield {"event": "iteration", "n": n, "code": code, "issues": issues}
                if n == self._max_iterations:
                    yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
                continue

            result = await review_code(self._llm, code, lang)
            issues = result.get("issues", [])
            yield {"event": "iteration", "n": n, "code": code, "issues": issues}

            if result["ok"]:
                yield {"event": "done", "code": code, "iterations": n}
                return

            if n == self._max_iterations:
                yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
```

- [x] **Step 4: Run GenerationService tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_generation_service.py -v
```

Expected: 5 PASSED

- [x] **Step 5: Wire GenerationService into `backend/main.py`**

Add the import and instance near the top (after `_llm = OllamaClient(_settings)`):

```python
from services.generation import GenerationService
_generation_service = GenerationService(_llm, _settings)
```

Replace the `/agent/generate` handler with:

```python
@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        async for event in _generation_service.generate(request.prompt, request.source_lang):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
```

Remove the `from agent import generate_code, review_code` local import that was inside the old `/agent/generate` handler, and remove the `httpx` import from `main.py` top-level if it's no longer used there. After this change, `main.py` imports are:

```python
import json
import sys
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import refine_code
from cache import TranslationCache
from config import load_settings
from llm.client import OllamaClient
from services.generation import GenerationService
```

- [x] **Step 6: Update `backend/tests/test_main.py` — patch agent/generate at GenerationService level**

The agent/generate tests currently patch `agent.generate_code` and `agent.review_code`. They continue to work correctly because `GenerationService` calls those same functions. No change needed — run the suite to confirm.

```bash
cd backend && uv run pytest -v
```

Expected: all PASSED

- [x] **Step 7: Commit**

```bash
cd backend && git add services/__init__.py services/generation.py tests/test_generation_service.py main.py
git commit -m "feat(backend): extract GenerationService — move agent loop out of route handler"
```

---

## Final State Verification

After all three tasks, run the full suite one more time:

```bash
cd backend && uv run pytest -v --tb=short
```

Expected output summary:
- `tests/test_config.py` — 3 passed
- `tests/test_ollama_client.py` — 6 passed
- `tests/test_agent.py` — 14 passed (no httpx patches)
- `tests/test_generation_service.py` — 5 passed
- `tests/test_main.py` — 14 passed
- `tests/test_cache.py` — unchanged, still passing

Verify the file structure:

```
backend/
  config.py                          ← new
  llm/__init__.py                    ← new
  llm/client.py                      ← new
  services/__init__.py               ← new
  services/generation.py             ← new
  agent.py                           ← modified (OllamaClient injected)
  main.py                            ← modified (routes only, no raw httpx)
  cache.py                           ← unchanged
```

`main.py` should contain **zero** `httpx.AsyncClient` constructions after the refactor. Verify:

```bash
grep -n "httpx.AsyncClient" backend/main.py
```

Expected: no output.
