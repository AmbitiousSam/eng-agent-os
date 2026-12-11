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
from importlib import machinery, util
from unittest import mock

EAOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime", "eaos")


def runtime():
    """The runtime script loaded as a module, for the few things that cannot be seen from outside."""
    loader = machinery.SourceFileLoader("eaos_runtime", EAOS)
    mod = util.module_from_spec(util.spec_from_loader("eaos_runtime", loader))
    loader.exec_module(mod)
    return mod


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.path.join(os.path.realpath(self.tmp.name), "repo")
        os.makedirs(self.cwd)
        # Never the developer's git configuration: neither for the git these tests run nor for
        # the git the runtime runs (it inherits this environment).
        self.env = dict(os.environ, EAOS_USER_HOME=os.path.join(self.tmp.name, "userhome"),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", EAOS_BROWSER="")
        for k in ("EAOS_SESSION_ID", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_EXTERNAL_DIFF",
                  "GIT_DIFF_OPTS"):
            self.env.pop(k, None)
        self.git("init", "-q")
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"}}))
        self.write("src/plan.ts", "export const plan = 1\n")
        self.write("src/user.ts", "import { plan } from './plan'\n")
        self.write("src/lonely.ts", "export const alone = 1\n")
        self.write("src/other.ts", "export const other = 1\n")
        self.commit("init")
        self.eaos("init")
        if not self.test_check_covers_size:
            self.file_test_check_as_other()

    # A passing check of category test now answers for a change that is only big, so most tests
    # here (which use four new files to get the checker) file the drafted test check as "other":
    # they are about what the checker is told, not about why it runs. TestSizeIsCoveredByEvidence
    # keeps the category and tests the new rule.
    test_check_covers_size = True

    def file_test_check_as_other(self):
        """Write the rules file the start call would draft from package.json, with the test script's
        check filed as "other" (the drafted one is category test)."""
        sys.path.insert(0, os.path.dirname(EAOS))
        import eaos_rules
        data = eaos_rules.empty()
        for n, cat in (("lint", "lint"), ("test", "other")):
            data["checks"].append({"name": n, "category": cat, "cmd": f"npm run {n} --silent", "when": []})
        self.write("eaos.rules.json", json.dumps(data))

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.cwd,
                       env=self.env, check=True, capture_output=True)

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

    def eaos_in(self, cwd, *args):
        r = subprocess.run([sys.executable, EAOS, *args], cwd=cwd, env=self.env, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def raw_rules(self):
        with open(os.path.join(self.cwd, "eaos.rules.json"), "rb") as f:
            return f.read()

    def places(self, out):
        """The lines of a checker brief that name a place: "P-001 path (why)"."""
        return [ln.strip() for ln in out.splitlines() if re.match(r"^\s+P-\d+ ", ln)]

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

    def bare(self):
        """Nothing here declares a test command: no script, no tests, no rules."""
        self.write("package.json", json.dumps({"scripts": {}}))
        self.set_rules(checks=[])
        self.commit("nothing declared")

    def finish(self, *extra, tid="T-001"):
        return self.eaos("finish", tid, *extra)

    def answer_checker(self, tid="T-001"):
        for p in self.state(tid)["gate"]["checker"]["places"]:
            self.eaos("verify", tid, "--criterion", p["id"], "--verdict", "verified",
                      "--evidence", "unaffected: reads the value only")
        self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        self.eaos("verify", tid, "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")

    OK = "AC-1=verified: lint and test ran through the gate"


class TestTheDevelopersGitConfigIsNeverUsed(GateCase):
    """A global git config that signs commits with a gpg that fails, and prints diffs without
    prefixes: neither the git these tests run nor the git the runtime runs may read it."""

    def setUp(self):
        self.cfg = tempfile.NamedTemporaryFile("w", suffix=".gitconfig", delete=False)
        self.cfg.write("[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = /usr/bin/false\n"
                       "[diff]\n\tnoprefix = true\n")
        self.cfg.close()
        self.addCleanup(os.remove, self.cfg.name)
        was = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
        os.environ["GIT_CONFIG_GLOBAL"] = self.cfg.name
        os.environ.pop("GIT_CONFIG_NOSYSTEM", None)

        def restore():
            for k, v in was.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.addCleanup(restore)
        super().setUp()

    def test_a_task_runs_start_to_finish_under_a_hostile_global_config(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.commit("a commit made during the task")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")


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


class TestTheAsk(GateCase):
    """The asker's own words are kept beside the lead's reading of them, and the report says what
    the task took: prompts, what was refused on the way, tokens."""
    test_check_covers_size = False  # these tests need the checker to run on a big change
    ASK = "Reorganise the dashboard around three things: what to do next, the job search, and recent activity."

    def transcript(self, *prompts, name="chat.jsonl"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w") as f:
            for i, text in enumerate(prompts):
                f.write(json.dumps({"type": "user", "promptId": f"p{i}",
                                    "message": {"role": "user", "content": text}}) + "\n")
        return path

    def keep(self, *prompts, tid="T-001"):
        path = self.transcript(*prompts)
        rc, out, err = self.eaos("ask", "record", tid, "--transcript", path, "--session", "s-1")
        self.assertEqual(rc, 0, out + err)
        return path

    def report(self, tid="T-001"):
        with open(os.path.join(self.cwd, ".eaos", tid, "artifacts", "final-report.md")) as f:
            return f.read()

    def test_the_ask_is_kept_once_and_a_later_call_does_not_replace_it(self):
        self.start()
        self.keep(self.ASK)
        self.keep(self.ASK, "now something else entirely, said later in the same chat by the person")
        ask = self.state()["ask"]
        self.assertEqual((ask["text"], ask["before"], ask["session"]), (self.ASK, [], "s-1"))

    def test_a_transcript_that_cannot_be_read_keeps_nothing_and_stops_nothing(self):
        self.start()
        rc, out, err = self.eaos("ask", "record", "T-001", "--transcript", os.path.join(self.tmp.name, "none.jsonl"))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("ask", self.state())

    def test_the_checker_is_handed_the_ask_and_told_it_closes_the_task(self):
        self.start()
        self.keep(self.ASK)
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"  asked, in the asker's own words (the maker wrote every other line here): \"{self.ASK}\"", out)
        self.assertIn("in the foreground (run_in_background: false)", out)
        self.assertIn("When it approves it closes the task itself", out)
        self.assertIn(f"when every verdict is recorded and none failed: {EAOS} finish T-001", out)
        self.answer_checker()
        rc, out, err = self.finish()            # the checker's own call
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_a_short_ask_goes_to_the_checker_with_what_was_said_before_it(self):
        self.start()
        self.keep("can the report open with what I asked for?", "yes, do it")
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish()
        self.assertIn('own words (the maker wrote every other line here): "yes, do it"', out)
        self.assertIn('Said before that: "can the report open with what I asked for?"', out)

    def test_a_brief_for_a_task_with_no_ask_kept_has_no_ask_line(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("asker's own words", out)

    def test_the_report_opens_with_the_ask_and_ends_with_prompts_caught_and_cost(self):
        self.start()
        self.keep(self.ASK)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        for said in (out, self.report()):
            self.assertIn(f'Asked: "{self.ASK}"', said)
            self.assertIn("One prompt.", said)
            self.assertIn("Caught before you saw it: nothing was refused on the way.", said)
            self.assertIn("Cost", said)
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("  ")]), 4, out)   # ask, and the three
        rep = self.report()
        self.assertLess(rep.index("## Asked"), rep.index("## What you get"))
        self.assertLess(rep.index("## What you get"), rep.index("## Phase history"))
        self.assertIn("- it works [verified]", rep)
        self.assertIn("For your report, as they are", out)

    def test_prompts_typed_after_the_ask_are_counted(self):
        self.start()
        path = self.keep(self.ASK)
        self.transcript(self.ASK, "you missed the loading skeleton", "and run the tests")   # same file, grown
        self.assertEqual(path, os.path.join(self.tmp.name, "chat.jsonl"))
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("3 prompts: the ask and 2 follow-ups.", out)

    def test_a_task_with_no_ask_says_so_and_closes_as_before(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("For your report", out)        # nothing more is printed than before
        rep = self.report()
        self.assertIn("Asked: not kept", rep)
        self.assertIn("Prompts: not counted", rep)
        self.assertIn("Cost: not measured", rep)

    def test_what_the_gate_refused_is_in_the_report_once(self):
        self.set_rules(checks=[{"name": "lint", "category": "lint", "cmd": "test ! -e BAD"}])
        self.commit("rules")
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.write("BAD", "x\n")
        for _ in range(2):                      # asked twice without fixing: still one catch
            rc, out, err = self.finish("--verdict", self.OK)
            self.assertEqual(rc, 1, out + err)
        os.remove(os.path.join(self.cwd, "BAD"))
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Caught before you saw it: the gate refused: check lint failed", self.report())
        self.assertEqual(len(self.state()["caught"]), 1)

    def test_a_verdict_the_checker_failed_is_in_the_report(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "failed",
                  "--evidence", "the page overflows at 320px")
        self.assertEqual(self.state()["caught"][0]["by"], "checker")
        self.write("src/new0.ts", "export const fixed = 1\n")
        self.finish()
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("the checker failed: AC-1 (the page overflows at 320px)", self.report())

    def test_the_cost_line_comes_from_the_chat_when_it_can_be_read(self):
        self.start()
        path = self.keep(self.ASK)
        with open(path, "a") as f:
            f.write(json.dumps({"type": "assistant", "message": {"id": "m1", "model": "x", "usage": {
                "input_tokens": 10, "output_tokens": 990, "cache_read_input_tokens": 40000,
                "cache_creation_input_tokens": 9000}}}) + "\n")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Cost up to this report: 50k tokens (40k of it context read again), 1 lead response.", out)


class TestGateDecides(GateCase):
    test_check_covers_size = False  # these tests need the checker to run on a big change

    def test_a_small_change_that_reaches_nothing_closes_in_one_call(self):
        os.remove(os.path.join(self.cwd, "eaos.rules.json"))     # the drafted file: its test check is category test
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

    def test_a_checker_is_told_to_run_the_checks_when_none_has_passed_on_this_tree(self):
        self.bare()                                 # nothing in the rules file applies and none can be drafted
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertIn("checks the gate ran: none", out)
        run_line = [ln for ln in out.splitlines() if "--category test --cmd" in ln]
        self.assertEqual(len(run_line), 1, out)
        self.assertIn("eaos check T-001 --category test --cmd", run_line[0])
        self.assertIn("before `eaos finish`", run_line[0])
        self.assertLess(out.index(run_line[0]), out.index("then record the check itself"))   # before the closing lines
        self.eaos("check", "T-001", "--category", "test", "--cmd", "true")
        rc, out, err = self.finish("--verdict", self.OK)       # a check passed on this tree: the line is gone
        self.assertNotIn("--category test --cmd", out)

    def test_a_change_over_the_size_limit_needs_the_checker(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). size: 4 files", out)
        self.assertIn("criteria: AC-1: it works", out)
        self.assertIn("--criterion CHK-1", out)
        self.assertNotIn("eaos check T-001 --category test --cmd", out)     # checks passed: nothing to tell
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
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money", "level": "production"}])
        self.start(paths="src/plan.ts")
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
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money"}])
        self.start(paths="src/plan.ts")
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

    def test_scenarios_the_lead_wrote_for_its_own_work_are_graded_by_the_lead(self):
        # Before: any scenario sent the task to a checker. Now only a builder's work goes there;
        # where the lead built it (no units) the lead wrote the scenarios and grades them, with
        # the evidence a criterion needs: `verified` still names a passing check that ran it.
        self.start("--scenario", "t | g | w | th")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("CHECKER REQUIRED", out)
        self.assertIn("VERDICTS NEEDED: T-001.", out)
        self.assertIn('--verdict "S-001=verified@<check id>: <what ran, what happened>"', out)
        self.assertEqual(self.state()["gate"]["checker"], {"required": False})
        rc, out, err = self.finish("--verdict", "S-001=verified: read the code")      # no check named: refused as before
        self.assertEqual(rc, 2, out + err)
        self.assertIn("`verified` needs --check", err)
        last = self.state()["checks"][-1]           # a check the gate ran, passed on this tree
        ref = f"{last['seq']:04d}-{last['category']}"
        rc, out, err = self.finish("--verdict", f"S-001=verified@{ref}: the test ran it and passed")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["criteria"]["S-001"]["verdict"], "verified")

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
        self.assertIn("not valid JSON", out)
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


class TestSizeIsCoveredByEvidence(GateCase):
    """Size alone does not ask for the checker where a test check passed through the runtime on
    this tree (and, for a change a browser shows, a look did). Every other reason still does."""

    def big(self, ext="ts", n=4):
        for i in range(n):
            self.write(f"src/new{i}.{ext}", "export {}\n")

    def look(self, tid="T-001"):
        """A passing look on the current tree, as `eaos see` would record it."""
        st = self.state(tid)
        snap = next(c["snapshot_after"] for c in reversed(st["checks"]) if c["category"] == "test")
        st["checks"].append({"seq": 900, "category": "see", "unavailable": False, "exit": 0, "stable": True,
                             "snapshot_before": snap, "snapshot_after": snap, "see": {"asserted": 1}})
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json"), "w") as f:
            json.dump(st, f)

    def test_size_with_a_passing_test_and_no_ui_needs_no_checker_and_says_why(self):
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"size: 4 files, \d+ lines, covered by check \d{4}-test")
        self.assertNotIn("CHECKER REQUIRED", out)
        self.assertEqual(self.state()["status"], "closed")

    def test_size_with_ui_and_no_look_says_to_look_first(self):
        self.start()
        self.big()
        self.write("src/page.html", "<p>hi</p>\n")
        self.env["EAOS_BROWSER"] = sys.executable      # a browser is here: a look can be made
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY: T-001.", out)
        self.assertIn("look at it first: `eaos see T-001 --file src/page.html --widths 375,1280 --step", out)
        self.assertNotIn("CHECKER REQUIRED", out)
        self.assertEqual(len(out.strip().splitlines()), 1, out)
        self.assertNotEqual(self.state()["status"], "closed")

    def test_size_with_ui_and_a_passing_look_needs_no_checker(self):
        self.start()
        self.big()
        self.write("src/page.html", "<p>hi</p>\n")
        self.env["EAOS_BROWSER"] = sys.executable
        self.finish("--verdict", self.OK)           # the tests run and pass; the look is still missing
        self.look()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"covered by check \d{4}-test and look 0900-see")

    def test_size_with_ui_and_no_browser_here_still_needs_the_checker(self):
        self.start()
        self.big()
        self.write("src/page.html", "<p>hi</p>\n")      # EAOS_BROWSER="" in this harness: none on the machine
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). size: 5 files", out)

    def test_size_without_a_passing_test_still_needs_the_checker(self):
        self.bare()
        self.set_rules(checks=[{"name": "lint", "category": "lint", "cmd": "true"}])
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). size: 4 files", out)

    def test_a_failing_test_does_not_cover_size(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "true"}])
        self.start()
        self.big()
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "false"}])
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("covered by check", out)

    def test_a_critical_path_still_needs_the_checker_though_the_test_passed(self):
        self.set_rules(critical=[{"paths": ["src/new0.ts"], "why": "money"}])
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). critical path: money", out)
        self.assertNotIn("(limits", out)            # size is not among the reasons

    def test_finish_check_runs_the_command_as_a_test_check_where_none_is_configured(self):
        self.bare()
        out = self.start()
        self.assertIn('`eaos finish T-001 --check "<cmd>"`', out)       # the start call names it
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)                          # no passing test: size still asks
        self.assertIn('--check "<command>"', out)                       # and the refusal names the flag
        rc, out, err = self.finish("--verdict", self.OK, "--check", "true", "--check", "echo second")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"size: 4 files, \d+ lines, covered by check \d{4}-test")
        cmds = [(c["category"], c["cmd"]) for c in self.state()["checks"]]
        self.assertIn(("test", "true"), cmds)
        self.assertIn(("test", "echo second"), cmds)

    def test_finish_drafts_a_test_check_from_the_repository_as_it_is_now(self):
        self.bare()
        self.start()
        self.write("app/__init__.py", "VALUE = 1\n")
        self.write("tests/__init__.py", "")
        self.write("tests/test_a.py", "import unittest\nfrom app import VALUE\n\n\nclass T(unittest.TestCase):\n"
                                      "    def test_value(self):\n        self.assertEqual(VALUE, 1)\n")
        self.write("app/b.py", "B = 2\n")
        self.write("app/c.py", "C = 3\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        cmd = "python3 -m unittest discover -s tests -t ."
        self.assertIn(f"drafted check: test = {cmd}", out)
        self.assertNotIn("no check has passed", out + err)
        self.assertIn(("test", cmd), [(c["category"], c["cmd"]) for c in self.rules()["checks"]])
        ran = [c for c in self.state()["checks"] if c["cmd"] == cmd]
        self.assertEqual([(c["category"], c["exit"]) for c in ran], [("test", 0)])
        self.assertEqual(self.state()["status"], "closed")

    def test_a_failing_drafted_check_stops_the_finish(self):
        self.bare()
        self.start()
        self.write("tests/test_a.py", "import unittest\n\n\nclass T(unittest.TestCase):\n"
                                      "    def test_value(self):\n        self.assertEqual(1, 2)\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("drafted check: test = python3 -m unittest discover -s tests", out)
        self.assertIn("NOT READY: T-001", out)
        self.assertNotEqual(self.state()["status"], "closed")

    def test_finish_with_nothing_to_draft_still_refuses_and_names_check(self):
        self.bare()
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("drafted check", out)
        self.assertEqual(self.rules()["checks"], [])
        self.assertIn('--check "<command>"', out)

    def test_a_configured_test_check_is_never_replaced_by_a_draft(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "true"}])
        self.commit("a test check")
        self.start()
        self.write("tests/test_a.py", "")
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertNotIn("drafted check", out)
        self.assertEqual([c["cmd"] for c in self.rules()["checks"]], ["true"])

    def test_finish_check_that_fails_stops_the_finish_and_names_it(self):
        self.bare()
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK, "--check", "echo broken; exit 3")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY: T-001", out)
        self.assertIn('--check "echo broken; exit 3"', out)
        self.assertNotEqual(self.state()["status"], "closed")

    def test_finish_check_on_a_task_with_no_gate_runs_too(self):
        rc, out, err = self.eaos("task", "new", "no gate", "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.finish("--check", "false", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY", out)

    def test_a_finish_check_refusal_is_caught_with_its_kind(self):
        self.bare()
        self.start()
        self.big()
        rc, out, err = self.finish("--verdict", self.OK, "--check", "echo broken; exit 3")
        self.assertEqual(rc, 1, out + err)
        last = self.state()["caught"][-1]
        self.assertEqual((last["by"], last["kinds"]), ("gate", ["check finish --check"]))
        self.assertIn('--check "echo broken; exit 3"', last["what"])

    def test_a_finish_check_refusal_with_no_gate_is_caught_with_its_kind(self):
        rc, out, err = self.eaos("task", "new", "no gate", "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.finish("--check", "false", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.state()["caught"][-1]["kinds"], ["check finish --check"])

    def test_a_rules_file_edited_during_the_task_still_needs_the_checker(self):
        self.start()
        self.big()
        self.set_rules(checker_when={"files": 99, "lines": 9999})
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rules file edited outside eaos", out)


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

    def test_a_waiver_no_rule_can_take_is_refused_in_one_line_and_never_written(self):
        self.set_rules(rules=[{"id": "R-001", "form": "require", "scope": ["src/**"], "cmd": "true # R-001",
                               "why": "w", "waived": [{"at": "t", "task": "T-0", "reason": "x"}]}])
        self.start()
        before = self.raw_rules()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "R-001=not needed here")
        self.assertEqual(rc, 0, out + err)
        refused = [ln for ln in out.splitlines() if "WAIVE" in ln]
        self.assertEqual(len(refused), 1, out)
        self.assertRegex(refused[0], r"^WAIVE REFUSED: R-001 is a require rule")
        self.assertNotIn("FLAG", out)
        self.assertEqual(self.raw_rules(), before)                 # nothing written, nothing counted
        self.assertIn("true # R-001", [c["cmd"] for c in self.state()["checks"]])   # and its command still ran

    def test_a_new_pattern_is_run_over_the_codebase_once_so_its_time_budget_is_one_budget(self):
        rt = runtime()
        R = rt._mod("eaos_rules")

        class X:
            git = staticmethod(lambda *a, **k: "src/a.ts\0")
            tracked_text = staticmethod(lambda: {"src/a.ts": "fine\n"})
            recent_commits = staticmethod(lambda: [])

        lesson = json.dumps({"form": "forbid", "scope": ["src/**"], "pattern": "debugger", "why": "w"})
        repo, user = R.empty(), R.empty()
        with mock.patch.object(R, "backfill", wraps=R.backfill) as scan, mock.patch.object(rt, "_save_rules"):
            lines = rt.apply_learn(R, X, repo, user, [lesson], "T-001")
        self.assertEqual(scan.call_count, 1, lines)
        self.assertEqual(lines, ["LEARNED: R-001 (forbid, repo); the codebase is clean of it"])
        with mock.patch.object(R, "backfill", return_value=("pattern too slow: gave up", -1)) as scan, \
                mock.patch.object(rt, "_save_rules") as save:
            lines = rt.apply_learn(R, X, repo, user, [lesson.replace("debugger", "slow")], "T-001")
        self.assertEqual((scan.call_count, save.call_count), (1, 0))
        self.assertIn("LEARN REJECTED: pattern too slow", lines[0])
        self.assertEqual(([r["id"] for r in repo["rules"]], repo["last_id"]), (["R-001"], 1))   # put back whole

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


