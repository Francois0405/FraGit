"""Regression tests for the index and basic repository flows (stdlib only)."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import libwyag


ROOT = Path(__file__).resolve().parents[1]


class FraGitRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        (self.home / ".gitconfig").write_text(
            "[user]\n\tname = Test User\n\temail = test@example.invalid\n",
            encoding="utf-8",
        )
        self.env = {**os.environ, "HOME": str(self.home)}

    def tearDown(self):
        self.temp.cleanup()

    def run_wyag(self, directory, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "wyag"), *args],
            cwd=directory,
            env=self.env,
            text=True,
            capture_output=True,
            check=True,
        )

    def init_repo(self, directory):
        directory.mkdir()
        self.run_wyag(directory, "init", ".")

    def test_index_write_truncates_windows_sized_metadata(self):
        repo_path = self.root / "index-repo"
        repo_path.mkdir()
        repo = libwyag.repo_create(str(repo_path))
        entry = libwyag.GitIndexEntry(
            ctime=(1, 2), mtime=(3, 4), dev=2**40 + 7, ino=2**42 + 9,
            mode_type=0b1000, mode_perms=0o644, uid=2**33 + 11,
            gid=2**34 + 13, fsize=2**35 + 15,
            sha="0123456789abcdef0123456789abcdef01234567",
            flag_assume_valid=False, flag_stage=False, name="file.txt",
        )
        libwyag.index_write(repo, libwyag.GitIndex(entries=[entry]))
        parsed = libwyag.index_read(repo).entries[0]
        self.assertEqual(parsed.dev, 7)
        self.assertEqual(parsed.ino, 9)
        self.assertEqual(parsed.uid, 11)
        self.assertEqual(parsed.gid, 13)
        self.assertEqual(parsed.fsize, 15)

    def test_status_before_first_commit(self):
        repo = self.root / "empty"
        self.init_repo(repo)
        result = self.run_wyag(repo, "status")
        self.assertIn("On branch master.", result.stdout)

    def test_basic_init_add_commit_status_flow(self):
        repo = self.root / "basic"
        self.init_repo(repo)
        (repo / "hello.txt").write_text("hello\n", encoding="utf-8")
        self.run_wyag(repo, "add", "hello.txt")
        self.run_wyag(repo, "commit", "-m", "initial")
        result = self.run_wyag(repo, "status")
        self.assertIn("On branch master.", result.stdout)
        self.assertIn("Changes not staged for commit:", result.stdout)
        self.assertNotIn("hello.txt", result.stdout)

    def test_commit_updates_detached_head(self):
        repo = self.root / "detached"
        self.init_repo(repo)
        (repo / "hello.txt").write_text("first\n", encoding="utf-8")
        self.run_wyag(repo, "add", "hello.txt")
        self.run_wyag(repo, "commit", "-m", "first")
        head = (repo / ".git" / "refs" / "heads" / "master").read_text().strip()
        (repo / ".git" / "HEAD").write_text(head + "\n", encoding="ascii")
        (repo / "hello.txt").write_text("second\n", encoding="utf-8")
        self.run_wyag(repo, "add", "hello.txt")
        self.run_wyag(repo, "commit", "-m", "detached commit")
        detached_head = (repo / ".git" / "HEAD").read_text().strip()
        self.assertRegex(detached_head, r"^[0-9a-f]{40}$")
        self.assertNotEqual(detached_head, head)


if __name__ == "__main__":
    unittest.main()
