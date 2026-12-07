#!/usr/bin/env python3
"""The line around a session: ship, the queue and the runner. The pure parts need no repository;
the rest runs the real `eaos` in a throwaway git repository."""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
