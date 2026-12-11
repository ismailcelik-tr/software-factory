"""The checks a change passes before it may merge. Deterministic: no model decides here."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from factory.board import BUILDING, NEEDS_YOU, Board
from factory.config import Config
from factory.git import Repo
from factory.policy import Change, docs_only, risks, test_edits, test_files
from factory.shell import CommandError, Result, run_script

LOGS = ".factory/log"


class Refused(Exception):
    """A check failed. lane: where the card goes, None to leave it."""

    def __init__(self, message: str, lane: str | None = None):
        super().__init__(message)
        self.lane = lane


@dataclass
class Evidence:
    base: str
    head: str
    changes: list[Change]
    proof: str


class Gate:
    def __init__(self, repo: Repo, config: Config, board: Board, base_ref: str):
        self.repo = repo
        self.config = config
        self.board = board
        self.base_ref = base_ref

    def run(self, n: int, tree: Path, step: str) -> Result:
        """Set up and test the tree. A failing setup is never read as a failing test."""
        log = self.repo.root / LOGS / f"{n}-{step}.log"
        if self.config.setup:
            setup = run_script(self.config.setup, tree, log.with_suffix(".setup.log"), self.config.test_timeout)
            if not setup.ok:
                raise Refused(f"setup failed ({step}):\n{setup.tail}", NEEDS_YOU)
        return run_script(self.config.test, tree, log, self.config.test_timeout)

    @contextmanager
    def verified(self, n: int, branch: str) -> Iterator[tuple[Path, Evidence]]:
        """Every check, cheapest first. Yields a tree holding the change squashed onto base."""
        base = self.repo.sha(self.base_ref)
        head = self.repo.sha(branch)
        changes = self.repo.changes(base, head)
        if not changes:
            raise Refused("the branch changes nothing", BUILDING)

        found = risks(changes, self.config)
        if found:
            raise Refused("a person should look first:\n- " + "\n- ".join(found), NEEDS_YOU)

        edited = test_edits(changes, self.config)
        if edited:
            raise Refused(
                f"the change edits existing tests ({', '.join(edited)}): put them back and add new tests instead. "
                f"If the issue itself changes what an existing test expects, run: cc-factory park {n} \"<why>\"",
                BUILDING,
            )

        self._base_green(n, base)
        proof = self._proof(n, base, head, changes)

        with self.repo.scratch(base) as tree:
            try:
                self.repo.git("merge", "-q", "--squash", "--no-commit", head, cwd=tree)
            except CommandError:
                raise Refused(f"conflict with {self.config.base}: merge {self.config.base} into the branch and resolve it", BUILDING)

            result = self.run(n, tree, "merged")
            if not result.ok:
                raise Refused(f"tests fail on the change merged into {self.config.base}:\n{result.tail}", BUILDING)
            yield tree, Evidence(base, head, changes, proof)

    def _base_green(self, n: int, base: str) -> None:
        known = {"sha": base, "test": self.config.test}
        if self.board.data.get("base_ok") == known:
            return
        with self.repo.scratch(base) as tree:
            result = self.run(n, tree, "base")
        if not result.ok:
            self.board.halted = f"{self.config.base} is red at {base[:7]}: fix it, then run /factory:resume"
            raise Refused(f"{self.board.halted}\n{result.tail}")
        self.board.data["base_ok"] = known

    def _proof(self, n: int, base: str, head: str, changes: list[Change]) -> str:
        if docs_only(changes):
            return "docs only, no test needed"
        tests = test_files(changes, self.config)
        if not tests:
            raise Refused("no test: add one that fails without the change and passes with it", BUILDING)

        with self.repo.scratch(base) as tree:
            self.repo.git("checkout", head, "--", *tests, cwd=tree)
            result = self.run(n, tree, "proof")
        if result.timed_out:
            raise Refused("the new tests time out on the old code", BUILDING)
        if result.ok:
            raise Refused("the new tests also pass on the old code, so they prove nothing about the change", BUILDING)
        return f"{', '.join(tests)} fail on {self.config.base} {base[:7]} and pass with the change"
