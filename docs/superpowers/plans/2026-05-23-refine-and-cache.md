# Refine Capability + Translation Cache Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a single-pass "Refine" mode to the prompt bar (context-aware: shows "Refine →" when source editor has code) and an exact-hash translation cache using ChromaDB.

**Architecture:** Refine lives in a new `refine_code()` function in `agent.py` (matching the `generate_code` pattern) called from a new `/refine` endpoint; the frontend routes `handleGenerate` to `refine()` vs `generate()` based on whether source code exists. The cache is a `TranslationCache` class in `cache.py` wrapping ChromaDB, initialized once at startup and checked before every Ollama call in `/translate`.

**Tech Stack:** Python 3.12, FastAPI, ChromaDB, httpx, React 19, TypeScript, Vitest, @testing-library/react

---

## File Map

| File | Change |
|---|---|
| `backend/pyproject.toml` | Add `chromadb` dependency |
| `backend/cache.py` | New — `TranslationCache` class |
| `backend/agent.py` | Add `refine_code()` function |
| `backend/main.py` | Init cache at startup; extend `/translate` with cache; add `/refine` endpoint + `RefineRequest` model; import `refine_code` |
| `backend/tests/test_cache.py` | New — unit tests for `TranslationCache` |
| `backend/tests/test_agent.py` | Add tests for `refine_code` |
| `frontend/src/hooks/useGeneration.ts` | Add `refine()` method; export it |
| `frontend/src/hooks/useGeneration.test.ts` | Add tests for `refine()` |
| `frontend/src/components/PromptBar.tsx` | Add `hasSourceCode` prop; conditional button label |
| `frontend/src/components/PromptBar.test.tsx` | Update `defaultProps`; add `hasSourceCode` tests |
| `frontend/src/App.tsx` | Destructure `refine` from hook; pass `hasSourceCode`; route `handleGenerate` |

---

## Task 1: Add chromadb dependency

**Files:**
- Modify: `backend/pyproject.toml`

- [ ] **Step 1: Install chromadb via uv**

```bash
cd /path/to/pl-translator/backend
source .venv/bin/activate
uv add chromadb
```

Expected: pyproject.toml now lists `chromadb` under `dependencies`. The install may take ~60s (chromadb has many deps).

- [ ] **Step 2: Verify import works**

```bash
python -c "import chromadb; print(chromadb.__version__)"
```

Expected: version string printed, no error.

- [ ] **Step 3: Commit**

```bash
cd ..
git add backend/pyproject.toml backend/uv.lock
git commit -m "chore: add chromadb dependency"
```

---

## Task 2: TranslationCache class

**Files:**
- Create: `backend/tests/test_cache.py`
- Create: `backend/cache.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_cache.py`:

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from cache import TranslationCache


def test_get_returns_none_on_miss():
    cache = TranslationCache()
    assert cache.get("python", "typescript", "def foo(): pass") is None


def test_set_and_get_round_trip():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    result = cache.get("python", "typescript", "def foo(): pass")
    assert result == "function foo(): void {}"


def test_different_target_lang_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "java", "def foo(): pass") is None


def test_different_source_lang_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("ruby", "typescript", "def foo(): pass") is None


def test_different_code_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "typescript", "def bar(): pass") is None


def test_duplicate_set_does_not_raise():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "typescript", "def foo(): pass") == "function foo(): void {}"


def test_multiple_entries_independent():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    cache.set("python", "java", "def foo(): pass", "void foo() {}")
    assert cache.get("python", "typescript", "def foo(): pass") == "function foo(): void {}"
    assert cache.get("python", "java", "def foo(): pass") == "void foo() {}"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend
python -m pytest tests/test_cache.py -v
```

Expected: `ImportError: No module named 'cache'`

- [ ] **Step 3: Write the implementation**

Create `backend/cache.py`:

```python
import hashlib
import chromadb


