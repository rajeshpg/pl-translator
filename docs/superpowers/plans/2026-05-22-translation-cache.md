# Translation Cache with Embeddings + Chroma Implementation Plan

> **SUPERSEDED — 2026-05-23:** This plan's embedding approach (sentence-transformers + cosine similarity) was replaced by an exact-hash `TranslationCache` in `2026-05-23-refine-and-cache.md`. `sentence-transformers` was never installed. `chromadb` was installed but used for exact-hash lookup, not semantic search. Do not implement this plan.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a semantic translation cache — embed source code with a HuggingFace sentence-transformers model, store translations in a local ChromaDB vector database, and return cached results for semantically similar code without calling Ollama.

**Architecture:** On each `/translate` request, the backend computes a 384-dimensional embedding of the source code using `sentence-transformers/all-MiniLM-L6-v2`, queries ChromaDB (filtered by language pair) for the nearest stored embedding, and returns the cached translation if cosine distance < 0.1. On a cache miss, Ollama streams as before; the completed translation is stored in ChromaDB after the stream finishes. The frontend shows a "Cached" badge when the SSE response includes `"cached": true`.

**Tech Stack:** `sentence-transformers` (HuggingFace model download + inference), `chromadb` (local persistent vector DB with cosine similarity), FastAPI (existing), React/TypeScript (existing)

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `backend/embeddings.py` | Create | `embed_code(code) -> list[float]` — wraps SentenceTransformer |
| `backend/cache.py` | Create | `TranslationCache` class + `get_default_cache()` — Chroma CRUD |
| `backend/tests/test_embeddings.py` | Create | Unit tests for `embed_code` |
| `backend/tests/test_cache.py` | Create | Unit tests for `TranslationCache` |
| `backend/main.py` | Modify | Compute embedding → check cache → hit returns cached stream / miss streams Ollama and stores |
| `backend/tests/test_main.py` | Modify | Add 2 tests: cache hit returns response, cache miss calls store after stream |
| `backend/pyproject.toml` | Modify | Add `chromadb>=0.5.0`, `sentence-transformers>=3.0.0` |
| `frontend/src/hooks/useTranslation.ts` | Modify | Add `isCached` state, parse `data.cached` from SSE, expose in return value |
| `frontend/src/App.tsx` | Modify | Destructure `isCached`, show "Cached" badge in output panel |
| `frontend/src/App.css` | Modify | Add `.status.cached` style |

---

## Task 1: Add dependencies

**Files:**
- Modify: `backend/pyproject.toml`

- [ ] **Step 1: Add chromadb and sentence-transformers to pyproject.toml**

Edit the `dependencies` array in `backend/pyproject.toml`:

```toml
[project]
name = "backend"
version = "0.1.0"
description = "PL Translator backend"
requires-python = ">=3.12"
dependencies = [
    "fastapi==0.115.0",
    "httpx==0.27.2",
    "uvicorn[standard]==0.32.0",
    "chromadb>=0.5.0",
    "sentence-transformers>=3.0.0",
]

[dependency-groups]
dev = [
    "anyio>=4.13.0",
    "pytest==8.3.3",
    "pytest-asyncio==0.24.0",
]
```

- [ ] **Step 2: Install dependencies**

> Note: `sentence-transformers` pulls in `torch` (~2GB on first install). This is expected for HuggingFace model inference.

Run from the repo root:

```bash
cd backend && uv sync
```

Expected output: lock file updated, packages installed, no errors.

- [ ] **Step 3: Verify imports work**

```bash
cd backend && uv run python -c "import chromadb; from sentence_transformers import SentenceTransformer; print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock
git commit -m "feat: add chromadb and sentence-transformers dependencies"
```

---

## Task 2: Embeddings module (TDD)

**Files:**
- Create: `backend/embeddings.py`
- Create: `backend/tests/test_embeddings.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_embeddings.py`:

```python
import math
import pytest


def _cosine_distance(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 1.0
    return 1.0 - dot / (norm_a * norm_b)


def test_embed_code_returns_384_floats():
    from embeddings import embed_code
    result = embed_code("x = 1")
    assert isinstance(result, list)
    assert len(result) == 384
    assert all(isinstance(v, float) for v in result)


def test_embed_identical_strings_have_zero_distance():
    from embeddings import embed_code
    e1 = embed_code("def foo(): pass")
    e2 = embed_code("def foo(): pass")
    assert _cosine_distance(e1, e2) < 0.001


def test_embed_similar_code_has_small_distance():
    from embeddings import embed_code
    e1 = embed_code("def add(a, b): return a + b")
    e2 = embed_code("def add(x, y): return x + y")
    assert _cosine_distance(e1, e2) < 0.1


def test_embed_dissimilar_code_has_large_distance():
    from embeddings import embed_code
    e1 = embed_code("def add(a, b): return a + b")
    e2 = embed_code("SELECT id, name FROM users WHERE active = true")
    assert _cosine_distance(e1, e2) > 0.3
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_embeddings.py -v
```

