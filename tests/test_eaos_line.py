#!/usr/bin/env python3
"""The line around a session: ship, the queue and the runner. The pure parts need no repository;
the rest runs the real `eaos` in a throwaway git repository."""
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eaos", "runtime"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import eaos_line as L  # noqa: E402
from test_eaos_gate import EAOS, GateCase  # noqa: E402

ROUTING = os.path.join(ROOT, "tests", "fixtures", "routing.yaml")


class LineCase(GateCase):
    def setUp(self):
        super().setUp()
        self.env["EAOS_ROUTING"] = ROUTING
        self.env["EAOS_BROWSER"] = ""
        self.env.pop("EAOS_QUEUE_ID", None)
        # the runtime's own `git commit` needs an author; the developer's configuration is never read
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

    def gitout(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.cwd, env=self.env, capture_output=True, text=True)
        return r.stdout.strip()

    def put_state(self, tid, state):
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)

    def done(self, title, paths, edits):
        """One closed, verified task that changed `edits` ({path: text}). -> (task id, finish output)."""
        rc, out, err = self.eaos("task", "new", title, "--brief", "--paths", paths, "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        tid = re.search(r"^T-\d+$", out, re.M).group(0)
        for path, text in edits.items():
            self.write(path, text)
        rc, out, err = self.eaos("finish", tid, "--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        return tid, out


class TestLinePure(unittest.TestCase):
    def test_names_grants_and_what_the_remote_says(self):
        self.assertEqual(L.branch_name("T-012", "Fix: the Login loop!!"), "eaos/T-012-fix-the-login-loop")
        self.assertEqual(L.branch_name("T-1", "???"), "eaos/T-1-work")
        self.assertLessEqual(len(L.slug("x" * 200)), 40)
        self.assertEqual(L.ship_allowed('{"allow": ["pr"]}'), ({"push", "pr"}, None))
        self.assertEqual(L.ship_allowed('{"allow": ["push"]}'), ({"push"}, None))
        self.assertEqual(L.ship_allowed('{"allow": []}'), (set(), None))
        for text, code in ((None, "absent"), ("{", "not-json"), ("{}", "no-list"), ("[]", "no-list"),
                           ('{"allow": "push"}', "bad-list"), ('{"allow": ["merge"]}', "bad-list")):
            self.assertEqual(L.ship_allowed(text), (set(), code))
        sha = "a" * 40
        self.assertEqual(L.parse_symref(f"ref: refs/heads/trunk\tHEAD\n{sha}\tHEAD\n"), ("trunk", sha))
        self.assertEqual(L.parse_symref(f"{sha}\tHEAD\n"), (None, None))          # the default is never guessed
        self.assertEqual(L.parse_symref("ref: refs/heads/main\tHEAD\n"), (None, None))
        self.assertEqual(L.parse_symref(""), (None, None))

    def test_tasks_that_share_a_file_are_one_unit_with_one_message(self):
        self.assertEqual(L.units({"T-1": ["a", "b"], "T-2": ["c"], "T-3": ["b"], "T-4": ["c", "d"], "T-5": []}),
                         [["T-1", "T-3"], ["T-2", "T-4"], ["T-5"]])
        self.assertEqual(L.units({"T-1": ["a"], "T-2": ["b"], "T-3": ["b", "a"]}), [["T-1", "T-2", "T-3"]])
        self.assertEqual(L.units({"T-1": ["a"], "T-2": ["b"]}), [["T-1"], ["T-2"]])
        one = {"id": "T-1", "title": "one", "criteria_ids": ["AC-1"], "criteria_text": {"AC-1": "it works"},
               "criteria": {"AC-1": {"verdict": "verified"}}}
        two = dict(one, id="T-2", title="two")
        self.assertEqual(L.joint_message([(one, "verified")]), L.commit_message(one, "verified"))
        msg = L.joint_message([(one, "verified"), (two, "conditional")])
        self.assertEqual(msg.splitlines()[0], "one; two")
        self.assertIn("EAOS-Task: T-1 (verified)\nEAOS-Task: T-2 (conditional)", msg)
        self.assertIn("T-2:\n- it works [verified]", msg)

    def test_the_commit_and_the_pr_text_say_what_was_proven(self):
        st = {"id": "T-012", "title": "Fix  login\nloop", "criteria_ids": ["AC-1", "AC-2", "CHK-1", "P-001"],
              "criteria_text": {"AC-1": "Login no longer loops", "AC-2": "Works on a phone"},
              "criteria": {"AC-1": {"verdict": "verified", "evidence": "test ran"},
                           "AC-2": {"verdict": "manual_confirmation_required", "evidence": "try it on a phone"},
                           "CHK-1": {"verdict": "verified", "evidence": "ran"}}}
        msg = L.commit_message(st, "conditional-manual")
        self.assertEqual(msg.splitlines()[0], "Fix login loop")
        self.assertIn("- Login no longer loops [verified]", msg)
        self.assertNotIn("CHK-1", msg.split("EAOS-Task")[0])
        self.assertTrue(msg.endswith("EAOS-Task: T-012 (conditional-manual)"))
        body = L.pr_body(st, "conditional-manual", ['Asked: "fix the login loop"'], ["Prompts after the ask: 0"],
                         [{"cmd": "npm test", "exit": 0}], [f"src/f{i}.ts" for i in range(70)],
                         [("T-013", "part", "verified", ["R-1"])])
        for said in ('Asked: "fix the login loop"', "## Needs a person before merge", "- AC-2: try it on a phone",
                     "- T-013 part [verified] serves R-1", "- clean-context checker: verified", "- `npm test`: exit 0",
                     "## Changed (70 files)", "- and 10 more", "Prompts after the ask: 0", "EAOS T-012, closed"):
            self.assertIn(said, body)
        goal = dict(st, id="T-020", goal={"acceptance": ["A-1", "A-2"], "decisions": ["D-1"], "items": []},
                    criteria_ids=["A-1", "A-2", "D-1"],
                    criteria={"A-1": {"verdict": "verified"}, "A-2": {"verdict": "verified"},
                              "D-1": {"verdict": "manual_confirmation_required", "evidence": "look"}})
        body = L.pr_body(goal, "verified", ["Asked"], [], [], [])         # a goal's lines are graded by a checker
        self.assertNotIn("no checker ran", body)
        self.assertIn("acceptance graded by a clean-context checker (`goal accept`)", body)
        self.assertIn("1 manual_confirmation_required, 2 verified", body)
        self.assertIn("no checker ran", L.pr_body(dict(st, criteria={}), "verified", ["Asked"], [], [], []))

    def test_the_queue_is_read_from_disk_and_a_turn_that_is_not_a_turn_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual((L.entries(d), L.next_id(d), L.entries(os.path.join(d, "none"))), ([], "Q-001", []))
            for n, text in ((2, '{"id": "Q-002", "status": "queued", "ask": "b"}'), (10, '{"id": "Q-010", "status": "done"}'),
                            (3, "{not json")):
                with open(os.path.join(d, f"Q-{n:03d}.json"), "w") as f:
                    f.write(text)
            got = L.entries(d)
            self.assertEqual([e["id"] for e in got], ["Q-002", "Q-003", "Q-010"])
            self.assertEqual(got[1]["status"], "failed")                  # unreadable is said, never skipped
            self.assertEqual(got[1]["unreadable"], os.path.join(d, "Q-003.json"))     # and never taken for a real ask
            self.assertNotIn("unreadable", got[0])
            self.assertEqual(L.next_id(d), "Q-011")
            turn = os.path.join(d, "turn.json")
            self.assertIsNone(L.read_turn(turn))
            with open(turn, "w") as f:
                f.write('{"is_error": false, "result": "ok"}')
            self.assertEqual(L.read_turn(turn)["result"], "ok")
        argv = L.host_argv("claude", "/agentic-os x", "sid-1", False)
        self.assertEqual(argv[:6], ["claude", "-p", "/agentic-os x", "--session-id", "sid-1", "--output-format"])
        self.assertIn("--strict-mcp-config", argv)
        self.assertNotIn("--permission-mode", argv)                       # never chosen by EAOS
        argv = L.host_argv("claude", "x", "sid-1", True, "sonnet", "acceptEdits", lean=False)
        self.assertEqual(argv[3:], ["--resume", "sid-1", "--output-format", "json", "--model", "sonnet",
                                    "--permission-mode", "acceptEdits"])
        self.assertEqual(L.turn_problem(None, None, 2)[0], "failed")
        self.assertIn("exit 1", L.turn_problem(None, 1, 2)[1])
        self.assertEqual(L.turn_problem({"is_error": True, "subtype": "error_during_execution"}, 0, 2)[0], "failed")
        self.assertEqual(L.turn_problem({"is_error": False, "permission_denials": [{"tool_name": "Bash"}, "x"]}, 0, 2),
                         ("permission", "the host refused 2 tool call(s) for permission: Bash, ?"))
        self.assertIsNone(L.turn_problem({"is_error": False}, 0, 2))


class TestChangedIsKept(LineCase):
    def test_the_gate_keeps_what_the_task_changed_and_finish_says_how_to_ship(self):
        self.write("notes.txt", "mine, from before the task\n")          # not the task's: never recorded as its change
        tid, out = self.done("a task", "src/lonely.ts", {"src/lonely.ts": "export const alone = 2\n"})
        gate = self.state(tid)["gate"]
        self.assertEqual(sorted(gate["changed"]), ["src/lonely.ts"])
        self.assertRegex(gate["changed"]["src/lonely.ts"], r"^[0-9a-f]{64}$")
        self.assertEqual(gate["changed_outside"], [])
        line = [ln for ln in out.splitlines() if ln.startswith("for the person")]
        self.assertEqual(len(line), 1, out)
        self.assertIn(f"ship {tid}", line[0])

        self.env["EAOS_QUEUE_ID"] = "Q-001"                               # under the runner the runner ships
        tid2, out = self.done("another", "src/other.ts", {"src/other.ts": "export const other = 2\n"})
        self.assertNotIn("for the person", out)
        self.assertEqual(sorted(self.state(tid2)["gate"]["changed"]), ["src/other.ts"])


GOAL_INTENT = "- R-1 Plans can change.\n- R-2 Others are told.\n- A-1 A changed plan is seen by others.\n"


class TestShip(LineCase):
    def ship(self, *args):
        return self.eaos("ship", *args)

    def test_a_closed_task_goes_onto_its_own_branch_and_nothing_else_does(self):
        self.write("notes.txt", "mine, not the task's\n")
        rc, out, err = self.eaos("task", "new", "a task", "--brief", "--paths", "src/lonely.ts", "--criterion", "AC-1: it works")
        rc, out, err = self.ship("T-001")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("SHIP REFUSED: T-001 is", out)
        self.assertIn("Only work that closed", out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.assertEqual(self.eaos("finish", "T-001", "--verdict", self.OK)[0], 0)
        start = self.gitout("branch", "--show-current")
        kept = self.state("T-001")

        for change, said in ((lambda g: g.pop("changed"), "an older build"),
                             (lambda g: g.update(changed=None), "could not say"),
                             (lambda g: g.update(on=False), "without the gate")):
            st = json.loads(json.dumps(kept))
            change(st["gate"])
            self.put_state("T-001", st)
            rc, out, err = self.ship("T-001")
            self.assertEqual(rc, 1, out + err)
            self.assertIn(said, out)
            self.assertIn("Nothing was committed", out)
        self.put_state("T-001", kept)
        self.assertTrue(os.path.isfile(os.path.join(self.cwd, ".eaos", "T-001", "artifacts", "pr-body.md")))

        self.write("src/lonely.ts", "export const alone = 3\n")           # edited after it was verified
        rc, out, err = self.ship("T-001")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("changed since it was verified: src/lonely.ts", out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.git("branch", "taken")
        other_default = "main" if start != "main" else "master"
        for name, said in ((start, "the branch you are on"), (other_default, "default branch"),
                           ("-x", "not a branch name"), ("a..b", "not a branch name"), ("taken", "already exists")):
            rc, out, err = self.ship("T-001", "--branch=" + name)
            self.assertEqual(rc, 1, f"{name}: {out}{err}")
            self.assertIn(said, out)
        self.assertEqual(self.gitout("branch", "--list", "eaos/*"), "")   # every refusal left no branch

        rc, out, err = self.ship("T-001")
        self.assertEqual(rc, 0, out + err)
        branch = "eaos/T-001-a-task"
        self.assertIn(f"SHIPPED LOCALLY: T-001 on branch {branch}: 1 commit", out)
        self.assertIn("not pushed: ", out)
        self.assertIn(f"git push -u origin refs/heads/{branch}:refs/heads/{branch}", out)
        self.assertIn("gh pr create", out)
        self.assertIn(f"you are back on {start}", out)
        self.assertIn("never merged", out.splitlines()[-1])
        self.assertEqual(self.gitout("branch", "--show-current"), start)
        self.assertEqual(self.gitout("show", "--format=%s", "--name-only", branch).split(), ["a", "task", "src/lonely.ts"])
        self.assertIn("EAOS-Task: T-001 (verified)", self.gitout("log", "-1", "--format=%B", branch))
        self.assertTrue(os.path.isfile(os.path.join(self.cwd, "notes.txt")))
        self.assertEqual(self.gitout("ls-files", "notes.txt"), "")        # still not anybody's commit
        s = self.state("T-001")["ship"]
        self.assertEqual((s["branch"], len(s["commits"]), s["pushed"], s["pr"]), (branch, 1, False, None))

        rc, out, err = self.ship("T-001")                                 # again: nothing is committed twice
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.gitout("rev-list", "--count", f"{start}..{branch}"), "1")

    def test_stay_keeps_the_tree_on_the_new_branch_with_the_change(self):
        tid, _ = self.done("a task", "src/lonely.ts", {"src/lonely.ts": "export const alone = 2\n"})
        start = self.gitout("branch", "--show-current")
        branch = f"eaos/{tid}-a-task"
        rc, out, err = self.ship(tid, "--stay")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"SHIPPED LOCALLY: {tid} on branch {branch}: 1 commit", out)
        self.assertIn(f"you are on {branch}, which holds the change", out)
        self.assertNotIn("you are back on", out)
        self.assertEqual(self.gitout("branch", "--show-current"), branch)
        with open(os.path.join(self.cwd, "src", "lonely.ts")) as f:
            self.assertEqual(f.read(), "export const alone = 2\n")           # the verified change is in the tree
        self.assertEqual(self.gitout("status", "--porcelain", "--", "src"), "")
        self.assertEqual(self.gitout("rev-list", "--count", f"{start}..{branch}"), "1")
        self.assertEqual(self.state(tid)["ship"]["from"], start)
        rc, out, err = self.ship(tid, "--stay")                           # again, from the branch: nothing twice
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.gitout("rev-list", "--count", f"{start}..{branch}"), "1")
        self.assertEqual(self.gitout("branch", "--show-current"), branch)
        self.assertIn("--stay", self.eaos("ship", "--help")[1])

    def test_a_unit_never_carries_work_that_was_there_before_every_task_of_it(self):
        self.write("src/shared.ts", "the person's draft\n")
        t1, _ = self.done("first part", "src/shared.ts", {"src/shared.ts": "one\n"})
        t2, _ = self.done("second part", "src/shared.ts", {"src/shared.ts": "one\ntwo\n"})
        rc, out, err = self.ship(t1, "--with", t2)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"src/shared.ts already held uncommitted changes when {t1} started", out)
        self.assertEqual(self.gitout("branch", "--list", "eaos/*"), "")

    def test_a_unit_that_stopped_part_way_carries_on_as_the_whole_unit(self):
        t1, _ = self.done("first part", "src/a.ts", {"src/a.ts": "a\n"})
        t2, _ = self.done("second part", "src/c.ts", {"src/c.ts": "c\n"})
        hook = os.path.join(self.cwd, ".git", "hooks", "pre-commit")     # the person's hook refuses one file
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w") as f:
            f.write("#!/bin/sh\nif git diff --cached --name-only | grep -q c.ts; then echo 'no c.ts'; exit 1; fi\n")
        os.chmod(hook, 0o755)
        start = self.gitout("branch", "--show-current")
        branch = f"eaos/{t1}-first-part"
        rc, out, err = self.ship(t1, "--with", t2)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("git commit failed", out)
        self.assertEqual(self.state(t1)["ship"]["together"], [t2])
        os.remove(hook)
        rc, out, err = self.ship(t1)                                      # as the stop said: no --with needed
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"on branch {branch}: 2 commits", out)
        self.assertEqual(self.gitout("log", "--format=%s", f"{start}..{branch}").splitlines(),
                         ["second part", "first part"])
        self.assertEqual(self.state(t2)["ship"]["with"], t1)

    def test_with_never_joins_a_shipped_unit_or_reships_a_task_of_one(self):
        t1, _ = self.done("first part", "src/a.ts", {"src/a.ts": "a\n"})
        t2, _ = self.done("second part", "src/b.ts", {"src/b.ts": "b\n"})
        t3, _ = self.done("third part", "src/c.ts", {"src/c.ts": "c\n"})
        self.assertEqual(self.ship(t1, "--with", t2)[0], 0)
        rc, out, err = self.ship(t2, "--with", t3)                        # t2 shipped with t1: not again
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"shipped with {t1}", out)
        st = self.state(t1)
        st["ship"]["pr"] = "https://example.test/pr/1"                    # t1's unit is out, as a PR
        self.put_state(t1, st)
        rc, out, err = self.ship(t1, "--with", t2)                        # the same unit: already shipped
        self.assertEqual(rc, 0, out + err)
        self.assertIn("ALREADY SHIPPED", out)
        rc, out, err = self.ship(t1, "--with", t3)                        # a task that was not part of it
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"{t3} was not part of it", out)
        self.assertNotIn("ship", self.state(t3))

    def test_a_goal_ships_as_one_branch_with_a_commit_an_item(self):
        gid = self.eaos("task", "new", "Plans", "--kind", "goal", "--stakes", "internal")[1].strip().splitlines()[-1]
        intent = os.path.join(os.path.realpath(self.tmp.name), "intent.md")
        with open(intent, "w") as f:
            f.write(GOAL_INTENT)
        self.assertEqual(self.eaos("goal", "intent", gid, "--file", intent)[0], 0)
        self.assertEqual(self.eaos("goal", "lock", gid)[0], 0)
        items = []
        for title, serves, path in (("change a plan", "R-1", "src/plan.ts"), ("tell others", "R-2", "src/other.ts")):
            tid = self.eaos("goal", "item", gid, "--title", title, "--serves", serves)[1].strip().splitlines()[-1]
            self.assertEqual(self.eaos("rules", tid, "--paths", path)[0], 0)
            self.write(path, f"export const v = '{title}'\n")
            self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran it: saw the value")
            rc, out, err = self.eaos("finish", tid)
            self.assertIn(rc, (0, 3), out + err)
            self.assertNotIn("for the person", out)                       # an item is not shipped alone
            items.append(tid)
        rc, out, err = self.ship(items[0])
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"ships with its goal", out)
        self.assertEqual(self.ship(gid)[0], 1)                            # the goal is not closed yet
        self.eaos("verify", gid, "--criterion", "A-1", "--verdict", "verified", "--evidence", "ran both: the change was seen")
        rc, out, err = self.eaos("finish", gid)
        self.assertIn(rc, (0, 3), out + err)
        self.assertIn(f"{EAOS} ship {gid}", out)

        start = self.gitout("branch", "--show-current")
        rc, out, err = self.ship(gid)
        self.assertEqual(rc, 0, out + err)
        branch = f"eaos/{gid}-plans"
        self.assertIn(f"on branch {branch}: 2 commits", out)
        self.assertEqual(self.gitout("log", "--format=%s", f"{start}..{branch}").splitlines(),
                         ["tell others", "change a plan"])
        self.assertEqual(self.gitout("show", "--format=", "--name-only", branch), "src/other.ts")
        with open(os.path.join(self.cwd, ".eaos", gid, "artifacts", "pr-body.md")) as f:
            body = f.read()
        self.assertIn("## Items", body)
        self.assertIn("## Changed (2 files)", body)
        self.assertEqual(self.state(items[1])["ship"]["with"], gid)

    def test_a_ship_stopped_by_a_failed_commit_carries_on_when_run_again(self):
        gid = self.eaos("task", "new", "Plans", "--kind", "goal", "--stakes", "internal")[1].strip().splitlines()[-1]
        intent = os.path.join(os.path.realpath(self.tmp.name), "intent.md")
        with open(intent, "w") as f:
            f.write(GOAL_INTENT)
        self.assertEqual(self.eaos("goal", "intent", gid, "--file", intent)[0], 0)
        self.assertEqual(self.eaos("goal", "lock", gid)[0], 0)
        for title, serves, path in (("change a plan", "R-1", "src/plan.ts"), ("tell others", "R-2", "src/other.ts")):
            tid = self.eaos("goal", "item", gid, "--title", title, "--serves", serves)[1].strip().splitlines()[-1]
            self.assertEqual(self.eaos("rules", tid, "--paths", path)[0], 0)
            self.write(path, f"export const v = '{title}'\n")
            self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran it: saw the value")
            self.assertIn(self.eaos("finish", tid)[0], (0, 3))
        self.eaos("verify", gid, "--criterion", "A-1", "--verdict", "verified", "--evidence", "ran both: the change was seen")
        self.assertIn(self.eaos("finish", gid)[0], (0, 3))
        hook = os.path.join(self.cwd, ".git", "hooks", "pre-commit")     # the person's hook refuses one file
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w") as f:
            f.write("#!/bin/sh\nif git diff --cached --name-only | grep -q other.ts; then echo 'no other.ts'; exit 1; fi\n")
        os.chmod(hook, 0o755)
        start = self.gitout("branch", "--show-current")
        branch = f"eaos/{gid}-plans"
        rc, out, err = self.ship(gid, "--stay")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("git commit failed", out)
        self.assertIn(f"{EAOS} ship {gid}", out)                          # how to carry on
        self.assertEqual(self.gitout("branch", "--show-current"), start)  # a stopped ship goes back, --stay or not
        self.assertEqual(self.gitout("log", "--format=%s", f"{start}..{branch}").splitlines(), ["change a plan"])
        rc, out, err = self.ship(gid)                                     # the hook still refuses: still stopped
        self.assertEqual(rc, 1, out + err)
        self.assertIn("git commit failed", out)
        self.assertNotIn("already exists", out)
        os.remove(hook)
        rc, out, err = self.ship(gid, "--branch", "feature/x")           # another branch would leave the first commit out
        self.assertEqual(rc, 1, out + err)
        self.assertIn("stopped part way", out)
        self.assertIn(branch, out)
        self.assertEqual(self.gitout("branch", "--list", "feature/x"), "")
        self.assertEqual(self.state(gid)["ship"]["branch"], branch)
        rc, out, err = self.ship(gid, "--stay")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"on branch {branch}: 2 commits", out)
        self.assertEqual(self.gitout("log", "--format=%s", f"{start}..{branch}").splitlines(),
                         ["tell others", "change a plan"])                 # nothing committed twice
        self.assertEqual(self.gitout("branch", "--show-current"), branch)  # a goal stays too
        self.assertEqual(self.gitout("status", "--porcelain", "--", "src"), "")
        s = self.state(gid)["ship"]
        self.assertNotIn("stopped", s)
        self.assertEqual(len(s["commits"]), 2)
        rc, out, err = self.ship(gid)                                     # and again: nothing new
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.gitout("rev-list", "--count", f"{start}..{branch}"), "2")

    def test_it_pushes_only_what_the_remote_itself_allows(self):
        tmp = os.path.realpath(self.tmp.name)
        origin = os.path.join(tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", origin], env=self.env, check=True)
        start = self.gitout("branch", "--show-current")
        subprocess.run(["git", "--git-dir", origin, "symbolic-ref", "HEAD", f"refs/heads/{start}"], env=self.env, check=True)
        self.write("eaos.ship.json", '{"allow": ["push", "pr"]}\n')
        self.commit("the person allows push and pr")
        self.git("remote", "add", "origin", origin)
        self.git("push", "-q", "origin", start)
        bindir = os.path.join(tmp, "bin")
        os.makedirs(bindir)
        gh = os.path.join(bindir, "gh")
        with open(gh, "w") as f:
            f.write('#!/bin/sh\necho "$@" > "$(dirname "$0")/gh.args"\necho "https://example.test/pr/1"\n')
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.env["PATH"] = bindir + os.pathsep + self.env["PATH"]
        remote_default = self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/{start}")

        t1, _ = self.done("a task", "src/lonely.ts", {"src/lonely.ts": "export const alone = 2\n"})
        rc, out, err = self.ship(t1)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"SHIPPED: {t1} on branch eaos/{t1}-a-task", out)
        self.assertIn(f"pushed: origin/eaos/{t1}-a-task", out)
        self.assertIn("PR: https://example.test/pr/1", out)
        self.assertNotEqual(self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/eaos/{t1}-a-task"), "")
        self.assertEqual(self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/{start}"), remote_default)
        with open(os.path.join(bindir, "gh.args")) as f:
            args = f.read()
        self.assertIn(f"--base {start}", args)
        self.assertNotIn("--draft", args)
        rc, out, err = self.ship(t1)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("ALREADY SHIPPED", out)

        t2, _ = self.done("the grant", "eaos.ship.json", {"eaos.ship.json": '{"allow": ["push", "pr"], "note": 1}\n'})
        rc, out, err = self.ship(t2)                                      # a change to the grant is a person's push
        self.assertEqual(rc, 0, out + err)
        self.assertIn("SHIPPED LOCALLY", out)
        self.assertIn("a person pushes that", out)

        self.write("src/user.ts", "import { plan } from './plan' // local work, never pushed\n")
        self.commit("local work the remote does not have")
        t3, _ = self.done("third", "src/other.ts", {"src/other.ts": "export const other = 3\n"})
        rc, out, err = self.ship(t3)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("SHIPPED LOCALLY", out)
        self.assertIn("other local commits", out)
        self.assertEqual(self.gitout("--git-dir", origin, "branch", "--list", f"eaos/{t3}*"), "")
        self.git("push", "-q", "origin", start)

        self.write("src/plan.ts", "// the person's own work, not committed\n")   # dirty before the task
        t4, _ = self.done("fourth", "src/plan.ts", {"src/plan.ts": "// the person's own work, not committed\nexport const p = 4\n"})
        rc, out, err = self.ship(t4)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("already held uncommitted changes", out)
        self.assertEqual(self.gitout("branch", "--list", f"eaos/{t4}*"), "")
        self.write("src/plan.ts", "export const plan = 1\n")
        self.commit("the person commits their own work")
        self.git("push", "-q", "origin", start)

        # a local push mapping onto the default branch cannot redirect the push
        remote_default = self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/{start}")
        t5, _ = self.done("fifth", "src/other.ts", {"src/other.ts": "export const other = 5\n"})
        self.git("config", "remote.origin.push", f"refs/heads/eaos/{t5}-fifth:refs/heads/{start}")
        rc, out, err = self.ship(t5)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("SHIPPED:", out)
        self.assertEqual(self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/{start}"), remote_default)
        self.assertNotEqual(self.gitout("--git-dir", origin, "rev-parse", f"refs/heads/eaos/{t5}-fifth"), "")
        self.git("config", "--unset", "remote.origin.push")

        self.git("config", "remote.origin.pushurl", os.path.join(tmp, "elsewhere.git"))   # pushes go elsewhere
        t6, _ = self.done("sixth", "src/other.ts", {"src/other.ts": "export const other = 6\n"})
        rc, out, err = self.ship(t6)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("SHIPPED LOCALLY", out)
        self.assertIn("another address", out)


class TestQueue(LineCase):
    def q(self, *args):
        return self.eaos("queue", *args)

    def entry(self, qid):
        with open(os.path.join(self.cwd, ".eaos", "queue", qid + ".json")) as f:
            return json.load(f)

    def test_asks_wait_in_order_and_every_wait_has_a_way_out(self):
        self.assertIn("queue is empty", self.q()[1])
        self.assertEqual(self.q("add")[0], 2)
        rc, out, err = self.q("add", "fix the login loop")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Q-001 queued (0 ahead of it)", out)
        ask = os.path.join(os.path.realpath(self.tmp.name), "ask.md")
        with open(ask, "w") as f:
            f.write("a longer ask\nover two lines\n")
        self.assertIn("Q-002 queued (1 ahead of it)", self.q("add", "--file", ask)[1])
        self.assertEqual(self.entry("Q-002")["ask"], "a longer ask\nover two lines")
        out = self.q("list")[1]
        self.assertRegex(out, r"Q-001 queued +.*fix the login loop")
        self.assertEqual(self.q("answer", "Q-009")[0], 2)
        rc, out, err = self.q("answer", "Q-001", "blue")
        self.assertEqual(rc, 1, out + err)                                # only a waiting or failed ask takes one
        self.assertIn("REFUSED", out)

        e = self.entry("Q-001")
        e.update(status="waiting", wait="open", note="T-001 is still open", sessions=[{"sid": "s-1", "kind": "ask"}])
        with open(os.path.join(self.cwd, ".eaos", "queue", "Q-001.json"), "w") as f:
            json.dump(e, f)
        rc, out, err = self.q("answer", "Q-001", "use", "blue")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("resumed with your answer", out)
        e = self.entry("Q-001")
        self.assertEqual((e["status"], e["answer"], e["tried"]), ("queued", "use blue", []))
        e["status"] = "running"                                           # a run that was killed left this behind
        with open(os.path.join(self.cwd, ".eaos", "queue", "Q-001.json"), "w") as f:
            json.dump(e, f)
        self.assertEqual(self.q("done", "Q-001")[0], 0)                   # no runner holds the lock: it is not running
        self.assertEqual(self.entry("Q-001")["status"], "done")
        self.assertEqual(self.q("drop", "Q-002")[0], 0)
        bad = os.path.join(self.cwd, ".eaos", "queue", "Q-007.json")      # a file that cannot be read keeps its ask
        with open(bad, "w") as f:
            f.write('{"ask": "the original ask", "status": "failed"')
        for how in (("answer", "Q-007", "go"), ("done", "Q-007"), ("drop", "Q-007")):
            rc, out, err = self.q(*how)
            self.assertEqual(rc, 1, out + err)
            self.assertIn("could not be read", out)
            self.assertIn(bad, out)
        with open(bad) as f:
            self.assertIn("the original ask", f.read())                   # never overwritten
        os.remove(bad)
        self.assertIn("queue is empty", self.q()[1])                      # done and dropped asks are not listed as work
        self.assertIn(f"Q-003 queued (0 ahead of it). Start: {EAOS} run", self.q("add", "next thing")[1])

        self.env["EAOS_QUEUE_ID"] = "Q-003"                               # what a runner's session does is stamped
        rc, out, err = self.eaos("task", "new", "queued work", "--kind", "goal")
        gid = out.strip().splitlines()[-1]
        self.assertEqual(self.state(gid)["queue"], "Q-003")
        intent = os.path.join(os.path.realpath(self.tmp.name), "intent.md")
        with open(intent, "w") as f:
            f.write("- R-1 r\n- A-1 a\n")
        self.eaos("goal", "intent", gid, "--file", intent)
        rc, out, err = self.eaos("goal", "lock", gid)
        self.assertEqual(rc, 1, out + err)                                # a queued run never approves its own contract
        self.assertIn("REFUSED", out)
        self.assertIsNone(self.state(gid)["goal"].get("intent_sha"))
        self.env.pop("EAOS_QUEUE_ID")
        self.env["EAOS_QUEUE_ID"] = "not-an-id"
        rc, out, err = self.eaos("task", "new", "other work", "--kind", "chore")
        self.assertNotIn("queue", self.state(out.strip().splitlines()[-1]))


FAKE_HOST = os.path.join(ROOT, "tests", "fixtures", "fake_host.py")
RUN_PLAN = ("# Plan: Plans\n\n## Requirements\n- R-1 Plans can change.\n- R-2 Others are told.\n\n"
            "## Acceptance\n- A-1 A changed plan is seen by others.\n\n## Items\n"
            "- I-1 [build] change a plan | serves R-1 | paths src/plan.ts | ac the plan changes\n"
            "- I-2 [build] tell others | serves R-2 | after I-1 | paths src/other.ts | ac others see it\n")


class RunCase(LineCase):
    def setUp(self):
        super().setUp()
        tmp = os.path.realpath(self.tmp.name)
        host = os.path.join(tmp, "fake-claude")
        with open(host, "w") as f:
            f.write(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_HOST}" "$@"\n')
        os.chmod(host, os.stat(host).st_mode | stat.S_IXUSR)
        self.plan_path, self.log_path = os.path.join(tmp, "plan.json"), os.path.join(tmp, "host.log")
        self.env.update(EAOS_RUN_HOST_BIN=host, FAKE_HOST_PLAN=self.plan_path, FAKE_HOST_LOG=self.log_path)
        self.env.pop("CLAUDECODE", None)            # these tests are run from inside a session
        self.turns([])

    def turns(self, turns):
        with open(self.plan_path, "w") as f:
            json.dump(turns, f)

    def log(self):
        if not os.path.isfile(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(ln) for ln in f if ln.strip()]

    def run_queue(self, *args):
        return self.eaos("run", "--unattended", *args)

    def queue_files(self):
        qdir = os.path.join(self.cwd, ".eaos", "queue")
        out = {}
        for name in sorted(os.listdir(qdir)):
            if os.path.isfile(os.path.join(qdir, name)):
                with open(os.path.join(qdir, name)) as f:
                    out[name] = f.read()
        return out

    def work(self, tid, title, path):
        """The ops of one session that does a whole small task."""
        return [["eaos", "task", "new", title, "--brief", "--paths", path, "--criterion", "AC-1: it works"],
                ["write", os.path.join(self.cwd, path), f"export const v = '{title}'\n"],
                ["eaos", "finish", tid, "--verdict", self.OK]]


class TestRun(RunCase):
    def test_asks_are_worked_one_lean_session_each_and_every_stop_names_the_way_on(self):
        rc, out, err = self.eaos("run")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("terminal", out)                                    # not a terminal, and not said to be unattended
        self.env["EAOS_QUEUE_ID"] = "Q-001"
        self.assertIn("RUN REFUSED", self.run_queue()[1])
        self.env.pop("EAOS_QUEUE_ID")
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RUN FINISHED: 0 done, queue is empty", out)

        self.eaos("queue", "add", "fix lonely")
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("/agentic-os fix lonely", out)
        self.assertEqual(self.log(), [])                                  # a dry run starts nothing
        self.turns([{"ops": self.work("T-001", "fix lonely", "src/lonely.ts"), "result": "It is fixed."}])
        start = self.gitout("branch", "--show-current")
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Q-001 DONE: T-001 closed verified", out)
        self.assertEqual(self.gitout("branch", "--show-current"), start)  # the runner ships without --stay
        self.assertIn("SHIPPED LOCALLY", out)
        self.assertIn("It is fixed.", out)
        self.assertIn("written before the runner shipped it", out)       # the report cannot contradict the ship
        self.assertLess(out.index("It is fixed."), out.index("written before the runner shipped it"))
        self.assertIn("RUN FINISHED: 1 done", out)
        first = self.log()[0]
        self.assertTrue(any("started by `eaos run`" in o for o in first["outs"]), first["outs"])   # the lead is told at the start
        self.assertEqual((first["queue"], first["codes"]), ("Q-001", [0, 0, 0]))
        self.assertEqual(first["argv"][:3], ["-p", "/agentic-os fix lonely", "--session-id"])
        self.assertIn("--strict-mcp-config", first["argv"])
        self.assertNotIn("--permission-mode", first["argv"])
        self.assertEqual(self.state("T-001")["queue"], "Q-001")
        self.assertNotEqual(self.gitout("branch", "--list", "eaos/T-001-fix-lonely"), "")
        with open(os.path.join(self.cwd, ".eaos", "queue", "Q-001.json")) as f:
            e = json.load(f)
        self.assertEqual((e["status"], e["sessions"][0]["sid"]), ("done", first["argv"][3]))
        self.assertEqual(e["sessions"][0]["prompt"], "/agentic-os fix lonely")    # kept: a retro does not count it as typed

        self.eaos("queue", "add", "paint it")                             # the session asks instead of working
        self.turns([{"result": "Which colour?"},
                    {"ops": self.work("T-002", "paint it", "src/other.ts"), "result": "Painted blue.",
                     "denials": [{"tool_name": "Bash"}]}])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 3, out + err)
        self.assertIn("RUN STOPPED: Q-002 waits on you: the session started no task", out)
        self.assertIn("Which colour?", out)
        self.assertIn(f'{EAOS} queue answer Q-002 "<your answer>"', out)          # the path a person can type: no PATH entry is made
        self.assertEqual(self.run_queue()[0], 3)                          # asked again without an answer: the same stop
        self.assertEqual(len(self.log()), 2)                              # and no new session
        self.assertIn(f"Start: {EAOS} run", self.eaos("queue", "answer", "Q-002", "blue")[1])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 0, out + err)
        resumed = self.log()[2]["argv"]
        self.assertEqual(resumed[:4], ["-p", "Answer: blue", "--resume", self.log()[1]["argv"][3]])
        self.assertIn("note: the host refused 1 tool call(s)", out)       # what is on disk decides, not the refusal
        self.assertIn("Q-002 DONE: T-002 closed verified", out)

        self.eaos("queue", "add", "third")
        self.eaos("queue", "add", "fourth")
        self.turns([{"is_error": True}])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RUN FAILED: Q-003", out)
        rc, out, err = self.run_queue()                                   # a failed ask blocks the ones behind it
        self.assertEqual(rc, 1, out + err)
        self.assertIn("Q-003 failed", out)
        self.assertIn(f"{EAOS} queue drop Q-003", out)
        self.assertEqual(len(self.log()), 4)
        self.eaos("queue", "drop", "Q-003")

        self.write("handoff.md", "an editor's or a note's file\n")           # untracked: not an uncommitted product change
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("handoff.md", out)
        self.assertIn("/agentic-os", out)
        os.remove(os.path.join(self.cwd, "handoff.md"))
        self.write("stray.txt", "tracked\n")
        self.git("add", "stray.txt")
        self.git("commit", "-q", "-m", "a tracked file")
        self.write("stray.txt", "nobody's task\n")                       # a tracked file with changes does block
        before = self.queue_files()
        rc, out, err = self.run_queue("--dry-run")                        # a dry run says the wait and saves nothing
        self.assertEqual(rc, 3, out + err)
        self.assertIn("RUN WOULD STOP", out)
        self.assertIn("stray.txt", out)
        self.assertEqual(self.queue_files(), before)
        self.assertEqual(json.loads(before["Q-004.json"])["status"], "queued")
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 3, out + err)
        self.assertIn("stray.txt", out)                                   # never start an ask on somebody's loose work
        self.assertNotIn("queue answer", out)                             # an answer cannot tidy the person's tree
        self.assertIn(f"{EAOS} queue drop Q-004", out)
        self.assertIn(f"then `{EAOS} run`", out)
        self.git("checkout", "--", "stray.txt")
        self.eaos("queue", "answer", "Q-004")

        self.turns([{"sleep": 30, "silent": True}])
        rc, out, err = self.run_queue("--turn-minutes", "0.03")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("no result after", out)
        with open(os.path.join(self.cwd, ".eaos", "queue", "Q-004.json")) as f:
            e = json.load(f)
        self.assertEqual((e["status"], len(e["sessions"])), ("failed", 1))  # the session id was kept: it can be resumed

        self.eaos("queue", "drop", "Q-004")                               # a closed task a dry run must not ship
        self.eaos("queue", "add", "dry shipped")
        tid, _ = self.done("dry shipped", "src/dry.ts", {"src/dry.ts": "export const d = 1\n"})
        st = self.state(tid)
        st["queue"] = "Q-005"
        self.put_state(tid, st)
        before = (self.queue_files(), self.gitout("branch", "--list"), self.gitout("status", "--porcelain"),
                  self.gitout("rev-parse", "HEAD"), self.state(tid))
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"Q-005 would ship {tid}", out)
        self.assertEqual((self.queue_files(), self.gitout("branch", "--list"), self.gitout("status", "--porcelain"),
                          self.gitout("rev-parse", "HEAD"), self.state(tid)), before)
        rc, out, err = self.run_queue()                                   # and it is still there to ship
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Q-005 DONE", out)

        # a signal ends the session; the next run resumes it with "Continue." instead of "started no task"
        self.eaos("queue", "add", "signalled")
        nxt = f"T-{int(tid[2:]) + 1:03d}"
        self.turns([{"sleep": 30, "silent": True}, {"ops": self.work(nxt, "signalled", "src/sig.ts"), "result": "Resumed."}])
        n_before = len(self.log())
        p = subprocess.Popen([sys.executable, EAOS, "run", "--unattended"], cwd=self.cwd, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(100):
            if len(self.log()) > n_before:
                break
            time.sleep(0.2)
        self.assertGreater(len(self.log()), n_before)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 130, out + err)
        self.assertIn(f'`{EAOS} run` resumes it with "Continue."', out)
        killed = self.log()[-1]["argv"][3]
        qfile = os.path.join(self.cwd, ".eaos", "queue", "Q-006.json")
        with open(qfile) as f:
            saved = f.read()
        e = json.loads(saved)
        self.assertEqual((e["status"], e["wait"], e["resume"]), ("waiting", "stopped", True))
        e["sessions"][-1]["sid"] = None                                   # a session that never started is not resumed
        with open(qfile, "w") as f:
            json.dump(e, f)
        rc, out, err = self.run_queue("--dry-run")
        self.assertNotIn("Continue.", out)
        with open(qfile, "w") as f:
            f.write(saved)
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"-p Continue. --resume {killed}", out)
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.log()[-1]["argv"][:4], ["-p", "Continue.", "--resume", killed])
        self.assertIn("Q-006 DONE", out)
        with open(qfile) as f:
            e = json.load(f)
        self.assertNotIn("resume", e)                                     # taken once: a later wait does not resume again
        self.assertIsNone(e["wait"])

    def test_an_ask_that_names_an_untracked_file_stops_before_its_session(self):
        self.write("src/new_feature.py", "def draft():\n    pass\n")         # the person's untracked draft
        self.write("notes/other.md", "unrelated\n")
        self.eaos("queue", "add", "finish src/new_feature.py")
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 3, out + err)
        self.assertIn("src/new_feature.py", out)                          # named: ship could not commit a change to it
        self.assertIn("commit or stash", out)
        self.assertIn(f"{EAOS} queue answer Q-001", out)                  # a task that only reads it may go on
        self.assertNotIn("other.md", out)
        self.assertEqual(self.log(), [])                                  # no session was paid for
        self.eaos("queue", "answer", "Q-001", "it only reads it")
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("/agentic-os finish src/new_feature.py", out)
        self.eaos("queue", "drop", "Q-001")
        self.eaos("queue", "add", "finish new_feature.py.")               # by its file name, when only one has it
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("src/new_feature.py", out)
        self.eaos("queue", "drop", "Q-002")
        self.write("lib/new_feature.py", "x = 1\n")                     # two share the name: only a path names one
        self.eaos("queue", "add", "finish new_feature.py and polish other.md")
        rc, out, err = self.run_queue("--dry-run")
        self.assertNotIn("new_feature.py", out)
        self.assertIn("notes/other.md", out)
        self.eaos("queue", "drop", "Q-003")
        self.eaos("queue", "add", "add a settings page")                  # unrelated untracked files do not block
        rc, out, err = self.run_queue("--dry-run")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("new_feature", out)
        self.assertIn("/agentic-os", out)

    def two_on_one_file(self, order):
        """One ask whose session makes T-001 and T-002, plain tasks that both edit src/shared.ts,
        and T-001 alone edits src/a.ts. order "both-then-close": both edit, then both close;
        "close-then-edit": T-001 closes before T-002 edits the file."""
        shared = os.path.join(self.cwd, "src", "shared.ts")
        new = [["eaos", "task", "new", "first part", "--brief", "--paths", "src/shared.ts,src/a.ts",
                "--criterion", "AC-1: it works"],
               ["eaos", "task", "new", "second part", "--brief", "--paths", "src/shared.ts",
                "--criterion", "AC-1: it works"]]
        one = [["write", shared, "export const a = 1\n"], ["write", os.path.join(self.cwd, "src", "a.ts"), "a\n"]]
        two = [["write", shared, "export const a = 1\nexport const b = 2\n"]]
        close = [["eaos", "finish", "T-001", "--verdict", self.OK], ["eaos", "finish", "T-002", "--verdict", self.OK]]
        if order == "both-then-close":
            return new[:1] + one + new[1:] + two + close
        return new[:1] + one + close[:1] + new[1:] + two + close[1:]

    def test_two_tasks_of_one_ask_that_edit_one_file_ship_together(self):
        for order in ("both-then-close", "close-then-edit"):
            with self.subTest(order=order):
                self.tearDown()
                self.setUp()
                self.eaos("queue", "add", "two parts")
                self.turns([{"ops": self.two_on_one_file(order), "result": "Both parts done."}])
                start = self.gitout("branch", "--show-current")
                rc, out, err = self.run_queue()
                self.assertEqual(rc, 0, out + err + json.dumps(self.log()))
                self.assertIn("Q-001 DONE: T-001 closed verified, T-002 closed verified", out)
                branch = "eaos/T-001-first-part"
                self.assertEqual(self.gitout("branch", "--list", "eaos/*").split(), [branch])   # one branch, one unit
                with self.subTest("the branch holds both edits"):
                    self.assertEqual(self.gitout("show", f"{branch}:src/shared.ts"),
                                     "export const a = 1\nexport const b = 2")
                    self.assertEqual(self.gitout("show", f"{branch}:src/a.ts"), "a")
                self.assertEqual(self.gitout("rev-list", "--count", f"{start}..{branch}"), "1")
                self.assertEqual(self.gitout("log", "-1", "--format=%s", branch), "first part; second part")
                msgs = self.gitout("log", "--format=%B", f"{start}..{branch}")
                self.assertIn("EAOS-Task: T-001 (verified)", msgs)            # the shared file's commit names both
                self.assertIn("EAOS-Task: T-002 (verified)", msgs)
                self.assertEqual(self.state("T-002")["ship"]["with"], "T-001")
                rc, out, err = self.eaos("ship", "T-002")                    # it shipped with T-001: not again alone
                self.assertEqual(rc, 1, out + err)
                self.assertIn("shipped with T-001", out)

    def test_a_shared_file_changed_after_both_closes_is_still_refused(self):
        self.eaos("queue", "add", "two parts")
        ops = self.two_on_one_file("both-then-close")
        ops.append(["write", os.path.join(self.cwd, "src", "shared.ts"), "the person's own edit\n"])
        self.turns([{"ops": ops}])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 3, out + err)
        self.assertIn("changed since it was verified: src/shared.ts", out)
        self.assertEqual(self.gitout("branch", "--list", "eaos/*"), "")      # nothing was committed

    def test_a_goal_stops_for_the_lock_then_runs_an_item_a_session(self):
        plan = os.path.join(os.path.realpath(self.tmp.name), "goal-plan.md")
        self.eaos("queue", "add", "let plans change and tell others")
        self.turns([{"ops": [["write", plan, RUN_PLAN], ["eaos", "goal", "plan", "--file", plan],
                             ["eaos", "goal", "lock", "T-001"]], "result": "Here is the contract."}])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 3, out + err)
        self.assertIn("the contract of T-001 waits for your yes", out)
        self.assertIn(f"`{EAOS} goal lock T-001` and `{EAOS} run`", out)
        self.assertNotIn("queue answer", out)                             # a session cannot give the person's yes
        self.assertEqual(self.log()[0]["codes"], [0, 0, 1])               # the session could not lock it
        self.assertIsNone(self.state("T-001")["goal"].get("intent_sha"))
        rc, out, err = self.eaos("goal", "lock", "T-001")                 # the person does
        self.assertEqual(rc, 0, out + err)

        def item(tid, path):
            return [["eaos", "goal", "next", "T-001"], ["eaos", "rules", tid, "--paths", path], ["write", os.path.join(self.cwd, path), f"export const v = '{tid}'\n"],
                    ["eaos", "verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran it: saw the value"],
                    ["eaos", "finish", tid]]

        self.turns([{"ops": item("T-002", "src/plan.ts")}, {"ops": item("T-003", "src/other.ts")},
                    {"ops": [["eaos", "verify", "T-001", "--criterion", "A-1", "--verdict", "verified",
                              "--evidence", "ran both: the change was seen"], ["eaos", "finish", "T-001"]],
                     "result": "The goal is done."}])
        rc, out, err = self.run_queue()
        self.assertEqual(rc, 0, out + err)
        log = self.log()
        self.assertEqual([x["argv"][1] for x in log[1:]], ["/agentic-os next", "/agentic-os next", "/agentic-os accept"])
        self.assertEqual(len({x["argv"][3] for x in log}), 4)             # a fresh session each
        for x, tid in ((log[1], "T-002"), (log[2], "T-003")):             # the session is told to start its own item
            self.assertIn(f"NEXT: {tid}", x["outs"][0])
            self.assertIn("next: start it now", x["outs"][0])
        self.assertIn("Q-001 DONE: T-001 closed", out)
        self.assertIn("2 commits", out)
        self.assertIn("The goal is done.", out)


if __name__ == "__main__":
    unittest.main()
