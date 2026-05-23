# Code Translator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Build a working web app where users select source and target programming languages, write code in a left editor, and see a streaming LLM-powered translation in the right editor.

**Architecture:** FastAPI backend streams Ollama responses as SSE to a React+TypeScript frontend. Vite dev server proxies `/api/*` to FastAPI at `localhost:8000`, rewriting the prefix. Both processes run independently.

**Tech Stack:** React 18, TypeScript, Vite, CodeMirror 6, FastAPI, uvicorn, httpx, Ollama (`hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest`), pytest, vitest, @testing-library/react

---

## File Map

```
pl-translator/
├── backend/
│   ├── main.py                   # FastAPI app + /translate SSE endpoint
│   ├── requirements.txt          # Python deps
│   └── tests/
│       └── test_main.py          # pytest async tests
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts            # proxy /api → localhost:8000
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx               # layout, state, wires components
│   │   ├── App.css               # full app styles
│   │   ├── types.ts              # Language type + LANGUAGES constant
│   │   ├── components/
│   │   │   ├── LanguageSelector.tsx
│   │   │   ├── LanguageSelector.test.tsx
│   │   │   ├── CodeEditor.tsx
│   │   │   └── CodeEditor.test.tsx
│   │   └── hooks/
│   │       ├── useDebounce.ts
│   │       ├── useDebounce.test.ts
│   │       ├── useTranslation.ts
│   │       └── useTranslation.test.ts
│   └── vitest.setup.ts
└── docs/
    └── superpowers/
        ├── specs/2026-05-22-code-translator-design.md
        └── plans/2026-05-22-code-translator.md
```

---

## Task 1: Backend scaffolding

**Files:**
- Create: `backend/requirements.txt`
- Create: `backend/tests/__init__.py`

- [x] **Step 1: Create backend directory and requirements**

```bash
mkdir -p backend/tests
touch backend/tests/__init__.py
```

Create `backend/requirements.txt`:

```
fastapi==0.115.0
uvicorn[standard]==0.32.0
httpx==0.27.2
pytest==8.3.3
pytest-asyncio==0.24.0
```

- [x] **Step 2: Create Python virtual environment and install deps**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Expected: all packages install without errors.

- [x] **Step 3: Commit**

```bash
git init
git add backend/requirements.txt backend/tests/__init__.py
git commit -m "chore: backend scaffolding with requirements"
```

---

## Task 2: FastAPI translate endpoint (TDD)

**Files:**
- Create: `backend/main.py`
- Create: `backend/tests/test_main.py`

- [x] **Step 1: Write failing tests**

Create `backend/tests/test_main.py`:

```python
import pytest
import json
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, AsyncMock, MagicMock

pytest_plugins = ["pytest_asyncio"]


@pytest.fixture
def app():
    from main import app
    return app


@pytest.mark.asyncio
async def test_translate_empty_code_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={
            "source_lang": "python",
            "target_lang": "javascript",
            "code": ""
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
            "source_lang": "python",
            "target_lang": "python",
            "code": "x = 1"
        })
    assert response.status_code == 200
    assert "x = 1" in response.text


@pytest.mark.asyncio
async def test_translate_ollama_unavailable_streams_error(app):
    import httpx

    async def mock_stream(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    with patch("httpx.AsyncClient.stream", side_effect=mock_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/translate", json={
                "source_lang": "python",
                "target_lang": "javascript",
                "code": "x = 1"
            })
    assert response.status_code == 200
    assert "error" in response.text.lower() or "unavailable" in response.text.lower()
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd backend
source .venv/bin/activate
python -m pytest tests/test_main.py -v
```

Expected: `ModuleNotFoundError: No module named 'main'` or similar — tests fail because `main.py` doesn't exist.

- [x] **Step 3: Implement main.py**

Create `backend/main.py`:

```python
import json
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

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
    source_lang: str
    target_lang: str
    code: str


@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    if request.source_lang == request.target_lang:
        async def same_lang():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(same_lang(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def stream_from_ollama():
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
                        if line:
                            yield f"data: {line}\n\n"
        except httpx.ConnectError:
            yield f"data: {json.dumps({'error': 'Ollama unavailable. Run: ollama serve'})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")
```

- [x] **Step 4: Run tests to verify they pass**

```bash
cd backend
source .venv/bin/activate
python -m pytest tests/test_main.py -v
```

Expected: all 4 tests PASS.

- [x] **Step 5: Verify dev server starts**

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload --port 8000
```

Expected: `Uvicorn running on http://127.0.0.1:8000`. Stop with Ctrl+C.

