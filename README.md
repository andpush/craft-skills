# Craft Skills

Keep a codebase healthy while agents keep changing it.

Over a long run of features and fixes, agents tend to erode architecture, security, maintainability and reliability a little at a time. Craft adds what stops that: enforced architecture and visual pages that show you only what deserves your attention.

You delegate the coding, not the decisions. Craft surfaces expensive-to-undo decisions (data model, boundaries, contracts) while they're cheap to change, recommends, and lets you steer.

**Success means** less human review effort, less architecture drift, fewer regressions and a smaller change radius.

**Fits** a codebase you'll keep evolving, with agents doing most of the coding. Overkill for throwaway prototypes. Still being proven: see [what has and hasn't been run](CONTRIBUTING.md#status).

## How it works

Each skill outputs durable info to your repo, where the next skill reads it.

```text
Once          prod → arch → guard
Each change   (idea →) feat or task → build (runs verify and review) → merged, or waiting for review walk
Quick fix     fix
Periodically  audit → decide on findings
```

| Skill | Goal | Output |
| --- | --- | --- |
| `prod` | Define what we are building and why | `PRODUCT.md` |
| `arch` | Define or reconcile the architecture; show it as an HTML page | `architecture.yaml`, `README.md`, findings, ADRs, HTML page |
| `guard` | Enforce architecture; rerun when the stack, the pipeline or a checkable rule changes | `verify` command with deterministic checks |
| `idea <hunch>` | Capture an idea for later | `.craft/draft/idea-*.md`, checked against `PRODUCT.md` |
| `feat <feature>` | Define a feature, ready for implementation | `.craft/ready/feat-*.md`: contracts, acceptance criteria, doc impact |
| `task <task>` | Same, for a small change with no contract or architecture impact | One-screen `.craft/ready/task-*.md` |
| `build [all\|<item>]` | Implement an item | Branch, merged or waiting for `review walk` |
| `review [<item>\|<branch>]` | Show what a change did and where attention is needed | Decisions for you, findings, page. Works on any branch |
| `review walk [<item>]` | Go through everything waiting for you | A few questions with recommendations; merges what you accept, sends the rest back |
| `fix` | Fix a bug surgically in this session, skipping `build` and `review` | Minimal change with a test that was red first |
| `audit` | Assess the health of the whole repo | `.craft/findings/audit-*.md`: scores, findings, fixes |
| `whereami` | Reorient after a break | Short recap: what's waiting and why, what landed, next step; a dashboard on request |

A skill missing its input offers to run the skill that creates it, e.g. `build` stops and offers `guard`.

## Getting started

**Requires** `git`, [`uv`](https://docs.astral.sh/uv/), your project's toolchain, and Claude Code or another agent host. Any git host or CI works, or none. Without subagents, `build` stops after `verify` for you to run `review` in a new session.

```claude
/plugin marketplace add andpush/craft-skills
/plugin install craft
```

Companion skills: `simplify` and `code-review`, `security-review` (used by `build` and `review`), `playwright-cli` (UI end-to-end tests).

**Onboard:** `/craft:init` for a small project, otherwise `/prod`, `/arch`, `/guard` separately. Existing files are adopted, not overwritten.
- **New project:** you define the product and architecture together. Rerun `guard` once there's code to check.
- **Existing project:** Craft derives both from the code and asks only what code can't tell. `guard` freezes existing violations in a baseline, so only new ones fail and debt can only shrink.

**Then:** add `verify` to your pipeline, and start with `/feat <feature>` and `/build`.

**Recommended LLMs:** Opus/high for `prod` and `arch`, Opus/medium for `feat`, Opus/medium or Sonnet/high for `build`, which runs unattended once permissions are granted.

## Making a change

Spend your attention on what's expensive to undo. Agents can cheaply rewrite internals, but a bad data model, API or security decision gets costlier as code builds on it.

1. **Plan.** `feat` shapes a spec in `.craft/draft/` and, once you approve it, commits it to `.craft/ready/` on main. `task` commits there directly. Approving the goal, contract changes and acceptance criteria is your best use of time.
2. **Build.** `build`, by hand or on a schedule, works on a `craft/<item>` branch in a sibling worktree: acceptance tests (with the code for `task` items), the approved doc and architecture edits, implementation, `verify`, independent `review`, `verify` again.
3. **Merge.** You're asked only what your answer could change, or a risk the spec didn't approve, each with a recommendation. Everything else is on the page, and merging accepts it. Run `review walk` from your main checkout to settle everything waiting.

   | Tier | Typical causes | What happens |
   | --- | --- | --- |
   | 🟢 | Nothing to decide | Merges to local main by itself, unless you asked to try it first, your main checkout has uncommitted changes or isn't on main |
   | 🟡 | A question about behavior, an open medium finding | Waits for your answer |
   | 🔴 | A risky contract change the spec didn't approve, a deleted or skipped test, a weakened architecture check, a failed criterion, an open high finding | Waits for your answer |

4. **Sync.** Skills do no git pull or push on their own, so syncing stays your call. Periodically run `git pull --no-rebase`, `verify`, fix anything red, `git push`. Two changes can each pass and still fail together.

Why you can trust the result:

- **Acceptance tests are committed red first,** written by a separate agent from the spec alone. The reviewer checks later edits; deleting or skipping a test turns the change red.
- **The reviewer isn't the author.** A fresh agent runs `/code-review` and `/security-review`, checks the spec, contracts and `architecture.yaml`, and turns suspicions into failing tests.
- **A script computes the tier.** The reviewer decides what to ask you, but can't hide a failed criterion, a deleted test or a change to the architecture check.
- **Each item is one merge commit** with its code and docs, so one revert undoes it.

**Teams:** claims are local branches, so two developers could build the same item. Build the items you created, or sync before a scheduled run. A duplicate shows up as a conflict at sync.

## The gate: `verify`

One command, wired by `guard` from your existing scripts and named in `README.md`. It runs build, lint, tests and architecture checks, and fails on any failure, including a test filter that matches nothing. `build` runs it before every merge. Call it from CI before deploy too, or changes that skip `build` go unchecked.

Architecture checks fail on:

- an import between units that `architecture.yaml` doesn't allow
- an undeclared kind of I/O library (persistence, client, messaging, server)
- a production file that belongs to no unit
- a broken `must` rule, or deployed exposure that differs from what's declared

The checks read `architecture.yaml` directly and use your stack's own tools, so they need neither Python nor Craft. `guard` proves each one by planting a violation and showing it go red.

## What Craft adds to your repo

```text
README.md                        # ≤100 lines: vision, architecture digest, commands, references
AGENTS.md                        # @README.md first; the rest is yours
CLAUDE.md                        # @AGENTS.md; the rest is yours
PRODUCT.md                       # ≤150 lines: purpose, users, value, constraints, scope
.craft/
├── architecture.yaml            # components, relations, security, data, flows, rules, notes
├── architecture.baseline        # frozen existing violations
├── draft/{idea,feat}-*.md       # unvalidated ideas, specs still being shaped
├── ready/{feat,task}-*.md       # build queue
├── done/                        # shipped items with <item>.review.json, rejected ideas
├── adr/YYYY-MM-DD-*.md          # one decision per file
└── findings/{arch,audit,review}-*.md  # findings and open questions, one file per run
```

`guard` also adds architecture and rule tests to your suite. HTML pages go to a temp folder and are never committed. Craft writes the first sections of `README.md` and keeps them true; you can reword them and add your own.

**Work items** move `draft/ → ready/ → done/` and keep their `type-slug.md` name throughout. The folder is the state: tasks skip `draft/`, and anything committed in `ready/` can be built. A `craft/<item>` branch is the claim, and a failed build adds a `blocked:` line on it.

**Ideas** wait in `draft/`. A `resolution:` line records `postpone` or `reject` with the reason, and a rejected idea moves to `done/`. An idea you implement is deleted once its `feat-` or `task-` item reaches `ready/`.

**Findings** from `arch`, `audit` and `build` (merged but unfixed) land in `.craft/findings/`, one file per run; keep, merge or delete them as you like. In `arch` reconcile you decide each contradiction: update `architecture.yaml` with an ADR on the spot, or change the code through a `feat`.

The queue's order is `priority: high`, then `created:`. Closed work is archived, not deleted.

## Other skills

In the `craft` plugin:

| Skill | Does |
| --- | --- |
| `sa` | design a technical solution: options with a recommendation, ADRs on your yes; also used by `arch` and `feat` |
| `ba` | decompose requirements into epics, features and user stories with acceptance criteria |

Plain skills in `misc/skills/`, not installed with the plugin. To use one, copy its folder to `~/.claude/skills/`:

| Skill | Does |
| --- | --- |
| `orient` | map an unfamiliar repo's structure, architecture and dependencies, in the session |
| `doc-refactor <in> -> <out> [goal]` | merge and dedupe docs, preserving knowledge |
| `tests-optimizer` | prune low-value tests, prove the suite is faster and still green |
| `compare` | compare two codebases, pick a winner |
| `slides`, `ui-mockup`, `uiux-design`, `lit-translate` | decks, clickable mockups, UI/UX design, literary translation |

Avoid `code-reviewer`: it is being replaced by `review`.

## License

MIT
