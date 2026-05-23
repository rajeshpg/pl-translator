# UI Redesign — Panel Headers & Visual Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the disconnected header language selectors and floating status badges with panel headers, add ghost skeleton empty states, and add a Copy button to the output panel.

**Architecture:** A new `EditorPanel` component encapsulates the panel header (label + status badge + language selector + action buttons) and the code area (ghost skeleton overlay + CodeMirror editor). `App.tsx` drops its raw editor markup in favour of two `<EditorPanel>` calls. CSS is updated in-place — no new files for styling.

**Tech Stack:** React 19, TypeScript, CodeMirror 6, Vitest + Testing Library, CSS custom properties

---

### Task 1: Update App.css

**Files:**
- Modify: `frontend/src/App.css`

- [ ] **Step 1: Replace the Editors and Status sections**

Find the `/* ── Editors ── */` block through the end of `/* ── Status overlays ── */` and replace with:

```css
/* ── Editors ── */
.editors {
  display: flex;
  flex: 1;
  overflow: hidden;
  padding: 0 24px 16px;
}

.editor-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
  border-right: 1px solid #0f3460;
}

.editor-panel.source-panel {
  border-left: 1px solid #0f3460;
}

.editor-panel.output-panel {
  border-right: 1px solid #0f3460;
}

/* ── Panel header ── */
.editor-panel-header {
  background: #131c32;
  border-bottom: 1px solid #0f3460;
  padding: 6px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}

.panel-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.panel-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.panel-label {
  font-size: 0.7rem;
  color: #556080;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  font-weight: 600;
}

.panel-lang-select {
  background: #0f3460;
  color: #c0c8e0;
  border: 1px solid #1a4a7a;
  border-radius: 5px;
  padding: 3px 8px;
  font-size: 0.8rem;
  font-weight: 500;
  cursor: pointer;
  outline: none;
  transition: border-color 0.15s;
}

.panel-lang-select:focus {
  border-color: #e94560;
}

/* ── Status badge (inline in output panel header) ── */
@keyframes status-pulse {
  0%   { opacity: 1; }
  50%  { opacity: 0.5; }
  100% { opacity: 1; }
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.7rem;
  font-weight: 600;
}

.status-badge.loading {
  background: #0a2040;
  color: #4a90d0;
  border: 1px solid #1a4a7a;
  animation: status-pulse 1.8s ease-in-out infinite;
}

.status-badge.cached {
  background: #0a2a1a;
  color: #3ab870;
  border: 1px solid #1a5a30;
}

.status-badge.error {
  background: #2a0a0a;
  color: #d04040;
  border: 1px solid #5a1a1a;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  flex-shrink: 0;
}

.status-dot.loading { background: #4a90d0; }
.status-dot.cached  { background: #3ab870; }
.status-dot.error   { background: #d04040; }

/* ── Copy button ── */
.copy-btn {
  background: transparent;
  border: 1px solid #1a3060;
  color: #6688aa;
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 0.75rem;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}

.copy-btn:hover:not(:disabled) {
  border-color: #e94560;
  color: #e94560;
}

.copy-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

/* ── Code area + ghost skeleton ── */
.editor-code-area {
  flex: 1;
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.code-editor {
  flex: 1;
  overflow: auto;
  min-height: 0;
}

.code-editor .cm-editor {
  height: 100%;
}

.code-editor .cm-scroller {
  overflow: auto;
}

@keyframes ghost-shimmer {
  0%   { opacity: 0.4; }
  50%  { opacity: 0.85; }
  100% { opacity: 0.4; }
}

.ghost-skeleton {
  position: absolute;
  inset: 0;
  padding: 10px 14px;
  pointer-events: none;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ghost-line {
  height: 11px;
  border-radius: 3px;
  background: linear-gradient(90deg, #1a2540 0%, #1e2e4a 50%, #1a2540 100%);
  opacity: 0.4;
}

.ghost-line.shimmer {
  animation: ghost-shimmer 1.8s ease-in-out infinite;
}
```

- [ ] **Step 2: Remove `.selectors` and `.arrow` from the Header block**

Find and delete these two rules (they are replaced by the panel Source/Output labels):

```css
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
```

