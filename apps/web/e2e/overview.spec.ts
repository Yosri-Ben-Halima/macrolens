import { expect, test } from "@playwright/test";

test("changing the globe variable clears stale rankings and recovers after a failed request", async ({ page }, info) => {
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": info.project.name === "mobile" ? "192.0.2.221" : "192.0.2.220" });
  await page.route("**/api/v1/world/inflation_cpi", route => route.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.goto("/");
  const variable = page.getByRole("combobox", { name: "Globe variable" });
  const ranking = page.locator(".monitor-ranking");
  await expect(ranking.getByRole("button").first()).toBeVisible();

  await variable.selectOption("inflation_cpi");
  await expect(page.locator(".monitor-map").getByRole("alert")).toBeVisible();
  await expect(ranking.getByRole("button")).toHaveCount(0);
  await expect(page.locator(".map-readout")).toHaveCount(0);

  await variable.selectOption("population");
  await expect(ranking).toHaveAccessibleName("Population ranking");
  await expect(ranking.getByRole("button").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Show Population on the globe" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".monitor-map").getByRole("alert")).toHaveCount(0);
});
