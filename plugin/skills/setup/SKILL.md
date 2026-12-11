---
description: Set up the software factory in this repository. Use when the person asks to install, set up or configure the factory here.
---

# Set up the factory

Ask before every change, in one line, and wait for yes. Reading needs no yes.

1. Run `cc-factory doctor`. If it reports a working factory, show it and stop.
2. Find out how this project runs its tests and gets ready to run them. Read the README, `package.json` scripts, `pyproject.toml`, `Makefile`, `go.mod`, `Cargo.toml` or the CI workflow. Run the test command once to see it pass. A factory on red tests cannot prove anything: if they fail, say so and stop.
3. Pick the mode:
   - `pr` when `origin` is a GitHub repository and `gh auth status` works: issues come from GitHub, work lands as squash-merged pull requests.
   - `local` otherwise: issues come from a JSON file in the repo (`issues.json`, the shape `gh issue list --json number,title,body,labels` prints), work lands on the local base branch.
4. Show the person the plan in one block: mode, base branch, test command, setup command (run once in each new worktree, e.g. `npm ci`; empty when none). Ask `OK? (yes / no)`.
5. Run `cc-factory init --mode <mode> --base <base> --test '<test>' [--setup '<setup>']`.
6. Show `.factory/config.json` and explain two settings in one line each:
   - `ask_globs`: paths that always wait for a person (sign-in, secrets, migrations, dependency files, test config). The factory's own files, `.github/` and `.claude/` are always on the list.
   - `reviewers` and `max_rounds`.
   Offer to adjust them for this project.
7. The rules count only once they are on the base branch. Ask yes/no to commit `.factory/` to it (and push in `pr` mode). Never push anything else.
8. Run `cc-factory doctor` again and finish with the three steps that are the person's own:
   - `/factory:allow-merge`: lets the factory merge here once every check passes;
   - approve issues: add the `factory` label on GitHub, or `/factory:approve <n>`;
   - `/factory:triage` to sort the backlog, `/factory:run` to work, `/factory-board` for the live panel.