- [ ] **Step 3: Add `.shortcut-hint` and update `.editor-clear-btn` in the Header block**

After the `.title` rule, add:

```css
.shortcut-hint {
  font-size: 0.75rem;
  color: #444;
}
```

Replace the existing `.editor-clear-btn` rule (it had `position: absolute`) with an inline-safe version:

```css
/* ── Clear buttons ── */
.editor-clear-btn {
  background: transparent;
  border: none;
  color: #8888a8;
  cursor: pointer;
  font-size: 1.1rem;
  padding: 2px 6px;
  border-radius: 4px;
  line-height: 1;
  transition: color 0.15s, background 0.15s;
}

.editor-clear-btn:hover {
  color: #e94560;
  background: rgba(233, 69, 96, 0.1);
}
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/App.css
git commit -m "style: add panel header, status badge, ghost skeleton CSS"
```

---

### Task 2: Create EditorPanel component

**Files:**
- Create: `frontend/src/components/EditorPanel.tsx`
- Create: `frontend/src/components/EditorPanel.test.tsx`

- [ ] **Step 1: Write the failing tests**

Create `frontend/src/components/EditorPanel.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { EditorPanel } from "./EditorPanel";

vi.mock("./CodeEditor", () => ({
  CodeEditor: ({ value }: { value: string }) => (
    <div data-testid="code-editor">{value}</div>
  ),
}));

const sourceDefaults = {
  role: "source" as const,
  language: "python",
  onLanguageChange: vi.fn(),
  value: "x = 1",
  onChange: vi.fn(),
};

const outputDefaults = {
  role: "output" as const,
  language: "typescript",
  onLanguageChange: vi.fn(),
  value: "const x = 1;",
  onChange: vi.fn(),
  readOnly: true,
  onCopy: vi.fn(),
};

describe("EditorPanel — source role", () => {
  it("renders SOURCE label", () => {
    render(<EditorPanel {...sourceDefaults} />);
    expect(screen.getByText("Source")).toBeInTheDocument();
  });

  it("renders the language selector with current language selected", () => {
    render(<EditorPanel {...sourceDefaults} language="python" />);
    const select = screen.getByRole("combobox");
    expect(select).toHaveValue("python");
  });

  it("calls onLanguageChange when selector changes", async () => {
    const user = userEvent.setup();
    const onLanguageChange = vi.fn();
    render(<EditorPanel {...sourceDefaults} onLanguageChange={onLanguageChange} />);
    await user.selectOptions(screen.getByRole("combobox"), "typescript");
    expect(onLanguageChange).toHaveBeenCalledWith("typescript");
  });

  it("shows clear button when value is non-empty and onClear provided", () => {
    render(<EditorPanel {...sourceDefaults} value="x = 1" onClear={vi.fn()} />);
    expect(screen.getByTitle("Clear source")).toBeInTheDocument();
  });

  it("hides clear button when value is empty", () => {
    render(<EditorPanel {...sourceDefaults} value="" onClear={vi.fn()} />);
    expect(screen.queryByTitle("Clear source")).not.toBeInTheDocument();
  });

  it("calls onClear when clear button clicked", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    render(<EditorPanel {...sourceDefaults} value="x = 1" onClear={onClear} />);
    await user.click(screen.getByTitle("Clear source"));
    expect(onClear).toHaveBeenCalled();
  });

  it("shows ghost skeleton when value is empty", () => {
    const { container } = render(<EditorPanel {...sourceDefaults} value="" />);
    expect(container.querySelector(".ghost-skeleton")).toBeInTheDocument();
  });

  it("hides ghost skeleton when value is non-empty", () => {
    const { container } = render(<EditorPanel {...sourceDefaults} value="x = 1" />);
    expect(container.querySelector(".ghost-skeleton")).not.toBeInTheDocument();
  });

  it("does not render a Copy button", () => {
    render(<EditorPanel {...sourceDefaults} />);
    expect(screen.queryByText("Copy")).not.toBeInTheDocument();
  });

  it("does not show status badge even when status prop passed", () => {
    const { container } = render(
      <EditorPanel {...sourceDefaults} status="loading" />
    );
    expect(container.querySelector(".status-badge")).not.toBeInTheDocument();
  });
});

describe("EditorPanel — output role", () => {
  it("renders OUTPUT label", () => {
    render(<EditorPanel {...outputDefaults} />);
    expect(screen.getByText("Output")).toBeInTheDocument();
  });

  it("renders Copy button", () => {
    render(<EditorPanel {...outputDefaults} />);
    expect(screen.getByText("Copy")).toBeInTheDocument();
  });

  it("Copy button is enabled when value is non-empty", () => {
    render(<EditorPanel {...outputDefaults} value="const x = 1;" />);
    expect(screen.getByText("Copy")).not.toBeDisabled();
  });

  it("Copy button is disabled when value is empty", () => {
    render(<EditorPanel {...outputDefaults} value="" />);
    expect(screen.getByText("Copy")).toBeDisabled();
  });

  it("calls onCopy when Copy button clicked", async () => {
    const user = userEvent.setup();
    const onCopy = vi.fn();
    render(<EditorPanel {...outputDefaults} value="const x = 1;" onCopy={onCopy} />);
    await user.click(screen.getByText("Copy"));
    expect(onCopy).toHaveBeenCalled();
  });

  it("shows loading status badge", () => {
    render(<EditorPanel {...outputDefaults} status="loading" />);
    expect(screen.getByText("Translating…")).toBeInTheDocument();
  });

  it("shows cached status badge", () => {
    render(<EditorPanel {...outputDefaults} status="cached" />);
    expect(screen.getByText("Cached")).toBeInTheDocument();
  });

  it("shows error status badge with message", () => {
    render(
      <EditorPanel {...outputDefaults} status="error" statusMessage="Network error" />
    );
    expect(screen.getByText("Network error")).toBeInTheDocument();
  });

  it("shows no status badge when status is null", () => {
    const { container } = render(<EditorPanel {...outputDefaults} status={null} />);
    expect(container.querySelector(".status-badge")).not.toBeInTheDocument();
  });

  it("shows shimmer ghost skeleton when value is empty and status is loading", () => {
    const { container } = render(
      <EditorPanel {...outputDefaults} value="" status="loading" />
    );
    expect(container.querySelector(".ghost-line.shimmer")).toBeInTheDocument();
  });

  it("shows static ghost skeleton when value is empty and status is null", () => {
    const { container } = render(<EditorPanel {...outputDefaults} value="" status={null} />);
    const lines = container.querySelectorAll(".ghost-line");
    expect(lines.length).toBeGreaterThan(0);
    lines.forEach((line) => expect(line).not.toHaveClass("shimmer"));
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd frontend && npm test -- EditorPanel
```