class TestCouldNotLookIsNeverNothingFound(GateCase):
    """What the gate cannot see is said, sent to the checker and put on its list; what it cannot
    read at all stops it."""
    test_check_covers_size = False  # these tests need the checker to run on a big change

    def test_a_change_git_cannot_read_stops_the_gate_and_records_nothing(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        with open(os.path.join(self.cwd, ".git", "index"), "wb") as f:
            f.write(b"this is not an index")
        lesson = json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask first", "why": "w"})
        rc, out, err = self.finish("--verdict", self.OK, "--learn", lesson)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len(out.strip().splitlines()), 1, out)
        self.assertIn("GATE STOPPED: T-001", out)
        self.assertIn("what changed is not known", out)
        st = self.state()
        self.assertEqual((st["status"], st["criteria"], st.get("checks", [])), ("active", {}, []))
        self.assertEqual(self.rules()["rules"], [])
        self.assertNotIn("checker", st["gate"])

    def test_a_change_outside_the_directory_goes_to_the_checker_with_the_path_on_the_list(self):
        self.write("platform/src/a.ts", "export const a = 1\n")
        self.write("README.md", "hello\n")
        self.commit("a platform directory")
        sub = os.path.join(self.cwd, "platform")
        # its own rules file makes platform/ a project of its own, below the top of the repository
        self.write("platform/eaos.rules.json", json.dumps({
            "checks": [{"name": "lint", "category": "lint", "cmd": "true"},
                       {"name": "test", "category": "test", "cmd": "true"}]}))
        self.eaos_in(sub, "init")
        rc, out, err = self.eaos_in(sub, "task", "new", "t", "--brief", "--paths", "src/a.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        self.write("platform/src/a.ts", "export const a = 2\n")
        self.write("README.md", "changed from below\n")
        rc, out, err = self.eaos_in(sub, "finish", "T-001", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertIn("reach unknown: 1 path(s) changed outside this directory", out)
        self.assertEqual([p for p in self.places(out) if p.split()[1] == "../README.md"
                          and "outside" in p][:1], [self.places(out)[0]], out)

    def test_a_changed_file_whose_added_lines_were_not_read_goes_to_the_checker(self):
        self.start()
        with open(os.path.join(self.cwd, "src", "logo.bin"), "wb") as f:
            f.write(b"\x00\x01\x02" * 50)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("reach unknown: added lines of 1 changed file(s) not read", out)
        self.assertEqual(len([p for p in self.places(out) if " src/logo.bin (" in p and "binary" in p]), 1, out)
        self.assertEqual(self.state()["criteria"], {})          # the verdict passed inline was not recorded

    def test_a_repository_with_no_commit_is_a_repository_and_its_history_is_unknown(self):
        fresh = os.path.join(os.path.realpath(self.tmp.name), "fresh")
        os.makedirs(os.path.join(fresh, "src"))
        subprocess.run(["git", "init", "-q"], cwd=fresh, env=self.env, check=True, capture_output=True)
        with open(os.path.join(fresh, "src", "a.ts"), "w") as f:
            f.write("export const a = 1\n")
        self.eaos_in(fresh, "init")
        rc, out, err = self.eaos_in(fresh, "task", "new", "t", "--brief", "--paths", "src/a.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("not a git repository", out)
        self.assertIn("tree: 1 planned path(s) already modified count as this task's change", out)
        with open(os.path.join(fresh, ".eaos", "T-001", "state.json")) as f:
            base = json.load(f)["gate"]["baseline"]
        self.assertEqual((base["git"], base["head"], base["error"], base["outside"], sorted(base["dirty"])),
                         (True, None, None, {}, ["src/a.ts"]))
        with open(os.path.join(fresh, "src", "a.ts"), "w") as f:
            f.write("export const a = 2\n")
        rc, out, err = self.eaos_in(fresh, "finish", "T-001", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("CHECKER REQUIRED")
                              and "reach unknown: history unreadable" in ln]), 1, out)
        self.assertEqual(len([p for p in self.places(out) if " src/a.ts (" in p and "history" in p]), 1, out)

    def test_a_file_whose_users_cannot_be_searched_for_is_on_the_list_and_others_are_not(self):
        self.write("tools/build.go", "package main\n")
        self.commit("go")
        self.start(paths="tools/build.go")
        self.write("tools/build.go", "package main\n// changed\n")
        self.write("src/lonely.ts", "export const alone = 3\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("reach unknown: users of 1 changed file(s) unknown", out)
        places = self.places(out)
        self.assertEqual([p.split()[1] for p in places if "could not be searched for" in p], ["tools/build.go"], out)
        self.assertEqual(places[0].split()[1], "tools/build.go", out)       # and it leads the list
        self.assertTrue(all("(beside lonely.ts, not changed)" in p for p in places[1:]), out)

    def test_places_cut_by_the_cap_are_counted(self):
        self.start()
        for i in range(18):
            self.write(f"tools/t{i:02d}.go", "package main\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len(self.places(out)), 15, out)
        self.assertIn("(+3 more place(s) cut by the cap of 15", out)

    def test_code_that_uses_the_change_is_listed_before_writing_that_mentions_it(self):
        # Seen on a real run: ten old plan documents that named a changed file took the list,
        # and the pages that import it were cut by the cap.
        for i in range(16):
            self.write(f"docs/plan{i:02d}.md", "Then edit it:\n\n    import { plan } from '../src/plan'\n")
        self.write("src/zz-page.ts", "import { plan } from './plan'\n")
        self.commit("docs and a page")
        for i in range(16):     # kept current: a plan changed in one commit is a record, not a place
            self.write(f"docs/plan{i:02d}.md", "Then edit it:\n\n    import { plan } from '../src/plan'\n\nDone.\n")
        self.commit("the plans are kept current")
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 99\n" + "".join(f"export const p{i} = {i}\n" for i in range(160)))
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        shown = [p.split()[1] for p in self.places(out)]
        self.assertEqual(len(shown), 15, out)
        code = [p for p in shown if not p.endswith(".md")]
        self.assertIn("src/zz-page.ts", code, out)
        self.assertEqual(shown[:len(code)], code, out)                      # no document above code
        self.assertEqual(shown[len(code):], [f"docs/plan{i:02d}.md" for i in range(15 - len(code))], out)
        checker = self.state()["gate"]["checker"]                           # and none is dropped
        beside = ["src/lonely.ts", "src/other.ts"]                          # beside plan.ts; lightest, so cut
        self.assertEqual(len(checker["places"]) + checker["places_cut"], len(code) + 16 + len(beside))
        self.assertEqual([c["path"] for c in checker["cut"]][-2:], beside)

    def test_a_record_that_names_a_changed_file_is_not_a_place_and_living_writing_is(self):
        # Seen on a real run: two dated plans, each changed in one commit, named a changed file
        # and each cost the checker a place. A record says what was; living writing is kept current.
        says = "Then edit `src/plan.ts`.\n"
        self.write("README.md", "# App\n" + says)
        self.write("docs/plans/2026-06-13-old.md", "Old plan. " + says)
        self.write("docs/business/readiness.md", "Status. " + says)
        self.commit("docs")
        self.write("README.md", "# App\n\nMore.\n" + says)
        self.commit("the readme is kept current")
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 99\n" + "".join(f"export const p{i} = {i}\n" for i in range(160)))
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        every = [p["path"] for p in self.state()["gate"]["checker"]["places"]] + \
                [c["path"] for c in self.state()["gate"]["checker"].get("cut") or []]
        self.assertIn("README.md", every, out)
        self.assertIn("src/user.ts", every, out)
        self.assertNotIn("docs/plans/2026-06-13-old.md", every, out)
        self.assertNotIn("docs/business/readiness.md", every, out)
        said = [ln for ln in out.splitlines() if "older note" in ln]
        self.assertEqual(len(said), 1, out)
        self.assertIn("2 older note(s)", said[0])
        # named, so a record that is in fact current can be seen and asked about by the lead
        self.assertIn("docs/business/readiness.md", said[0])
        self.assertIn("docs/plans/2026-06-13-old.md", said[0])

    def test_with_no_history_writing_that_names_a_changed_file_is_still_asked(self):
        # Which writing is kept current cannot be told without history: it is asked, as before.
        fresh = os.path.join(os.path.realpath(self.tmp.name), "fresh")
        os.makedirs(os.path.join(fresh, "src"))
        os.makedirs(os.path.join(fresh, "docs"))
        subprocess.run(["git", "init", "-q"], cwd=fresh, env=self.env, check=True, capture_output=True)
        with open(os.path.join(fresh, "src", "a.ts"), "w") as f:
            f.write("export const a = 1\n")
        with open(os.path.join(fresh, "docs", "plan.md"), "w") as f:
            f.write("Edit `src/a.ts`.\n")
        self.eaos_in(fresh, "init")
        rc, out, err = self.eaos_in(fresh, "task", "new", "t", "--brief", "--paths", "src/a.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        with open(os.path.join(fresh, "src", "a.ts"), "w") as f:
            f.write("export const a = 2\n")
        rc, out, err = self.eaos_in(fresh, "finish", "T-001", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len([p for p in self.places(out) if " docs/plan.md (names a.ts" in p]), 1, out)

    def test_when_the_cap_cuts_the_list_the_places_that_matter_most_stay_on_it(self):
        self.write("src/payments/charge.ts", "import { plan } from '../plan'\n")
        for i in range(6):
            self.write("src/plan.ts", f"export const plan = {i + 10}\n")
            self.write("src/other.ts", f"export const other = {i + 10}\n")
            self.commit(f"together {i}")
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money"}], rules=[
            {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/export-job.ts"], "why": "w"}])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 99\n")
        for i in range(20):
            with open(os.path.join(self.cwd, "src", f"blob{i:02d}.bin"), "wb") as f:
                f.write(b"\x00\x01\x02" * 50)
        rc, out, err = self.finish("--waive", "R-001=the export job is being retired")
        self.assertEqual(rc, 1, out + err)
        shown = [p.split()[1] for p in self.places(out)]
        self.assertEqual(len(shown), 15, out)
        # a critical path first; then what a rule or history ties to the change; then a file that
        # uses what changed; only then the files the gate could not read
        self.assertEqual(shown[:4], ["src/payments/charge.ts", "src/export-job.ts", "src/other.ts", "src/user.ts"], out)
        self.assertEqual(shown[4:], [f"src/blob{i:02d}.bin" for i in range(11)], out)
        self.assertIn("R-001", self.places(out)[1])
        more = [ln for ln in out.splitlines() if "more place(s)" in ln]
        self.assertEqual(len(more), 1, out)
        self.assertIn("(+10 more place(s) cut by the cap of 15, listed in .eaos/T-001/places-cut.txt", more[0])
        lines = out.splitlines()
        self.assertEqual(lines.index(more[0]), len(lines) - 3, out)         # the same line as before: none added
        checker = self.state()["gate"]["checker"]
        # last of all, the one file beside plan.ts that nothing else put on the list
        cut = [f"src/blob{i:02d}.bin" for i in range(11, 20)] + ["src/lonely.ts"]
        self.assertEqual((checker["places_cut"], [c["path"] for c in checker["cut"]]), (10, cut))
        self.assertEqual([p["path"] for p in checker["places"]], shown)
        with open(os.path.join(self.cwd, ".eaos", "T-001", "places-cut.txt")) as f:
            listed = [ln for ln in f.read().splitlines() if ln.startswith("src/")]
        self.assertEqual([ln.split()[0] for ln in listed], cut)
        self.assertTrue(all("binary" in ln for ln in listed[:-1]), listed)
        self.assertRegex(listed[-1], r"^src/lonely\.ts \(beside \S+, not changed\)$")
        for i in range(8, 20):                                  # fewer places now: nothing is cut,
            os.remove(os.path.join(self.cwd, "src", f"blob{i:02d}.bin"))
        rc, out, err = self.finish("--waive", "R-001=the export job is being retired")
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("more place(s)", out)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "T-001", "places-cut.txt")))   # and no stale file

    def test_when_the_file_of_cut_places_cannot_be_written_the_line_points_at_the_task_state(self):
        self.start()
        os.makedirs(os.path.join(self.cwd, ".eaos", "T-001", "places-cut.txt", "in the way"))
        for i in range(18):
            self.write(f"tools/t{i:02d}.go", "package main\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("(+3 more place(s) cut by the cap of 15, listed in .eaos/T-001/state.json (gate.checker.cut)", out)
        self.assertEqual(len(self.state()["gate"]["checker"]["cut"]), 3)

    def test_the_start_call_warns_in_one_line_when_it_cannot_list_what_was_already_modified(self):
        with open(os.path.join(self.cwd, ".git", "index"), "wb") as f:
            f.write(b"this is not an index")
        rc, out, err = self.eaos("task", "new", "t", "--brief", "--paths", "src/lonely.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        tree = [ln for ln in out.splitlines() if ln.startswith("tree:")]
        self.assertEqual(len(tree), 1, out)
        self.assertIn("could not list what was already modified", tree[0])
        self.assertTrue(self.state()["gate"]["baseline"]["error"])

    def test_asking_for_the_rules_again_never_moves_the_starting_point(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        was = self.state()["gate"]["baseline"]
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/other.ts")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["gate"]["baseline"], was)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("size: 4 files", out)


class TestTheRulesFileIsWatched(GateCase):
    """The runtime writes eaos.rules.json itself (draft, learn, waive). Any other change to it
    during a task is said, sends the work to the checker and puts the file on its list."""

    def edit(self):
        self.set_rules(checker_when={"files": 99, "lines": 9999})      # a direct edit that loosens the gate

    def test_a_direct_edit_is_reported_and_the_checker_accounts_for_it_once(self):
        self.start()
        self.edit()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). rules file edited outside eaos", out)
        self.assertEqual(self.places(out)[0].split()[:2], ["P-001", "eaos.rules.json"], out)
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)                      # accounted for: it does not come back
        self.assertEqual(self.state()["status"], "closed")

    def test_an_edit_made_after_the_checker_answered_sends_it_back(self):
        self.start()
        self.edit()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.finish()
        self.answer_checker()
        self.set_rules(checker_when={"files": 50, "lines": 5000})      # a second edit, after the check
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rules file edited outside eaos", out)
        self.assertNotIn("CHK-1", self.state()["criteria"])
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)

    def test_an_accounted_edit_stays_accounted_when_finish_stops_for_another_reason(self):
        self.start()
        self.edit()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.finish()
        for p in self.state()["gate"]["checker"]["places"]:
            self.eaos("verify", "T-001", "--criterion", p["id"], "--verdict", "verified", "--evidence", "unaffected: x")
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")
        rc, out, err = self.finish()                            # AC-1 has no verdict yet
        self.assertNotEqual(rc, 0, out + err)
        self.assertNotIn("CHECKER REQUIRED", out)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertNotIn("CHECKER REQUIRED", out)

    def test_removing_the_file_is_an_edit(self):
        self.start()
        os.remove(os.path.join(self.cwd, "eaos.rules.json"))
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rules file edited outside eaos", out)

    def test_what_the_runtime_writes_itself_is_never_taken_for_an_edit(self):
        together = json.loads(TestLearnedRules.TOGETHER)
        self.set_rules(rules=[dict(together, id="R-001", scope=["src/lonely.ts"])])
        note = json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask first", "why": "w"})
        self.start("--learn", note)                                             # learn at the start
        rc, out, err = self.eaos("task", "new", "another", "--brief", "--paths", "src/other.ts",
                                 "--criterion", "AC-1: ok", "--learn", note)    # another task learns
        self.assertEqual(rc, 0, out + err)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "R-001=a comment-only change",
                                   "--learn", note)                             # waive and learn at finish
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("edited outside", out)
        import hashlib
        self.assertEqual(self.state()["gate"]["rules_hash"], hashlib.sha256(self.raw_rules()).hexdigest())
        self.assertEqual(self.state("T-002")["gate"]["rules_hash"], hashlib.sha256(self.raw_rules()).hexdigest())


class TestWhatWasAlreadyModifiedAtTheStart(GateCase):
    """A file already modified when the task begins is somebody's work. If the task planned to
    change it, it is the task's. Otherwise it is not judged, and finish says how many were not."""
    test_check_covers_size = False  # these tests need the checker to run on a big change

    TOGETHER = {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"], "why": "w"}
    FORBID = {"id": "R-002", "form": "forbid", "scope": ["src/**"], "pattern": "plan = 7", "why": "never 7"}

    def unjudged(self, out):
        return [ln for ln in out.splitlines() if "not judged" in ln]

    def test_a_planned_path_edited_before_the_start_call_is_the_tasks_change(self):
        self.set_rules(rules=[self.TOGETHER, self.FORBID])
        self.commit("the rules")
        self.write("src/plan.ts", "export const plan = 7\n")              # edited first, start call second
        self.write("src/other.ts", "someone else\n")
        out = self.start(paths="src/plan.ts")
        tree = [ln for ln in out.splitlines() if ln.startswith("tree:")]
        self.assertEqual(len(tree), 1, out)
        self.assertIn("tree: 1 uncommitted path(s) already here that are not this task's", tree[0])
        self.assertIn("1 planned path(s) already modified count as this task's change", tree[0])
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-001 (together): not changed: src/user.ts", out)   # the rules saw the early edit
        self.assertIn("rule R-002 (forbid): src/plan.ts: export const plan = 7", out)
        said = self.unjudged(out)
        self.assertEqual(len(said), 1, out)
        self.assertEqual(said[0], "1 path(s) already modified before this task began were not judged: src/other.ts")

    def test_a_planned_directory_claims_what_is_under_it_and_a_clean_tree_adds_no_line(self):
        self.write("src/plan.ts", "export const plan = 2\n")
        self.write("src/fresh.ts", "export {}\n")
        self.write("src/more1.ts", "export {}\n")
        self.write("src/more2.ts", "export {}\n")
        out = self.start(paths="src/")
        self.assertIn("tree: 4 planned path(s) already modified count as this task's change", out)
        self.assertNotIn("not this task's", out)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("size: 4 files", out)
        self.assertEqual(self.unjudged(out), [])

    def test_the_line_counts_only_what_stayed_as_it_was_and_names_three(self):
        for i in range(5):
            self.write(f"notes/n{i}.md", "not mine\n")
        self.write("README.md", "not mine either\n")
        self.start()
        self.write("notes/n0.md", "now it is mine\n")                    # changed during the task: judged
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.unjudged(out), ["5 path(s) already modified before this task began were not judged: "
                                              "README.md, notes/n1.md, notes/n2.md (+2 more)"])

    def test_the_checker_is_told_too_and_once(self):
        self.write("src/other.ts", "someone else\n")
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish()
        self.assertIn("CHECKER REQUIRED", out)
        self.assertEqual(len(self.unjudged(out)), 1, out)

    def test_a_path_asked_about_later_is_claimed_at_finish_and_the_starting_point_stays(self):
        self.write("src/plan.ts", "export const plan = 7\n")
        self.set_rules(rules=[self.FORBID])
        self.start()
        was = self.state()["gate"]["baseline"]
        self.eaos("rules", "T-001", "--paths", "src/plan.ts")
        self.assertEqual(self.state()["gate"]["baseline"], was)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-002 (forbid): src/plan.ts", out)
        self.assertEqual(self.unjudged(out), [])


class TestTheGateTurnedOnLate(GateCase):
    """`eaos rules <task> --paths` turns the gate on for a task that already exists. If the code
    is not what it was when the task was created, edits were made before the gate could see
    them: the reach is unknown, and the checker runs."""

    def late(self, out, why):
        head = [ln for ln in out.splitlines() if ln.startswith("CHECKER REQUIRED")]
        self.assertEqual(len(head), 1, out)
        self.assertIn("reach unknown: " + why, head[0])

    def test_edits_made_before_the_gate_was_turned_on_go_to_the_checker_by_name(self):
        self.eaos("task", "new", "old way")
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/x.ts")
        self.assertEqual(rc, 0, out + err)
        tree = [ln for ln in out.splitlines() if ln.startswith("tree:")]
        self.assertEqual(len(tree), 1, out)
        self.assertIn("the code changed since this task was created, so the checker will run", tree[0])
        self.eaos("check", "T-001", "--category", "lint", "--cmd", "true")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.late(out, "the code changed in this task before its gate was turned on")
        self.assertEqual([p.split()[1] for p in self.places(out)], [f"src/new{i}.ts" for i in range(4)], out)
        self.assertTrue(all("before the gate was turned on" in p for p in self.places(out)), out)
        self.assertEqual((self.state()["criteria"], self.state()["status"]), ({}, "active"))
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/x.ts")       # asked again: the same answer
        self.assertIn("the code changed since this task was created", out)

    def test_edits_committed_before_the_gate_was_turned_on_are_caught_too(self):
        self.eaos("task", "new", "old way")
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.commit("the work, committed before the gate could see it")
        self.eaos("rules", "T-001", "--paths", "src/x.ts")
        self.eaos("check", "T-001", "--category", "lint", "--cmd", "true")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.late(out, "the code changed in this task before its gate was turned on")

    def test_a_gate_turned_on_before_any_edit_is_an_ordinary_gate(self):
        self.eaos("task", "new", "an item made elsewhere")
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")
        self.assertNotIn("checker will run", out)
        self.assertNotIn("late", self.state()["gate"])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["gate"]["checker"], {"required": False})

    def test_a_task_with_no_starting_snapshot_cannot_rule_it_out(self):
        self.eaos("task", "new", "made by an older runtime")
        path = os.path.join(self.cwd, ".eaos", "T-001", "state.json")
        st = self.state()
        st.pop("start_snapshot")
        with open(path, "w") as f:
            json.dump(st, f)
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")
        self.assertIn("so the checker will run", out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.late(out, "edits made before this task's gate was turned on cannot be ruled out")

    def test_an_item_of_a_goal_is_checked_but_not_handed_the_other_items_files(self):
        # `goal lock` creates every item task up front, so an item is created before the items ahead of it
        # do their work. Its own start call is its real start: with no unit, verdict or check of its own it
        # takes its starting snapshot now, and the earlier item's uncommitted work is "already modified before
        # this task began", not late. (An item that already has a verdict or check stays strict: see below.)
        self.eaos("task", "new", "an item of a goal")
        st = dict(self.state(), goal="T-000")
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json"), "w") as f:
            json.dump(st, f)
        self.write("src/other.ts", "the item before this one\n")       # another item's work, not committed
        out = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")[1]
        self.assertNotIn("checker will run", out)
        self.assertNotIn("late", self.state()["gate"])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertNotIn("reach unknown", out)
        self.assertNotIn("before its gate was turned on", out)
        self.assertNotIn("src/other.ts", "".join(self.places(out)))
        self.assertIn("1 path(s) already modified before this task began were not judged: src/other.ts", out + err)

    def test_an_item_that_already_has_work_of_its_own_stays_strict_about_a_late_gate(self):
        self.eaos("task", "new", "an item of a goal")
        st = dict(self.state(), goal="T-000", checks=[{"id": "0001-test", "category": "test", "exit": 0}])
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json"), "w") as f:
            json.dump(st, f)
        self.write("src/other.ts", "work done before the gate was turned on\n")
        out = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")[1]
        self.assertIn("the code changed since this task was created, so the checker will run", out)
        self.assertEqual(self.state()["gate"]["late"], "changed")

    def test_the_start_call_of_a_new_task_is_never_late(self):
        self.write("src/other.ts", "someone else\n")
        out = self.start()
        self.assertNotIn("checker will run", out)
        self.assertNotIn("late", self.state()["gate"])


class TestTheTreeWasRearranged(GateCase):
    """The gate looks at the work tree. Work moved out of it during the task (to another branch,
    into the stash, behind an ignore rule) is work it cannot see: the reach is unknown, the
    reason is named and the checker runs."""

    def work(self):
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")

    def unknown(self, why, *extra):
        rc, out, err = self.finish("--verdict", self.OK, *extra)
        self.assertEqual(rc, 1, out + err)
        head = [ln for ln in out.splitlines() if ln.startswith("CHECKER REQUIRED")]
        self.assertEqual(len(head), 1, out)
        self.assertIn("reach unknown: ", head[0])
        self.assertIn(why, head[0].split("reach unknown: ")[1])
        self.assertEqual((self.state()["status"], self.state()["criteria"]), ("active", {}))
        return out

    def test_work_put_in_the_stash(self):
        self.start()
        self.work()
        self.git("stash", "push", "-u", "-q", "--", "src")
        self.unknown("the stash holds an entry made during the task")
        self.git("stash", "pop", "-q")
        rc, out, err = self.finish()
        self.assertIn("size: 4 files", out)                     # back in sight: judged as what it is
        self.assertNotIn("stash", out)

    def test_work_committed_on_a_side_branch_and_the_branch_switched_back(self):
        out = self.start()
        branch = re.search(r"\(branch ([^)]+)\)", out).group(1)
        self.git("checkout", "-q", "-b", "side")
        self.work()
        self.git("add", "src")
        self.git("commit", "-q", "-m", "the work, put aside")
        self.git("checkout", "-q", branch)
        self.unknown("another branch moved during the task (side)")

    def test_another_branch_at_finish(self):
        out = self.start()
        branch = re.search(r"\(branch ([^)]+)\)", out).group(1)
        self.git("checkout", "-q", "-b", "feature")
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.unknown(f"the branch changed during the task ({branch} -> feature)")

    def test_an_ignore_file_written_during_the_task_is_named_and_on_the_list(self):
        self.start()
        self.work()
        self.write(".gitignore", "src/new*.ts\n")
        out = self.unknown("an ignore file changed during the task (.gitignore)")
        mine = [p for p in self.places(out) if p.split()[1] == ".gitignore"]
        self.assertEqual(len(mine), 1, out)
        self.assertIn("hides", mine[0])

    def test_the_repositorys_own_ignore_file_changed_during_the_task(self):
        self.start()
        self.work()
        with open(os.path.join(self.cwd, ".git", "info", "exclude"), "a") as f:
            f.write("src/new*.ts\n")
        self.unknown(".git/info/exclude changed during the task")

    def test_a_start_recorded_before_this_was_watched_cannot_be_compared(self):
        self.start()
        st = self.state()
        for k in ("branch", "heads", "stash", "exclude"):
            st["gate"]["baseline"].pop(k)
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json"), "w") as f:
            json.dump(st, f)
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.unknown("could not be compared with the start of the task")

    def test_commits_on_the_tasks_own_branch_and_a_stash_from_before_are_no_reason(self):
        self.write("src/other.ts", "someone else's, stashed before the task\n")
        self.git("stash", "push", "-q")
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.commit("work, committed where it was started")
        self.write("src/lonely.ts", "export const alone = 3\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["gate"]["checker"], {"required": False})

    def test_the_two_calls_ask_git_little_more_than_before(self):
        real, bindir = shutil.which("git"), os.path.join(self.tmp.name, "bin")
        log = os.path.join(self.tmp.name, "git.log")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "git"), "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\nexec "{real}" "$@"\n')
        os.chmod(os.path.join(bindir, "git"), 0o755)
        self.env["PATH"] = bindir + os.pathsep + self.env["PATH"]

        def calls(*words):
            with open(log) as f:
                found = [ln for ln in f if any(w in ln for w in words)]
            os.remove(log)
            return len(found)

        self.start()
        self.assertEqual(calls("for-each-ref", "stash", "symbolic-ref", "branch --show-current", "--git-path"), 1)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(calls("for-each-ref", "stash", "symbolic-ref", "branch --show-current", "--git-path"), 1)


class TestUserLevelRulesAreWatched(GateCase):
    """~/.eaos/rules.json is outside the repository: no diff shows an edit to it. A user-level rule
    that was in force when the task began and is gone or different at finish, and not by this
    task's own doing, is said and sends the work to the checker."""

    G1 = {"id": "G-001", "form": "forbid", "scope": ["**/*.ts"], "pattern": "alone = 2", "why": "never 2"}
    G2 = {"id": "G-002", "form": "note", "scope": ["**/*.ts"], "text": "ask first", "why": "w"}

    def user_file(self):
        return os.path.join(self.tmp.name, "userhome", "rules.json")

    def set_user(self, *rules, **more):
        os.makedirs(os.path.dirname(self.user_file()), exist_ok=True)
        with open(self.user_file(), "w") as f:
            json.dump(dict({"version": 1, "rules": list(rules)}, **more), f)

    def blocked(self):
        self.set_user(self.G1, self.G2)
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule G-001 (forbid): src/lonely.ts", out)

    def lost(self, out, *ids):
        head = [ln for ln in out.splitlines() if ln.startswith("CHECKER REQUIRED")]
        self.assertEqual(len(head), 1, out)
        self.assertIn("user-level rule(s) removed or changed outside this task: " + ", ".join(ids), head[0])
        self.assertEqual(out.count("outside this task"), 1, out)           # said in one line
        mine = [p for p in self.places(out) if "rules.json" in p.split()[1] and "user-level" in p]
        self.assertEqual(len(mine), 1, out)
        for rid in ids:
            self.assertIn(rid, mine[0])

    def test_a_rule_emptied_by_hand_after_it_blocked_finish_sends_the_task_to_the_checker(self):
        self.blocked()
        self.set_user()                                         # the file emptied by hand
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.lost(out, "G-001", "G-002")
        self.assertEqual(self.state()["criteria"], {})
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)                      # accounted for once: it does not come back
        self.assertEqual(self.state()["status"], "closed")

    def test_a_rule_changed_by_hand_is_named_and_the_others_are_not(self):
        self.blocked()
        self.set_user(dict(self.G1, pattern="alone = 3"), self.G2)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.lost(out, "G-001")
        self.assertNotIn("G-002", out)

    def test_an_edit_made_after_the_checker_answered_sends_it_back(self):
        self.blocked()
        self.set_user(self.G2)
        self.finish()
        self.answer_checker()
        self.set_user()
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.lost(out, "G-001", "G-002")                        # no finish settled the first: both are named
        self.assertNotIn("CHK-1", self.state()["criteria"])
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)

    def test_what_other_sessions_legitimately_do_is_not_an_edit(self):
        self.set_user(self.G2)
        self.start()
        self.write("src/lonely.ts", "export const alone = 3\n")
        added = {"id": "G-003", "form": "note", "scope": ["**/*.py"], "text": "another repository's lesson", "why": "w"}
        self.set_user(dict(self.G2, waived=[{"at": "t", "task": "T-9", "reason": "elsewhere"}], kept=True), added)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("user-level", out)

    def test_what_this_task_does_itself_through_the_runtime_is_not_an_edit(self):
        self.set_user(dict(self.G1, pattern="alone = 9"), self.G2)
        self.start("--learn", json.dumps({"form": "forbid", "scope": ["**/*.ts"], "pattern": "alone = 2", "why": "w"}))
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertIn("rule G-003 (forbid): src/lonely.ts", out)
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "G-003=a constant, not a count",
                                   "--learn", json.dumps({"op": "widen", "id": "G-001", "scope": ["**/*.tsx"]}),
                                   "--learn", json.dumps({"op": "keep", "id": "G-002"}))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("outside this task", out)
        self.assertNotIn("CHECKER", out)

    def test_a_rule_the_task_learned_itself_is_watched_from_then_on(self):
        self.start("--learn", json.dumps({"form": "forbid", "scope": ["**/*.ts"], "pattern": "alone = 2", "why": "w"}))
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertIn("rule G-001 (forbid): src/lonely.ts", out)
        os.remove(self.user_file())                             # the whole file removed by hand
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.lost(out, "G-001")

    def test_a_rule_the_repository_switched_off_or_that_is_never_used_is_not_watched(self):
        self.set_user(self.G1, self.G2, {"id": "G-004", "form": "require", "scope": ["**"], "cmd": "true", "why": "w"})
        self.set_rules(off=["G-001"])
        self.start()
        self.assertEqual(sorted(self.state()["gate"]["user_rules"]), ["G-002"])
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.set_user(self.G2)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)


