---
name: build
description: Implement a ready item from `.craft/ready/` on its own branch — acceptance tests first, implement, verify, independent review, docs closed in-branch, then merge or wait for the human. Use for "build", "build next", "build <item>", "build all".
---

Turn a ready item into a verified, reviewed branch that lands code, docs and the item's move to `done/` in one merge. The item is the brief: `feat` or `task` wrote it to execute from cold. If it needs a design decision, it wasn't ready — stop and send it back to `feat`.

You orchestrate; subagents write the tests and the code, and a fresh one reviews. Keep your own context for the queue, the gates and the report.

## Before the first item

- `README.md` names the `verify` command. No `verify` → stop and offer `guard`; without it there is no gate.
- Do not pull or push unless asked: a push may trigger a deploy.

## The queue

`.craft/ready/` holds `feat-` and `task-` items. Anything committed there on main is ready. A failed build adds `blocked: <reason>` on its branch. An item is done when it's in `.craft/done/`. The claim is the branch `craft/<item>` — there is no in-progress status and no owner field.

## Invocation

`build` — the next item · `build <item>` — that item, resuming its branch if it exists · `build all` — until the queue is empty or one fails.

## Process

### 1. Pick

Read the queue from the `main` branch, not the working tree (`git ls-tree --name-only main .craft/ready/`, `git show main:.craft/ready/<item>.md`). Unclaimed = no `craft/<item>` branch (`git branch -a --list '*craft/<item>'`). Skip an item whose `depends_on:` items aren't all in `.craft/done/` on main. Order: `priority: high` first, then `created`. Check it's buildable: a goal, `target:` components, an Acceptance table. If not, skip it and say why.

### 2. Claim

```bash
git worktree add ../<repo>-<item> -b craft/<item> main     # fails = another run has it, pick the next
```

Do everything from here on in that worktree, and give subagents its path. If this session already runs in a linked worktree, use `git switch -c craft/<item> main` there instead.

Resuming: `git worktree list` finds it, or `git worktree add ../<repo>-<item> craft/<item>`. Read the branch's commits and continue from the first step not done (an AC commit means step 3 is done).

A `change` verdict in the review file means a `review walk` sent the item back. Its `fixes` field is the fix list: start at the fixes in step 6, and clear each verdict and fix as it lands.

### 3. Acceptance tests first — feat items

Skip for `task` items: their tests come with the code.

A subagent gets only the item path, `README.md` and this brief:
- Write a test for each AC that has a command, named `AC<n>_<slug>_<behavior>` so the command selects it.
- Test behavior through public interfaces, as the criterion states it.
- No production code. In a compiled language, a compile error on a symbol the spec names counts as failing.

Then run each AC command yourself. Each must fail, on an assertion or on that missing symbol — not on a typo or a harness error. The exception is a criterion marked `Unchanged:`, whose test must pass now and after. Any other test that already passes is vacuous or the behavior exists: give the subagent one try to fix it, otherwise note it for the report. Commit:

```bash
git commit -m "test: acceptance tests for <item>"
```

`review` finds this commit by its subject and flags later edits to its files.

### 4. Implement

First apply the item's **Doc impact** exactly — the only doc edits this skill makes — and commit (`docs: <item>`), so `verify` checks the code against the approved `architecture.yaml`. If that file changed, `uv run --quiet <this-skill-dir>/../arch/scripts/validate.py` must show no errors.

A subagent gets the item path, `README.md`, the AC commit's file list, and these rules:
- Stay inside the `target` components and the relations `.craft/architecture.yaml` lists for them.
- Read the `notes` in `architecture.yaml` about what you touch. If the change would make one false, stop and raise it.
- You may adapt an AC test to a rename or restructure, saying why in the commit. If the criterion itself looks wrong, stop and report it — that's a spec question, not a code one.
- Don't edit `.craft/architecture.yaml`, `PRODUCT.md`, `README.md` or `AGENTS.md`: the doc impact is already applied.
- Report what changed and anything done differently from the spec, with the reason.

A small `task` item may be done inline.

### 5. Simplify, then verify