Expected: multiple failures like `Cannot find module './EditorPanel'`

- [ ] **Step 3: Implement EditorPanel.tsx**

Create `frontend/src/components/EditorPanel.tsx`:

```tsx
import { LANGUAGES } from "../types";
import { CodeEditor } from "./CodeEditor";

interface EditorPanelProps {
  role: "source" | "output";
  language: string;
  onLanguageChange?: (lang: string) => void;
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  status?: "loading" | "cached" | "error" | null;
  statusMessage?: string;
  onClear?: () => void;
  onCopy?: () => void;
}

const GHOST_WIDTHS = ["45%", "72%", "58%", "38%", "65%", "22%"];

export function EditorPanel({
  role,
  language,
  onLanguageChange,
  value,
  onChange,
  readOnly = false,
  status = null,
  statusMessage,
  onClear,
  onCopy,
}: EditorPanelProps) {
  const isShimmer = role === "output" && status === "loading";

  const statusLabel =
    status === "loading"
      ? "Translating…"
      : status === "cached"
      ? "Cached"
      : statusMessage ?? null;

  return (
    <div className={`editor-panel ${role}-panel`}>
      <div className="editor-panel-header">
        <div className="panel-header-left">
          <span className="panel-label">{role === "source" ? "Source" : "Output"}</span>
          {role === "output" && status && statusLabel && (
            <span className={`status-badge ${status}`}>
              <span className={`status-dot ${status}`} />
              {statusLabel}
            </span>
          )}
        </div>
        <div className="panel-header-right">
          <select
            className="panel-lang-select"
            value={language}
            onChange={(e) => onLanguageChange?.(e.target.value)}
            disabled={!onLanguageChange}
          >
            {LANGUAGES.map((l) => (
              <option key={l.id} value={l.id}>
                {l.label}
              </option>
            ))}
          </select>
          {role === "source" && onClear && value && (
            <button
              className="editor-clear-btn"
              onClick={onClear}
              title="Clear source"
            >
              ×
            </button>
          )}
          {role === "output" && (
            <button
              className="copy-btn"
              onClick={onCopy}
              disabled={!value}
              title="Copy to clipboard"
            >
              Copy
            </button>
          )}
        </div>
      </div>
      <div className="editor-code-area">
        {!value && (
          <div className="ghost-skeleton">
            {GHOST_WIDTHS.map((w, i) => (
              <div
                key={i}
                className={`ghost-line${isShimmer ? " shimmer" : ""}`}
                style={{ width: w }}
              />
            ))}
          </div>
        )}
        <CodeEditor
          value={value}
          onChange={onChange}
          language={language}
          readOnly={readOnly}
        />
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd frontend && npm test -- EditorPanel
```

Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/EditorPanel.tsx frontend/src/components/EditorPanel.test.tsx
git commit -m "feat: add EditorPanel component with panel header, status badge, ghost skeleton"
```

---

### Task 3: Update App.tsx to use EditorPanel

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Replace App.tsx with the updated version**

```tsx
import { useState, useEffect } from "react";
import { EditorPanel } from "./components/EditorPanel";
import { PromptBar } from "./components/PromptBar";
import { useTranslation } from "./hooks/useTranslation";
import { useGeneration } from "./hooks/useGeneration";
import "./App.css";

