# Design: Refine Capability + Translation Cache

Date: 2026-05-23

## Overview

Two independent features:

1. **Refine** — the prompt bar auto-switches to "Refine →" when the source editor has code. Sends existing code + prompt to a new single-pass backend endpoint. Result replaces source directly, triggering auto-translation as usual.
2. **Translation Cache** — exact-hash cache using ChromaDB in front of the `/translate` Ollama call. In-memory by default, disk-persisted via config flag.

---

## Architecture

```
Frontend                          Backend
────────                          ───────
PromptBar
  └─ source empty + prompt ──────► /agent/generate  (unchanged, 3-pass)
  └─ source has code + prompt ───► /refine           (new, single-pass)

useTranslation (unchanged)        /translate         (extended with cache)
  └─ auto-fires on code change ──► TranslationCache.get(hash)
                                    ├─ hit  → SSE {cached: true, response: ...}
                                    └─ miss → Ollama stream → store → SSE stream
```

The refine flow reuses existing SSE event shapes so the frontend hook needs no special-casing. The cache hit returns the same SSE format as a live translation, so `useTranslation` needs no changes.

---

## Feature 1: Refine

### Backend

**New file: `backend/main.py` — `/refine` endpoint**

```python
class RefineRequest(BaseModel):
    code: str
    prompt: str
    source_lang: str = Field(min_length=1)
```

Single-pass: builds prompt `"Refine this {source_lang} code: {prompt}\n\n{code}"`, streams from Ollama using `GENERATE_SYSTEM_PROMPT`. Returns SSE events matching `/agent/generate` shape:

```
data: {"event": "iteration", "n": 1, "code": "<partial>", "issues": []}
data: {"event": "done", "code": "<final>", "iterations": 1}
```

No review loop. No changes to `agent.py`.

### Frontend

**`useGeneration.ts`** — add `refine(code, prompt, lang)` method:
- Hits `/api/refine` instead of `/api/agent/generate`
- Shares all existing state: `isGenerating`, `iterationCount`, `output`, `error`
- Progress label shows "Generating…" (iterationCount = 0) then done — one pass

**`PromptBar.tsx`** — new prop `hasSourceCode: boolean`:
- `hasSourceCode && prompt.trim()` → button label `"Refine →"`
- Otherwise existing label `"Generate in {lang} →"`
- No other changes

**`App.tsx`**:
- Pass `hasSourceCode={sourceCode.trim().length > 0}` to `PromptBar`
- In `handleGenerate`: if `hasSourceCode` call `refine(sourceCode, prompt, sourceLang)`, else call `generate(prompt, sourceLang)`

### Button state matrix

| Source has code | Prompt has text | Button |
|---|---|---|
| No | No | Disabled |
| No | Yes | "Generate in {lang} →" |
| Yes | No | Disabled |
| Yes | Yes | "Refine →" |

### Data flow

```
User types prompt while source has code
  → PromptBar shows "Refine →"
  → Click / Enter
  → App.handleGenerate → refine(sourceCode, prompt, sourceLang)
  → POST /api/refine
  → SSE stream → useGeneration.output updates
  → App.useEffect: setSourceCode(generatedCode)
  → source editor updates
  → useTranslation debounce fires → auto-translates refined code
```

---

## Feature 2: Translation Cache

### `backend/cache.py` — new file

```python
class TranslationCache:
    def __init__(self, persist: bool = False, path: str = ".cache/chromadb"):
        ...
    def get(self, source_lang: str, target_lang: str, code: str) -> str | None:
        ...
    def set(self, source_lang: str, target_lang: str, code: str, translation: str) -> None:
        ...
```

**Key**: `sha256(f"{source_lang}:{target_lang}:{code}").hexdigest()`

ChromaDB is used as a key-value store — no embeddings, no similarity search at this stage. The hash is stored as a metadata field; lookup uses `where={"key": hash}` filter. This preserves the ChromaDB foundation for future semantic upgrade (vector similarity) without requiring it now.

**Persistence**: controlled by constructor args, set from env vars at startup:

```
CACHE_BACKEND=memory   # default
CACHE_BACKEND=disk
CACHE_DIR=.cache/chromadb   # only used when CACHE_BACKEND=disk
```

### `/translate` endpoint changes

The cache check sits after the existing `source_lang == target_lang` early-return guard (identity copies are not stored). Check cache before hitting Ollama:

```python
hit = cache.get(request.source_lang, request.target_lang, request.code)
if hit:
    async def cached_response():
        yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
    return StreamingResponse(cached_response(), media_type="text/event-stream")
```

On cache miss: stream from Ollama as today, but accumulate `full_response` and call `cache.set(...)` after the stream completes.

### Cache hit in frontend

`useTranslation` already listens for `data.cached === true` and sets `isCached = true`. The "Cached" badge renders for free on a hit — no frontend changes needed.

### No cache invalidation

Hash-keyed exact match means changed code produces a different key. Stale entries are unreachable naturally. No TTL or eviction needed at this stage.

---

## Out of Scope (deferred)

- Preview/diff before refine replaces source — add later if single-pass quality is insufficient
- 3-pass review loop for refine — upgrade path if single-pass proves unreliable
- Vector similarity cache (semantic matching) — ChromaDB foundation is in place; upgrade by adding embeddings to `cache.py`
- Pinecone swap — same `TranslationCache` interface, different backend

---

## Files Changed

| File | Change |
|---|---|
| `backend/cache.py` | New — `TranslationCache` class |
| `backend/main.py` | Add `/refine` endpoint; extend `/translate` with cache; read `CACHE_BACKEND`/`CACHE_DIR` env vars at startup |
| `backend/pyproject.toml` | Add `chromadb` dependency |
| `frontend/src/hooks/useGeneration.ts` | Add `refine()` method |
| `frontend/src/components/PromptBar.tsx` | Add `hasSourceCode` prop, conditional button label |
| `frontend/src/App.tsx` | Pass `hasSourceCode`, route `handleGenerate` to refine vs generate |
