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


if __name__ == "__main__":
    unittest.main()
