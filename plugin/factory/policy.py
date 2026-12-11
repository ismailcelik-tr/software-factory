"""Which changes may merge on their own. Pure: no git, no files, no network."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from factory.config import ALWAYS_ASK, Config

MODE_SYMLINK = "120000"
MODE_SUBMODULE = "160000"
DELETED = "D"

DOC_GLOBS = ["**/*.md", "**/*.rst"]


@dataclass(frozen=True)
class Change:
    path: str
    status: str
    added: int | None  # None: binary
    deleted: int | None
    mode: str = "100644"

    @property
    def lines(self) -> int:
        return (self.added or 0) + (self.deleted or 0)


@lru_cache(maxsize=None)
def _regex(glob: str) -> re.Pattern:
    out = ""
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        else:
            out += {"*": "[^/]*", "?": "[^/]"}.get(glob[i], re.escape(glob[i]))
            i += 1
    return re.compile(out, re.IGNORECASE | re.DOTALL)


def matches(path: str, globs: list[str]) -> bool:
    return any(_regex(glob).fullmatch(path) for glob in globs)


def is_test(path: str, config: Config) -> bool:
    return matches(path, config.test_globs)


def test_files(changes: list[Change], config: Config) -> list[str]:
    return [c.path for c in changes if c.status != DELETED and is_test(c.path, config)]


def docs_only(changes: list[Change]) -> bool:
    return bool(changes) and all(matches(c.path, DOC_GLOBS) for c in changes)


def test_edits(changes: list[Change], config: Config) -> list[str]:
    """Test files the change edits or removes lines from: new tests may only be added."""
    return [c.path for c in changes if is_test(c.path, config) and (c.deleted or c.status == DELETED)]


def risks(changes: list[Change], config: Config) -> list[str]:
    """Why a person should look first. Empty: it may merge on its own."""
    found = []
    for change in changes:
        if change.mode in (MODE_SYMLINK, MODE_SUBMODULE):
            found.append(f"{change.path}: symlink or submodule")
        elif change.added is None:
            found.append(f"{change.path}: binary file")
        elif matches(change.path, ALWAYS_ASK + config.ask_globs):
            found.append(f"{change.path}: protected path")

    total = sum(c.lines for c in changes)
    if total > config.max_lines:
        found.append(f"{total} changed lines, over the limit of {config.max_lines}")
    return found