class TranslationCache:
    def __init__(self, persist: bool = False, path: str = ".cache/chromadb"):
        if persist:
            self._client = chromadb.PersistentClient(path=path)
        else:
            self._client = chromadb.EphemeralClient()
        self._collection = self._client.get_or_create_collection("translations")

    def _key(self, source_lang: str, target_lang: str, code: str) -> str:
        return hashlib.sha256(
            f"{source_lang}:{target_lang}:{code}".encode()
        ).hexdigest()

    def get(self, source_lang: str, target_lang: str, code: str) -> str | None:
        key = self._key(source_lang, target_lang, code)
        results = self._collection.get(ids=[key])
        docs = results.get("documents") or []
        return docs[0] if docs else None

    def set(self, source_lang: str, target_lang: str, code: str, translation: str) -> None:
        key = self._key(source_lang, target_lang, code)
        self._collection.upsert(
            documents=[translation],
            metadatas=[{"key": key}],
            ids=[key],
        )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_cache.py -v
```

Expected: 7 tests PASSED.

- [ ] **Step 5: Commit**

```bash
cd ..
git add backend/cache.py backend/tests/test_cache.py
git commit -m "feat: add TranslationCache with exact-hash ChromaDB backend"
```

---

## Task 3: Wire cache into /translate

**Files:**
- Modify: `backend/main.py`

- [ ] **Step 1: Add cache init and imports to main.py**

At the top of `backend/main.py`, add `os` to the existing imports and add the cache import:

```python
import os
```

After the existing imports, before the FastAPI app setup, add:

```python
from cache import TranslationCache

_cache = TranslationCache(
    persist=os.getenv("CACHE_BACKEND", "memory") == "disk",
    path=os.getenv("CACHE_DIR", ".cache/chromadb"),
)
```

- [ ] **Step 2: Replace the /translate endpoint**

Replace the entire existing `/translate` endpoint with this version that adds a cache check before streaming and stores the result on miss:

```python
@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    if request.source_lang == request.target_lang:
        async def same_lang():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(same_lang(), media_type="text/event-stream")

    hit = _cache.get(request.source_lang, request.target_lang, request.code)
    if hit:
        async def cached_response():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(cached_response(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def stream_from_ollama():
        full_response: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": MODEL, "prompt": prompt, "system": SYSTEM_PROMPT, "stream": True},
                ) as response:
                    if response.status_code != 200:
                        yield f"data: {json.dumps({'error': f'Ollama error: {response.status_code}'})}\n\n"
                        return
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        yield f"data: {line}\n\n"
                        try:
                            chunk = json.loads(line)
                            if chunk.get("response"):
                                full_response.append(chunk["response"])
                            if chunk.get("done"):
                                _log_metrics(chunk, request.source_lang, request.target_lang)
                                _cache.set(
                                    request.source_lang,
                                    request.target_lang,
                                    request.code,
                                    "".join(full_response),
                                )
                        except json.JSONDecodeError:
                            pass
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")
```

- [ ] **Step 3: Run existing tests to verify nothing broke**

```bash
cd backend
python -m pytest tests/ -v
```

Expected: All existing tests PASS (cache tests + agent tests).

- [ ] **Step 4: Smoke test the cache manually**

Start the backend: `PYTHONUNBUFFERED=1 uvicorn main:app --port 8080 --reload --app-dir backend`

Send two identical translate requests and check that the second one returns `"cached": true` in the response:

```bash
curl -s -X POST http://localhost:8080/translate \
  -H "Content-Type: application/json" \
  -d '{"source_lang":"python","target_lang":"typescript","code":"def foo(): pass"}' \
  | grep -o '"cached":true' || echo "first call: no cache hit (expected)"

# after first call completes, run again:
curl -s -X POST http://localhost:8080/translate \
  -H "Content-Type: application/json" \
  -d '{"source_lang":"python","target_lang":"typescript","code":"def foo(): pass"}' \
  | grep '"cached":true' && echo "cache hit confirmed"
```

- [ ] **Step 5: Commit**

```bash
cd ..
git add backend/main.py
git commit -m "feat: wire TranslationCache into /translate endpoint"
```

---

## Task 4: refine_code function in agent.py

**Files:**
- Modify: `backend/agent.py`
- Modify: `backend/tests/test_agent.py`

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_agent.py` (at the top, update the import):

```python
from agent import generate_code, review_code, refine_code
```

Add these tests at the end of the file:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend
python -m pytest tests/test_agent.py::test_refine_code_returns_refined_code -v
```

Expected: `ImportError: cannot import name 'refine_code' from 'agent'`

- [ ] **Step 3: Add refine_code to agent.py**

Add this constant and function to `backend/agent.py` after the `_REVIEWER_SYSTEM` constant:

```python
_REFINER_SYSTEM = (
    "You are an expert programmer. "
    "Apply the requested changes to the provided code. "
    "Return a JSON object with a single key 'code' whose value is the modified source code string. "
    "The code value must be plain source code — no markdown fences, no backticks, no language tags."
)


async def refine_code(code: str, prompt: str, source_lang: str) -> str:
    user_prompt = f"Refine this {source_lang} code: {prompt}\n\n{code}"
    full_response = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": _REFINER_SYSTEM},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": True,
                "format": {
                    "type": "object",
                    "properties": {"code": {"type": "string"}},
                    "required": ["code"],
                },
                "options": {"temperature": 0},
            },
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                full_response += chunk.get("message", {}).get("content", "")
                if chunk.get("done"):
                    break

    try:
        return json.loads(full_response)["code"]
    except (json.JSONDecodeError, KeyError):
        return _strip_fences(full_response)
