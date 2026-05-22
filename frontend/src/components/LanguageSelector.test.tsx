import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { LanguageSelector } from "./LanguageSelector";

describe("LanguageSelector", () => {
  it("renders the label", () => {
    render(<LanguageSelector value="python" onChange={vi.fn()} label="From" />);
    expect(screen.getByText("From")).toBeInTheDocument();
  });

  it("shows the selected language", () => {
    render(<LanguageSelector value="python" onChange={vi.fn()} label="From" />);
    expect(screen.getByRole("combobox")).toHaveValue("python");
  });

  it("calls onChange with new value when selection changes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LanguageSelector value="python" onChange={onChange} label="To" />);
    await user.selectOptions(screen.getByRole("combobox"), "typescript");
    expect(onChange).toHaveBeenCalledWith("typescript");
  });
});