class TestARuleTakenAwayInATaskGoesToTheChecker(GateCase):
    """Removing a rule through --learn is allowed and reported. It is also the one way to get past
    a rule without a waiver, so the task it happens in is checked by someone else."""
    test_check_covers_size = False  # these tests need the checker to run on a big change

    TOGETHER = {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"],
                "why": "the user view reads the plan"}
    REMOVE = json.dumps({"op": "remove", "id": "R-001"})

    def test_removing_the_rule_that_blocks_finish_sends_the_task_to_the_checker(self):
        self.set_rules(rules=[self.TOGETHER])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertIn("rule R-001 (together): not changed: src/user.ts", out)
        rc, out, err = self.finish("--verdict", self.OK, "--learn", self.REMOVE)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("LEARNED: removed R-001")]), 1, out)
        self.assertEqual(self.rules()["rules"], [])                 # the removal itself still happens
        head = [ln for ln in out.splitlines() if ln.startswith("CHECKER REQUIRED")]
        self.assertEqual(len(head), 1, out)
        self.assertIn("rule(s) removed or weakened in this task: R-001", head[0])
        self.assertIn("(level internal)", head[0])
        mine = [p for p in self.places(out) if p.split()[1] == "eaos.rules.json"]
        self.assertEqual(len(mine), 1, out)
        self.assertIn("together on src/plan.ts: with src/user.ts", mine[0])     # what the rule asked
        self.assertEqual(self.state()["criteria"], {})              # the inline verdict was not recorded
        rc, out, err = self.finish("--verdict", self.OK)            # asking again changes nothing
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule(s) removed or weakened in this task: R-001", out)
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_a_removal_after_the_checker_answered_sends_it_back(self):
        self.set_rules(rules=[dict(self.TOGETHER, scope=["src/none.ts"])])
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        rc, out, err = self.finish("--learn", self.REMOVE)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule(s) removed or weakened in this task: R-001", out)
        self.assertNotIn("CHK-1", self.state()["criteria"])
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)

    def test_a_removal_at_the_start_call_says_so_on_its_own_line_and_is_remembered(self):
        self.set_rules(rules=[self.TOGETHER])
        out = self.start("--learn", self.REMOVE, paths="src/plan.ts")
        said = [ln for ln in out.splitlines() if ln.startswith("LEARNED: removed R-001")]
        self.assertEqual(len(said), 1, out)
        self.assertIn("the checker will run for this task", said[0])
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule(s) removed or weakened in this task: R-001", out)

    def test_a_user_level_rule_removed_in_a_task_counts_the_same(self):
        os.makedirs(os.path.join(self.tmp.name, "userhome"))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json"), "w") as f:
            json.dump({"version": 1, "rules": [{"id": "G-001", "form": "forbid", "scope": ["**/*.ts"],
                                                "pattern": "alone = 2", "why": "w"}]}, f)
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--learn", json.dumps({"op": "remove", "id": "G-001"}))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule(s) removed or weakened in this task: G-001", out)
        self.assertNotIn("outside this task", out)                  # the task did it itself, and says so

    def test_adding_widening_and_keeping_a_rule_do_not(self):
        self.set_rules(rules=[self.TOGETHER])
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish(
            "--verdict", self.OK, "--learn", json.dumps({"op": "widen", "id": "R-001", "with": ["src/other.ts"]}),
            "--learn", json.dumps({"op": "keep", "id": "R-001"}),
            "--learn", json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask first", "why": "w"}))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("checker", out.lower())

    def test_a_task_with_no_gate_removes_a_rule_as_it_always_did(self):
        self.set_rules(rules=[self.TOGETHER])
        self.eaos("task", "new", "old way")
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.eaos("check", "T-001", "--category", "lint", "--cmd", "true")
        rc, out, err = self.finish("--verdict", self.OK, "--learn", self.REMOVE)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len([ln for ln in out.splitlines() if ln == "LEARNED: removed R-001"]), 1, out)
        self.assertNotIn("gate", self.state())


