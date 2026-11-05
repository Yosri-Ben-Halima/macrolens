import type {
  AskResult,
  Capabilities,
  Catalog,
  Comparison,
  Overview,
  Selection,
  Series,
} from "./types";
export class ApiError extends Error {
  constructor(
    message: string,
    public code = "NETWORK_ERROR",
    public retryable = true,
  ) {
    super(message);
  }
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
  const data = await response.json();
  if (!response.ok)
    throw new ApiError(
      data.error?.message ?? "The request could not be completed.",
      data.error?.code,
      data.error?.retryable,
    );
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
export const api = {
  catalog: (signal?: AbortSignal) =>
    request<Catalog>("/api/v1/catalog", signal),
  capabilities: (signal?: AbortSignal) =>
    request<Capabilities>("/api/v1/runtime/capabilities", signal),
  overview: (country: string, refresh: boolean, signal?: AbortSignal) =>
    request<Overview>(
      `/api/v1/overview?country=${encodeURIComponent(country)}&refresh=${refresh}`,
      signal,
    ),
  series: (selection: Selection, refresh: boolean, signal?: AbortSignal) =>
    request<Series>(
      `/api/v1/series/${encodeURIComponent(selection.indicator_id)}?${selectionQuery(selection, refresh)}`,
      signal,
    ),
  compare: (selection: Selection, signal?: AbortSignal) =>
    request<Comparison>("/api/v1/analytics/compare", signal, selection),
  ask: (
    message: string,
    context: Selection,
    context_revision: number,
    signal?: AbortSignal,
    conversation: { role: string; content: string }[] = [],
  ) =>
    request<AskResult>("/api/v1/ask", signal, {
      message,
      context,
      context_revision,
      conversation,
    }),
};
