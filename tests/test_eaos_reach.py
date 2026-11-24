#!/usr/bin/env python3
"""test_eaos_reach.py — unit tests for eaos/runtime/eaos_reach.py, against throwaway git repos."""
import importlib.util
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_reach", os.path.join(ROOT, "eaos", "runtime", "eaos_reach.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.realpath(self.tmp.name)
        self.g("init", "-q")
        self.write("README.md", "hi\n")
        self.commit("init")

    def tearDown(self):
        self.tmp.cleanup()

    def g(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.d,
                       check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.d, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def commit(self, msg, *writes):
        for path, text in writes:
            self.write(path, text)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg, "--allow-empty")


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

    def test_files_already_dirty_at_the_start_are_not_the_tasks_work(self):
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        self.write("scratch.txt", "not mine\n")
        base = X.baseline(self.d)
        self.assertEqual(sorted(base["dirty"]), ["scratch.txt", "src/a.ts"])
        self.write("src/b.ts", "mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/b.ts"])

    def test_a_dirty_file_the_task_then_edits_does_count(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        base = X.baseline(self.d)
        self.write("src/a.ts", "someone else's edit\nand mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/a.ts"])

    def test_work_committed_during_the_task_still_counts(self):
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.commit("task work", ("src/a.ts", "one\ntwo\n"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts"], {"src/a.ts": ["two"]}))

    def test_eaos_state_and_the_rules_file_are_never_the_change(self):
        base = X.baseline(self.d)
        self.write(".eaos/T-001/state.json", "{}")
        self.write("eaos.rules.json", "{}")
        self.assertEqual(X.change(base, self.d)["files"], [])

    def test_a_deleted_file_is_a_changed_file(self):
        self.commit("code", ("src/a.ts", "one\ntwo\n"))
        base = X.baseline(self.d)
        os.remove(os.path.join(self.d, "src/a.ts"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["lines"]), (["src/a.ts"], 2))

    def test_no_baseline_means_everything_that_differs_from_head(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "two\n")
        self.assertEqual(X.change(None, self.d)["files"], ["src/a.ts"])

    def test_outside_a_git_repository_nothing_is_claimed(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(X.change(X.baseline(plain), plain),
                             {"git": False, "files": [], "added": {}, "lines": 0})
            self.assertEqual(X.baseline(plain), {"head": None, "dirty": {}})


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
        self.assertEqual([c for c in X.recent_commits(cwd=self.d) if len(c) > 50], [])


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
                    ("app/other.py", "import lib.billing\n"))
        users, _ = X.users_of(["lib/billing.py"], self.d)
        self.assertEqual(users, {"lib/billing.py": ["app/main.py", "app/other.py"]})

    def test_an_index_file_is_looked_up_by_its_directory(self):
        self.commit("code", ("src/billing/index.ts", "export {}\n"), ("src/a.ts", "import x from './billing'\n"))
        self.assertEqual(X.users_of(["src/billing/index.ts"], self.d)[0], {"src/billing/index.ts": ["src/a.ts"]})

    def test_files_that_are_not_code_are_not_looked_up(self):
        self.commit("code", ("docs/guide.md", "x\n"), ("src/a.ts", "see 'guide'\n"))
        self.assertEqual(X.users_of(["docs/guide.md"], self.d), ({}, False))

    def test_a_name_used_everywhere_makes_the_reach_unknown(self):
        self.commit("code", ("src/util.ts", "export {}\n"),
                    *[(f"src/u{i}.ts", "import x from './util'\n") for i in range(X.MAX_USERS + 1)])
        users, unknown = X.users_of(["src/util.ts"], self.d)
        self.assertEqual((users, unknown), ({}, True))

    def test_tracked_text_reads_tracked_files_only(self):
        self.commit("code", ("src/a.ts", "tracked\n"))
        self.write("untracked.ts", "no\n")
        text = X.tracked_text(self.d)
        self.assertEqual(text.get("src/a.ts"), "tracked\n")
        self.assertNotIn("untracked.ts", text)


if __name__ == "__main__":
    unittest.main()
