#!/usr/bin/env python3
"""Unit tests for lab/floor/price.py. Run: python3 lab/floor/test_price.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import price as P  # noqa: E402

PRICES = {"claude-sonnet-5-5": {"in": 2, "out": 10, "read": 0.10, "write_5m": 2.50, "write_1h": 4},
          "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "read": 0.01, "write_5m": 0.125,
                               "write_1h": 0.20, "up_to": 100000}}


def reply(mid, model="claude-sonnet-5-5", inp=0, out=0, read=0, create=0, h1=0, side=False, **extra):
    usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read,
             "cache_creation_input_tokens": create,
             "cache_creation": {"ephemeral_1h_input_tokens": h1, "ephemeral_5m_input_tokens": create - h1}}
    usage.update(extra)
    return {"type": "assistant", "isSidechain": side,
            "message": {"id": mid, "model": model, "usage": usage}}


class TestPrice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, name, entries):
        p = os.path.join(self.tmp.name, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return p

    def test_a_response_is_priced_with_the_cache_and_1h_writes_apart(self):
        r = {"model": "claude-sonnet-5-5", "in": 1000, "out": 1000, "cache_read": 1_000_000,
             "cache_create": 1000, "cache_1h": 400, "dear": 0}
        usd, why = P.price_response(r, PRICES)
        self.assertIsNone(why)
        self.assertAlmostEqual(usd, (1000 * 2 + 1000 * 10 + 1e6 * 0.10 + 600 * 2.5 + 400 * 4) / 1e6)

    def test_a_model_with_no_row_is_not_priced_and_says_so(self):
        usd, why = P.price_response({"model": "claude-unknown-9", "in": 5, "out": 0, "cache_read": 0,
                                     "cache_create": 0, "cache_1h": 0, "dear": 0}, PRICES)
        self.assertIsNone(usd)
        self.assertIn("claude-unknown-9", why)

    def test_haiku_over_its_limit_and_fast_mode_are_not_priced(self):
        big = {"model": "claude-haiku-5-5", "in": 0, "out": 1, "cache_read": 150_000,
               "cache_create": 0, "cache_1h": 0, "dear": 0}
        self.assertIsNone(P.price_response(big, PRICES)[0])
        small = dict(big, cache_read=50_000)
        self.assertIsNotNone(P.price_response(small, PRICES)[0])
        self.assertIsNone(P.price_response(dict(small, dear=1), PRICES)[0])

    def test_responses_dedupe_by_id_and_match_the_ledger_summary(self):
        t = self.transcript("s.jsonl", [
            reply("a", inp=10, out=1), reply("a", inp=10, out=7, read=100, create=20, h1=20),
            reply("b", inp=5, read=200), reply("c", inp=99, side=True),
            reply("d", model="<synthetic>", inp=50)])
        rows = P.responses([t])
        self.assertEqual([(r["in"], r["out"], r["cache_read"], r["cache_create"], r["cache_1h"])
                          for r in rows], [(10, 7, 100, 20, 20), (5, 0, 200, 0, 0)])
        s = P.L.summarize(t)
        self.assertEqual(sum(P.tokens(r) for r in rows), s["total"])

    def test_a_run_splits_lead_and_units_and_counts_unpriced_apart(self):
        cfg = os.path.join(self.tmp.name, "cfg")
        root = os.path.join(self.tmp.name, "floor")
        lead = self.transcript("cfg/projects/p/s1.jsonl", [
            reply("a", inp=1000, read=9000, create=1000, h1=1000), reply("b", out=100, read=10000)])
        self.transcript("cfg/projects/p/s1/subagents/agent-x.jsonl", [
            reply("u1", inp=2000, out=10, side=True),
            reply("u2", model="claude-mystery", inp=500, side=True)])
        os.makedirs(os.path.join(root, "meta", "F9-arm"))
        with open(os.path.join(root, "meta", "F9-arm", "measure.json"), "w") as f:
            json.dump({"sessions": ["s1"], "total_tokens": 23610}, f)
        out = P.price_run("F9", "arm", PRICES, root=root, config=cfg)
        self.assertEqual(out["tokens"], 23610)
        self.assertTrue(out["matches_measure"])
        self.assertAlmostEqual(out["lead_usd"], (1000 * 2 + 9000 * .1 + 1000 * 4 + 100 * 10 + 10000 * .1) / 1e6)
        self.assertAlmostEqual(out["unit_usd"], (2000 * 2 + 10 * 10) / 1e6)
        self.assertIsNone(out["usd"])
        self.assertEqual(out["unpriced_tokens"], 500)
        self.assertEqual(out["unknown_models"], ["claude-mystery"])
        self.assertAlmostEqual(out["hit"], 19000 / (1000 + 9000 + 1000 + 10000 + 2000 + 500))
        self.assertEqual(lead, P.find_transcript("s1", cfg))
        self.assertIsNone(out["host_usd"])

    def test_a_run_kept_before_its_session_was_resumed_prices_only_its_own_responses(self):
        cfg = os.path.join(self.tmp.name, "cfg")
        root = os.path.join(self.tmp.name, "floor")
        self.transcript("cfg/projects/p/s1.jsonl", [
            reply("a", inp=100), reply("b", inp=200), reply("c", inp=4000)])
        self.transcript("cfg/projects/p/s1/subagents/agent-x.jsonl", [reply("u", inp=50, side=True)])
        os.makedirs(os.path.join(root, "meta", "F9-p1"))
        with open(os.path.join(root, "meta", "F9-p1", "measure.json"), "w") as f:
            json.dump({"sessions": ["s1"], "total_tokens": 300, "lead": {"responses": 2},
                       "unit_count": 0}, f)
        out = P.price_run("F9", "p1", PRICES, root=root, config=cfg)
        self.assertEqual((out["tokens"], out["matches_measure"], out["cut"]), (300, True, True))
        self.assertAlmostEqual(out["usd"], 300 * 2 / 1e6)

    def test_the_hosts_own_figure_is_the_last_total_of_each_session(self):
        meta = os.path.join(self.tmp.name, "meta")
        os.makedirs(meta)
        for i, (sid, usd) in enumerate([("s1", 0.30), ("s1", 0.70), ("s2", 0.25), ("s2", None)]):
            with open(os.path.join(meta, f"turn-{i + 1}.json"), "w") as f:
                json.dump({"session_id": sid, "total_cost_usd": usd}, f)
        self.assertAlmostEqual(P.host_usd(meta), 0.95)


if __name__ == "__main__":
    unittest.main()
