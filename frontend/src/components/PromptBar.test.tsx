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
  iterationCount: 0,
  hasSourceCode: false,
};

describe("PromptBar", () => {
  it("renders an input and a button", () => {
    render(<PromptBar {...defaultProps} />);
    expect(screen.getByRole("textbox")).toBeInTheDocument();
    expect(screen.getByRole("button")).toBeInTheDocument();
  });

  it("button shows source lang label when no language detected in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button", { name: /Generate in Python →/ })).toBeInTheDocument();
  });

  it("button shows detected language label when language found in prompt", () => {
    render(<PromptBar {...defaultProps} prompt="write fibonacci in Java" />);
    expect(screen.getByRole("button", { name: /Generate in Java →/ })).toBeInTheDocument();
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
    await user.click(screen.getByRole("button", { name: /Generate in Java →/ }));
    expect(onGenerate).toHaveBeenCalledWith("java");
  });

  it("calls onGenerate with null when no language detected", async () => {
    const user = userEvent.setup();
    const onGenerate = vi.fn();
    render(<PromptBar {...defaultProps} prompt="write fibonacci" onGenerate={onGenerate} />);
    await user.click(screen.getByRole("button", { name: /Generate in Python →/ }));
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

  it("shows no progress label when not generating", () => {
    const { container } = render(<PromptBar {...defaultProps} />);
    expect(container.querySelector(".prompt-progress")).not.toBeInTheDocument();
  });

  it("shows 'Generating…' in button when isGenerating=true and iterationCount=0", () => {
    render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={0} />
    );
    expect(screen.getByRole("button")).toHaveTextContent("Generating…");
  });

  it("shows 'Reviewing… (1/3)' in button when iterationCount=1", () => {
    render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={1} />
    );
    expect(screen.getByRole("button")).toHaveTextContent("Reviewing… (1/3)");
  });

  it("shows 'Refining… (2/3)' in button when iterationCount=2", () => {
    render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={2} />
    );
    expect(screen.getByRole("button")).toHaveTextContent("Refining… (2/3)");
  });

  it("shows 'Reviewing… (3/3)' in button when iterationCount=3", () => {
    render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={3} />
    );
    expect(screen.getByRole("button")).toHaveTextContent("Reviewing… (3/3)");
  });

  it("shows 'Refine →' when hasSourceCode=true and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add error handling" />);
    expect(screen.getByRole("button", { name: /Refine →/ })).toBeInTheDocument();
  });

  it("shows 'Generate in Python →' when hasSourceCode=false and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={false} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button", { name: /Generate in Python →/ })).toBeInTheDocument();
  });

  it("button is disabled when hasSourceCode=true but prompt is empty", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="" />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("does not show language label in button when hasSourceCode=true", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add type hints in java" />);
    const btn = screen.getByRole("button", { name: /Refine →/ });
    expect(btn).toBeInTheDocument();
    expect(btn).not.toHaveTextContent("Java");
  });
});
