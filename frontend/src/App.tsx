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
