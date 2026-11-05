import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("refresh") === "true") {
      url.searchParams.set("refresh", "false");
      await route.continue({ url: url.href });
    } else await route.continue();
  });
});
test("explore, compare, inspect sources and download data", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "The economy, in perspective." }),
  ).toBeVisible();
  await page
    .getByLabel("Indicator", { exact: true })
    .selectOption("population");
  await page.getByLabel("Germany", { exact: true }).check();
  await page.getByRole("link", { name: "Compare", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Compare the selected countries" }),
  ).toBeVisible();
  await page
    .getByLabel("Transformation", { exact: true })
    .selectOption("index_100");
  await page.getByLabel("Base period", { exact: true }).fill("2020");
  await page.getByLabel("Start period", { exact: true }).fill("2020");
  await page.getByLabel("End period", { exact: true }).fill("2023");
  await page.getByRole("button", { name: "Apply range", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Sources & calculations" }),
  ).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: "Sources & calculations" }).click();
  await expect(
    page.getByRole("dialog").getByText("Executed calculation"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close sources" }).click();
  const csv = page.getByRole("link", { name: "CSV", exact: true });
  await expect(csv).toHaveAttribute("href", /transform=index_100/);
  await expect(csv).toHaveAttribute("href", /base_period=2020/);
  const response = await page.request.get((await csv.getAttribute("href"))!);
  expect(response.status()).toBe(200);
  expect(await response.text()).toContain("country");
  await page.getByText("View underlying data", { exact: false }).click();
  await expect(page.getByRole("table").first()).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > innerWidth + 1,
  );
  expect(overflow).toBe(false);
  await page.screenshot({
    path: testInfo.outputPath("comparison.png"),
    fullPage: true,
  });
});
test("Ask receives shared context, exposes citations and explicitly opens a generated chart", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page
    .getByLabel("Indicator", { exact: true })
    .selectOption("population");
  await expect(
    page.getByRole("button", { name: "Sources & calculations" }),
  ).toBeVisible({ timeout: 30000 });
  if (testInfo.project.name === "mobile")
    await page.getByRole("button", { name: "Ask", exact: true }).click();
  const assistant =
    testInfo.project.name === "mobile"
      ? page.getByRole("dialog")
      : page.locator(".desktop-assistant");
  await assistant
    .getByLabel("Ask about your selection")
    .fill(
      "Create a line chart of population for France using the current selection.",
    );
  const requestPromise = page.waitForRequest(
    (r) => r.url().endsWith("/api/v1/ask") && r.method() === "POST",
  );
  await assistant.getByRole("button", { name: "Send question" }).click();
  const request = await requestPromise;
  expect(request.postDataJSON().context.indicator_id).toBe("population");
  await expect(
    assistant.getByRole("button", { name: /Inspect source/ }).first(),
  ).toBeVisible({ timeout: 30000 });
  await assistant
    .getByRole("button", { name: /Inspect source/ })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Sources & calculations" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close sources" }).click();
  const open = assistant.getByRole("button", { name: "Open in Explore" });
  await expect(open).toBeVisible();
  await open.click();
  await expect(page).toHaveURL(/\/explore$/);
  await expect(page.getByLabel("Indicator", { exact: true })).toHaveValue(
    "population",
  );
  await page.screenshot({ path: testInfo.outputPath("explore.png"), fullPage: true });
});
