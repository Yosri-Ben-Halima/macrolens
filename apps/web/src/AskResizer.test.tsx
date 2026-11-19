import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AskResizer from "./AskResizer";
import { clampAskWidth } from "./ask-width";

describe("AskResizer", () => {
  it("widens Ask with the left arrow, narrows with the right, and resets on double-click", () => {
    const onWidth = vi.fn();
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 1400 });
    render(<AskResizer width={400} onWidth={onWidth} />);
    const handle = screen.getByRole("separator", { name: "Resize Ask" });
    fireEvent.keyDown(handle, { key: "ArrowLeft" });
    expect(onWidth).toHaveBeenLastCalledWith(424);
    fireEvent.keyDown(handle, { key: "ArrowRight" });
    expect(onWidth).toHaveBeenLastCalledWith(376);
    fireEvent.doubleClick(handle);
    expect(onWidth).toHaveBeenLastCalledWith(null);
  });
  it("keeps the width between 300px and the smaller of 720px and 55% of the window", () => {
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 1000 });
    expect(clampAskWidth(100)).toBe(300);
    expect(clampAskWidth(900)).toBe(550);
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 2000 });
    expect(clampAskWidth(900)).toBe(720);
  });
});
