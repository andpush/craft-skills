---
name: guard
description: Use to set up the project's gate — one `verify` command that enforces `architecture.yaml`. Run after `arch`, and again when the stack, the pipeline or a checkable rule changes.
---

Put one command between the agent and main, and make `architecture.yaml` executable. The agent, the human and any pipeline run the same `verify`. Build each check with the stack's own tools; a check is one you saw go red. On a rerun, fix what drifted and leave the rest.

Needs `.craft/architecture.yaml`; without it, offer `arch` first. No build manifest yet: stop and say to rerun `guard` once the project is scaffolded.

## 1. `verify`

One command that runs build, lint, tests and the checks below, and exits non-zero on any failure. Reuse the project's scripts and add only the wiring. Record it under Commands in `README.md`: `verify: <command>` and `AC command: <runner> <filter AC1_<slug>_>`; the item's slug keeps other items' AC1 out. Some runners pass when a filter matches nothing: wrap those so zero tests fail.

## 2. Architecture check

A test in the project's suite reads `.craft/architecture.yaml` and fails on:

- **Imports:** code in a unit imports a unit it may not.
- **I/O:** a unit imports a library of a kind it doesn't declare (`persistence`, `client`, `messaging`, `server`).
- **Unowned:** a production source file belongs to no unit.

What units exist and what each may do is defined in the root description of [the schema](../arch/reference/architecture.schema.json). Several stacks: one check per stack. The check must rerun when only `architecture.yaml` or the baseline changed.

Each violation is one stable line without line numbers: `orders -> billing: import not allowed`, `catalog: persistence import`, `<path>: unowned`. On the first run, existing ones go in `.craft/architecture.baseline`. A new line fails, and so does a baseline line that no longer occurs, so debt only shrinks. Later additions to the baseline need the user.

## 3. Rules and surface

- **Rules:** each `must` rule a tool can express gets a test, named in the rule's `check`. The rest stay with `review`.
- **Surface:** where deploy config is readable (ingress, public routes, auth), a test compares it with the endpoints' `exposure` and `auth`. The rest is reported as unchecked.

## 4. Prove each check

Commit, then in a throwaway worktree plant one violation per check, plus one stale baseline line, and see `verify` go red with the expected message. Show the red output, then remove the worktree.

## 5. Protect the gate

An agent must not loosen its own gate. `review` turns red on changes to the baseline, to any file that names `architecture.baseline` (so spell the path out in the check), and on new architecture deficiencies or rules weakened outside the spec. Its reviewer also reads every change to a rule check. Add other files it must read to `review_triggers` in `architecture.yaml`: the `verify` wiring and pipeline config under `ci`, deploy and auth config under `security`.

## 6. Pipeline

Tell the user to call `verify` from their pipeline before any deploy, with no checks of its own, and offer to add it. Without one, changes that skip `build` go unchecked.

## Report

At most 8 lines: the `verify` command, the checks and the rules each covers, baseline size, units and rules left unchecked, whether a pipeline runs `verify`. Next step: `feat` or `task`.
