#!/usr/bin/env python3
"""test_eaos_reach.py — unit tests for eaos/runtime/eaos_reach.py, against throwaway git repos.

The rule under test throughout: "could not look" is never reported as "nothing found".
"""
import importlib.util
import os
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_reach", os.path.join(ROOT, "eaos", "runtime", "eaos_reach.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)

BAD = "setTimeout(f, 0)"


class RepoCase(unittest.TestCase):
    def setUp(self):
        # Never the developer's git configuration: neither for the git these tests run nor for
        # the git the module runs (it inherits this environment).
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_EXTERNAL_DIFF", "GIT_DIFF_OPTS"):
            os.environ.pop(k, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        self.g("init", "-q")
        self.write("README.md", "hi\n")
        self.commit("init")

    def g(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd or self.d,
                       check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.d, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))

    def commit(self, msg, *writes):
        for path, text in writes:
            self.write(path, text)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg, "--allow-empty")

    def corrupt_index(self):
        with open(os.path.join(self.d, ".git", "index"), "w") as f:
            f.write("garbage")

    def failing(self, *markers):
        """X.git, except that a call with any of these arguments fails the way a timeout does."""
        real = X.git

        def fake(*args, **kw):
            return None if any(m in args for m in markers) else real(*args, **kw)
        return mock.patch.object(X, "git", side_effect=fake)