Expected: 4 failures — `ModuleNotFoundError: No module named 'embeddings'`

- [ ] **Step 3: Implement embeddings.py**

Create `backend/embeddings.py`:

```python
from sentence_transformers import SentenceTransformer

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def embed_code(code: str) -> list[float]:
    return _get_model().encode(code).tolist()
```

> Note: `_get_model()` downloads ~90MB from HuggingFace Hub on first call, cached to `~/.cache/huggingface/` afterward.

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_embeddings.py -v
```

Expected: 4 passed. First run may be slow due to model download.

- [ ] **Step 5: Commit**

```bash
git add backend/embeddings.py backend/tests/test_embeddings.py
git commit -m "feat: add embed_code using sentence-transformers/all-MiniLM-L6-v2"
```

---

## Task 3: Cache module (TDD)

**Files:**
- Create: `backend/cache.py`
- Create: `backend/tests/test_cache.py`

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_cache.py`:

```python
import pytest
from cache import TranslationCache

_DIM = 384  # matches all-MiniLM-L6-v2 output dimension


def _unit_vec(value: float = 1.0) -> list[float]:
    """Normalized vector of length _DIM — all components equal."""
    mag = (_DIM * value ** 2) ** 0.5
    return [value / mag] * _DIM


def test_get_returns_none_when_collection_is_empty(tmp_path):
    cache = TranslationCache(path=str(tmp_path))
    result = cache.get("python", "javascript", "x = 1", _unit_vec())
    assert result is None


def test_store_then_get_returns_cached_translation(tmp_path):
    cache = TranslationCache(path=str(tmp_path))
    embedding = _unit_vec()
    cache.store("python", "javascript", "x = 1", "const x = 1;", embedding)
    result = cache.get("python", "javascript", "x = 1", embedding)
    assert result == "const x = 1;"


def test_get_with_different_target_lang_returns_none(tmp_path):
    cache = TranslationCache(path=str(tmp_path))
    embedding = _unit_vec()
    cache.store("python", "javascript", "x = 1", "const x = 1;", embedding)
    result = cache.get("python", "typescript", "x = 1", embedding)
    assert result is None


def test_get_with_dissimilar_embedding_returns_none(tmp_path):
    cache = TranslationCache(path=str(tmp_path))
    # Store with a unit vector along the first axis
    stored = [1.0] + [0.0] * (_DIM - 1)
    cache.store("python", "javascript", "def add(a, b): return a + b",
                "function add(a, b) { return a + b; }", stored)
    # Query with an orthogonal vector — cosine distance = 1.0, well above threshold
    query = [0.0] * (_DIM - 1) + [1.0]
    result = cache.get("python", "javascript", "SELECT * FROM users", query)
    assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_cache.py -v
```

Expected: 4 failures — `ModuleNotFoundError: No module named 'cache'`

- [ ] **Step 3: Implement cache.py**

Create `backend/cache.py`:

```python
import hashlib
from typing import Optional

import chromadb

SIMILARITY_THRESHOLD = 0.1  # cosine distance: 0 = identical, 2 = opposite

_default_cache: "TranslationCache | None" = None


class TranslationCache:
    def __init__(self, path: str = "./chroma_data") -> None:
        client = chromadb.PersistentClient(path=path)
        self._collection = client.get_or_create_collection(
            name="code_translations",
            metadata={"hnsw:space": "cosine"},
        )

    def get(
        self,
        source_lang: str,
        target_lang: str,
        code: str,
        embedding: list[float],
    ) -> Optional[str]:
        if self._collection.count() == 0:
            return None
        try:
            results = self._collection.query(
                query_embeddings=[embedding],
                n_results=1,
                where={"source_lang": source_lang, "target_lang": target_lang},
            )
        except Exception:
            return None
        distances = (results.get("distances") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        if not distances or distances[0] > SIMILARITY_THRESHOLD:
            return None
        return metadatas[0].get("translation")

    def store(
        self,
        source_lang: str,
        target_lang: str,
        code: str,
        translation: str,
        embedding: list[float],
    ) -> None:
        doc_id = hashlib.sha256(
            f"{source_lang}:{target_lang}:{code}".encode()
        ).hexdigest()[:32]
        self._collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[code],
            metadatas=[{
                "source_lang": source_lang,
                "target_lang": target_lang,
                "translation": translation,
            }],
        )


def get_default_cache() -> TranslationCache:
    global _default_cache
    if _default_cache is None:
        _default_cache = TranslationCache()
    return _default_cache
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd backend && uv run pytest tests/test_cache.py -v
```

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/cache.py backend/tests/test_cache.py
git commit -m "feat: add TranslationCache with ChromaDB cosine similarity lookup"
```

---

## Task 4: Integrate cache into /translate endpoint (TDD)

**Files:**
- Modify: `backend/main.py`
- Modify: `backend/tests/test_main.py`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py` (after the existing 4 tests):

