#!/usr/bin/env python3
"""test_eaos_factory.py — the goal line, the context file and design decisions, through the CLI.

Every test runs the real `eaos` in a throwaway git repository (GateCase), with the user-level
rules pointed at a temp directory, the routing fixture, and no browser."""
import json
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_eaos_gate import EAOS, GateCase  # noqa: E402

ROUTING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "routing.yaml")


def runtime_module():
    from test_eaos_gate import runtime
    return runtime()


class FactoryCase(GateCase):
    def setUp(self):
        super().setUp()
        self.env["EAOS_ROUTING"] = ROUTING
        self.env["EAOS_BROWSER"] = ""
        self.env.pop("EAOS_QUEUE_ID", None)

    def outside(self, name, text):
        """A file beside the repository, never inside it: it must not be part of any change."""
        path = os.path.join(os.path.realpath(self.tmp.name), name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def task_dirs(self):
        return sorted(n for n in os.listdir(os.path.join(self.cwd, ".eaos")) if re.match(r"^T-\d+$", n))

    def put_state(self, tid, state):
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)


class TestContextFile(FactoryCase):
    def test_context_is_printed_capped_labelled_and_never_part_of_the_change(self):
        snap0 = self.eaos("snapshot")[1]
        self.write("eaos.context.md", "Paying users are schools.\n" + "x" * 3000 + "\n")
        self.assertEqual(self.eaos("snapshot")[1], snap0)          # outside the code snapshot
        out = self.start(paths="src/lonely.ts")
        self.assertIn("context (eaos.context.md", out)
        self.assertIn("not shown to the person at a goal lock", out)
        self.assertIn("Paying users are schools.", out)
        self.assertIn("over its cap", out)
        self.assertEqual([ln for ln in self.state()["gate"]["applies"] if "eaos.context.md" in ln], [])

        # a change big enough for a checker: its brief carries the context and keeps its last line
        self.write("src/lonely.ts", "".join(f"export const a{i} = {i}\n" for i in range(170)))
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("eaos-checker", out)
        self.assertIn("  context (eaos.context.md", out)
        self.assertIn("eaos finish T-001", [ln for ln in out.splitlines() if ln.strip()][-1])
        changed = [ln for ln in out.splitlines() if "changed:" in ln]
        self.assertTrue(changed, out)
        self.assertNotIn("eaos.context.md", changed[0])

        # something at that name that is not a regular file is said, never opened
        os.remove(os.path.join(self.cwd, "eaos.context.md"))
        os.symlink("/etc/hosts", os.path.join(self.cwd, "eaos.context.md"))
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/lonely.ts")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("eaos.context.md is there and could not be read (not a regular file)", out)
        os.remove(os.path.join(self.cwd, "eaos.context.md"))
        self.assertNotIn("context", self.eaos("rules", "T-001", "--paths", "src/lonely.ts")[1].split("planned:")[0])

        # the unit brief carries it too, and it never counts toward the brief's size limit
        self.write("eaos.context.md", "Paying users are schools.\n")
        rc, brief, err = self.eaos("unit", "start", "T-001", "--kind", "build", "--title", "do it",
                                   "--criterion", "AC-1", "--decided", "none")
        self.assertEqual(rc, 0, brief + err)
        self.assertIn("context (eaos.context.md", brief)
        self.assertLess(brief.index("context (eaos.context.md"), brief.index("Item: do it"))

    def rules_promptly(self):
        """`eaos rules` with a deadline: a pipe that was opened would block the read forever."""
        try:
            r = subprocess.run([sys.executable, EAOS, "rules", "T-001", "--paths", "src/lonely.ts"],
                               cwd=self.cwd, env=self.env, capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("eaos rules hung on eaos.context.md: it was opened")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_a_directory_or_a_pipe_at_the_context_name_is_never_opened(self):
        self.start(paths="src/lonely.ts")
        path = os.path.join(self.cwd, "eaos.context.md")
        os.mkdir(path)
        self.assertIn("eaos.context.md is there and could not be read (not a regular file)", self.rules_promptly())
        os.rmdir(path)
        if not hasattr(os, "mkfifo"):
            self.skipTest("no named pipes on this platform")
        os.mkfifo(path)
        try:
            self.assertIn("eaos.context.md is there and could not be read (not a regular file)",
                          self.rules_promptly())
        finally:
            os.remove(path)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "root reads a chmod 000 file")
    def test_a_context_file_that_cannot_be_read_says_why(self):
        self.start(paths="src/lonely.ts")
        self.write("eaos.context.md", "Paying users are schools.\n")
        path = os.path.join(self.cwd, "eaos.context.md")
        os.chmod(path, 0)
        try:
            out = self.rules_promptly()
        finally:
            os.chmod(path, 0o644)
        self.assertIn("eaos.context.md is there and could not be read (PermissionError)", out)
        self.assertNotIn("Paying users are schools.", out)


