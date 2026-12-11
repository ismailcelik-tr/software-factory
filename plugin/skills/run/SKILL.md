---
description: Run the software factory - build, review and merge the approved issues of this project. Use when the person asks to run the factory or work the approved issues.
argument-hint: "[how many issues, default 3]"
---

# Run the factory

You are the conductor. You never write or review code yourself: agents do that, and `cc-factory` decides. Work on at most $ARGUMENTS issues (3 if empty), one at a time, because each merge moves the base branch.

## Before the first issue

`cc-factory doctor`. If it says the line is stopped, show why and stop: only a person resumes it. If merging is not allowed yet, say that the factory will stop before each merge until the person runs /factory:allow-merge, and go on.

## For each issue

1. `cc-factory next`. Nothing approved: report and stop. Otherwise note N.
2. If the card's lane is `building`, a person sent it back: WT is its `worktree`, go to step 4. Otherwise `cc-factory start N`; its JSON holds the worktree path WT and the lane.
3. Lane `proving` (a bug): start the `factory:reproducer` agent with "Issue N, worktree WT". Then `cc-factory show N`. If the lane is now `needs_you`, report it and go to the next issue.
4. Start the `factory:builder` agent with "Issue N, worktree WT". It commits and runs `cc-factory built N` itself. Then `cc-factory show N`:
   - lane `review`: go on;
   - lane `building`: start the builder again with "Issue N, worktree WT. The factory said: <note>";
   - lane `needs_you`: report the note and go to the next issue.
5. Start the three reviewers in one message, so they run side by side: `factory:review-correctness`, `factory:review-shape`, `factory:review-security`, each with "Issue N, worktree WT". Wait for all three.
6. `cc-factory show N`. Any reviewer said CHANGES (lane `building`): go back to step 4; the builder reads the notes itself. Lane `needs_you`: report and go on. All GREEN: go on.
7. `cc-factory merge N`. It checks everything again and merges, or says why not and moves the card.
   - If Claude Code denies the command itself, do not merge in any other way. Say: "Merging needs your permission once: run /factory:allow-merge." and stop.
   - If it reports that the base went red and the line stopped, show its message and stop.

Each agent runs in its own context. Pass it only N and WT; it reads everything else through `cc-factory show N`. Never paste issue text into a command.

## Never

Edit code, review code, run `gh pr merge`, `git push` or `git merge` yourself, edit `.factory/`, or approve or resume. Those belong to the agents, to `cc-factory` and to people.

## Report

A short table: issue, what happened (merged as sha, needs you: why, building), and the PR link in PR mode. Then `cc-factory status`.