```python
import json as _json
from unittest.mock import MagicMock, patch


@pytest.mark.asyncio
async def test_translate_returns_cached_result_on_cache_hit(app):
    mock_cache = MagicMock()
    mock_cache.get.return_value = "const x = 1;"

    with patch("main.embed_code", return_value=[0.0] * 384), \
         patch("main.get_default_cache", return_value=mock_cache):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/translate", json={
                "source_lang": "python",
                "target_lang": "javascript",
                "code": "x = 1",
            })

    assert response.status_code == 200
    assert "const x = 1;" in response.text
    assert '"cached": true' in response.text


@pytest.mark.asyncio
async def test_translate_stores_result_after_ollama_streams(app):
    mock_cache = MagicMock()
    mock_cache.get.return_value = None

    class _MockStreamResponse:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def aiter_lines(self):
            yield _json.dumps({"response": "const ", "done": False})
            yield _json.dumps({"response": "x = 1;", "done": False})
            yield _json.dumps({
                "response": "", "done": True,
                "eval_count": 10, "eval_duration": 1_000_000_000,
                "total_duration": 2_000_000_000, "load_duration": 0,
                "prompt_eval_count": 5, "prompt_eval_duration": 100_000_000,
            })

    def _mock_stream(*args, **kwargs):
        return _MockStreamResponse()

    with patch("main.embed_code", return_value=[0.0] * 384), \
         patch("main.get_default_cache", return_value=mock_cache), \
         patch("httpx.AsyncClient.stream", _mock_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/translate", json={
                "source_lang": "python",
                "target_lang": "javascript",
                "code": "x = 1",
            })

    assert response.status_code == 200
    mock_cache.store.assert_called_once_with(
        "python", "javascript", "x = 1", "const x = 1;", [0.0] * 384
    )
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && uv run pytest tests/test_main.py::test_translate_returns_cached_result_on_cache_hit tests/test_main.py::test_translate_stores_result_after_ollama_streams -v
```

Expected: 2 failures — `ImportError` because `embed_code` and `get_default_cache` are not yet imported in `main.py`.

- [ ] **Step 3: Replace main.py with the cache-integrated version**

Replace the full contents of `backend/main.py`:

```python
import json
import logging
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from embeddings import embed_code
from cache import get_default_cache

logger = logging.getLogger("uvicorn.error")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)

OLLAMA_URL = "http://localhost:11434"
MODEL = "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"

SYSTEM_PROMPT = (
    "You are an expert code translator. "
    "Output ONLY the translated code with no explanation, no markdown fences, no commentary. "
    "Preserve the logic, idioms, and best practices of the target language."
)


class TranslateRequest(BaseModel):
    source_lang: str = Field(min_length=1)
    target_lang: str = Field(min_length=1)
    code: str


def _log_metrics(chunk: dict, source_lang: str, target_lang: str) -> None:
    ns = 1e9
    total_ms = chunk.get("total_duration", 0) / 1e6
    load_ms = chunk.get("load_duration", 0) / 1e6
    prompt_tokens = chunk.get("prompt_eval_count", 0)
    prompt_ms = chunk.get("prompt_eval_duration", 0) / 1e6
    eval_tokens = chunk.get("eval_count", 0)
    eval_ns = chunk.get("eval_duration", 0)
    tokens_per_sec = eval_tokens / (eval_ns / ns) if eval_ns else 0

    logger.info(
        "ollama_metrics source=%s target=%s total_ms=%.0f load_ms=%.0f "
        "prompt_tokens=%d prompt_ms=%.0f gen_tokens=%d tokens_per_sec=%.1f",
        source_lang, target_lang,
        total_ms, load_ms,
        prompt_tokens, prompt_ms,
        eval_tokens, tokens_per_sec,
    )


@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    if request.source_lang == request.target_lang:
        async def same_lang():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(same_lang(), media_type="text/event-stream")

    embedding = embed_code(request.code)
    cache = get_default_cache()
    cached = cache.get(request.source_lang, request.target_lang, request.code, embedding)

    if cached is not None:
        async def cache_stream():
            yield f"data: {json.dumps({'response': cached, 'done': True, 'cached': True})}\n\n"
        return StreamingResponse(cache_stream(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def stream_from_ollama():
        accumulated: list[str] = []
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
                                accumulated.append(chunk["response"])
                            if chunk.get("done"):
                                _log_metrics(chunk, request.source_lang, request.target_lang)
                                cache.store(
                                    request.source_lang,
                                    request.target_lang,
                                    request.code,
                                    "".join(accumulated),
                                    embedding,
                                )
                        except json.JSONDecodeError:
                            pass
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")
```

