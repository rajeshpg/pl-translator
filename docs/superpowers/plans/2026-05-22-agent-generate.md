# Agent-Based Code Generation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Replace the single-pass `/generate` endpoint with an agentic loop at `/agent/generate` that runs Generator + Reviewer roles (same model, distinct prompts) for up to 3 iterations, streaming SSE progress events to the frontend.

**Architecture:** A new `backend/agent.py` module provides two async functions — `generate_code` and `review_code` — that call Ollama non-streamingly (accumulating chunks). The `/agent/generate` endpoint in `main.py` orchestrates the loop and streams `iteration`/`done`/`error` SSE events. The frontend `useGeneration` hook parses the new event format and tracks `iterationCount`; `PromptBar` shows a progress label below the input.

**Tech Stack:** Python 3.12 / FastAPI / httpx (backend), React 19 / TypeScript / Vitest (frontend), Ollama Qwen2.5-Coder-14B (LLM)

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `backend/agent.py` | Create | `generate_code`, `review_code` — no FastAPI dependency |
| `backend/tests/test_agent.py` | Create | Unit tests for `generate_code` and `review_code` with mocked httpx |
| `backend/main.py` | Modify | Add `from agent import generate_code, review_code`; add `POST /agent/generate` endpoint |
| `backend/tests/test_main.py` | Modify | Add tests for `/agent/generate` |
| `frontend/src/hooks/useGeneration.ts` | Modify | Add `iterationCount`, `issues` state; parse new SSE events; change URL to `/api/agent/generate` |
| `frontend/src/hooks/useGeneration.test.ts` | Modify | Replace old `data.response` test; add iteration/done/error event tests |
| `frontend/src/components/PromptBar.tsx` | Modify | Accept `iterationCount: number` prop; render progress label div |
| `frontend/src/components/PromptBar.test.tsx` | Modify | Add `iterationCount` to `defaultProps`; add progress label tests |
| `frontend/src/App.tsx` | Modify | Destructure `iterationCount` from `useGeneration`; pass to `PromptBar` |

---

### Task 1: `generate_code` in `backend/agent.py`

**Files:**
- Create: `backend/agent.py`
- Create: `backend/tests/test_agent.py`

- [x] **Step 1: Write the failing test**

Create `backend/tests/test_agent.py`:

```python
import pytest
import json
from unittest.mock import patch
from agent import generate_code


def _make_stream_mock(lines: list[str]):
    class _MockResponse:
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

    assert "fibonacci in python" in captured["prompt"]
    assert "previous" not in captured["prompt"].lower()


@pytest.mark.asyncio
async def test_generate_code_subsequent_iteration_includes_issues_and_previous_code():
    captured: dict = {}

    class _MockResponse:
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

    assert "missing return" in captured["prompt"]
    assert "def fib(): ..." in captured["prompt"]
```

- [x] **Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/test_agent.py -v
```

Expected: `ModuleNotFoundError: No module named 'agent'`

- [x] **Step 3: Create `backend/agent.py` with `generate_code`**

```python
import json
import httpx

OLLAMA_URL = "http://localhost:11434"
MODEL = "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"

_GENERATOR_SYSTEM = (
    "You are an expert programmer. Output ONLY the code with no explanation, "
    "no markdown fences, no commentary. Write clean, idiomatic {source_lang} code."
)

_REVIEWER_SYSTEM = (
    "You are a code reviewer. Analyze the provided {source_lang} code for bugs, "
    "syntax errors, incomplete logic, and style issues. "
    "Respond with ONLY valid JSON — no prose, no markdown fences: "
    '{{"ok": true}} or {{"ok": false, "issues": ["issue 1", "issue 2"]}}'
)


async def generate_code(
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

    full_code = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/generate",
            json={"model": MODEL, "prompt": user_prompt, "system": system, "stream": True},
        ) as response:
            async for line in response.aiter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                full_code += chunk.get("response", "")
                if chunk.get("done"):
                    break
    return full_code
```

- [x] **Step 4: Run tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_agent.py::test_generate_code_returns_accumulated_response tests/test_agent.py::test_generate_code_first_iteration_uses_simple_prompt tests/test_agent.py::test_generate_code_subsequent_iteration_includes_issues_and_previous_code -v
```

Expected: 3 PASSED

---

