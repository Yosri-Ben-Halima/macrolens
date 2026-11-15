# Issue tracker: GitHub

Repository: `Yosri-Ben-Halima/macrolens`. GitHub issues are the canonical planning tracker. Use the authenticated `gh` CLI for repository, sub-issue and dependency operations. Use `--body-file` for multiline issue text.

Active map: [MacroLens: find the route to a working MVP specification](https://github.com/Yosri-Ben-Halima/macrolens/issues/1). Its destination and standing owner preferences are recorded there; query native child issues for the current frontier.

Second map: [Ask agent: reliable analyst that can see and drive the app](https://github.com/Yosri-Ben-Halima/macrolens/issues/22). It covers the Ask agent's quality, reliability and app control; the MVP map stays focused on shipping the MVP.

## Wayfinding operations

- Map: one issue labelled `wayfinder:map`, with Destination, Notes, Decisions so far, Not yet specified and Out of scope sections. Its body indexes resolved decisions; open decisions are native sub-issues.
- Ticket: one native sub-issue per question, labelled `wayfinder:research`, `wayfinder:prototype`, `wayfinder:grilling` or `wayfinder:task`. Put the question in its body; append resolutions as comments.
- Parent link: `gh api --method POST repos/Yosri-Ben-Halima/macrolens/issues/<map>/sub_issues -F sub_issue_id=<child-database-id>`.
- Blocking: native dependencies, added after all tickets exist: `gh api --method POST repos/Yosri-Ben-Halima/macrolens/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-database-id>`. Database IDs are distinct from issue numbers and node IDs.
- Frontier: query the map's open children, exclude assigned tickets and those with open blockers; choose ascending issue number. Use the named issue links in human-facing discussion.
- Claim: assign the ticket to the driving developer before working it. An open, unassigned issue is unclaimed. Charting creates unclaimed tickets.
- Resolve: post a resolution comment, close the ticket and append its named context pointer to the map. HITL decisions require the user's own answer. Charting does not resolve decisions.
- If native sub-issues or dependencies are unavailable, record the observed limitation and use named parent/blocker links in ticket bodies. Keep the fallback consistent across the map.

## Pull requests

PRs as a request surface: no. A PR implements a later agreed slice; a Wayfinder decision issue is not an implementation assignment.