- [ ] **Step 4: Run all backend tests**

```bash
cd backend && uv run pytest tests/ -v
```

Expected: all 6 existing tests + 2 new tests = **8 passed**.

- [ ] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_main.py
git commit -m "feat: integrate semantic translation cache into /translate endpoint"
```

---

## Task 5: Frontend cache indicator

**Files:**
- Modify: `frontend/src/hooks/useTranslation.ts`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/App.css`

- [ ] **Step 1: Update useTranslation.ts to track and expose isCached**

Replace `frontend/src/hooks/useTranslation.ts`:

```typescript
import { useState, useEffect, useRef } from "react";
import { useDebounce } from "./useDebounce";

export function useTranslation(code: string, sourceLang: string, targetLang: string) {
  const [output, setOutput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isCached, setIsCached] = useState(false);
  const debouncedCode = useDebounce(code, 800);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!debouncedCode.trim()) {
      setOutput("");
      setError(null);
      setIsCached(false);
      return;
    }

    if (sourceLang === targetLang) {
      setOutput(debouncedCode);
      setError(null);
      setIsCached(false);
      return;
    }

    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsLoading(true);
    setError(null);
    setOutput("");
    setIsCached(false);

    const run = async () => {
      try {
        const response = await fetch("/api/translate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source_lang: sourceLang,
            target_lang: targetLang,
            code: debouncedCode,
          }),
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
              if (data.error) {
                setError(data.error);
                return;
              }
              if (data.cached) {
                setIsCached(true);
              }
              if (data.response) {
                setOutput((prev) => prev + data.response);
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
        setIsLoading(false);
      }
    };

    run();

    return () => {
      abortRef.current?.abort();
    };
  }, [debouncedCode, sourceLang, targetLang]);

  return { output, isLoading, error, isCached };
}
```

- [ ] **Step 2: Update App.tsx to destructure and display isCached**

Replace `frontend/src/App.tsx`:

```tsx
import { useState } from "react";
import { LanguageSelector } from "./components/LanguageSelector";
import { CodeEditor } from "./components/CodeEditor";
import { useTranslation } from "./hooks/useTranslation";
import "./App.css";

function App() {
  const [sourceLang, setSourceLang] = useState("python");
  const [targetLang, setTargetLang] = useState("typescript");
  const [sourceCode, setSourceCode] = useState("");

  const { output, isLoading, error, isCached } = useTranslation(sourceCode, sourceLang, targetLang);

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
          {isCached && !isLoading && <div className="status cached">Cached</div>}
          {error && <div className="status error">{error}</div>}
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

- [ ] **Step 3: Add .status.cached style to App.css**

Add after the `.status.error` block at line 142 in `frontend/src/App.css`:

```css
.status.cached {
  background: #1a3a2a;
  color: #4ade80;
}
```

- [ ] **Step 4: Run frontend tests**

```bash
cd frontend && npm test -- --run
```

Expected: all existing tests pass. The `useTranslation` tests check `output`, `isLoading`, and `error` — they don't assert on `isCached`, so no test changes are needed.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/hooks/useTranslation.ts frontend/src/App.tsx frontend/src/App.css
git commit -m "feat: show Cached badge in output panel on cache hit"
```

---

## Self-Review

**Spec coverage:**
- Embed source code with HuggingFace sentence-transformers → Task 2 (`embed_code` in `embeddings.py`)
- Store translations in ChromaDB → Task 3 (`TranslationCache.store`)
- Return cached result for similar code → Task 3 (`TranslationCache.get` with cosine threshold), Task 4 (`cache_stream`)
- Cache miss → stream Ollama and store completed translation → Task 4 (`stream_from_ollama` accumulates tokens, calls `cache.store` on `done`)
- Frontend "Cached" indicator → Task 5

**Placeholder scan:** All steps have exact code. No TBDs or "add error handling" hand-waves. Every command includes expected output.

**Type consistency:** `TranslationCache.get(source_lang, target_lang, code, embedding) -> Optional[str]` and `.store(source_lang, target_lang, code, translation, embedding) -> None` are defined in Task 3 and called with matching signatures in Task 4.