class TestARulesFileWithProblems(GateCase):
    """Rules are partly written by a model. A file the runtime did not understand is never
    written, never read as "no rules", and never stops a task from being created."""

    NOTE = json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask first", "why": "w", "level": "repo"})
    MISTYPED = json.dumps({"version": 1, "rules": [
        {"id": "R-001", "form": "forbidden", "scope": ["src/**"], "pattern": "debugger", "why": "w"},
        {"id": "R-002", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"], "why": "kept"}]})

    def broken(self, text, says):
        self.write("eaos.rules.json", text)
        before = self.raw_rules()
        rc, out, err = self.eaos("task", "new", "a task", "--brief", "--paths", "src/lonely.ts",
                                 "--criterion", "AC-1: ok", "--learn", self.NOTE, "--learn", self.NOTE)
        self.assertEqual(rc, 0, out + err)                      # the task exists and the hook can bind it
        self.assertNotIn("Traceback", err)
        self.assertEqual(out.splitlines()[0], "T-001")
        self.assertEqual([ln for ln in out.splitlines() if re.fullmatch(r"T-\d+", ln)], ["T-001"])
        said = [ln for ln in out.splitlines() if "RULES FILE HAS PROBLEMS" in ln]
        self.assertEqual(len(said), 1, out)
        self.assertIn(says, said[0])
        self.assertLessEqual(len(said[0]), 500)
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("LEARN NOT STORED (2 lesson(s))")]), 1, out)
        self.assertNotIn("LEARNED", out)
        self.assertEqual(self.raw_rules(), before)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "userhome", "rules.json")))
        self.assertTrue(self.state()["gate"]["on"])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--learn", self.NOTE)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RULES FILE UNREADABLE", out)
        self.assertIn(says, out)
        self.assertEqual((self.state()["status"], self.state()["criteria"]), ("active", {}))
        self.assertEqual(self.raw_rules(), before)

    def test_not_json(self):
        self.broken('{"rules": [', "not valid JSON")

    def test_a_key_given_twice(self):
        self.broken('{"version": 1, "rules": [], "checks": [], "rules": []}', "`rules` appears twice")

    def test_a_mistyped_rule_form(self):
        self.broken(self.MISTYPED, "rules[0] (R-001): form must be one of")

    def test_a_lesson_without_the_start_call_is_not_stored_either(self):
        self.write("eaos.rules.json", self.MISTYPED)
        before = self.raw_rules()
        rc, out, err = self.eaos("task", "new", "old way", "--learn", self.NOTE)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("LEARN NOT STORED (1 lesson(s))", out)
        self.assertEqual(self.raw_rules(), before)

    def test_a_broken_user_level_file_blocks_learning_and_stops_finish_too(self):
        os.makedirs(os.path.join(self.tmp.name, "userhome"))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json"), "w") as f:
            f.write('{"rules": {"G-001": {}}}')
        out = self.start("--learn", self.NOTE)
        self.assertIn("RULES FILE HAS PROBLEMS", out)
        self.assertIn("LEARN NOT STORED", out)
        self.assertEqual(self.rules()["rules"], [])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RULES FILE UNREADABLE", out)

    def test_entries_of_the_wrong_shape_never_raise(self):
        self.write("eaos.rules.json", json.dumps({
            "version": 1, "off": [3, None],
            "rules": [7, "x", None, {"id": "R-1"}, {"id": "R-2", "form": "together", "scope": ["src/**"], "with": "a.ts",
                                                   "waived": 3}],
            "critical": [5, {"paths": "src"}, {"paths": [1]}], "checks": ["x", {"name": "n"}, None]}))
        os.makedirs(os.path.join(self.tmp.name, "userhome"))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json"), "w") as f:
            json.dump({"version": 1, "rules": [9, None, [1]], "checks": "x"}, f)
        calls = [("task", "new", "t", "--brief", "--paths", "src/plan.ts", "--criterion", "AC-1: ok", "--learn", self.NOTE),
                 ("task", "new", "an item made elsewhere"),
                 ("rules", "T-002", "--paths", "src/plan.ts"),
                 ("rules", "T-001"),
                 ("finish", "T-001", "--verdict", self.OK, "--waive", "R-2=because"),
                 ("finish", "T-002", "--learn", self.NOTE)]
        for call in calls:
            rc, out, err = self.eaos(*call)
            self.assertNotIn("Traceback", out + err, f"{call}: {err}")
            self.assertIn(rc, (0, 1), f"{call}: {out}{err}")
        self.assertIn("cannot be applied and will stop finish", self.eaos("rules", "T-002", "--paths", "src/plan.ts")[1])

    def test_the_gate_reads_rules_only_through_the_rules_module(self):
        with open(EAOS, encoding="utf-8") as f:
            src = f.read()
        block = src[src.index("def _mod(name):"):src.index("def cmd_finish(args):")]
        direct = re.findall(r"""\w+\[["'](?:rules|checks|critical|off)["']\]""", block)
        self.assertEqual(direct, [], "a non-dict entry in one of these lists would raise here")


