import { render } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { CodeEditor } from "./CodeEditor";

describe("CodeEditor", () => {
  it("renders without crashing for python", () => {
    const { container } = render(
      <CodeEditor value="x = 1" onChange={vi.fn()} language="python" readOnly={false} />
    );
    expect(container.firstChild).toBeTruthy();
  });

  it("renders in readOnly mode without crashing", () => {
    const { container } = render(
      <CodeEditor value="x = 1" onChange={vi.fn()} language="typescript" readOnly={true} />
    );
    expect(container.firstChild).toBeTruthy();
  });
});
