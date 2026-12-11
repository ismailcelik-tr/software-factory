import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.support import FIX, Project

CLI = Path(__file__).resolve().parent.parent / "plugin" / "bin" / "cc-factory"


class CliCase(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.addCleanup(self.project.close)

    def cli(self, *args, stdin="", cwd=None):
        done = subprocess.run(
            [sys.executable, str(CLI), *args], cwd=str(cwd or self.project.root), input=stdin,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return done.returncode, done.stdout, done.stderr


class TestCli(CliCase):
    def test_issues_are_json(self):
        code, out, _ = self.cli("issues")
        self.assertEqual(code, 0)
        self.assertEqual([i["number"] for i in json.loads(out)], [1, 2])
        self.assertEqual(json.loads(self.cli("issues")[1]), [])

    def test_triage_then_status(self):
        self.cli("issues")
        cards = [{"n": 1, "kind": "bug", "verdict": "build", "reason": "real"},
                 {"n": 2, "kind": "question", "verdict": "answer", "reply": "Use list."}]
        code, out, err = self.cli("triage", stdin=json.dumps(cards))
        self.assertEqual(code, 0, err)
        out = self.cli("status")[1]
        self.assertIn("waiting 1", out)
        self.assertIn("closed 1", out)

    def test_bad_triage_is_a_usage_error(self):
        self.cli("issues")
        code, _, err = self.cli("triage", stdin=json.dumps([{"n": 1, "kind": "bug", "verdict": "ship it"}]))
        self.assertEqual(code, 2)
        self.assertIn("verdict", err)

    def test_whole_flow_from_the_command_line(self):
        self.assertEqual(self.cli("approve", "1")[0], 0)
        card = json.loads(self.cli("next")[1])
        self.assertEqual(card["n"], 1)
        self.assertEqual(card["body"], "add(2, 3) gives -1")

        code, out, err = self.cli("start", "1")
        self.assertEqual(code, 0, err)
        tree = Path(json.loads(out)["worktree"])
        self.project.write(FIX, cwd=tree)
        self.project.commit("fix", cwd=tree)

        code, out, err = self.cli("built", "1", "--reply", "first try", cwd=tree)
        self.assertEqual(code, 0, out + err)
        for lens in ("correctness", "shape", "security"):
            code, out, err = self.cli("verdict", "1", lens, "GREEN", "--notes", "-", stdin="looks right", cwd=tree)
            self.assertEqual(code, 0, err)

        code, out, err = self.cli("merge", "1")
        self.assertEqual(code, 0, out + err)
        self.assertIn("merged #1", out)
        self.assertIn("first try", self.project.git("log", "-1", "--format=%b"))

    def test_refusal_exits_one(self):
        self.cli("approve", "1")
        self.cli("start", "1")
        code, out, _ = self.cli("merge", "1")
        self.assertEqual(code, 1)
        self.assertIn("not ready", out)

    def test_show(self):
        self.cli("approve", "1")
        card = json.loads(self.cli("show", "1")[1])
        self.assertEqual((card["lane"], card["body"]), ("approved", "add(2, 3) gives -1"))

    def test_outside_a_factory(self):
        code, _, err = self.cli("status", cwd=self.project.root.parent)
        self.assertEqual(code, 2)
        self.assertIn("git", err)


class TestSetupCommands(CliCase):
    def test_init_writes_config_and_ignores_the_rest(self):
        self.project.git("rm", "-q", "-r", ".factory")
        self.project.commit("no factory")
        code, out, err = self.cli("init", "--test", "make test", "--mode", "local")
        self.assertEqual(code, 0, err)
        config = json.loads((self.project.root / ".factory/config.json").read_text())
        self.assertEqual((config["test"], config["mode"]), ("make test", "local"))
        self.assertIn("!config.json", (self.project.root / ".factory/.gitignore").read_text())
        self.assertEqual(self.cli("init", "--test", "x")[0], 2)

    def test_uncommitted_config_is_not_used(self):
        self.project.write({".factory/config.json": json.dumps({"mode": "local", "test": "true"})})
        code, out, err = self.cli("doctor")
        self.assertIn("unittest", out + err)

    def test_allow_merge_adds_one_rule_and_keeps_the_rest(self):
        settings = self.project.root / ".claude/settings.local.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"permissions": {"allow": ["Bash(ls *)"]}, "model": "opus"}))
        self.assertEqual(self.cli("allow-merge")[0], 0)
        self.assertEqual(self.cli("allow-merge")[0], 0)
        data = json.loads(settings.read_text())
        self.assertEqual(data["permissions"]["allow"], ["Bash(ls *)", "Bash(cc-factory merge *)"])
        self.assertEqual(data["model"], "opus")
        self.assertEqual(self.project.git("check-ignore", ".claude/settings.local.json"), ".claude/settings.local.json")