class TestChange(RepoCase):
    def test_a_clean_start_then_an_edit_and_a_new_file(self):
        self.commit("code", ("src/a.ts", "one\ntwo\n"))
        base = X.baseline(self.d)
        self.assertEqual(base["dirty"], {})
        self.write("src/a.ts", "one\nTWO\nthree\n")
        self.write("src/new.ts", "fresh\n")
        ch = X.change(base, self.d)
        self.assertEqual((ch["git"], ch["files"]), (True, ["src/a.ts", "src/new.ts"]))
        self.assertEqual(ch["added"], {"src/a.ts": ["TWO", "three"], "src/new.ts": ["fresh"]})
        self.assertEqual(ch["lines"], 4)   # two added and one removed in a.ts, one in new.ts
        self.assertEqual((ch["error"], ch["outside"], ch["unread"]), (None, [], {}))

    def test_files_already_dirty_at_the_start_are_not_the_tasks_work(self):
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        self.write("scratch.txt", "not mine\n")
        base = X.baseline(self.d)
        self.assertEqual(sorted(base["dirty"]), ["scratch.txt", "src/a.ts"])
        self.write("src/b.ts", "mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/b.ts"])

    def test_a_file_whose_time_changed_and_content_did_not_was_not_modified_at_the_start(self):
        # A copied or restored work tree: every file has a new time and the index has the old
        # one. Nothing was modified, and the baseline must not say that anything was.
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"), ("top.txt", "t\n"))
        for p in ("src/a.ts", "src/b.ts", "top.txt"):
            os.utime(os.path.join(self.d, p), (1_000_000_000, 1_000_000_000))
        self.write("src/b.ts", "really edited\n")
        os.chmod(os.path.join(self.d, "top.txt"), 0o755)
        with open(os.path.join(self.d, ".git", "index"), "rb") as f:
            index = f.read()
        base = X.baseline(self.d)
        self.assertEqual(sorted(base["dirty"]), ["src/b.ts", "top.txt"])   # content, and mode
        self.assertIsNone(base["error"])
        sub = X.baseline(os.path.join(self.d, "src"))
        self.assertEqual((sorted(sub["dirty"]), sorted(sub["outside"])), (["b.ts"], ["top.txt"]))
        with open(os.path.join(self.d, ".git", "index"), "rb") as f:
            self.assertEqual(f.read(), index)                              # and git was only read

    def test_a_binary_file_whose_time_changed_and_content_did_not_is_not_a_change(self):
        # git prints "-\t-" for a binary file it has not compared, so each one is compared here.
        blob = bytes(range(256)) * 8
        self.commit("art", ("img/same.png", blob), ("img/edited.png", blob), ("img/mode.png", blob),
                    ("img/later.png", blob))
        for p in ("img/same.png", "img/edited.png", "img/mode.png"):
            os.utime(os.path.join(self.d, p), (1_000_000_000, 1_000_000_000))
        self.write("img/edited.png", blob + b"\0more")
        os.chmod(os.path.join(self.d, "img/mode.png"), 0o755)
        base = X.baseline(self.d)
        self.assertEqual(sorted(base["dirty"]), ["img/edited.png", "img/mode.png"])
        # The same after the start: a time that changes during the task is not the task's work.
        os.utime(os.path.join(self.d, "img/later.png"), (1_100_000_000, 1_100_000_000))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["unread"], ch["error"]), ([], {}, None))
        self.write("img/later.png", blob + b"\0changed by the task")
        self.assertEqual(X.change(base, self.d)["files"], ["img/later.png"])

    def test_a_dirty_file_the_task_then_edits_does_count(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        base = X.baseline(self.d)
        self.write("src/a.ts", "someone else's edit\nand mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/a.ts"])

    def test_undoing_what_was_already_dirty_at_the_start_is_the_tasks_work(self):
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        self.write("scratch.txt", "not mine\n")
        base = X.baseline(self.d)
        self.g("checkout", "--", "src/a.ts")
        os.remove(os.path.join(self.d, "scratch.txt"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"], ch["unread"], ch["error"]),
                         (["scratch.txt", "src/a.ts"], {}, {}, None))

    def test_work_committed_during_the_task_still_counts(self):
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.commit("task work", ("src/a.ts", "one\ntwo\n"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts"], {"src/a.ts": ["two"]}))

    def test_a_deleted_file_is_a_changed_file(self):
        self.commit("code", ("src/a.ts", "one\ntwo\n"))
        base = X.baseline(self.d)
        os.remove(os.path.join(self.d, "src/a.ts"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["lines"], ch["added"]), (["src/a.ts"], 2, {}))

    def test_no_baseline_means_everything_that_differs_from_head(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "two\n")
        self.assertEqual(X.change(None, self.d)["files"], ["src/a.ts"])

    def test_outside_a_git_repository_nothing_is_claimed(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(X.change(X.baseline(plain), plain),
                             {"git": False, "files": [], "added": {}, "lines": 0,
                              "outside": [], "unread": {}, "error": None})
            self.assertEqual(X.baseline(plain),
                             {"head": None, "dirty": {}, "outside": {}, "git": False, "error": None})


class TestAddedLinesAreNeverLost(RepoCase):
    """R-C1, R-I4: a forbidden line the task added must reach the rules whatever git is told to
    print and whatever the path or the bytes look like."""

    def edit(self, path="src/a.ts", text="one\n" + BAD + "\n"):
        self.commit("code", (path, "one\n"))
        base = X.baseline(self.d)
        self.write(path, text)
        return X.change(base, self.d)

    def test_git_configuration_does_not_change_what_is_read(self):
        for key, val in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                         ("color.ui", "always"), ("color.diff", "always"), ("diff.external", "echo"),
                         ("diff.renames", "copies"), ("diff.relative", "true"),
                         ("diff.context", "5"), ("diff.interHunkContext", "9"),
                         ("diff.suppressBlankEmpty", "true"), ("core.quotepath", "true"),
                         ("diff.srcPrefix", "x/"), ("diff.dstPrefix", "y/")):
            with self.subTest(config=key):
                self.g("config", key, val)
                self.write("src/a.ts", "one\n")
                self.commit("reset")
                base = X.baseline(self.d)
                self.write("src/a.ts", "one\n\n" + BAD + "\n")
                ch = X.change(base, self.d)
                self.assertEqual((ch["error"], ch["files"], ch["added"], ch["unread"]),
                                 (None, ["src/a.ts"], {"src/a.ts": ["", BAD]}, {}))
                self.g("config", "--unset", key)

    def test_a_text_conversion_filter_does_not_stand_in_for_the_real_lines(self):
        self.g("config", "diff.up.textconv", "tr a-z A-Z <")
        self.commit("attrs", (".gitattributes", "*.ts diff=up\n"))
        ch = self.edit()
        self.assertEqual(ch["added"], {"src/a.ts": [BAD]})

    def test_a_space_in_a_tracked_path(self):
        ch = self.edit("src/my file.ts")
        self.assertEqual((ch["files"], ch["added"]), (["src/my file.ts"], {"src/my file.ts": [BAD]}))

    def test_a_path_that_is_not_ascii(self):
        ch = self.edit("src/café.ts")
        self.assertEqual((ch["files"], ch["added"]), (["src/café.ts"], {"src/café.ts": [BAD]}))

    def test_a_path_git_has_to_quote(self):
        ch = self.edit('src/we\tird "q".ts')
        self.assertEqual((ch["files"], ch["added"], ch["unread"]),
                         (['src/we\tird "q".ts'], {'src/we\tird "q".ts': [BAD]}, {}))

    def test_a_path_that_is_not_ascii_dirty_at_the_start_then_edited_is_not_dropped(self):
        self.commit("code", ("src/café.ts", "one\n"))
        self.write("src/café.ts", "theirs\n")
        base = X.baseline(self.d)
        self.assertEqual(list(base["dirty"]), ["src/café.ts"])
        self.assertIsNotNone(base["dirty"]["src/café.ts"])
        self.assertEqual(X.change(base, self.d)["files"], [])
        self.write("src/café.ts", "theirs\n" + BAD + "\n")
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]["src/café.ts"][-1]), (["src/café.ts"], BAD))

    def test_a_new_file_with_a_name_that_is_not_ascii(self):
        base = X.baseline(self.d)
        self.write("src/naïve.ts", BAD + "\n")
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/naïve.ts"], {"src/naïve.ts": [BAD]}))

    def test_added_and_removed_lines_that_look_like_headers(self):
        self.commit("code", ("src/a.ts", "one\n-- gone\n++ gone\ntwo\n"), ("src/b.ts", "one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", "one\n++ counter\n+++ b/src/zzz.ts\n-- x\n@@ -1 +1 @@\n" + BAD + "\ntwo\n")
        self.write("src/b.ts", "one\n" + BAD + "\n")
        ch = X.change(base, self.d)
        self.assertEqual(ch["added"], {
            "src/a.ts": ["++ counter", "+++ b/src/zzz.ts", "-- x", "@@ -1 +1 @@", BAD],
            "src/b.ts": [BAD]})
        self.assertEqual((ch["lines"], ch["unread"]), (8, {}))

    def test_only_a_newline_ends_a_line(self):
        odd = "foo();\x0c" + BAD + "\x0bbar\x1cbaz qux\rlone"
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", "one\n" + odd + "\nlast\n")
        self.write("src/new.ts", odd + "\nlast\n")
        ch = X.change(base, self.d)
        self.assertEqual(ch["added"], {"src/a.ts": [odd, "last"], "src/new.ts": [odd, "last"]})
        self.assertEqual((ch["lines"], ch["unread"]), (4, {}))

    def test_windows_line_endings_are_not_part_of_the_line(self):
        self.commit("code", ("src/a.ts", b"one\r\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", b"one\r\ntwo\r\n")
        self.write("src/new.ts", b"three\r\nfour")
        self.assertEqual(X.change(base, self.d)["added"],
                         {"src/a.ts": ["two"], "src/new.ts": ["three", "four"]})

    def test_a_file_without_a_final_newline(self):
        ch = self.edit(text="one\n" + BAD)
        self.assertEqual((ch["added"], ch["unread"]), ({"src/a.ts": [BAD]}, {}))

    def test_bytes_that_are_not_utf8_do_not_crash_or_hide_the_line(self):
        self.commit("code", ("src/a.ts", b"one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", b"// caf\xe9\n" + BAD.encode() + b"\n")
        self.write("src/new.ts", b"// caf\xe9\n" + BAD.encode() + b"\n")
        ch = X.change(base, self.d)
        self.assertEqual(ch["files"], ["src/a.ts", "src/new.ts"])
        for p in ch["files"]:
            self.assertEqual(ch["added"][p], ["// caf�", BAD])
        self.assertEqual(ch["unread"], {})

    def test_a_tracked_file_git_calls_binary_is_reported_unread_not_clean(self):
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", b"one\n\0\n" + BAD.encode() + b"\n")
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts"], {}))
        self.assertIn("binary", ch["unread"]["src/a.ts"])

    def test_a_new_file_that_is_binary_or_too_large_is_reported_unread(self):
        base = X.baseline(self.d)
        self.write("src/blob.ts", b"\0\1\2" + BAD.encode())
        self.write("src/big.ts", "x\n" * (X.MAX_NEW_BYTES // 2 + 1) + BAD + "\n")
        ch = X.change(base, self.d)
        self.assertEqual(ch["files"], ["src/big.ts", "src/blob.ts"])
        self.assertIn("binary", ch["unread"]["src/blob.ts"])
        self.assertIn("src/big.ts", ch["unread"])
        self.assertNotIn("src/blob.ts", ch["added"])

    def test_a_diff_that_does_not_account_for_every_added_line_is_reported_unread(self):
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", "one\ntwo\n")
        self.write("src/b.ts", "one\n" + BAD + "\n")
        real = X.git

        def cut(*args, **kw):       # the patch arrives without its last file
            out = real(*args, **kw)
            return out[:out.index("diff --git a/src/b.ts")] if "-U0" in args else out
        with mock.patch.object(X, "git", side_effect=cut):
            ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts", "src/b.ts"], {"src/a.ts": ["two"]}))
        self.assertEqual(list(ch["unread"]), ["src/b.ts"])

    def test_a_directory_git_will_not_look_into_is_reported_unread(self):
        base = X.baseline(self.d)
        os.makedirs(os.path.join(self.d, "vendor/x"))
        self.g("init", "-q", cwd=os.path.join(self.d, "vendor/x"))
        self.write("vendor/x/f.ts", BAD + "\n")
        self.g("add", "-A", cwd=os.path.join(self.d, "vendor/x"))
        self.g("commit", "-q", "-m", "n", cwd=os.path.join(self.d, "vendor/x"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], list(ch["unread"])), (["vendor/x/"], ["vendor/x/"]))
        # and it stays unknown: one that was already there cannot be shown to be unchanged
        self.assertEqual(X.change(X.baseline(self.d), self.d)["files"], ["vendor/x/"])


class TestRenames(RepoCase):
    """R-I5: the old path of a renamed file is a changed (deleted) file."""

    def test_a_rename_leaves_the_old_path_in_the_change(self):
        self.g("config", "diff.renames", "true")
        self.commit("code", ("src/plan.ts", "one\ntwo\nthree\nfour\n"),
                    ("src/user.ts", "import { x } from './plan'\n"))
        base = X.baseline(self.d)
        self.g("mv", "src/plan.ts", "src/plan2.ts")
        ch = X.change(base, self.d)
        self.assertEqual(ch["files"], ["src/plan.ts", "src/plan2.ts"])
        self.assertEqual(ch["added"], {"src/plan2.ts": ["one", "two", "three", "four"]})
        users, unknown = X.users_of(ch["files"], self.d)
        self.assertEqual((users, unknown), ({"src/plan.ts": ["src/user.ts"]}, False))
        self.commit("the rename, committed during the task")
        self.assertEqual(X.change(base, self.d)["files"], ["src/plan.ts", "src/plan2.ts"])


class TestGitFailureIsAnError(RepoCase):
    """R-C2: when git cannot say what changed, change() says so; it never says "nothing"."""

    def dirty(self):
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.write("src/a.ts", "one\n" + BAD + "\n")
        self.write("src/new.ts", "x\n")
        return base

    def assertStopped(self, ch):
        self.assertTrue(ch["git"])
        self.assertTrue(ch["error"] and isinstance(ch["error"], str), ch)
        self.assertEqual((ch["files"], ch["added"], ch["lines"]), ([], {}, 0))

    def test_each_git_call_that_fails_or_times_out(self):
        base = self.dirty()
        self.assertIsNone(X.change(base, self.d)["error"])
        for marker in ("--numstat", "--others", "-U0"):
            with self.subTest(failing=marker), self.failing(marker):
                self.assertStopped(X.change(base, self.d))

    def test_a_corrupt_index(self):
        base = self.dirty()
        self.corrupt_index()
        self.assertStopped(X.change(base, self.d))
        again = X.baseline(self.d)
        self.assertTrue(again["git"] and again["error"], again)

    def test_a_starting_commit_that_is_not_there_is_an_error_not_head(self):
        base = self.dirty()
        self.commit("task work")
        self.assertEqual(X.change(base, self.d)["files"], ["src/a.ts", "src/new.ts"])
        for head in ("0" * 40, "--output=/tmp/x", "HEAD"):
            with self.subTest(head=head):
                ch = X.change(dict(base, head=head), self.d)
                self.assertStopped(ch)

    def test_a_repository_with_no_commits_yet(self):
        with tempfile.TemporaryDirectory() as raw:
            d = os.path.realpath(raw)
            self.g("init", "-q", cwd=d)
            with open(os.path.join(d, "old.ts"), "w") as f:
                f.write("already here\n")
            self.g("add", "-A", cwd=d)
            base = X.baseline(d)
            self.assertEqual((base["head"], base["git"], base["error"], sorted(base["dirty"])),
                             (None, True, None, ["old.ts"]))
            self.assertEqual(X.change(base, d)["files"], [])
            os.makedirs(os.path.join(d, "src"))
            with open(os.path.join(d, "src/a.ts"), "w") as f:
                f.write(BAD + "\n")
            self.g("add", "-A", cwd=d)
            ch = X.change(base, d)
            self.assertEqual((ch["error"], ch["files"], ch["added"]), (None, ["src/a.ts"], {"src/a.ts": [BAD]}))
            self.assertEqual(X.change(None, d)["files"], ["old.ts", "src/a.ts"])
            # the first commit made during the task does not make its work disappear
            self.g("commit", "-q", "-m", "first", cwd=d)
            self.assertEqual(X.change(base, d)["files"], ["src/a.ts"])

    def test_a_baseline_without_a_commit_counts_everything_rather_than_nothing(self):
        self.commit("code", ("src/a.ts", "one\n"))
        ch = X.change({"head": None, "dirty": {}}, self.d)
        self.assertEqual((ch["error"], ch["files"]), (None, ["README.md", "src/a.ts"]))


class TestWhatIsNotTheChange(RepoCase):
    """R-I3: only EAOS's own state directory and the one rules file are left out, by exact name."""

    def test_eaos_state_and_the_rules_file_only(self):
        base = X.baseline(self.d)
        self.write(".eaos/T-001/state.json", "{}")
        self.write("eaos.rules.json", "{}")
        self.assertEqual(X.change(base, self.d)["files"], [])
        self.write("eaos.rules.json.bak", "x\n")
        self.write(".eaosx/notes.ts", "x\n")
        self.write(".eaos-backup", "x\n")
        self.write("pkg/eaos.rules.json", "{}\n")
        self.write("pkg/.eaos/state.json", "{}\n")
        self.assertEqual(X.change(base, self.d)["files"],
                         [".eaos-backup", ".eaosx/notes.ts", "eaos.rules.json.bak",
                          "pkg/.eaos/state.json", "pkg/eaos.rules.json"])

    def test_a_direct_edit_to_the_rules_file_can_be_seen_through_its_hash(self):
        self.assertIsNone(X.file_hash("eaos.rules.json", self.d))
        self.write("eaos.rules.json", '{"critical": [{"paths": ["**/payments/**"]}]}\n')
        before = X.file_hash("eaos.rules.json", self.d)
        self.assertEqual(before, X.file_hash("eaos.rules.json", self.d))
        self.write("eaos.rules.json", '{"critical": []}\n')
        self.assertNotIn(X.file_hash("eaos.rules.json", self.d), (before, None))


class TestSubdirectory(RepoCase):
    """R-I6: run from a directory below the top of the git repository, every path is relative to
    that directory, and a change outside it is reported, not dropped."""

    def setUp(self):
        super().setUp()
        self.commit("code", ("platform/src/a.ts", "one\n"), ("platform/src/u.ts", "import a from './a'\n"),
                    ("web/w.ts", "import a from '../platform/src/a'\n"), ("web/other.ts", "one\n"))
        self.sub = os.path.join(self.d, "platform")

    def test_paths_are_relative_to_where_it_runs(self):
        base = X.baseline(self.sub)
        self.write("platform/src/a.ts", "one\n" + BAD + "\n")
        self.write("platform/src/new.ts", BAD + "\n")
        ch = X.change(base, self.sub)
        self.assertEqual((ch["files"], ch["outside"], ch["error"]), (["src/a.ts", "src/new.ts"], [], None))
        self.assertEqual(ch["added"], {"src/a.ts": [BAD], "src/new.ts": [BAD]})

    def test_a_file_dirty_at_the_start_then_edited_is_not_dropped(self):
        self.write("platform/src/a.ts", "theirs\n")
        base = X.baseline(self.sub)
        self.assertEqual(list(base["dirty"]), ["src/a.ts"])
        self.assertEqual(X.change(base, self.sub)["files"], [])
        self.write("platform/src/a.ts", "theirs\n" + BAD + "\n")
        ch = X.change(base, self.sub)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts"], {"src/a.ts": ["theirs", BAD]}))

    def test_a_change_outside_is_reported_and_one_already_there_is_not(self):
        self.g("config", "diff.relative", "true")
        self.write("web/other.ts", "someone else's\n")
        self.write("scratch.txt", "not mine\n")
        base = X.baseline(self.sub)
        self.assertEqual((base["dirty"], sorted(base["outside"])), ({}, ["scratch.txt", "web/other.ts"]))
        self.assertEqual(X.change(base, self.sub)["outside"], [])
        self.write("web/w.ts", "mine\n")
        self.write("web/new.ts", "mine\n")
        self.write("platformx.ts", "mine\n")
        ch = X.change(base, self.sub)
        self.assertEqual((ch["files"], ch["outside"]), ([], ["platformx.ts", "web/new.ts", "web/w.ts"]))
        self.assertEqual(ch["added"], {})

    def test_the_state_directory_and_rules_file_are_the_ones_where_it_runs(self):
        base = X.baseline(self.sub)
        self.write("platform/.eaos/T-1/state.json", "{}")
        self.write("platform/eaos.rules.json", "{}")
        self.write("eaos.rules.json", "{}")
        ch = X.change(base, self.sub)
        self.assertEqual((ch["files"], ch["outside"]), ([], ["eaos.rules.json"]))

    def test_history_users_and_text_use_the_same_paths(self):
        for i in range(5):
            self.commit(f"c{i}", ("platform/src/a.ts", f"{i}\n"), ("platform/src/b.ts", f"{i}\n"),
                        ("web/other.ts", f"{i}\n"))
        commits = X.recent_commits(cwd=self.sub)
        self.assertEqual(commits[0], ["src/a.ts", "src/b.ts", "../web/other.ts"])
        self.assertEqual(X.coupled(["src/a.ts"], commits),
                         [("src/a.ts", "../web/other.ts", 6, 6), ("src/a.ts", "src/b.ts", 5, 6)])
        self.assertEqual(X.users_of(["src/a.ts"], self.sub), ({"src/a.ts": ["../web/w.ts", "src/u.ts"]}, False))
        text = X.tracked_text(self.sub)
        self.assertEqual((sorted(text), text.partial), (["src/a.ts", "src/b.ts", "src/u.ts"], False))


class TestSymlinksAndSpecialFiles(RepoCase):
    """R-I11: nothing but a regular file is ever opened."""

    def unhung(self, fn, *args):
        box = []
        t = threading.Thread(target=lambda: box.append(fn(*args)), daemon=True)
        t.start()
        t.join(15)
        self.assertFalse(t.is_alive(), "hung reading something that is not a regular file")
        return box[0]

    def test_an_untracked_link_to_a_pipe_does_not_hang(self):
        os.mkfifo(os.path.join(self.d, "pipe"))
        os.symlink("pipe", os.path.join(self.d, "link.ts"))
        base = self.unhung(X.baseline, self.d)
        self.assertEqual(list(base["dirty"]), ["link.ts"])
        self.assertEqual(self.unhung(X.change, base, self.d)["files"], [])
        ch = self.unhung(X.change, None, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["link.ts"], {"link.ts": ["pipe"]}))
        self.unhung(X.users_of, ["link.ts", "README.md"], self.d)

    def test_a_link_is_its_target_string_not_the_file_behind_it(self):
        outside = self.d + ".secret"
        with open(outside, "w") as f:
            f.write("secret one\n")
        self.addCleanup(os.remove, outside)
        os.symlink(outside, os.path.join(self.d, "hosts.txt"))
        base = X.baseline(self.d)
        with open(outside, "w") as f:
            f.write("secret two\n")
        self.assertEqual(X.change(base, self.d)["files"], [])       # the link itself did not change
        self.assertEqual(X.change(None, self.d)["added"], {"hosts.txt": [outside]})
        self.commit("link")
        self.assertNotIn("hosts.txt", X.tracked_text(self.d))
        os.remove(os.path.join(self.d, "hosts.txt"))
        os.symlink("README.md", os.path.join(self.d, "hosts.txt"))
        ch = X.change(None, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["hosts.txt"], {"hosts.txt": ["README.md"]}))

    def test_a_file_that_cannot_be_read_never_counts_as_unchanged(self):
        self.write("scratch.ts", "theirs\n")
        full = os.path.join(self.d, "scratch.ts")
        os.chmod(full, 0)
        self.addCleanup(os.chmod, full, 0o644)
        if os.access(full, os.R_OK):
            self.skipTest("running as a user that can read anything")
        base = X.baseline(self.d)
        self.assertEqual(base["dirty"], {"scratch.ts": X.UNHASHED})
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], list(ch["unread"]), ch["added"]), (["scratch.ts"], ["scratch.ts"], {}))


