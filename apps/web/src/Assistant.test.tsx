import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import type { AskStreamEvent } from "./api";
import type { AskResult } from "./types";
import { answer, catalog, series } from "./test-fixtures";
vi.mock("./api", async (importOriginal) => {
  const original = await importOriginal<typeof import("./api")>();
  return { ...original, api: { ...original.api, streamAsk: vi.fn() } };
});
vi.mock("./Chart", () => ({
  default: ({ series: data }: { series: ReturnType<typeof series> }) => (
    <div data-testid="answer-chart">
      {data.indicator.id} {data.countries.join(",")}
    </div>
  ),
}));
import Assistant from "./Assistant";
let emit: (event: AskStreamEvent) => void;
let resolve: (answer: AskResult) => void;
const props = () => ({
  catalog,
  selection: {
    indicator_id: "gdp_growth",
    countries: ["FRA"],
    transform: "level",
  },
  revision: 0,
  capabilities: { ai_enabled: true, agent_mode: "live" as const },
  openChart: vi.fn(),
  inspect: vi.fn(),
  close: vi.fn(),
});
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.streamAsk).mockImplementation(
    (_message, _selection, _revision, onEvent) => {
      emit = onEvent;
      return new Promise((done) => {
        resolve = done;
      });
    },
  );
});
afterEach(() => { cleanup(); vi.useRealTimers(); });
describe("live assistant", () => {
  it("offers no questions when the server has no AI provider", () => {
    render(<Assistant {...props()} capabilities={{ ai_enabled: false, agent_mode: "disabled" }} />);
    expect(screen.queryByRole("button", { name: "Summarize this trend" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Ask about your selection" })).toBeDisabled();
    expect(screen.getByText("AI answers are turned off on this server.")).toBeInTheDocument();
  });
  it("names the provisioned model under the typing box, and only when answers are live", () => {
    const { unmount } = render(<Assistant {...props()} capabilities={{ ai_enabled: true, agent_mode: "live", provider: "openrouter", model: "nvidia/nemotron-3-ultra-550b-a55b" }} />);
    expect(screen.getByTitle("The model answering on this server")).toHaveTextContent("Modelnvidia/nemotron-3-ultra-550b-a55b · OpenRouter");
    unmount();
    render(<Assistant {...props()} capabilities={{ ai_enabled: false, agent_mode: "disabled" }} />);
    expect(screen.queryByTitle("The model answering on this server")).not.toBeInTheDocument();
  });
  it("labels a provider limit honestly and enables retry after its countdown", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    vi.useFakeTimers();
    const limited = { ...answer, fallback: true, evidence: [], tool_trace: [],
      retry_after_seconds: 2, answer_markdown: "The AI provider is rate-limiting this analysis. Please retry in 2 seconds.", warnings: [] };
    await act(async () => {
      emit({ event: "status", data: { phase: "waiting_model", message: "Waiting for AI" } });
      emit({ event: "result", data: limited });
      resolve(limited);
    });
    expect(screen.getByText("AI unavailable")).toBeVisible();
    expect(screen.queryByText("Guided fallback")).not.toBeInTheDocument();
    expect(screen.getByText("Reasoning · 1 step")).toBeVisible();
    expect(screen.getByRole("button", { name: "Retry in 2s" })).toBeDisabled();
    act(() => vi.advanceTimersByTime(2000));
    expect(screen.getByRole("button", { name: "Retry question" })).toBeEnabled();
  });
  it("paints a received paragraph immediately without artificial playback timers", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    const text = "Observed economic data. ".repeat(30);
    act(() => emit({ event: "answer_delta", data: { delta: text } }));
    expect(document.querySelector(".answer .markdown")?.textContent).toBe(text.trim());
    expect(screen.getByRole("button", { name: "Stop generating" })).toBeVisible();
    const final = { ...answer, answer_markdown: text };
    await act(async () => {
      emit({ event: "result", data: final });
      resolve(final);
    });
    expect(screen.getByRole("button", { name: /Inspect source/ })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Stop generating" })).not.toBeInTheDocument();
  });
  it("preserves a follow-up draft typed while an answer is in progress", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    const input = screen.getByLabelText("Ask about your selection");
    await user.type(input, "My next question");
    await act(async () => {
      emit({ event: "result", data: answer });
      resolve(answer);
    });
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "Stop generating" }),
      ).not.toBeInTheDocument(),
    );
    expect(input).toHaveValue("My next question");
  });
  it("does not pull a reader away from earlier text and offers Jump to latest", async () => {
    const user = userEvent.setup();
    const { container } = render(<Assistant {...props()} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    const body = container.querySelector(".assistant-body")!;
    Object.defineProperties(body, {
      scrollHeight: { value: 1000, configurable: true },
      clientHeight: { value: 300, configurable: true },
    });
    body.scrollTop = 100;
    fireEvent.scroll(body);
    act(() =>
      emit({ event: "answer_delta", data: { delta: "New text arrives." } }),
    );
    await screen.findByText("New text arrives.");
    expect(body.scrollTop).toBe(100);
    await user.click(screen.getByRole("button", { name: "Jump to latest" }));
    expect(body.scrollTop).toBe(1000);
  });
  it("shows real tool progress and streamed answer text before a final result exists", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    act(() => {
      emit({
        event: "status",
        data: {
          phase: "checking_context",
          message: "Checking the selected country",
        },
      });
      emit({
        event: "tool_start",
        data: { call_id: "T1", name: "get_series" },
      });
    });
    expect(screen.getByText("Reading your question")).toBeVisible();
    expect(screen.queryByText("Checking the selected country")).not.toBeInTheDocument();
    expect(screen.getByText("Fetching data")).toBeVisible();
    expect(screen.getByText("Reasoning · step 2")).toBeVisible();
    expect(screen.queryByText("get_series")).not.toBeInTheDocument();
    act(() => {
      emit({
        event: "tool_result",
        data: { call_id: "T1", name: "get_series", ok: true },
      });
      emit({ event: "answer_delta", data: { delta: "The latest " } });
    });
    // A sub-second lookup shows no time.
    expect(screen.queryByText(/^\d+\.\ds$/)).not.toBeInTheDocument();
    expect(await screen.findByText("The latest")).toBeVisible();
    act(() =>
      emit({ event: "answer_delta", data: { delta: "value is 110." } }),
    );
    expect(await screen.findByText("The latest value is 110.")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /Inspect source/ }),
    ).not.toBeInTheDocument();
  });
  it("Stop aborts the active request and ignores later deltas", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    act(() =>
      emit({ event: "answer_delta", data: { delta: "Partial answer." } }),
    );
    const signal = vi.mocked(api.streamAsk).mock.calls[0][4]!;
    await user.click(screen.getByRole("button", { name: "Stop generating" }));
    expect(signal.aborted).toBe(true);
    act(() =>
      emit({ event: "answer_delta", data: { delta: "Ignored late text" } }),
    );
    expect(screen.getByText("Partial answer.")).toBeVisible();
    expect(screen.queryByText(/Ignored late text/)).not.toBeInTheDocument();
    expect(screen.getByText("Stopped")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Stop generating" }),
    ).not.toBeInTheDocument();
  });
  it("retains chat and draft, stops work and ignores old events when context changes", async () => {
    const user = userEvent.setup();
    const original = props();
    const { rerender } = render(<Assistant {...original} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    act(() =>
      emit({ event: "answer_delta", data: { delta: "Old context text." } }),
    );
    await user.type(screen.getByLabelText("Ask about your selection"), "Keep this draft");
    const signal = vi.mocked(api.streamAsk).mock.calls[0][4]!;
    rerender(
      <Assistant
        {...original}
        selection={{ ...original.selection, indicator_id: "population" }}
        revision={1}
      />,
    );
    expect(signal.aborted).toBe(true);
    act(() => {
      emit({ event: "answer_delta", data: { delta: "Late outdated answer" } });
      emit({ event: "result", data: answer });
    });
    expect(screen.getByText("Old context text.")).toBeVisible();
    expect(screen.queryByText(/Late outdated answer/)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Ask about your selection")).toHaveValue("Keep this draft");
    expect(screen.queryByRole("button", { name: "Stop generating" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send question" })).toBeEnabled();
  });
  it("keeps an active request, completed history and draft when equivalent context is refocused", async () => {
    const user = userEvent.setup();
    const original = props();
    const { rerender } = render(<Assistant {...original} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    const signal = vi.mocked(api.streamAsk).mock.calls[0][4]!;
    await user.type(screen.getByLabelText("Ask about your selection"), "Keep this draft");
    rerender(<Assistant {...original} selection={{ ...original.selection }} revision={1} />);
    expect(signal.aborted).toBe(false);
    await act(async () => {
      emit({ event: "result", data: answer });
      resolve(answer);
    });
    rerender(<Assistant {...original} revision={2} />);
    expect(screen.getByText(/^Summarize .* using the selected period\.$/)).toBeVisible();
    expect(screen.getByLabelText("Ask about your selection")).toHaveValue("Keep this draft");
    expect(screen.getByRole("button", { name: /Inspect source/ })).toBeVisible();
  });
  it("collapses completed tool activity unless the reader expanded it", async () => {
    const user = userEvent.setup();
    const { container } = render(<Assistant {...props()} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    act(() => emit({ event: "tool_start", data: { call_id: "T1", name: "analyze_series" } }));
    const details = container.querySelector("details")!;
    expect(details.open).toBe(true);
    expect(screen.getByText("Analysing the data")).toBeVisible();
    await act(async () => { emit({ event: "result", data: answer }); resolve(answer); });
    expect(details.open).toBe(false);
    await user.click(details.querySelector("summary")!);
    expect(details.open).toBe(true);
    await user.type(screen.getByLabelText("Ask about your selection"), "Again{Enter}");
    act(() => emit({ event: "tool_start", data: { call_id: "T2", name: "find_indicators" } }));
    expect(screen.getByText("Searching the catalog")).toBeVisible();
    const next = container.querySelectorAll(".tool-trace")[1] as HTMLDetailsElement;
    await user.click(next.querySelector("summary")!);
    await user.click(next.querySelector("summary")!);
    await act(async () => { emit({ event: "result", data: answer }); resolve(answer); });
    expect(next.open).toBe(true);
  });
  it("names steps in plain words, shows the answering indicator and offers Change", async () => {
    const user = userEvent.setup();
    const onChangeContext = vi.fn();
    render(<Assistant {...props()} onChangeContext={onChangeContext} />);
    await user.click(screen.getByRole("button", { name: "Change" }));
    expect(onChangeContext).toHaveBeenCalledOnce();
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    expect(screen.getByRole("status", { name: "MacroLens is answering" })).toBeInTheDocument();
    act(() => emit({ event: "tool_start", data: { call_id: "T1", name: "brand_new_tool" } }));
    expect(screen.getByText("Working")).toBeVisible();
    expect(screen.queryByText(/brand.new.tool/)).not.toBeInTheDocument();
    await act(async () => { emit({ event: "result", data: answer }); resolve(answer); });
    expect(screen.queryByRole("status", { name: "MacroLens is answering" })).not.toBeInTheDocument();
    expect(screen.getByText("Reasoning · 1 step")).toBeVisible();
  });
  it("lists each reasoning step once and hides calls the agent recovered from", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    const thinking = { event: "status", data: { phase: "waiting_model", message: "Analyzing the question and verified facts." } } as const;
    act(() => {
      emit({ event: "status", data: { phase: "checking_context", message: "Resolving the question and analysis context." } });
      emit(thinking);
      for (const [id, name, ok] of [["T1", "analyze_series", true], ["T2", "analyze_series", true], ["T3", "unregistered_tool", false], ["T4", "make_chart", true]] as const) {
        emit({ event: "tool_start", data: { call_id: id, name } });
        emit({ event: "tool_result", data: { call_id: id, name, ok } });
        emit(thinking);
      }
      emit({ event: "status", data: { phase: "checking_answer", message: "Checking the wording against the calculated facts." } });
    });
    await act(async () => { emit({ event: "result", data: answer }); resolve(answer); });
    expect(screen.getByText("Reasoning · 5 steps")).toBeVisible();
    await user.click(screen.getByText("Reasoning · 5 steps"));
    expect([...document.querySelectorAll(".tool-trace li span")].map((item) => item.textContent)).toEqual([
      "Reading your question", "Thinking", "Analysing the data", "Building a chart", "Checking the answer",
    ]);
    expect(screen.queryByText("Working")).not.toBeInTheDocument();
  });
  it("keeps history, displayed partial and draft when coverage becomes unavailable", async () => {
    const user = userEvent.setup();
    const original = props();
    const { rerender } = render(<Assistant {...original} />);
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    await act(async () => { emit({ event: "result", data: answer }); resolve(answer); });
    await user.type(screen.getByLabelText("Ask about your selection"), "Next question");
    fireEvent.keyDown(screen.getByLabelText("Ask about your selection"), { key: "Enter" });
    act(() => emit({ event: "answer_delta", data: { delta: "Received partial." } }));
    const signal = vi.mocked(api.streamAsk).mock.calls[1][4]!;
    await user.type(screen.getByLabelText("Ask about your selection"), "Keep this draft");
    rerender(<Assistant {...original} available={false} />);
    expect(signal.aborted).toBe(true);
    expect(screen.getByText("Received partial.")).toBeVisible();
    // The earlier turn folds to its question; opening it shows its sources.
    await user.click(screen.getByText(/^Summarize .* using the selected period\.$/));
    expect(screen.getByRole("button", { name: /Inspect source/ })).toBeVisible();
    expect(screen.getByLabelText("Ask about your selection")).toHaveValue("Keep this draft");
    expect(screen.getByLabelText("Ask about your selection")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send question" })).toBeDisabled();
    expect(screen.getByText(/Choose countries covered/)).toBeVisible();
    fireEvent.keyDown(screen.getByLabelText("Ask about your selection"), { key: "Enter" });
    expect(api.streamAsk).toHaveBeenCalledTimes(2);
    rerender(<Assistant {...original} available />);
    expect(screen.getByLabelText("Ask about your selection")).toHaveValue("Keep this draft");
    expect(screen.getByRole("button", { name: "Send question" })).toBeEnabled();
  });
  it("uses final citations and the referenced chart evidence, then explicitly opens the artifact", async () => {
    const user = userEvent.setup();
    const callbacks = props();
    render(<Assistant {...callbacks} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    const final: AskResult = {
      ...answer,
      answer_markdown: "Population is 110 [E2].",
      evidence: [
        { evidence_id: "E1", data: series() },
        { evidence_id: "E2", data: series("population", ["DEU"]) },
      ],
      chart_spec: {
        ...answer.chart_spec!,
        countries: ["DEU"],
        evidence_ids: ["E2"],
      },
    };
    await act(async () => {
      emit({ event: "result", data: final });
      resolve(final);
    });
    expect(await screen.findByTestId("answer-chart")).toHaveTextContent(
      "population DEU",
    );
    await user.click(screen.getByRole("button", { name: "E2" }));
    expect(callbacks.inspect).toHaveBeenCalledWith(final.evidence[1]);
    expect(callbacks.openChart).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Open in Explore" }));
    expect(callbacks.openChart).toHaveBeenCalledWith(final.chart_spec, "line");
  });
  it("sends on Enter, keeps Shift+Enter for a newline, and retains completed follow-ups", async () => {
    const user = userEvent.setup();
    render(<Assistant {...props()} />);
    const input = screen.getByLabelText("Ask about your selection");
    await user.type(input, "First question");
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });
    expect(api.streamAsk).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: "Enter" });
    expect(vi.mocked(api.streamAsk).mock.calls[0][0]).toBe("First question");
    const resolved = {
      ...props().selection, countries: ["DEU"], start_period: "2019", end_period: "2024",
    };
    const final = { ...answer, request_context: props().selection, resolved_context: resolved };
    await act(async () => {
      emit({ event: "result", data: final });
      resolve(final);
    });
    await user.type(input, "Follow-up question");
    fireEvent.keyDown(input, { key: "Enter" });
    expect(vi.mocked(api.streamAsk).mock.calls[1][5]).toEqual([
      { role: "user", content: "First question", context: props().selection },
      { role: "assistant", content: answer.answer_markdown, context: resolved },
    ]);
    expect(screen.getByText("First question")).toBeVisible();
    expect(screen.getByText("Follow-up question")).toBeVisible();
  });
  it("shows a recoverable stream failure while retaining already received text", async () => {
    const user = userEvent.setup();
    vi.mocked(api.streamAsk).mockImplementation(
      async (_message, _selection, _revision, onEvent) => {
        onEvent({ event: "answer_delta", data: { delta: "Data collected." } });
        throw new Error("Connection interrupted.");
      },
    );
    render(<Assistant {...props()} />);
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Connection interrupted.",
    );
    expect(screen.getByText("Data collected.")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Retry question" }),
    ).toBeVisible();
  });
});
