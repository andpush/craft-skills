---
created: YYYY-MM-DD
updated: YYYY-MM-DD
target: <components this changes, comma-separated: names from .craft/architecture.yaml, or new ones>
# priority: high   # optional; the queue takes high first, then by created
# depends_on: [feat-YYYYMMDD-<slug>]   # optional; built only after these are in .craft/done/
---

# <Title>

*Name what's new, in the user's words: "Voice gateway", not "Voice gateway: local voice front door over
the core". No subtitle, no synonyms, nothing the reader would assume anyway.*

## Review Brief

*What a human approves from, reading cold. Plain words: what changes and what it costs. Say each thing
once and keep only what the reader might object to; libraries, class names, parameters and settings go
to Solution.*

- **Goal:** who can do what afterwards, in a line.
- **Approach:** how it works, in a sentence someone outside the code understands.
- **Diagram:** the main flow in a few plainly named boxes (Mermaid, or ASCII <120 chars). For any non-trivial change; the detailed one goes to Architecture.
- **Contract changes:** *[if any — one per item, nothing else nested here]*
  - C1 schema: `<what>` — <consequence: migration, compatibility, rollback>
  - C2 api: `<what>` — <consequence: who breaks, versioning>
- **Key decisions:** the ones the reader might make differently: the choice and what it gives up, a line each.
- **Risks:** what could go wrong, and anything left out that the reader would expect.

*Contract kinds: `dependency` (new or upgraded), `schema`, `api`, `event`, `data-writer` (a new writer
of an entity), `data-copy` (a new copy of another owner's data), `external-call`, `config`.*

## Goal

*What this delivers, the expected behavior, the motivation and value.*

### Constraints & assumptions  *[as appropriate]*

### Non-goals  *[as appropriate]*

*What this explicitly does not do, and briefly why. Name the ones the user wants kept
as an idea; `build` files them.*

## Solution

### Description

*The solution approach.*

### Parallelization *[if applicable]*

*Independent pieces that can be built concurrently, and any ordering between them.*

### Architecture  *[diagram expected for non-trivial changes]*

*The detailed diagram(s) — only what the change needs: sequence with failures for an operation,
state for a lifecycle, ER with owners for data.*

### Key decisions & rejected approaches *[if any]*

*One line per decision; rejected approaches say why. Mark the ones that need an ADR —
`ADR: <slug>` — `build` writes them at close in the format of `sa/reference/adr.md`.*

### Changed components

*Drawn as the change map, so write for the reader: what changes in each component, what it now talks to
and how. No files: the build finds them. A link is `<protocol>: <actions>`; the caller's side
only, not what the other end does with it.*

- **<component>** (<what to change, tersely: "add OpenRouter behind the LLM interface", not "refactor">)
  - `-> <component or external>`: <a link added or altered: "in-process call: question → answer", "https: speech to text and back">
  - `-x <component or external>` <a link removed>
- **<new component>** [<main parts: libraries or modules>] (new: <what it does>)
  - `-> …`

### API contracts *[as appropriate]*

*Affected or new endpoints and events: shape, errors, compatibility.*

### Data model & migrations *[as appropriate]*

*Affected or new entities, schema changes (DDL or type shapes), owner for each new entity.*

### Migration plan *[for any schema or stored-format change]*

*Steps — expand → backfill → switch → contract — and which this change contains. Mixed-version
behavior. Roll-forward or rollback per step.*

### State & lifecycle  *[as appropriate]*

*States and transitions, the owner and trigger of each.*

### UI changes  *[as appropriate]*

*Screens, components, routing/state. Visual tokens defer to `DESIGN.md`.*

### Error handling  *[as appropriate]*

*Failure modes and how they're handled — validation, retries, fallbacks, user-facing messages. For each
multi-step operation: if a step succeeds and the next fails or times out, what state is left, and
what does a retry with the same input do?*

### Testing approach

*What to test, at which layer, and how. Negative cases where they apply: another user's or tenant's
data, revoked rights, duplicates, reordering, concurrency, partial failure. For a refactor: the green
safety net that locks current behavior before code moves.*

### Doc impact *[if any]*

*The exact edits this change makes to `PRODUCT.md`, `README.md`, `AGENTS.md` or
`.craft/architecture.yaml` — the only doc edits `build` may apply. "None" when none.*

- `.craft/architecture.yaml`: <e.g. orders.uses += notify>

## Acceptance

*The implementor's stop condition. Each test carries the AC ID and this item's slug in its name
(`AC2_checkoutRetry_isIdempotent`, in the stack's own style), because every item has an AC2;
the command selects exactly those tests and fails if it selects none. Use the AC command form from
`README.md`. Always implied: `verify` exits 0. Start a criterion that locks existing behavior with
`Unchanged:`; its test passes before the change too.*

| ID | Criterion | Command |
|---|---|---|
| AC1 | <observable behavior> | `<runner filter AC1_<slug>_>` |
| AC2 | <behavior a test can't show> | — |
