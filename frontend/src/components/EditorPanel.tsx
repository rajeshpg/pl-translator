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