INTENT = ("# Link shortener\n\nGoal: short links that expire.\n\n## Requirements\n"
          "- R-1 Links expire after 7 days.\n- **R-2** Unknown slugs return 404.\n\n"
          "## Design decisions\n- D-1 Expiry is computed at read time from created_at; no background job.\n\n"
          "## Acceptance\n- A-1 An 8-day-old link does not redirect.\n")


class GoalCase(FactoryCase):
    """A goal made the old way: task new --kind goal, goal intent, goal lock, goal item."""

    def goal(self, title="Link shortener"):
        rc, out, err = self.eaos("task", "new", title, "--kind", "goal", "--stakes", "internal")
        self.assertEqual(rc, 0, out + err)
        return out.strip().splitlines()[-1]

    def old_lock(self, gid, text=INTENT):
        path = self.outside(f"intent-{gid}.md", text)
        self.assertEqual(self.eaos("goal", "intent", gid, "--file", path)[0], 0)
        rc, out, err = self.eaos("goal", "lock", gid)
        self.assertEqual(rc, 0, out + err)
        return out

    def item(self, gid, title, serves, *extra, kind="build"):
        rc, out, err = self.eaos("goal", "item", gid, "--title", title, "--kind", kind,
                                 *(["--serves", serves] if serves else []), *extra)
        self.assertEqual(rc, 0, out + err)
        return out.strip().splitlines()[-1]

    def close_item(self, tid, verdict="verified"):
        self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", verdict,
                  "--evidence", "executed: observed the result")
        return self.eaos("finish", tid)

    def grade(self, gid, cid, verdict="verified"):
        return self.eaos("verify", gid, "--criterion", cid, "--verdict", verdict,
                         "--evidence", "executed against the finished whole: observed it")


class TestDesignDecisions(GoalCase):
    def test_decisions_are_parsed_carried_into_briefs_and_graded_on_the_goal(self):
        m = runtime_module()
        p = m.goal_parse("- D-1 one\n**D-2** two\nprose that names D-3 in the middle\n- R-1 r\n- A-1 a\n")
        self.assertEqual((p["R"], p["A"], p["D"]), (["R-1"], ["A-1"], ["D-1", "D-2"]))
        self.assertEqual(p["text"]["D-2"], "two")
        self.assertEqual(m.goal_parse_ids("- R-1 r\n- A-1 a\n"), (["R-1"], ["A-1"]))

        gid = self.goal()
        self.old_lock(gid)
        self.assertEqual(self.state(gid)["goal"]["decisions"], ["D-1"])
        rc, out, err = self.eaos("goal", "item", gid, "--title", "x", "--serves", "R-1", "--honours", "D-9")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("D-9", err)
        a = self.item(gid, "expiry", "R-1", "--honours", "D-1")
        b = self.item(gid, "404s", "R-2")
        self.assertEqual(self.state(a)["honours"], ["D-1"])
        self.assertEqual(self.eaos("goal", "check", gid)[0], 0)

        # an item that honours a decision the contract no longer has is a plan problem
        st = self.state(gid)
        st["goal"]["items"][1]["honours"] = ["D-7"]
        self.put_state(gid, st)
        rc, out, err = self.eaos("goal", "check", gid)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(f"{b} honours D-7", out)
        st["goal"]["items"][1]["honours"] = []
        self.put_state(gid, st)

        # the builder's brief has the requirement and the decision in the contract's words
        self.assertEqual(self.eaos("rules", a, "--paths", "src/plan.ts")[0], 0)
        rc, brief, err = self.eaos("unit", "start", a, "--kind", "build", "--title", "expiry", "--decided", "none")
        self.assertEqual(rc, 0, brief + err)
        self.assertIn(f"Requirement R-1 (goal {gid}): Links expire after 7 days.", brief)
        self.assertIn("Design decision D-1", brief)
        self.assertIn("no background job", brief)
        uid = brief.splitlines()[0]
        self.eaos("unit", "cancel", a, uid, "--reason", "the test only wanted the brief")

        for tid in (a, b):
            rc, out, err = self.close_item(tid)
            self.assertIn(rc, (0, 3), out + err)
        self.grade(gid, "A-1")
        rc, out, err = self.eaos("finish", gid)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("design decision(s) without a verdict: D-1", out + err)
        self.grade(gid, "D-1", "failed")
        self.assertEqual(self.eaos("finish", gid)[0], 1)
        status = self.eaos("goal", "status", gid)[1]
        self.assertIn("| Decision | Honoured by | Verdict |", status)
        self.assertIn(f"| D-1 | {a} | failed |", status)
        self.grade(gid, "D-1")
        rc, out, err = self.eaos("finish", gid)
        self.assertEqual(rc, 0, out + err)

        # a goal with no D lines reads as before
        g2 = self.goal("Other thing")
        self.old_lock(g2, "# Other\n- R-1 one thing.\n- A-1 it is seen.\n")
        self.assertEqual(self.state(g2)["goal"].get("decisions"), [])
        self.assertNotIn("Decision", self.eaos("goal", "status", g2)[1])


