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

  const { generate, refine, output: generatedCode, isGenerating, error: genError, iterationCount } = useGeneration();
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
      if (detectedLang) {
        setSourceLang(detectedLang);
      }
      generate(prompt, detectedLang ?? sourceLang);
    }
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
        iterationCount={iterationCount}
        hasSourceCode={sourceCode.trim().length > 0}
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
