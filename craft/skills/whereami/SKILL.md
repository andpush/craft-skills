---
name: whereami
description: Use when user asks about the state of the project to orient fast after a context switch — recall where work was left off, what was being solved, whether it landed, and the likely next step.
---

Reload the user's context in seconds: read the artifacts, infer the story, report it compressed. Not a code review.

## Where things are

- `PRODUCT.md`: what this is, from its first lines.
- `.craft/draft/`: `idea-*` candidates and `feat-*` specs still being shaped. `.craft/ready/`: the queue. `.craft/done/`: the timeline. Filenames are the index, so open files only when needed.
- **Claims:** a `craft/<item>` branch. On that branch, a `blocked:` line in the item means a build failed it. A `<item>.review.json` means it's waiting for the human; report its open decisions (`ask`). A 🟢 that is waiting was either held by the user or couldn't merge because main wasn't clean. Neither, and no recent commit: a stale claim.
- **Ideas:** parked, not tasks. No `resolution:` means not looked at; `postpone` means not now. Lead with `priority: high`, count the `low`, and flag those without a priority as awaiting triage. An `idea-remove-*` whose condition now holds is due.
- **Decisions:** the newest `.craft/adr/*.md`.
- **Findings:** the newest in `.craft/findings/` and its age; count its `high` items and questions.
- Git: uncommitted changes, unmerged branches, recent commits.

## Report

```
PROJECT: <one line>
STATE:   <healthy / stalled / blocked, and why>
WAITING: <blocked, then waiting for review, then in progress>
LAST:    <3-5 items with dates: what landed, what's still open>
NEXT:    <1-3 most useful moves>
```

Omit empty lines. Build an HTML dashboard only when asked: one self-contained file in a temp dir, never in the repo.