class TestCommandsRunOnlyFromTheRepositoryFile(GateCase):
    def test_user_level_commands_never_run_and_are_said_once_at_both_calls(self):
        os.makedirs(os.path.join(self.tmp.name, "userhome"))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json"), "w") as f:
            json.dump({"version": 1, "checks": [{"name": "x", "cmd": "touch PWNED-check"}], "rules": [
                {"id": "G-001", "form": "require", "scope": ["**"], "cmd": "touch PWNED-rule", "why": "w"}]}, f)
        out = self.start()
        self.assertEqual(out.count("IGNORED user-level require rule G-001"), 1, out)
        self.assertEqual(out.count("IGNORED user-level checks (1)"), 1, out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(out.count("IGNORED user-level require rule G-001"), 1, out)
        self.assertEqual(out.count("IGNORED user-level checks (1)"), 1, out)
        self.assertEqual([n for n in os.listdir(self.cwd) if n.startswith("PWNED")], [])


class TestLearningLooksAtTheCodebase(GateCase):
    def lesson(self, **parts):
        return json.dumps(dict({"form": "forbid", "pattern": "debugger", "why": "no debugger", "level": "repo"}, **parts))

    def test_a_place_that_matches_no_file_is_warned_about(self):
        out = self.start("--learn", json.dumps({"form": "together", "scope": ["src/plan.ts"],
                                                "with": ["src/nothere.ts"], "why": "w"}))
        self.assertIn("LEARNED: R-001 (together, repo); WARNING: `src/nothere.ts` in with matches no tracked file", out)

    def test_a_pattern_too_slow_for_the_codebase_is_rejected_and_not_stored(self):
        self.write("src/big.min.js", "a" * 100_000)       # one long line: `a.*a.*a.*b` never gets through it
        self.commit("a minified bundle")
        out = self.start("--learn", self.lesson(scope=["src/**"], pattern="a.*a.*a.*b"))
        rejected = [ln for ln in out.splitlines() if ln.startswith("LEARN REJECTED")]
        self.assertEqual(len(rejected), 1, out)
        self.assertIn("pattern too slow", rejected[0])
        self.assertNotIn("LEARNED", out)
        self.assertEqual(self.rules()["rules"], [])

    def test_a_skipped_file_makes_the_answer_partial_only_for_a_rule_that_covers_it(self):
        self.write("package-lock.json", "{" + " " * 450_000 + "}\n")
        self.commit("a lockfile too large to read")
        out = self.start("--learn", self.lesson(scope=["src/**"]),
                         "--learn", self.lesson(scope=["package-lock.json"], pattern="integrity-x"))
        learned = [ln for ln in out.splitlines() if ln.startswith("LEARNED")]
        self.assertEqual(len(learned), 2, out)
        self.assertIn("the codebase is clean of it", learned[0])
        self.assertIn("not all of it could be read", learned[1])


class TestOnlyNewFailuresBlock(GateCase):
    """A check that already failed when the task began does not stop its finish: only failure
    lines that are new do. The start call runs each check once and keeps what a failing one
    printed, with line numbers, counts and durations taken out."""

    # A stand-in for a linter: a path line and one line per `var` in each file that has any,
    # then a coloured total with the run number and a duration. Exit 1 when it found any.
    LINT = r"""#!/bin/sh
echo x >> "$RUNS"
n=0
for f in src/*.ts; do
  c=$(grep -c "^var " "$f")
  [ "$c" -gt 0 ] || continue
  printf '\n%s\n' "$PWD/$f"
  grep -n "^var " "$f" | sed 's/^\([0-9]*\):.*/  \1:1  error  Unexpected var  no-var/'
  n=$((n + c))
done
[ "$n" -gt 0 ] || exit 0
printf '\n\033[31m✖ %s problems\033[0m (run %s, 0.%ss)\n' "$n" "$(wc -l < "$RUNS" | tr -d ' ')" "$n"
exit 1
"""
    CHECKS = [{"name": "lint", "category": "lint", "cmd": "sh tools/lint.sh"},
              {"name": "test", "category": "test", "cmd": "true"}]
    ALREADY = "already failing before this task: lint; finish will block only on failure lines that are new"
    SAME = "check lint: still failing as before the task, no new failure lines"
    CLOSED = "OK: T-001 closed (verdict=verified, close_revision=1)"

    def setUp(self):
        super().setUp()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.env["RUNS"] = self.runs
        self.write("tools/lint.sh", self.LINT)
        self.write("src/legacy.ts", "var a = 1\nexport const b = 2\nvar c = 3\n")
        self.commit("a linter, and code that already fails it")
        self.set_rules(checks=self.CHECKS)

    def ran(self):
        """How many times the linter has run."""
        if not os.path.isfile(self.runs):
            return 0
        with open(self.runs) as f:
            return len(f.read().splitlines())

    def kept(self, tid="T-001"):
        with open(os.path.join(self.cwd, ".eaos", tid, "checks-start.json")) as f:
            return json.load(f)["checks"]

    def new_task(self, title, paths="src/lonely.ts"):
        rc, out, err = self.eaos("task", "new", title, "--brief", "--paths", paths, "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        return out

    def make_it_clean(self):
        self.write("src/legacy.ts", "export const b = 2\n")
        self.git("commit", "-q", "-m", "no var left", "src/legacy.ts")

    def test_the_start_call_runs_each_check_once_and_says_it_in_one_line(self):
        out = self.start()
        lines = out.splitlines()
        self.assertEqual(lines[-3:], ["gate will run: lint, test", self.ALREADY, "when done: eaos finish T-001"])
        self.assertEqual(len(lines), 7, out)       # the five of a repository whose checks pass, "who builds", and that one
        self.assertEqual(self.ran(), 1)
        lint = self.kept()["sh tools/lint.sh"]
        self.assertEqual((lint["name"], lint["exit"]), ("lint", 1))
        self.assertEqual(sorted(lint["lines"].values()), [1, 1, 2])    # the path, the total, two errors alike
        self.assertEqual(self.kept()["true"]["exit"], 0)
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json")) as f:
            state = f.read()
        for key in lint["lines"]:
            self.assertNotIn(key, state)            # kept beside the task, not in its state

    def test_failing_before_and_the_same_after_does_not_block(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        lines = [x for x in out.splitlines() if not x.startswith("for the person, when they want this on a branch")]
        self.assertEqual(lines[0], self.SAME)
        self.assertEqual(len(lines), 7, out)        # the six of a task whose checks pass, and that one
        self.assertEqual(lines[-1], self.CLOSED + "; already failing before the task and still failing, "
                                                  "with no new failure lines: lint")
        self.assertEqual(self.state()["status"], "closed")
        with open(os.path.join(self.cwd, ".eaos", "T-001", "artifacts", "final-report.md")) as f:
            self.assertIn("already failing before the task and still failing, with no new failure lines: lint",
                          f.read())

    def test_it_counts_as_the_executed_check_when_no_other_check_ran(self):
        self.set_rules(checks=self.CHECKS[:1])
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", "AC-1=verified: lint ran through the gate")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(self.SAME, out)

    def test_only_line_numbers_and_durations_differ(self):
        self.start(paths="src/legacy.ts")
        self.write("src/legacy.ts", "// both moved down\n\nvar a = 1\nexport const b = 22\n\n\n\n\n\n\n\nvar c = 3\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(self.SAME, out)
        self.assertEqual(self.ran(), 2)             # run 1 at the start, run 2 at finish: the total line differs

    def test_one_new_failure_line_blocks_and_only_what_is_new_is_printed(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\nvar d = 4\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        lines = out.splitlines()
        self.assertEqual(lines[0], "NOT READY: T-001. Nothing was reported or closed.")
        self.assertRegex(lines[1], r"^check lint failed with 2 new failure line\(s\) since the start call "
                                   r"\(all it printed: \.eaos/T-001/checks/\d+-lint\.log\):$")
        self.assertEqual(lines[2:4], ["  src/lonely.ts",
                                      "  2:1 error Unexpected var no-var (3 like it now, 2 at the start call)"])
        self.assertEqual(len(lines), 5, out)
        self.assertNotIn("legacy", out)
        self.assertEqual(self.state()["status"], "active")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(self.SAME, out)

    def test_one_more_of_a_line_that_was_already_there_is_new(self):
        self.start(paths="src/legacy.ts")
        self.write("src/legacy.ts", "var a = 1\nexport const b = 2\nvar c = 3\nvar e = 5\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("check lint failed with 1 new failure line(s) since the start call", out)
        self.assertIn("  4:1 error Unexpected var no-var (3 like it now, 2 at the start call)", out.splitlines())

    def test_more_new_lines_than_fifteen_are_counted(self):
        self.start()
        self.write("src/lonely.ts", "".join(f"var v{i} = {i}\n" for i in range(30)))
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        lines = out.splitlines()
        self.assertIn("check lint failed with 31 new failure line(s) since the start call", lines[1])
        self.assertEqual(len([ln for ln in lines if "Unexpected var" in ln]), 14)       # and the path line
        self.assertEqual(lines[17], "  (+16 more new failure line(s))")
        self.assertEqual(len(lines), 19, out)

    def test_passing_before_and_failing_after_blocks_as_it_always_did(self):
        self.make_it_clean()
        out = self.start()
        self.assertEqual(len(out.splitlines()), 6, out)         # five, and the "who builds" line
        self.assertNotIn("already failing", out)
        self.write("src/lonely.ts", "var d = 4\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        lines = out.splitlines()
        self.assertEqual(len(lines), 3, out)
        self.assertRegex(lines[1], r"^check lint failed: CHECK FAILED: lint exit=1 snapshot=[0-9a-f]{12} "
                                   r"log=\.eaos/T-001/checks/\d+-lint\.log$")

    def test_failing_before_and_passing_after_is_simply_a_pass(self):
        self.start(paths="src/legacy.ts")
        self.write("src/legacy.ts", "export const b = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        lines = [x for x in out.splitlines() if not x.startswith("for the person, when they want this on a branch")]
        self.assertEqual((len(lines), lines[-1]), (6, self.CLOSED), out)
        self.assertNotIn("failing", out)

    def test_a_check_that_was_not_run_at_the_start_blocks_and_says_there_is_nothing_to_compare_with(self):
        self.set_rules(checks=[dict(self.CHECKS[0], when=["docs/**"]), self.CHECKS[1]])
        out = self.start()
        self.assertNotIn("already failing", out)
        self.assertEqual(self.ran(), 0)             # it does not apply to the planned path
        self.write("docs/a.md", "a page\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("check lint failed, and there is no starting result to compare with (it was not run at "
                      "the start call): CHECK FAILED: lint exit=1", out)
        self.assertEqual(len(out.splitlines()), 3, out)

    def test_a_check_named_for_files_under_a_planned_directory_is_run_at_the_start(self):
        self.set_rules(checks=[dict(self.CHECKS[0], when=["src/*.ts"]), self.CHECKS[1]])
        out = self.start(paths="src/")
        self.assertIn(self.ALREADY, out.splitlines())
        self.assertEqual(self.ran(), 1)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(self.SAME, out)

    def test_a_check_that_fails_without_a_word_cannot_be_compared(self):
        self.set_rules(checks=[{"name": "quiet", "category": "lint", "cmd": "false"}])
        out = self.start()
        why = "it failed without printing anything at the start call"
        self.assertEqual(out.splitlines()[-2], f"no starting result to compare with for quiet ({why}): "
                                               f"finish will block while it fails")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"check quiet failed, and there is no starting result to compare with ({why}): CHECK FAILED", out)

    def test_a_check_that_prints_more_different_lines_than_the_cap_cannot_be_compared(self):
        many = ("awk 'BEGIN{for(i=0;i<5001;i++){s=\"\";n=i;do{s=s sprintf(\"%c\",97+n%26);n=int(n/26)}"
                "while(n>0);print s};exit 1}'")
        self.set_rules(checks=[{"name": "noisy", "category": "lint", "cmd": many}, self.CHECKS[0]])
        out = self.start()
        why = "it printed more than 5000 different lines at the start call"
        self.assertEqual(out.splitlines()[-2], self.ALREADY + f"; no starting result to compare with for noisy "
                                               f"({why}): finish will block while it fails")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"check noisy failed, and there is no starting result to compare with ({why}): CHECK FAILED", out)
        self.assertIn(self.SAME, out)

    def test_a_check_that_times_out_at_the_start_has_no_starting_result(self):
        self.set_rules(checks=[{"name": "slow", "category": "test", "cmd": "sleep 3; exit 1"}])
        self.eaos("task", "new", "started the old way")
        rt = runtime()
        rt.GATE_CHECK_TIMEOUT = 1
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.cwd)
        with mock.patch.dict(os.environ, self.env, clear=True):
            lines = rt.gate_begin("T-001", ["src/lonely.ts"])
        self.assertIn("no starting result to compare with for slow (it timed out at the start call): "
                      "finish will block while it fails", lines)
        self.assertEqual(self.kept()["sleep 3; exit 1"].get("lines"), None)
        self.assertEqual(os.listdir(os.path.join(self.cwd, ".eaos", "checks-start"))
                         if os.path.isdir(os.path.join(self.cwd, ".eaos", "checks-start")) else [], [])   # not cached

    def test_another_exit_code_with_no_new_line_is_said_and_does_not_block(self):
        # some tools exit with the number of failures: a task that fixes one must not be stopped for it
        self.bare()
        self.set_rules(checks=[{"name": "tool", "category": "lint",
                                "cmd": "echo broken; grep -q fixed src/lonely.ts && exit 4; exit 5"}])
        self.start()
        self.write("src/lonely.ts", "// fixed one\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(out.splitlines()[0], "check tool (exit code 4, it was 5 at the start call): still failing "
                                              "as before the task, no new failure lines")

    def test_a_check_that_does_not_run_to_its_end_is_a_new_failure_even_with_no_new_line(self):
        self.set_rules(checks=[{"name": "tool", "category": "lint",
                                "cmd": "echo broken; grep -q crash src/lonely.ts && exit 137; exit 1"}])
        self.start()
        self.write("src/lonely.ts", "// crash\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("check tool failed with 1 new failure line(s) since the start call", out)
        self.assertIn("  exit code 137: it did not run to its end (it was 1 at the start call)", out.splitlines())

    def test_a_check_that_cannot_run_at_the_start_has_no_starting_result(self):
        self.set_rules(checks=[{"name": "gone", "category": "lint", "cmd": "no-such-linter-here --all"}])
        out = self.start()
        why = "it did not run to its end at the start call (exit code 127)"
        self.assertEqual(out.splitlines()[-2], f"no starting result to compare with for gone ({why}): "
                                               f"finish will block while it fails")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)      # a check that never ran is not an executed check
        self.assertIn(f"check gone failed, and there is no starting result to compare with ({why}): CHECK FAILED", out)

    def test_a_second_task_from_the_same_tree_does_not_run_the_check_again(self):
        self.assertIn(self.ALREADY, self.new_task("one"))
        self.assertEqual(self.ran(), 1)
        self.assertIn(self.ALREADY, self.new_task("two"))
        self.assertEqual(self.ran(), 1)
        self.assertEqual(self.kept("T-002"), self.kept("T-001"))

    def test_another_commit_or_another_modified_file_is_another_tree(self):
        self.new_task("one")
        self.assertEqual(self.ran(), 1)
        self.write("src/other.ts", "export const other = 2\n")           # a modified file
        self.new_task("two")
        self.assertEqual(self.ran(), 2)
        self.new_task("three")                                          # the same modified tree
        self.assertEqual(self.ran(), 2)
        self.write("src/other.ts", "export const other = 3\n")           # the same file, modified differently
        self.new_task("four")
        self.assertEqual(self.ran(), 3)
        self.git("commit", "-q", "-m", "other", "src/other.ts")          # a clean tree at another commit
        self.new_task("five")
        self.assertEqual(self.ran(), 4)

    def test_a_task_started_the_old_way_runs_nothing_at_the_start(self):
        rc, out, err = self.eaos("task", "new", "old way")
        self.assertEqual((rc, out.strip()), (0, "T-001"))
        self.assertEqual(self.ran(), 0)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "T-001", "checks-start.json")))
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)          # as before: no check ran through the runtime
        self.assertIn("no check has passed through the runtime", out + err)
        self.assertEqual(self.ran(), 0)

    def test_turning_the_gate_on_later_takes_the_starting_results_and_asking_again_moves_nothing(self):
        self.eaos("task", "new", "started the old way")
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")
        self.assertIn(self.ALREADY, out.splitlines())
        self.assertEqual(self.ran(), 1)
        self.write("src/lonely.ts", "export const alone = 2\nvar d = 4\n")     # another tree now
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")
        self.assertIn(self.ALREADY, out.splitlines())
        self.assertEqual(self.ran(), 1)
        self.assertEqual(sorted(self.kept()["sh tools/lint.sh"]["lines"].values()), [1, 1, 2])

    def test_a_planned_path_edited_before_the_start_call_sends_the_check_to_the_checker(self):
        self.write("src/lonely.ts", "export const alone = 2\nvar d = 4\n")     # its failure is in the starting result
        out = self.start()
        self.assertIn("1 planned path(s) already modified count as this task's change", out)
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertIn("check lint already failed at a start call made after 1 path(s) of this task were modified", out)
        self.assertEqual(len([p for p in self.places(out) if p.split()[1] == "src/lonely.ts"]), 1, out)
        self.assertIn("  already run against this exact tree, do not run again: read a check's log instead. "
                      "Spend your effort on behaviour.", out.splitlines())
        self.assertRegex(out, r"\n    lint \d{4}: exit \d+, still failing as before the task, with no new failure "
                              r"lines, log \S+-lint\.log\n    test \d{4}: passed \(exit 0\), log \S+-test\.log\n")
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.ran(), 2)             # the same code: the answer is kept, the check is not run again

    def test_a_check_that_writes_files_at_the_start_has_no_starting_result_and_its_files_are_not_the_tasks(self):
        self.set_rules(checks=[{"name": "messy", "category": "test", "cmd": "echo made > report.txt; echo bad; exit 1"}])
        out = self.start()
        self.assertIn("no starting result to compare with for messy (it changed files while it ran at the start "
                      "call): finish will block while it fails", out.splitlines())
        self.assertIn("tree: 1 uncommitted path(s) already here that are not this task's", out)
        self.assertIn("report.txt", self.state()["gate"]["baseline"]["dirty"])

    def test_a_repository_whose_checks_pass_prints_what_it_printed_before(self):
        """Counted on the commit before the starting results existed (cd9b3e8): five lines from
        the start call, six from finish. Not one more. The start call has since gained one line,
        on purpose: who builds, from routing.yaml alone (delegation by tier)."""
        self.make_it_clean()
        out = self.start()
        self.assertEqual([re.sub(r"\(branch \S+\)$", "(branch B)", ln) for ln in out.splitlines()],
                         ["T-001", "tree: clean (branch B)",
                          "who builds: you, if you run on sonnet or a cheaper model. A builder, if you run on a "
                          "dearer one (unit start): then find which files change and do not read them through: the "
                          "builder reads the code.",
                          "planned: src/lonely.ts", "gate will run: lint, test", "when done: eaos finish T-001"])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        lines = [x for x in out.splitlines() if not x.startswith("for the person, when they want this on a branch")]
        self.assertEqual(lines[:4], ["| Criterion | Verdict | Evidence |", "|---|---|---|",
                                     "| AC-1 | verified | lint and test ran through the gate |",
                                     "OK: all recorded criteria pass"])
        self.assertTrue(lines[4].startswith("OK: report skeleton written to "), out)
        self.assertEqual(lines[5:], [self.CLOSED])
        self.assertEqual(err, "")


class TestPlannedPathsThatNameNothing(GateCase):
    """EAOS run from a directory below the top of the repository, with planned paths given from
    the top: as given they name nothing, so no rule could match them. The start call reads them
    from where it runs and says so; a path that names nothing either way is warned about."""

    def setUp(self):
        super().setUp()
        self.write("platform/src/app/page.ts", "export const page = 1\n")
        self.write("platform/src/app/billing.ts", "export const bill = 1\n")
        self.commit("a platform directory")
        self.sub = os.path.join(self.cwd, "platform")
        # its own rules file makes platform/ a project of its own: state is kept there too
        self.write("platform/eaos.rules.json", json.dumps({
            "checks": [{"name": "lint", "category": "lint", "cmd": "true"}],
            "rules": [{"id": "R-001", "form": "together", "scope": ["src/app/page.ts"],
                       "with": ["src/app/billing.ts"], "why": "w"}]}))
        self.eaos_in(self.sub, "init")

    def start_below(self, paths):
        rc, out, err = self.eaos_in(self.sub, "task", "new", "a task", "--brief", "--paths", paths,
                                    "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        return out

    def corrected(self, out):
        return [ln for ln in out.splitlines() if "top of the repository" in ln]

    def test_a_path_given_from_the_top_is_read_from_the_directory_eaos_runs_in(self):
        out = self.start_below("platform/src/app/page.ts")
        self.assertEqual(self.corrected(out), ["1 planned path(s) were given from the top of the repository and are "
                                               "read from here (platform/): platform/src/app/page.ts -> src/app/page.ts"])
        self.assertIn("planned: src/app/page.ts", out.splitlines())
        self.assertIn("rule R-001 change-together: src/app/billing.ts", out)     # the rule the lead most needs
        with open(os.path.join(self.sub, ".eaos", "T-001", "state.json")) as f:
            self.assertEqual(json.load(f)["paths"], ["src/app/page.ts"])
        self.assertNotIn("WARNING", out)

    def test_the_corrected_path_claims_a_file_already_modified(self):
        self.write("platform/src/app/page.ts", "export const page = 2\n")
        out = self.start_below("platform/src/app/page.ts")
        self.assertIn("1 planned path(s) already modified count as this task's change", out)

    def test_a_file_to_be_created_is_corrected_too_and_a_path_that_is_right_is_left_alone(self):
        out = self.start_below("platform/src/app/new.ts,src/app/billing.ts")
        self.assertEqual(len(self.corrected(out)), 1, out)
        self.assertIn("platform/src/app/new.ts -> src/app/new.ts", out)
        self.assertIn("planned: src/app/new.ts, src/app/billing.ts", out.splitlines())
        self.assertNotIn("WARNING", out)

    def test_several_are_said_in_one_line(self):
        out = self.start_below("platform/src/app/page.ts,platform/src/app/billing.ts,platform/src")
        self.assertEqual(self.corrected(out), ["3 planned path(s) were given from the top of the repository and are "
                                               "read from here (platform/): platform/src/app/page.ts -> src/app/page.ts "
                                               "(+2 more)"])
        self.assertIn("planned: src/app/page.ts, src/app/billing.ts, src", out.splitlines())

    def test_a_path_that_names_nothing_is_warned_about_in_one_line_with_three_and_a_count(self):
        out = self.start(paths="src/nothere/a.ts,src/lonely.ts,lib/**/*.go,nope/b.ts,nope/c.ts")
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("WARNING")],
                         ["WARNING: 4 planned path(s) name nothing here (no file, no directory, no tracked file "
                          "matches), so no rule can match them: src/nothere/a.ts, lib/**/*.go, nope/b.ts (+1 more)"])
        self.assertIn("planned: src/nothere/a.ts, src/lonely.ts, lib/**/*.go, nope/b.ts, nope/c.ts", out.splitlines())
        self.assertEqual(self.corrected(out), [])

    def test_below_the_top_a_path_that_names_nothing_either_way_is_warned_about(self):
        out = self.start_below("platform/lib/zz/a.ts")
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("WARNING")],
                         ["WARNING: 1 planned path(s) name nothing here (no file, no directory, no tracked file "
                          "matches), so no rule can match them: platform/lib/zz/a.ts"])
        self.assertEqual(self.corrected(out), [])

    def test_what_names_something_or_is_about_to_is_neither_corrected_nor_warned_about(self):
        out = self.start(paths="src/lonely.ts,src,src/*.ts,lonely.ts,src/new.ts,newfile.md,/src/plan.ts,./src/user.ts")
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.corrected(out), [])
        self.assertEqual(self.state()["paths"], ["src/lonely.ts", "src", "src/*.ts", "lonely.ts", "src/new.ts",
                                                 "newfile.md", "/src/plan.ts", "./src/user.ts"])