function App() {
  const [sourceLang, setSourceLang] = useState("python");
  const [targetLang, setTargetLang] = useState("typescript");
  const [sourceCode, setSourceCode] = useState("");
  const [prompt, setPrompt] = useState("");

  const {
    generate,
    refine,
    output: generatedCode,
    isGenerating,
    error: genError,
    iterationCount,
  } = useGeneration();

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
      if (detectedLang) setSourceLang(detectedLang);
      generate(prompt, detectedLang ?? sourceLang);
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(output);
  };

  const outputStatus: "loading" | "cached" | "error" | null =
    isGenerating || isLoading
      ? "loading"
      : isCached
      ? "cached"
      : error || genError
      ? "error"
      : null;

  return (
    <div className="app">
      <header className="header">
        <h1 className="title">Code Translator</h1>
        <span className="shortcut-hint">Press Enter to generate</span>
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
        <EditorPanel
          role="source"
          language={sourceLang}
          onLanguageChange={setSourceLang}
          value={sourceCode}
          onChange={setSourceCode}
          onClear={() => setSourceCode("")}
        />
        <EditorPanel
          role="output"
          language={targetLang}
          onLanguageChange={setTargetLang}
          value={output}
          onChange={() => {}}
          readOnly
          status={outputStatus}
          statusMessage={error ?? genError ?? undefined}
          onCopy={handleCopy}
        />
      </main>
    </div>
  );
}

export default App;
```

- [ ] **Step 2: Run full test suite**

```bash
cd frontend && npm test
```

Expected: all tests PASS (PromptBar, CodeEditor, EditorPanel, LanguageSelector)

- [ ] **Step 3: Start dev server and verify visually**

```bash
cd frontend && npm run dev
```

Open http://localhost:5173 and check:
- Header shows "Code Translator" on left, "Press Enter to generate" on right (no FROM/TO selectors)
- Source panel: "Source" label on left, Python dropdown on right
- Output panel: "Output" label on left, TypeScript dropdown + "Copy" button on right
- Both editors show ghost skeleton lines when empty
- Type a prompt, press Enter: output panel shows "Translating…" badge with blue dot and shimmering skeleton
- After translation: "Cached" badge (green dot) appears if cached; output code shows correctly
- Copy button: disabled (dimmed) when empty, copies to clipboard when clicked
- Source clear button (×): appears when source has code, clears on click
- Editor panels are inset 24px from app edges, aligning with prompt bar content

- [ ] **Step 4: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "feat: wire EditorPanel into App — panel headers, inline status, copy button"
```
