import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import UpdateNotice from "./UpdateNotice";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  document.querySelectorAll("script[data-test]").forEach((script) => script.remove());
});

function loaded(name: string) {
  const script = document.createElement("script");
  script.dataset.test = "";
  script.src = `/assets/${name}`;
  document.head.append(script);
}

async function becomeVisible() {
  await act(async () => {
    document.dispatchEvent(new Event("visibilitychange"));
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

it("offers a reload when the server serves a newer bundle", async () => {
  loaded("index-old111.js");
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('<script src="/assets/index-new222.js"></script>'));
  render(<UpdateNotice />);
  await becomeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("MacroLens was updated");
  expect(screen.getByRole("button", { name: /Reload/ })).toBeInTheDocument();
});

it("stays quiet when the bundle is current or the app runs without a hashed bundle", async () => {
  const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('<script src="/assets/index-same.js"></script>'));
  const { unmount } = render(<UpdateNotice />);
  await becomeVisible();
  expect(fetch).not.toHaveBeenCalled();
  unmount();
  loaded("index-same.js");
  render(<UpdateNotice />);
  await becomeVisible();
  expect(fetch).toHaveBeenCalledOnce();
  expect(screen.queryByRole("status")).toBeNull();
});
