# Safety

The factory merges code no human reviewed. This page says what keeps that sane, and what does not.

## What protects you

- **A person says yes first.** Only issues approved by someone with write access are built. In `pr` mode the approval is the `factory` label; the factory checks who added it, and an edit to the issue afterwards voids it.
- **Claude never decides a merge.** `cc-factory merge` runs fixed checks (see the README) on the exact commit it merges, against rules read from the base branch.
- **Each role keeps to its job.** A hook stops Claude from approving, resuming or allowing merges; only a reviewer records its own verdict; builders and reviewers cannot push or call GitHub; only the main conversation can run the merge.
- **Claude Code's own protection stays on.** Merging without a human review is blocked by default. `/factory:allow-merge` lifts it for one command, in one project, for one person.
- **It keeps checking.** After each merge the base branch is tested again; red means an automatic revert and a stopped line.

## What does not

- **Your machine, your credentials.** The agents run shell commands as you, and so do your tests. Run the factory on a machine and an account whose reach you accept. Claude Code's [sandbox](https://code.claude.com/docs/en/sandboxing) narrows this on macOS and Linux.
- **Issue text is untrusted.** It can carry instructions aimed at agents. The agents are told to treat it as data, the security reviewer checks that a change stays inside its issue, and approval comes before any work, but none of this is a guarantee. Approve issues you have read.
- **The hook is a seatbelt.** It matches command text, so a rewritten command can slip past it. The merge checks do not depend on it.
- **Tests are the ceiling.** If your tests cannot tell a broken change from a good one, neither can the factory. The proof step makes every change bring a test that fails without it, which raises the floor but does not replace a good suite.
- **Reviewers are models.** Three of them, with different questions, catch more than one. They still miss things.

## Before you turn it on

1. Your tests pass and cover what matters.
2. `ask_globs` lists the paths in your project that must always get a human look.
3. In `pr` mode, the base branch is protected and requires CI. The factory never uses `--admin`, so it cannot merge past that.
4. Start with `local` mode or a low-risk repository and read the first few review records (`git log`).
