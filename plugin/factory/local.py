"""Local mode: issues come from a JSON file, merges land on the local base branch."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from factory.board import now
from factory.config import Config
from factory.git import Repo


def digest(issue: dict) -> str:
    text = json.dumps([issue.get("title", ""), issue.get("body", "")], ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LocalHost:
    def __init__(self, repo: Repo, config: Config):
        self.repo = repo
        self.config = config

    @property
    def base_ref(self) -> str:
        return f"refs/heads/{self.config.base}"

    def refresh(self) -> None:
        pass

    def issues(self) -> list[dict]:
        path = self.repo.root / self.config.issues_file
        if not path.exists():
            return []
        return [i for i in json.loads(path.read_text(encoding="utf-8")) if i.get("state", "open") == "open"]

    def issue(self, n: int) -> dict | None:
        return next((i for i in self.issues() if i.get("number") == n), None)

    def approve(self, n: int, issue: dict) -> dict:
        return {"by": "you", "at": now(), "hash": digest(issue)}

    def unapproved(self, n: int, card: dict) -> str | None:
        approval = card.get("approval")
        if not approval:
            return f"#{n} is not approved"
        issue = self.issue(n)
        if issue is None:
            return f"#{n} is no longer open"
        if digest(issue) != approval.get("hash"):
            return f"#{n} changed after it was approved: approve it again"
        return None

    def blocked(self) -> str | None:
        if self.repo.branch() == self.config.base and not self.repo.is_clean(self.repo.root, tracked_only=True):
            return f"your checkout of {self.config.base} has uncommitted changes: commit or stash them first"
        return None

    def publish(self, n: int, card: dict, head: str, record: str) -> None:
        pass

    def merge(self, n: int, card: dict, tree: Path, message: str, head: str) -> str:
        old = self.repo.sha(self.base_ref)
        self.repo.git("commit", "-q", "-m", message, cwd=tree)
        new = self.repo.git("rev-parse", "HEAD", cwd=tree)
        self.repo.advance(self.config.base, new, old)
        return new

    def revert(self, sha: str, message: str) -> str:
        old = self.repo.sha(self.base_ref)
        with self.repo.scratch(old) as tree:
            self.repo.git("revert", "--no-edit", "--no-commit", sha, cwd=tree)
            self.repo.git("commit", "-q", "-m", message, cwd=tree)
            new = self.repo.git("rev-parse", "HEAD", cwd=tree)
        self.repo.advance(self.config.base, new, old)
        return new
