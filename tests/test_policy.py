import unittest

from factory.config import Config
from factory.policy import Change, docs_only, matches, risks, test_edits, test_files


def change(path, status="M", added=5, deleted=0, mode="100644"):
    return Change(path, status, added, deleted, mode)


class TestMatches(unittest.TestCase):
    def test_double_star_matches_root_and_nested(self):
        self.assertTrue(matches("conftest.py", ["**/conftest.py"]))
        self.assertTrue(matches("a/b/conftest.py", ["**/conftest.py"]))

    def test_single_star_stays_in_one_folder(self):
        self.assertTrue(matches("src/a.py", ["src/*.py"]))
        self.assertFalse(matches("src/b/a.py", ["src/*.py"]))

    def test_case_is_ignored(self):
        self.assertTrue(matches("src/AuthService.ts", ["**/*auth*"]))

    def test_trailing_double_star_matches_everything_below(self):
        self.assertTrue(matches(".github/workflows/ci.yml", [".github/**"]))
        self.assertFalse(matches("docs/github.md", [".github/**"]))


class TestRisks(unittest.TestCase):
    def setUp(self):
        self.config = Config(test="true")

    def risky(self, *changes):
        return bool(risks(list(changes), self.config))

    def test_plain_fix_is_not_risky(self):
        self.assertFalse(self.risky(change("src/cli.py"), change("tests/test_cli.py")))

    def test_risky_paths(self):
        for path in (
            ".github/workflows/ci.yml",
            ".factory/config.json",
            ".claude/settings.json",
            "CLAUDE.md",
            "src/auth/login.py",
            "db/migrations/002.py",
            "package.json",
            "requirements.txt",
            "tests/conftest.py",
        ):
            with self.subTest(path):
                self.assertTrue(self.risky(change(path)))

    def test_test_edits_are_for_the_builder_not_a_person(self):
        self.assertFalse(self.risky(change("tests/test_cli.py", deleted=1)))
        self.assertTrue(test_edits([change("tests/test_cli.py", deleted=1)], self.config))
        self.assertTrue(test_edits([change("tests/test_cli.py", status="D", added=0)], self.config))
        self.assertFalse(test_edits([change("tests/test_cli.py", added=9)], self.config))
        self.assertFalse(test_edits([change("src/cli.py", deleted=9)], self.config))

    def test_removed_source_line_is_not_risky(self):
        self.assertFalse(self.risky(change("src/cli.py", deleted=9)))

    def test_size_limit(self):
        self.assertFalse(self.risky(change("src/a.py", added=400)))
        self.assertTrue(self.risky(change("src/a.py", added=400, deleted=1)))

    def test_binary_symlink_and_submodule_are_risky(self):
        self.assertTrue(self.risky(change("logo.png", added=None, deleted=None)))
        self.assertTrue(self.risky(change("link", mode="120000")))
        self.assertTrue(self.risky(change("vendor/x", mode="160000")))

    def test_own_list_replaces_defaults_but_not_the_core(self):
        config = Config(test="true", ask_globs=["billing/**"])
        self.assertTrue(risks([change("billing/tax.py")], config))
        self.assertFalse(risks([change("src/auth.py")], config))
        self.assertTrue(risks([change(".github/workflows/ci.yml")], config))
        self.assertTrue(risks([change(".factory/config.json")], config))


class TestKinds(unittest.TestCase):
    def test_docs_only(self):
        self.assertTrue(docs_only([change("README.md"), change("docs/a.rst")]))
        self.assertFalse(docs_only([change("README.md"), change("src/a.py")]))
        self.assertFalse(docs_only([]))

    def test_test_files_skip_deleted(self):
        found = test_files(
            [change("tests/test_a.py"), change("src/a.py"), change("tests/test_b.py", status="D")],
            Config(test="true"),
        )
        self.assertEqual(found, ["tests/test_a.py"])