Run the `simplify` skill on `main...HEAD` and commit its fixes. Then run `verify` and show the exit code and the tail of the output in the transcript — the gate is what was shown, not what was claimed. Red → back to the implementer with the failure; after three red runs, the item is blocked.

### 6. Review

Spawn a fresh subagent with: "Run the `review` skill for item `.craft/ready/<item>.md` on branch `craft/<item>`, base `<merge-base>`, head `<sha>`. Report the tier, the decisions to make and a fix list; don't open the changes view." It writes `.craft/ready/<item>.review.json` and commits its counterexample tests.

- **Fix:** what has a clear fix — confirmed findings, failing ACs, weakened tests, architecture violations. The implementer gets the fix list (ID → fix) and makes the counterexample tests green without editing them.
- **Leave to the human:** entries with an `ask`. Bring them once, after the last round, in one message as `review walk` does. When the human decides one, amend the item in the branch first — Review Brief contracts, an AC row for the new behavior — and commit (`spec: <item> — <decision>`); then it's a fix like the others.
- **Rounds:** after each fix, verify, then spawn a fresh reviewer: "Re-review item `<item>`: the reviewed head was `<sha>`." At most two rounds; whatever remains stays in the review. Close only on a green `verify`: a confirmed high or medium finding still open after the rounds is a Fail with `blocked: <IDs> open — review walk`.

### 7. Close in the branch

1. Write the ADRs the item agreed to, in the format of [../sa/reference/adr.md](../sa/reference/adr.md).
2. File an idea (`.craft/draft/idea-<slug>.md`) for each temporary flag or adapter, with its removal condition, and for each deferral the item says to keep. Other deferred work only goes in the report.
3. Commit these without the review file (`docs: <item> ADRs and ideas`), then rerun the review script without `--base` so the tier covers them too:
   ```bash
   uv run --quiet <this-skill-dir>/../review/scripts/review.py .craft/ready/<item>.md
   ```
   Run any AC it lists as not run and record the result.
4. Commit the review file (`review: <item>`). A committed review file is what marks the item as finished building.

### 8. Integrate

If main moved, merge it into the branch — don't rebase: the review's refs must stay reachable. If that merge touched the changed files, re-review.

Then run `verify` and show the result, even if main didn't move: step 7 changed the branch since the last run. Red → back to the implementer, as in step 5.

Open the changes view (`--no-open` on an unattended run):

```bash
uv run --quiet <this-skill-dir>/../review/scripts/diff2html.py .craft/ready/<item>.review.json
```

🟢 green goes on to Merge, unless the user asked to try it first. 🟡 and 🔴 need a decision: if the user is here, ask now, as `review walk` does for one item. Otherwise the branch and its worktree wait for `review walk`, which runs this step and the next once the human accepts.

### 9. Merge

The merge happens in the main checkout, the first entry of `git worktree list`. If it isn't on main or has uncommitted changes (`git -C <main checkout> status --porcelain -uno`), don't touch it: leave the branch waiting and say why. If main moved since your last `verify`, go back to step 8.

In the branch, add findings still open to `.craft/findings/review-<YYYYMMDD>-<N>.md` ([template](../arch/reference/findings-template.md)). Remove any `blocked:` line, set `updated:`, then `mkdir -p .craft/done`, `git mv` the item and its same-basename files (`<item>.review.json`, `<item>-*.png`) there, and commit (`done: <item>`). Then:

```bash
git -C <main checkout> merge --no-ff -m "merge: <item> (<tier>)" craft/<item>
git -C <main checkout> worktree remove <worktree>
git -C <main checkout> branch -d craft/<item>
```

Each item is one merge commit, never squashed, so the AC commit stays reachable and `git revert -m 1` undoes the whole item.

### 10. Report

Per item, short: merged or waiting, the decisions to make, what wasn't checked, what was deferred. For `build all`, end with: merged, waiting, blocked, left.

## Fail

Add `blocked: <one-line reason>` to the item on the branch and commit. The branch keeps the item claimed until the human clears it. Stop — `build all` stops here too.

## Notes

- **No subagents on this host:** do steps 3–4 inline, then stop after verify and ask the user to run `review` in a new session. The author doesn't review its own change.
