# Workshop: run a software factory on jot

About an hour. You copy a tiny notes CLI, `jot`, with 26 realistic issues, and let the factory sort them, fix one bug end to end, and refuse what it should refuse. Nothing touches GitHub: the issues come from `issues.json`, and merges land on your copy's local `main`.

## Before you start

- Claude Code 2.1.287 or newer, signed in.
- Python 3.9 or newer and git.
- The plugin, installed once (see the main [README](../README.md#install)).

```bash
git clone https://github.com/ismailcelik-tr/claude-code-software-factory.git
./claude-code-software-factory/workshop/start.sh ~/jot-factory
cd ~/jot-factory && claude
```

`start.sh` copies `workshop/jot` to a new folder and makes it a git repository with one commit. The factory's rules are already in `.factory/config.json`: local mode, tests with `python3 -m unittest discover -s tests`.

Type `/factory-board` to open the live board beside the chat. Run `/factory:status` anywhere the panel is not drawn.

## Lab 1: Sort (15 min)

```
/factory:triage
```

The factory reads `issues.json` and gives each issue a verdict. It asks three questions in order: is it a good problem, why (five times, down to a line of code), and what the smallest fix is. Duplicates point to the lowest-numbered issue of their group.

**Check:** compare the board with [answer-key.md](answer-key.md). The three bug groups and the two rejects matter most.

## Lab 2: Fix and merge (20 min)

Merging without a human review is something Claude Code blocks by default. You lift that for this project only:

```
/factory:allow-merge
/factory:approve 7
/factory:run 1
```

Issue #7: removing a note makes the next one reuse a live id. Watch the line:

1. the reproducer proves the bug with real `jot` commands;
2. the builder fixes `next_id()` and adds a test;
3. the fast gate checks that the new test fails on the old code and passes with the fix;
4. three reviewers (correctness, shape, security) each say GREEN or CHANGES;
5. `cc-factory merge` checks everything again, merges, and runs the tests on `main` once more.

**Check:** `git log -1` shows the fix with its review record: who approved, what proved it, what each reviewer said.

## Lab 3: Watch it say no (15 min)

```
/factory:approve 35 2
/factory:run 2
```

- **#35** asks for a GitHub Actions workflow. The change is fine, but it touches `.github/`, which always waits for a person. It lands in **Needs you**.
- **#2** is a crash on an empty notes file. Read what `review-correctness` says. A fix that turns every unreadable file into "no notes" loses data on the next save. See the end of the [answer key](answer-key.md#lab-3-what-a-good-reviewer-catches-on-2).

## Bring it home (10 min)

In your own repository:

```
/factory:setup
```

It finds your test command, writes `.factory/config.json`, and asks before committing it. Start in `local` mode if you want to watch a few runs before it opens pull requests.
