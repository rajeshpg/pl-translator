import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useGeneration } from "./useGeneration";

describe("useGeneration", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("starts with empty output, not generating, no error, iterationCount 0", () => {
    const { result } = renderHook(() => useGeneration());
    expect(result.current.output).toBe("");
    expect(result.current.isGenerating).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.iterationCount).toBe(0);
    expect(result.current.issues).toEqual([]);
  });

  it("calls /api/agent/generate endpoint", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });
    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "java");
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/agent/generate",
      expect.objectContaining({ method: "POST" })
    );
  });

  it("sets isGenerating=true while fetch is in-flight", async () => {
    let resolveStream: () => void;
    const streamPromise = new Promise<void>((res) => { resolveStream = res; });

    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        await streamPromise;
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    act(() => { result.current.generate("fibonacci", "java"); });
    await act(async () => { await Promise.resolve(); });

    expect(result.current.isGenerating).toBe(true);

    resolveStream!();
    await act(async () => { await Promise.resolve(); });

    expect(result.current.isGenerating).toBe(false);
  });

  it("sets output and iterationCount on iteration event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "def fib(): pass", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "def fib(): pass", iterations: 1 })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("def fib(): pass");
    expect(result.current.iterationCount).toBe(1);
    expect(result.current.issues).toEqual([]);
    expect(result.current.isGenerating).toBe(false);
  });

  it("updates iterationCount on each iteration event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "v1", issues: ["bug"] })}\n`,
      `data: ${JSON.stringify({ event: "iteration", n: 2, code: "v2", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "v2", iterations: 2 })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.iterationCount).toBe(2);
    expect(result.current.output).toBe("v2");
    expect(result.current.issues).toEqual([]);
  });

  it("sets error on error event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "error", error: "Ollama unavailable" })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Ollama unavailable");
    expect(result.current.isGenerating).toBe(false);
  });

  it("sets error when server returns non-ok status", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.generate("fibonacci", "java");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Server error: 500");
    expect(result.current.isGenerating).toBe(false);
  });

  it("refine() calls /api/refine with code, prompt, and source_lang", async () => {
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
    });
    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/refine",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ code: "def foo(): pass", prompt: "add docstring", source_lang: "python" }),
      })
    );
  });

  it("refine() sets output and iterationCount on done event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "iteration", n: 1, code: "def foo(): pass  # refined", issues: [] })}\n`,
      `data: ${JSON.stringify({ event: "done", code: "def foo(): pass  # refined", iterations: 1 })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("def foo(): pass  # refined");
    expect(result.current.iterationCount).toBe(1);
    expect(result.current.isGenerating).toBe(false);
  });

  it("refine() sets error on error event", async () => {
    const chunks = [
      `data: ${JSON.stringify({ event: "error", error: "Ollama unavailable" })}\n`,
    ];
    let callCount = 0;
    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        if (callCount < chunks.length) {
          return { done: false, value: new TextEncoder().encode(chunks[callCount++]) };
        }
        return { done: true, value: undefined };
      }),
    };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: { getReader: () => mockReader },
    });

    const { result } = renderHook(() => useGeneration());
    await act(async () => {
      result.current.refine("def foo(): pass", "add docstring", "python");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.error).toBe("Ollama unavailable");
    expect(result.current.isGenerating).toBe(false);
  });
});
