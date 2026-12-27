import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import worktree_cleanup as wc

HOUR = 3600


class TargetTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.worktree = Path(tmp.name).resolve() / "repo" / "wt"
        self.target = self.worktree / "target"

    def make_target(self, target=None, age_hours=72, tag=wc.CARGO_TAG):
        target = target or self.target
        for profile in ("debug", "linux-amd64/release"):
            (target / profile / ".fingerprint").mkdir(parents=True)
            (target / profile / "deps").mkdir()
            (target / profile / "deps" / "lib.rlib").write_bytes(b"x" * 10)
        (target / "notes.sh").write_text("keep me")
        (target / "CACHEDIR.TAG").write_text(tag)
        self.age(target, age_hours)
        return target

    def age(self, root, hours):
        then = time.time() - hours * HOUR
        for path in [root, *root.rglob("*")]:
            os.utime(path, (then, then))

    def clean(self, open_paths=(), dry_run=False):
        return wc.clean_worktree(self.worktree, 48, set(open_paths), dry_run)

    def test_removes_idle_build_output_but_keeps_other_files(self):
        self.make_target()
        self.assertEqual(len(self.clean()), 2)
        self.assertFalse((self.target / "debug").exists())
        self.assertFalse((self.target / "linux-amd64" / "release").exists())
        self.assertTrue((self.target / "notes.sh").exists())

    def test_dry_run_removes_nothing(self):
        self.make_target()
        self.assertEqual(len(self.clean(dry_run=True)), 2)
        self.assertTrue((self.target / "debug").exists())

    def test_keeps_target_with_one_recent_file(self):
        self.make_target()
        os.utime(self.target / "debug" / "deps" / "lib.rlib")
        self.assertEqual(self.clean(), [])
        self.assertTrue((self.target / "linux-amd64" / "release").exists())

    def test_keeps_worktree_in_use(self):
        self.make_target()
        self.assertEqual(self.clean([str(self.worktree / "src")]), [])
        self.assertTrue((self.target / "debug").exists())

    def test_similar_path_prefix_is_not_in_use(self):
        self.make_target()
        self.assertEqual(len(self.clean([str(self.worktree) + "-other/src"])), 2)

    def test_keeps_target_not_made_by_cargo(self):
        self.make_target(tag="something else")
        self.assertEqual(self.clean(), [])

    def test_ignores_symlinked_target(self):
        real = self.make_target(self.worktree.parent / "elsewhere")
        self.worktree.mkdir()
        self.target.symlink_to(real)
        self.assertEqual(self.clean(), [])
        self.assertTrue((real / "debug").exists())

    def test_finds_nested_target_and_skips_node_modules(self):
        self.make_target(self.worktree / "crates" / "a" / "target")
        self.make_target(self.worktree / "node_modules" / "b" / "target")
        self.assertEqual(len(self.clean()), 2)
        self.assertTrue((self.worktree / "node_modules/b/target/debug").exists())


class MergedTest(unittest.TestCase):
    def test_only_exact_merged_head_counts(self):
        merged = {"merged_at": "2026-12-01", "head": {"sha": "abc"}}
        self.assertTrue(wc.is_merged([merged], "abc"))
        self.assertFalse(wc.is_merged([merged], "def"))
        self.assertFalse(wc.is_merged([{**merged, "merged_at": None}], "abc"))
        self.assertFalse(wc.is_merged([], "abc"))

    def test_repo_name(self):
        for url in ("git@github.com:o/r.git", "https://github.com/o/r", "git@github.com:o/r"):
            self.assertEqual(wc.repo_name(url), "o/r")
        self.assertEqual(wc.repo_name("git@gitlab.com:o/r.git"), None)

    def test_no_arguments_shows_usage(self):
        done = subprocess.run(["/usr/bin/python3", wc.__file__], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("usage:", done.stderr + done.stdout)


class NotifyTest(unittest.TestCase):
    def test_first_call_each_day_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            stamp = Path(tmp) / "new" / "stamp"
            self.assertTrue(wc.first_today(stamp))
            self.assertFalse(wc.first_today(stamp))
            yesterday = time.time() - 24 * HOUR
            os.utime(stamp, (yesterday, yesterday))
            self.assertTrue(wc.first_today(stamp))


class DiscoveryTest(unittest.TestCase):
    def test_finds_linked_worktrees_anywhere_but_not_main_checkouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            repo = home / "github.com" / "o" / "r"
            repo.mkdir(parents=True)

            def git(*command):
                identity = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null")
                subprocess.run(["git", "-C", str(repo), *identity, *command], check=True, capture_output=True)

            git("init", "-q")
            git("commit", "-q", "--allow-empty", "--no-gpg-sign", "-m", "x")
            beside, inside, gone = repo.parent / "r-1", repo / ".claude/worktrees/a", repo.parent / "r-gone"
            for path in (beside, inside, gone):
                git("worktree", "add", "-q", "--detach", str(path))
            shutil.rmtree(gone)
            clone = home / ".grok/worktrees/r/clone"
            (clone / ".git").mkdir(parents=True)
            self.assertEqual(wc.worktrees(home), sorted([beside, inside, clone]))


if __name__ == "__main__":
    unittest.main()
