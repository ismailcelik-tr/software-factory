"""What the factory does with one issue, step by step. The CLI calls nothing else."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from factory.board import (
    APPROVED, BUILDING, CLOSED, INBOX, LANES, MERGED, NEEDS_YOU, PROVING, REVIEW, WAITING, Board, now,
)
from factory.config import CONFIG_PATH, MODE_LOCAL, ConfigError, parse
from factory.gate import Evidence, Gate, Refused
from factory.git import WORKTREES, Repo
from factory.local import LocalHost
from factory.shell import CommandError, run_script

GREEN = "GREEN"
CHANGES = "CHANGES"
KINDS = ("bug", "feature", "docs", "question")
# verdict -> lane
VERDICTS = {
    "build": WAITING,
    "needs_you": NEEDS_YOU,
    "needs_info": NEEDS_YOU,
    "duplicate": CLOSED,
    "answer": CLOSED,
    "reject": CLOSED,
}
REPRODUCED = "reproduced"
CANT_REPRODUCE = "cant_reproduce"
OPEN_LANES = (INBOX, WAITING, NEEDS_YOU, CLOSED)
TRIAGE_FIELDS = ("kind", "verdict", "reason", "dup_of", "reply", "frame", "accept", "lean")
TITLE_LIMIT = 100


class FlowError(RuntimeError):
    pass


@dataclass
class Outcome:
    ok: bool
    message: str


class Factory:
    def __init__(self, repo: Repo, config, host, board: Board):
        self.repo = repo
        self.config = config
        self.host = host
        self.board = board
        self.gate = Gate(repo, config, board, host.base_ref)

    @classmethod
    def open(cls, cwd: Path | None = None) -> "Factory":
        try:
            repo = Repo.find(Path(cwd or Path.cwd()))
        except CommandError as error:
            raise FlowError(str(error)) from error
        working = repo.root / CONFIG_PATH
        if not working.exists():
            raise FlowError("this project has no factory yet: run /factory:setup")

        try:
            draft = parse(working.read_text(encoding="utf-8"))
            local = draft.mode == MODE_LOCAL
            base_ref = f"refs/heads/{draft.base}" if local else f"refs/remotes/origin/{draft.base}"
            # The rules that count are the committed ones, never the working copy or a branch.
            committed = repo.show(base_ref, CONFIG_PATH)
            if committed is None:
                raise FlowError(f"commit {CONFIG_PATH} to {draft.base} first" + ("" if local else " and push it"))
            config = parse(committed)
        except ConfigError as error:
            raise FlowError(str(error)) from error

        if config.mode == MODE_LOCAL:
            host = LocalHost(repo, config)
        else:
            from factory.github import GitHubHost

            host = GitHubHost(repo, config)
        return cls(repo, config, host, Board.load(repo.root))

    # --- intake -----------------------------------------------------------

    def issues(self) -> list[dict]:
        """Open issues the board has not seen, as data for triage."""
        fresh = []
        for issue in self.host.issues():
            n = issue["number"]
            if self.board.has(n) and self.board.card(n)["title"] == issue["title"]:
                continue
            if not self.board.has(n):
                self.board.add(n, issue["title"])
            fresh.append({k: issue.get(k) for k in ("number", "title", "body", "labels", "author")})
        self.board.save()
        return fresh

    def triage(self, cards: list[dict]) -> int:
        done = 0
        for data in cards:
            n = data.get("n")
            if not isinstance(n, int) or not self.board.has(n):
                raise FlowError(f"unknown issue in triage: {n!r}")
            if data.get("kind") not in KINDS or data.get("verdict") not in VERDICTS:
                raise FlowError(f"#{n}: kind must be one of {KINDS} and verdict one of {tuple(VERDICTS)}")
            if self.board.card(n)["lane"] not in OPEN_LANES:
                continue
            fields = {k: data[k] for k in TRIAGE_FIELDS if k in data}
            self.board.move(n, VERDICTS[data["verdict"]], **fields)
            done += 1
        self.board.save()
        return done

    def approve(self, numbers: list[int]) -> list[int]:
        """A person's yes. Only people run this: the guard hook refuses it to Claude."""
        for n in numbers:
            issue = self.host.issue(n)
            if issue is None:
                raise FlowError(f"#{n} is not an open issue")
            if not self.board.has(n):
                self.board.add(n, issue["title"])
            card = self.board.card(n)
            if card["lane"] not in OPEN_LANES + (APPROVED,):
                raise FlowError(f"#{n} is already in {card['lane']}")
            approval = self.host.approve(n, issue)
            if card["lane"] == NEEDS_YOU and card.get("worktree") and Path(card["worktree"]).exists():
                # A person looked and sends the work back: keep the branch, start the rounds again.
                self.board.move(n, BUILDING, approval=approval, title=issue["title"], rounds=[], reviews={},
                                resumed=True, note="sent back by a person")
                continue
            self.board.move(n, APPROVED, approval=approval, title=issue["title"])
        self.board.save()
        return numbers

    def next(self) -> dict | None:
        if self.board.halted:
            return None
        self.host.refresh()
        for card in self.board.cards():
            waiting = card["lane"] == APPROVED or (card["lane"] == BUILDING and card.get("resumed"))
            if waiting and not self.host.unapproved(card["n"], card):
                return {**card, "body": (self.host.issue(card["n"]) or {}).get("body", "")}
        return None

    # --- work -------------------------------------------------------------

    def start(self, n: int) -> dict:
        card = self.card(n)
        if card["lane"] != APPROVED:
            raise FlowError(f"#{n} is not approved")
        if self.board.halted:
            raise FlowError(f"the line is stopped: {self.board.halted}")

        self.host.refresh()
        branch = f"factory/{n}"
        tree = self.repo.root / WORKTREES / str(n)
        self._drop(tree, branch)
        self.repo.add_worktree(tree, branch, self.repo.sha(self.host.base_ref))
        if self.config.setup:
            log = self.repo.root / ".factory/log" / f"{n}-start.setup.log"
            result = run_script(self.config.setup, tree, log, self.config.test_timeout)
            if not result.ok:
                self._drop(tree, branch)
                raise FlowError(f"setup failed:\n{result.tail}")

        lane = PROVING if card.get("kind") == "bug" else BUILDING
        card = self.board.move(n, lane, branch=branch, worktree=str(tree), rounds=[], reviews={}, note="")
        self.board.save()
        return card

    def proof(self, n: int, data: dict) -> dict:
        card = self.card(n)
        if card["lane"] != PROVING:
            raise FlowError(f"#{n} is not being reproduced")
        repro = {k: str(data.get(k, "")) for k in ("cmd", "out", "cause")}
        if data.get("result") == REPRODUCED:
            card = self.board.move(n, BUILDING, repro=repro, note="reproduced")
        elif data.get("result") == CANT_REPRODUCE:
            card = self.board.move(n, NEEDS_YOU, repro=repro, note="could not reproduce: " + repro["out"][:300])
        else:
            raise FlowError(f"result must be {REPRODUCED} or {CANT_REPRODUCE}")
        self.board.save()
        return card

    def built(self, n: int, reply: str = "") -> Outcome:
        """The builder is done with a round: run the cheap checks before any reviewer."""
        card = self.card(n)
        if card["lane"] not in (BUILDING, REVIEW):
            raise FlowError(f"#{n} is not being built")
        tree = Path(card["worktree"])
        if not self.repo.is_clean(tree):
            raise FlowError(f"commit or remove the changes in {tree} first")

        card.pop("resumed", None)
        rounds = card.setdefault("rounds", [])
        rounds.append({"n": len(rounds) + 1, "head": self.repo.sha(card["branch"]), "reply": reply.strip(), "at": now()})
        if len(rounds) > self.config.max_rounds:
            return self._refuse(n, Refused(f"still not done after {self.config.max_rounds} rounds", NEEDS_YOU))
        if self.board.halted:
            return self._refuse(n, Refused(f"the line is stopped: {self.board.halted}"))

        try:
            if self.host.unapproved(n, card):
                raise Refused(self.host.unapproved(n, card), NEEDS_YOU)
            with self._handing_over(n, card), self.gate.verified(n, card["branch"]):
                pass
        except Refused as error:
            return self._refuse(n, error)

        rounds[-1]["fast"] = True
        self.board.move(n, REVIEW, note="waiting for review: " + ", ".join(self.config.reviewers))
        self.board.save()
        return Outcome(True, f"#{n} passed the fast gate; review it with: {', '.join(self.config.reviewers)}")

    def verdict(self, n: int, lens: str, verdict: str, notes: str = "") -> dict:
        card = self.card(n)
        if lens not in self.config.reviewers:
            raise FlowError(f"unknown reviewer {lens!r}: this project uses {', '.join(self.config.reviewers)}")
        if verdict not in (GREEN, CHANGES):
            raise FlowError(f"verdict must be {GREEN} or {CHANGES}")

        head = self.repo.sha(card.get("branch", ""))
        last = (card.get("rounds") or [{}])[-1]
        if card["lane"] not in (REVIEW, BUILDING) or not last.get("fast") or last.get("head") != head:
            raise FlowError(f"#{n} has no change waiting for review")
        if not self.repo.is_clean(Path(card["worktree"])):
            raise FlowError("the worktree has uncommitted changes: a reviewer never edits")

        card.setdefault("reviews", {})[lens] = {"sha": head, "verdict": verdict, "notes": notes.strip(), "at": now()}
        if verdict == CHANGES:
            stuck = len(card["rounds"]) >= self.config.max_rounds
            self.board.move(n, NEEDS_YOU if stuck else BUILDING, note=f"{lens} asked for changes")
        elif card["lane"] == REVIEW:
            waiting = [name for name in self.config.reviewers if card["reviews"].get(name, {}).get("sha") != head]
            card["note"] = "waiting for review: " + ", ".join(waiting) if waiting else "every reviewer said GREEN: ready to merge"
        self.board.save()
        return card

    def merge(self, n: int) -> Outcome:
        card = self.card(n)
        if self.board.halted:
            return Outcome(False, f"the line is stopped: {self.board.halted}. A person runs /factory:resume.")
        if card["lane"] != REVIEW:
            return Outcome(False, f"#{n} is not ready to merge: it is in {card['lane']}")

        try:
            reason = self.host.unapproved(n, card)
            if reason:
                raise Refused(reason, NEEDS_YOU)
            head = self.repo.sha(card["branch"])
            reviews = card.get("reviews", {})
            missing = [
                lens for lens in self.config.reviewers
                if reviews.get(lens, {}).get("sha") != head or reviews[lens]["verdict"] != GREEN
            ]
            if missing:
                raise Refused(f"waiting for review from {', '.join(missing)} on {head[:7]}")
            reason = self.host.blocked()
            if reason:
                raise Refused(reason)

            self.host.refresh()
            with self._handing_over(n, card), self.gate.verified(n, card["branch"]) as (tree, evidence):
                record = self.record(card, evidence)
                self.host.publish(n, card, head, record)
                sha = self.host.merge(n, card, tree, f"{self._title(card)} (#{n})\n\n{record}", head)
        except Refused as error:
            return self._refuse(n, error)
        except CommandError as error:
            return self._refuse(n, Refused(f"merge failed: {error}", NEEDS_YOU))
        return self._after(n, card, sha)

    def park(self, n: int, reason: str) -> dict:
        card = self.board.move(n, NEEDS_YOU, note=reason)
        self.board.save()
        return card

    def resume(self) -> None:
        self.board.halted = None
        self.board.save()

    # --- reading ----------------------------------------------------------

    def record(self, card: dict, evidence: Evidence) -> str:
        """What the factory answers for: who said yes, what proved it, who reviewed what."""
        approval = card.get("approval", {})
        lines = [
            "Factory record",
            f"- Approved by {approval.get('by', '?')} at {approval.get('at', '?')}",
            f"- Proof: {evidence.proof}",
            f"- Tests: pass on the change merged into {self.config.base} {evidence.base[:7]}",
        ]
        for lens in self.config.reviewers:
            review = card["reviews"][lens]
            lines.append(f"- {lens}: {review['verdict']} on {review['sha'][:7]}")
            lines += [f"    {line}" for line in review["notes"].splitlines() if line.strip()]
        for round_ in card.get("rounds", []):
            if round_.get("reply"):
                lines.append(f"- Round {round_['n']} reply:")
                lines += [f"    {line}" for line in round_["reply"].splitlines() if line.strip()]
        return "\n".join(lines)

    def status(self) -> str:
        counts = {lane: 0 for lane in LANES}
        for card in self.board.cards():
            counts[card["lane"]] += 1
        lines = []
        if self.board.halted:
            lines.append(f"STOPPED: {self.board.halted}")
        lines.append("  ".join(f"{lane} {count}" for lane, count in counts.items() if count))
        for card in self.board.cards():
            if card["lane"] in (INBOX, CLOSED, MERGED):
                continue
            note = f"  ({card['note']})" if card.get("note") else ""
            lines.append(f"#{card['n']:<5} {card['lane']:<10} {card['title'][:60]}{note}")
        return "\n".join(lines)

    # --- inside -----------------------------------------------------------

    def card(self, n: int) -> dict:
        if not self.board.has(n):
            raise FlowError(f"#{n} is not on the board")
        return self.board.card(n)

    def _title(self, card: dict) -> str:
        lines = card["title"].splitlines() or [""]
        return lines[0].strip()[:TITLE_LIMIT]

    def _refuse(self, n: int, error: Refused) -> Outcome:
        if error.lane:
            self.board.move(n, error.lane, note=str(error).splitlines()[0])
        self.board.save()
        return Outcome(False, str(error))

    @contextmanager
    def _handing_over(self, n: int, card: dict) -> Iterator[None]:
        try:
            yield
        except Refused as error:
            hand_over = getattr(self.host, "hand_over", None)
            if error.lane == NEEDS_YOU and hand_over:
                try:
                    url = hand_over(n, card, str(error))
                    raise Refused(f"{error}\nOpen for you: {url}", NEEDS_YOU) from error
                except CommandError:
                    pass
            raise

    def _drop(self, tree: Path, branch: str) -> None:
        if tree.exists():
            self.repo.remove_worktree(tree)
        self.repo.delete_branch(branch)

    def _after(self, n: int, card: dict, sha: str) -> Outcome:
        """Keep checking: test base again after the merge; red means revert and stop the line."""
        self.host.refresh()
        base = self.repo.sha(self.host.base_ref)
        with self.repo.scratch(base) as tree:
            result = self.gate.run(n, tree, "after")

        if result.ok:
            self.board.data["base_ok"] = {"sha": base, "test": self.config.test}
            self._drop(Path(card["worktree"]), card["branch"])
            self.board.move(n, MERGED, merged=sha, note="")
            self.board.save()
            return Outcome(True, f"merged #{n} as {sha[:7]}")

        try:
            revert = self.host.revert(sha, f"Revert \"{self._title(card)} (#{n})\"\n\n{self.config.base} went red after the merge.")
            done = f"reverted as {revert[:7]}"
        except CommandError as error:
            done = f"the revert failed too: {error}"
        self.board.halted = f"{self.config.base} went red after #{n} merged; {done}"
        self.board.move(n, NEEDS_YOU, note=self.board.halted)
        self.board.save()
        return Outcome(False, f"{self.board.halted}. The line is stopped.\n{result.tail}")
