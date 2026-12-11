import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from factory.board import MERGED, NEEDS_YOU
from factory.github import approval_problem, checks_state
from tests.support import FIX, Project

LABELED = {"event": "labeled", "label": {"name": "factory"}, "actor": {"login": "owner", "type": "User"}, "created_at": "2026-12-01T10:00:00Z"}


def writer(login):
    return login == "owner"


class TestApproval(unittest.TestCase):
    def problem(self, events, edited=None, labels=("factory",)):
        return approval_problem(events, "factory", list(labels), writer, edited)

    def test_label_by_a_writer(self):
        self.assertIsNone(self.problem([LABELED]))

    def test_no_label(self):
        self.assertIn("label", self.problem([], labels=()))

    def test_label_removed(self):
        self.assertIn("label", self.problem([LABELED], labels=()))

    def test_label_by_someone_without_write_access(self):
        event = {**LABELED, "actor": {"login": "stranger", "type": "User"}}
        self.assertIn("stranger", self.problem([event]))

    def test_label_by_a_bot(self):
        event = {**LABELED, "actor": {"login": "owner", "type": "Bot"}}
        self.assertIn("bot", self.problem([event]))

    def test_last_label_counts(self):
        stranger = {**LABELED, "actor": {"login": "stranger", "type": "User"}, "created_at": "2026-12-02T10:00:00Z"}
        self.assertIsNotNone(self.problem([LABELED, stranger]))

    def test_body_edited_after_approval(self):
        self.assertIn("changed", self.problem([LABELED], edited="2026-12-01T10:00:01Z"))
        self.assertIsNone(self.problem([LABELED], edited="2026-12-01T09:59:59Z"))

    def test_title_renamed_after_approval(self):
        renamed = {"event": "renamed", "created_at": "2026-12-01T11:00:00Z", "actor": {"login": "x"}}
        self.assertIn("changed", self.problem([LABELED, renamed]))


class TestChecks(unittest.TestCase):
    def test_states(self):
        self.assertEqual(checks_state([]), "none")
        self.assertEqual(checks_state([{"bucket": "pass"}, {"bucket": "skipping"}]), "pass")
        self.assertEqual(checks_state([{"bucket": "pass"}, {"bucket": "pending"}]), "pending")
        self.assertEqual(checks_state([{"bucket": "pending"}, {"bucket": "fail"}]), "fail")
        self.assertEqual(checks_state([{"bucket": "cancel"}]), "fail")


FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
state = os.environ["FAKE_GH"]
with open(os.path.join(state, "calls.jsonl"), "a") as log:
    log.write(json.dumps(args) + "\n")
scenario = json.load(open(os.path.join(state, "scenario.json")))
key = " ".join(args)
for prefix, answer in scenario.items():
    if key.startswith(prefix):
        print(answer if isinstance(answer, str) else json.dumps(answer))
        sys.exit(0)
print("unexpected: " + key, file=sys.stderr)
sys.exit(1)
'''


class TestPullRequestFlow(unittest.TestCase):
    def setUp(self):
        self.project = Project(mode="pr")
        self.addCleanup(self.project.close)
        root = self.project.root
        origin = root.parent / "origin.git"
        self.project.git("init", "-q", "--bare", str(origin))
        self.project.git("remote", "add", "origin", str(origin))
        self.project.git("push", "-q", "origin", "main")
        self.project.git("fetch", "-q", "origin")

        self.state = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.state))
        gh = self.state / "bin" / "gh"
        gh.parent.mkdir()
        gh.write_text(FAKE_GH.replace("#!/usr/bin/env python3", "#!" + sys.executable))
        gh.chmod(0o755)
        os.environ["FAKE_GH"] = str(self.state)
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{gh.parent}{os.pathsep}{self.old_path}"
        self.addCleanup(self.restore)

        issue = {"number": 1, "title": "add() is wrong", "body": "add(2, 3) gives -1", "labels": [{"name": "factory"}], "author": {"login": "someone"}}
        self.scenario({
            "repo view": "me/project",
            "issue list": [issue],
            "issue view 1": issue,
            "issue edit 1 --add-label factory": "",
            "label create": "",
            "api --paginate --slurp repos/me/project/issues/1/timeline": [[LABELED]],
            "api repos/me/project/collaborators/owner/permission": "write",
            "api graphql": "",
            "pr list": [],
            "pr create": "https://github.com/me/project/pull/9",
            "pr view 9 --json number": "9",
            "pr checks": [],
            "pr merge": "",
            "pr view 9 --json mergeCommit": "",
        })

    def restore(self):
        os.environ["PATH"] = self.old_path
        os.environ.pop("FAKE_GH", None)

    def scenario(self, data):
        (self.state / "scenario.json").write_text(json.dumps(data))

    def calls(self):
        return [json.loads(line) for line in (self.state / "calls.jsonl").read_text().splitlines()]

    def test_merge_opens_a_pr_and_merges_the_tested_commit(self):
        self.assertTrue(self.project.ready().ok)
        head = self.project.git("rev-parse", "factory/1")
        outcome = self.project.factory().merge(1)
        self.assertTrue(outcome.ok, outcome.message)
        self.assertEqual(self.project.factory().board.card(1)["lane"], MERGED)

        calls = self.calls()
        create = next(c for c in calls if c[:2] == ["pr", "create"])
        self.assertIn("Closes #1", create[create.index("--body") + 1])
        merge = next(c for c in calls if c[:2] == ["pr", "merge"])
        self.assertIn("--squash", merge)
        self.assertEqual(merge[merge.index("--match-head-commit") + 1], head)
        self.assertNotIn("--admin", sum(calls, []))
        self.assertEqual(self.project.git("ls-remote", "origin", "refs/heads/factory/1").split()[0], head)

    def test_failing_ci_goes_back_to_building(self):
        self.project.ready()
        scenario = json.loads((self.state / "scenario.json").read_text())
        scenario["pr checks"] = [{"name": "ci", "bucket": "fail"}]
        self.scenario(scenario)
        outcome = self.project.factory().merge(1)
        self.assertFalse(outcome.ok)
        self.assertIn("ci", outcome.message.lower())
        self.assertFalse(any(c[:2] == ["pr", "merge"] for c in self.calls()))

    def test_risky_change_is_handed_over_as_a_pr(self):
        self.project.factory().approve([1])
        outcome = self.project.build({**FIX, ".github/workflows/ci.yml": "on: push\n"})
        self.assertFalse(outcome.ok)
        card = self.project.factory().board.card(1)
        self.assertEqual(card["lane"], NEEDS_YOU)
        self.assertIn("pull/9", outcome.message)

    def test_approve_adds_the_label(self):
        self.project.factory().approve([1])
        self.assertIn(["issue", "edit", "1", "--add-label", "factory"], self.calls())
