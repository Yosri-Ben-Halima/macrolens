# How agent frameworks expose app state and client-side actions

Research for [issue #24](https://github.com/Yosri-Ben-Halima/macrolens/issues/24) (parent: #22). All sources are primary (official docs, protocol specs, source code) and were read on 2026-11-14. This note reports patterns and trade-offs. It does not design the MacroLens schema.

## Summary

- Every framework surveyed gives the model app state as **structured text sent by the client with each request**: a list of `{description, value}` entries or a JSON state object. None uses screenshots for this purpose.
- Every framework declares browser actions as **ordinary function tools** (name, description, JSON Schema or Zod parameters). The model cannot tell a browser tool from a server tool.
- The default in all of them is a **round trip**: the browser runs the tool, then sends a tool result back, which starts a new model request. Two documented exceptions end the turn without a result: CopilotKit's `followUp: false` and the Vercel AI SDK's transient `data-*` parts.
- **Ordering** is the order of events in the stream. No framework reorders actions against text.
- **Confirmation** is well supported (approval before execution). **Undo is not a feature of any framework surveyed**; it is left to the application.
- **Prompt injection** guidance comes from the model providers, not the UI frameworks: keep untrusted content in tool results, constrain outputs with schemas, apply least privilege, and require approval for consequential actions.

## 1. Describing UI state to the model

| Source | Mechanism | How it stays small |
| --- | --- | --- |
| CopilotKit | `useAgentContext({description, value})` (v2; replaces v1 `useCopilotReadable`). Registered on mount, removed on unmount. All registered entries are combined and "included in the agent's system prompt". The value reaches the agent as a JSON string. [1][2] | Component-scoped: only mounted components contribute. v1 offered `available: "disabled"` and a `convert` function to control the string. [3] The docs give no size limit or size guidance. [1][2] |
| AG-UI | Each run is one request carrying `RunAgentInput`: `threadId`, `runId`, `state`, `messages`, `tools`, `context`, `forwardedProps`. `context` is an array of `{description: string, value: string}`. `state` is any JSON. [4] | The agent can push state back as `STATE_SNAPSHOT` (full replace) or `STATE_DELTA` (RFC 6902 JSON Patch). The docs advise snapshots "only when necessary" and deltas for small updates, and warn against putting sensitive data in shared state. No size limit is given. [5][6] |
| Vercel AI SDK | No dedicated "readable state" primitive was found in the pages read. The client sends messages (and any extra request body the app chooses) to the app's own endpoint. Server-to-client state goes through typed `data-*` parts. [7][8] | A `data-*` part written with an existing `id` replaces the earlier part ("reconciles"). Transient parts are "not added to the message history". [8] |
| assistant-ui | Tools are registered "with the model context" through a toolkit. The page read does not describe how app state or instructions reach the model. [9] | Not documented on the page read. |
| OpenAI | No UI-state primitive. Relevant general advice: keep the initial function set small ("fewer than 20 functions", a soft suggestion) and "use enums and object structure to prevent invalid states". [10] | Same. |

Pattern: state is a **client-authored, per-request description**, split into labelled entries, and replaced in full on every request. Delta protocols exist (AG-UI JSON Patch) but they serve agent-to-client updates during a long stream, not client-to-agent description.

## 2. Declaring browser actions and validating arguments

| Source | Declaration | Validation |
| --- | --- | --- |
| CopilotKit | `useFrontendTool({name, description, parameters (Zod), handler, render, available})`. The handler runs in the browser. One active tool per name; duplicates log a warning. [11] | In the core run handler, arguments are JSON-parsed and a parse failure becomes a tool error (`TOOL_ARGUMENT_PARSE_FAILED`). An unknown tool name yields a `Tool not found` tool result. [12] Whether the Zod schema is enforced at runtime before the handler was not confirmed (see section 8). |
| AG-UI | Tools are "defined in the frontend and passed to the agent during execution" in `RunAgentInput.tools`, each `{name, description, parameters: JSON Schema}`. Backend tools are not listed there. [13][4] | The protocol carries the schema. It does not specify who validates. A client-side failure is reported with the tool message's `error` field. [13][4] |
| Vercel AI SDK | Tools are declared on the server with `inputSchema`. A tool **without `execute`** is forwarded to the client. The client runs it in `onToolCall` (automatic) or renders UI for it (user interaction). [7][14] | "The schema is consumed by the LLM, and also used to validate the LLM tool calls." Mismatches raise `InvalidToolInputError`; unknown tools raise `NoSuchToolError`; `repairToolCall` can fix a malformed call. `activeTools` limits which tools are offered. [14] |
| assistant-ui | Toolkit entry with `type: "frontend"`, `description`, `parameters` (Standard Schema or JSON Schema) and `execute`, which runs in the browser "after the model supplies valid arguments". [9] | Schema-based, per the same page. [9] |
| LangChain / LangGraph | "Headless tools": the server defines the tool and its body immediately calls `interrupt()`. The client mirrors the name and schema and attaches an implementation with `.implement(...)`. [15] | Server-side schema as for any LangChain tool. [15] |
| OpenAI, Anthropic | A function tool is a name, description and JSON Schema. `strict: true` makes calls adhere to the schema rather than "best effort" (OpenAI) or "always match your schema exactly" (Anthropic). [10][16] | Strict mode is a model-side guarantee. It does not replace semantic checks (for example, that a country code exists). |

Pattern: the allowlist **is** the tool list. Structural validation uses the same schema the model saw. The server-declared variant (Vercel AI SDK, LangGraph) validates before anything reaches the browser. The client-declared variant (CopilotKit, AG-UI) lets the browser decide which tools exist per request.

## 3. Ordering actions against streamed text

- AG-UI streams text as `TextMessageStart/Content/End` and tool calls as `ToolCallStart/Args/End`, linked by `messageId` and `toolCallId`. Events are "processed in the order received", and each run ends with `RunFinished` or `RunError`. Arguments stream as partial JSON, so a client can only act after `ToolCallEnd`. [17][13]
- The Vercel AI SDK stream has `text-start/delta/end`, `tool-input-start/delta/available`, `tool-output-available`, `data-*`, `start-step`, `finish-step`, `finish`. A tool part moves through `input-streaming`, `input-available`, `output-available` or `output-error`. The client acts at `input-available`. [18][7]
- CopilotKit's `render` receives partial args while `InProgress` and complete args at `Executing` and `Complete`. [11]
- OpenAI and Anthropic both allow several tool calls in one model response and both let the caller turn that off (`parallel_tool_calls: false`; `disable_parallel_tool_use`). [10][16]

Pattern: **stream order is execution order**, and an action runs only when its arguments are complete. With a round trip, the usual shape of a turn is: tool call(s), results, then the model writes text that can refer to what happened. Text and an action in the same model response are possible, but the text was written before the action ran.

## 4. Is the result fed back to the model?

| Source | Default | Alternative |
| --- | --- | --- |
| CopilotKit | Yes. The handler result is inserted as a `role: "tool"` message and the client starts a **new agent run** (a "follow-up"). A depth cap (`MAX_FOLLOW_UP_DEPTH = 100`) guards against loops. [12] | `followUp: false` on the tool: the result is stored in history and no new run starts. [12] |
| AG-UI | Yes. The result is a tool message with `toolCallId` that "becomes part of the conversation history". [13] Since `RunAgentInput.messages` is sent with each run, the result travels in the next request. The newer interrupt flow is explicit: the run ends with `RUN_FINISHED` and an `interrupt` outcome, and the client starts a new run on the same thread with a `resume` array. [4][19] | `CUSTOM` events (`name`, `value`) have application-defined meaning and carry no result contract. [17] |
| Vercel AI SDK | Yes. The client calls `addToolOutput`, and `sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithToolCalls` re-submits the conversation, which starts another round. [7] | Transient `data-*` parts: delivered to `onData`, never added to history, no result. [8] |
| LangGraph | Yes. The client runs the tool and "resumes the run". Interrupts require a checkpointer and a thread ID. [15][20] | None documented on the pages read. |
| OpenAI, Anthropic | Yes, by API contract: the application executes the call and makes a second request with the tool output (`function_call_output` / `tool_result`). [10][16] | The application may simply not continue the loop. |

Pattern: a round trip always costs **a second HTTP request and a second model call**. In the stateless designs (CopilotKit, AG-UI, Vercel AI SDK) the client holds the conversation and re-sends it. LangGraph instead pauses server-side state and needs persistence.

## 5. Confirmation, undo and stale state

- **Confirmation.** CopilotKit `useHumanInTheLoop` registers a tool with no handler; the agent stays paused until the UI calls `respond` once. [21] The Vercel AI SDK has `toolApproval` with `'user-approval'`, `addToolApprovalResponse`, and `experimental_toolApprovalSecret` so the server can verify it issued the approval. [7][14] assistant-ui has `humanTool()`. [9] AG-UI has interrupts with `resolved` or `cancelled` resume entries. [19]
- **Undo.** None of the sources read describes an undo mechanism for an executed frontend action. Reverting is the application's job.
- **Stale state.** Documented guards are narrow:
  - AG-UI: resume must address every open interrupt; resumes past `expiresAt` or with an invalid payload produce `RUN_ERROR`. [19] On state drift, the client "can request a fresh `STATE_SNAPSHOT`"; conflict resolution between agent and frontend edits is recommended but not specified. [5]
  - CopilotKit source: a tool result is discarded, and no follow-up starts, if the thread changed, the message was removed, the run was aborted, or another client already answered. Before a follow-up it waits for pending framework updates so fresh context is read. Handlers are not re-run on reload unless the tool opts in with `reconnectBehavior: "resume-pending"`, which the source says is only for handlers safe to run more than once. [12][22]
  - JSON Patch itself has a `test` operation that can make a delta conditional on current state. [5]

## 6. Guarding actions against prompt injection

The UI frameworks' pages read here make no security statements about frontend tools. [2][11] Guidance comes from the model providers:

- Anthropic: put untrusted third-party content "only in tool results"; state in the system prompt that tool content is data and must not cause tool calls the user did not ask for; JSON-encode untrusted strings; do not put your own instructions in tool results; apply least privilege; optionally screen tool outputs with a small classifier; red-team with injected documents. [23]
- OpenAI: pass untrusted input through user messages, not developer messages; use structured outputs to "eliminate freeform channels"; enable tool approvals so users can confirm operations; guardrails help but do not eliminate the risk. [24]
- Vercel AI SDK: tool errors can be redacted before they reach the client or model (`redactToolErrors`), and approvals can be bound to a server secret. [7]

Structural consequences that follow from these sources: a fixed tool list with enum-typed arguments limits what an injected instruction can ask for, and reversible, visible actions limit the damage when one succeeds.

## 7. What fits MacroLens

Grounding, from `feat/working-mvp`: the agent runs server-side in `packages/agent/service.py`, validates tool arguments with strict Pydantic models and the indicator catalog, and streams `status`, `tool_start`, `tool_result`, `answer_delta`, `result` and `error` over one SSE response. The client already sends its selection plus a `context_revision`, and `apps/web/src/Assistant.tsx` rejects a result whose revision no longer matches. There is no websocket and no server-side session.

Patterns that suit this shape:

- **State as a per-request description.** Sending the app state in the POST body, as labelled entries or one JSON object, is exactly what AG-UI's `context`/`state` and CopilotKit's `useAgentContext` do, and needs no session. [1][4]
- **Server-declared, server-validated actions.** MacroLens already validates on the server, which matches the Vercel AI SDK and LangGraph variant. Client-declared tools (AG-UI `tools`, CopilotKit) add nothing when there is one client and a fixed allowlist.
- **Stream order as execution order**, acting only on complete arguments, as in AG-UI and the AI SDK. [17][18]
- **A revision check for staleness**, which the existing `context_revision` already resembles. It is closer to CopilotKit's "discard the stale result" than to any protocol feature. [12]
- **Adopting AG-UI or the AI SDK wire format is optional.** Both run over a plain POST plus SSE and both document non-JavaScript backends, so they are compatible. [18][25] The existing custom events already cover the same ground; adoption would mainly buy client libraries.
- **LangGraph-style interrupts do not fit**: they need a checkpointer and a thread, which is persistent server state. [20]

### Trade-off: one-way action event versus client tool with a result

| | (1) Server emits an action event; client executes; nothing returns | (2) Client-executed tool; result returns to the model |
| --- | --- | --- |
| Precedent | CopilotKit `followUp: false`; AI SDK transient `data-*`; AG-UI `CUSTOM`. [12][8][17] | The default in every framework and both provider APIs. [7][10][12][13][16] |
| Transport | Fits one SSE response. One request per user message. | Needs a second POST carrying the result and the re-sent conversation. Still works without a websocket or session, as the stateless frameworks show. |
| Cost and latency | One model turn. | At least one extra model call per action batch, against the same rate limits and the existing round and call budgets. |
| Does the model know the outcome? | No. The answer text is written without knowing whether the action applied, or what the user saw. | Yes. The model can react to a failure or to the new state. |
| Validation | Must be complete on the server before the event is sent, because there is no channel to report a client-side rejection. | The client can reject and report an error the model can correct. |
| "Drive and analyse" in one message | Works when the server can compute the analysis from the same validated arguments it sends to the client, since the data lives on the server. | Works naturally, at the price of the round trip. |
| Failure mode | Text and screen can disagree if the client drops or fails the action. | A lost result leaves an unanswered tool call; the client must handle retries and replays. [22] |
| Undo | Client-only; the model is not told. A later request carries the reverted state in the app description. | The same, unless the undo is also reported. |

The deciding question is whether the model needs anything that **only the browser knows** after the action. For actions whose effect the server can predict fully from validated arguments, the sources show option (1) as an accepted, documented shape. Where the outcome depends on client-only facts, the frameworks all use option (2).

## 8. Not confirmed

- Whether CopilotKit validates frontend tool arguments against the Zod schema at runtime before calling the handler. Only JSON parsing and unknown-tool handling were seen in the source read. [12]
- The AG-UI tools page does not say outright that a frontend tool result is sent in a new run. This is inferred from `RunAgentInput.messages`, the interrupt page and CopilotKit's source. [4][13][19][12]
- Whether the AG-UI interrupt and `resume` fields are stable or draft. The interrupt page has no label; the events page lists the extended `RunFinished` fields under a draft heading. [17][19]
- The Vercel AI SDK docs do not state how `data-*` parts are ordered relative to text in `message.parts`. [8]
- assistant-ui: the older tools guide URL returned 404, and the toolkit page does not cover how app context reaches the model or the `human()`/`resume()` flow. [9]
- No framework documentation was found on size budgets for app state, or on undo.
- OpenAI's function-calling guide gives no explicit advice on confirming actions before execution; the approval advice comes from its agent safety page. [10][24]

## Sources

All read 2026-11-14.

1. CopilotKit, Agent Context: https://docs.copilotkit.ai/agent-app-context
2. CopilotKit, `useAgentContext` reference: https://docs.copilotkit.ai/reference/v2/hooks/useAgentContext
3. CopilotKit, `useCopilotReadable` (v1, deprecated): https://docs.copilotkit.ai/reference/v1/hooks/useCopilotReadable
4. AG-UI, core types (`RunAgentInput`, `Context`, `Tool`, `ToolMessage`): https://docs.ag-ui.com/sdk/js/core/types
5. AG-UI, State management: https://docs.ag-ui.com/concepts/state
6. AG-UI, Architecture: https://docs.ag-ui.com/concepts/architecture
7. Vercel AI SDK, Chatbot Tool Usage: https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-tool-usage
8. Vercel AI SDK, Streaming Custom Data: https://ai-sdk.dev/docs/ai-sdk-ui/streaming-data
9. assistant-ui, Toolkits: https://www.assistant-ui.com/docs/api-reference/tools/toolkits
10. OpenAI, Function calling: https://developers.openai.com/api/docs/guides/function-calling
11. CopilotKit, `useFrontendTool` reference: https://docs.copilotkit.ai/reference/hooks/useFrontendTool and guide: https://docs.copilotkit.ai/frontend-tools
12. CopilotKit source, `packages/core/src/core/run-handler.ts` (main at commit 7b88608455, 2026-11-13): https://github.com/CopilotKit/CopilotKit/blob/main/packages/core/src/core/run-handler.ts
13. AG-UI, Tools: https://docs.ag-ui.com/concepts/tools
14. Vercel AI SDK, Tools and Tool Calling: https://ai-sdk.dev/docs/ai-sdk-core/tools-and-tool-calling
15. LangChain, Headless tools: https://docs.langchain.com/oss/python/langchain/frontend/headless-tools
16. Anthropic, Tool use with Claude: https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview
17. AG-UI, Events: https://docs.ag-ui.com/concepts/events
18. Vercel AI SDK, Stream Protocol: https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol
19. AG-UI, Interrupts: https://docs.ag-ui.com/concepts/interrupts
20. LangGraph, Interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
21. CopilotKit, `useHumanInTheLoop` reference: https://docs.copilotkit.ai/reference/hooks/useHumanInTheLoop
22. CopilotKit source, `packages/core/src/types.ts` (`followUp`, `reconnectBehavior`): https://github.com/CopilotKit/CopilotKit/blob/main/packages/core/src/types.ts
23. Anthropic, Mitigate jailbreaks and prompt injections: https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks
24. OpenAI, Safety in building agents: https://developers.openai.com/api/docs/guides/agent-builder-safety
25. AG-UI, Messages: https://docs.ag-ui.com/concepts/messages
