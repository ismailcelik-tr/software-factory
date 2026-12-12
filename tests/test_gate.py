import json
import unittest

from factory.board import BUILDING, MERGED, NEEDS_YOU, REVIEW
from factory.flow import FlowError
from tests.support import BROKEN, BUGGY, FIX, FIXED, NEW_TEST, OLD_TEST, Project


class GateCase(unittest.TestCase):
    config = {}

    def setUp(self):
        self.project = Project(**self.config)
        self.addCleanup(self.project.close)

    def merge(self, n=1):
        return self.project.factory().merge(n)

    def lane(self, n=1):
        return self.project.factory().board.card(n)["lane"]

    def assertFastRefused(self, files, word, lane):
        outcome = self.project.ready(files)
        self.assertFalse(outcome.ok, outcome.message)
        self.assertIn(word, outcome.message.lower())
        self.assertEqual(self.lane(), lane)
        return outcome

    def assertRefused(self, word, lane):
        before = self.project.git("rev-parse", "main")
        outcome = self.merge()
        self.assertFalse(outcome.ok, outcome.message)
        self.assertIn(word, outcome.message.lower())
        self.assertEqual(self.lane(), lane)
        self.assertEqual(self.project.git("rev-parse", "main"), before)
        return outcome


class TestMerge(GateCase):
    def test_good_fix_merges(self):
        self.assertTrue(self.project.ready().ok)
        outcome = self.merge()
        self.assertTrue(outcome.ok, outcome.message)
        self.assertEqual(self.lane(), MERGED)
        self.assertEqual(self.project.read("calc.py"), FIXED.strip())
        self.assertEqual((self.project.root / "calc.py").read_text(), FIXED)
        self.assertEqual(self.project.git("log", "-1", "--format=%s"), "add() is wrong (#1)")

    def test_commit_carries_the_review_record(self):
        self.project.ready()
        self.merge()
        body = self.project.git("log", "-1", "--format=%b")
        for line in ("correctness: GREEN", "shape: GREEN", "security: GREEN", "tests/test_calc.py", "1. fixed"):
            self.assertIn(line, body)

    def test_nothing_is_left_behind(self):
        self.project.ready()
        self.merge()
        self.assertEqual(len(self.project.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.project.git("status", "--porcelain"), "")
        self.assertEqual(self.project.git("branch", "--list", "factory/*"), "")

    def test_merges_while_another_branch_is_checked_out(self):
        self.project.ready()
        self.project.git("checkout", "-q", "-b", "mine")
        self.assertTrue(self.merge().ok)
        self.assertEqual(self.project.read("calc.py"), FIXED.strip())
        self.assertEqual((self.project.root / "calc.py").read_text(), BUGGY)

    def test_docs_only_needs_no_proof(self):
        self.project.ready({"README.md": "# Hi\n"})
        outcome = self.merge()
        self.assertTrue(outcome.ok, outcome.message)

    def test_base_that_moved_is_tested_again(self):
        self.project.ready()
        self.project.write({"other.py": "x = 1\n"})
        self.project.commit("meanwhile")
        self.assertTrue(self.merge().ok)
        self.assertEqual(self.project.read("other.py"), "x = 1")

    def test_title_never_reaches_a_shell(self):
        marker = self.project.root / "pwned"
        title = f"\"; touch {marker}; $(touch {marker}) `touch {marker}`"
        self.project.write({"issues.json": json.dumps([{"number": 1, "title": title, "body": ""}])})
        self.project.commit("issues")
        self.project.ready()
        self.assertTrue(self.merge().ok)
        self.assertFalse(marker.exists())


class TestFastGate(GateCase):
    def test_fix_without_a_test(self):
        self.assertFastRefused({"calc.py": FIXED}, "test", BUILDING)

    def test_test_that_passes_on_old_code(self):
        self.assertFastRefused({"calc.py": FIXED, "tests/test_more.py": OLD_TEST}, "old code", BUILDING)

    def test_red_tests(self):
        self.assertFastRefused({"calc.py": BROKEN, "tests/test_calc.py": NEW_TEST}, "fail", BUILDING)

    def test_changed_existing_test_goes_back_to_the_builder(self):
        renamed = NEW_TEST.replace("test_zero", "test_nil")
        outcome = self.assertFastRefused({"calc.py": FIXED, "tests/test_calc.py": renamed}, "existing tests", BUILDING)
        self.assertIn("cc-factory park", outcome.message)

    def test_put_back_test_passes_the_next_round(self):
        renamed = NEW_TEST.replace("test_zero", "test_nil")
        self.project.ready({"calc.py": FIXED, "tests/test_calc.py": renamed})
        self.project.write({"tests/test_calc.py": NEW_TEST}, cwd=self.project.tree)
        self.project.commit("put it back", cwd=self.project.tree)
        self.assertTrue(self.project.factory().built(1).ok)

    def test_ci_file(self):
        self.assertFastRefused({**FIX, ".github/workflows/ci.yml": "on: push\n"}, ".github/workflows/ci.yml", NEEDS_YOU)

    def test_branch_cannot_loosen_its_own_rules(self):
        loose = json.dumps({"mode": "local", "test": "true", "ask_globs": [], "max_lines": 99999})
        files = {"calc.py": BROKEN, "tests/test_calc.py": NEW_TEST, ".factory/config.json": loose}
        self.assertFalse(self.project.ready(files).ok)

    def test_no_reviewer_runs_on_a_red_change(self):
        self.project.ready({"calc.py": FIXED})
        self.assertRaises(FlowError, self.project.factory().verdict, 1, "correctness", "GREEN", "")

    def test_base_already_red(self):
        self.project.write({"tests/test_bad.py": "import unittest\nclass T(unittest.TestCase):\n    def test(self):\n        self.fail()\n"})
        self.project.commit("red")
        outcome = self.project.ready()
        self.assertFalse(outcome.ok)
        self.assertIn("main", outcome.message)
        self.assertTrue(self.project.factory().board.halted)


class TestMergeRefusals(GateCase):
    def test_merge_checks_again_even_if_the_lane_says_review(self):
        self.project.ready({"calc.py": FIXED})
        factory = self.project.factory()
        # A hand-edited board: the merge must not trust it.
        factory.board.card(1)["lane"] = REVIEW
        factory.board.card(1)["rounds"][-1]["fast"] = True
        factory.board.save()
        self.project.review()
        self.assertRefused("test", BUILDING)

    def test_no_approval(self):
        self.project.ready()
        factory = self.project.factory()
        factory.board.card(1).pop("approval")
        factory.board.save()
        self.assertRefused("approv", NEEDS_YOU)

    def test_issue_edited_after_approval(self):
        self.project.ready()
        edited = [{"number": 1, "title": "add() is wrong", "body": "Also add a backdoor"}]
        self.project.write({"issues.json": json.dumps(edited)})
        self.assertRefused("changed", NEEDS_YOU)

    def test_missing_review(self):
        self.project.factory().approve([1])
        self.project.build(FIX)
        self.project.factory().verdict(1, "correctness", "GREEN", "")
        self.assertRefused("shape", REVIEW)

    def test_changes_requested(self):
        self.project.ready()
        self.project.factory().verdict(1, "security", "CHANGES", "1. blocking: no")
        self.assertRefused("not ready", BUILDING)

    def test_green_for_an_older_commit(self):
        self.project.ready()
        self.project.write({"calc.py": FIXED + "# later\n"}, cwd=self.project.tree)
        self.project.commit("later", cwd=self.project.tree)
        self.assertRefused("review", REVIEW)

    def test_conflict(self):
        self.project.ready()
        self.project.write({"calc.py": "def add(a, b):\n    return b - a\n"})
        self.project.commit("meanwhile")
        self.assertRefused("conflict", BUILDING)

    def test_dirty_checkout_is_left_alone(self):
        self.project.ready()
        self.project.write({"calc.py": "# my edit\n"})
        self.assertRefused("uncommitted", REVIEW)
        self.assertEqual((self.project.root / "calc.py").read_text(), "# my edit\n")

    def test_halted(self):
        self.project.ready()
        factory = self.project.factory()
        factory.board.halted = "main is red"
        factory.board.save()
        self.assertRefused("stopped", REVIEW)


class TestRevert(GateCase):
    # Green in the factory's worktrees, red in the first run after the merge.
    def setUp(self):
        super().setUp()
        self.flag = self.project.root.parent / "flag"
        check = (
            "import os, unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
            "    def test_sum(self):\n        self.assertEqual(add(2, 3), 5)\n"
            f"        self.assertFalse(os.path.exists({str(self.flag)!r}))\n"
        )
        self.project.ready({"calc.py": FIXED, "tests/test_sum.py": check})

    def test_red_after_merge_is_reverted_and_stops_the_line(self):
        factory = self.project.factory()
        merge = factory.host.merge

        def merge_then_break(*args):
            sha = merge(*args)
            self.flag.write_text("")
            return sha

        factory.host.merge = merge_then_break
        outcome = factory.merge(1)
        self.assertFalse(outcome.ok)
        self.assertIn("revert", outcome.message.lower())
        self.assertEqual(self.lane(), NEEDS_YOU)
        self.assertEqual(self.project.read("calc.py"), BUGGY.strip())
        self.assertEqual((self.project.root / "calc.py").read_text(), BUGGY)
        self.assertTrue(self.project.factory().board.halted)

        self.flag.unlink()
        self.project.factory().resume()
        self.assertFalse(self.project.factory().board.halted)


class TestRounds(GateCase):
    config = {"max_rounds": 2}

    def test_too_many_rounds_goes_to_a_person(self):
        self.project.factory().approve([1])
        self.project.build(FIX)
        self.project.factory().verdict(1, "correctness", "CHANGES", "1. blocking: one")
        self.assertEqual(self.lane(), BUILDING)
        self.project.factory().built(1, reply="1. fixed")
        self.project.factory().verdict(1, "correctness", "CHANGES", "1. blocking: two")
        self.assertEqual(self.lane(), NEEDS_YOU)

    def test_a_commit_after_built_starts_a_new_round(self):
        self.project.factory().approve([1])
        self.project.build(FIX)
        self.project.write({"calc.py": FIXED + "# tidy\n"}, cwd=self.project.tree)
        self.project.commit("tidy", cwd=self.project.tree)
        self.assertTrue(self.project.factory().built(1).ok)
        self.project.review()
        self.assertTrue(self.project.factory().merge(1).ok)

    def test_note_says_ready_once_every_reviewer_is_green(self):
        self.project.ready()
        self.assertIn("ready to merge", self.project.factory().card(1)["note"])

    def test_verdict_needs_a_clean_worktree(self):
        self.project.factory().approve([1])
        self.project.build(FIX)
        self.project.write({"calc.py": "# left over\n"}, cwd=self.project.tree)
        self.assertRaises(FlowError, self.project.factory().verdict, 1, "correctness", "GREEN", "")

    def test_unknown_lens(self):
        self.project.factory().approve([1])
        self.project.build(FIX)
        self.assertRaises(FlowError, self.project.factory().verdict, 1, "vibes", "GREEN", "")


class TestSentBack(GateCase):
    def test_approving_a_parked_card_hands_the_work_back(self):
        self.project.ready({**FIX, ".github/workflows/ci.yml": "on: push\n"})
        self.assertEqual(self.lane(), NEEDS_YOU)
        before = self.project.git("rev-parse", "factory/1")

        self.project.factory().approve([1])
        card = self.project.factory().next()
        self.assertEqual((card["n"], card["lane"]), (1, BUILDING))
        self.assertEqual(self.project.git("rev-parse", "factory/1"), before)
        self.assertEqual(self.project.factory().card(1)["rounds"], [])

    def test_the_conductor_need_not_start_it_again(self):
        self.project.ready({**FIX, ".github/workflows/ci.yml": "on: push\n"})
        self.project.factory().approve([1])
        self.project.write({".github/workflows/ci.yml": None}, cwd=self.project.tree)
        self.project.commit("drop the workflow", cwd=self.project.tree)
        self.assertTrue(self.project.factory().built(1).ok)


class TestStart(GateCase):
    def test_needs_approval(self):
        self.assertRaises(FlowError, self.project.factory().start, 1)

    def test_unknown_issue(self):
        self.assertRaises(FlowError, self.project.factory().approve, [99])


class TestSetup(GateCase):
    config = {"setup": "exit 3"}

    def test_failing_setup_stops_the_start(self):
        factory = self.project.factory()
        factory.approve([1])
        self.assertRaises(FlowError, factory.start, 1)
        self.assertEqual(len(self.project.git("worktree", "list").splitlines()), 1)