### Task 2: `review_code` in `backend/agent.py`

**Files:**
- Modify: `backend/agent.py`
- Modify: `backend/tests/test_agent.py`

- [x] **Step 1: Write the failing tests**

Append to `backend/tests/test_agent.py`:

```python
from agent import generate_code, review_code  # update import at top of file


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
```

- [x] **Step 2: Run to verify new tests fail**

```bash
cd backend && uv run pytest tests/test_agent.py -v
```

Expected: The 3 `review_code` tests fail with `ImportError` or `AttributeError` (function not defined yet).

- [x] **Step 3: Add `review_code` to `backend/agent.py`**

Append after `generate_code`:

```python
async def review_code(
    code: str,
    source_lang: str,
) -> dict:
    system = _REVIEWER_SYSTEM.format(source_lang=source_lang)
    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{OLLAMA_URL}/api/generate",
                json={"model": MODEL, "prompt": code, "system": system, "stream": True},
            ) as response:
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    full_response += chunk.get("response", "")
                    if chunk.get("done"):
                        break
    except httpx.HTTPError:
        return {"ok": True, "issues": []}

    try:
        result = json.loads(full_response)
        if result.get("ok"):
            return {"ok": True, "issues": []}
        return {"ok": False, "issues": result.get("issues", [])}
    except (json.JSONDecodeError, KeyError):
        return {"ok": False, "issues": ["reviewer parse error"]}
```

- [x] **Step 4: Run all agent tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_agent.py -v
```

Expected: 8 PASSED

- [x] **Step 5: Commit**

```bash
git add backend/agent.py backend/tests/test_agent.py
git commit -m "feat: add generate_code and review_code agent functions"
```

---

### Task 3: `POST /agent/generate` endpoint in `backend/main.py`

**Files:**
- Modify: `backend/main.py`
- Modify: `backend/tests/test_main.py`

- [x] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py`:

```python
from unittest.mock import AsyncMock


@pytest.mark.asyncio
async def test_agent_generate_empty_prompt_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/agent/generate", json={
            "prompt": "   ",
            "source_lang": "python",
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_agent_generate_missing_source_lang_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/agent/generate", json={"prompt": "fibonacci"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_agent_generate_streams_iteration_and_done_on_first_ok(app):
    with patch("main.generate_code", AsyncMock(return_value="def fib(): pass")):
        with patch("main.review_code", AsyncMock(return_value={"ok": True, "issues": []})):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/agent/generate", json={
                    "prompt": "fibonacci",
                    "source_lang": "python",
                })

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    iteration_events = [e for e in events if e.get("event") == "iteration"]
    done_events = [e for e in events if e.get("event") == "done"]

    assert len(iteration_events) == 1
    assert iteration_events[0] == {"event": "iteration", "n": 1, "code": "def fib(): pass", "issues": []}
    assert len(done_events) == 1
    assert done_events[0]["code"] == "def fib(): pass"
    assert done_events[0]["iterations"] == 1
    assert "warnings" not in done_events[0]


@pytest.mark.asyncio
async def test_agent_generate_retries_and_emits_warnings_after_three_failures(app):
    gen_mock = AsyncMock(return_value="def fib(): pass")
    rev_mock = AsyncMock(return_value={"ok": False, "issues": ["missing return"]})

    with patch("main.generate_code", gen_mock):
        with patch("main.review_code", rev_mock):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/agent/generate", json={
                    "prompt": "fibonacci",
                    "source_lang": "python",
                })

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    iteration_events = [e for e in events if e.get("event") == "iteration"]
    done_events = [e for e in events if e.get("event") == "done"]

    assert gen_mock.call_count == 3
    assert len(iteration_events) == 3
    assert all(e["issues"] == ["missing return"] for e in iteration_events)
    assert len(done_events) == 1
    assert done_events[0]["iterations"] == 3
    assert done_events[0].get("warnings") == ["max iterations reached"]


@pytest.mark.asyncio
async def test_agent_generate_streams_error_when_generator_raises(app):
    import httpx as _httpx

    with patch("main.generate_code", AsyncMock(side_effect=_httpx.ConnectError("refused"))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/agent/generate", json={
                "prompt": "fibonacci",
                "source_lang": "python",
            })

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    error_events = [e for e in events if e.get("event") == "error"]
    assert len(error_events) == 1
    assert "refused" in error_events[0]["error"]
```

