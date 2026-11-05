# Domain documentation

MacroLens has one domain context. Create root `CONTEXT.md` lazily when terminology is settled; keep it a concise glossary without implementation details. Existing engineering specifications live in `macrolens-engineering/docs/`.

During Wayfinder decisions, consult the `grilling` and `domain-modeling` skills. Preserve distinctions between an indicator, a country-specific series, an observation period, retrieval time, original provider, snapshot delivery and a calculated result. Record newly agreed definitions in the glossary when they are resolved.

Existing architecture decisions are in `macrolens-engineering/docs/02-ARCHITECTURE.md`. Add a separate ADR only for a consequential, difficult-to-reverse trade-off that needs a durable explanation; link its canonical decision issue rather than duplicating the full discussion.
