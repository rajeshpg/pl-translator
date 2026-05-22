# Agent-Based Code Generation Spec

## Overview

Replace the single-pass `/generate` endpoint with an agentic loop at `/agent/generate`. The same Ollama model (Qwen2.5-Coder) plays two roles — Generator and Reviewer — with distinct system prompts. The loop runs up to 3 iterations server-side, streaming progress events to the frontend. The frontend shows live pass status in the PromptBar and sets the left editor to the latest code after each iteration.

---

## Agent Loop & Data Flow

```
POST /agent/generate { prompt, source_lang }
        │
        ▼
┌─────────────────────────────────────────┐
│  Iteration 1..3                         │
│                                         │
│  Generator call (Ollama, non-streaming) │
│    system: GENERATOR_SYSTEM_PROMPT      │
│    user:   original prompt              │
│            + previous code (iter > 1)  │
│            + issues from reviewer       │
│    → accumulate full code string        │
│                                         │
│  Reviewer call (Ollama, non-streaming)  │
│    system: REVIEWER_SYSTEM_PROMPT       │
│    user:   the generated code           │
│    → parse {"ok":true} or              │
│            {"ok":false,"issues":[...]} │
│                                         │
│  SSE: {"event":"iteration","n":1,       │
│        "code":"...","issues":[...]}     │
│  (issues: [] on ok, [...] on failure)   │
│                                         │
│  if ok → break                          │
│  if not ok and n < 3 → next iteration  │
│  if not ok and n == 3 → break with     │
│    warnings                             │
└─────────────────────────────────────────┘
        │
        ▼
SSE: {"event":"done","code":"...","iterations":2}
```

Both Ollama calls are **non-streaming** internally (accumulated via `aiter_lines` until `done: true`). Only the SSE events to the frontend are streamed.

---

## System Prompts

**Generator:**
```
You are an expert programmer. Output ONLY the code with no explanation,
no markdown fences, no commentary. Write clean, idiomatic {source_lang} code.
```

**Reviewer:**
```
You are a code reviewer. Analyze the provided {source_lang} code for bugs,
syntax errors, incomplete logic, and style issues.
Respond with ONLY valid JSON — no prose, no markdown fences:
{"ok": true}
or
{"ok": false, "issues": ["issue 1", "issue 2"]}
```

---

## Generator User Prompt Construction

**First iteration:**
```
Write {source_lang} code for the following: {prompt}
```

**Subsequent iterations:**
```
Write {source_lang} code for the following: {prompt}

Your previous attempt had these issues:
- {issue 1}
- {issue 2}

Previous attempt:
{previous_code}

Fix the issues and output only the corrected code.
```

---

## Backend

### New file: `backend/agent.py`

Two functions, no FastAPI dependency:

```python
async def generate_code(
    prompt: str,
    source_lang: str,
    previous_code: str | None,
    issues: list[str],
) -> str
```
Calls Ollama `POST /api/generate` with generator system prompt. Accumulates all `response` chunks until `done: true`. Returns the full code string.

```python
async def review_code(
    code: str,
    source_lang: str,
) -> dict  # {"ok": bool, "issues": list[str]}
```
Calls Ollama with reviewer system prompt. Parses the accumulated response as JSON. On parse failure returns `{"ok": False, "issues": ["reviewer parse error"]}`.

### New endpoint: `POST /agent/generate` in `backend/main.py`

Uses existing `GenerateRequest` model (`prompt: str`, `source_lang: str = Field(min_length=1)`).

Returns `StreamingResponse` with `media_type="text/event-stream"`.

SSE event format:
```
data: {"event": "iteration", "n": 1, "code": "...", "issues": []}
data: {"event": "done", "code": "...", "iterations": 1}
data: {"event": "done", "code": "...", "iterations": 3, "warnings": ["max iterations reached"]}
data: {"event": "error", "error": "..."}
```

### New file: `backend/tests/test_agent.py`

Tests for `generate_code` and `review_code` in isolation with mocked httpx. Tests for the `/agent/generate` endpoint via `AsyncClient`.

---

## Frontend

### `frontend/src/hooks/useGeneration.ts`

New state: `iterationCount: number` (default 0), `issues: string[]` (default []).

Parse new SSE event types:
- `data.event === "iteration"` → set `output` to `data.code`, set `iterationCount` to `data.n`, set `issues` to `data.issues`
- `data.event === "done"` → set `output` to `data.code`, set `isGenerating` to false, set `issues` to [] on success or keep if warnings present
- `data.event === "error"` → set `error`, set `isGenerating` to false

Return: `{ generate, output, isGenerating, error, iterationCount, issues }`

Fetch target: `/api/agent/generate` (replaces `/api/generate`).

### `frontend/src/components/PromptBar.tsx`

Accept new props: `iterationCount: number`.

Progress label shown below the input when `isGenerating`:

| State | Label |
|-------|-------|
| `isGenerating && iterationCount === 0` | `"Generating…"` |
| `isGenerating && iterationCount === 1` | `"Reviewing… (pass 1/3)"` |
| `isGenerating && iterationCount === 2` | `"Refining… (pass 2/3)"` |
| `isGenerating && iterationCount === 3` | `"Reviewing… (pass 3/3)"` |

### `frontend/src/App.tsx`

Pass `iterationCount` from `useGeneration` down to `PromptBar`.

---

## Error Handling

| Scenario | Behaviour |
|----------|-----------|
| Reviewer returns malformed JSON | `{"ok": false, "issues": ["reviewer parse error"]}` — loop continues |
| Reviewer returns `ok: false` on iteration 3 | Stream `done` with best code + `{"warnings": ["max iterations reached"]}` |
| Ollama unavailable during generator call | Stream `{"event": "error", "error": "..."}`, abort loop |
| Ollama unavailable during reviewer call | Treat as `ok: true` — return code without review rather than fail entirely |
| Generator returns empty/whitespace code | Treat as `{"ok": false, "issues": ["generated empty output"]}`, retry |
| User re-submits while loop running | AbortController cancels in-flight Ollama calls; new agent run starts fresh |

---

## Files

| File | Action |
|------|--------|
| `backend/agent.py` | Create — `generate_code`, `review_code` |
| `backend/tests/test_agent.py` | Create — unit + integration tests |
| `backend/main.py` | Add `POST /agent/generate` endpoint |
| `backend/tests/test_main.py` | Add tests for `/agent/generate` |
| `frontend/src/hooks/useGeneration.ts` | Add `iterationCount`, `issues`; parse new events; change fetch target |
| `frontend/src/hooks/useGeneration.test.ts` | Add tests for new event parsing |
| `frontend/src/components/PromptBar.tsx` | Accept `iterationCount`, show progress label |
| `frontend/src/components/PromptBar.test.tsx` | Add tests for progress label states |
| `frontend/src/App.tsx` | Pass `iterationCount` to PromptBar |

---

## Out of Scope

- Switching to LangChain for the loop orchestration (raw httpx is sufficient)
- Showing the reviewer's critique text to the user (only the progress label is shown)
- Per-issue inline annotations in the code editor
- Configurable max iterations (hardcoded at 3)
- Using a different model for the reviewer role
