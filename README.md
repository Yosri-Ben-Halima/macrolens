# MacroLens

An official-data macroeconomic dashboard project with reproducible analysis and a grounded assistant.

**Current status:** specification, API feasibility evidence and deployment templates. The application currently contains only a Python starter; the dashboard, API and agent are not implemented yet.

- [Engineering blueprint](macrolens-engineering/README.md)
- [Sherlock investigation](macrolens-engineering/docs/12-SHERLOCK-RESEARCH.md)
- [World Bank and ECB feasibility](macrolens-engineering/docs/13-DATA-API-FEASIBILITY.md)
- [Repository guidelines](AGENTS.md)
- [Planning issues](https://github.com/Yosri-Ben-Halima/macrolens/issues)
- [Wayfinder: route to a working MVP specification](https://github.com/Yosri-Ben-Halima/macrolens/issues/1)

The planning destination is an implementation-ready MVP specification. Correct app behavior is the grading priority; no deadline constraint has been imposed. The Wayfinder map and its child decision issues are the canonical planning record.

## Run the current starter

Use Python 3.14, as declared in `pyproject.toml`:

```powershell
python main.py
```

The research probes use the standard library and support Python 3.12+. They make bounded, read-only requests and refresh their adjacent JSON reports; they are not production adapters or deterministic CI tests. See the feasibility report for commands.

Keep credentials in an ignored local `.env`; shared environment examples contain placeholders. The Docker and CI files under `macrolens-engineering/` are templates requiring application source and runtime reconciliation before use.
