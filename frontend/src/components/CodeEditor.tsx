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
