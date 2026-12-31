# Developing Craft

## Status

**Proven.** On homespeak (Python, 2026-12-25 to 31), six features went `feat` → `build` → `review` → merge, each on its own branch and worktree; the reviews led to about 70 fixes, 17 of them high or medium. On travelai (2026-11-02), `guard`'s Kotlin and Dart checks and deploy test went red on planted violations.

**Not yet run.** The new review rules with a real item: they were only replayed on homespeak's six reviews, all red before, now three green and three yellow (2026-12-31). A green merge; blocked → resume; a forbidden dependency caught during a real `build`.

**Open.** Whether small tasks need all the reviewers: compare what each one caught.

## Design principles

- **Markdown and YAML are the source of truth;** pages are rendered by script into one logic-free template.
- **One fact, one place.** Stable IDs (rule id, `AC2`, ADR slug, component name) tie docs to code and tests.
- **Intent is never silently rewritten to match code.** Drift means fixing the code, fixing a stale line, or an explicit decision.
- **Deterministic where possible;** AI writes the implementation and is verified separately.
- **Not checked ≠ passed.** Skipped, unsupported or empty is a failure or an explicit "not checked".
- **Depth matches risk.** Omit empty sections, keep small changes small.
- **Derive rather than store;** anything stored must be something a check can catch drifting.
- **No pipeline or host lock-in.** `verify` is the interface.
- **Skills hold only what a model can't work out itself:** project facts, how skills connect, checks on the agent's own work.
