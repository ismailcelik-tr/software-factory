"""The git driver: everything the factory asks of git goes through Repo."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from factory.policy import Change
from factory.shell import CommandError, run

WORKTREES = ".factory/worktrees"


class Repo:
    def __init__(self, root: Path):
        self.root = root

    @classmethod
    def find(cls, cwd: Path) -> "Repo":
        """The main checkout, also when called from inside one of its worktrees."""
        try:
            common = run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd).strip()
        except (CommandError, OSError) as error:
            raise CommandError(f"{cwd} is not inside a git repository") from error
        path = Path(common)
        if path.name != ".git":
            raise CommandError("bare repositories are not supported")
        return cls(path.parent)

    def git(self, *args: str, cwd: Path | None = None, check: bool = True) -> str:
        return run(["git", *args], cwd or self.root, check=check).strip()

    def sha(self, ref: str) -> str | None:
        return self.git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", check=False) or None

    def show(self, ref: str, path: str) -> str | None:
        try:
            return run(["git", "show", f"{ref}:{path}"], self.root)
        except CommandError:
            return None

    def changes(self, base: str, head: str) -> list[Change]:
        """What head changes since it left base."""
        span = f"{base}...{head}"
        raw = self.git("diff", "--raw", "-z", "--no-renames", span).split("\0")
        modes = {}
        for meta, path in zip(raw[0::2], raw[1::2]):
            _, new_mode, _, _, status = meta.split()
            modes[path] = (status[0], new_mode)

        changes = []
        for entry in self.git("diff", "--numstat", "-z", "--no-renames", span).split("\0"):
            if not entry:
                continue
            added, deleted, path = entry.split("\t", 2)
            status, mode = modes.get(path, ("M", "100644"))
            binary = added == "-"
            changes.append(Change(
                path, status, None if binary else int(added), None if binary else int(deleted), mode,
            ))
        return changes

    def branch(self) -> str | None:
        return self.git("symbolic-ref", "-q", "--short", "HEAD", check=False) or None

    def is_clean(self, path: Path, tracked_only: bool = False) -> bool:
        args = ["status", "--porcelain"] + (["--untracked-files=no"] if tracked_only else [])
        return self.git(*args, cwd=path) == ""

    def add_worktree(self, path: Path, branch: str, start: str) -> None:
        self.git("worktree", "add", "-q", "-b", branch, str(path), start)

    def remove_worktree(self, path: Path) -> None:
        self.git("worktree", "remove", "--force", str(path), check=False)
        self.git("worktree", "prune")

    def delete_branch(self, branch: str) -> None:
        self.git("branch", "-q", "-D", branch, check=False)

    @contextmanager
    def scratch(self, ref: str) -> Iterator[Path]:
        """A throwaway detached worktree at ref."""
        path = self.root / WORKTREES / f"scratch-{uuid.uuid4().hex[:8]}"
        self.git("worktree", "add", "-q", "--detach", str(path), ref)
        try:
            yield path
        finally:
            self.remove_worktree(path)

    def advance(self, branch: str, new: str, old: str) -> None:
        """Move branch from old to new, the checkout too when it is on that branch."""
        if self.branch() == branch:
            self.git("merge", "-q", "--ff-only", new)
            return
        self.git("update-ref", f"refs/heads/{branch}", new, old)
