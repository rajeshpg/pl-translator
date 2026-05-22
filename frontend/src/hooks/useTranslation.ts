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
