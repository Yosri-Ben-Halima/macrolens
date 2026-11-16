import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import MultiSelect from "./MultiSelect";
import YearRange from "./YearRange";

afterEach(cleanup);
const options = [
  { value: "FRA", label: "France" },
  { value: "DEU", label: "Germany" },
  { value: "USA", label: "United States" },
];

describe("searchable selection", () => {
  it("searches codes and names and preserves selections across searches", async () => {
    const user = userEvent.setup();
    function Countries() {
      const [value, setValue] = useState(["FRA"]);
      return <MultiSelect label="Countries" options={options} value={value} onChange={setValue} />;
    }
    render(<Countries />);
    await user.click(screen.getByRole("button", { name: "Countries France" }));
    expect(screen.getByRole("checkbox", { name: "France" })).toBeDisabled();
    const search = screen.getByRole("textbox", { name: "Find countries" });
    expect(search).toHaveFocus();
    await user.type(search, "deu");
    expect(screen.queryByRole("checkbox", { name: "France" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Germany" }));
    await user.clear(search);
    await user.type(search, "united");
    await user.click(screen.getByRole("checkbox", { name: "United States" }));
    await user.clear(search);
    expect(screen.getAllByRole("checkbox").every((item) => (item as HTMLInputElement).checked)).toBe(true);
    expect(screen.getByText("3 selected · Keep at least 1")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "France" }));
    expect(screen.getByRole("button", { name: "Countries Germany, United States" })).toBeInTheDocument();
  });

  it("closes on Escape with trigger focus and on outside pointer interaction", async () => {
    const user = userEvent.setup();
    render(<><MultiSelect label="Variables" options={options} value={["FRA"]} onChange={vi.fn()} /><button>Outside</button></>);
    const trigger = screen.getByRole("button", { name: "Variables France" });
    await user.click(trigger);
    await user.keyboard("{Escape}");
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveFocus();
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Outside" }));
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("selects every shown option at once and clears back to the minimum", async () => {
    const user = userEvent.setup();
    function Variables() {
      const [value, setValue] = useState(["DEU"]);
      return <MultiSelect label="Variables" options={options} value={value} onChange={setValue} selectAll />;
    }
    render(<Variables />);
    await user.click(screen.getByRole("button", { name: "Variables Germany" }));
    const all = screen.getByRole("checkbox", { name: "Select all" }) as HTMLInputElement;
    expect(all.indeterminate).toBe(true);
    await user.click(all);
    expect(screen.getByText("3 selected · Keep at least 1")).toBeInTheDocument();
    expect(all.checked).toBe(true);
    await user.click(all);
    expect(screen.getByText("1 selected · Keep at least 1")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Germany" })).toBeChecked();
    await user.type(screen.getByRole("textbox"), "united");
    expect(screen.queryByRole("checkbox", { name: /Select all/ })).not.toBeInTheDocument();
    await user.clear(screen.getByRole("textbox"));
    await user.type(screen.getByRole("textbox"), "an");
    await user.click(screen.getByRole("checkbox", { name: "Select all matches" }));
    expect(screen.getByRole("checkbox", { name: "France" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Germany" })).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: "United States" })).not.toBeInTheDocument();
  });

  it("shows a useful empty search state and honors disabled options", async () => {
    const user = userEvent.setup();
    render(<MultiSelect label="Variables" options={[...options, { value: "x", label: "Unavailable", disabled: true }]} value={[]} minSelected={0} onChange={vi.fn()} />);
    await user.click(screen.getByRole("button"));
    expect(screen.getByRole("checkbox", { name: "Unavailable" })).toBeDisabled();
    await user.type(screen.getByRole("textbox"), "no-such-variable");
    expect(screen.getByText("No matches. Try another name or code.")).toBeInTheDocument();
  });
});

describe("shared year scale", () => {
  it("clamps crossing updates at the other handle", () => {
    const onChange = vi.fn();
    render(<YearRange min={1960} max={2025} value={[1990, 2010]} onChange={onChange} />);
    fireEvent.change(screen.getByRole("slider", { name: "Minimum year" }), { target: { value: "2020" } });
    expect(onChange).toHaveBeenLastCalledWith([2010, 2010]);
    fireEvent.change(screen.getByRole("slider", { name: "Maximum year" }), { target: { value: "1980" } });
    expect(onChange).toHaveBeenLastCalledWith([1990, 1990]);
    expect(screen.getByRole("slider", { name: "Minimum year" })).toHaveAttribute("step", "1");
  });

  it("moves by single years from the keyboard, supports bounds, and cannot cross", async () => {
    const user = userEvent.setup();
    function Years() {
      const [value, setValue] = useState<[number, number]>([1990, 2010]);
      return <YearRange min={1960} max={2025} value={value} onChange={setValue} />;
    }
    render(<Years />);
    const minimum = screen.getByRole("slider", { name: "Minimum year" });
    minimum.focus();
    await user.keyboard("{ArrowRight}");
    expect(minimum).toHaveValue("1991");
    await user.keyboard("{End}");
    expect(minimum).toHaveValue("2010");
    await user.keyboard("{ArrowRight}");
    expect(minimum).toHaveValue("2010");
    await user.keyboard("{Home}");
    expect(minimum).toHaveValue("1960");
    const maximum = screen.getByRole("slider", { name: "Maximum year" });
    maximum.focus();
    await user.keyboard("{ArrowLeft}{End}");
    expect(maximum).toHaveValue("2025");
    expect(screen.getByRole("status")).toHaveTextContent("1960 – 2025");
  });
});
