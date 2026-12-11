"""A throwaway git project with one bug: add() subtracts."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from factory.flow import Factory

BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
BROKEN = "def add(a, b):\n    return 'x'\n"
OLD_TEST = (
    "import unittest\n\nfrom calc import add\n\n\n"
    "class TestAdd(unittest.TestCase):\n"
    "    def test_zero(self):\n        self.assertEqual(add(0, 0), 0)\n"
)
NEW_TEST = OLD_TEST + "\n    def test_sum(self):\n        self.assertEqual(add(2, 3), 5)\n"
FIX = {"calc.py": FIXED, "tests/test_calc.py": NEW_TEST}


class Project:
    def __init__(self, **config):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "project"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")

        settings = {"mode": "local", "test": f"{sys.executable} -m unittest discover -s tests", **config}
        issues = [
            {"number": 1, "title": "add() is wrong", "body": "add(2, 3) gives -1", "labels": []},
            {"number": 2, "title": "Other", "body": "", "labels": []},
        ]
        self.write({
            "calc.py": BUGGY,
            "tests/test_calc.py": OLD_TEST,
            "issues.json": json.dumps(issues),
            ".gitignore": "__pycache__/\n",
            ".factory/.gitignore": "*\n!.gitignore\n!config.json\n",
            ".factory/config.json": json.dumps(settings),
        })
        self.commit("start")

    def close(self):
        self._tmp.cleanup()

    def git(self, *args, cwd=None):
        done = subprocess.run(
            ["git", *args], cwd=str(cwd or self.root), check=True, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return done.stdout.strip()

    def write(self, files, cwd=None):
        for name, text in files.items():
            path = Path(cwd or self.root) / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def commit(self, message, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", message, cwd=cwd)

    def factory(self):
        return Factory.open(self.root)

    def read(self, name, ref="main"):
        return self.git("show", f"{ref}:{name}")

    def ready(self, files=None, n=1):
        """Take issue n through the fast gate and every review. Returns the fast gate's outcome."""
        factory = self.factory()
        factory.approve([n])
        outcome = self.build(files or FIX, n)
        if outcome.ok:
            self.review(n)
        return outcome

    def build(self, files, n=1):
        card = self.factory().start(n)
        self.tree = Path(card["worktree"])
        self.write(files, cwd=self.tree)
        self.commit("work", cwd=self.tree)
        return self.factory().built(n, reply="1. fixed")

    def review(self, n=1, verdict="GREEN"):
        factory = self.factory()
        for lens in factory.config.reviewers:
            factory.verdict(n, lens, verdict, f"{lens} ok")