class TestHistory(RepoCase):
    def test_files_that_move_together_in_most_commits_are_coupled(self):
        for i in range(6):
            writes = [("src/plan.ts", f"v{i}\n")]
            if i != 3:
                writes.append(("src/entitlement.ts", f"v{i}\n"))      # 5 of 6
            if i < 2:
                writes.append(("src/rare.ts", f"v{i}\n"))             # 2 of 6
            self.commit(f"c{i}", *writes)
        commits = X.recent_commits(cwd=self.d)
        self.assertEqual(X.coupled(["src/plan.ts"], commits), [("src/plan.ts", "src/entitlement.ts", 5, 6)])

    def test_too_few_commits_say_nothing(self):
        for i in range(3):
            self.commit(f"c{i}", ("src/plan.ts", f"v{i}\n"), ("src/b.ts", f"v{i}\n"))
        self.assertEqual(X.coupled(["src/plan.ts"], X.recent_commits(cwd=self.d)), [])

    def test_a_sweeping_commit_is_not_evidence(self):
        self.commit("sweep", *[(f"src/f{i}.ts", "x\n") for i in range(60)])
        self.commit("small", ("src/f1.ts", "y\n"), ("src/f2.ts", "y\n"))
        self.commit("nothing")
        self.assertEqual(X.recent_commits(cwd=self.d), [["src/f1.ts", "src/f2.ts"], ["README.md"]])

    def test_history_that_cannot_be_read_is_none_not_empty(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertIsNone(X.recent_commits(cwd=plain))
            self.g("init", "-q", cwd=plain)
            self.assertIsNone(X.recent_commits(cwd=plain))      # no commits yet: no history
        self.assertEqual(X.recent_commits(cwd=self.d), [["README.md"]])
        with self.failing("log"):
            self.assertIsNone(X.recent_commits(cwd=self.d))
        self.assertEqual(X.coupled(["src/plan.ts"], None), [])   # the caller reports None; this does not crash

    def test_git_configuration_does_not_change_what_history_says(self):
        for key, val in (("log.showSignature", "true"), ("diff.renames", "false"), ("core.quotepath", "true"),
                         ("log.diffMerges", "on"), ("color.ui", "always"), ("diff.relative", "true")):
            self.g("config", key, val)
        self.commit("c", ("src/café.ts", "1\n"), ("src/b c.ts", "1\n"))
        self.assertEqual(X.recent_commits(cwd=self.d), [["src/b c.ts", "src/café.ts"], ["README.md"]])

    def test_a_name_that_is_not_ascii_couples(self):
        for i in range(6):
            self.commit(f"c{i}", ("src/café.ts", f"{i}\n"), ("src/b.ts", f"{i}\n"))
        commits = X.recent_commits(cwd=self.d)
        self.assertEqual(X.coupled(["src/café.ts"], commits), [("src/café.ts", "src/b.ts", 6, 6)])
        self.assertEqual(X.coupled(["src/b.ts"], commits), [("src/b.ts", "src/café.ts", 6, 6)])

    def test_coupling_follows_a_file_through_a_rename(self):
        for i in range(6):
            self.commit(f"c{i}", ("src/plan.ts", f"export const v = {i}\n" + "pad\n" * 30), ("src/ent.ts", f"{i}\n"))
        self.g("mv", "src/plan.ts", "src/plan-resolver.ts")
        self.commit("rename")
        commits = X.recent_commits(cwd=self.d)
        self.assertEqual(X.coupled(["src/plan-resolver.ts"], commits),
                         [("src/plan-resolver.ts", "src/ent.ts", 6, 7)])
        # a file created later under the old name is a different file
        self.commit("reuse the old name", ("src/plan.ts", "new\n"))
        commits = X.recent_commits(cwd=self.d)
        self.assertEqual([c for c in commits if "src/plan.ts" in c], [["src/plan.ts"]])
        self.assertEqual(X.coupled(["src/plan-resolver.ts"], commits)[0][1:], ("src/ent.ts", 6, 7))


class TestUsers(RepoCase):
    def test_importers_are_found_by_name_and_the_file_itself_is_not(self):
        self.commit("code",
                    ("src/lib/plan-resolver.ts", "export const x = 1\n"),
                    ("src/api/a.ts", "import { x } from '../lib/plan-resolver'\n"),
                    ("src/api/b.ts", 'import { x } from "@/lib/plan-resolver.ts"\n'),
                    ("src/api/c.ts", "// talks about the plan resolver in prose\n"),
                    ("tools/job.py", "from lib.plan_resolver import x\n"))
        users, unknown = X.users_of(["src/lib/plan-resolver.ts"], self.d)
        self.assertFalse(unknown)
        self.assertEqual(users, {"src/lib/plan-resolver.ts": ["src/api/a.ts", "src/api/b.ts"]})

    def test_python_imports_are_found(self):
        self.commit("code", ("lib/billing.py", "x = 1\n"), ("app/main.py", "from lib.billing import x\n"),
                    ("app/other.py", "import lib.billing\n"), ("app/prose.py", "# we import the billing data\n"))
        users, unknown = X.users_of(["lib/billing.py"], self.d)
        self.assertEqual((users, unknown), ({"lib/billing.py": ["app/main.py", "app/other.py"]}, False))

    def test_a_python_package_is_looked_up_by_its_directory_in_every_import_form(self):
        self.commit("code", ("lib/pay/__init__.py", "def charge(): pass\n"),
                    ("app/one.py", "from lib.pay import charge\n"),
                    ("app/two.py", "from lib import util, pay\n"),
                    ("app/three.py", "from lib import (\n    util,\n    pay,\n)\n"),
                    ("app/four.py", "from lib import (\n    pay as p\n)\n"),
                    ("app/five.py", "import os, lib.pay as pay\n"),
                    ("app/none.py", "payload = 1\nrepay = [\n    payload,\n]\n"),
                    ("web/list.ts", "const x = [\n  pay,\n]\n"))
        users, unknown = X.users_of(["lib/pay/__init__.py"], self.d)
        self.assertEqual((users, unknown), ({"lib/pay/__init__.py": [
            "app/five.py", "app/four.py", "app/one.py", "app/three.py", "app/two.py"]}, False))

    def test_an_index_file_is_looked_up_by_its_directory(self):
        self.commit("code", ("src/billing/index.ts", "export {}\n"), ("src/a.ts", "import x from './billing'\n"),
                    ("crate/billing/mod.rs", "pub fn f() {}\n"))
        self.assertEqual(X.users_of(["src/billing/index.ts"], self.d), ({"src/billing/index.ts": ["src/a.ts"]}, False))
        self.assertEqual(X.users_of(["crate/billing/mod.rs"], self.d), ({"crate/billing/mod.rs": ["src/a.ts"]}, True))
        self.assertEqual(X.users_of(["index.ts"], self.d), ({}, True))     # no directory to go by

    def test_names_with_more_than_one_dot(self):
        self.commit("code", ("web/billing.service.ts", "export const x = 1\n"),
                    ("web/a.ts", "import { x } from './billing.service.js'\n"),
                    ("web/b.ts", "import { x } from './billing.service'\n"),
                    ("web/c.ts", "import { x } from './billing.other'\n"),
                    ("web/types.d.ts", "export type T = 1\n"), ("web/d.ts", "import type { T } from './types'\n"))
        self.assertEqual(X.users_of(["web/billing.service.ts"], self.d),
                         ({"web/billing.service.ts": ["web/a.ts", "web/b.ts"]}, False))
        self.assertEqual(X.users_of(["web/types.d.ts"], self.d), ({"web/types.d.ts": ["web/d.ts"]}, False))

    def test_short_and_unusual_names_are_looked_up(self):
        self.commit("code", ("web/x.ts", "export const y = 1\n"), ("web/usesx.ts", "import { y } from './x'\n"),
                    ("web/chart.ts", "const axis = 'x'\n"),
                    ("web/routes/+page.ts", "export const z = 1\n"), ("web/t.ts", 'import { z } from "./routes/+page"\n'),
                    ("web/my file.ts", "export {}\n"), ("web/s.ts", "import './my file'\n"),
                    ("web/[id].ts", "export {}\n"), ("web/i.ts", "import './[id]'\nimport './i'\nimport './d'\n"))
        self.assertEqual(X.users_of(["web/x.ts", "web/routes/+page.ts", "web/my file.ts", "web/[id].ts"], self.d),
                         ({"web/x.ts": ["web/usesx.ts"], "web/routes/+page.ts": ["web/t.ts"],
                           "web/my file.ts": ["web/s.ts"], "web/[id].ts": ["web/i.ts"]}, False))

    def test_a_name_that_cannot_be_searched_for_makes_the_reach_unknown(self):
        self.commit("code", ("web/it's.ts", "export {}\n"), ("web/a.ts", "import \"./it's\"\n"))
        self.assertEqual(X.users_of(["web/it's.ts"], self.d), ({}, True))

    def test_imports_in_backticks(self):
        self.commit("code", ("web/dyn.ts", "export const q = 1\n"), ("web/e.ts", "const m = await import(`./dyn`)\n"))
        self.assertEqual(X.users_of(["web/dyn.ts"], self.d), ({"web/dyn.ts": ["web/e.ts"]}, False))

    def test_files_that_are_not_code_are_looked_up_by_their_whole_name(self):
        self.commit("code", ("docs/guide.md", "x\n"), ("src/a.ts", "see 'guide'\n"),
                    ("web/config.json", "{}\n"), ("web/c.ts", "import cfg from './config.json'\n"),
                    ("web/config.ts", "export {}\n"), ("web/n.ts", "import cfg from './config'\n"),
                    ("web/styles.css", "a{}\n"), ("web/d.tsx", "import './styles.css?inline'\n"),
                    ("web/logo.png", b"\x89PNG\0"), ("web/e.tsx", 'const i = <img src="/logo.png" />\n'))
        self.assertEqual(X.users_of(["docs/guide.md"], self.d), ({}, False))
        self.assertEqual(X.users_of(["web/config.json", "web/styles.css", "web/logo.png"], self.d),
                         ({"web/config.json": ["web/c.ts"], "web/styles.css": ["web/d.tsx"],
                           "web/logo.png": ["web/e.tsx"]}, False))

    def test_languages_the_search_cannot_express_are_unknown_not_unused(self):
        self.commit("code",
                    ("billing/charge.go", "package billing\n"), ("cmd/main.go", 'import "example.com/app/billing"\n'),
                    ("src/billing.rs", "pub fn charge() {}\n"), ("src/main.rs", "mod billing;\nuse crate::billing::charge;\n"),
                    ("App/Billing.cs", "namespace App { class Billing {} }\n"), ("App/Use.cs", "using App;\n"),
                    ("Sources/Billing.swift", "struct Billing {}\n"), ("src/Billing.php", "<?php namespace App;\n"),
                    ("lib/billing.rb", "x\n"), ("j/Billing.java", "x\n"), ("j/Billing.kt", "x\n"),
                    ("c/billing.c", "x\n"), ("c/billing.h", "x\n"), ("scripts/deploy.sh", "x\n"),
                    ("bin/tool", "#!/usr/bin/env python3\nprint(1)\n"), ("Makefile", "all:\n"))
        for f in ("billing/charge.go", "src/billing.rs", "App/Billing.cs", "Sources/Billing.swift",
                  "src/Billing.php", "lib/billing.rb", "j/Billing.java", "j/Billing.kt", "c/billing.c",
                  "c/billing.h", "scripts/deploy.sh", "bin/tool", "bin/gone", "bin"):
            with self.subTest(file=f):
                self.assertTrue(X.users_of([f], self.d)[1])
        self.assertEqual(X.users_of(["Makefile"], self.d), ({}, False))
        self.assertEqual(X.users_of([], self.d), ({}, False))

    def test_asked_for_writing_a_language_the_search_cannot_express_is_not_unknown(self):
        self.commit("code", ("scripts/deploy.sh", "x\n"), ("tools/build.go", "package main\n"),
                    ("README.md", "Ship with `scripts/deploy.sh`, build with `go run tools/build.go`.\n"))
        both = ["scripts/deploy.sh", "tools/build.go"]
        found = {"scripts/deploy.sh": ["README.md"], "tools/build.go": ["README.md"]}
        self.assertEqual(X.users_of(both, self.d), (found, True))                # code users stay unknown
        self.assertEqual(X.users_of(both, self.d, writing=True), (found, False))
        self.assertEqual(X.users_of(["it's.sh"], self.d, writing=True), ({}, True))     # no name to search for
        self.assertEqual(X.users_of(both, self.d, timeout=0.000001, writing=True), ({}, True))

    def test_asked_for_writing_such_a_file_is_found_by_its_whole_name_not_its_stem(self):
        # Writing that names another file of the same stem does not name this one.
        self.commit("code", ("cmd/main.go", "package main\n"), ("scripts/deploy.sh", "x\n"),
                    ("README.md", "Start at `src/main.ts`. Run `deploy`, or `scripts/deploy.py`.\nimport main\n"),
                    ("docs/run.md", "Run `go run cmd/main.go`, then `./scripts/deploy.sh`.\n"))
        self.assertEqual(X.users_of(["cmd/main.go", "scripts/deploy.sh"], self.d, writing=True),
                         ({"cmd/main.go": ["docs/run.md"], "scripts/deploy.sh": ["docs/run.md"]}, False))

    def test_writing_that_names_a_namesake_in_another_directory_does_not_name_the_change(self):
        # Seen on a real run: a plan named platform/src/app/api/resume/refine/route.test.ts and was
        # put on the checker's list for a change to .../webhooks/razorpay/route.test.ts.
        ours = "platform/src/app/api/webhooks/razorpay/route.test.ts"
        self.commit("code", (ours, "x\n"), ("platform/src/app/api/resume/refine/route.test.ts", "x\n"),
                    ("docs/plan.md", "Run `platform/src/app/api/resume/refine/route.test.ts` first.\n"),
                    ("docs/short.md", "Covered by `src/app/api/webhooks/razorpay/route.test.ts`.\n"),
                    ("docs/dot.md", "Tests: `./platform/src/app/api/webhooks/razorpay/route.test.ts`.\n"),
                    ("docs/bare.md", "See `route.test.ts`.\n"),
                    ("docs/both.md", "`resume/refine/route.test.ts`, then `razorpay/route.test.ts`.\n"))
        want = {ours: ["docs/bare.md", "docs/both.md", "docs/dot.md", "docs/short.md"]}
        self.assertEqual(X.users_of([ours], self.d), (want, False))
        self.assertEqual(X.users_of([ours], self.d, writing=True), (want, False))
        # called from below the repository's top, the changed path lacks the prefix the writing has
        here = os.path.relpath(ours, "platform")
        self.assertEqual(X.users_of([here], os.path.join(self.d, "platform"), writing=True),
                         ({here: ["../docs/bare.md", "../docs/both.md", "../docs/dot.md", "../docs/short.md"]}, False))

    def test_writing_that_names_an_index_file_by_its_folder_names_it(self):
        # index.d.ts and index.ts are looked for by their folder's name: writing that names the
        # folder (types/s3) names them; another folder of that name does not.
        self.commit("code", ("types/s3/index.d.ts", "export {}\n"), ("src/lib/s3/index.ts", "export {}\n"),
                    ("docs/a.md", "See `types/s3` and `src/lib/s3`.\n"),
                    ("docs/b.md", "See `types/s3`.\n"),
                    ("docs/c.md", "See `other/s3`.\n"))
        self.assertEqual(X.users_of(["types/s3/index.d.ts", "src/lib/s3/index.ts"], self.d, writing=True),
                         ({"types/s3/index.d.ts": ["docs/a.md", "docs/b.md"], "src/lib/s3/index.ts": ["docs/a.md"]},
                          False))

    def test_writing_beside_the_change_names_it_when_called_from_below_the_top(self):
        ours = "platform/src/app/webhooks/route.ts"
        self.commit("code", (ours, "x\n"), ("platform/src/app/resume/route.ts", "x\n"),
                    ("platform/docs/a.md", "See `src/app/webhooks/route.ts` and `../src/app/webhooks/route.ts`.\n"),
                    ("platform/docs/b.md", "See `src/app/resume/route.ts`.\n"))
        here = os.path.relpath(ours, "platform")
        self.assertEqual(X.users_of([here], os.path.join(self.d, "platform"), writing=True),
                         ({here: ["docs/a.md"]}, False))

    def test_writing_that_names_a_top_level_file_by_an_absolute_path_names_it(self):
        self.commit("code", ("package.json", "{}\n"),
                    ("README.md", "Edit `/home/me/repo/package.json` or `~/repo/package.json`.\n"),
                    ("docs/other.md", "Edit `platform/package.json`.\n"))
        self.assertEqual(X.users_of(["package.json"], self.d, writing=True), ({"package.json": ["README.md"]}, False))

    def test_a_query_or_hash_in_prose_before_the_path_does_not_hide_its_directories(self):
        ours = "platform/src/app/api/webhooks/razorpay/route.ts"
        self.commit("code", (ours, "x\n"),
                    ("docs/q.md", "`Why? see resume/refine/route.ts`\n"),
                    ("docs/hash.md", "`# step: resume/refine/route.ts`\n"),
                    ("docs/ours.md", "`see razorpay/route.ts?x=1#top`\n"))
        self.assertEqual(X.users_of([ours], self.d, writing=True), ({ours: ["docs/ours.md"]}, False))

    def test_writing_names_a_module_after_from_or_import_only_as_code_and_by_its_own_package(self):
        # English ("comes from route to") is not an import; a dotted path names the file only
        # when its packages are the file's.
        self.commit("code", ("src/lib/s3.py", "x = 1\n"), ("app/route.ts", "x\n"),
                    ("docs/prose.md", "Data comes from route to handler.\n"),
                    ("docs/pydot.md", "    from app.other import s3\n"),
                    ("docs/pyok.md", "    from lib import s3\n"),
                    ("docs/pyok2.md", "    from src.lib.s3 import x\n"),
                    ("docs/pyok3.md", "    import s3\n"))
        self.assertEqual(X.users_of(["src/lib/s3.py", "app/route.ts"], self.d, writing=True),
                         ({"src/lib/s3.py": ["docs/pyok.md", "docs/pyok2.md", "docs/pyok3.md"]}, False))

    def test_code_still_finds_its_users_through_aliases_and_relative_imports(self):
        # An import's directories need not be the file's: @/ and ~/ and $lib name a root, and a
        # bundler alias can rename a directory. Code is matched by its last segment as before.
        self.commit("code", ("src/lib/s3.ts", "export {}\n"),
                    ("src/app/a.ts", "import s from '@/lib/s3'\n"),
                    ("src/app/deep/b.ts", "import s from '../../lib/s3'\n"),
                    ("src/app/c.ts", "import s from 'Storage/s3'\n"))
        self.assertEqual(X.users_of(["src/lib/s3.ts"], self.d),
                         ({"src/lib/s3.ts": ["src/app/a.ts", "src/app/c.ts", "src/app/deep/b.ts"]}, False))

    def test_a_name_used_everywhere_makes_the_reach_unknown(self):
        self.commit("code", ("src/util.ts", "export {}\n"), ("src/rare.ts", "export {}\n"),
                    ("src/r.ts", "import x from './rare'\n"),
                    *[(f"src/u{i}.ts", "import x from './util'\n") for i in range(X.MAX_USERS + 1)])
        users, unknown = X.users_of(["src/util.ts", "src/rare.ts"], self.d)
        self.assertEqual((users, unknown), ({"src/rare.ts": ["src/r.ts"]}, True))

    def test_a_lookup_that_fails_or_runs_out_of_time_is_unknown(self):
        self.commit("code", ("src/a.ts", "export {}\n"), ("src/b.ts", "import './a'\n"))
        files = ["src/a.ts"] + [f"src/file{i}.ts" for i in range(400)]
        self.assertEqual(X.users_of(files, self.d), ({"src/a.ts": ["src/b.ts"]}, False))
        t = time.time()
        self.assertEqual(X.users_of(files, self.d, timeout=0.000001), ({}, True))
        self.assertLess(time.time() - t, 5)
        with mock.patch.object(X, "_run", return_value=(2, "")):
            self.assertEqual(X.users_of(["src/a.ts"], self.d), ({}, True))
        with mock.patch.object(X, "_run", return_value=(None, "")):
            self.assertEqual(X.users_of(["src/a.ts"], self.d), ({}, True))
        self.corrupt_index()     # git then searches the work tree without its index, or fails
        users, unknown = X.users_of(["src/a.ts"], self.d)
        self.assertTrue(unknown or users == {"src/a.ts": ["src/b.ts"]}, (users, unknown))
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(X.users_of(["src/a.ts"], plain), ({}, True))

    def test_a_user_that_is_not_tracked_yet_is_still_a_user(self):
        self.commit("code", ("src/a.ts", "export {}\n"))
        self.write("src/new.ts", "import './a'\n")
        self.write(".eaos/T-1/notes.ts", "import './a'\n")
        self.assertEqual(X.users_of(["src/a.ts"], self.d), ({"src/a.ts": ["src/new.ts"]}, False))

    def test_a_line_that_is_not_utf8_is_still_searched(self):
        self.commit("code", ("src/plan.ts", "export {}\n"), ("src/a.ts", b"import x from './caf\xe9/plan'\n"),
                    ("src/café.ts", "export {}\n"), ("src/b.ts", "import './café'\n"))
        for locale in ("en_US.UTF-8", "C"):
            with self.subTest(locale=locale), mock.patch.dict(os.environ, {"LC_ALL": locale, "LANG": locale}):
                self.assertEqual(X.users_of(["src/plan.ts", "src/café.ts"], self.d),
                                 ({"src/plan.ts": ["src/a.ts"], "src/café.ts": ["src/b.ts"]}, False))

    def test_git_configuration_does_not_change_what_is_found(self):
        for key, val in (("grep.lineNumber", "true"), ("grep.column", "true"), ("color.grep", "always"),
                         ("color.ui", "always"), ("grep.patternType", "fixed"), ("grep.fullName", "true"),
                         ("grep.extendedRegexp", "false")):
            self.g("config", key, val)
        self.commit("code", ("src/a.ts", "export {}\n"), ("src/b.ts", "import './a'\n"))
        self.assertEqual(X.users_of(["src/a.ts"], self.d), ({"src/a.ts": ["src/b.ts"]}, False))
        self.assertEqual(X.users_of(["a.ts"], os.path.join(self.d, "src")), ({"a.ts": ["b.ts"]}, False))

    def test_a_very_long_line_is_matched_by_name_alone(self):
        self.commit("code", ("src/a.ts", "export {}\n"), ("dist/min.js", "x;" * 2000 + "require('./a');\n"))
        self.assertEqual(X.users_of(["src/a.ts"], self.d), ({"src/a.ts": ["dist/min.js"]}, False))


class TestRearranged(RepoCase):
    """The task's work may sit where change() does not look: on another branch, in the stash,
    behind an ignore rule. Whatever says the tree was rearranged since the start is a reason."""

    def setUp(self):
        super().setUp()
        self.commit("code", ("src/a.ts", "one\n"))
        self.branch = X.git("branch", "--show-current", cwd=self.d).strip()
        self.base = X.baseline(self.d)

    def said(self, changed=()):
        return X.rearranged(self.base, changed, self.d)

    def test_the_start_is_recorded_in_the_same_baseline(self):
        self.assertEqual((self.base["branch"], self.base["heads"], self.base["stash"]), (self.branch, {}, []))
        self.assertRegex(self.base["exclude"] or "", r"^[0-9a-f]{64}$|^$")

    def test_work_and_commits_on_the_same_branch_are_not_a_rearrangement(self):
        self.assertEqual(self.said(), [])
        self.commit("work", ("src/a.ts", "two\n"))
        self.write("src/new.ts", "fresh\n")
        self.assertEqual(self.said(["src/a.ts", "src/new.ts"]), [])
        self.g("branch", "marker", "HEAD~1")                    # a new name for a commit that was already there
        self.assertEqual(self.said(), [])
        self.g("branch", "backup")                              # and one for the task's own commit, in plain sight
        self.assertEqual(self.said(), [])

    def test_another_branch_at_finish(self):
        self.g("checkout", "-q", "-b", "side")
        self.assertEqual(self.said(), [f"the branch changed during the task ({self.branch} -> side)"])
        self.g("checkout", "-q", "--detach")
        self.assertEqual(self.said()[0], f"the branch changed during the task ({self.branch} -> detached HEAD)")

    def test_work_committed_on_a_side_branch_and_the_branch_switched_back(self):
        self.g("checkout", "-q", "-b", "side")
        self.commit("the work, put aside", ("src/hidden.ts", "x\n"))
        self.g("checkout", "-q", self.branch)
        self.assertEqual(X.change(self.base, self.d)["files"], [])              # the change is not in sight
        self.assertEqual(self.said(), ["another branch moved during the task (side)"])

    def test_work_put_in_the_stash(self):
        self.write("src/a.ts", "two\n")
        self.write("src/hidden.ts", "x\n")
        self.g("stash", "push", "-u", "-q")
        self.assertEqual(X.change(self.base, self.d)["files"], [])
        self.assertEqual(self.said(), ["the stash holds an entry made during the task"])
        self.g("stash", "pop", "-q")
        self.assertEqual(self.said(), [])

    def test_a_stash_that_was_already_there_is_not_the_tasks(self):
        self.write("src/a.ts", "older\n")
        self.g("stash", "push", "-q")
        self.write("src/a.ts", "newer\n")
        self.g("stash", "push", "-q")
        base = X.baseline(self.d)
        self.assertEqual(len(base["stash"]), 2)
        self.assertEqual(X.rearranged(base, (), self.d), [])
        self.g("stash", "drop", "-q")                           # the older one is on top now: it was there
        self.assertEqual(X.rearranged(base, (), self.d), [])
        self.write("src/a.ts", "the task's\n")
        self.g("stash", "push", "-q")                           # one dropped, one pushed: as many as before
        self.assertEqual(X.rearranged(base, (), self.d), ["the stash holds an entry made during the task"])

    def test_an_ignore_file_that_changed(self):
        # an ignore file that hides nobody's work says nothing (2026-12-07): only what it hides counts
        self.assertEqual(self.said([".gitignore", "src/a.ts", "pkg/.gitignore"]), [])
        with open(os.path.join(self.d, ".git", "info", "exclude"), "a") as f:
            f.write("src/hidden.ts\n")
        self.write("src/hidden.ts", "x\n")
        self.assertEqual(X.change(self.base, self.d)["files"], [])
        self.assertEqual(self.said(), [".git/info/exclude changed during the task"])

    def test_an_ignore_file_that_hides_work_and_not_only_tool_output(self):
        self.write(".gitignore", "__pycache__/\n*.db\nsrc/hid*.ts\n")
        self.write("__pycache__/m.cpython-313.pyc", "x")
        self.write("links.db", "x")
        self.assertEqual(self.said([".gitignore"]), [])         # tool output only
        self.write("src/hid1.ts", "work\n")
        self.assertEqual(self.said([".gitignore", "pkg/.gitignore"]),
                         ["an ignore file changed during the task (.gitignore, pkg/.gitignore) and hides src/hid1.ts"])

    def test_could_not_look_is_a_reason_too(self):
        with self.failing("for-each-ref"):
            self.assertEqual(self.said(), ["the branch and the stash could not be compared with the start of the task"])
            lost = X.baseline(self.d)
        self.assertEqual((lost["branch"], lost["heads"], lost["stash"]), (None, None, None))
        self.assertEqual(X.rearranged(lost, (), self.d),
                         ["the branch and the stash could not be compared with the start of the task"])
        old = {k: v for k, v in self.base.items() if k not in ("branch", "heads", "stash", "exclude")}
        self.assertEqual(X.rearranged(old, (), self.d),         # a baseline taken before these were recorded
                         ["the branch, the stash and .git/info/exclude could not be compared with the start of the task"])

    def test_outside_a_repository_there_is_nothing_to_rearrange(self):
        with tempfile.TemporaryDirectory() as plain:
            base = X.baseline(plain)
            self.assertEqual(X.rearranged(base, (), plain), [])
        self.assertEqual(X.rearranged(None, (), self.d)[0][:10], "the branch")

    def test_a_detached_head_and_a_repository_with_no_commit(self):
        self.g("checkout", "-q", "--detach")
        base = X.baseline(self.d)
        self.assertEqual((base["branch"], sorted(base["heads"])), ("", [self.branch]))
        self.assertEqual(X.rearranged(base, (), self.d), [])
        self.commit("work on no branch", ("src/a.ts", "two\n"))
        self.assertEqual(X.rearranged(base, (), self.d), [])
        with tempfile.TemporaryDirectory() as fresh:
            self.g("init", "-q", cwd=fresh)
            base = X.baseline(fresh)
            self.assertEqual((bool(base["branch"]), base["heads"], base["stash"]), (True, {}, []))
            self.assertEqual(X.rearranged(base, (), fresh), [])

    def test_many_branches_are_kept_as_one_hash(self):
        with mock.patch.object(X, "MAX_HEADS", 2):
            for name in ("b1", "b2", "b3"):
                self.g("branch", name)
            base = X.baseline(self.d)
            self.assertRegex(base["heads"], r"^[0-9a-f]{64}$")
            self.assertEqual(X.rearranged(base, (), self.d), [])
            self.g("checkout", "-q", "b2")
            self.commit("aside", ("src/hidden.ts", "x\n"))
            self.g("checkout", "-q", self.branch)
            self.assertEqual(X.rearranged(base, (), self.d), ["another branch moved during the task"])


class TestTrackedText(RepoCase):
    def test_tracked_text_reads_tracked_files_only(self):
        self.commit("code", ("src/a.ts", "tracked\n"), ("src/l.ts", b"// caf\xe9\n"), ("img.png", b"\x89PNG\0\0"))
        self.write("untracked.ts", "no\n")
        self.write(".eaos/x.ts", "no\n")
        text = X.tracked_text(self.d)
        self.assertEqual(text.get("src/a.ts"), "tracked\n")
        self.assertEqual(text.get("src/l.ts"), "// caf�\n")
        self.assertEqual(sorted(text), ["README.md", "src/a.ts", "src/l.ts"])
        self.assertEqual((text.partial, text.skipped), (False, []))

    def test_a_partial_read_says_so(self):
        self.commit("code", ("src/a.ts", "tracked\n"), ("src/big.ts", "x" * 500))
        text = X.tracked_text(self.d, max_bytes=100)
        self.assertEqual((sorted(text), text.partial, text.skipped), (["README.md", "src/a.ts"], True, ["src/big.ts"]))
        text = X.tracked_text(self.d, limit=2)
        self.assertEqual((len(text), text.partial, len(text.skipped)), (2, True, 1))
        with self.failing("ls-files"):
            text = X.tracked_text(self.d)
        self.assertEqual((dict(text), text.partial), ({}, True))
        with tempfile.TemporaryDirectory() as plain:
            self.assertTrue(X.tracked_text(plain).partial)

    def test_the_whole_read_has_a_cap_and_what_is_past_it_is_skipped_by_name(self):
        self.assertEqual(X.MAX_TEXT_BYTES, 64 * 1024 * 1024)
        self.commit("code", ("a.ts", "a" * 40), ("b.ts", "b" * 40), ("c.ts", "c" * 40), ("d.ts", "d\n"),
                    ("img.png", b"\x89PNG\0\0"))
        os.remove(os.path.join(self.d, "README.md"))            # tracked, gone from the work tree
        os.symlink("a.ts", os.path.join(self.d, "z-link.ts"))
        self.g("add", "z-link.ts")
        text = X.tracked_text(self.d, max_total=100)
        self.assertEqual((sorted(text), text.partial), (["a.ts", "b.ts"], True))
        self.assertEqual(text.skipped, ["c.ts", "d.ts", "img.png"])     # every regular file not read, nothing else
        whole = X.tracked_text(self.d, max_total=122)           # exactly what there is: nothing is skipped
        self.assertEqual((sorted(whole), whole.partial, whole.skipped), (["a.ts", "b.ts", "c.ts", "d.ts"], False, []))

    def test_no_more_than_the_cap_is_ever_held(self):
        self.commit("code", ("a.ts", "a" * 40), ("b.ts", "b" * 40))
        real = os.lstat

        def small(path, *a, **kw):                              # b.ts grew after it was measured
            st = real(path, *a, **kw)
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid, 10,
                                   st.st_atime, st.st_mtime, st.st_ctime)) if str(path).endswith("b.ts") else st
        with mock.patch.object(X.os, "lstat", side_effect=small):
            text = X.tracked_text(self.d, max_total=60)
        self.assertEqual((sorted(text), text.partial, text.skipped), (["README.md", "a.ts"], True, ["b.ts"]))


