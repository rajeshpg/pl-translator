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
