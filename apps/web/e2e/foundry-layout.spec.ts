import { test, expect } from "@playwright/test";

test.skip(({ isMobile }) => isMobile, "viewport widths are set per test");

for (const width of [768, 940, 1200, 1440]) {
  test(`Data Foundry blocks 1-4 never overlap at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 917 });
    await page.goto("/foundry");
    const blocks = page.locator(".fa-block");
    await expect(blocks).toHaveCount(4);
    await expect(page.getByRole("button", { name: /Run feasibility check/ })).toBeVisible();
    const boxes = await blocks.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().toJSON() as DOMRect));
    for (const box of boxes) expect(box.width).toBeGreaterThan(200);
    for (let i = 0; i < boxes.length; i++)
      for (let j = i + 1; j < boxes.length; j++) {
        const [a, b] = [boxes[i], boxes[j]];
        const overlap = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        expect(overlap, `block ${i + 1} overlaps block ${j + 1}`).toBe(false);
      }
  });
}
