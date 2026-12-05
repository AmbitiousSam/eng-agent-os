#!/usr/bin/env python3
"""test_eaos_roles.py: the reader of routing.yaml's models block and lead_edits."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime"))
import eaos_roles as M  # noqa: E402

TIERED = """
version: 4
models:
  # a comment
  mode: tiered        # inherit = as before
  roles:
    lead: inherit
    build: sonnet
    edit: haiku
    read: haiku
    map: sonnet
    check: inherit
lead_edits: 2
budget:
  max_parallel_readers: 4
  roles:
    build: wrong
"""


class Roles(unittest.TestCase):
    def test_parse(self):
        c = M.parse(TIERED)
        self.assertEqual(c["mode"], "tiered")
        self.assertEqual(c["lead_edits"], 2)
        self.assertEqual(c["roles"], {"lead": "inherit", "build": "sonnet", "edit": "haiku",
                                      "read": "haiku", "map": "sonnet", "check": "inherit"})

    def test_inherit_ignores_roles(self):
        c = M.parse(TIERED.replace("mode: tiered", "mode: inherit"))
        self.assertEqual(M.model_for(c, "build"), "inherit")
        self.assertIsNone(M.pin_for(c, "eaos-builder"))
        self.assertIsNone(M.mismatch(c, "edit", "eaos-builder", "opus"))

    def test_missing_file_is_inherit_with_no_limit(self):
        c = M.read("/nonexistent/routing.yaml")
        self.assertEqual((c["mode"], c["lead_edits"]), ("inherit", None))

    def test_unknown_mode_is_inherit(self):
        self.assertEqual(M.parse("models:\n  mode: banana\n")["mode"], "inherit")

    def test_pins_and_spawn_model(self):
        c = M.parse(TIERED)
        self.assertEqual(M.pin_for(c, "eaos-builder"), "sonnet")
        self.assertEqual(M.pin_for(c, "eaos-reader"), "haiku")
        self.assertIsNone(M.pin_for(c, "eaos-checker"))
        self.assertIsNone(M.spawn_model(c, "build"))
        self.assertEqual(M.spawn_model(c, "edit"), "haiku")
        self.assertEqual(M.spawn_model(c, "map"), "sonnet")
        self.assertIsNone(M.spawn_model(c, "read"))
        self.assertIsNone(M.spawn_model(c, "check"))

    def test_mismatch(self):
        c = M.parse(TIERED)
        self.assertIsNone(M.mismatch(c, "build", "eaos-builder", ""))
        self.assertIsNone(M.mismatch(c, "edit", "eaos-builder", "haiku"))
        self.assertIn("model haiku", M.mismatch(c, "edit", "eaos-builder", ""))
        self.assertIn("an edit unit runs on haiku", M.mismatch(c, "edit", "eaos-builder", ""))
        self.assertIn("a build unit runs on sonnet", M.mismatch(c, "build", "eaos-builder", "opus"))
        self.assertIn("would run on opus", M.mismatch(c, "build", "eaos-builder", "opus"))
        self.assertIn("no model", M.mismatch(c, "check", "eaos-checker", "sonnet"))
        self.assertIsNone(M.mismatch(c, "check", "eaos-checker", None))
        self.assertIsNone(M.mismatch(c, "nonsense", "eaos-builder", "opus"))

    def test_a_kind_on_inherit_behind_a_pinned_agent_cannot_be_spawned(self):
        self.assertEqual(M.unspawnable(M.parse(TIERED)), [])
        self.assertEqual(M.unspawnable(M.parse(TIERED.replace("mode: tiered", "mode: inherit")
                                               .replace("edit: haiku", "edit: inherit"))), [])
        lines = M.unspawnable(M.parse(TIERED.replace("edit: haiku", "edit: inherit")))
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("roles.edit is inherit", lines[0])
        self.assertIn("eaos-builder", lines[0])
        lines = M.unspawnable(M.parse(TIERED.replace("map: sonnet", "map: inherit")))
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("roles.map is inherit", lines[0])
        self.assertEqual(M.unspawnable(M.parse(TIERED.replace("edit: haiku", "edit: inherit")
                                               .replace("build: sonnet", "build: inherit"))), [])


if __name__ == "__main__":
    unittest.main()
