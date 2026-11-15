# Decision records

One file per decision that shapes results or is costly to reverse: `NNN-short-title.md`, numbered in order. Proposed decisions are listed in the active plan (`docs/plans/`); a record is written when the decision is made, usually inside the issue that makes it.

Records are not edited after they are accepted. A later decision that overturns one gets a new record with `Supersedes: NNN`, and the old record's status becomes `Superseded by NNN`.

## Template

```markdown
# NNN: Title

**Status:** Proposed | Accepted | Superseded by NNN
**Date:** YYYY-MM-DD · **Issue:** #N

## Context
What forces the decision; what we measured.

## Decision
What we will do, stated so someone can implement it.

## Alternatives considered
Each option and why it lost.

## Consequences
What changes downstream, what gets harder, what to watch for.
```
