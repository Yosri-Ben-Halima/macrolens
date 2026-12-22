import type { AppState } from "./app-state";
import type { ViewChange } from "./agent-actions";
import type {
  AskResult,
  Capabilities,
  Catalog,
  ChatMessage,
  FoundryRecipe,
  FoundryReport,
  Overview,
  ReleaseFeed,
  Selection,
  Series,
  WorldValues,
} from "./types";
export class ApiError extends Error {
  constructor(
    message: string,
    public code = "NETWORK_ERROR",
    public retryable = true,
    public retryAfterSeconds?: number,
  ) {
    super(message);
  }
}
function responseError(
  response: Response,
  error: { message?: string; code?: string; retryable?: boolean } | undefined,
  fallback: string,
) {
  const header = response.headers?.get("Retry-After");
  const delay = header
    ? (/^\d+(?:\.\d+)?$/.test(header)
        ? Number(header)
        : (Date.parse(header) - Date.now()) / 1000)
    : NaN;
  const seconds = Number.isFinite(delay) ? Math.max(0, Math.ceil(delay)) : undefined;
  const message = error?.message ?? fallback;
  return new ApiError(
    seconds === undefined ? message : `${message} Retry in ${seconds} seconds.`,
    error?.code,
    error?.retryable,
    seconds,
  );
}
export async function request<T>(
  path: string,
  signal?: AbortSignal,
  body?: unknown,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      signal,
      ...(body === undefined
        ? {}
        : {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(
      "Cannot reach MacroLens. Check the API connection and retry.",
    );
  }
  // A proxy error page (HTML) during a deploy or wake-up is a connection problem, not a parse error.
  const data = await response.json().catch(() => undefined);
  if (data === undefined)
    throw new ApiError("Cannot reach MacroLens. Check the API connection and retry.");
  if (!response.ok)
    throw responseError(response, data.error, "The request could not be completed.");
  return data as T;
}
export function selectionQuery(selection: Selection, refresh = false) {
  const query = new URLSearchParams({
    countries: selection.countries.join(","),
    transform: selection.transform,
    refresh: String(refresh),
  });
  if (selection.start_period) query.set("start", selection.start_period);
  if (selection.end_period) query.set("end", selection.end_period);
  if (selection.base_period) query.set("base_period", selection.base_period);
  return query.toString();
}

export type AskStreamEvent =
  | {
      event: "status";
      data: { phase?: string; message: string; round?: number };
    }
  | { event: "tool_start"; data: { call_id: string; name: string } }
  | {
      event: "tool_result";
      data: { call_id: string; name: string; ok: boolean };
    }
  | { event: "answer_delta"; data: { delta: string } }
  | { event: "result"; data: AskResult }
  | { event: "app_action"; data: ViewChange }
  | { event: "error"; data: { code: string; message: string } };

export async function streamAsk(
  message: string,
  context: Selection,
  context_revision: number,
  onEvent: (event: AskStreamEvent) => void,
  signal?: AbortSignal,
  conversation: ChatMessage[] = [],
  appState?: AppState,
): Promise<AskResult> {
  signal?.throwIfAborted();
  if (message.trim().length > 2000)
    throw new ApiError(
      "Keep your question to 2,000 characters or fewer.",
      "INVALID_REQUEST",
      false,
    );
  let response: Response;
  try {
    response = await fetch("/api/v1/ask/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({
        message,
        context,
        context_revision,
        conversation: conversation.slice(-6),
        ...(appState ? { app_state: appState } : {}),
      }),
      signal,
    });
  } catch (error) {
    if (
      signal?.aborted ||
      (error instanceof DOMException && error.name === "AbortError")
    )
      throw error;
    throw new ApiError(
      "Cannot reach MacroLens. Check the API connection and retry.",
    );
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw responseError(
      response,
      data.error,
      [404, 405].includes(response.status)
        ? "Ask is unavailable on this server version. Restart the local app and refresh the page."
        : "The assistant request could not be completed.",
    );
  }
  if (!response.body)
    throw new ApiError(
      "Streaming is unavailable. Retry the request.",
      "STREAM_UNAVAILABLE",
    );
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "";
  let dataLines: string[] = [];
  let result: AskResult | undefined;
  const abort = () => {
    void reader.cancel().catch(() => {});
  };
  signal?.addEventListener("abort", abort, { once: true });
  function dispatch() {
    if (!dataLines.length) {
      eventName = "";
      return;
    }
    const name = eventName;
    const json = dataLines.join("\n");
    eventName = "";
    dataLines = [];
    if (
      ![
        "status",
        "tool_start",
        "tool_result",
        "answer_delta",
        "app_action",
        "result",
        "error",
      ].includes(name)
    )
      return;
    let data: Record<string, unknown>;
    try {
      data = JSON.parse(json);
    } catch {
      throw new ApiError(
        "The assistant sent an unreadable stream. Retry the request.",
        "INVALID_STREAM",
      );
    }
    if (
      !data ||
      typeof data !== "object" ||
      (name === "answer_delta" && typeof data.delta !== "string") ||
      (name === "status" && typeof data.message !== "string") ||
      (name === "app_action" &&
        (!data.action || typeof data.action !== "object" || !Array.isArray(data.omitted) || !Array.isArray(data.changes))) ||
      ((name === "tool_start" || name === "tool_result") &&
        (typeof data.call_id !== "string" || typeof data.name !== "string")) ||
      (name === "result" &&
        (typeof data.context_revision !== "number" ||
          typeof data.answer_markdown !== "string" ||
          !Array.isArray(data.evidence))) ||
      (name === "error" &&
        (typeof data.message !== "string" || typeof data.code !== "string"))
    ) {
      throw new ApiError(
        "The assistant sent an invalid stream event. Retry the request.",
        "INVALID_STREAM",
      );
    }
    const event = { event: name, data } as AskStreamEvent;
    onEvent(event);
    if (event.event === "result") result = event.data;
    if (event.event === "error")
      throw new ApiError(event.data.message, event.data.code);
  }
  function line(value: string) {
    if (!value) {
      dispatch();
      return;
    }
    if (value.startsWith(":")) return;
    const separator = value.indexOf(":");
    const field = separator === -1 ? value : value.slice(0, separator);
    let content = separator === -1 ? "" : value.slice(separator + 1);
    if (content.startsWith(" ")) content = content.slice(1);
    if (field === "event") eventName = content;
    if (field === "data") dataLines.push(content);
  }
  function consume(final = false) {
    while (!result) {
      const end = buffer.search(/[\r\n]/);
      if (
        end === -1 ||
        (!final && buffer[end] === "\r" && end === buffer.length - 1)
      )
        break;
      const value = buffer.slice(0, end);
      const length = buffer[end] === "\r" && buffer[end + 1] === "\n" ? 2 : 1;
      buffer = buffer.slice(end + length);
      line(value);
    }
    if (final && !result) {
      if (buffer) line(buffer);
      buffer = "";
      dispatch();
    }
  }
  try {
    while (!result) {
      signal?.throwIfAborted();
      const { value, done } = await reader.read();
      signal?.throwIfAborted();
      buffer += decoder.decode(value, { stream: !done });
      consume(done);
      if (done) break;
    }
    if (!result)
      throw new ApiError(
        "The connection closed before the answer finished. Retry the request.",
        "INCOMPLETE_STREAM",
      );
    return result;
  } finally {
    signal?.removeEventListener("abort", abort);
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
async function foundryBuild(recipe: FoundryRecipe, format: "csv" | "parquet", signal?: AbortSignal) {
  let response: Response;
  try {
    response = await fetch(`/api/v1/foundry/build?format=${format}`, {
      signal, method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(recipe),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Cannot reach MacroLens. Check the API connection and retry.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw responseError(response, data.error, "The dataset could not be built.");
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  return { blob: await response.blob(), filename: name ?? `macrolens-dataset.${format}`, rows: Number(response.headers.get("X-Dataset-Rows") ?? 0) };
}
export const api = {
  streamAsk,
  foundryBuild,
  foundryCheck: (recipe: FoundryRecipe, format: "csv" | "parquet", signal?: AbortSignal) =>
    request<FoundryReport>(`/api/v1/foundry/check?format=${format}`, signal, recipe),
  catalog: (signal?: AbortSignal) =>
    request<Catalog>("/api/v1/catalog", signal),
  capabilities: (signal?: AbortSignal) =>
    request<Capabilities>("/api/v1/runtime/capabilities", signal),
  overview: (country: string, refresh: boolean, signal?: AbortSignal) =>
    request<Overview>(
      `/api/v1/overview?country=${encodeURIComponent(country)}&refresh=${refresh}`,
      signal,
    ),
  world: (indicatorId: string, signal?: AbortSignal) =>
    request<WorldValues>(`/api/v1/world/${encodeURIComponent(indicatorId)}`, signal),
  releases: (signal?: AbortSignal) => request<ReleaseFeed>("/api/v1/releases", signal),
  series: (selection: Selection, refresh: boolean, signal?: AbortSignal) =>
    request<Series>(
      `/api/v1/series/${encodeURIComponent(selection.indicator_id)}?${selectionQuery(selection, refresh)}`,
      signal,
    ),
};
