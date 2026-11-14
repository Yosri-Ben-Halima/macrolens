# MacroLens

The language of official-data macroeconomic exploration and evidence-backed analysis.

## Language

**Working MVP**:
A MacroLens release that completes the agreed exploration, comparison, transformation, evidence inspection and assistant journey, with explicit behavior when external services fail.
_Avoid_: mockup, fallback-only agent demonstration

**App state**:
The description of what the user currently has on screen that Ask receives with a question: the page, the visible plots and their settings, the focused plot, and whether sources are open.
_Avoid_: screenshot, UI context, page dump

**App action**:
One change to what the app shows that Ask may request from a fixed list, such as going to a page or setting a plot's countries. The app carries it out visibly and the user can undo it.
_Avoid_: click, command, browser automation

**Analyst**:
Ask's job of explaining what the official data shows, with every figure verified.
_Avoid_: forecaster, advisor

**Guide**:
Ask's job of operating the app for the user through app actions, only when asked.
_Avoid_: autopilot, bot