- [x] **Step 6: Commit**

```bash
git add backend/main.py backend/tests/test_main.py
git commit -m "feat: FastAPI translate endpoint with Ollama SSE streaming"
```

---

## Task 3: Frontend scaffolding

**Files:**
- Create: `frontend/` (Vite scaffold)
- Create: `frontend/vite.config.ts`
- Create: `frontend/vitest.setup.ts`

- [x] **Step 1: Scaffold Vite + React + TypeScript project**

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
```

Expected: `frontend/` directory created with `src/`, `index.html`, `package.json`.

- [x] **Step 2: Install runtime dependencies**

```bash
cd frontend
npm install codemirror @codemirror/state @codemirror/view @codemirror/language \
  @codemirror/lang-python @codemirror/lang-javascript @codemirror/lang-java \
  @codemirror/lang-cpp @codemirror/lang-rust @codemirror/legacy-modes \
  @codemirror/theme-one-dark
```

Expected: packages install without errors.

- [x] **Step 3: Install dev/test dependencies**

```bash
cd frontend
npm install -D vitest @vitest/ui jsdom \
  @testing-library/react @testing-library/jest-dom @testing-library/user-event
```

- [x] **Step 4: Configure vite.config.ts**

Replace `frontend/vite.config.ts` with:

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./vitest.setup.ts",
  },
});
```

- [x] **Step 5: Create vitest.setup.ts**

Create `frontend/vitest.setup.ts`:

```typescript
import "@testing-library/jest-dom";
```

- [x] **Step 6: Add test script to package.json**

In `frontend/package.json`, add to `"scripts"`:

```json
"test": "vitest run",
"test:watch": "vitest"
```

- [x] **Step 7: Commit**

```bash
cd ..
git add frontend/
git commit -m "chore: frontend Vite+React+TS scaffold with CodeMirror deps"
```

---

## Task 4: Shared types

**Files:**
- Create: `frontend/src/types.ts`

- [x] **Step 1: Create types.ts**

Create `frontend/src/types.ts`:

```typescript
export interface Language {
  id: string;
  label: string;
}

export const LANGUAGES: Language[] = [
  { id: "python", label: "Python" },
  { id: "typescript", label: "TypeScript" },
  { id: "javascript", label: "JavaScript" },
  { id: "java", label: "Java" },
  { id: "go", label: "Go" },
  { id: "rust", label: "Rust" },
  { id: "cpp", label: "C++" },
  { id: "csharp", label: "C#" },
  { id: "ruby", label: "Ruby" },
  { id: "swift", label: "Swift" },
  { id: "kotlin", label: "Kotlin" },
];
```

- [x] **Step 2: Commit**

```bash
git add frontend/src/types.ts
git commit -m "feat: shared Language type and LANGUAGES constant"
```

---

## Task 5: LanguageSelector component (TDD)

**Files:**
- Create: `frontend/src/components/LanguageSelector.tsx`
- Create: `frontend/src/components/LanguageSelector.test.tsx`

- [x] **Step 1: Write failing test**

Create `frontend/src/components/LanguageSelector.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { LanguageSelector } from "./LanguageSelector";

describe("LanguageSelector", () => {
  it("renders the label", () => {
    render(<LanguageSelector value="python" onChange={vi.fn()} label="From" />);
    expect(screen.getByText("From")).toBeInTheDocument();
  });

  it("shows the selected language", () => {
    render(<LanguageSelector value="python" onChange={vi.fn()} label="From" />);
    expect(screen.getByRole("combobox")).toHaveValue("python");
  });

  it("calls onChange with new value when selection changes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LanguageSelector value="python" onChange={onChange} label="To" />);
    await user.selectOptions(screen.getByRole("combobox"), "typescript");
    expect(onChange).toHaveBeenCalledWith("typescript");
  });
});
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test
```

Expected: `Cannot find module './LanguageSelector'` — test fails.

- [x] **Step 3: Implement LanguageSelector**

Create `frontend/src/components/LanguageSelector.tsx`:

```typescript
import { LANGUAGES } from "../types";

interface Props {
  value: string;
  onChange: (lang: string) => void;
  label: string;
}

export function LanguageSelector({ value, onChange, label }: Props) {
  return (
    <div className="language-selector">
      <label>{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {LANGUAGES.map((lang) => (
          <option key={lang.id} value={lang.id}>
            {lang.label}
          </option>
        ))}
      </select>
    </div>
  );
}
```

- [x] **Step 4: Run tests to verify they pass**

