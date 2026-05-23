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
