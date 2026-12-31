---
name: review
description: Review a change before merge; `review walk` asks the human the open decisions and merges what they accept.
---

Find what only the human can decide, prove what you can, and say plainly what wasn't checked. A script computes the tier from the diff and your fields. Zero findings is a valid result; padding is not.

**Independence.** The reviewer is not the author. If this conversation wrote the change, run this skill in a subagent given only the item path, the base and head refs, and this skill.

## Invocation

- `review` — the current branch (`craft/<item>` finds the item) against main.
- `review <item | branch>` — that item or branch against main.
- `review walk [item]` — settle the open decisions of everything waiting, or just that item (below).

## Process

### 1. Triage

```bash
uv run --quiet <this-skill-dir>/scripts/review.py [item] [--base REF] [--head REF]
```

It writes `<item>.review.json` next to the item (no item: a temp file), with triggers from the diff and `architecture.yaml` (⚪ only tells you where to look), new dependency edges, the tier, the AC skeleton from the spec's Acceptance table, and a `not_checked` list seeded with the reviewers, rules without a check and ACs without a command. It prints what is still incomplete. Rerunning keeps your fields and recomputes the rest.

### 2. Automated reviewers

Run the `code-review` skill on base..head (effort `high` when a trigger names security, data, a contract or an external call, `medium` otherwise) and the `security-review` skill. Fold their findings in as `plausible` unless they're proven. Then remove their lines from `not_checked`. If a tool isn't available on this host, do that pass yourself and say so in `not_checked`.

### 3. Own lenses — what those tools miss

- **Spec conformance** → `deviations`: what the diff does that the spec didn't ask for, does differently, or leaves out. An edited AC test or rule check must still check the same thing; a weakened one gets an `ask`. So does an item changed on the branch (`git diff <base>..<head> -- <item>`) without the human's decision, if it changes behavior.
- **Contracts** → `contracts`, one per dependency/schema/api/event trigger and per architecture change to externals or data. Each needs `what`, `consequence`, `compat` and `migration`.
  - **Schema:** read the migration whole. Check for destructive steps, NOT NULL without a default, locking index builds, backfill, and whether old code runs against the new schema.
  - **API and events:** check for removed, renamed or newly required fields, changed semantics, versioning, and consumers' idempotency and ordering.
- **Architecture:** code that imports what `uses` in `architecture.yaml` doesn't list is a deviation. A write its `writes` doesn't list is a high finding.
- **Blast radius** → `blast`: for each changed public symbol, list the callers outside the diff (LSP references, or grep) and the tests that cover them. Stop after the five symbols with the most callers.
- **Negative cases:** check the spec's testing approach, then the usual suspects: another user's or tenant's data, revoked rights, duplicates, reordering, concurrency, partial failure. An untested one is a suspicion.
- **Rules without a check:** check each one in `not_checked` against the diff, then remove it. A violation becomes a finding.
- **Change cost:** if this change makes the next ordinary change harder (new coupling, duplicated logic), record it as one low finding.

Finding = `where` → `invariant` → `scenario` → `consequence` → minimal `fix`. IDs are `H`/`M`/`L` by severity plus a number that's never reused across rounds (`H1`, `M2`, `L3`).

### 4. What to ask

The human's attention is the scarcest resource here. Add `ask` to an entry only if their answer could change the code, or if they'd be accepting a real risk that the spec didn't approve: data loss, a breaking change for someone outside this repo, wider access, a new outside service or cost, different behavior for users. Write the question in plain words and end with your recommendation.

No `ask` for what the spec approved, what is harmless, or what has a clear fix. For a rare case with small harm, take the simplest behavior and leave it as a low finding. More than five asks: you're passing on work that's yours.

### 5. Counterexamples

For each high or medium suspicion, write the smallest test that fails because of it. Name it `<ID>_<behavior>` (e.g. `H1_retriedSubmitReturnsSameOrder`) and run it.

- **Fails:** mark the finding `confirmed` and set `test`.
- **Passes:** drop the finding, or mark it `plausible` if the test couldn't reach the scenario.

Give each one a single attempt; don't fight the harness. On a `craft/` branch, commit the tests as `test: counterexamples H1, H3`. A red `verify` is then the gate that keeps the bug from merging. On someone else's branch, leave them uncommitted and say so.