```bash
cd frontend
npm test
```

Expected: 3 tests PASS.

- [x] **Step 5: Commit**

```bash
git add frontend/src/components/LanguageSelector.tsx frontend/src/components/LanguageSelector.test.tsx
git commit -m "feat: LanguageSelector component"
```

---

## Task 6: useDebounce hook (TDD)

**Files:**
- Create: `frontend/src/hooks/useDebounce.ts`
- Create: `frontend/src/hooks/useDebounce.test.ts`

- [x] **Step 1: Write failing test**

Create `frontend/src/hooks/useDebounce.test.ts`:

```typescript
import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useDebounce } from "./useDebounce";

describe("useDebounce", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("returns initial value immediately", () => {
    const { result } = renderHook(() => useDebounce("hello", 500));
    expect(result.current).toBe("hello");
  });

  it("does not update before delay elapses", () => {
    const { result, rerender } = renderHook(
      ({ value }) => useDebounce(value, 500),
      { initialProps: { value: "hello" } }
    );
    rerender({ value: "world" });
    act(() => vi.advanceTimersByTime(300));
    expect(result.current).toBe("hello");
  });

  it("updates after delay elapses", () => {
    const { result, rerender } = renderHook(
      ({ value }) => useDebounce(value, 500),
      { initialProps: { value: "hello" } }
    );
    rerender({ value: "world" });
    act(() => vi.advanceTimersByTime(500));
    expect(result.current).toBe("world");
  });
});
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test
```

Expected: `Cannot find module './useDebounce'`.

- [x] **Step 3: Implement useDebounce**

Create `frontend/src/hooks/useDebounce.ts`:

```typescript
import { useState, useEffect } from "react";

export function useDebounce<T>(value: T, delay: number): T {
  const [debouncedValue, setDebouncedValue] = useState<T>(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedValue(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);

  return debouncedValue;
}
```

- [x] **Step 4: Run tests to verify they pass**

```bash
cd frontend
npm test
```

Expected: all 3 tests PASS.

- [x] **Step 5: Commit**

```bash
git add frontend/src/hooks/useDebounce.ts frontend/src/hooks/useDebounce.test.ts
git commit -m "feat: useDebounce hook"
```

---

## Task 7: useTranslation hook (TDD)

**Files:**
- Create: `frontend/src/hooks/useTranslation.ts`
- Create: `frontend/src/hooks/useTranslation.test.ts`

- [x] **Step 1: Write failing tests**

Create `frontend/src/hooks/useTranslation.test.ts`:

```typescript
import { renderHook, act, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useTranslation } from "./useTranslation";

describe("useTranslation", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    global.fetch = vi.fn();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("returns empty output and no loading for empty code", () => {
    const { result } = renderHook(() =>
      useTranslation("", "python", "typescript")
    );
    expect(result.current.output).toBe("");
    expect(result.current.isLoading).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("returns source code immediately when same language", async () => {
    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "python")
    );
    act(() => vi.advanceTimersByTime(800));
    await waitFor(() => {
      expect(result.current.output).toBe("x = 1");
    });
  });

  it("sets isLoading=true while fetch is in-flight", async () => {
    let resolveStream: () => void;
    const streamPromise = new Promise<void>((res) => { resolveStream = res; });

    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        await streamPromise;
        return { done: true, value: undefined };
      }),
    };
    const mockBody = { getReader: () => mockReader };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: mockBody,
    });

    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "typescript")
    );

    act(() => vi.advanceTimersByTime(800));
    await waitFor(() => expect(result.current.isLoading).toBe(true));

    resolveStream!();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
  });
});
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test
```

Expected: `Cannot find module './useTranslation'`.

- [x] **Step 3: Implement useTranslation**

Create `frontend/src/hooks/useTranslation.ts`:

```typescript
import { useState, useEffect, useRef } from "react";
import { useDebounce } from "./useDebounce";

export function useTranslation(code: string, sourceLang: string, targetLang: string) {
  const [output, setOutput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const debouncedCode = useDebounce(code, 800);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!debouncedCode.trim()) {
      setOutput("");
      setError(null);
      return;
    }

    if (sourceLang === targetLang) {
      setOutput(debouncedCode);
      setError(null);
      return;
    }

    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsLoading(true);
    setError(null);
    setOutput("");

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

  return { output, isLoading, error };
}
```

- [x] **Step 4: Run all tests to verify they pass**

```bash
cd frontend
npm test
```

Expected: all 9 tests PASS (3 LanguageSelector + 3 useDebounce + 3 useTranslation).