class TestGoalSaysWhatIsNext(GoalCase):
    def test_each_close_names_the_next_step_and_acceptance_is_one_command(self):
        long_intent = INTENT + "".join(f"- A-{n} " + "long acceptance line " * 18 + "\n" for n in range(2, 27))
        gid = self.goal()
        self.old_lock(gid, long_intent)
        a = self.item(gid, "expiry", "R-1", "--honours", "D-1")
        b = self.item(gid, "404s", "R-2", "--after", a)

        rc, out, err = self.eaos("goal", "next")                 # no id: the one open goal
        self.assertEqual(rc, 0, out + err)
        self.assertIn("spawn budget (live", out)
        self.assertIn(f"NEXT: {a} [build] expiry", out)
        self.assertIn("  - R-1 Links expire after 7 days.", out)
        self.assertIn("honours: D-1", out)
        self.assertIn(f"rules {a} --paths FILES", out)
        self.assertNotIn("fresh context", out)
        self.assertEqual(self.eaos("goal", "accept", gid)[0], 3)

        rc, out, err = self.close_item(a)
        self.assertIn(rc, (0, 3), out + err)
        self.assertIn(f"GOAL {gid}: 1/2 items closed ({a} verified). For the lead", out)
        self.assertIn(f"NEXT: {b} [build] 404s", out)
        rc, out, err = self.close_item(b)
        self.assertIn(f"GOAL {gid}: 2/2 items closed", out)
        self.assertIn(f"goal accept {gid} and do what it prints", out)
        self.assertNotIn("ACCEPTANCE NEEDED", out)               # the brief is the checker's to fetch

        rc, out, err = self.eaos("goal", "next", gid)            # the lead asking again gets the same one line
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("ACCEPTANCE NEEDED", out)
        rc, out, err = self.eaos("goal", "accept", gid)
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(out.startswith(f"ACCEPTANCE NEEDED: {gid}"), out)
        self.assertIn("    A-1: An 8-day-old link does not redirect.", out)
        self.assertIn("    D-1: Expiry is computed at read time", out)
        self.assertIn("more line(s) not shown", out)             # the long contract was cut ...
        last = [ln for ln in out.splitlines() if ln.strip()][-1]
        self.assertIn(f"finish {gid}", last)                     # ... and the closing line was not

        self.grade(gid, "A-1", "failed")
        out = self.eaos("goal", "accept", gid)[1]
        self.assertIn("A-1: An 8-day-old link does not redirect. (was failed: grade it again)", out)
        self.assertNotIn("stands: A-1", out)
        for n in range(1, 27):
            self.grade(gid, f"A-{n}")
        out = self.eaos("goal", "accept", gid)[1]
        self.assertIn("ACCEPTANCE NEEDED", out)                  # D-1 is still to grade
        self.assertIn("stands: A-1", out)
        self.grade(gid, "D-1")
        rc, out, err = self.eaos("goal", "accept", gid)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"ACCEPTANCE GRADED: {gid}", out)

        self.goal("A second goal")
        rc, out, err = self.eaos("goal", "next")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("name the goal", err)

    def test_a_goal_that_cannot_go_on_says_why_and_never_says_next(self):
        gid = self.goal()
        path = self.outside("intent.md", INTENT)
        self.eaos("goal", "intent", gid, "--file", path)
        rc, out, err = self.eaos("goal", "next", gid)
        self.assertEqual(rc, 3, out + err)
        self.assertIn(f"NOT LOCKED: {gid}", out)
        self.eaos("goal", "lock", gid)
        rc, out, err = self.eaos("goal", "next", gid)
        self.assertEqual(rc, 3, out + err)
        self.assertIn(f"NO ITEMS: {gid}", out)

        a = self.item(gid, "expiry", "R-1")
        rc, out, err = self.close_item(a, "blocked")             # closes without a pass
        self.assertIn(f"GOAL {gid}: 1/1 items closed", out)
        self.assertIn("BLOCKED: no item is ready", out)
        self.assertIn("--kind fix", out)
        self.assertNotIn("NEXT:", out)

        c = self.item(gid, "fix: expiry", "R-1", kind="fix")
        rc, out, err = self.eaos("episode", "close", c, "--abandon", "--reason", "not needed after all")
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"GOAL {gid}: 2/2 items closed", out)      # an abandoned item is said too
        self.assertIn("BLOCKED: no item is ready", out)

        # an item whose state is gone: the close of another says it could not look, never nothing
        d = self.item(gid, "fix again", "R-1", kind="fix")
        e = self.item(gid, "404s", "R-2")
        os.remove(os.path.join(self.cwd, ".eaos", d, "state.json"))
        rc, out, err = self.close_item(e)
        self.assertIn(f"GOAL {gid}:", out)
        self.assertIn(f"COULD NOT READ: .eaos/{d}/state.json", out)
        self.assertIn(f"could not read: {d}", out)
        self.assertNotIn(f"open: {d}", out)                       # never said to be open
        self.assertIn(f"restore .eaos/<item>/state.json for {d}", out)
        self.assertNotIn("NEXT:", out)
        rc, out, err = self.eaos("goal", "next", gid)
        self.assertEqual(rc, 3, out + err)
        self.assertIn(f"COULD NOT READ: .eaos/{d}/state.json", out)

        # an item still to start while another cannot be read: the NEXT line says it too
        f = self.item(gid, "more", "R-2")
        rc, out, err = self.eaos("goal", "next", gid)
        self.assertIn(f"COULD NOT READ: .eaos/{d}/state.json", out)
        self.assertIn(f"NEXT: {f}", out)

    def test_a_close_whose_goal_cannot_be_read_says_so(self):
        gid = self.goal()
        self.old_lock(gid)
        a = self.item(gid, "expiry", "R-1")
        self.item(gid, "404s", "R-2")
        st = self.state(gid)
        with open(os.path.join(self.cwd, ".eaos", gid, "state.json"), "w", encoding="utf-8") as fh:
            fh.write("{ not json")
        rc, out, err = self.close_item(a)
        self.assertIn(f"GOAL {gid}: what is next could not be worked out", out)
        self.assertIn(f"goal next {gid}", out)
        self.put_state(gid, st)

    def backdate(self, gid, *cids):
        st = self.state(gid)
        for c in cids:
            st["criteria"][c]["at"] = "2000-01-01T00:00:00"
        self.put_state(gid, st)

    def test_a_failed_line_stops_the_checkers_and_names_a_fix_item(self):
        gid = self.goal()
        self.old_lock(gid)
        a = self.item(gid, "expiry", "R-1", "--honours", "D-1")
        b = self.item(gid, "404s", "R-2")
        for t in (a, b):
            self.assertIn(self.close_item(t)[0], (0, 3))
        self.grade(gid, "A-1", "failed")
        self.grade(gid, "D-1")
        for _ in range(2):                                        # asking again changes nothing
            rc, out, err = self.eaos("goal", "next", gid)
            self.assertEqual(rc, 3, out + err)
            self.assertIn(f"ACCEPTANCE FAILED: {gid}", out)
            self.assertIn("A-1 (executed against the finished whole", out)
            self.assertIn("--kind fix", out)
            self.assertNotIn("Start a new", out)
            self.assertNotIn("do what it prints", out)
            self.assertNotIn("NEXT:", out)
        self.assertEqual(self.eaos("finish", gid)[0], 1)

        # a fix item closes: the failed line is older than the change and goes back to a checker
        self.backdate(gid, "A-1", "D-1")
        c = self.item(gid, "fix: expiry", "R-1", kind="fix")
        rc, out, err = self.close_item(c)
        self.assertNotIn("ACCEPTANCE FAILED", out)
        self.assertIn(f"goal accept {gid} and do what it prints", out)
        out = self.eaos("goal", "accept", gid)[1]
        self.assertIn("(was failed: grade it again)", out)

    def test_finish_refuses_a_goal_on_grades_older_than_the_last_close(self):
        gid = self.goal()
        self.old_lock(gid)
        a = self.item(gid, "expiry", "R-1", "--honours", "D-1")
        b = self.item(gid, "404s", "R-2")
        for t in (a, b):
            self.assertIn(self.close_item(t)[0], (0, 3))
        self.grade(gid, "A-1")
        self.grade(gid, "D-1")
        self.backdate(gid, "A-1", "D-1")
        c = self.item(gid, "more", "R-2")
        self.assertIn(self.close_item(c)[0], (0, 3))
        self.assertIn(f"goal accept {gid} and do what it prints", self.eaos("goal", "next", gid)[1])
        rc, out, err = self.eaos("finish", gid)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("graded before the last item closed", out + err)
        self.assertIn("A-1, D-1", out + err)
        self.assertNotIn("closed (verdict", out + err)
        self.grade(gid, "A-1")
        self.grade(gid, "D-1")
        rc, out, err = self.eaos("finish", gid)
        self.assertEqual(rc, 0, out + err)


if __name__ == "__main__":
    unittest.main()
