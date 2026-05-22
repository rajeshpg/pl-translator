import { describe, it, expect } from "vitest";
import { detectLanguage } from "./detectLanguage";

describe("detectLanguage", () => {
  it("returns null when no language is mentioned", () => {
    expect(detectLanguage("write a fibonacci function")).toBeNull();
  });

  it("detects Java", () => {
    expect(detectLanguage("write fibonacci in Java")).toBe("java");
  });

  it("detects TypeScript", () => {
    expect(detectLanguage("write a sorting function in TypeScript")).toBe("typescript");
  });

  it("does not match Java inside JavaScript", () => {
    expect(detectLanguage("write JavaScript code")).toBe("javascript");
  });

  it("detects C++ with special characters", () => {
    expect(detectLanguage("binary search in C++")).toBe("cpp");
  });

  it("is case-insensitive", () => {
    expect(detectLanguage("write fibonacci in java")).toBe("java");
  });

  it("detects Go as a standalone word", () => {
    expect(detectLanguage("write a goroutine example in Go")).toBe("go");
  });

  it("detects Rust", () => {
    expect(detectLanguage("implement a linked list in Rust")).toBe("rust");
  });
});