- [x] **Step 5: Commit**

```bash
git add frontend/src/hooks/useTranslation.ts frontend/src/hooks/useTranslation.test.ts
git commit -m "feat: useTranslation hook with SSE streaming and debounce"
```

---

## Task 8: CodeEditor component

**Files:**
- Create: `frontend/src/components/CodeEditor.tsx`
- Create: `frontend/src/components/CodeEditor.test.tsx`

- [x] **Step 1: Write failing test**

Create `frontend/src/components/CodeEditor.test.tsx`:

```typescript
import { render } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { CodeEditor } from "./CodeEditor";

// CodeMirror creates a DOM-based editor; verify it mounts without error
describe("CodeEditor", () => {
  it("renders without crashing for python", () => {
    const { container } = render(
      <CodeEditor value="x = 1" onChange={vi.fn()} language="python" readOnly={false} />
    );
    expect(container.firstChild).toBeTruthy();
  });

  it("renders in readOnly mode without crashing", () => {
    const { container } = render(
      <CodeEditor value="x = 1" onChange={vi.fn()} language="typescript" readOnly={true} />
    );
    expect(container.firstChild).toBeTruthy();
  });
});
```

- [x] **Step 2: Run tests to verify they fail**

```bash
cd frontend
npm test
```

Expected: `Cannot find module './CodeEditor'`.

- [x] **Step 3: Implement CodeEditor**

Create `frontend/src/components/CodeEditor.tsx`:

```typescript
import { useEffect, useRef } from "react";
import { EditorView, basicSetup } from "codemirror";
import { EditorState } from "@codemirror/state";
import { python } from "@codemirror/lang-python";
import { javascript } from "@codemirror/lang-javascript";
import { java } from "@codemirror/lang-java";
import { cpp } from "@codemirror/lang-cpp";
import { rust } from "@codemirror/lang-rust";
import { StreamLanguage } from "@codemirror/language";
import { go } from "@codemirror/legacy-modes/mode/go";
import { oneDark } from "@codemirror/theme-one-dark";

function getLangExtension(lang: string) {
  switch (lang) {
    case "python":     return python();
    case "typescript": return javascript({ typescript: true });
    case "javascript": return javascript();
    case "java":       return java();
    case "cpp":
    case "csharp":     return cpp();
    case "rust":       return rust();
    case "go":         return StreamLanguage.define(go);
    default:           return javascript();
  }
}

interface Props {
  value: string;
  onChange: (value: string) => void;
  language: string;
  readOnly: boolean;
}

export function CodeEditor({ value, onChange, language, readOnly }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const onChangeRef = useRef(onChange);
  const skipUpdate = useRef(false);

  onChangeRef.current = onChange;

  // Recreate editor when language or readOnly changes
  useEffect(() => {
    if (!containerRef.current) return;

    viewRef.current?.destroy();

    const view = new EditorView({
      state: EditorState.create({
        doc: value,
        extensions: [
          basicSetup,
          getLangExtension(language),
          oneDark,
          EditorView.editable.of(!readOnly),
          EditorView.updateListener.of((update) => {
            if (update.docChanged && !skipUpdate.current) {
              onChangeRef.current(update.state.doc.toString());
            }
          }),
        ],
      }),
      parent: containerRef.current,
    });

    viewRef.current = view;
    return () => {
      view.destroy();
      viewRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, readOnly]);

  // Sync external value changes (e.g., streaming output tokens)
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current === value) return;

    skipUpdate.current = true;
    view.dispatch({
      changes: { from: 0, to: current.length, insert: value },
    });
    skipUpdate.current = false;
  }, [value]);

  return <div ref={containerRef} className="code-editor" />;
}
```

- [x] **Step 4: Run all tests to verify they pass**

```bash
cd frontend
npm test
```

Expected: all 11 tests PASS.

- [x] **Step 5: Commit**

```bash
git add frontend/src/components/CodeEditor.tsx frontend/src/components/CodeEditor.test.tsx
git commit -m "feat: CodeEditor with CodeMirror 6, dynamic language, external value sync"
```

---

## Task 9: App layout and styles

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/App.css`
- Modify: `frontend/src/main.tsx`
- Modify: `frontend/index.html`

- [x] **Step 1: Replace App.tsx**

Replace the entire contents of `frontend/src/App.tsx`:

```typescript
import { useState } from "react";
import { LanguageSelector } from "./components/LanguageSelector";
import { CodeEditor } from "./components/CodeEditor";
import { useTranslation } from "./hooks/useTranslation";
import "./App.css";