class TestIsGit(RepoCase):
    def test_only_a_work_tree_is_a_repository(self):
        self.assertTrue(X.is_git(self.d))
        self.assertFalse(X.is_git(os.path.join(self.d, ".git")))
        with tempfile.TemporaryDirectory() as plain:
            self.assertFalse(X.is_git(plain))

    def test_git_output_is_text_whatever_the_bytes(self):
        self.commit("code", ("src/café.ts", "x\n"))
        self.assertIn("src/café.ts", X.git("ls-files", cwd=self.d).split("\n"))
        self.assertIsNone(X.git("no-such-command", cwd=self.d))


class TestTiedByConvention(RepoCase):
    def setUp(self):
        super().setUp()
        self.commit("a route",
                    ("app/dash/page.tsx", "export { default } from './view'\n"),
                    ("app/dash/view.tsx", "export default 1\n"),
                    ("app/dash/loading.tsx", "export default 2\n"),
                    ("app/dash/error.tsx", "export default 3\n"),
                    ("lib/card.tsx", "export const Card = 1\n"),
                    ("lib/card.stories.tsx", "export default {}\n"),
                    ("lib/loading.tsx", "export const spinner = 1\n"),
                    ("lib/other.tsx", "export const other = 1\n"))

    def tied(self, *files):
        return [(p, f) for p, f, _why in X.tied_by_convention(list(files), cwd=self.d)]

    def test_a_routes_loading_skeleton_is_tied_to_any_file_of_that_route(self):
        got = X.tied_by_convention(["app/dash/view.tsx"], cwd=self.d)
        self.assertEqual([(p, f) for p, f, _ in got], [("app/dash/loading.tsx", "app/dash/view.tsx")])
        self.assertIn("loading skeleton of this route", got[0][2])

    def test_a_tied_file_that_is_itself_among_the_files_is_not_listed(self):
        self.assertEqual(self.tied("app/dash/view.tsx", "app/dash/loading.tsx"), [])

    def test_a_file_called_loading_where_there_is_no_page_is_tied_to_nothing(self):
        self.assertEqual(self.tied("lib/other.tsx"), [])

    def test_stories_are_tied_to_the_component_they_render(self):
        got = X.tied_by_convention(["lib/card.tsx"], cwd=self.d)
        self.assertEqual([(p, f) for p, f, _ in got], [("lib/card.stories.tsx", "lib/card.tsx")])
        self.assertIn("the stories of card.tsx", got[0][2])
        self.assertEqual(self.tied("lib/card.stories.tsx"), [])

    def test_a_file_the_framework_finds_by_name_is_told_from_one_that_only_has_the_name(self):
        self.assertTrue(X.framework_entry("app/dash/loading.tsx", cwd=self.d))
        self.assertTrue(X.framework_entry("app/dash/page.tsx", cwd=self.d))
        self.assertTrue(X.framework_entry("src/app/(group)/layout.tsx", cwd=self.d))   # below app/, no page beside
        self.assertFalse(X.framework_entry("lib/loading.tsx", cwd=self.d))
        self.assertFalse(X.framework_entry("app/dash/view.tsx", cwd=self.d))

    def test_each_tied_file_is_listed_once_and_a_missing_directory_ties_nothing(self):
        self.assertEqual(self.tied("app/dash/view.tsx", "app/dash/page.tsx"),
                         [("app/dash/loading.tsx", "app/dash/view.tsx")])
        self.assertEqual(self.tied("gone/away.tsx"), [])


