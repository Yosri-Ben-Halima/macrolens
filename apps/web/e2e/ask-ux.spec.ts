import { test, expect } from "@playwright/test";
import type { Page, TestInfo } from "@playwright/test";

test.beforeEach(async ({ page }, info) => {
  // Distinct local test clients retain the production request limiter.
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": `192.0.2.${30 + info.line + (info.project.name === "mobile" ? 40 : 0)}` });
  await page.route("**/api/v1/**", async route => {
    const url = new URL(route.request().url());
    const headers = { ...route.request().headers(), "x-forwarded-for": `192.0.2.${30 + info.line + (info.project.name === "mobile" ? 40 : 0)}` };
    if (url.searchParams.get("refresh") === "true") {
      url.searchParams.set("refresh", "false");
      await route.continue({ url: url.href, headers });
    } else await route.continue({ headers });
  });
});

async function openAsk(page: Page, info: TestInfo, allCountries = false) {
  await page.goto("/explore");
  await page.getByLabel("Find indicator", { exact: true }).selectOption("population");
  if (allCountries) {
    await page.getByRole("button", { name: /^Countries/ }).click();
    for (const country of ["Germany", "United States", "United Kingdom", "Tunisia"]) {
      await page.getByLabel("Find countries", { exact: true }).fill(country);
      await page.getByRole("checkbox", { name: country, exact: true }).check();
    }
    await page.keyboard.press("Escape");
  }
  if (info.project.name === "mobile") await page.getByRole("button", { name: "Ask", exact: true }).click();
  return info.project.name === "mobile" ? page.locator(".assistant-drawer .assistant") : page.locator(".desktop-assistant .assistant");
}

test("Ask displays provider cooldown without presenting it as an analysis", async ({ page }, info) => {
  await page.route("**/api/v1/runtime/capabilities", route => route.fulfill({ json: { ai_enabled: true, agent_mode: "live" } }));
  await page.route("**/api/v1/ask/stream", async route => {
    const request = route.request().postDataJSON();
    const result = { request_id: "provider-cooldown-test", context_revision: request.context_revision,
      request_context: request.context, resolved_context: request.context, fallback: true,
      answer_markdown: "The AI provider is rate-limiting this analysis. Please retry in 1 second.",
      retry_after_seconds: 1, evidence: [], chart_spec: null, tool_trace: [], warnings: [] };
    await route.fulfill({ contentType: "text/event-stream", body:
      `event: status\ndata: ${JSON.stringify({ phase: "waiting_model", message: "Waiting for AI" })}\n\nevent: result\ndata: ${JSON.stringify(result)}\n\n` });
  });
  const ask = await openAsk(page, info);
  await ask.getByLabel("Ask about your selection").fill("what about 1979");
  await ask.getByRole("button", { name: "Send question" }).click();
  await expect(ask.getByText("AI unavailable", { exact: true })).toBeVisible();
  await expect(ask.getByText("Guided fallback", { exact: true })).toHaveCount(0);
  await expect(ask.locator(".live-activity summary")).toHaveText("Request status");
  await expect(ask.getByRole("button", { name: "Retry question", exact: true })).toBeEnabled({ timeout: 4000 });
  await page.screenshot({ path: "../../docs/evidence/ask-provider-cooldown.png" });
});

test("Ask source inspection shows a dated official report and its original link", async ({ page }, info) => {
  await page.route("**/api/v1/ask/stream", async route => {
    const request = route.request().postDataJSON();
    const result = { request_id: "official-context-test", context_revision: request.context_revision,
      fallback: false, answer_markdown: "The World Bank report discusses food price pressures. This is source context rather than causal identification. [E1]",
      evidence: [{ evidence_id: "E1", purpose: "context", data: { publications: [{ title: "Tunisia Economic Monitor",
        published_at: "2024-05-01", source: "World Bank", abstract: "Food price pressures eased.",
        url: "https://documents.worldbank.org/curated/en/123" }], limitation: "Report context does not identify causality." } }],
      chart_spec: null, tool_trace: [{ name: "find_publications", ok: true }], warnings: [] };
    await route.fulfill({ contentType: "text/event-stream", body: `event: result\ndata: ${JSON.stringify(result)}\n\n` });
  });
  const ask = await openAsk(page, info);
  await ask.getByLabel("Ask about your selection").fill("Find official context for inflation.");
  await ask.getByRole("button", { name: "Send question" }).click();
  await ask.getByRole("button", { name: /Inspect source/ }).click();
  const inspector = page.getByRole("dialog", { name: "Sources and calculations", exact: true });
  await expect(inspector.getByText("World Bank · Published 2024-05-01")).toBeVisible();
  await expect(inspector.getByRole("link", { name: "Read original report" })).toHaveAttribute("href", "https://documents.worldbank.org/curated/en/123");
  await page.screenshot({ path: "../../docs/evidence/ask-official-context.png" });
});

