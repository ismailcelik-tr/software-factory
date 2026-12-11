# How it works

## Pieces

| Piece | Where | Job |
|---|---|---|
| Skills | `plugin/skills/` | `/factory:setup`, `triage`, `run`, `status`, and the people-only `approve`, `resume`, `allow-merge` |
| Agents | `plugin/agents/` | `reproducer`, `builder`, `review-correctness`, `review-shape`, `review-security` |
| `cc-factory` | `plugin/bin/`, `plugin/factory/` | the board, the worktrees and every check. Python, standard library only |
| Guard | `plugin/hooks/guard.py` | keeps each role to its own commands |
| Panel | `plugin/hooks/register.tsx` | the live board beside the chat |

`cc-factory` is layered: `cli` calls `flow`; `flow` uses `gate`, `policy`, `board` and `config`; those reach git and GitHub only through the `git`, `github` and `local` drivers.

## A card's lanes

```
inbox -> waiting -> approved -> proving -> building <-> review -> merged
                                    \          \          \
                                     +----------+----------+--> needs_you
closed: duplicate, answered, rejected
```

## State

Everything lives in the project, under `.factory/`:

- `config.json`: the rules, committed to the base branch;
- `board.json`: the cards, never committed;
- `worktrees/<n>`: one git worktree per issue, on branch `factory/<n>`;
- `log/`: the output of every test run the gate made.

## The gate, step by step

`cc-factory built <n>` (after each build round) and `cc-factory merge <n>` run the same checks, cheapest first:

1. the diff against the base branch is not empty, touches no risky path, and only adds to existing test files;
2. the base branch itself is green (cached per commit);
3. the new test files, put onto the old code, fail there;
4. the change, squashed onto the current base branch, passes every test.

`merge` adds, before them: the approval still holds and every reviewer said GREEN on this commit; and after them: in `pr` mode, push, open the pull request and wait for CI; then merge, test the base branch again, and revert if it went red.
