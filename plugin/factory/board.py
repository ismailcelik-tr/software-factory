"""The board: every issue the factory knows, kept in .factory/board.json."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BOARD_PATH = ".factory/board.json"

INBOX = "inbox"
WAITING = "waiting"
APPROVED = "approved"
PROVING = "proving"
BUILDING = "building"
REVIEW = "review"
NEEDS_YOU = "needs_you"
MERGED = "merged"
CLOSED = "closed"
LANES = (INBOX, WAITING, APPROVED, PROVING, BUILDING, REVIEW, NEEDS_YOU, MERGED, CLOSED)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Board:
    def __init__(self, path: Path, data: dict):
        self.path = path
        self.data = data

    @classmethod
    def load(cls, root: Path) -> "Board":
        path = root / BOARD_PATH
        data = {"version": 1, "halted": None, "cards": {}}
        if path.exists():
            data.update(json.loads(path.read_text(encoding="utf-8")))
        return cls(path, data)

    def save(self) -> None:
        self.data["updated"] = now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".board-")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(self.data, out, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    @property
    def halted(self) -> str | None:
        return self.data.get("halted")

    @halted.setter
    def halted(self, reason: str | None) -> None:
        self.data["halted"] = reason

    def has(self, n: int) -> bool:
        return str(n) in self.data["cards"]

    def card(self, n: int) -> dict:
        return self.data["cards"][str(n)]

    def cards(self) -> list[dict]:
        return sorted(self.data["cards"].values(), key=lambda c: c["n"])

    def add(self, n: int, title: str) -> dict:
        card = {"n": n, "title": title, "lane": INBOX, "updated": now()}
        self.data["cards"][str(n)] = card
        return card

    def move(self, n: int, lane: str, note: str | None = None, **fields) -> dict:
        card = self.card(n)
        card.update(fields, lane=lane, updated=now())
        if note is not None:
            card["note"] = note
        return card
