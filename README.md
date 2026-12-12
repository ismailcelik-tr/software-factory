# Software Factory

A [Claude Code](https://code.claude.com) plugin that runs a small software factory on your own repository. It sorts your issues, proves each bug, builds the fix, has three reviewers check it, and **merges on its own** once every check passes. You decide what gets built. The checks decide what gets merged.

It runs on Claude models through Claude Code. Its merge decisions come from a plain Python program with tests, not from a model.

> An independent project, not made or endorsed by Anthropic.

## How it works

![The factory line: each station sits in the column of whoever decides there: you, the Claude agents, or cc-factory](docs/images/factory-line.svg)

The same line as a diagram:

```mermaid
flowchart LR
    I[Open issues] --> T["Triage<br/>good problem? · five whys · smallest fix"]
    T --> A{{"A person approves<br/>(label or /factory:approve)"}}
    A -- bug --> P["Reproducer<br/>proves it with real output"]
    A -- feature --> B
    P --> B["Builder<br/>fix + a test that fails without it"]
    B --> F{"Fast gate<br/>tests · proof · risky paths"}
    F -- red --> B
    F -- green --> R["Three reviewers<br/>correctness · shape · security"]
    R -- CHANGES --> B
    R -- all GREEN --> M{"Merge gate<br/>every check again"}
    M -- pass --> G([Merged])
    G --> K{Tests on main}
    K -- red --> V["Revert and<br/>stop the line"]
    F -- risky --> N([Needs you])
    M -- "risky · CI red · round limit" --> N
```

A person says yes once, at the start. After that, nobody waits for a human unless a check says so.

### Who decides what

```mermaid
sequenceDiagram
    actor You
    participant Claude as Claude Code (conductor)
    participant Agents as Agents (reproducer, builder, 3 reviewers)
    participant Gate as cc-factory (deterministic)
    participant Git as Git / GitHub

    You->>Gate: /factory:approve 7
    Claude->>Gate: cc-factory start 7
    Gate->>Git: branch factory/7 in its own worktree
    Claude->>Agents: prove, build, review
    Agents->>Gate: proof, built, verdicts (each reviewer only its own)
    Claude->>Gate: cc-factory merge 7
    Gate->>Gate: approval unchanged? all GREEN on this commit?<br/>new tests fail on old code? merged result green? no risky path?
    Gate->>Git: merge (squash), then run the tests on main again
    Git-->>Gate: red after merge?
    Gate->>Git: revert and stop until you /factory:resume
```

![The merge gate: six checks that must all pass before cc-factory merges](docs/images/merge-gate.svg)

Claude proposes. Only `cc-factory` merges, and only when every one of these holds on the exact commit being merged:

| # | Check | Fails to |
|---|---|---|
| 1 | A person approved the issue, and its text has not changed since | Needs you |
| 2 | Every reviewer (correctness, shape, security) said GREEN on this commit | Back to review |
| 3 | The new tests **fail on the old code** and pass with the change; existing tests are left as they were | Back to the builder |
| 4 | All tests pass on the change merged into the current base branch | Back to the builder |
| 5 | No risky path: CI files, `.claude/`, `.factory/`, sign-in and secrets, migrations, dependency files, test config, more than 400 changed lines | Needs you |
| 6 | Pull request mode: the project's CI is green; the merge is pinned to the tested commit and never uses `--admin` | Back to the builder / Needs you |

After a merge the base branch is tested again. If it went red, the factory reverts the merge and stops the line until a person runs `/factory:resume`. The rules are read from the base branch, so a branch cannot loosen its own.

## What it looks like

The board beside the chat in Claude Code (`/factory-board`), during a real run of the workshop: one issue in review, its three reviewers reporting in.

![The factory board panel in Claude Code](docs/images/board-panel.svg)

Every merge carries its review record: who approved it, what proved it, and what each reviewer said, including the notes that did not block.

![A merge commit with its factory record](docs/images/review-record.svg)

## Install

In Claude Code, version 2.1.287 or newer:

```
/plugin install factory --marketplace ismailcelik-tr/software-factory
```

You also need Python 3.9+, git, and for pull request mode the [GitHub CLI](https://cli.github.com) signed in (`gh auth login`). macOS, Linux and WSL are supported; native Windows is untested.

## Use it on your repository

```
/factory:setup           finds your test command, writes .factory/config.json, asks before committing it
/factory:allow-merge     lets the factory merge here, for you only (see below)
/factory:triage          sorts the open issues
/factory:approve 12 14   says yes to what should be built (or add the `factory` label on GitHub);
                         on a card in Needs you, it hands the work back to the builder
/factory:run             builds, reviews and merges the approved issues
/factory-board           opens the live board beside the chat
```

Two modes:

- **`pr`**: issues come from GitHub. Each change becomes a pull request that is squash-merged when the checks pass. Risky work stays open as a pull request for you.
- **`local`**: issues come from an `issues.json` file. Changes land on your local base branch. No GitHub account needed; the workshop uses this.

### Why `/factory:allow-merge`

Claude Code blocks merging a pull request that no human approved. That default protects you, and the factory does not get around it. `/factory:allow-merge` adds one rule, `Bash(cc-factory merge *)`, to **your own** `.claude/settings.local.json` in that project. It is never committed, so everyone who uses the factory on a repository gives this consent themselves. Every other way to merge or push to the base branch stays blocked. Delete the line to take it back.

## Try it first: the workshop

An hour, nothing touches GitHub: [workshop/README.md](workshop/README.md). You let the factory sort 26 issues of a tiny notes CLI, fix one bug end to end, and refuse two things it should refuse.

## Configuration

`.factory/config.json`, committed to the base branch:

| Key | Default | Meaning |
|---|---|---|
| `test` | (required) | the command that runs your tests |
| `setup` | `""` | runs once in each new worktree, e.g. `npm ci` |
| `mode` | `pr` | `pr` or `local` |
| `base` | `main` | the branch work lands on |
| `reviewers` | `correctness, shape, security` | every one must say GREEN |
| `max_rounds` | `3` | build rounds before it goes to a person |
| `max_lines` | `400` | larger changes go to a person |
| `ask_globs` | sign-in, secrets, migrations, dependency and test config files | paths that always wait for a person; replaces the default list |
| `test_globs` | common test file patterns | what counts as a test file for the proof |
| `label` | `factory` | the approval label in `pr` mode |
| `issues_file` | `issues.json` | the issue file in `local` mode |

The factory's own files, `.github/`, `.claude/`, `CLAUDE.md` and `AGENTS.md` always wait for a person, whatever `ask_globs` says.

## Limits

Read [docs/safety.md](docs/safety.md) before you run it on code that matters. In short:

- The agents and the merge run on your machine, with your credentials. The checks stop mistakes. They are not a wall against a determined attacker, which is why only issues a person approved are built.
- Your tests are the ceiling. A change your tests cannot tell apart from a broken one can merge.
- The proof needs a test that fails before the change. A change that only adds tests or only refactors cannot pass it, and ends with a person once the round limit is reached.
- One issue at a time, so each merge is tested on the latest base branch.

## Develop

```bash
python3 -m unittest discover -s tests -t .   # the gate, the CLI and the guard
claude plugin validate plugin
claude plugin test plugin                    # the board panel
claude --plugin-dir ./plugin                 # try your changes
```

To release, raise `version` in `plugin/.claude-plugin/plugin.json` and tag it (`v0.2.0`). Installed copies update only when that version changes.

How the pieces fit: [docs/how-it-works.md](docs/how-it-works.md).

## License

MIT. See [LICENSE](LICENSE).