### 6. Evidence

Run every AC command and record `pass` or `fail`.

### 7. Close

Rerun the script, and resolve every `incomplete` line, or state why in `not_checked`. Don't fix the code: fixes belong to `build` or the user. Then open the changes view:

```bash
uv run --quiet <this-skill-dir>/scripts/diff2html.py <the review file step 1 printed>
```

Flags: `--help`.

Report in at most 8 lines: the tier, the decisions to make, and what wasn't checked.

## review walk

Works from any checkout. The human doesn't need to know about branches or worktrees.

**The queue.** For each `craft/*` branch, read the item and its `<item>.review.json` with `git show craft/<item>:.craft/ready/…`. No review file and no `blocked:` line means it's still building: skip it. Take 🔴 and blocked items first, then 🟡, then 🟢. Find each one's worktree in `git worktree list`, or `git worktree add ../<repo>-<item> craft/<item>`, and run git there with `git -C <worktree>`.

**Each item.** Open the changes view from `<worktree>/.craft/ready/<item>.review.json`, then send one message:
- one line on what the change does;
- each open decision in plain words, for someone who hasn't read the code: what happens, the choice, your recommendation. That's the entries with an `ask`, and any other red or yellow trigger;
- one line on the rest: how many items are on the page, and what wasn't checked.

Nothing to decide: say so and ask merge / skip. The human can answer everything at once ("as you suggest"), ask for details or send it back. Record a verdict only for what you asked. Merging accepts the rest.

**Blocked:** give the reason, settle it with the human, amend the item in the branch if that changes it, and treat it as sent back.

**Ending an item.** Drop findings the human called a false alarm, and commit any verdicts (`review: <item> verdicts`). Then:

- **Merge:** run `build`'s Integrate and Merge steps, without reopening the view. A red `verify` or a dirty main checkout leaves the item waiting: say why and move on.
- **Send back, or any "change":** record each `change` verdict and its minimal fix in `fixes` (ID → fix), and leave the branch. That's the fix list `build <item>` picks up.
- **Skip:** leave it waiting.

After the last item, report what merged, what went back and what was skipped, and offer to run `build <item>` for each one sent back.

**A branch outside `craft/`.** `review walk <branch>` walks only that branch. Its review file is in the temp folder, so there's nothing to commit, and merging stays with the user.

## Re-review after a fix

Read only the fix diff (`git diff <reviewed head>..HEAD`). Rerun the AC commands and each finding's test: green → `fixed`, still red → keep it and say why. Run step 2's reviewers (effort `medium`) and step 3's lenses on the fix diff; new problems get new IDs. Then rerun the script without `--base`, so the tier still covers the whole change.

## review.json — your fields

```json
"deviations": [{"id": "D1", "what": "", "where": "path:line", "ask": ""}],
"contracts":  [{"id": "C1", "kind": "dependency|schema|api|event|data-writer|data-copy|external-call|config",
                "what": "", "consequence": "", "compat": "compatible|breaking|needs-migration|needs-versioning",
                "migration": "expand-only|backfill|contract|none", "where": "path:line"}],
"blast":      [{"id": "B1", "symbol": "", "change": "", "callers": ["path:line"], "covered_by": ["test"], "where": "path:line"}],
"findings":   [{"id": "H1", "severity": "high|medium|low", "status": "confirmed|plausible|fixed", "where": "path:10-24",
                "invariant": "", "scenario": "", "consequence": "", "fix": "", "test": ""}],
"evidence":   [{"ac": "AC1", "criterion": "", "command": "", "result": "pass|fail|not-run"}],
"not_checked": ["what was not checked, and why: reported, never blocks the merge"],
"verdicts":   {"H1": "accept|change"},
"fixes":      {"H1": "minimal fix for a `change` verdict"}
```

`ask` works in `deviations`, `contracts`, `findings` and `blast`; leave it out when there's nothing to decide. An open one makes the review red on a contract, yellow elsewhere.

`where` is `path:line` or `path:start-end` at head. The changes view uses it to cut the real diff hunk, so it must be precise. The script owns `item`, `base`, `head`, `tier`, `triggers` and `new_edges`.
