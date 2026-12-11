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

    def test_order_and_delegate_are_read(self):
        c = M.parse(TIERED.replace("  mode: tiered", "  mode: tiered\n  order: [Mini, haiku, 'sonnet', opus]")
                    .replace("lead_edits: 2", "delegate: always\nlead_edits: 2"))
        self.assertEqual(c["order"], ["mini", "haiku", "sonnet", "opus"])
        self.assertEqual(c["delegate"], "always")
        self.assertEqual(c["roles"]["build"], "sonnet")          # the lines around them still parse
        self.assertEqual(M.parse(TIERED.replace("lead_edits: 2", "delegate: never"))["delegate"], "never")

    def test_order_and_delegate_default_when_absent_or_not_understood(self):
        for text in (TIERED, "", "delegate: sometimes\nmodels:\n  order:\n  mode: tiered\n"):
            c = M.parse(text)
            self.assertEqual(c["order"], ["haiku", "sonnet", "opus", "fable", "mythos"], text)
            self.assertEqual(c["delegate"], "tier", text)
        self.assertEqual(M.read("/nonexistent/routing.yaml")["delegate"], "tier")
        self.assertEqual(M.parse("models:\n  order: [ , ]\n")["order"], list(M.DEFAULT_ORDER))

    def test_delegate_is_only_read_at_the_top_level(self):
        self.assertEqual(M.parse("models:\n  delegate: always\n")["delegate"], "tier")

    def test_the_shipped_routing_has_both(self):
        shipped = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime", "routing.yaml")
        c = M.read(shipped)
        self.assertEqual(c["order"], ["haiku", "sonnet", "opus", "fable", "mythos"])
        self.assertEqual((c["delegate"], c["mode"], c["lead_edits"]), ("tier", "tiered", 2))

    def test_tier_of_a_model_id(self):
        c = M.parse(TIERED)
        self.assertEqual(M.tier_of(c, "claude-sonnet-5-5"), 1)
        self.assertEqual(M.tier_of(c, "claude-fable-5-2"), 3)
        self.assertEqual(M.tier_of(c, "Claude-OPUS-4"), 2)
        self.assertEqual(M.tier_of(c, "haiku"), 0)
        for unknown in ("some-new-model-9", "inherit-ish", "", None):
            self.assertIsNone(M.tier_of(c, unknown), unknown)
        self.assertLess(M.tier_of(c, "claude-sonnet-5-5"), M.tier_of(c, "claude-fable-5-2"))

    def test_tier_follows_the_order_the_file_gives(self):
        c = M.parse("models:\n  order: [alpha, beta]\n")
        self.assertEqual((M.tier_of(c, "x-beta-1"), M.tier_of(c, "alpha"), M.tier_of(c, "claude-sonnet-5-5")), (1, 0, None))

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


PRICES = """
models:
  mode: tiered
prices:
  source: https://platform.claude.com/docs/en/about-claude/pricing
  as_of: "2026-12-11"
  claude-opus-5-5: {in: 4, out: 20, read: 0.20, write_5m: 5, write_1h: 8}
  claude-haiku-5-5: {in: 0.10, out: 0.50, read: 0.01, write_5m: 0.125, write_1h: 0.20, up_to: 100000}
  claude-broken: {in: 4, out: twenty, read: 0.2, write_5m: 5, write_1h: 8}
  claude-short: {in: 4, out: 20}
lead_edits: 2
"""


class Prices(unittest.TestCase):
    def test_the_price_table_is_read_with_its_source_and_date(self):
        p = M.parse(PRICES)["prices"]
        self.assertEqual(p["source"], "https://platform.claude.com/docs/en/about-claude/pricing")
        self.assertEqual(p["as_of"], "2026-12-11")
        self.assertEqual(p["models"]["claude-opus-5-5"],
                         {"in": 4.0, "out": 20.0, "read": 0.2, "write_5m": 5.0, "write_1h": 8.0})
        self.assertEqual(p["models"]["claude-haiku-5-5"]["up_to"], 100000)
        self.assertNotIn("claude-broken", p["models"])      # a price that is not a number is no price
        self.assertNotIn("claude-short", p["models"])       # nor is one with a column missing
        self.assertEqual(M.parse(PRICES)["lead_edits"], 2)  # the block does not swallow what follows
        self.assertEqual(M.parse("")["prices"], {"models": {}, "source": None, "as_of": None})

    def test_the_shipped_table_prices_every_model_the_floor_ledgers_name(self):
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime")
        p = M.read(os.path.join(here, "routing.yaml"))["prices"]
        self.assertTrue(p["source"].startswith("https://platform.claude.com/docs/en/about-claude/pricing"))
        self.assertTrue(p["as_of"])
        for model in ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "claude-haiku-5-5",
                      "claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-8"):
            self.assertIn(model, p["models"])


if __name__ == "__main__":
    unittest.main()