- [x] **Step 2: Run to verify tests fail**

```bash
cd backend && uv run pytest tests/test_main.py::test_agent_generate_empty_prompt_returns_400 tests/test_main.py::test_agent_generate_missing_source_lang_returns_422 tests/test_main.py::test_agent_generate_streams_iteration_and_done_on_first_ok -v
```

Expected: 3 FAILED — `404 Not Found` (endpoint doesn't exist yet)

- [x] **Step 3: Add the endpoint to `backend/main.py`**

Add after the existing imports:

```python
from agent import generate_code, review_code
```

Add after the existing `/generate` endpoint:

```python
@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        code = ""
        issues: list[str] = []

        for n in range(1, 4):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(request.prompt, request.source_lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"
                if n == 3:
                    yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"
                continue

            result = await review_code(code, request.source_lang)
            issues = result.get("issues", [])
            yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"

            if result["ok"]:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n})}\n\n"
                return

            if n == 3:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
```

- [x] **Step 4: Run all backend tests to verify they pass**

```bash
cd backend && uv run pytest tests/ -v
```

Expected: all tests PASSED (including the 5 new ones)

- [x] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_main.py
git commit -m "feat: add /agent/generate endpoint with generator-reviewer loop"
```

---

### Task 4: Update `useGeneration` hook

**Files:**
- Modify: `frontend/src/hooks/useGeneration.ts`
- Modify: `frontend/src/hooks/useGeneration.test.ts`

- [x] **Step 1: Update the test file**

Replace the contents of `frontend/src/hooks/useGeneration.test.ts` with:

```typescript
import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useGeneration } from "./useGeneration";