class TestWorktreeTree(RepoCase):
    def status(self):
        return subprocess.run(["git", "status", "--porcelain=v2"], cwd=self.d, capture_output=True, text=True).stdout

    def test_two_trees_say_what_changed_between_them_and_nothing_is_touched(self):
        self.commit("code", ("src/a.ts", "1\n"), ("src/b.ts", "1\n"))
        self.write("src/a.ts", "2\n")                  # a tracked change, not staged
        self.write(".eaos/T-001/state.json", "{}")      # the runtime's own directory is never in it
        before = self.status()
        first = X.worktree_tree(self.d)
        self.assertEqual(self.status(), before)         # the index and the files are as they were
        self.write("src/b.ts", "2\n")
        self.write("src/new.ts", "1\n")                # untracked
        self.write(".eaos/T-001/state.json", '{"x": 1}')
        second = X.worktree_tree(self.d)
        self.assertEqual(X.changed_between(first, second, cwd=self.d), ["src/b.ts", "src/new.ts"])
        self.assertEqual(X.changed_between(first, first, cwd=self.d), [])
        self.assertFalse([n for n in os.listdir(os.path.join(self.d, ".git")) if n.startswith("eaos-index")])

    def test_what_cannot_be_told_is_none(self):
        self.assertIsNone(X.changed_between(None, "abc", cwd=self.d))
        self.assertIsNone(X.changed_between("0" * 40, "1" * 40, cwd=self.d))
        plain = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(plain, ignore_errors=True))
        self.assertIsNone(X.worktree_tree(plain))


if __name__ == "__main__":
    unittest.main()
