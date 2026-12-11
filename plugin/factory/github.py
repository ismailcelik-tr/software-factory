"""PR mode: issues and merges go through GitHub, by the gh CLI."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from factory.board import BUILDING, now
from factory.config import Config
from factory.gate import Refused
from factory.git import Repo
from factory.shell import CommandError, run

REMOTE = "origin"
WRITE_PERMISSIONS = ("admin", "maintain", "write")
CI_POLL_SECONDS = 15
CI_APPEAR_SECONDS = 60
ISSUE_LIMIT = "500"
LABEL_COLOR = "5319e7"
FAILED_BUCKETS = ("fail", "cancel")


def approval_problem(
    timeline: list[dict], label: str, labels: list[str],
    can_write: Callable[[str], bool], edited_at: str | None,
) -> str | None:
    """Why this issue does not count as approved, or None when it does."""
    if label not in labels:
        return f"not approved: someone with write access adds the {label!r} label"
    marks = [e for e in timeline if e.get("event") == "labeled" and e.get("label", {}).get("name") == label]
    if not marks:
        return f"not approved: no {label!r} label event found"

    mark = marks[-1]
    actor = mark.get("actor") or {}
    login = actor.get("login", "?")
    if actor.get("type") == "Bot":
        return f"the {label!r} label was added by a bot ({login}), not a person"
    if not can_write(login):
        return f"the {label!r} label was added by {login}, who cannot write to this repository"

    at = mark.get("created_at", "")
    if edited_at and edited_at > at:
        return "the issue changed after it was approved: remove and add the label again"
    if any(e.get("event") == "renamed" and e.get("created_at", "") > at for e in timeline):
        return "the issue title changed after it was approved: remove and add the label again"
    return None


def checks_state(checks: list[dict]) -> str:
    buckets = [c.get("bucket") for c in checks]
    if not buckets:
        return "none"
    if any(b in FAILED_BUCKETS for b in buckets):
        return "fail"
    if "pending" in buckets:
        return "pending"
    return "pass"


class GitHubHost:
    def __init__(self, repo: Repo, config: Config):
        self.repo = repo
        self.config = config
        self._slug = None
        self._writers = {}

    @property
    def base_ref(self) -> str:
        return f"refs/remotes/{REMOTE}/{self.config.base}"

    def gh(self, *args: str, check: bool = True) -> str:
        return run(["gh", *args], self.repo.root, check=check).strip()

    def gh_json(self, *args: str):
        text = self.gh(*args)
        return json.loads(text) if text else None

    @property
    def slug(self) -> str:
        if self._slug is None:
            self._slug = self.gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner")
        return self._slug

    def refresh(self) -> None:
        self.repo.git("fetch", "-q", REMOTE, self.config.base)

    # --- issues -----------------------------------------------------------

    def issues(self) -> list[dict]:
        return self.gh_json(
            "issue", "list", "--state", "open", "--limit", ISSUE_LIMIT,
            "--json", "number,title,body,labels,author",
        ) or []

    def issue(self, n: int) -> dict | None:
        try:
            return self.gh_json("issue", "view", str(n), "--json", "number,title,body,labels,author,state")
        except CommandError:
            return None

    def approve(self, n: int, issue: dict) -> dict:
        self.gh("label", "create", self.config.label, "--color", LABEL_COLOR, "--description",
                "Approved for the software factory", check=False)
        self.gh("issue", "edit", str(n), "--add-label", self.config.label)
        return {"by": "you, by label", "at": now()}

    def unapproved(self, n: int, card: dict) -> str | None:
        issue = self.issue(n)
        if issue is None or issue.get("state", "OPEN").upper() != "OPEN":
            return f"#{n} is no longer open"
        labels = [label.get("name") for label in issue.get("labels", [])]
        timeline = self.gh_json("api", "--paginate", "--slurp", f"repos/{self.slug}/issues/{n}/timeline") or []
        if timeline and isinstance(timeline[0], list):
            timeline = [event for page in timeline for event in page]
        owner, name = self.slug.split("/", 1)
        edited = self.gh(
            "api", "graphql", "-F", f"owner={owner}", "-F", f"name={name}", "-F", f"n={n}",
            "-f", "query=query($owner:String!,$name:String!,$n:Int!){repository(owner:$owner,name:$name)"
                  "{issue(number:$n){lastEditedAt}}}",
            "--jq", ".data.repository.issue.lastEditedAt // empty",
        ) or None
        return approval_problem(timeline, self.config.label, labels, self._can_write, edited)

    def _can_write(self, login: str) -> bool:
        if login not in self._writers:
            permission = self.gh("api", f"repos/{self.slug}/collaborators/{login}/permission",
                                 "--jq", ".permission", check=False)
            self._writers[login] = permission in WRITE_PERMISSIONS
        return self._writers[login]

    def blocked(self) -> str | None:
        return None

    # --- pull requests ----------------------------------------------------

    def _push(self, card: dict) -> None:
        branch = card["branch"]
        self.repo.git("push", "-q", "--force-with-lease", REMOTE, f"{branch}:refs/heads/{branch}")

    def _pull_request(self, card: dict, title: str, body: str) -> str:
        found = self.gh_json("pr", "list", "--head", card["branch"], "--state", "open", "--json", "number,url") or []
        if found:
            number = str(found[0]["number"])
            self.gh("pr", "edit", number, "--body", body)
            return number
        url = self.gh("pr", "create", "--base", self.config.base, "--head", card["branch"],
                      "--title", title, "--body", body)
        return url.rstrip("/").rsplit("/", 1)[-1]

    def publish(self, n: int, card: dict, head: str, record: str) -> None:
        self._push(card)
        card["pr"] = self._pull_request(card, f"{card['title'][:100]} (#{n})", f"Closes #{n}\n\n{record}")
        self._wait_for_ci(card["pr"])

    def hand_over(self, n: int, card: dict, reason: str) -> str:
        """Put work that needs a person where people look: an open PR."""
        self._push(card)
        body = f"Closes #{n}\n\nThe software factory stopped before merging. A person should look first:\n\n{reason}"
        card["pr"] = self._pull_request(card, f"{card['title'][:100]} (#{n})", body)
        return f"https://github.com/{self.slug}/pull/{card['pr']}"

    def _wait_for_ci(self, number: str) -> None:
        workflows = self.repo.show(self.base_ref, ".github") is not None
        started = time.monotonic()
        while True:
            text = self.gh("pr", "checks", number, "--json", "name,bucket", check=False)
            checks = json.loads(text) if text.startswith("[") else []
            state = checks_state(checks)
            waited = time.monotonic() - started
            if state == "pass" or (state == "none" and (not workflows or waited > CI_APPEAR_SECONDS)):
                return
            if state == "fail":
                failed = ", ".join(c.get("name", "?") for c in checks if c.get("bucket") in FAILED_BUCKETS)
                raise Refused(f"CI failed on PR #{number}: {failed}", BUILDING)
            if waited > self.config.ci_timeout:
                raise Refused(f"CI on PR #{number} did not finish in {self.config.ci_timeout}s")
            time.sleep(CI_POLL_SECONDS)

    def merge(self, n: int, card: dict, tree: Path, message: str, head: str) -> str:
        tested = self.repo.sha(self.base_ref)
        self.refresh()
        if self.repo.sha(self.base_ref) != tested:
            raise Refused(f"{self.config.base} moved while checking: run the merge again")
        subject, _, body = message.partition("\n\n")
        self.gh("pr", "merge", card["pr"], "--squash", "--match-head-commit", head,
                "--subject", subject, "--body", body)
        return self.gh("pr", "view", card["pr"], "--json", "mergeCommit", "--jq", ".mergeCommit.oid") or tested

    def revert(self, sha: str, message: str) -> str:
        self.refresh()
        branch = f"factory/revert-{sha[:7]}"
        with self.repo.scratch(self.base_ref) as tree:
            self.repo.git("revert", "--no-edit", "--no-commit", sha, cwd=tree)
            self.repo.git("commit", "-q", "-m", message, cwd=tree)
            self.repo.git("push", "-q", REMOTE, f"HEAD:refs/heads/{branch}", cwd=tree)
        subject, _, body = message.partition("\n\n")
        url = self.gh("pr", "create", "--base", self.config.base, "--head", branch, "--title", subject, "--body", body)
        number = url.rstrip("/").rsplit("/", 1)[-1]
        self.gh("pr", "merge", number, "--squash")
        self.refresh()
        return self.repo.sha(self.base_ref)