```

- [ ] **Step 4: Run all agent tests**

```bash
python -m pytest tests/test_agent.py -v
```

Expected: All tests PASS (existing + 4 new refine tests).

- [ ] **Step 5: Commit**

```bash
cd ..
git add backend/agent.py backend/tests/test_agent.py
git commit -m "feat: add refine_code single-pass function to agent"
```

---

## Task 5: /refine endpoint in main.py

**Files:**
- Modify: `backend/main.py`

- [ ] **Step 1: Update the import from agent**

In `backend/main.py`, change:

```python
from agent import generate_code, review_code
```

to:

```python
from agent import generate_code, review_code, refine_code
```

- [ ] **Step 2: Add RefineRequest model and /refine endpoint**

After the `GenerateRequest` class in `backend/main.py`, add:

```python
class RefineRequest(BaseModel):
    code: str
    prompt: str
    source_lang: str = Field(min_length=1)
```

After the `/agent/generate` endpoint, add:

```python
@app.post("/refine")
async def refine(request: RefineRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        try:
            code = await refine_code(request.code, request.prompt, request.source_lang)
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
            return
        yield f"data: {json.dumps({'event': 'iteration', 'n': 1, 'code': code, 'issues': []})}\n\n"
        yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': 1})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
```

- [ ] **Step 3: Run all backend tests**

```bash
cd backend
python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
cd ..
git add backend/main.py
git commit -m "feat: add /refine endpoint (single-pass, SSE stream)"
```

---

## Task 6: useGeneration — add refine()

**Files:**
- Modify: `frontend/src/hooks/useGeneration.ts`
- Modify: `frontend/src/hooks/useGeneration.test.ts`

- [ ] **Step 1: Write the failing tests**

Add these tests to `frontend/src/hooks/useGeneration.test.ts` inside the `describe("useGeneration")` block:

```typescript
  it("refine() calls /api/refine with code, prompt, and source_lang", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });
    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/refine",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ code: "def foo(): pass", prompt: "add docstring", source_lang: "python" }),
      })
    );
  });

  it("refine() sets output and iterationCount on done event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "def foo(): pass  # refined", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "def foo(): pass  # refined", iterations: 1 })}\n`,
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
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("def foo(): pass  # refined");
    expect(result.current.iterationCount).toBe(1);
    expect(result.current.isGenerating).toBe(false);
  });

  it("refine() sets error on error event", async () => {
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
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Ollama unavailable");
    expect(result.current.isGenerating).toBe(false);
  });
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test -- --run src/hooks/useGeneration.test.ts 2>&1 | tail -20
```

Expected: `TypeError: result.current.refine is not a function`

- [ ] **Step 3: Add refine() to useGeneration.ts**

In `frontend/src/hooks/useGeneration.ts`, add the `refine` function after the `generate` function definition (before the `return` statement):

```typescript
  const refine = (code: string, prompt: string, sourceLang: string) => {
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsGenerating(true);
    setError(null);
    setOutput("");
    setIterationCount(0);
    setIssues([]);

    const run = async () => {
      try {
        const response = await fetch("/api/refine", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, prompt, source_lang: sourceLang }),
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
                setIssues([]);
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
```

Update the return statement to include `refine`:

```typescript
  return { generate, refine, output, isGenerating, error, iterationCount, issues };
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
npm test -- --run src/hooks/useGeneration.test.ts 2>&1 | tail -20
```

Expected: All tests PASS (existing + 3 new refine tests).

- [ ] **Step 5: Commit**

```bash
cd ..
git add frontend/src/hooks/useGeneration.ts frontend/src/hooks/useGeneration.test.ts
git commit -m "feat: add refine() method to useGeneration hook"
```

---

## Task 7: PromptBar — hasSourceCode prop

**Files:**
- Modify: `frontend/src/components/PromptBar.tsx`
- Modify: `frontend/src/components/PromptBar.test.tsx`

- [ ] **Step 1: Write the failing tests**

In `frontend/src/components/PromptBar.test.tsx`, update `defaultProps` to include `hasSourceCode: false`:

```typescript
const defaultProps = {
  prompt: "",
  onPromptChange: vi.fn(),
  sourceLang: "python",
  isGenerating: false,
  onGenerate: vi.fn(),
  iterationCount: 0,
  hasSourceCode: false,
};
```

Add these tests inside the `describe("PromptBar")` block:

```typescript
  it("shows 'Refine →' when hasSourceCode=true and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add error handling" />);
    expect(screen.getByRole("button")).toHaveTextContent("Refine →");
  });

  it("shows 'Generate in Python →' when hasSourceCode=false and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={false} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Python →");
  });

  it("button is disabled when hasSourceCode=true but prompt is empty", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="" />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("does not show language label in button when hasSourceCode=true", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add type hints in java" />);
    expect(screen.getByRole("button")).toHaveTextContent("Refine →");
    expect(screen.getByRole("button")).not.toHaveTextContent("Java");
  });
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test -- --run src/components/PromptBar.test.tsx 2>&1 | tail -20
```

Expected: TypeScript error — `hasSourceCode` not in `PromptBarProps`.

- [ ] **Step 3: Update PromptBar.tsx**

Replace the entire contents of `frontend/src/components/PromptBar.tsx` with:

```typescript
import { LANGUAGES } from "../types";
import { detectLanguage } from "../utils/detectLanguage";