describe("useGeneration", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("starts with empty output, not generating, no error, iterationCount 0", () => {
    const { result } = renderHook(() => useGeneration());
    expect(result.current.output).toBe("");
    expect(result.current.isGenerating).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.iterationCount).toBe(0);
    expect(result.current.issues).toEqual([]);
  });

  it("calls /api/agent/generate endpoint", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });
    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "java");
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/agent/generate",
      expect.objectContaining({ method: "POST" })
    );
  });

  it("sets isGenerating=true while fetch is in-flight", async () => {
    let resolveStream: () => void;
    const streamPromise = new Promise<void>((res) => { resolveStream = res; });

    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        await streamPromise;
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    act(() => { result.current.generate("fibonacci", "java"); });
    await act(async () => { await Promise.resolve(); });

    expect(result.current.isGenerating).toBe(true);

    resolveStream!();
    await act(async () => { await Promise.resolve(); });

    expect(result.current.isGenerating).toBe(false);
  });

  it("sets output and iterationCount on iteration event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "def fib(): pass", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "def fib(): pass", iterations: 1 })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("def fib(): pass");
    expect(result.current.iterationCount).toBe(1);
    expect(result.current.issues).toEqual([]);
    expect(result.current.isGenerating).toBe(false);
  });

  it("updates iterationCount on each iteration event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "v1", issues: ["bug"] })}\n`,
      `data: ${JSON.stringify({ event: "iteration", n: 2, code: "v2", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "v2", iterations: 2 })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.iterationCount).toBe(2);
    expect(result.current.output).toBe("v2");
    expect(result.current.issues).toEqual([]);
  });

  it("sets error on error event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "error", error: "Ollama unavailable" })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Ollama unavailable");
    expect(result.current.isGenerating).toBe(false);
  });

  it("sets error when server returns non-ok status", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "java");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Server error: 500");
    expect(result.current.isGenerating).toBe(false);
  });
});
```

- [x] **Step 2: Run tests to verify new tests fail**

```bash
cd frontend && source ~/.nvm/nvm.sh && nvm use system && npm test
```

Expected: Several tests FAIL — the new tests expect `/api/agent/generate` and `data.event` parsing, but hook still uses old format.

- [x] **Step 3: Replace `frontend/src/hooks/useGeneration.ts`**

```typescript
import { useState, useRef } from "react";

export function useGeneration() {
  const [output, setOutput] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [iterationCount, setIterationCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  const generate = (prompt: string, sourceLang: string) => {
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsGenerating(true);
    setError(null);
    setOutput("");
    setIterationCount(0);
    setIssues([]);

    const run = async () => {
      try {
        const response = await fetch("/api/agent/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, source_lang: sourceLang }),
          signal: abortRef.current!.signal,
        });

        if (!response.ok) {
          throw new Error(`Server error: ${response.status}`);
        }

        const reader = response.body!.getReader();
        const decoder = new TextDecoder();

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const text = decoder.decode(value);
          for (const line of text.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            try {
              const data = JSON.parse(line.slice(6));
              if (data.event === "iteration") {
                setOutput(data.code);
                setIterationCount(data.n);
                setIssues(data.issues);
              } else if (data.event === "done") {
                setOutput(data.code);
                setIsGenerating(false);
                if (!data.warnings) {
                  setIssues([]);
                }
              } else if (data.event === "error") {
                setError(data.error);
                setIsGenerating(false);
              }
            } catch {
              // partial line — ignore
            }
          }
        }
      } catch (err) {
        if (err instanceof Error && err.name !== "AbortError") {
          setError(err.message);
        }
      } finally {
        setIsGenerating(false);
      }
    };

    run();
  };

  return { generate, output, isGenerating, error, iterationCount, issues };
}
```

- [x] **Step 4: Run tests to verify all pass**

```bash
cd frontend && source ~/.nvm/nvm.sh && nvm use system && npm test
```

Expected: all tests PASSED

- [x] **Step 5: Commit**

```bash
git add frontend/src/hooks/useGeneration.ts frontend/src/hooks/useGeneration.test.ts
git commit -m "feat: update useGeneration to parse agent SSE events and track iterationCount"
```

---

### Task 5: Progress label in `PromptBar`

**Files:**
- Modify: `frontend/src/components/PromptBar.tsx`
- Modify: `frontend/src/components/PromptBar.test.tsx`

- [x] **Step 1: Write the failing tests**

In `frontend/src/components/PromptBar.test.tsx`, update `defaultProps` and add new tests:

Replace the `defaultProps` constant:

```typescript
const defaultProps = {
  prompt: "",
  onPromptChange: vi.fn(),
  sourceLang: "python",
  isGenerating: false,
  onGenerate: vi.fn(),
  iterationCount: 0,
};
```

Append after the existing tests inside `describe("PromptBar", () => { ... })`:

```typescript
  it("shows no progress label when not generating", () => {
    const { container } = render(<PromptBar {...defaultProps} />);
    expect(container.querySelector(".prompt-progress")).not.toBeInTheDocument();
  });

  it("shows 'Generating…' progress label when isGenerating=true and iterationCount=0", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={0} />
    );
    const label = container.querySelector(".prompt-progress");
    expect(label).toBeInTheDocument();
    expect(label).toHaveTextContent("Generating…");
  });

  it("shows 'Reviewing… (pass 1/3)' when iterationCount=1", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={1} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Reviewing… (pass 1/3)");
  });

  it("shows 'Refining… (pass 2/3)' when iterationCount=2", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={2} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Refining… (pass 2/3)");
  });

  it("shows 'Reviewing… (pass 3/3)' when iterationCount=3", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={3} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Reviewing… (pass 3/3)");
  });
```

- [x] **Step 2: Run to verify new tests fail**

```bash
cd frontend && source ~/.nvm/nvm.sh && nvm use system && npm test
```

Expected: TypeScript error — `iterationCount` not in `PromptBarProps`, and `querySelector(".prompt-progress")` returns null

- [x] **Step 3: Update `frontend/src/components/PromptBar.tsx`**

```tsx
import { LANGUAGES } from "../types";
import { detectLanguage } from "../utils/detectLanguage";

interface PromptBarProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  sourceLang: string;
  isGenerating: boolean;
  onGenerate: (detectedLang: string | null) => void;
  iterationCount: number;
}

export function PromptBar({
  prompt,
  onPromptChange,
  sourceLang,
  isGenerating,
  onGenerate,
  iterationCount,
}: PromptBarProps) {
  const detectedLang = detectLanguage(prompt);
  const effectiveLangId = detectedLang ?? sourceLang;
  const effectiveLangLabel =
    LANGUAGES.find((l) => l.id === effectiveLangId)?.label ?? effectiveLangId;
  const disabled = !prompt.trim() || isGenerating;

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !disabled) {
      onGenerate(detectedLang);
    }
  };

  const progressLabel = isGenerating
    ? iterationCount === 0
      ? "Generating…"
      : iterationCount === 1
      ? "Reviewing… (pass 1/3)"
      : iterationCount === 2
      ? "Refining… (pass 2/3)"
      : "Reviewing… (pass 3/3)"
    : null;

  return (
    <div className="prompt-bar">
      <input
        type="text"
        className="prompt-input"
        placeholder="Describe the code you want to generate…"
        value={prompt}
        onChange={(e) => onPromptChange(e.target.value)}
        onKeyDown={handleKeyDown}
        disabled={isGenerating}
      />
      <button
        className="prompt-button"
        onClick={() => onGenerate(detectedLang)}
        disabled={disabled}
      >
        {isGenerating ? "Generating…" : `Generate in ${effectiveLangLabel} →`}
      </button>
      {progressLabel && <div className="prompt-progress">{progressLabel}</div>}
    </div>
  );
}
```

- [x] **Step 4: Run all frontend tests to verify they pass**

```bash
cd frontend && source ~/.nvm/nvm.sh && nvm use system && npm test
```

Expected: all tests PASSED

- [x] **Step 5: Commit**

```bash
git add frontend/src/components/PromptBar.tsx frontend/src/components/PromptBar.test.tsx
git commit -m "feat: add iteration progress label to PromptBar"
```

---

### Task 6: Wire `iterationCount` in `App.tsx`

**Files:**
- Modify: `frontend/src/App.tsx`

- [x] **Step 1: Update the `useGeneration` destructure to include `iterationCount`**

In `frontend/src/App.tsx`, change line 15:

```typescript
// Before:
const { generate, output: generatedCode, isGenerating, error: genError } = useGeneration();

// After:
const { generate, output: generatedCode, isGenerating, error: genError, iterationCount } = useGeneration();
```

- [x] **Step 2: Pass `iterationCount` to `PromptBar`**

In `frontend/src/App.tsx`, update the `PromptBar` JSX (around line 44):

```tsx
// Before:
<PromptBar
  prompt={prompt}
  onPromptChange={setPrompt}
  sourceLang={sourceLang}
  isGenerating={isGenerating}
  onGenerate={handleGenerate}
/>

// After:
<PromptBar
  prompt={prompt}
  onPromptChange={setPrompt}
  sourceLang={sourceLang}
  isGenerating={isGenerating}
  onGenerate={handleGenerate}
  iterationCount={iterationCount}
/>
```

- [x] **Step 3: Run all tests to verify nothing regressed**

```bash
cd frontend && source ~/.nvm/nvm.sh && nvm use system && npm test
```

Expected: all tests PASSED

```bash
cd backend && uv run pytest tests/ -v
```

Expected: all tests PASSED

- [x] **Step 4: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "feat: wire iterationCount from useGeneration to PromptBar"
```

---

## Self-Review

**Spec coverage check:**

| Spec requirement | Task |
|-----------------|------|
| `generate_code(prompt, source_lang, previous_code, issues)` | Task 1 |
| First-iteration simple prompt | Task 1 |
| Subsequent-iteration prompt with issues + previous code | Task 1 |
| `review_code(code, source_lang) -> dict` | Task 2 |
| Reviewer parse failure → `{"ok": false, "issues": ["reviewer parse error"]}` | Task 2 |
| Reviewer Ollama unavailable → `{"ok": True}` | Task 2 |
| `POST /agent/generate` endpoint | Task 3 |
| SSE `iteration` event with n, code, issues | Task 3 |
| SSE `done` event with code, iterations | Task 3 |
| SSE `done` with `warnings` after 3 failed iterations | Task 3 |
| SSE `error` event when generator raises | Task 3 |
| Empty generator output → retry with `"generated empty output"` issue | Task 3 |
| `useGeneration` — `iterationCount`, `issues` state | Task 4 |
| Parse `iteration` / `done` / `error` SSE events | Task 4 |
| Fetch target `/api/agent/generate` | Task 4 |
| `PromptBar` `iterationCount` prop | Task 5 |
| Progress label: 4 states (0, 1, 2, 3) | Task 5 |
| `App.tsx` wires `iterationCount` | Task 6 |

All spec requirements covered. No placeholders.