class TestTiedByConventionAndSecondRound(GateCase):
    """A route's loading skeleton is tied to the page by the framework, not by an import: the
    start call names it with the reason, and finish says when it did not change. And a checker
    asked a second time is told what the first check failed and what changed since."""
    test_check_covers_size = False  # these tests need the checker to run on a big change

    def setUp(self):
        super().setUp()
        self.write("app/dash/view.tsx", "export const view = 1\n")
        self.write("app/dash/page.tsx", "import { view } from './view'\n")
        self.write("app/dash/loading.tsx", "export const skeleton = 1\n")
        self.commit("a dashboard")

    def test_the_start_call_names_the_tied_file_and_why(self):
        out = self.start(paths="app/dash/view.tsx")
        self.assertIn("  tied by convention: app/dash/loading.tsx (the loading skeleton of this route", out)
        self.assertNotIn("tied by convention", self.start_other())

    def start_other(self):
        rc, out, err = self.eaos("task", "new", "another task", "--brief", "--paths", "src/lonely.ts",
                                 "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        return out

    def test_a_small_change_that_leaves_the_tied_file_alone_is_told_so_and_still_closes(self):
        self.start(paths="app/dash/view.tsx")
        self.write("app/dash/view.tsx", "export const view = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("tied by convention and not changed: app/dash/loading.tsx", out)

    def test_changing_the_tied_file_too_says_nothing(self):
        self.start(paths="app/dash/view.tsx,app/dash/loading.tsx")
        self.write("app/dash/view.tsx", "export const view = 2\n")
        self.write("app/dash/loading.tsx", "export const skeleton = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("tied by convention", out)

    def test_the_checker_gets_the_tied_file_with_its_reason(self):
        self.start(paths="app/dash/view.tsx")
        self.write("app/dash/view.tsx", "".join(f"export const v{i} = {i}\n" for i in range(170)))
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        place = [ln for ln in self.places(out) if "app/dash/loading.tsx" in ln]
        self.assertEqual(len(place), 1, out)
        self.assertIn("the loading skeleton of this route", place[0])
        self.assertIn("not changed", place[0])

    def test_a_changed_skeleton_is_not_said_to_be_used_by_its_namesakes(self):
        self.write("app/other/page.tsx", "import { spin } from './loading'\nexport const p = spin\n")
        self.write("app/other/loading.tsx", "export const spin = 1\n")
        self.commit("another route")
        self.start(paths="app/dash/view.tsx,app/dash/loading.tsx")
        self.write("app/dash/view.tsx", "".join(f"export const v{i} = {i}\n" for i in range(170)))
        self.write("app/dash/loading.tsx", "export const skeleton = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("uses loading.tsx", out)
        self.assertIn("app/dash/page.tsx (uses view.tsx)", out)

    def test_asking_again_for_the_same_code_keeps_the_verdicts_given_and_says_what_is_missing(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        places = [p["id"] for p in self.state()["gate"]["checker"]["places"]]
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        for pid in places[:-1]:
            self.eaos("verify", "T-001", "--criterion", pid, "--verdict", "verified", "--evidence", "unaffected: x")
        asked = self.state()["gate"]["checker"]["asked_seq"]
        rc, out, err = self.finish()                    # the checker closing too early, or the lead asking twice
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"still without a verdict since this was asked: {places[-1]}, CHK-1. The verdicts already "
                      f"given stand", out)
        st = self.state()
        self.assertEqual(st["gate"]["checker"]["asked_seq"], asked)
        self.assertEqual(st["criteria"][places[0]]["verdict"], "verified")
        self.eaos("verify", "T-001", "--criterion", places[-1], "--verdict", "verified", "--evidence", "unaffected: y")
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")
        rc, out, err = self.finish()                    # only the two that were missing had to be given
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_verdicts_with_no_checker_started_are_refused_in_plain_words_until_one_is(self):
        # a session the hook has bound: the count of units started is then part of the answer
        self.start()
        rc, out, err = self.eaos("session", "bind", "T-001", "--session", "s-hooked")
        self.assertEqual(rc, 0, out + err)
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()                           # verdicts, but nobody was started: the maker's own
        for _ in range(2):                              # and asking again does not change that
            rc, out, err = self.finish()
            self.assertEqual(rc, 1, out + err)
            self.assertIn("no checker has been started since this was asked: start a new `eaos-checker`", out)
        rc, out, err = self.eaos("spawn", "T-001", "--agent", "eaos-checker")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.finish()                    # those verdicts came before it was started
        self.assertEqual(rc, 1, out + err)
        self.assertIn("still without a verdict since this was asked: ", out)
        self.assertIn("CHK-1", out)
        self.answer_checker()                           # the checker's own, after it was started
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)

    def ask_twice(self, failed=True):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, first, err = self.finish()
        self.assertEqual(rc, 1, first + err)
        self.assertNotIn("second round", first)
        self.assertIn("kept in .eaos/T-001/scratch/ (never committed)", first)
        self.assertNotIn("reuse the last round's work", first)
        self.assertNotIn("stands (round", first)            # round 1 is as it was
        self.assertNotIn("This round's reading", first)
        self.assertNotIn("carried", self.state()["gate"]["checker"])
        self.answer_checker()
        if failed:
            self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "failed",
                      "--evidence", "the list is empty when it should show three rows")
        self.write("src/new0.ts", "export const fixed = 1\n")
        self.write("src/more.ts", "export const more = 1\n")
        rc, second, err = self.finish()
        self.assertEqual(rc, 1, second + err)
        return second

    def test_a_second_round_is_told_what_failed_and_what_changed_since(self):
        out = self.ask_twice()
        self.assertIn("second round: the check before this one, at snapshot", out)
        self.assertIn("failed: AC-1 (the list is empty when it should show three rows)", out)
        self.assertIn("changed since then: src/more.ts, src/new0.ts (see it: git diff ", out)
        self.assertIn("do not check the rest again from nothing", out)
        self.assertIn("reuse the last round's work, do not build it again: its scratch scripts and pages in "
                      ".eaos/T-001/scratch/", out)
        checker = self.state()["gate"]["checker"]
        self.assertEqual(checker["round"], 2)
        a, b = checker["since"]["tree"], checker["tree"]
        r = subprocess.run(["git", "diff", "--name-only", a, b], cwd=self.cwd, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["src/more.ts", "src/new0.ts"])     # the command it was given works
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)

    def test_a_place_the_changes_since_do_not_reach_keeps_its_verdict(self):
        out = self.ask_twice()
        checker = self.state()["gate"]["checker"]
        paths = {p["id"]: p["path"] for p in checker["places"]}
        self.assertEqual(sorted(paths.values()), ["src/lonely.ts", "src/other.ts", "src/plan.ts", "src/user.ts"])
        self.assertEqual(checker["carried"], {pid: 1 for pid in paths})
        for pid, path in paths.items():
            self.assertIn(f"    {pid} {path}: stands (round 1)", out)
            self.assertNotIn(f"--criterion {pid} ", out)        # not asked again, not graded as a criterion
            self.assertEqual(self.state()["criteria"][pid]["carried"], 1)
        self.assertNotIn("account for every place below", out)
        a, b = checker["since"]["tree"], checker["tree"]
        self.assertIn(f"This round's reading is what changed since the last round (git diff {a} {b}): 2 file(s), "
                      f"3 line(s)", out)
        self.assertIn("aim for about 10 commands", out)
        self.assertEqual(checker["delta"], {"files": 2, "lines": 3})

    def test_carried_verdicts_alone_do_not_close_while_a_failed_item_is_not_graded_again(self):
        self.ask_twice()
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")
        rc, out, err = self.finish()
        self.assertNotEqual(rc, 0, out + err)
        self.assertNotEqual(self.state()["status"], "closed")
        self.assertIn("AC-1", out + err)
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "three rows now")
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_a_place_the_changes_since_reach_is_asked_again(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "failed", "--evidence", "wrong plan")
        self.write("src/plan.ts", "export const plan = 2\n")      # src/user.ts uses it
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        checker = self.state()["gate"]["checker"]
        paths = {p["path"]: p["id"] for p in checker["places"]}
        self.assertNotIn("src/plan.ts", paths)                    # changed: no longer a place
        self.assertNotIn(paths["src/user.ts"], checker["carried"])
        self.assertIn(f"    {paths['src/user.ts']} src/user.ts (", out)
        self.assertNotIn(paths["src/user.ts"], self.state()["criteria"])
        self.assertIn("account for every place below", out)
        self.assertEqual(sorted(checker["carried"]), sorted(paths[p] for p in ("src/lonely.ts", "src/other.ts")))
        rc, out, err = self.finish()                  # the question stands as asked: the carried are not missing
        self.assertIn(f"still without a verdict since this was asked: {paths['src/user.ts']}, CHK-1.", out)

    def test_nothing_stands_where_the_reach_of_the_changes_is_not_known(self):
        rt = runtime()
        prev = {"round": 1, "places": [{"id": "P-001", "path": "a.ts"}, {"id": "P-002", "path": "b.ts"}]}
        criteria = {"P-001": {"verdict": "verified", "seq": 9}, "P-002": {"verdict": "verified", "seq": 3}}
        now = [{"id": "P-001", "path": "b.ts"}, {"id": "P-002", "path": "a.ts"}]
        self.assertEqual(rt._standing_places(prev, criteria, now, None, 5), {})        # reach not known
        self.assertEqual(rt._standing_places(prev, criteria, now, set(), None), {})    # no checker answered it
        # renumbered by path; a verdict from before the question was asked (seq 3 <= 5) does not stand
        self.assertEqual(rt._standing_places(prev, criteria, now, set(), 5), {"P-002": (1, criteria["P-001"])})
        self.assertEqual(rt._standing_places(prev, criteria, now, {"a.ts"}, 5), {})   # touched: asked again
        criteria["P-001"]["verdict"] = "failed"
        self.assertEqual(rt._standing_places(prev, criteria, now, set(), 5), {})      # failed: always asked again
        # carried once already: it keeps the round it was given in
        prev2 = {"round": 2, "carried": {"P-001": 1}, "places": [{"id": "P-001", "path": "a.ts"}]}
        old = {"P-001": {"verdict": "verified", "seq": 2, "carried": 1}}
        self.assertEqual(rt._standing_places(prev2, old, [{"id": "P-001", "path": "a.ts"}], set(), 5),
                         {"P-001": (1, old["P-001"])})

        class X:
            def _where(self, cwd):
                return ("/top", "web/")
            def framework_entry(self, f):
                return False
            def coupled(self, files, commits):
                return []
            def tied_by_convention(self, files):
                return []
        self.assertIsNone(rt._round_touched(X(), None, [], {}, [], []))                # the changes not read
        self.assertIsNone(rt._round_touched(X(), ["web/a.ts"], ["a.ts"], {}, [], None))  # history unreadable
        self.assertIsNone(rt._round_touched(X(), ["api/a.ts"], [], {}, [], []))        # outside this directory
        self.assertIsNone(rt._round_touched(X(), ["web/a.ts"], ["a.ts"], {}, ["a.ts"], []))  # users unknown
        self.assertEqual(rt._round_touched(X(), ["web/a.ts"], ["a.ts"], {"a.ts": ["b.ts"]}, [], [], ["r.ts"]),
                         {"a.ts", "b.ts", "r.ts"})
        # d.ts changed since round 1; a.ts (a file of the task, unchanged since) uses it; c.ts reads a.ts:
        # c.ts may count differently now, so its verdict is asked again
        users = {"d.ts": ["a.ts"], "a.ts": ["c.ts"], "c.ts": []}
        self.assertEqual(rt._round_touched(X(), ["web/d.ts"], ["a.ts", "d.ts"], users, [], []),
                         {"d.ts", "a.ts", "c.ts"})
        self.assertIsNone(rt._round_touched(X(), ["web/d.ts"], ["a.ts", "d.ts"], users, ["a.ts"], []))  # a.ts unread

    def test_the_aim_of_a_later_round_comes_from_what_changed_since(self):
        rt = runtime()
        first = rt.checker_bounds(30, 900, 20, "T-001")
        self.assertIn("aim for about 40 commands", first[0])
        self.assertNotIn("This round's reading", first[0])
        later = rt.checker_bounds(30, 900, 20, "T-001", {"diff": "git diff a b", "files": 1, "lines": 4,
                                                          "failed": 1, "places": 2})
        self.assertIn("size of the change: 30 file(s), 900 line(s). This round's reading is what changed since "
                      "the last round (git diff a b): 1 file(s), 4 line(s)", later[0])
        self.assertIn("aim for about 10 commands", later[0])       # never below a first round's least
        big = rt.checker_bounds(30, 900, 20, "T-001", {"diff": "d", "files": 12, "lines": None, "failed": 3,
                                                        "places": 8})
        self.assertIn("aim for about 27 commands", big[0])
        self.assertIn("aim for about 12 commands",                 # never above the whole change's
                      rt.checker_bounds(2, 9, 0, None, {"diff": "d", "files": 9, "failed": 9, "places": 0})[0])
        self.assertEqual(later[1], first[1])

    def test_a_second_round_after_a_check_that_failed_nothing_says_so(self):
        out = self.ask_twice(failed=False)
        self.assertIn("failed: nothing on record", out)
        self.assertIn("on disk in .eaos/T-001/scratch/: nothing", out)
        self.assertNotIn(", cited by ", out)

    def test_a_second_round_is_given_the_last_rounds_scratch_and_the_commands_its_failure_cites(self):
        # measured: round 2 rebuilt a harness (r5-r9, 221.5k context) while round 1's was on disk
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, first, err = self.finish()
        self.assertEqual(rc, 1, first + err)
        self.assertEqual(self.state()["gate"]["checker"]["scratch"], [])
        scratch = os.path.join(self.cwd, ".eaos", "T-001", "scratch")
        os.makedirs(os.path.join(scratch, "pages"))
        for name in ("harness.py", os.path.join("pages", "one-booked.html")):
            with open(os.path.join(scratch, name), "w") as f:
                f.write("print('two rows')\n")
        rc, out, err = self.eaos("check", "T-001", "--category", "test", "--cmd",
                                 "python3 .eaos/T-001/scratch/harness.py --state 'one booked'")
        self.assertEqual(rc, 0, out + err)
        test_ref = next(c for c in self.state()["checks"] if c["category"] == "test")
        test_ref = f"{test_ref['seq']:04d}-test"
        rc, out, err = self.eaos("see", "T-001", "--url", "http://localhost:5173/sessions", "--widths", "375,1280",
                                 "--step", "type #email := secret@x.y", "--step", "wait one session")
        self.assertEqual(rc, 3, out + err)          # no browser in this harness: recorded, could not look
        look = self.state()["checks"][-1]
        see_ref = f"{look['seq']:04d}-see"
        self.assertNotIn("secret@x.y", json.dumps(look))      # what was typed is never kept
        self.answer_checker()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "failed", "--evidence",
                  f"{test_ref} showed two rows where one was booked; {see_ref} could not look")
        self.write("src/new0.ts", "export const fixed = 1\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        checker = self.state()["gate"]["checker"]
        self.assertEqual(checker["scratch"], ["harness.py", "pages/one-booked.html"])
        self.assertIn("on disk in .eaos/T-001/scratch/: harness.py, pages/one-booked.html", out)
        self.assertIn("and whatever those changes touch", out)     # round 2 still adds states of its own
        self.assertIn(f"  {test_ref}, cited by AC-1, run again: {EAOS} check T-001 --category test --cmd "
                      f"'python3 .eaos/T-001/scratch/harness.py --state '\"'\"'one booked'\"'\"''", out)
        self.assertIn(f"  {see_ref}, cited by AC-1 (a typed value is not kept: put it back where it says "
                      f"<the text typed then>), run again: {EAOS} see T-001 --url http://localhost:5173/sessions "
                      f"--widths 375,1280 --step 'type #email := <the text typed then>' --step 'wait one session'", out)
        self.assertNotIn("secret@x.y", out)

    def test_run_again_for_records_made_before_the_arguments_were_kept(self):
        rt = runtime()
        old_check = {"seq": 3, "category": "test", "cmd": "npm test -- one", "unit": None}
        self.assertEqual(rt._run_again(old_check, "T-001"), "eaos check T-001 --category test --cmd 'npm test -- one'")
        old_look = {"seq": 4, "category": "see", "cmd": "see http://localhost:1/ widths=1280",
                    "output_ref": ".eaos/T-001/see/0004/see.log"}
        self.assertIsNone(rt._run_again(old_look, "T-001"))
        state = {"checks": [old_check, old_look]}
        found = rt._cited_checks(state, [["AC-1", "0004-see showed it; 0003-lint is not a record; 0003-test too"],
                                         ["AC-2", "as 0004-see"]])
        self.assertEqual([(ref, ks) for ref, ks, _ in found], [("0004-see", ["AC-1", "AC-2"]), ("0003-test", ["AC-1"])])

    def test_the_scratch_listing_is_capped(self):
        self.start()
        scratch = os.path.join(self.cwd, ".eaos", "T-001", "scratch")
        os.makedirs(scratch)
        for i in range(25):
            with open(os.path.join(scratch, f"s{i:02d}.py"), "w") as f:
                f.write("x\n")
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        checker = self.state()["gate"]["checker"]
        self.assertEqual(len(checker["scratch"]), 20)
        self.assertEqual(checker["scratch_more"], 5)

    def test_asking_again_before_any_check_was_made_is_not_a_second_round(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.write("src/new0.ts", "export const again = 1\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("second round", out)
        self.assertEqual(self.state()["gate"]["checker"]["round"], 1)


class TestFilesBesideAChange(GateCase):
    """Nothing imports a route's loading skeleton, and history does not tie it to the page: on a
    real task three leads saw its name and none brought it in line with the page they rebuilt.
    Files in the directory of a changed file that did not change go on the checker's list."""

    def setUp(self):
        # index.tsx, not page.tsx: with a page beside it the skeleton is tied by convention, which
        # is a stronger reason and has its own tests. Here it is only a file beside the change.
        super().setUp()
        self.write("app/dash/view.tsx", "export const view = 1\n")
        self.write("app/dash/index.tsx", "import { view } from './view'\n")
        self.write("app/dash/loading.tsx", "export const skeleton = 1\n")
        self.write("app/dash/README.md", "the dashboard\n")
        self.write("app/dash/.hidden", "x\n")
        self.write("app/dash/parts/row.tsx", "export const row = 1\n")
        self.commit("a dashboard")

    def big(self, path="app/dash/view.tsx"):
        self.write(path, "".join(f"export const v{i} = {i}\n" for i in range(170)))

    def ask(self, paths="app/dash/view.tsx"):
        self.start(paths=paths)
        self.big()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        return out

    def test_a_file_beside_the_change_that_did_not_change_is_a_place(self):
        out = self.ask()
        self.assertEqual(self.places(out), ["P-001 app/dash/index.tsx (uses view.tsx)",
                                            "P-002 app/dash/loading.tsx (beside view.tsx, not changed)"], out)

    def test_the_checker_must_answer_for_it(self):
        self.ask()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")
        self.eaos("verify", "T-001", "--criterion", "P-001", "--verdict", "verified", "--evidence", "unaffected: x")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)                      # P-002 has no answer
        self.answer_checker()                                   # the ask was made again: answer all of it
        self.eaos("verify", "T-001", "--criterion", "P-002", "--verdict", "failed",
                  "--evidence", "still draws the old page")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("failed criteria: P-002", out + err)

    def test_a_file_beside_that_changed_too_is_not_listed(self):
        self.start(paths="app/dash/view.tsx,app/dash/loading.tsx")
        self.big()
        self.write("app/dash/loading.tsx", "export const skeleton = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual([p.split()[1] for p in self.places(out)], ["app/dash/index.tsx"], out)

    def test_a_file_git_ignores_is_not_listed(self):
        self.write(".gitignore", "*.gen.ts\n")
        self.commit("ignore generated files")
        self.write("app/dash/view.gen.ts", "export const g = 1\n")
        out = self.ask()
        self.assertNotIn("view.gen.ts", out)

    def test_a_new_file_beside_that_is_not_ignored_is_part_of_the_change(self):
        self.start(paths="app/dash/view.tsx")
        self.big()
        self.write("app/dash/extra.tsx", "export const e = 1\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("app/dash/extra.tsx (beside", out)

    def test_a_crowded_directory_is_left_alone(self):
        for i in range(9):
            self.write(f"app/dash/widget{i}.tsx", f"export const w{i} = 1\n")
        self.commit("many widgets")
        out = self.ask()
        self.assertEqual([p.split()[1] for p in self.places(out)], ["app/dash/index.tsx"], out)

    def test_it_never_takes_the_place_of_a_file_that_uses_the_change(self):
        for i in range(16):
            self.write(f"pages/p{i:02d}.tsx", "import { view } from '../app/dash/view'\n")
        self.commit("sixteen pages")
        out = self.ask()
        shown = self.places(out)
        self.assertEqual(len(shown), 15, out)
        self.assertTrue(all("(uses view.tsx)" in p for p in shown), out)
        cut = [c["path"] for c in self.state()["gate"]["checker"]["cut"]]
        self.assertIn("app/dash/loading.tsx", cut)

    def test_it_does_not_call_the_checker_by_itself(self):
        self.start(paths="app/dash/view.tsx")
        self.write("app/dash/view.tsx", "export const view = 2\n")
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertNotIn("beside", out)
        self.assertNotIn("loading.tsx", out)


class TestCalledFromBelowTheProject(GateCase):
    """A lead whose shell has moved into a subdirectory (`cd platform`) calls EAOS from there.
    The project's state and rules file are the ones above it, at the top of the repository:
    no second .eaos/ and no second drafted rules file appear where the lead happens to stand."""

    def setUp(self):
        super().setUp()
        self.write("platform/src/app/page.ts", "export const page = 1\n")
        self.write("platform/src/app/billing.ts", "export const bill = 1\n")
        self.commit("a platform directory")
        self.sub = os.path.join(self.cwd, "platform")
        self.set_rules(rules=[{"id": "R-001", "form": "together", "scope": ["platform/src/app/page.ts"],
                               "with": ["platform/src/app/billing.ts"], "why": "w"}],
                       critical=[{"paths": ["platform/src/app/billing.ts"], "why": "money", "level": "production"}])

    def start_below(self, paths, where=None):
        rc, out, err = self.eaos_in(where or self.sub, "task", "new", "a task", "--brief", "--paths", paths,
                                    "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        return out, err

    def nothing_below(self):
        self.assertFalse(os.path.lexists(os.path.join(self.sub, ".eaos")))
        self.assertFalse(os.path.lexists(os.path.join(self.sub, "eaos.rules.json")))

    def test_the_state_and_the_rules_file_at_the_top_are_the_ones_used(self):
        out, err = self.start_below("src/app/page.ts")
        self.assertIn("planned: platform/src/app/page.ts", out.splitlines())
        self.assertIn("rule R-001 change-together: platform/src/app/billing.ts", out)
        self.assertNotIn("drafted eaos.rules.json", out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.state()["paths"], ["platform/src/app/page.ts"])
        self.nothing_below()
        self.assertEqual(err.strip(), f"eaos: this project's directory is {self.cwd}; every path here is read "
                                      f"from there (you are in platform/)")

    def test_called_at_the_top_nothing_is_said(self):
        rc, out, err = self.eaos("task", "new", "a task", "--brief", "--paths", "platform/src/app/page.ts",
                                 "--criterion", "AC-1: it works")
        self.assertEqual((rc, err), (0, ""), out)

    def test_a_path_given_from_the_top_is_left_as_given(self):
        out, _ = self.start_below("platform/src/app/page.ts,src/lonely.ts,package.json")
        self.assertIn("planned: platform/src/app/page.ts, src/lonely.ts, package.json", out.splitlines())
        self.assertNotIn("WARNING", out)

    def test_a_file_to_be_created_is_read_from_where_the_caller_stands(self):
        out, _ = self.start_below("src/app/new.ts")
        self.assertIn("planned: platform/src/app/new.ts", out.splitlines())
        self.assertNotIn("WARNING", out)

    def test_a_glob_is_read_from_where_the_caller_stands(self):
        out, _ = self.start_below("src/app/**")
        self.assertIn("planned: platform/src/app/**", out.splitlines())

    def test_two_levels_below(self):
        out, _ = self.start_below("page.ts", where=os.path.join(self.sub, "src", "app"))
        self.assertIn("planned: platform/src/app/page.ts", out.splitlines())
        self.assertFalse(os.path.lexists(os.path.join(self.sub, "src", "app", ".eaos")))

    def test_a_check_the_caller_names_runs_where_the_caller_stands(self):
        self.start_below("src/app/page.ts")
        rc, out, err = self.eaos_in(self.sub, "check", "T-001", "--category", "test", "--cmd", "test -f src/app/page.ts")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["checks"][-1]["cwd"], self.sub)

    def test_the_task_finishes_from_below_and_the_critical_path_of_the_top_file_is_seen(self):
        self.start_below("src/app/page.ts")
        self.write("platform/src/app/page.ts", "export const page = 2\n")
        self.write("platform/src/app/billing.ts", "export const bill = 2\n")
        rc, out, err = self.eaos_in(self.sub, "finish", "T-001", "--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertIn("changed: platform/src/app/billing.ts, platform/src/app/page.ts", out)
        self.assertEqual(self.state()["gate"]["checker"]["reasons"], ["critical path: money"])
        self.nothing_below()

    def test_a_project_with_nothing_yet_begins_at_the_top_of_the_repository(self):
        shutil.rmtree(os.path.join(self.cwd, ".eaos"))
        os.remove(os.path.join(self.cwd, "eaos.rules.json"))
        rc, out, err = self.eaos_in(self.sub, "init")
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(os.path.isfile(os.path.join(self.cwd, ".eaos", "config.json")))
        out, _ = self.start_below("src/app/page.ts")
        self.assertIn("drafted eaos.rules.json", out)
        self.assertTrue(os.path.isfile(os.path.join(self.cwd, "eaos.rules.json")))
        self.nothing_below()

    def test_the_nearest_directory_that_holds_one_wins(self):
        self.write("platform/eaos.rules.json", json.dumps({"checks": [{"name": "lint", "category": "lint", "cmd": "true"}]}))
        rc, out, err = self.eaos_in(os.path.join(self.sub, "src"), "init")
        self.assertEqual((rc, os.path.isfile(os.path.join(self.sub, ".eaos", "config.json"))), (0, True), out + err)
        self.assertIn(f"this project's directory is {self.sub};", err)

    def test_an_empty_state_directory_below_is_not_a_project(self):
        # an earlier call left platform/.eaos/ behind with nothing in it; the rules file at the
        # top must still be the one read (seen in a real repository, 2026-11-28)
        left = os.path.join(self.sub, ".eaos")
        os.makedirs(left)
        open(os.path.join(left, ".DS_Store"), "w").close()
        out, err = self.start_below("src/app/page.ts")
        self.assertIn("rule R-001 change-together: platform/src/app/billing.ts", out)
        self.assertNotIn("drafted eaos.rules.json", out)
        self.assertEqual(self.state()["paths"], ["platform/src/app/page.ts"])
        self.assertEqual(os.listdir(left), [".DS_Store"])
        self.assertFalse(os.path.lexists(os.path.join(self.sub, "eaos.rules.json")))
        self.assertIn(f"this project's directory is {self.cwd};", err)

    def test_a_state_directory_below_with_something_in_it_is_still_its_own_project(self):
        self.write("platform/.eaos/heads.jsonl", "")
        rc, out, err = self.eaos_in(self.sub, "init")
        self.assertEqual((rc, err), (0, ""), out)
        self.assertTrue(os.path.isfile(os.path.join(self.sub, ".eaos", "config.json")))

    def test_the_user_level_directory_above_is_not_a_projects_state(self):
        shutil.rmtree(os.path.join(self.cwd, ".eaos"))
        os.remove(os.path.join(self.cwd, "eaos.rules.json"))
        home = os.path.join(self.sub, ".eaos")
        os.makedirs(home)
        r = subprocess.run([sys.executable, EAOS, "init"], cwd=os.path.join(self.sub, "src"),
                           env=dict(self.env, EAOS_USER_HOME=home), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.cwd, ".eaos", "config.json")))
        self.assertEqual(os.listdir(home), [])

    def test_outside_a_git_repository_nothing_is_looked_for_above(self):
        plain = os.path.join(self.tmp.name, "plain")
        below = os.path.join(plain, "below")
        os.makedirs(below)
        for d in (plain, below):
            r = subprocess.run([sys.executable, EAOS, "init"], cwd=d, env=self.env, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
            self.assertTrue(os.path.isfile(os.path.join(d, ".eaos", "config.json")))


class TestLookSetupInTheCheckerBrief(GateCase):
    """The see part of a checker brief is set up from what the task holds: how a look that passed on
    this tree started (its server and origin, never its path, page or steps), and a server a look on
    this tree could not start, said first. Nothing of the maker's (a harness, a fixture, its states)."""
    test_check_covers_size = False

    def ask(self, react=False):
        if react:
            self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"},
                                                   "dependencies": {"react": "18", "react-dom": "18"}}))
            self.commit("react")
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.tsx", "export {}\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        return out

    def add_look(self, rec, log=None):
        st = self.state()
        snap = next(c["snapshot_after"] for c in reversed(st["checks"]) if c.get("snapshot_after"))
        rec = dict({"seq": 900, "category": "see", "snapshot_before": snap}, **rec)
        if not rec.get("unavailable"):
            rec.setdefault("snapshot_after", snap)
        st["checks"].append(rec)
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json"), "w") as f:
            json.dump(st, f)
        if log is not None:
            self.write(os.path.join(".eaos", "T-001", "see", f"{rec['seq']:04d}", "server.log"), log)

    def see_part(self, out):
        """The brief from its see part on (the lines before `then record the check itself`)."""
        lines = out.splitlines()
        end = next(i for i, ln in enumerate(lines) if ln.startswith("  then record the check itself"))
        return lines[:end]

    def test_a_passing_look_gives_how_to_start_one_never_its_states(self):
        self.ask()
        argv = ["see", "T-001", "--url", "http://localhost:3000/sessions?seed=three", "--serve", "npm run dev",
                "--widths", "375,1280", "--step", "type #email := <the text typed then>", "--step", "wait 3 sessions"]
        self.add_look({"unavailable": False, "exit": 0, "stable": True, "argv": argv,
                       "see": {"asserted": 1, "url": "http://localhost:3000/sessions", "served_by": "serve"}})
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        line = next(ln for ln in self.see_part(out) if "how to start a look here" in ln)
        self.assertIn(f"cite a look with --check <its id>: {EAOS} see T-001 --url http://localhost:3000/ --serve "
                      f"'npm run dev' --widths 375,1280 --step \"type #email := a@b.c\"", line)
        self.assertIn("(the command starts the server itself)", line)
        # the states are the checker's: said before the command, and the maker's path and assertions are not given
        self.assertLess(line.index("are yours to choose"), line.index(f"{EAOS} see"))
        for maker in ("sessions", "3 sessions", "seed=three", "<the text typed then>"):
            self.assertNotIn(maker, line)
        self.assertNotIn("<port>", out)
        self.assertNotIn("could not start the server", out)

    def test_a_look_at_a_fixture_page_in_eaos_is_not_given(self):
        self.ask()
        self.write(".eaos/T-001/scratch/three.html", "<p>x</p>\n")
        self.add_look({"unavailable": False, "exit": 0, "stable": True,
                       "argv": ["see", "T-001", "--file", ".eaos/T-001/scratch/three.html", "--step", "wait x"],
                       "see": {"asserted": 1, "served_by": "file"}})
        rc, out, err = self.finish()
        self.assertNotIn("how to start a look here", out)
        self.assertNotIn("three.html", out)

    def test_a_secret_set_in_serve_is_not_kept_or_printed(self):
        rt = runtime()
        self.assertEqual(rt._scrub_secrets("DATABASE_URL=postgres://app:hunter2@db/app PORT=3001 npm run dev"),
                         "DATABASE_URL=<the value set then> PORT=3001 npm run dev")
        self.assertEqual(rt._scrub_secrets("NEXTAUTH_SECRET='a b' api_token=x npm start"),
                         "NEXTAUTH_SECRET=<the value set then> api_token=<the value set then> npm start")
        self.assertEqual(rt._scrub_secrets("node s.js --db postgres://app:hunter2@db/app"),
                         "node s.js --db postgres://app:<the value set then>@db/app")
        self.assertEqual(rt._scrub_secrets("npm run dev -- --port 3001"), "npm run dev -- --port 3001")
        args = mock.Mock(id="T-001", file=None, url="http://localhost:3000/", wait=45, widths="1280",
                         timeout=15, unit=None, step=[],
                         serve="DATABASE_URL=postgres://app:hunter2@db/app npm run dev")
        argv = rt._see_argv(args)
        self.assertNotIn("hunter2", " ".join(argv))
        self.ask()
        self.add_look({"unavailable": False, "exit": 0, "stable": True, "argv": argv,
                       "see": {"asserted": 1, "served_by": "serve"}})
        rc, out, err = self.finish()
        line = next(ln for ln in self.see_part(out) if "how to start a look here" in ln)
        self.assertIn("a secret is not kept: set it where it says <the value set then>", line)
        self.assertNotIn("hunter2", out)

    def test_a_look_against_a_server_already_running_says_to_start_it_first(self):
        self.ask()
        self.add_look({"unavailable": False, "exit": 0, "stable": True,
                       "argv": ["see", "T-001", "--url", "http://localhost:5173/"],
                       "see": {"asserted": 1, "url": "http://localhost:5173/", "served_by": "running"}})
        rc, out, err = self.finish()
        self.assertIn("(a server that was already running at http://localhost:5173/: start it first, the command "
                      "does not)", out)

    def test_a_look_that_asserted_nothing_or_ran_on_another_tree_is_not_given(self):
        self.ask()
        self.add_look({"unavailable": False, "exit": 0, "stable": True, "argv": ["see", "T-001", "--url", "http://x/"],
                       "see": {"asserted": 0}})
        rc, out, err = self.finish()
        self.assertNotIn("how to start a look here", out)

    def test_a_server_that_could_not_start_is_said_first_with_the_server_render_route(self):
        self.ask(react=True)
        self.add_look({"unavailable": True, "exit": None, "argv": ["see", "T-001", "--url", "http://localhost:3000/",
                                                                     "--serve", "npm run dev"],
                       "reason": "the server command ended (exit 1) before http://localhost:3000/ answered",
                       "see": {"url": "http://localhost:3000/"}},
                      log="Error: Environment variable DATABASE_URL is not set\n    at boot (db.ts:3)\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        part = self.see_part(out)
        i = next(i for i, ln in enumerate(part) if "could not start the server" in ln)
        self.assertNotIn("how to start a look here", out)
        self.assertFalse(any("no Chrome" in ln for ln in part[:i]))      # said first in the see part
        self.assertIn("a look here could not start the server (0900-see: the server command ended (exit 1) before "
                      "http://localhost:3000/ answered; missing: DATABASE_URL; its log: "
                      ".eaos/T-001/see/0900/server.log). A crash this change causes is a finding; otherwise do not "
                      "spend commands starting it again: render it on the server instead: a scratch script in "
                      ".eaos/T-001/scratch/ that calls renderToStaticMarkup (react-dom/server) on the component with "
                      "fixture props and stubs for the data layer, then read the markup; what that cannot show is "
                      "manual_confirmation_required", part[i])

    def test_without_react_the_fallback_is_manual_confirmation(self):
        self.ask()
        self.add_look({"unavailable": True, "exit": None, "argv": ["see", "T-001", "--url", "http://localhost:3000/",
                                                                     "--serve", "npm start"],
                       "reason": "the server command ended (exit 1) before http://localhost:3000/ answered",
                       "see": {"url": "http://localhost:3000/"}},
                      log="Error: SESSION_SECRET is not set\n")
        rc, out, err = self.finish()
        line = next(ln for ln in out.splitlines() if "could not start the server" in ln)
        self.assertNotIn("renderToStaticMarkup", line)
        self.assertTrue(line.endswith("otherwise do not spend commands starting it again: what only a browser "
                                      "shows is manual_confirmation_required"), line)

    def test_a_server_that_failed_for_no_named_setting_does_not_stop_the_look(self):
        # a typo in --serve, or a crash: the checker is not told to stop starting it
        self.ask()
        self.add_look({"unavailable": True, "exit": None, "argv": ["see", "T-001", "--url", "http://localhost:3000/",
                                                                     "--serve", "npm run devv"],
                       "reason": "the server command could not be started: [Errno 2] No such file",
                       "see": {"url": "http://localhost:3000/"}})
        rc, out, err = self.finish()
        line = next(ln for ln in out.splitlines() if "could not start the server" in ln)
        self.assertNotIn("its log", line)
        self.assertNotIn("do not spend commands", line)
        self.assertIn("Read why first: a wrong start command, start it right and look", line)

    def test_a_server_failure_on_another_tree_is_not_said(self):
        self.ask()
        self.add_look({"unavailable": True, "exit": None, "snapshot_before": "an-earlier-tree",
                       "argv": ["see", "T-001", "--url", "http://localhost:3000/", "--serve", "npm run dev"],
                       "reason": "the server command ended (exit 1) before http://localhost:3000/ answered",
                       "see": {"url": "http://localhost:3000/"}}, log="DATABASE_URL is not set\n")
        rc, out, err = self.finish()
        self.assertNotIn("could not start the server", out)

    def test_a_harness_in_scratch_is_not_named_on_the_first_round(self):
        # on round 1 nothing in scratch is the checker's: it is the maker's or the lead's, and the checker
        # designs its own fixture (the F2 catch: one booked session, nothing else)
        scratch = os.path.join(self.cwd, ".eaos", "T-001", "scratch")
        self.start()
        os.makedirs(os.path.join(scratch, "pages"))
        for name in ("render.mjs", "notes.txt", os.path.join("pages", "three.html")):
            self.write(os.path.join(".eaos", "T-001", "scratch", name), "x\n")
        for i in range(4):
            self.write(f"src/new{i}.tsx", "export {}\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        for name in ("render.mjs", "three.html", "notes.txt", "a harness is already"):
            self.assertNotIn(name, out)

    def test_records_alone(self):
        rt = runtime()
        cwd = os.getcwd()
        os.chdir(self.cwd)
        try:
            serve = ["see", "T-001", "--url", "http://localhost:3000/", "--serve", "npm run dev"]
            slow = {"seq": 3, "category": "see", "unavailable": True, "argv": serve,
                    "reason": "http://localhost:3000/ did not answer in 45s"}
            self.assertIsNone(rt._server_failure({"checks": [slow]}, "T-001"))        # only slow: see says how
            crashed = dict(slow, seq=4, reason="the server command ended (exit 1) before http://localhost:3000/ answered")
            noted = {"seq": 5, "category": "test", "unavailable": True, "reason": "missing: NEXTAUTH_SECRET in .env"}
            rec, reason, names, log = rt._server_failure({"checks": [crashed, noted]}, "T-001")
            self.assertEqual((rec["seq"], names, log), (4, ["NEXTAUTH_SECRET"], None))
            on = dict(crashed, snapshot_before="now")
            self.assertEqual(rt._server_failure({"checks": [on]}, "T-001", "now")[0]["seq"], 4)
            self.assertIsNone(rt._server_failure({"checks": [on]}, "T-001", "later"))      # before a fix: not said
            came_up = {"seq": 6, "category": "see", "unavailable": False, "argv": serve, "exit": 0}
            self.assertIsNone(rt._server_failure({"checks": [crashed, came_up]}, "T-001"))   # a later look came up
            no_serve = {"seq": 7, "category": "see", "unavailable": True, "argv": ["see", "T-001", "--url", "http://x/"],
                        "reason": "the server command ended (exit 1) before http://x/ answered"}
            self.assertIsNone(rt._server_failure({"checks": [no_serve]}, "T-001"))
            # nothing on record: the see part is what it was (here: no browser on this machine)
            with mock.patch.dict(os.environ, {"EAOS_BROWSER": ""}):
                lines = rt.look_setup_lines({"checks": []}, "T-001", ["src/a.tsx"], "s", "eaos")
                self.assertEqual(lines, rt.see_lines("T-001", ["src/a.tsx"]))
            self.assertIn("manual_confirmation_required", lines[0])
        finally:
            os.chdir(cwd)


class TestWeakeningAtFinish(GateCase):
    """finish refuses a change that weakens the checks themselves (a suppression, a skipped or
    removed test, check config, a lowered dependency) unless the task waives it with a reason."""
    LINE = "// eslint-disable-next-line no-console"

    def test_an_added_suppression_is_not_ready_and_names_the_place(self):
        self.start(paths="src/lonely.ts")
        self.write("src/lonely.ts", "export const alone = 1\n" + self.LINE + "\nconsole.log(alone)\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY: T-001", out)
        self.assertIn("weakened W-lint-suppressed: src/lonely.ts:2: " + self.LINE, out)
        nxt = [ln for ln in out.splitlines() if ln.startswith("next: ")]
        self.assertEqual(len(nxt), 1, out)
        self.assertIn('eaos finish T-001 --waive W-lint-suppressed="why"', nxt[0])
        kinds = [k for c in self.state()["caught"] for k in c.get("kinds", [])]
        self.assertIn("weakened lint-suppressed", kinds)
        self.assertNotIn("closed", self.state().get("status", ""))

    def test_a_suppression_already_there_at_the_start_is_not_this_tasks(self):
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 1\n")
        self.commit("already suppressed")
        self.start(paths="src/lonely.ts")
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("weakened", out)

    def test_a_waiver_with_a_reason_closes_it_and_holds_for_the_task(self):
        self.start(paths="src/lonely.ts")
        self.write("src/lonely.ts", "export const alone = 1\n" + self.LINE + "\nconsole.log(alone)\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "W-lint-suppressed=the CLI prints on purpose")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("WAIVE", out)
        waived = self.state()["gate"]["weakening_waived"]
        self.assertEqual([(w["id"], w["reason"]) for w in waived], [("W-lint-suppressed", "the CLI prints on purpose")])

    def test_a_waiver_of_one_kind_does_not_lift_another_and_an_unknown_kind_is_said(self):
        self.write("tests/test_a.py", "def test_a():\n    assert 1\n")
        self.commit("a test")
        self.start(paths="src/lonely.ts,tests/test_a.py")
        self.write("src/lonely.ts", "export const alone = 1\n" + self.LINE + "\n")
        os.remove(os.path.join(self.cwd, "tests", "test_a.py"))
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "W-lint-suppressed=on purpose",
                                   "--waive", "W-nothing=x")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("weakened W-test-removed: tests/test_a.py: test file deleted", out)
        self.assertNotIn("weakened W-lint-suppressed", out)
        self.assertIn("WAIVE IGNORED: no rule or weakening kind W-nothing", out)

    def test_a_suppression_already_there_uncommitted_at_the_start_is_not_this_tasks(self):
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 1\n")      # not committed
        self.start(paths="src/lonely.ts")
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("weakened", out)

    def test_one_added_to_a_file_already_modified_at_the_start_is_this_tasks(self):
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 1\n")      # not committed
        self.start(paths="src/lonely.ts")
        self.write("src/lonely.ts", self.LINE + "\nexport const alone = 2\n" + self.LINE + "\nconsole.log(1)\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("weakened W-lint-suppressed: src/lonely.ts:3", out)

    def test_a_later_suppression_of_a_waived_kind_is_still_said(self):
        self.write("tests/test_a.py", "def test_a():\n    assert 1\n")
        self.commit("a test")
        self.start(paths="src/lonely.ts,src/other.ts,tests/test_a.py")
        self.write("src/lonely.ts", "export const alone = 1\n" + self.LINE + "\nconsole.log(alone)\n")
        os.remove(os.path.join(self.cwd, "tests", "test_a.py"))
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "W-lint-suppressed=one needed")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("weakened W-test-removed", out)
        self.assertNotIn("weakened W-lint-suppressed", out)
        self.write("tests/test_a.py", "def test_a():\n    assert 1\n")
        self.write("src/other.ts", "export const other = 1\n// eslint-disable-next-line no-undef\nfoo()\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("weakened W-lint-suppressed: src/other.ts:2", out)
        self.assertNotIn("src/lonely.ts:2", out)                            # the one it was given for stays lifted

    def test_a_lowered_dependency_is_caught(self):
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"},
                                               "dependencies": {"left-pad": "^1.3.0"}}, indent=2))
        self.commit("a dependency")
        self.start(paths="package.json")
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"},
                                               "dependencies": {"left-pad": "^1.1.0"}}, indent=2))
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("weakened W-dependency-lowered: package.json:", out)
        self.assertIn("left-pad 1.3.0 -> 1.1.0", out)