interface PromptBarProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  sourceLang: string;
  isGenerating: boolean;
  onGenerate: (detectedLang: string | null) => void;
  iterationCount: number;
  hasSourceCode: boolean;
}

export function PromptBar({
  prompt,
  onPromptChange,
  sourceLang,
  isGenerating,
  onGenerate,
  iterationCount,
  hasSourceCode,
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

  const buttonLabel = isGenerating
    ? "Generating…"
    : hasSourceCode && prompt.trim()
    ? "Refine →"
    : `Generate in ${effectiveLangLabel} →`;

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
        {buttonLabel}
      </button>
      {progressLabel && <div className="prompt-progress">{progressLabel}</div>}
    </div>
  );
}
```

- [ ] **Step 4: Run all frontend tests**

```bash
npm test -- --run src/components/PromptBar.test.tsx 2>&1 | tail -20
```

Expected: All tests PASS (existing + 4 new hasSourceCode tests).

- [ ] **Step 5: Commit**

```bash
cd ..
git add frontend/src/components/PromptBar.tsx frontend/src/components/PromptBar.test.tsx
git commit -m "feat: add hasSourceCode prop to PromptBar, show 'Refine →' label"
```

---

## Task 8: App.tsx — wire everything together

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Update App.tsx**

Replace the entire contents of `frontend/src/App.tsx` with:

```typescript
import { useState, useEffect } from "react";
import { LanguageSelector } from "./components/LanguageSelector";
import { CodeEditor } from "./components/CodeEditor";
import { PromptBar } from "./components/PromptBar";
import { useTranslation } from "./hooks/useTranslation";
import { useGeneration } from "./hooks/useGeneration";
import "./App.css";

