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
