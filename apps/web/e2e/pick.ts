import type { Page } from "@playwright/test";

/** Adds a variable in Explore's Variables picker and focuses its plot, as a user would. */
export async function pickVariable(page: Page, label: string) {
  await page.getByRole("button", { name: /^Variables/ }).click();
  await page.getByRole("checkbox", { name: label, exact: true }).check();
  await page.keyboard.press("Escape");
  await page.getByRole("region", { name: `${label} plot` }).getByRole("button", { name: "Use in Ask" }).click();
}
