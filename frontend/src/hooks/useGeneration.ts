import { useState, useRef } from "react";

export function useGeneration() {
  const [output, setOutput] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [iterationCount, setIterationCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const abortRef = useRef<AbortController | null>(null);

  const generate = (prompt: string, sourceLang: string) => {
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsGenerating(true);
    setError(null);
    setOutput("");
    setIterationCount(0);
    setIssues([]);

    const run = async () => {
      try {
        const response = await fetch("/api/agent/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, source_lang: sourceLang }),
          signal: abortRef.current!.signal,
        });

        if (!response.ok) {
          throw new Error(`Server error: ${response.status}`);
        }

        if (!response.body) throw new Error("Response body is not readable");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        outer: while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const text = decoder.decode(value);
          for (const line of text.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            try {
              const data = JSON.parse(line.slice(6));
              if (data.event === "iteration") {
                setOutput(data.code);
                setIterationCount(data.n);
                setIssues(data.issues);
              } else if (data.event === "done") {
                setOutput(data.code);
                setIsGenerating(false);
                if (!data.warnings) {
                  setIssues([]);
                  // when warnings present, keep issues — reviewer found problems we couldn't fix
                }
                break outer;
              } else if (data.event === "error") {
                setError(data.error);
                setIsGenerating(false);
                break outer;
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
        setIsGenerating(false);
      }
    };

    run();
  };

  const refine = (code: string, prompt: string, sourceLang: string) => {
    abortRef.current?.abort();
    abortRef.current = new AbortController();

    setIsGenerating(true);
    setError(null);
    setIterationCount(0);
    setIssues([]);

    const run = async () => {
      try {
        const response = await fetch("/api/refine", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, prompt, source_lang: sourceLang }),
          signal: abortRef.current!.signal,
        });

        if (!response.ok) {
          throw new Error(`Server error: ${response.status}`);
        }

        if (!response.body) throw new Error("Response body is not readable");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        outer: while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          const text = decoder.decode(value);
          for (const line of text.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            try {
              const data = JSON.parse(line.slice(6));
              if (data.event === "iteration") {
                setOutput(data.code);
                setIterationCount(data.n);
                setIssues(data.issues);
              } else if (data.event === "done") {
                setOutput(data.code);
                setIsGenerating(false);
                if (!data.warnings) {
                  setIssues([]);
                }
                break outer;
              } else if (data.event === "error") {
                setError(data.error);
                setIsGenerating(false);
                break outer;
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
        setIsGenerating(false);
      }
    };

    run();
  };

  return { generate, refine, output, isGenerating, error, iterationCount, issues };
}
