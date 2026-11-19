# Ask panel redesign: design

Brainstormed with the user using visual mockups. The approved mockup is
[2026-11-19-ask-panel-redesign-mockup.html](2026-11-19-ask-panel-redesign-mockup.html)
(stage-by-stage panels; open it in a browser). Decisions quoted from the user are marked; the rest are Claude's calls and say so.

## Intent

The Ask panel "looks like a mess" (user). It stacks about ten blocks before any answer, and its styling is spread over five stylesheets
(`styles.css`, `redesign.css`, `polish.css`, `assistant-stream.css`, `foundry-look.css`) that override each other. The redesign is
"just the UI component of Ask" (user): the look and its presentation, not what Ask does. It should match the app's gradient
banners and read clearly at every stage of a conversation.

## Goals

- One coherent look, approved as "B front with A context layout" (user): the whole panel on the banner gradient
  (navy `#13273f` → `#172d4b` → teal `#0b5a78`) with frosted cards, and context shown as A's row of chips under the header.
- Every conversation stage looks deliberate: before asking, answering, answered, a longer thread, and a failed request.
- Users see what Ask is doing, "not what tool is being called" (user).
- All Ask styles live in one stylesheet, so later changes don't stack another layer.

## Non-goals and anti-goals

- No change to how Ask works: requests, streaming, the agent, its tools, view changes, undo logic, retries and the API stay as they are.
- No server change. Anything that would need new data from the stream is out of scope (see "Step details" below).
- Anti-goal: answers that are harder to read than today. Long answers on dark must stay comfortable (larger, brighter answer text).
- Anti-goal: losing accessibility. Every control keeps its accessible name; motion respects `prefers-reduced-motion`.

## Approaches

Three directions were drawn at real size, then through five conversation stages:

- **A · Clean card**: white panel, gradient header only, context as chips. Quietest; best for long reading.
- **B · Dark glass**: the whole panel on the banner gradient with frosted cards. Most striking; denser on dark in long threads.
- **C · Context first, timeline**: light panel, gradient context card, turns on a timeline rail. Best for following a long thread.

**Picked: B's look with A's context layout** (user). Then refined in the mockup at the user's request:
- "Undo" is a clear button (user), not a link.
- While an answer is generating, "a 3 dot in a circle animation right on top of the prompt text box" (user).
- Tool calls are shown "as reasoning steps 'searching catalog' … 'fetching data' 'summarizing/analysing'" (user), and the
  history stays expandable.

How it gets built (Claude's call): rewrite the Ask styles into one new `apps/web/src/ask-panel.css` and delete the Ask rules from the
five existing stylesheets, rather than adding yet another override layer. That layering is the cause of the mess.

## The design, by part

**Panel.** Banner gradient background in both themes, 14px radius, the soft teal shadow used by the page heroes. Same look in the
desktop side panel and the phone drawer.

**Header.** Mark, "Ask MacroLens", "Reason from the data", and the existing Hide (desktop) / Close (phone) buttons, on the panel gradient.

**Context strip** (from A). A band under the header with a frosted chip each for countries, variable · transform, and period,
then an outlined cyan "✎ Change" button. It always shows the current context.
- *Claude's call:* "Change" opens Explore (navigating there if needed) and focuses its Variables picker. It replaces the old
  "Your analysis context" box.

**Before the first question.** A short welcome ("Hi, I'm MacroLens." plus one line), the topic chips (current topic filled cyan)
and the three suggested questions as frosted rows.
- *Claude's call:* this block shows only while the conversation is empty. Today it stays above every conversation, which is a
  large part of the clutter.
- The "Guided data mode · AI is not configured" status moves into this block as one muted line.

**A turn.** The question is a cyan bubble on the right. The answer is a frosted card holding, in order: the Reasoning line, the answer
text (larger and brighter than today), citations as small cyan tags, "Inspect source" chips, then any view-change note and chart
card. Follow-up suggestions sit under the card as frosted chips.

**Reasoning, not tools.**
- **While answering:** "Reasoning · step N", with completed steps ticked and the current one in cyan with a ◌ marker.
- **Once done:** it collapses to "Reasoning · N steps". It expands to the ticked steps, each with its time.
- **Step labels** are plain actions, set per tool in the existing `toolLabels` map:

  | Tool | Step label |
  |---|---|
  | find_indicators, get_indicator_catalog | Searching the catalog |
  | resolve_countries | Finding countries |
  | get_series | Fetching data |
  | analyze_series | Analysing the data |
  | compute_summary | Summarizing |
  | compare_countries | Comparing countries |
  | find_publications | Checking official reports |
  | create_chart | Building a chart |
  | change_view | Updating your view |
  | compose_answer | Writing the answer |

  An unknown tool falls back to a generic "Working". It never shows a raw tool name.
- *Claude's calls, where the mockup showed more than the stream provides:*
  - **No detail line under each step** (such as "France, 1976–2025"): tool events carry only a name and success flag.
  - **Times** are measured in the browser, from each step's start event to its result.
  - **The live count has no total** ("step 3", not "step 3 of 4"), because the total isn't known until the end.

**Generating indicator.** While a request runs, a 38px frosted circle with three cyan dots bouncing in sequence and a slow glow sits
centred just above the typing box. It is a `role="status"` labelled "MacroLens is answering". Reduced motion shows still dots.
The send button becomes the red Stop button, as today.

**View changed.** A green-tinted note: "VIEW CHANGED", what changed on the left, and a solid mint "↶ Undo" button on the right
(user). The button is shown only when undo is available today (same rules as now).

**Longer threads.**
- *Claude's call:* every turn except the latest collapses to a single row with its question and a ▸ that expands it. The latest turn
  stays open.
- The existing "Jump to latest" control becomes a cyan pill centred above the typing box.

**Failed request.** The card shows "Stopped while ⟨current step label⟩", a red-tinted message and a Retry pill, using the existing
error and retry behaviour.

**Typing box.** A frosted input with a gradient send button. The hint ("Enter to send · Shift+Enter for a new line") and the
disclaimer merge into one small muted line underneath.
- *Claude's call:* the separate "Ask about your selection" heading above the box is removed. The textarea keeps
  "Ask about your selection" as its accessible label.

**Scrollbar.** Thin and translucent.

## Constraints

- **Accessible names stay** where tests and users rely on them: "Ask about your selection", "Send question", "Stop generating",
  "Inspect source", "Hide Ask", "Show Ask", "Open in Explore".
- **"Tool activity" becomes "Reasoning".** Update `e2e/ask-ux.spec.ts` (it checks for the text "Tool activity") and any unit tests
  that read it.
- **Both themes** use the same panel. Text contrast on the gradient must meet WCAG AA for body text.
- **Phone drawer** (≤1050px) gets the same look and a full-height layout.
- **No new dependencies.**

## Left to the builder

- Exact spacing, font sizes and hover states, matched to the mockup.
- How to remove the old Ask rules from the five stylesheets without breaking non-Ask rules that share selectors.
- Collapsed-turn markup (a `details` element is fine).
- Whether "Change" focuses the Variables picker or the Countries picker first (Variables suggested).
