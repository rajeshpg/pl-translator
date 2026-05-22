import { renderHook, act, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useTranslation } from "./useTranslation";

describe("useTranslation", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    global.fetch = vi.fn();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("returns empty output and no loading for empty code", () => {
    const { result } = renderHook(() =>
      useTranslation("", "python", "typescript")
    );
    expect(result.current.output).toBe("");
    expect(result.current.isLoading).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("returns source code immediately when same language", async () => {
    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "python")
    );
    await act(async () => {
      vi.advanceTimersByTime(800);
    });
    expect(result.current.output).toBe("x = 1");
  });

  it("sets isLoading=true while fetch is in-flight", async () => {
    let resolveStream: () => void;
    const streamPromise = new Promise<void>((res) => { resolveStream = res; });

    const mockReader = {
      read: vi.fn().mockImplementation(async () => {
        await streamPromise;
        return { done: true, value: undefined };
      }),
    };
    const mockBody = { getReader: () => mockReader };
    (global.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      body: mockBody,
    });

    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "typescript")
    );

    await act(async () => {
      vi.advanceTimersByTime(800);
    });
    expect(result.current.isLoading).toBe(true);

    resolveStream!();
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.isLoading).toBe(false);
  });

  it("skips fetch when isGenerating is true", async () => {
    const { result } = renderHook(() =>
      useTranslation("x = 1", "python", "typescript", true)
    );
    await act(async () => {
      vi.advanceTimersByTime(800);
    });
    expect(global.fetch).not.toHaveBeenCalled();
    expect(result.current.isLoading).toBe(false);
  });
});
