import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "plugin" / "hooks" / "guard.py"
spec = importlib.util.spec_from_file_location("guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

MAIN = None
BUILDER = "factory:builder"


def bash(command, agent=MAIN):
    return guard.decide("Bash", {"command": command}, agent)


class TestPeopleOnly(unittest.TestCase):
    def test_claude_never_approves_resumes_or_allows(self):
        for command in ("cc-factory approve 3", "cd x && cc-factory resume", "cc-factory   allow-merge"):
            with self.subTest(command):
                self.assertEqual(bash(command)[0], "deny")
                self.assertEqual(bash(command, BUILDER)[0], "deny")


class TestVerdicts(unittest.TestCase):
    def test_only_the_named_reviewer(self):
        self.assertIsNone(bash("cc-factory verdict 3 shape GREEN", "factory:review-shape"))
        self.assertEqual(bash("cc-factory verdict 3 security GREEN", "factory:review-shape")[0], "deny")
        self.assertEqual(bash("cc-factory verdict 3 shape GREEN", BUILDER)[0], "deny")
        self.assertEqual(bash("cc-factory verdict 3 shape GREEN")[0], "deny")

    def test_every_call_in_a_compound_command_counts(self):
        command = "cc-factory verdict 3 shape GREEN; cc-factory verdict 3 security GREEN"
        self.assertEqual(bash(command, "factory:review-shape")[0], "deny")


class TestMerges(unittest.TestCase):
    def test_merge_runs_only_in_the_main_conversation(self):
        self.assertIsNone(bash("cc-factory merge 3"))
        self.assertEqual(bash("cc-factory merge 3", BUILDER)[0], "deny")

    def test_factory_agents_never_push_or_use_gh(self):
        for command in ("git push origin factory/3", "git -C /x push", "gh pr create", "gh api repos/a/b"):
            with self.subTest(command):
                self.assertEqual(bash(command, BUILDER)[0], "deny")

    def test_builder_may_merge_main_into_its_branch(self):
        self.assertIsNone(bash("git -C /w merge main", BUILDER))

    def test_main_conversation_asks_before_merging_around_the_gate(self):
        self.assertEqual(bash("gh pr merge 9 --squash")[0], "ask")
        self.assertEqual(bash("git push origin HEAD:main")[0], "ask")
        self.assertIsNone(bash("git push origin feature"))

    def test_other_agents_are_left_alone(self):
        self.assertIsNone(bash("gh pr create", "general-purpose"))


class TestFiles(unittest.TestCase):
    def test_board_is_written_only_by_the_command_line(self):
        decision = guard.decide("Write", {"file_path": "/p/.factory/board.json"}, MAIN)
        self.assertEqual(decision[0], "deny")

    def test_worktree_files_are_fine(self):
        self.assertIsNone(guard.decide("Edit", {"file_path": "/p/.factory/worktrees/3/src/a.py"}, BUILDER))

    def test_rules_change_only_with_a_person(self):
        self.assertEqual(guard.decide("Edit", {"file_path": "/p/.factory/config.json"}, MAIN)[0], "ask")
        self.assertEqual(guard.decide("Edit", {"file_path": "/p/.factory/config.json"}, BUILDER)[0], "deny")


class TestHook(unittest.TestCase):
    def run_hook(self, payload):
        done = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(payload), text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return done.returncode, done.stdout

    def test_silent_outside_a_factory_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "gh pr merge 1"}, "cwd": tmp})
        self.assertEqual((code, out), (0, ""))

    def test_denies_with_json_inside_a_factory_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".factory").mkdir()
            (Path(tmp) / ".factory/config.json").write_text("{}")
            code, out = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "cc-factory approve 1"},
                                       "cwd": str(Path(tmp) / ".factory")})
        self.assertEqual(code, 0)
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")

    def test_bad_input_does_not_crash(self):
        self.assertEqual(self.run_hook({"tool_name": "Bash"})[0], 0)


def board(lane="review", reviews=None, fast=True):
    card = {"n": 2, "lane": lane, "rounds": [{"n": 1, "head": "abc", "fast": fast}], "reviews": reviews or {}}
    return {"cards": {"2": card}}


class TestUnrecordedVerdict(unittest.TestCase):
    def test_missing_verdict_is_found(self):
        self.assertEqual(guard.unrecorded(board(), "shape"), [2])

    def test_recorded_on_this_commit_is_fine(self):
        self.assertEqual(guard.unrecorded(board(reviews={"shape": {"sha": "abc"}}), "shape"), [])

    def test_recorded_on_an_older_commit_is_missing(self):
        self.assertEqual(guard.unrecorded(board(reviews={"shape": {"sha": "old"}}), "shape"), [2])

    def test_cards_not_waiting_for_review_are_ignored(self):
        self.assertEqual(guard.unrecorded(board(lane="merged"), "shape"), [])
        self.assertEqual(guard.unrecorded(board(fast=False), "shape"), [])


class TestStopHook(unittest.TestCase):
    def run_stop(self, payload, data):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".factory").mkdir()
            (Path(tmp) / ".factory/config.json").write_text("{}")
            (Path(tmp) / ".factory/board.json").write_text(json.dumps(data))
            done = subprocess.run([sys.executable, str(GUARD), "stop"], text=True, stdout=subprocess.PIPE,
                                  input=json.dumps({"cwd": tmp, **payload}))
        return done.stdout

    def test_a_reviewer_cannot_stop_before_recording(self):
        out = json.loads(self.run_stop({"agent_type": "factory:review-shape"}, board()))
        self.assertEqual(out["decision"], "block")
        self.assertIn("cc-factory verdict 2 shape", out["reason"])

    def test_second_stop_is_let_through(self):
        self.assertEqual(self.run_stop({"agent_type": "factory:review-shape", "stop_hook_active": True}, board()), "")

    def test_other_agents_stop_freely(self):
        self.assertEqual(self.run_stop({"agent_type": "factory:builder"}, board()), "")


class TestHandback(unittest.TestCase):
    """Subagents end by calling SubagentHandback; a Stop block after it is discarded."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / ".factory").mkdir()
        (root / ".factory/config.json").write_text("{}")
        (root / ".factory/board.json").write_text(json.dumps(board()))

    def hand_back(self, agent="factory:review-shape", agent_id="a1"):
        event = {"cwd": self.tmp.name, "tool_name": "SubagentHandback", "tool_input": {"message": "GREEN"},
                 "agent_type": agent, "agent_id": agent_id}
        done = subprocess.run([sys.executable, str(GUARD)], text=True, stdout=subprocess.PIPE, input=json.dumps(event))
        return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout else None

    def test_first_hand_back_without_a_verdict_is_refused(self):
        decision = self.hand_back()
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("cc-factory verdict 2 shape", decision["permissionDecisionReason"])

    def test_second_hand_back_goes_through(self):
        self.hand_back()
        self.assertIsNone(self.hand_back())
        self.assertIsNotNone(self.hand_back(agent_id="a2"))

    def test_builders_hand_back_freely(self):
        self.assertIsNone(self.hand_back(agent="factory:builder"))
