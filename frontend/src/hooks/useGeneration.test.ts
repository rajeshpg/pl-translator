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

  it("starts with empty output, not generating, no error", () => {
    const { result } = renderHook(() => useGeneration());
    expect(result.current.output).toBe("");
    expect(result.current.isGenerating).toBe(false);
    expect(result.current.error).toBeNull();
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

  it("accumulates streamed tokens into output", async () => {
    const chunks = [
      `data: ${JSON.stringify({ response: "public ", done: false })}\n`,
      `data: ${JSON.stringify({ response: "class Fib {}", done: true })}\n`,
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
      result.current.generate("fibonacci class", "java");
      await new Promise((r) => setTimeout(r, 0));
    });

    expect(result.current.output).toBe("public class Fib {}");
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
});