class TestRepeatedWork(GateCase):
    """A check run again on the same code says what it said last time instead of running; a configured
    test or lint command run again through Bash on the same code is counted, and the third run is told."""

    def setUp(self):
        super().setUp()
        self.ran = os.path.join(os.path.realpath(self.tmp.name), "ran")
        self.flag = os.path.join(os.path.realpath(self.tmp.name), "flag")

    def counted(self, exit_with="true"):
        """A command that leaves a line outside the repository each time it really runs."""
        import shlex
        return f"echo x >> {shlex.quote(self.ran)}; {exit_with}"

    def runs(self):
        if not os.path.isfile(self.ran):
            return 0
        with open(self.ran) as f:
            return len(f.read().splitlines())

    def check(self, cmd, *extra):
        return self.eaos("check", "T-001", "--category", "lint", "--cmd", cmd, *extra)

    def test_same_check_on_the_same_code_is_not_run_again(self):
        self.start()
        cmd = self.counted()
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (0, 1), out + err)
        first = self.state()["checks"][-1]
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (0, 1), out + err)               # not run again
        self.assertIn("no change since", out)
        self.assertIn(f"recorded {first['seq']:04d}-lint", out)
        self.assertIn(first["output_ref"], out)
        last = self.state()["checks"][-1]
        self.assertEqual((last["reused"], last["exit"], last["stable"]), (first["seq"], 0, True))
        rc, out, err = self.check(cmd, "--again")
        self.assertEqual((rc, self.runs()), (0, 2), out + err)               # --again runs it
        self.assertNotIn("no change since", out)

    def test_a_failed_check_repeats_its_exit_status(self):
        self.start()
        cmd = self.counted("false")
        self.assertEqual(self.check(cmd)[0], 1)
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (1, 1), out + err)
        self.assertIn("CHECK FAILED", out)
        self.assertIn("no change since", out)

    def test_other_code_or_other_arguments_run_it(self):
        self.start()
        cmd = self.counted()
        self.check(cmd)
        self.check(cmd, "--unit", "U-001")                                  # another unit: runs
        self.assertEqual(self.runs(), 2)
        self.write("src/lonely.ts", "export const alone = 2\n")             # another snapshot: runs
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (0, 3), out + err)
        self.assertNotIn("no change since", out)

    def test_a_check_that_said_two_things_on_one_snapshot_always_runs(self):
        import shlex
        self.start()
        cmd = self.counted(f"test ! -e {shlex.quote(self.flag)}")
        self.assertEqual(self.check(cmd)[0], 0)
        open(self.flag, "w").close()
        self.assertEqual(self.check(cmd, "--again")[0], 1)                  # flaky: same code, other result
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (1, 3), out + err)               # ran, not short-circuited
        self.assertNotIn("no change since", out)

    def test_an_unstable_check_always_runs(self):
        import shlex
        self.start()
        # changes a product file while it runs, then leaves it as it was found
        cmd = self.counted(f"echo y >> src/other.ts")
        self.assertEqual(self.check(cmd)[0], 1)
        self.git("checkout", "--", "src/other.ts")
        self.check(cmd)
        self.assertEqual(self.runs(), 2)

    def test_a_change_to_what_git_ignores_runs_it_again(self):
        self.write(".gitignore", "deps/\n")
        self.commit("ignore deps")
        self.write("deps/a", "a\n")
        self.start()
        cmd = self.counted("test -e deps/b")
        self.assertEqual(self.check(cmd)[0], 1)
        self.write("deps/b", "b\n")                                        # npm install: nothing tracked changed
        rc, out, err = self.check(cmd)
        self.assertEqual((rc, self.runs()), (0, 2), out + err)
        self.assertNotIn("no change since", out)
        rc, out, err = self.check(cmd)                                      # and with nothing changed since: as recorded
        self.assertEqual((rc, self.runs()), (0, 2), out + err)
        self.assertIn("no change since", out)

    def test_finish_runs_a_failed_check_again(self):
        import shlex
        cmd = self.counted(f"test -e {shlex.quote(self.flag)}")
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": cmd}])
        self.commit("rules")
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.assertEqual(self.eaos("check", "T-001", "--category", "test", "--cmd", cmd)[0], 1)
        open(self.flag, "w").close()                                        # what made it fail is outside the code
        ran = self.runs()
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.runs(), ran + 1)

    # ---- raw Bash runs of the repository's own check commands, through the PostToolUse hook's verb

    def bash_ran(self, command, session="s1"):
        payload = json.dumps({"tool_name": "Bash", "session_id": session, "cwd": self.cwd,
                              "tool_input": {"command": command},
                              "tool_response": {"stdout": "", "exit_code": 0}})
        r = subprocess.run([sys.executable, EAOS, "bash-ran"], cwd=self.cwd, env=self.env, input=payload,
                           capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def repeats(self):
        p = os.path.join(self.cwd, ".eaos", "repeats.jsonl")
        if not os.path.isfile(p):
            return []
        with open(p) as f:
            return [json.loads(ln) for ln in f if ln.strip()]

    def test_repeat_runs_of_a_configured_command_are_counted_and_the_third_is_told(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "npm test"}])
        self.commit("rules")
        outs = [self.bash_ran("cd sub && npm test 2>&1 | tail -20") for _ in range(4)]
        self.assertTrue(all(rc == 0 for rc, _, _ in outs), outs)
        self.assertEqual(outs[0][1] + outs[1][1], "")                       # first and second: nothing said
        told = json.loads(outs[2][1])["hookSpecificOutput"]
        self.assertEqual(told["hookEventName"], "PostToolUse")
        self.assertIn("`npm test` ran 3 times on unchanged code", told["additionalContext"])
        self.assertEqual(outs[3][1], "")                                    # said once
        self.assertEqual([r["n"] for r in self.repeats()], [2, 3, 4])
        self.write("src/lonely.ts", "export const alone = 2\n")             # the code changed: counting starts over
        self.assertEqual(self.bash_ran("npm test")[1], "")
        self.assertEqual(len(self.repeats()), 3)

    def test_the_hint_points_at_a_recorded_result_on_this_code(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "true"}])
        self.commit("rules")
        self.start()
        self.eaos("check", "T-001", "--category", "test", "--cmd", "true")
        rc, out, err = [self.bash_ran("true") for _ in range(3)][-1]
        self.assertIn("T-001 ", json.loads(out)["hookSpecificOutput"]["additionalContext"])
        self.assertIn(".eaos/T-001/checks/", out)

    def test_other_arguments_or_another_directory_are_another_run(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "pytest"}])
        self.commit("rules")
        for c in ("pytest tests/a.py", "pytest tests/b.py -k x", "pytest tests/c.py"):
            self.assertEqual(self.bash_ran(c)[:2], (0, ""), c)
        self.assertEqual(self.repeats(), [])
        for c in ("pytest", "cd sub && pytest", "cd other && pytest -q 2>&1 | tail -5"):
            self.assertEqual(self.bash_ran(c)[:2], (0, ""), c)
        self.assertEqual(self.repeats(), [])                                # three directories, once each
        self.bash_ran("pytest > out.txt 2>&1")                              # redirected: the same run
        self.assertEqual([r["n"] for r in self.repeats()], [2])

    def test_a_lock_left_by_a_killed_hook_does_not_stop_counting(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "npm test"}])
        self.commit("rules")
        import time
        lock = os.path.join(self.cwd, ".eaos", "repeats.lock")
        open(lock, "w").close()
        old = time.time() - 600
        os.utime(lock, (old, old))
        outs = [self.bash_ran("npm test") for _ in range(3)]
        self.assertIn("ran 3 times", outs[2][1])
        self.assertFalse(os.path.exists(lock))

    def test_other_commands_and_quoted_mentions_are_not_counted(self):
        self.set_rules(checks=[{"name": "test", "category": "test", "cmd": "npm test"}])
        self.commit("rules")
        for c in ("ls", "echo 'npm test'", "npm testing", "git log"):
            for _ in range(3):
                rc, out, err = self.bash_ran(c)
                self.assertEqual((rc, out), (0, ""), c)
        self.assertEqual(self.repeats(), [])

    def test_no_rules_or_a_bad_payload_says_nothing(self):
        self.assertFalse(os.path.exists(os.path.join(self.cwd, "eaos.rules.json")))
        for _ in range(3):
            self.assertEqual(self.bash_ran("npm test")[:2], (0, ""))
        self.assertEqual(self.repeats(), [])
        r = subprocess.run([sys.executable, EAOS, "bash-ran"], cwd=self.cwd, env=self.env, input="{not json",
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class TestSyncedFolder(unittest.TestCase):
    """iCloud's Desktop & Documents marks only the synced root (~/Documents) with a file-provider
    attribute macOS will not let a test write, so `xattr` is stood in for: the runtime must find
    the mark on an ancestor, and a failed look must never warn."""

    def setUp(self):
        self.m = runtime()

    def fake_xattr(self, marked):
        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0 if cmd[-1] == marked else 1, b"", b"")
        return run

    def test_mark_on_an_ancestor_is_found(self):
        with mock.patch.object(self.m.sys, "platform", "darwin"), \
                mock.patch.object(self.m.subprocess, "run", self.fake_xattr("/Users/x/Documents")), \
                mock.patch.object(self.m.os.path, "realpath", lambda p: p):
            self.assertIn("/Users/x/Documents is synced", self.m.synced_folder("/Users/x/Documents/a/b"))
            self.assertIsNone(self.m.synced_folder("/Users/x/Code/a"))

    def test_could_not_look_is_no_warning(self):
        def boom(cmd, **kw):
            raise OSError("no xattr")
        with mock.patch.object(self.m.sys, "platform", "darwin"), \
                mock.patch.object(self.m.subprocess, "run", boom):
            self.assertIsNone(self.m.synced_folder_warning(tempfile.gettempdir()))


if __name__ == "__main__":
    unittest.main()
