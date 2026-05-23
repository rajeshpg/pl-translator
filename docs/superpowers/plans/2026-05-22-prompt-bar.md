# Prompt Bar — Code Generation Feature Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add a full-width prompt bar above the editors where users type a natural language code request; the app detects the language from the prompt, streams generated code into the left editor via a new `/generate` backend endpoint, then automatically triggers the existing translation pipeline once generation completes.

**Architecture:** A new `detectLanguage` utility scans the prompt for known language names using word-boundary regex. A new `useGeneration` hook calls `POST /api/generate` and streams tokens into `sourceCode` state. `useTranslation` is gated by a new `isGenerating` flag so translation only fires after generation finishes. App.tsx wires the three together — no new state management library needed.

**Tech Stack:** React/TypeScript (existing), FastAPI (existing), Ollama SSE streaming (existing), Vitest + Testing Library (existing), pytest (existing)

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `frontend/src/utils/detectLanguage.ts` | Create | Pure function: scan prompt for known language labels, return language `id` or `null` |
| `frontend/src/utils/detectLanguage.test.ts` | Create | Unit tests for `detectLanguage` |
| `frontend/src/hooks/useGeneration.ts` | Create | SSE streaming hook for `POST /api/generate` |
| `frontend/src/hooks/useGeneration.test.ts` | Create | Unit tests for `useGeneration` |
| `frontend/src/hooks/useTranslation.ts` | Modify | Add `isGenerating: boolean` param (default `false`), skip fetch when `true` |
| `frontend/src/hooks/useTranslation.test.ts` | Modify | Add test: skips fetch when `isGenerating=true` |
| `frontend/src/components/PromptBar.tsx` | Create | Input + dynamic "Generate in X →" button |
| `frontend/src/components/PromptBar.test.tsx` | Create | Unit tests for `PromptBar` |
| `frontend/src/App.css` | Modify | Add `.prompt-bar`, `.prompt-input`, `.prompt-button` styles |
| `frontend/src/App.tsx` | Modify | Mount `PromptBar`, wire `useGeneration` → `sourceCode`, pass `isGenerating` to `useTranslation` |
| `backend/main.py` | Modify | Add `POST /generate` endpoint |
| `backend/tests/test_main.py` | Modify | Add 3 tests for `/generate` |

---

## Task 1: detectLanguage utility (TDD)

**Files:**
- Create: `frontend/src/utils/detectLanguage.ts`
- Create: `frontend/src/utils/detectLanguage.test.ts`

- [x] **Step 1: Write the failing tests**

Create `frontend/src/utils/detectLanguage.test.ts`:

```typescript
import { describe, it, expect } from "vitest";
import { detectLanguage } from "./detectLanguage";

describe("detectLanguage", () => {
  it("returns null when no language is mentioned", () => {
    expect(detectLanguage("write a fibonacci function")).toBeNull();
  });

  it("detects Java", () => {
    expect(detectLanguage("write fibonacci in Java")).toBe("java");
  });

  it("detects TypeScript", () => {
    expect(detectLanguage("write a sorting function in TypeScript")).toBe("typescript");
  });

  it("does not match Java inside JavaScript", () => {
    expect(detectLanguage("write JavaScript code")).toBe("javascript");
  });

  it("detects C++ with special characters", () => {
    expect(detectLanguage("binary search in C++")).toBe("cpp");
  });

  it("is case-insensitive", () => {
    expect(detectLanguage("write fibonacci in java")).toBe("java");
  });

  it("detects Go as a standalone word", () => {
    expect(detectLanguage("write a goroutine example in Go")).toBe("go");
  });

  it("detects Rust", () => {
    expect(detectLanguage("implement a linked list in Rust")).toBe("rust");
  });
});
```

- [x] **Step 2: Run to verify they fail**

```bash
cd frontend && npm test -- --run utils/detectLanguage
```

Expected: 8 failures — `Cannot find module './detectLanguage'`

- [x] **Step 3: Implement detectLanguage.ts**

Create `frontend/src/utils/detectLanguage.ts`:

```typescript
import { LANGUAGES } from "../types";

function escapeRegex(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildPattern(label: string): RegExp {
  const escaped = escapeRegex(label);
  // Labels ending in non-word chars (C++, C#) don't get a trailing \b
  const trailingBoundary = /\w$/.test(label) ? "\\b" : "";
  return new RegExp(`\\b${escaped}${trailingBoundary}`, "i");
}

export function detectLanguage(prompt: string): string | null {
  for (const lang of LANGUAGES) {
    if (buildPattern(lang.label).test(prompt)) {
      return lang.id;
    }
  }
  return null;
}
```

> Note: LANGUAGES is ordered `[python, typescript, javascript, java, ...]` in `types.ts`. TypeScript and JavaScript are checked before Java, so "JavaScript" matches `javascript` before the `\bJava\b` pattern fires.

