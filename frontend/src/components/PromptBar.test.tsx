import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { PromptBar } from "./PromptBar";

const defaultProps = {
  prompt: "",
  onPromptChange: vi.fn(),
  sourceLang: "python",
  isGenerating: false,
  onGenerate: vi.fn(),
};

describe("PromptBar", () => {
  it("renders an input and a button", () => {
    render(<PromptBar {...defaultProps} />);
    expect(screen.getByRole("textbox")).toBeInTheDocument();
    expect(screen.getByRole("button")).toBeInTheDocument();
  });

  it("button shows source lang label when no language detected in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Python →");
  });

  it("button shows detected language label when language found in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Java →");
  });

  it("button is disabled when prompt is empty", () => {
    render(<PromptBar {...defaultProps} prompt="" />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("button is disabled when isGenerating is true", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" isGenerating={true} />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("button shows Generating… when isGenerating is true", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} />);
    expect(screen.getByRole("button")).toHaveTextContent("Generating…");
  });

  it("calls onGenerate with detected lang id on button click", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" onGenerate={onGenerate} />);
    await user.click(screen.getByRole("button"));
    expect(onGenerate).toHaveBeenCalledWith("java");
  });

  it("calls onGenerate with null when no language detected", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci" onGenerate={onGenerate} />);
    await user.click(screen.getByRole("button"));
    expect(onGenerate).toHaveBeenCalledWith(null);
  });

  it("calls onGenerate on Enter key press", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" onGenerate={onGenerate} />);
    await user.type(screen.getByRole("textbox"), "{Enter}");
    expect(onGenerate).toHaveBeenCalledWith("java");
  });

  it("does not call onGenerate on Enter when prompt is empty", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="" onGenerate={onGenerate} />);
    await user.type(screen.getByRole("textbox"), "{Enter}");
    expect(onGenerate).not.toHaveBeenCalled();
  });
});
