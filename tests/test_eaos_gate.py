#!/usr/bin/env python3
"""test_eaos_gate.py — the two runtime calls, the rules file and learned rules, through the CLI.

Every test runs the real `eaos` in a throwaway git repository, with the user-level rules file
pointed at a temp directory so the developer's own ~/.eaos is never read or written.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

EAOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime", "eaos")


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.path.join(os.path.realpath(self.tmp.name), "repo")
        os.makedirs(self.cwd)
        self.env = dict(os.environ, EAOS_USER_HOME=os.path.join(self.tmp.name, "userhome"))
        self.env.pop("EAOS_SESSION_ID", None)
        self.git("init", "-q")
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"}}))
        self.write("src/plan.ts", "export const plan = 1\n")
        self.write("src/user.ts", "import { plan } from './plan'\n")
        self.write("src/lonely.ts", "export const alone = 1\n")
        self.write("src/other.ts", "export const other = 1\n")
        self.commit("init")
        self.eaos("init")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.cwd,
                       check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.cwd, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def eaos(self, *args):
        r = subprocess.run([sys.executable, EAOS, *args], cwd=self.cwd, env=self.env,
                           capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def start(self, *extra, paths="src/lonely.ts"):
        rc, out, err = self.eaos("task", "new", "a task", "--brief", "--paths", paths,
                                 "--criterion", "AC-1: it works", *extra)
        self.assertEqual(rc, 0, out + err)
        return out

    def state(self, tid="T-001"):
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json")) as f:
            return json.load(f)

    def rules(self):
        with open(os.path.join(self.cwd, "eaos.rules.json")) as f:
            return json.load(f)

    def set_rules(self, **parts):
        data = self.rules() if os.path.isfile(os.path.join(self.cwd, "eaos.rules.json")) else {
            "checks": [{"name": "lint", "category": "lint", "cmd": "true"},
                       {"name": "test", "category": "test", "cmd": "true"}]}
        data.update(parts)
        self.write("eaos.rules.json", json.dumps(data))

    def finish(self, *extra, tid="T-001"):
        return self.eaos("finish", tid, *extra)

    def answer_checker(self, tid="T-001"):
        for p in self.state(tid)["gate"]["checker"]["places"]:
            self.eaos("verify", tid, "--criterion", p["id"], "--verdict", "verified",
                      "--evidence", "unaffected: reads the value only")
        self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        self.eaos("verify", tid, "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")

    OK = "AC-1=verified: lint and test ran through the gate"


class TestStartCall(GateCase):
    def test_it_prints_the_id_alone_then_what_applies(self):
        out = self.start()
        lines = out.splitlines()
        self.assertEqual(lines[0], "T-001")
        self.assertEqual([ln for ln in lines if ln.startswith("T-")], ["T-001"])   # the hook binds on this
        self.assertIn("drafted eaos.rules.json: 2 check(s)", out)
        self.assertIn("tree: clean", out)
        self.assertIn("planned: src/lonely.ts", out)
        self.assertIn("gate will run: lint, test", out)
        self.assertEqual(lines[-1], "when done: eaos finish T-001")
        st = self.state()
        self.assertTrue(st["gate"]["on"])
        self.assertEqual((st["paths"], st["criteria_ids"], st["criteria_text"]),
                         (["src/lonely.ts"], ["AC-1"], {"AC-1": "it works"}))

    def test_the_rules_file_is_drafted_once_and_never_overwritten(self):
        self.start()
        self.set_rules(checks=[{"name": "mine", "category": "lint", "cmd": "true"}])
        self.eaos("task", "new", "second", "--brief", "--paths", "src/other.ts", "--criterion", "AC-1: ok")
        self.assertEqual([c["name"] for c in self.rules()["checks"]], ["mine"])

    def test_it_shows_taught_couplings_for_the_planned_path_and_not_others(self):
        self.set_rules(rules=[
            {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts", "src/job.ts"], "why": "w"},
            {"id": "R-002", "form": "note", "scope": ["docs/**"], "text": "docs only", "why": "w"}])
        out = self.start(paths="src/plan.ts")
        self.assertIn("rule R-001 change-together: src/user.ts, src/job.ts", out)
        self.assertNotIn("docs only", out)

    def test_work_already_in_the_tree_is_counted_and_not_taken_for_the_tasks(self):
        self.write("src/other.ts", "someone else\n")
        out = self.start()
        self.assertIn("tree: 1 uncommitted path(s) already here", out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)      # one file changed, not two

    def test_scenarios_given_at_the_start_are_recorded_before_the_build(self):
        out = self.start("--scenario", "plan changes | plan is 1 | it is set to 2 | users see 2")
        self.assertIn("scenarios: S-001", out)
        self.assertEqual(self.state()["scenarios"], ["S-001"])

    def test_malformed_start_arguments_are_usage_errors_and_create_nothing(self):
        for extra in (["--criterion", "no colon here"], ["--scenario", "only | three | parts"]):
            rc, out, err = self.eaos("task", "new", "bad", "--brief", *extra)
            self.assertEqual(rc, 2, out + err)
        self.assertFalse(os.path.isdir(os.path.join(self.cwd, ".eaos", "T-001")))

    def test_a_task_started_the_old_way_has_no_gate(self):
        rc, out, err = self.eaos("task", "new", "old way")
        self.assertEqual((rc, out.strip()), (0, "T-001"))
        self.assertFalse(os.path.exists(os.path.join(self.cwd, "eaos.rules.json")))
        self.assertNotIn("gate", self.state())

    def test_outside_a_git_repository_it_says_so(self):
        plain = os.path.join(self.tmp.name, "plain")
        os.makedirs(plain)
        e = lambda *a: subprocess.run([sys.executable, EAOS, *a], cwd=plain, env=self.env, capture_output=True, text=True)
        e("init")
        out = e("task", "new", "t", "--brief", "--paths", "a.ts", "--criterion", "AC-1: ok").stdout
        self.assertIn("not a git repository", out)
        self.assertFalse(os.path.exists(os.path.join(plain, "eaos.rules.json")))


class TestGateDecides(GateCase):
    def test_a_small_change_that_reaches_nothing_closes_in_one_call(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        st = self.state()
        self.assertEqual((st["status"], st["stakes"], st["gate"]["checker"]), ("closed", "toy", {"required": False}))
        self.assertEqual(sorted(c["category"] for c in st["checks"]), ["lint", "test"])

    def test_a_task_that_changes_nothing_closes_and_the_rules_file_is_not_a_change(self):
        self.start()                      # drafts eaos.rules.json, a new untracked file
        rc, out, err = self.finish("--verdict", "AC-1=verified: read the code, nothing to change")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["checks"] if "checks" in self.state() else [], [])

    def test_a_lesson_passed_on_the_second_finish_does_not_send_it_back_to_the_checker(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        lesson = json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask before changing", "why": "w"})
        rc, out, err = self.finish("--learn", lesson)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("LEARNED: R-001", out)

    def test_a_failing_check_stops_the_finish_and_names_it(self):
        self.start()
        self.set_rules(checks=[{"name": "lint", "category": "lint", "cmd": "false"}])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY", out)
        self.assertIn("check lint failed", out)
        self.assertEqual(self.state()["status"], "active")

    def test_a_change_over_the_size_limit_needs_the_checker(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). size: 4 files", out)
        self.assertIn("criteria: AC-1: it works", out)
        self.assertIn("--criterion CHK-1", out)
        st = self.state()
        self.assertEqual((st["stakes"], st["status"]), ("internal", "active"))
        self.assertIn("CHK-1", st["criteria_ids"])
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_a_one_line_change_that_reaches_a_critical_path_needs_the_checker(self):
        self.write("src/payments/charge.ts", "import { plan } from '../plan'\n")
        self.commit("payments")
        self.start(paths="src/plan.ts")
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money", "level": "production"}])
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("critical path: money", out)
        self.assertIn("P-001 src/payments/charge.ts (uses plan.ts)", out)
        self.assertIn("P-002 src/user.ts (uses plan.ts)", out)
        self.assertEqual(self.state()["stakes"], "production")

    def test_a_place_left_unanswered_or_failed_keeps_the_task_open(self):
        self.write("src/payments/charge.ts", "import { plan } from '../plan'\n")
        self.commit("payments")
        self.start(paths="src/plan.ts")
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money"}])
        self.write("src/plan.ts", "export const plan = 2\n")
        self.finish()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran tests")
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran tests")
        self.eaos("verify", "T-001", "--criterion", "P-001", "--verdict", "verified", "--evidence", "unaffected: x")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)                      # P-002 has no answer
        self.assertIn("CHECKER REQUIRED", out)
        self.answer_checker()
        self.eaos("verify", "T-001", "--criterion", "P-002", "--verdict", "failed", "--evidence", "needed the change, did not get it")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("failed criteria: P-002", out + err)

    def test_code_that_changes_after_the_check_is_checked_again(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        self.write("src/new0.ts", "export const late = 1\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertNotIn("CHK-1", self.state()["criteria"])

    def test_scenarios_send_the_task_to_the_checker(self):
        self.start("--scenario", "t | g | w | th")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("1 scenario(s) need a checker's verdict", out)
        self.assertIn("scenarios: eaos scenario list T-001 --for checker", out)

    def test_history_coupling_sends_the_work_to_the_checker_with_the_file_on_the_list(self):
        for i in range(6):
            self.write("src/plan.ts", f"export const plan = {i + 10}\n")
            self.write("src/other.ts", f"export const other = {i + 10}\n")
            self.commit(f"together {i}")
        out = self.start(paths="src/plan.ts")
        self.assertIn("history: plan.ts usually changes with src/other.ts (7 of 7 commits)", out)
        self.write("src/plan.ts", "export const plan = 99\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("history: usually changes with src/other.ts", out)
        self.assertIn("P-001 src/other.ts (usually changes with plan.ts (7 of 7 commits))", out)

    def test_a_broken_rules_file_warns_at_the_start_and_stops_the_finish(self):
        self.start()
        self.write("eaos.rules.json", '{"rules": [')
        rc, out, err = self.eaos("task", "new", "second", "--brief", "--paths", "src/other.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("not valid JSON", err)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RULES FILE UNREADABLE", out)
        self.assertEqual(self.state()["status"], "active")

    def test_status_packet_and_audit_still_work_while_a_check_is_pending(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        for view in (("status", "T-001"), ("status", "--packet", "T-001"), ("audit", "T-001")):
            rc, out, err = self.eaos(*view)
            self.assertEqual(rc, 0, f"{view}: {out}{err}")


class TestLearnedRules(GateCase):
    TOGETHER = json.dumps({"form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"],
                           "why": "the user view reads the plan"})

    def test_a_lesson_passed_to_finish_becomes_a_rule_and_reports_the_history(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--learn", self.TOGETHER)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("LEARNED: R-001 (together, repo)", out)
        r = self.rules()["rules"][0]
        self.assertEqual((r["id"], r["with"], r["source"]["task"]), ("R-001", ["src/user.ts"], "T-001"))
        self.assertEqual(self.state()["gate"]["learned"][0][:14], "LEARNED: R-001")

    def test_the_taught_rule_blocks_the_next_task_until_the_place_changes(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-001 (together): not changed: src/user.ts", out)
        self.assertIn("the user view reads the plan", out)
        self.write("src/user.ts", "import { plan } from './plan'\nexport const shown = plan\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)

    def test_a_waiver_lets_it_through_and_is_recorded_and_two_waivers_raise_a_flag(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001", "waived": [{"at": "t", "task": "T-0", "reason": "x"}]}])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "R-001=a comment-only change")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.rules()["rules"][0]["waived"]), 2)
        self.assertIn("FLAG: rule R-001 has been waived 2 times", out)

    def test_a_forbidden_pattern_blocks_only_on_lines_the_task_added(self):
        self.write("src/old.tsx", "setTimeout(() => load(), 0)\n")
        self.commit("old code already has it")
        self.set_rules(rules=[{"id": "R-001", "form": "forbid", "scope": ["**/*.tsx"],
                               "pattern": "setTimeout\\(.*,\\s*0\\)", "why": "do not defer to silence the effect rule"}])
        self.start(paths="src/new.tsx")
        self.write("src/new.tsx", "export const a = 1\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.eaos("task", "new", "again", "--brief", "--paths", "src/new2.tsx", "--criterion", "AC-1: ok")
        self.write("src/new2.tsx", "const t = setTimeout(() => load(), 0)\n")
        rc, out, err = self.finish("--verdict", self.OK, tid="T-002")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-001 (forbid): src/new2.tsx", out)

    def test_a_rule_about_a_file_type_goes_to_the_users_file(self):
        self.start("--learn", json.dumps({"form": "forbid", "scope": ["**/*.tsx"], "pattern": "debugger", "why": "no debugger"}))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json")) as f:
            self.assertEqual(json.load(f)["rules"][0]["id"], "G-001")
        self.assertEqual(self.rules()["rules"], [])

    def test_a_pattern_already_all_over_the_codebase_is_kept_as_a_note(self):
        self.write("src/many.ts", "const x = 1\n" * 25)
        self.commit("many")
        out = self.start("--learn", json.dumps({"form": "forbid", "scope": ["src/**"], "pattern": "const", "why": "too broad", "level": "repo"}))
        self.assertIn("stored as a NOTE", out)
        self.assertEqual(self.rules()["rules"][0]["form"], "note")

    def test_a_malformed_lesson_is_rejected_and_the_rest_of_the_call_happens(self):
        out = self.start("--learn", "{not json", "--learn", json.dumps({"form": "together", "scope": ["a/b.ts"], "why": "w"}))
        self.assertEqual(out.count("LEARN REJECTED"), 2)
        self.assertTrue(self.state()["gate"]["on"])

    def test_widening_a_rule_adds_the_fourth_place(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        out = self.start("--learn", json.dumps({"op": "widen", "id": "R-001", "with": ["src/export-job.ts"]}))
        self.assertIn("LEARNED: widened R-001", out)
        self.assertEqual(self.rules()["rules"][0]["with"], ["src/user.ts", "src/export-job.ts"])

    def test_the_rules_verb_lists_what_applies_and_starts_a_goal_items_gate(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        self.eaos("task", "new", "an item made elsewhere")
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/plan.ts")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("rule R-001 change-together", out)
        self.assertTrue(self.state()["gate"]["on"])
        rc, out, err = self.eaos("rules", "T-001")
        self.assertIn("R-001 together: src/user.ts. Why: the user view reads the plan", out)


class TestReadingLeavesTheRepositoryAlone(GateCase):
    """Both calls only read git. Another session may be staging or committing meanwhile, so no
    git call may take the index lock or rewrite the index, not even to refresh it."""

    def stale(self, path):
        """Same content, another time: git must look at the file again to know it is unchanged."""
        full = os.path.join(self.cwd, path)
        st = os.stat(full)
        os.utime(full, (st.st_atime - 500, st.st_mtime - 500))

    def index(self):
        with open(os.path.join(self.cwd, ".git", "index"), "rb") as f:
            return f.read()

    def test_the_start_call_and_the_gate_never_rewrite_the_index(self):
        self.stale("src/other.ts")
        before = self.index()
        self.start()
        self.assertEqual(self.index(), before, "the start call rewrote .git/index")
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.stale("src/user.ts")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.index(), before, "finish rewrote .git/index")

    def test_every_git_call_is_told_not_to_lock_or_refresh(self):
        real, bindir = shutil.which("git"), os.path.join(self.tmp.name, "bin")
        log = os.path.join(self.tmp.name, "git.log")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "git"), "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s|%s\\n" "${{GIT_OPTIONAL_LOCKS-unset}}" "$*" >> "{log}"\nexec "{real}" "$@"\n')
        os.chmod(os.path.join(bindir, "git"), 0o755)
        self.env["PATH"] = bindir + os.pathsep + self.env["PATH"]
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.finish()
        with open(log) as f:
            calls = [ln.rstrip("\n").split("|", 1) for ln in f if "|" in ln]
        self.assertGreater(len(calls), 10)
        self.assertEqual([c for c in calls if c[0] != "0"], [], "a git call may take the index lock")
        diffs = [c[1] for c in calls if re.search(r"(^| )diff( |$)", c[1])]
        self.assertTrue(diffs)
        self.assertEqual([d for d in diffs if "diff.autoRefreshIndex=false" not in d], [],
                         "git diff refreshes and rewrites the index unless told not to")


if __name__ == "__main__":
    unittest.main()