test("Ask keeps tool activity, follow-ups, sources and reading position", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  const ask = await openAsk(page, info, true);
  const input = ask.getByLabel("Ask about your selection");
  await expect(ask.getByRole("button", { name: "Send question" })).toBeDisabled();
  await input.fill("Compare all five countries using the selected population data and cite the observations.");
  await ask.evaluate(element => {
    const states = new Set<string>();
    (window as unknown as { streamingStates: Set<string> }).streamingStates = states;
    new MutationObserver(() => {
      const text = element.querySelector(".answer-streaming .markdown")?.textContent;
      if (text) states.add(text);
    }).observe(element, { childList: true, subtree: true, characterData: true });
  });
  const requestPromise = page.waitForRequest(request => request.url().endsWith("/api/v1/ask/stream"));
  await input.press("Enter");
  const request = await requestPromise;
  expect(request.postDataJSON().context.countries).toHaveLength(5);
  await expect(ask.locator(".live-activity summary").first()).toContainText("Tool activity");
  await expect(ask.getByRole("button", { name: "Stop generating" })).toBeHidden({ timeout: 15000 });
  // Calculated fixture answers are atomic; model streaming has a separate progressive-provider check.
  await expect(ask.locator(".answer .markdown").first()).not.toBeEmpty();
  await expect(ask.getByRole("button", { name: /Inspect source/ }).first()).toBeVisible();
  await ask.locator(".answer-label").first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: `../../docs/evidence/ask-${info.project.name === "mobile" ? "mobile" : "desktop"}.png` });
  await info.attach("ask-ui-metrics", { contentType: "application/json", body: JSON.stringify(await ask.evaluate(element => ({
    answerFont: getComputedStyle(element.querySelector(".markdown")!).fontSize,
    controls: [...element.querySelectorAll("button, summary, textarea")].map(control => ({ label: control.getAttribute("aria-label") ?? control.textContent?.trim(), width: control.getBoundingClientRect().width, height: control.getBoundingClientRect().height })).filter(control => control.width > 0),
  })), null, 2) });
  await ask.getByRole("button", { name: /Inspect source/ }).first().click();
  await expect(page.getByRole("heading", { name: "Sources & calculations" })).toBeVisible();
  await page.getByRole("button", { name: "Close sources" }).click();

  await input.fill("Explain the latest observation.");
  await input.press("Shift+Enter");
  expect(await input.inputValue()).toContain("\n");
  expect(await ask.locator(".chat-turn").count()).toBe(1);
  const followupRequest = page.waitForRequest(request => request.url().endsWith("/api/v1/ask/stream"));
  await input.press("Enter");
  const second = await followupRequest;
  expect(second.postDataJSON().conversation).toHaveLength(2);
  await expect(ask.locator(".chat-turn")).toHaveCount(2);
  await expect(ask.getByRole("button", { name: "Stop generating" })).toBeHidden({ timeout: 15000 });
  await input.fill("Keep this follow-up draft");
  await ask.locator(".assistant-body").evaluate(element => { element.scrollTop = 0; element.dispatchEvent(new Event("scroll", { bubbles: true })); });
  await expect(ask.getByRole("button", { name: "Jump to latest" })).toBeVisible();
  await ask.getByRole("button", { name: "Jump to latest" }).click();
  await expect(input).toHaveValue("Keep this follow-up draft");
  if (info.project.name === "mobile") {
    await ask.getByRole("button", { name: "Close assistant" }).click();
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await info.attach("mobile-reopen-state", { contentType: "application/json", body: JSON.stringify({
      turnsAfterReopen: await ask.locator(".chat-turn").count(),
      draftAfterReopen: await input.inputValue(),
    }) });
  }
  await page.screenshot({ path: info.outputPath("ask-complete.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false);
  expect(errors).toEqual([]);
});

test("Ask Stop cancels an outstanding request without discarding the next draft", async ({ page }, info) => {
  const ask = await openAsk(page, info);
  let release!: () => void;
  await page.route("**/api/v1/ask/stream", async route => {
    await new Promise<void>(resolve => { release = resolve; });
    await route.abort().catch(() => {});
  });
  const input = ask.getByLabel("Ask about your selection");
  await input.fill("Summarize population");
  await input.press("Enter");
  await expect(ask.getByRole("button", { name: "Stop generating" })).toBeVisible();
  await input.fill("My next question");
  await ask.getByRole("button", { name: "Stop generating" }).click();
  release?.();
  await expect(ask.getByText(/Stopped/).first()).toBeVisible();
  await expect(input).toHaveValue("My next question");
  await expect(ask.getByRole("button", { name: "Send question" })).toBeEnabled();
});

test("Ask explains a failed request and supports a successful retry", async ({ page }, info) => {
  const ask = await openAsk(page, info);
  let fail = true;
  await page.route("**/api/v1/ask/stream", async route => {
    if (fail) {
      fail = false;
      await route.fulfill({ status: 429, contentType: "application/json", body: JSON.stringify({ error: { code: "RATE_LIMIT", message: "Please wait before trying again", retryable: true } }) });
    } else await route.continue();
  });
  await ask.getByLabel("Ask about your selection").fill("Summarize population");
  await ask.getByRole("button", { name: "Send question" }).click();
  await expect(ask.getByRole("alert")).toContainText("Please wait");
  await ask.getByRole("button", { name: "Retry question" }).click();
  await expect(ask.getByRole("button", { name: /Inspect source/ }).first()).toBeVisible({ timeout: 15000 });
  await expect(ask.getByRole("button", { name: "Stop generating" })).toBeHidden();
});

test("Overview numeric values stay inside their cards at dense breakpoints", async ({ page }, info) => {
  for (const width of [1440, 1155, 1024, 768, 390]) {
    await page.setExtraHTTPHeaders({ "X-Forwarded-For": `192.0.2.${100 + [1440, 1155, 1024, 768, 390].indexOf(width) + (info.project.name === "mobile" ? 10 : 0)}` });
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Economic snapshot" })).toBeVisible();
    await expect(page.locator(".snapshot-metric")).toHaveCount(6);
    const overflow = await page.locator(".snapshot-metric").evaluateAll(cards => cards.some(card => {
      const metric = card.querySelector("strong")!.getBoundingClientRect();
      const bounds = card.getBoundingClientRect();
      return metric.right > bounds.right + 1 || metric.left < bounds.left - 1;
    }));
    expect(overflow, `metric overflow at ${width}px`).toBe(false);
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false);
  }
});
