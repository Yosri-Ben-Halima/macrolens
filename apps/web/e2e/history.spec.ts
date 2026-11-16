import { expect, test } from "@playwright/test";

test("full observed history drives sliders and remains available in charts and exports", async ({ page }, info) => {
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": info.project.name === "mobile" ? "192.0.2.241" : "192.0.2.240" });
  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    if (url.searchParams.has("refresh")) url.searchParams.set("refresh", "false");
    await route.continue({ url: url.href });
  });
  await page.goto("/explore");
  await expect(page.getByRole("slider", { name: "Minimum year" })).toHaveAttribute("min", "1960");
  await expect(page.getByRole("slider", { name: "Minimum year" })).toHaveValue("1960");
  await page.getByLabel("Find indicator", { exact: true }).selectOption("population");
  const plot = page.getByRole("region", { name: "Population plot" });
  const csv = plot.getByRole("link", { name: "Export Population chart data as CSV" });
  await expect(csv).toHaveAttribute("href", /start=1960/);
  const exported = await page.request.get((await csv.getAttribute("href"))!);
  expect(exported.ok()).toBe(true);
  expect(await exported.text()).toContain("1960");
  const response = await page.request.get("/api/v1/series/population?countries=FRA&start=1960&end=2025&refresh=false");
  expect(response.ok()).toBe(true);
  expect((await response.json()).observations.some((row: { period: string; value: number | null }) => row.period === "1960" && row.value !== null)).toBe(true);
  await page.getByRole("slider", { name: "Minimum year" }).press("End");
  await page.getByRole("button", { name: "All available years" }).click();
  await expect(page.getByRole("slider", { name: "Minimum year" })).toHaveValue("1960");
  await page.getByLabel("Find indicator", { exact: true }).selectOption("hicp_annual_rate");
  await page.getByRole("button", { name: /^Variables/ }).click();
  await page.getByRole("checkbox", { name: "GDP growth", exact: true }).uncheck();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("slider", { name: "Minimum year" })).toHaveAttribute("min", "1997");
  await expect(page.getByRole("slider", { name: "Minimum year" })).toHaveValue("1997");
  await page.screenshot({ path: `../../docs/evidence/full-history-${info.project.name}.png` });
});