function App() {
  const [sourceLang, setSourceLang] = useState("python");
  const [targetLang, setTargetLang] = useState("typescript");
  const [sourceCode, setSourceCode] = useState("");
  const [prompt, setPrompt] = useState("");

  const { generate, refine, output: generatedCode, isGenerating, error: genError, iterationCount } = useGeneration();
  const { output, isLoading, error, isCached } = useTranslation(
    sourceCode,
    sourceLang,
    targetLang,
    isGenerating,
  );

  useEffect(() => {
    setSourceCode(generatedCode);
  }, [generatedCode]);

  const handleGenerate = (detectedLang: string | null) => {
    if (sourceCode.trim()) {
      refine(sourceCode, prompt, sourceLang);
    } else {
      if (detectedLang) {
        setSourceLang(detectedLang);
      }
      generate(prompt, detectedLang ?? sourceLang);
    }
  };

  return (
    <div className="app">
      <header className="header">
        <h1 className="title">Code Translator</h1>
        <div className="selectors">
          <LanguageSelector value={sourceLang} onChange={setSourceLang} label="From" />
          <span className="arrow">→</span>
          <LanguageSelector value={targetLang} onChange={setTargetLang} label="To" />
        </div>
      </header>
      <PromptBar
        prompt={prompt}
        onPromptChange={setPrompt}
        sourceLang={sourceLang}
        isGenerating={isGenerating}
        onGenerate={handleGenerate}
        iterationCount={iterationCount}
        hasSourceCode={sourceCode.trim().length > 0}
      />
      <main className="editors">
        <div className="editor-panel">
          <CodeEditor
            value={sourceCode}
            onChange={setSourceCode}
            language={sourceLang}
            readOnly={false}
          />
        </div>
        <div className="editor-panel output-panel">
          {isLoading && <div className="status loading">Translating…</div>}
          {isGenerating && <div className="status loading">Generating…</div>}
          {isCached && !isLoading && <div className="status cached">Cached</div>}
          {(error || genError) && (
            <div className="status error">{error ?? genError}</div>
          )}
          <CodeEditor
            value={output}
            onChange={() => {}}
            language={targetLang}
            readOnly={true}
          />
        </div>
      </main>
    </div>
  );
}

export default App;
```

- [ ] **Step 2: Run full frontend test suite**

```bash
cd frontend
npm test -- --run 2>&1 | tail -30
```

Expected: All tests PASS. TypeScript should also pass (no type errors).

- [ ] **Step 3: Run TypeScript check**

```bash
npx tsc --noEmit
```

Expected: No errors.

- [ ] **Step 4: Start both servers and do a manual end-to-end check**

Terminal 1 (backend):
```bash
cd backend && PYTHONUNBUFFERED=1 uvicorn main:app --port 8080 --reload
```

Terminal 2 (frontend):
```bash
cd frontend && npm run dev
```

Open http://localhost:5173 and verify:
1. Empty source + prompt "fibonacci in go" → button shows "Generate in Go →"
2. After generation completes → source has code, prompt still filled
3. Change prompt to "add memoization" → button shows "Refine →"
4. Press Enter → source editor updates with refined code, translation auto-fires
5. Translate the same code twice → second time "Cached" badge appears in output panel

- [ ] **Step 5: Commit**

```bash
cd ..
git add frontend/src/App.tsx
git commit -m "feat: wire refine into App — route handleGenerate to refine vs generate based on source content"
```
