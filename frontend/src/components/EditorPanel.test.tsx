import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { EditorPanel } from "./EditorPanel";

vi.mock("./CodeEditor", () => ({
  CodeEditor: ({ value }: { value: string }) => (
    <div data-testid="code-editor">{value}</div>
  ),
}));

const sourceDefaults = {
  role: "source" as const,
  language: "python",
  onLanguageChange: vi.fn(),
  value: "x = 1",
  onChange: vi.fn(),
};

const outputDefaults = {
  role: "output" as const,
  language: "typescript",
  onLanguageChange: vi.fn(),
  value: "const x = 1;",
  onChange: vi.fn(),
  readOnly: true,
  onCopy: vi.fn(),
};

describe("EditorPanel — source role", () => {
  it("renders SOURCE label", () => {
    render(<EditorPanel {...sourceDefaults} />);
    expect(screen.getByText("Source")).toBeInTheDocument();
  });

  it("renders the language selector with current language selected", () => {
    render(<EditorPanel {...sourceDefaults} language="python" />);
    const select = screen.getByRole("combobox");
    expect(select).toHaveValue("python");
  });

  it("calls onLanguageChange when selector changes", async () => {
    const user = userEvent.setup();
    const onLanguageChange = vi.fn();
    render(<EditorPanel {...sourceDefaults} onLanguageChange={onLanguageChange} />);
    await user.selectOptions(screen.getByRole("combobox"), "typescript");
    expect(onLanguageChange).toHaveBeenCalledWith("typescript");
  });

  it("shows clear button when value is non-empty and onClear provided", () => {
    render(<EditorPanel {...sourceDefaults} value="x = 1" onClear={vi.fn()} />);
    expect(screen.getByTitle("Clear source")).toBeInTheDocument();
  });

  it("hides clear button when value is empty", () => {
    render(<EditorPanel {...sourceDefaults} value="" onClear={vi.fn()} />);
    expect(screen.queryByTitle("Clear source")).not.toBeInTheDocument();
  });

  it("calls onClear when clear button clicked", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    render(<EditorPanel {...sourceDefaults} value="x = 1" onClear={onClear} />);
    await user.click(screen.getByTitle("Clear source"));
    expect(onClear).toHaveBeenCalled();
  });

  it("shows ghost skeleton when value is empty", () => {
    const { container } = render(<EditorPanel {...sourceDefaults} value="" />);
    expect(container.querySelector(".ghost-skeleton")).toBeInTheDocument();
  });

  it("hides ghost skeleton when value is non-empty", () => {
    const { container } = render(<EditorPanel {...sourceDefaults} value="x = 1" />);
    expect(container.querySelector(".ghost-skeleton")).not.toBeInTheDocument();
  });

  it("does not render a Copy button", () => {
    render(<EditorPanel {...sourceDefaults} />);
    expect(screen.queryByText("Copy")).not.toBeInTheDocument();
  });

  it("does not show status badge even when status prop passed", () => {
    const { container } = render(
      <EditorPanel {...sourceDefaults} status="loading" />
    );
    expect(container.querySelector(".status-badge")).not.toBeInTheDocument();
  });
});

describe("EditorPanel — output role", () => {
  it("renders OUTPUT label", () => {
    render(<EditorPanel {...outputDefaults} />);
    expect(screen.getByText("Output")).toBeInTheDocument();
  });

  it("renders Copy button", () => {
    render(<EditorPanel {...outputDefaults} />);
    expect(screen.getByText("Copy")).toBeInTheDocument();
  });

  it("Copy button is enabled when value is non-empty", () => {
    render(<EditorPanel {...outputDefaults} value="const x = 1;" />);
    expect(screen.getByText("Copy")).not.toBeDisabled();
  });

  it("Copy button is disabled when value is empty", () => {
    render(<EditorPanel {...outputDefaults} value="" />);
    expect(screen.getByText("Copy")).toBeDisabled();
  });

  it("calls onCopy when Copy button clicked", async () => {
    const user = userEvent.setup();
    const onCopy = vi.fn();
    render(<EditorPanel {...outputDefaults} value="const x = 1;" onCopy={onCopy} />);
    await user.click(screen.getByText("Copy"));
    expect(onCopy).toHaveBeenCalled();
  });

  it("shows loading status badge", () => {
    render(<EditorPanel {...outputDefaults} status="loading" />);
    expect(screen.getByText("Translating…")).toBeInTheDocument();
  });

  it("shows cached status badge", () => {
    render(<EditorPanel {...outputDefaults} status="cached" />);
    expect(screen.getByText("Cached")).toBeInTheDocument();
  });

  it("shows error status badge with message", () => {
    render(
      <EditorPanel {...outputDefaults} status="error" statusMessage="Network error" />
    );
    expect(screen.getByText("Network error")).toBeInTheDocument();
  });

  it("shows no status badge when status is null", () => {
    const { container } = render(<EditorPanel {...outputDefaults} status={null} />);
    expect(container.querySelector(".status-badge")).not.toBeInTheDocument();
  });

  it("shows shimmer ghost skeleton when value is empty and status is loading", () => {
    const { container } = render(
      <EditorPanel {...outputDefaults} value="" status="loading" />
    );
    expect(container.querySelector(".ghost-line.shimmer")).toBeInTheDocument();
  });

  it("shows static ghost skeleton when value is empty and status is null", () => {
    const { container } = render(<EditorPanel {...outputDefaults} value="" status={null} />);
    const lines = container.querySelectorAll(".ghost-line");
    expect(lines.length).toBeGreaterThan(0);
    lines.forEach((line) => expect(line).not.toHaveClass("shimmer"));
  });
});