function App() {
  const [sourceLang, setSourceLang] = useState("python");
  const [targetLang, setTargetLang] = useState("typescript");
  const [sourceCode, setSourceCode] = useState("");

  const { output, isLoading, error } = useTranslation(sourceCode, sourceLang, targetLang);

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

- [x] **Step 2: Replace App.css**

Replace the entire contents of `frontend/src/App.css`:

```css
*,
*::before,
*::after {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html,
body,
#root {
  height: 100%;
  overflow: hidden;
}

body {
  background: #1a1a2e;
  color: #e0e0e0;
  font-family: system-ui, -apple-system, sans-serif;
}

.app {
  display: flex;
  flex-direction: column;
  height: 100%;
}

/* ── Header ── */
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 24px;
  background: #16213e;
  border-bottom: 1px solid #0f3460;
  flex-shrink: 0;
}

.title {
  font-size: 1.1rem;
  font-weight: 700;
  color: #e94560;
  letter-spacing: 0.05em;
}

.selectors {
  display: flex;
  align-items: center;
  gap: 16px;
}

.arrow {
  font-size: 1.4rem;
  color: #e94560;
  line-height: 1;
}

/* ── Language selector ── */
.language-selector {
  display: flex;
  align-items: center;
  gap: 8px;
}

.language-selector label {
  font-size: 0.8rem;
  color: #8888a8;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.language-selector select {
  background: #0f3460;
  color: #e0e0e0;
  border: 1px solid #1a4a7a;
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 0.9rem;
  cursor: pointer;
  outline: none;
  transition: border-color 0.15s;
}

.language-selector select:focus {
  border-color: #e94560;
}

/* ── Editors ── */
.editors {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.editor-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  position: relative;
  border-right: 1px solid #0f3460;
  overflow: hidden;
  min-width: 0;
}

.editor-panel.output-panel {
  border-right: none;
}

.code-editor {
  flex: 1;
  overflow: auto;
  height: 100%;
}

.code-editor .cm-editor {
  height: 100%;
}

.code-editor .cm-scroller {
  overflow: auto;
}

/* ── Status overlays ── */
.status {
  position: absolute;
  top: 8px;
  right: 12px;
  z-index: 10;
  padding: 3px 12px;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 500;
  pointer-events: none;
}

.status.loading {
  background: #0f3460;
  color: #60a8e0;
}

.status.error {
  background: #3d1515;
  color: #e06060;
  max-width: 300px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
```

- [x] **Step 3: Replace index.css with empty file to avoid style conflicts**

Replace `frontend/src/index.css` with:

```css
/* reset handled in App.css */
```

- [x] **Step 4: Update index.html title**

Edit `frontend/index.html` — change the `<title>` tag:

```html
<title>Code Translator</title>
```

- [x] **Step 5: Commit**

```bash
git add frontend/src/App.tsx frontend/src/App.css frontend/src/index.css frontend/index.html
git commit -m "feat: App layout with side-by-side editors, header, and styles"
```

---

## Task 10: Smoke test end-to-end

**Files:** none created, verify running app

- [x] **Step 1: Start the backend**

In terminal 1:

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload --port 8000
```

Expected: `Application startup complete.`

- [x] **Step 2: Start the frontend dev server**

In terminal 2:

```bash
cd frontend
npm run dev
```

Expected: `Local: http://localhost:5173/`

- [x] **Step 3: Test translation flow**

Open `http://localhost:5173` in a browser.

1. Confirm two side-by-side code editors appear with a dark theme
2. Confirm language dropdowns ("From" and "To") are visible in the header
3. Select **Python** → **TypeScript**
4. Type the following in the left editor:

```python
def add(a, b):
    return a + b

result = add(3, 4)
print(result)
```

5. Wait ~1 second for debounce — confirm "Translating…" badge appears on the right panel
6. Confirm TypeScript code streams into the right editor
7. Change "To" language to **Java** — confirm the right editor clears and re-translates
8. Clear the left editor — confirm the right editor clears too

- [x] **Step 4: Test error handling**

Stop the backend (Ctrl+C in terminal 1), then type new code in the left editor.

Expected: after ~1s debounce, the error status badge shows "Server error: …" or "Ollama unavailable."

Restart the backend — error clears on next translation.

- [x] **Step 5: Run all frontend tests one final time**

```bash
cd frontend
npm test
```

Expected: all 11 tests PASS.

- [x] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: working code translator with React + FastAPI + Ollama streaming"
```
