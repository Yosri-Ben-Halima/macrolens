import { describe, expect, it, vi, afterEach } from "vitest";
import { ApiError, request, selectionQuery, streamAsk } from "./api";
import type { AskStreamEvent } from "./api";
import { formatValue, normalizeSelection, unitFor } from "./types";
import { answer, catalog, series } from "./test-fixtures";
afterEach(() => vi.unstubAllGlobals());
describe("selection and data contract", () => {
  it("distinguishes percentage-point differences from percentage levels", () => {
    expect(formatValue(2, "percentage points")).toBe("2 pp");
    expect(formatValue(2, "percent")).toBe("2%");
    expect(formatValue(2, "percent of GDP")).toBe("2%");
    // The ranking and tiles shorten big numbers to fit; elsewhere they stay exact.
    expect([1463865525, 68997455, 12345, 950].map(value => formatValue(value, "persons", true))).toEqual(["1.46B", "69M", "12.35K", "950"]);
    expect(formatValue(1463865525, "persons")).toBe("1,463,865,525");
  });
  it("resets an indexed selection to published values when the indicator changes", () => {
    const incomeIndicator = { ...catalog.indicators[1], id: "gdp_per_capita" };
    expect(
      normalizeSelection(
        {
          indicator_id: "population",
          countries: ["FRA"],
          transform: "index_100",
          base_period: "2015",
        },
        incomeIndicator,
      ),
    ).toMatchObject({
      indicator_id: "gdp_per_capita",
      transform: "level",
      base_period: undefined,
    });
  });
  it("preserves the complete range and base period in export and series queries", () => {
    const query = new URLSearchParams(
      selectionQuery({
        indicator_id: "population",
        countries: ["FRA", "DEU"],
        start_period: "2010",
        end_period: "2023",
        transform: "index_100",
        base_period: "2010",
      }),
    );
    expect(Object.fromEntries(query)).toEqual({
      countries: "FRA,DEU",
      start: "2010",
      end: "2023",
      transform: "index_100",
      base_period: "2010",
      refresh: "false",
    });
  });
  it("resets incompatible countries, ranges and rate transformations when selecting a monthly series", () => {
    expect(
      normalizeSelection(
        {
          indicator_id: "population",
          countries: ["USA"],
          transform: "index_100",
          base_period: "2020",
          start_period: "2010",
        },
        catalog.indicators[2],
      ),
    ).toEqual({
      indicator_id: "cpi_monthly",
      countries: ["FRA"],
      transform: "level",
      base_period: undefined,
      start_period: undefined,
      end_period: undefined,
    });
  });
  it("labels index units independently from the original population unit", () => {
    expect(
      unitFor({
        ...series("population"),
        transform: "index_100",
        base_period: "2020",
      }),
    ).toBe("Index (2020 = 100)");
  });
  it("surfaces the API error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({
          error: {
            code: "INVALID_SELECTION",
            message: "Choose a valid base period.",
            retryable: false,
          },
        }),
      }),
    );
    await expect(request("/api/v1/series/population")).rejects.toMatchObject({
      message: "Choose a valid base period.",
      code: "INVALID_SELECTION",
      retryable: false,
    });
  });
  it("preserves abort signals instead of disguising cancellation as connection failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new DOMException("Aborted", "AbortError")),
    );
    await expect(request("/api/v1/catalog")).rejects.toMatchObject({
      name: "AbortError",
    });
  });
  it("gives a recoverable connection error when the API cannot be reached", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );
    await expect(request("/api/v1/catalog")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("streamed Ask transport", () => {
  it("explains how to recover when an older server lacks the streaming endpoint", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 405, json: async () => ({ detail: "Method Not Allowed" }) }));
    await expect(streamAsk("Summarize GDP growth", { indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" }, 0, () => {})).rejects.toThrow("Restart the local app");
  });
  it("rejects an oversized question before opening the stream", async () => {
    vi.stubGlobal("fetch", vi.fn());
    await expect(
      streamAsk(
        "a".repeat(2001),
        { indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" },
        0,
        () => {},
      ),
    ).rejects.toMatchObject({ code: "INVALID_REQUEST", retryable: false });
    expect(fetch).not.toHaveBeenCalled();
  });
  function responseFor(chunks: Uint8Array[]) {
    return {
      ok: true,
      body: new ReadableStream<Uint8Array>({
        start(controller) {
          chunks.forEach((chunk) => controller.enqueue(chunk));
          controller.close();
        },
      }),
    };
  }
  const context = {
    indicator_id: "gdp_growth",
    countries: ["FRA"],
    transform: "level",
  };
  it("retains numeric citation markdown and forwards resolved contexts in only the last six messages", async () => {
    const delta = "The 2024 observation rose [1](#evidence-E1).";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(responseFor([
      new TextEncoder().encode(`event: answer_delta\ndata: ${JSON.stringify({ delta })}\n\nevent: result\ndata: ${JSON.stringify(answer)}\n\n`),
    ])));
    const resolved = { ...context, countries: ["DEU"], start_period: "2019", end_period: "2024" };
    const conversation = Array.from({ length: 8 }, (_, index) => ({
      role: index % 2 ? "assistant" as const : "user" as const,
      content: `Turn ${index}`,
      ...(index % 2 ? { context: resolved } : {}),
    }));
    const events: AskStreamEvent[] = [];
    await streamAsk("Compare that", context, 0, (event) => events.push(event), undefined, conversation);
    const body = JSON.parse(vi.mocked(fetch).mock.calls[0][1]!.body as string);
    expect(body.conversation).toEqual(conversation.slice(-6));
    expect(events[0]).toEqual({ event: "answer_delta", data: { delta } });
  });
  it("exposes Retry-After as an actionable rate-limit delay without losing the API error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 429,
      headers: new Headers({ "Retry-After": "17" }),
      json: async () => ({ error: { code: "RATE_LIMITED", message: "Please wait before trying again.", retryable: true } }),
    }));
    await expect(streamAsk("Explain", context, 0, () => {})).rejects.toMatchObject({
      code: "RATE_LIMITED", retryable: true, retryAfterSeconds: 17,
      message: "Please wait before trying again. Retry in 17 seconds.",
    });
  });
  it("reports a proxy's HTML error page as a connection problem", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: async () => { throw new SyntaxError("Unexpected token '<'"); },
    }));
    await expect(request("/api/v1/catalog")).rejects.toMatchObject({
      code: "NETWORK_ERROR", message: "Cannot reach MacroLens. Check the API connection and retry.",
    });
  });
  it("delivers app_action events and rejects malformed ones", async () => {
    const change = { action: { page: "explore", explore: { countries: ["FRA", "DEU"] } }, omitted: [], changes: [{ label: "Countries", after: "France, Germany" }] };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(responseFor([
      new TextEncoder().encode(`event: app_action
data: ${JSON.stringify(change)}

event: result
data: ${JSON.stringify(answer)}

`),
    ])));
    const events: AskStreamEvent[] = [];
    await streamAsk("Show France and Germany", context, 0, (event) => events.push(event));
    expect(events[0]).toEqual({ event: "app_action", data: change });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(responseFor([
      new TextEncoder().encode(`event: app_action
data: ${JSON.stringify({ action: "explore" })}

`),
    ])));
    await expect(streamAsk("Show", context, 0, () => {})).rejects.toMatchObject({ message: expect.stringMatching(/invalid stream event/) });
  });
  it("decodes split UTF-8 and SSE lines, delivering text before the final result", async () => {
    const encoded = new TextEncoder().encode(
      `: keepalive\r\nevent: status\r\ndata: {"message":"Checking sources"}\r\n\r\nevent: answer_delta\r\ndata: {"delta":"Économie"}\r\n\r\nevent: result\r\ndata: ${JSON.stringify(answer)}\r\n\r\n`,
    );
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          responseFor(Array.from(encoded, (byte) => new Uint8Array([byte]))),
        ),
    );
    const events: AskStreamEvent[] = [];
    const result = await streamAsk("Explain", context, 0, (event) =>
      events.push(event),
    );
    expect(events.map((event) => event.event)).toEqual([
      "status",
      "answer_delta",
      "result",
    ]);
    expect(events[1]).toEqual({
      event: "answer_delta",
      data: { delta: "Économie" },
    });
    expect(result.request_id).toBe(answer.request_id);
    expect(vi.mocked(fetch).mock.calls[0][1]).toMatchObject({
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
    });
  });
  it("handles multiline data and an unterminated final SSE record", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          responseFor([
            new TextEncoder().encode(
              `event: tool_start\ndata: {"call_id":"T1",\ndata: "name":"get_series"}\n\nevent: result\ndata: ${JSON.stringify(answer)}`,
            ),
          ]),
        ),
    );
    const events: AskStreamEvent[] = [];
    await streamAsk("Explain", context, 0, (event) => events.push(event));
    expect(events[0]).toEqual({
      event: "tool_start",
      data: { call_id: "T1", name: "get_series" },
    });
    expect(events.at(-1)?.event).toBe("result");
  });
  it("rejects a server stream error and never reports it as a completed answer", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          responseFor([
            new TextEncoder().encode(
              'event: error\ndata: {"code":"MODEL_UNAVAILABLE","message":"The model is unavailable."}\n\n',
            ),
          ]),
        ),
    );
    await expect(
      streamAsk("Explain", context, 0, () => {}),
    ).rejects.toMatchObject({
      code: "MODEL_UNAVAILABLE",
      message: "The model is unavailable.",
    });
  });
  it("reports a prematurely closed stream rather than accepting a partial answer as final", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          responseFor([
            new TextEncoder().encode(
              'event: answer_delta\ndata: {"delta":"Partial"}\n\n',
            ),
          ]),
        ),
    );
    await expect(
      streamAsk("Explain", context, 0, () => {}),
    ).rejects.toMatchObject({ code: "INCOMPLETE_STREAM" });
  });
  it("cancels a pending reader immediately when Stop aborts the request", async () => {
    const cancel = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({ ok: true, body: new ReadableStream({ cancel }) }),
    );
    const controller = new AbortController();
    const result = streamAsk(
      "Explain",
      context,
      0,
      () => {},
      controller.signal,
    );
    await Promise.resolve();
    controller.abort();
    await expect(result).rejects.toMatchObject({ name: "AbortError" });
    expect(cancel).toHaveBeenCalled();
  });
});
