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

  it("shows no progress label when not generating", () => {
    const { container } = render(<PromptBar {...defaultProps} />);
    expect(container.querySelector(".prompt-progress")).not.toBeInTheDocument();
  });

  it("shows 'Generating…' progress label when isGenerating=true and iterationCount=0", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={0} />
    );
    const label = container.querySelector(".prompt-progress");
    expect(label).toBeInTheDocument();
    expect(label).toHaveTextContent("Generating…");
  });

  it("shows 'Reviewing… (pass 1/3)' when iterationCount=1", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={1} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Reviewing… (pass 1/3)");
  });

  it("shows 'Refining… (pass 2/3)' when iterationCount=2", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={2} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Refining… (pass 2/3)");
  });

  it("shows 'Reviewing… (pass 3/3)' when iterationCount=3", () => {
    const { container } = render(
      <PromptBar {...defaultProps} prompt="write fibonacci" isGenerating={true} iterationCount={3} />
    );
    expect(container.querySelector(".prompt-progress")).toHaveTextContent("Reviewing… (pass 3/3)");
  });

  it("shows 'Refine →' when hasSourceCode=true and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add error handling" />);
    expect(screen.getByRole("button")).toHaveTextContent("Refine →");
  });

  it("shows 'Generate in Python →' when hasSourceCode=false and prompt has text", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={false} prompt="write fibonacci" sourceLang="python" />);
    expect(screen.getByRole("button")).toHaveTextContent("Generate in Python →");
  });

  it("button is disabled when hasSourceCode=true but prompt is empty", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="" />);
    expect(screen.getByRole("button")).toBeDisabled();
  });

  it("does not show language label in button when hasSourceCode=true", () => {
    render(<PromptBar {...defaultProps} hasSourceCode={true} prompt="add type hints in java" />);
    expect(screen.getByRole("button")).toHaveTextContent("Refine →");
    expect(screen.getByRole("button")).not.toHaveTextContent("Java");
  });
});
