import { useState } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import MultiSelect from "./MultiSelect";

afterEach(cleanup);
const options = [
  { value: "FRA", label: "France" },
  { value: "DEU", label: "Germany" },
  { value: "USA", label: "United States" },
];

describe("searchable selection", () => {
  it("single mode picks one country, shows its flag and closes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<MultiSelect single label="Country" options={options.map(item => ({ ...item, flag: item.value.slice(0, 2) }))} value={["FRA"]} onChange={onChange} />);
    const trigger = screen.getByRole("button", { name: "Country France" });
    expect(trigger.querySelector(".fi-fr")).not.toBeNull();
    await user.click(trigger);
    await user.click(screen.getByRole("radio", { name: "Germany" }));
    expect(onChange).toHaveBeenCalledWith(["DEU"]);
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  });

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

