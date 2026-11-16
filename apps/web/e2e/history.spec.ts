import { expect, test } from "@playwright/test";

test("charts load full history, open on recent observations and offer range buttons per frequency", async ({ page }, info) => {
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": info.project.name === "mobile" ? "192.0.2.241" : "192.0.2.240" });
  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    if (url.searchParams.has("refresh")) url.searchParams.set("refresh", "false");
    await route.continue({ url: url.href });
  });
  await page.goto("/explore");
  await expect(page.getByRole("slider")).toHaveCount(0);
  await page.getByLabel("Find indicator", { exact: true }).selectOption("population");
  const plot = page.getByRole("region", { name: "Population plot" });
  await expect(plot).toBeVisible();
  const response = await page.request.get("/api/v1/series/population?countries=FRA&start=1960&end=2025&refresh=false");
  expect(response.ok()).toBe(true);
  expect((await response.json()).observations.some((row: { period: string; value: number | null }) => row.period === "1960" && row.value !== null)).toBe(true);
  const ranges = plot.getByRole("group", { name: "Population visible period" });
  await expect(ranges.getByRole("button")).toHaveText(["10Y", "20Y", "50Y", "Max"]);
  await ranges.getByRole("button", { name: "Max" }).click();
  await expect(ranges.getByRole("button", { name: "Max" })).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("Find indicator", { exact: true }).selectOption("hicp_annual_rate");
  await page.getByRole("button", { name: /^Variables/ }).click();
  await page.getByRole("checkbox", { name: "GDP growth", exact: true }).uncheck();
  await page.keyboard.press("Escape");
  // Monthly data gets shorter spans.
  await expect(page.getByRole("group", { name: /HICP.*visible period/ }).getByRole("button")).toHaveText(["1Y", "3Y", "5Y", "10Y", "Max"]);
  await page.screenshot({ path: `../../docs/evidence/full-history-${info.project.name}.png` });
});
