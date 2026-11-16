import { expect, test } from "@playwright/test";
test("global country dropdown supports more than five countries and explains provider coverage", async ({ page }, info) => {
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": info.project.name === "mobile" ? "192.0.2.231" : "192.0.2.230" });
  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    if (url.searchParams.has("refresh")) url.searchParams.set("refresh", "false");
    await route.continue({ url: url.href });
  });
  await page.goto("/explore");
  await page.getByLabel("Find indicator", { exact: true }).selectOption("population");
  await page.getByRole("button", { name: /^Countries/ }).click();
  await expect(page.locator(".explore-select-options input")).toHaveCount(217);
  for (const [code, label] of [["DEU", "Germany"], ["CHN", "China"], ["IND", "India"], ["BRA", "Brazil"], ["JPN", "Japan"], ["ZAF", "South Africa"]]) {
    await page.getByLabel("Find countries", { exact: true }).fill(code);
    await page.getByRole("checkbox", { name: label, exact: true }).check();
  }
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: /^Countries/ })).toContainText("7");
  const plot = page.getByRole("region", { name: "Population plot" });
  await plot.getByRole("button", { name: "Sources & calculations" }).click();
  for (const name of ["France", "Germany", "China", "India", "Brazil", "Japan", "South Africa"]) await expect(page.getByRole("dialog")).toContainText(name);
  await page.getByRole("button", { name: "Close sources" }).click();
  await page.getByRole("button", { name: /^Variables/ }).click();
  await page.getByRole("checkbox", { name: "HICP annual inflation rate", exact: true }).check();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("region", { name: "HICP annual inflation rate plot" }).getByText("5 selected countries have no coverage for this indicator.")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false);
});