- [x] **Step 4: Run to verify they pass**

```bash
cd frontend && npm test -- --run utils/detectLanguage
```

Expected: 8 passed.

- [x] **Step 5: Commit**

```bash
git add frontend/src/utils/detectLanguage.ts frontend/src/utils/detectLanguage.test.ts
git commit -m "feat: add detectLanguage utility with word-boundary regex matching"
```

---

## Task 2: useGeneration hook (TDD)

**Files:**
- Create: `frontend/src/hooks/useGeneration.ts`
- Create: `frontend/src/hooks/useGeneration.test.ts`

- [x] **Step 1: Write the failing tests**

Create `frontend/src/hooks/useGeneration.test.ts`:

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

  it("starts with empty output, not generating, no error", () => {
    const { result } = renderHook(() => useGeneration());
    expect(result.current.output).toBe("");
    expect(result.current.isGenerating).toBe(false);
    expect(result.current.error).toBeNull();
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

  it("accumulates streamed tokens into output", async () => {
    const chunks = [
      `data: ${JSON.stringify({ response: "public ", done: false })}\n`,
      `data: ${JSON.stringify({ response: "class Fib {}", done: true })}\n`,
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
      result.current.generate("fibonacci class", "java");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("public class Fib {}");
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

- [x] **Step 2: Run to verify they fail**

```bash
cd frontend && npm test -- --run hooks/useGeneration
```

Expected: 4 failures — `Cannot find module './useGeneration'`

- [x] **Step 3: Implement useGeneration.ts**

Create `frontend/src/hooks/useGeneration.ts`:

```typescript
import { useState, useRef } from "react";

export function useGeneration() {
  const [output, setOutput] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const generate = (prompt: string, sourceLang: string) => {
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsGenerating(true);
    setError(null);
    setOutput("");

    const run = async () => {
      try {
        const response = await fetch("/api/generate", {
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
              if (data.error) {
                setError(data.error);
                return;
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
        setIsGenerating(false);
      }
    };

    run();
  };

  return { generate, output, isGenerating, error };
}
```

- [x] **Step 4: Run to verify they pass**

```bash
cd frontend && npm test -- --run hooks/useGeneration
```

Expected: 4 passed.

- [x] **Step 5: Commit**

```bash
git add frontend/src/hooks/useGeneration.ts frontend/src/hooks/useGeneration.test.ts
git commit -m "feat: add useGeneration hook for streaming code generation"
```

---

## Task 3: Gate useTranslation on isGenerating (TDD)

**Files:**
- Modify: `frontend/src/hooks/useTranslation.ts`
- Modify: `frontend/src/hooks/useTranslation.test.ts`

- [x] **Step 1: Write the failing test**

Add to `frontend/src/hooks/useTranslation.test.ts` (inside the `describe` block, after existing tests):

```typescript
  it("skips fetch when isGenerating is true", async () => {
    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "typescript", true)
    );
    await act(async () => {
      vi.advanceTimersByTime(800);
    });
    expect(global.fetch).not.toHaveBeenCalled();
    expect(result.current.isLoading).toBe(false);
  });
```

- [x] **Step 2: Run to verify it fails**

```bash
cd frontend && npm test -- --run hooks/useTranslation
```

Expected: 1 failure — the new test fails because `useTranslation` currently calls fetch regardless.

- [x] **Step 3: Update useTranslation.ts**

Replace `frontend/src/hooks/useTranslation.ts`:

```typescript
import { useState, useEffect, useRef } from "react";
import { useDebounce } from "./useDebounce";

export function useTranslation(
  code: string,
  sourceLang: string,
  targetLang: string,
  isGenerating: boolean = false,
) {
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

    if (isGenerating) return;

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
  }, [debouncedCode, sourceLang, targetLang, isGenerating]);

  return { output, isLoading, error, isCached };
}
```

- [x] **Step 4: Run all useTranslation tests**

```bash
cd frontend && npm test -- --run hooks/useTranslation
```

Expected: 4 passed (3 existing + 1 new).

- [x] **Step 5: Commit**

```bash
git add frontend/src/hooks/useTranslation.ts frontend/src/hooks/useTranslation.test.ts
git commit -m "feat: gate useTranslation on isGenerating to prevent mid-generation translation"
```

---

## Task 4: PromptBar component (TDD)

**Files:**
- Create: `frontend/src/components/PromptBar.tsx`
- Create: `frontend/src/components/PromptBar.test.tsx`
- Modify: `frontend/src/App.css`

- [x] **Step 1: Write the failing tests**

Create `frontend/src/components/PromptBar.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { PromptBar } from "./PromptBar";

const defaultProps = {
  prompt: "",
  onPromptChange: vi.fn(),
  sourceLang: "python",
  isGenerating: false,
  onGenerate: vi.fn(),
};

describe("PromptBar", () => {
  it("renders an input and a button", () => {
    render(<PromptBar {...defaultProps} />);
    expect(screen.getByRole("textbox")).toBeInTheDocument();
    expect(screen.getByRole("button")).toBeInTheDocument();
  });

  it("button shows source lang label when no language detected in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Python →");
  });

  it("button shows detected language label when language found in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Java →");
  });

  it("button is disabled when prompt is empty", () => {
    render(<PromptBar {...defaultProps} prompt="" />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("button is disabled when isGenerating is true", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" isGenerating={true} />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("button shows Generating… when isGenerating is true", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} />);
    expect(screen.getByRole("button")).toHaveTextContent("Generating…");
  });

  it("calls onGenerate with detected lang id on button click", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" onGenerate={onGenerate} />);
    await user.click(screen.getByRole("button"));
    expect(onGenerate).toHaveBeenCalledWith("java");
  });

  it("calls onGenerate with null when no language detected", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci" onGenerate={onGenerate} />);
    await user.click(screen.getByRole("button"));
    expect(onGenerate).toHaveBeenCalledWith(null);
  });

  it("calls onGenerate on Enter key press", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" onGenerate={onGenerate} />);
    await user.type(screen.getByRole("textbox"), "{Enter}");
    expect(onGenerate).toHaveBeenCalledWith("java");
  });

  it("does not call onGenerate on Enter when prompt is empty", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="" onGenerate={onGenerate} />);
    await user.type(screen.getByRole("textbox"), "{Enter}");
    expect(onGenerate).not.toHaveBeenCalled();
  });
});
```

- [x] **Step 2: Run to verify they fail**

```bash
cd frontend && npm test -- --run components/PromptBar
```

Expected: 10 failures — `Cannot find module './PromptBar'`

- [x] **Step 3: Implement PromptBar.tsx**

Create `frontend/src/components/PromptBar.tsx`:

```typescript
import { LANGUAGES } from "../types";
import { detectLanguage } from "../utils/detectLanguage";

interface PromptBarProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  sourceLang: string;
  isGenerating: boolean;
  onGenerate: (detectedLang: string | null) => void;
}

export function PromptBar({
  prompt,
  onPromptChange,
  sourceLang,
  isGenerating,
  onGenerate,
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
    </div>
  );
}
```

- [x] **Step 4: Run to verify they pass**

```bash
cd frontend && npm test -- --run components/PromptBar
```

Expected: 10 passed.

- [x] **Step 5: Add PromptBar styles to App.css**

Append to the end of `frontend/src/App.css`:

```css
/* ── Prompt bar ── */
.prompt-bar {
  display: flex;
  gap: 8px;
  padding: 10px 24px;
  background: #16213e;
  border-bottom: 1px solid #0f3460;
  flex-shrink: 0;
}

.prompt-input {
  flex: 1;
  background: #0f3460;
  color: #e0e0e0;
  border: 1px solid #1a4a7a;
  border-radius: 6px;
  padding: 8px 12px;
  font-size: 0.9rem;
  outline: none;
  transition: border-color 0.15s;
}

.prompt-input:focus {
  border-color: #e94560;
}

.prompt-input::placeholder {
  color: #8888a8;
}

.prompt-input:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.prompt-button {
  background: #e94560;
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 8px 16px;
  font-size: 0.9rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: opacity 0.15s;
}

.prompt-button:hover:not(:disabled) {
  opacity: 0.85;
}

.prompt-button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
```

- [x] **Step 6: Commit**

```bash
git add frontend/src/components/PromptBar.tsx frontend/src/components/PromptBar.test.tsx frontend/src/App.css
git commit -m "feat: add PromptBar component with language detection and dynamic button label"
```

---

## Task 5: Backend /generate endpoint (TDD)

**Files:**
- Modify: `backend/main.py`
- Modify: `backend/tests/test_main.py`

- [x] **Step 1: Write the failing tests**

Append to `backend/tests/test_main.py` (after existing tests):

```python
@pytest.mark.asyncio
async def test_generate_empty_prompt_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/generate", json={
            "prompt": "",
            "source_lang": "java",
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_generate_missing_source_lang_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/generate", json={"prompt": "fibonacci"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_generate_ollama_unavailable_streams_error(app):
    import httpx as _httpx

    class _FailingContextManager:
        async def __aenter__(self):
            raise _httpx.ConnectError("connection refused")

        async def __aexit__(self, *args):
            pass

    def mock_stream(*args, **kwargs):
        return _FailingContextManager()

    with patch("httpx.AsyncClient.stream", mock_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/generate", json={
                "prompt": "fibonacci",
                "source_lang": "java",
            })
    assert response.status_code == 200
    assert "error" in response.text.lower()
```

- [x] **Step 2: Run to verify they fail**

```bash
cd backend && uv run pytest tests/test_main.py::test_generate_empty_prompt_returns_400 tests/test_main.py::test_generate_missing_source_lang_returns_422 tests/test_main.py::test_generate_ollama_unavailable_streams_error -v
```

Expected: 3 failures — `404 Not Found` (endpoint does not exist yet).

- [x] **Step 3: Add /generate to main.py**

Add after the `TranslateRequest` class and before `_log_metrics` in `backend/main.py`:

```python
class GenerateRequest(BaseModel):
    prompt: str
    source_lang: str = Field(min_length=1)
```

Add after the `_log_metrics` function (before the `@app.post("/translate")` route):

```python
GENERATE_SYSTEM_PROMPT = (
    "You are an expert programmer. "
    "Output ONLY the code with no explanation, no markdown fences, no commentary. "
    "Write clean, idiomatic code in the target language."
)


@app.post("/generate")
async def generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    prompt = f"Write {request.source_lang} code for the following: {request.prompt}"

    async def stream_from_ollama():
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": MODEL, "prompt": prompt, "system": GENERATE_SYSTEM_PROMPT, "stream": True},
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
                            if chunk.get("done"):
                                _log_metrics(chunk, "generate", request.source_lang)
                        except json.JSONDecodeError:
                            pass
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")
```

- [x] **Step 4: Run all backend tests**

```bash
cd backend && uv run pytest tests/ -v
```

Expected: all existing tests + 3 new = **11 passed** (or 9 if translation cache plan hasn't been implemented yet — count will vary).

- [x] **Step 5: Commit**

```bash
git add backend/main.py backend/tests/test_main.py
git commit -m "feat: add POST /generate endpoint for LLM code generation streaming"
```

---

## Task 6: Wire App.tsx

**Files:**
- Modify: `frontend/src/App.tsx`

> This task has no unit test (App.tsx is the integration point). Verify manually by running the dev server.

- [x] **Step 1: Replace App.tsx**

Replace `frontend/src/App.tsx`:

```tsx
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

  const { generate, output: generatedCode, isGenerating, error: genError } = useGeneration();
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
    if (detectedLang) {
      setSourceLang(detectedLang);
    }
    generate(prompt, detectedLang ?? sourceLang);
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

- [x] **Step 2: Run full frontend test suite**

```bash
cd frontend && npm test -- --run
```

Expected: all tests pass.

- [x] **Step 3: Start dev servers and verify manually**

In one terminal:
```bash
cd backend && uv run uvicorn main:app --reload --port 8000
```

In another terminal:
```bash
cd frontend && npm run dev
```

Open `http://localhost:5173` and verify:
1. Prompt bar appears between header and editors
2. Typing "write fibonacci in Java" changes button to "Generate in Java →"
3. Typing "write bubble sort" keeps button as "Generate in Python →" (default)
4. Clicking Generate streams code into the left editor
5. After generation, translation automatically streams into the right editor
6. Source language selector updates to "Java" when Java is detected

- [x] **Step 4: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "feat: wire PromptBar and useGeneration into App with isGenerating translation gate"
```

---

## Self-Review

**Spec coverage:**
- Full-width prompt bar above editors → Task 4 (`PromptBar`) + Task 6 (`App.tsx` layout)
- Language detection via client-side regex → Task 1 (`detectLanguage`)
- Dynamic button label "Generate in X →" → Task 4 (`PromptBar`, `effectiveLangLabel`)
- Prompt overrides source selector → Task 6 (`handleGenerate` sets `sourceLang`)
- Streams code into left editor → Task 2 (`useGeneration` + Task 6 `useEffect` → `setSourceCode`)
- Translation blocked during generation → Task 3 (`isGenerating` gate in `useTranslation`)
- Translation auto-fires after generation → Task 3 (effect re-runs when `isGenerating` flips false)
- Prompt stays filled after generation → Task 6 (`prompt` state not cleared)
- Empty prompt disables button → Task 4 (`disabled = !prompt.trim() || isGenerating`)
- Enter key submits (same conditions as button) → Task 4 (`handleKeyDown`)
- Ollama unavailable surfaces error → Task 2 (`useGeneration` error state) + Task 6 (renders `genError`)
- New `/generate` backend endpoint → Task 5

**Placeholder scan:** No TBDs or vague "handle errors" instructions. Every step has exact code.

**Type consistency:**
- `useGeneration` returns `{ generate, output, isGenerating, error }` — used identically in Task 6
- `PromptBar` props `{ prompt, onPromptChange, sourceLang, isGenerating, onGenerate }` — matches Task 6 usage
- `detectLanguage(prompt: string): string | null` — return type matches `onGenerate(detectedLang: string | null)` in PromptBar and `handleGenerate` in App.tsx
- `useTranslation` 4th param `isGenerating: boolean = false` — backward-compatible with existing 3-arg call sites in tests
