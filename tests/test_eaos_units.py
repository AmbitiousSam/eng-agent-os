#!/usr/bin/env python3
"""test_eaos_units.py: the brief a builder gets, the ask path, the handoff message, the model a
unit runs on, the lead's own edits, and the index line. Through the CLI, in a throwaway
repository, on a task whose gate is on."""
import json
import os
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_eaos_gate import EAOS, GateCase  # noqa: E402


ROUTING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "routing.yaml")


class UnitCase(GateCase):
    def setUp(self):
        super().setUp()
        self.env["EAOS_ROUTING"] = ROUTING   # the mechanism, not the shipped choice of models

    # GateCase has its own start(); this one replaces it for these tests and returns the task id.
    def start(self, *extra):
        rc, out, err = self.eaos("task", "new", "change the plan", "--brief", "--kind", "feature",
                                 "--paths", "src/plan.ts", "--criterion", "AC-1: the plan is 2", *extra)
        self.assertEqual(rc, 0, out + err)
        return re.search(r"^T-\d+$", out, re.M).group(0)

    def unit(self, task, *extra, kind="build"):
        return self.eaos("unit", "start", task, "--kind", kind, "--title", "set the plan to 2",
                         "--criterion", "AC-1", *extra)

    def state(self, task):
        with open(os.path.join(self.cwd, ".eaos", task, "state.json"), encoding="utf-8") as f:
            return json.load(f)


class Brief(UnitCase):
    def test_a_build_unit_needs_decided(self):
        t = self.start()
        rc, out, err = self.unit(t)
        self.assertEqual(rc, 2, out + err)
        self.assertIn("--decided", err)
        self.assertEqual(self.state(t).get("units") or {}, {})

    def test_decided_none_is_accepted_and_the_brief_is_printed(self):
        t = self.start()
        rc, out, err = self.unit(t, "--decided", "none", "--unknown", "whether 2 is a string")
        self.assertEqual(rc, 0, out + err)
        lines = out.splitlines()
        self.assertEqual(lines[0], "U-001")
        self.assertEqual(lines[1], f"EAOS UNIT BRIEF {t}/U-001 kind=build model=sonnet")
        self.assertIn("Item: set the plan to 2", out)
        self.assertIn("Criterion AC-1: the plan is 2", out)
        self.assertIn("Decided: nothing was settled before this unit", out)
        self.assertIn("  - whether 2 is a string", out)
        self.assertIn("Paths: src/plan.ts", out)
        self.assertIn(f"eaos unit handoff {t} U-001 --question", out)
        self.assertLessEqual(len(out) // 4, 1000)

    def test_decided_text_is_carried(self):
        t = self.start()
        rc, out, _ = self.unit(t, "--decided", "the plan is a number, not a string")
        self.assertEqual(rc, 0)
        self.assertIn("  - the plan is a number, not a string", out)

    def test_a_repeated_criterion_flag_keeps_every_criterion(self):
        # F1 `eaos9`: `--criterion AC-1 --criterion AC-2 --criterion AC-3` kept only the last,
        # and the builder's brief showed one criterion of three.
        t = self.start("--criterion", "AC-2: the plan shows on the page", "--criterion", "AC-3: tests pass")
        rc, out, err = self.unit(t, "--decided", "none", "--criterion", "AC-2", "--criterion", "AC-3,AC-1")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["units"]["U-001"]["serves"], ["AC-1", "AC-2", "AC-3"])
        for line in ("Criterion AC-1: the plan is 2", "Criterion AC-2: the plan shows on the page",
                     "Criterion AC-3: tests pass"):
            self.assertIn(line, out)

    def test_a_criterion_the_task_does_not_have_is_refused(self):
        t = self.start()
        rc, out, err = self.unit(t, "--decided", "none", "--criterion", "AC-1,AC-9")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("AC-9", err)
        self.assertEqual(self.state(t).get("units") or {}, {})

    def test_a_long_decided_line_is_carried_whole(self):
        # F1 `eaos9`: a long --decided line was cut with an ellipsis in the brief, silently. The
        # limit on the whole brief is what bounds it, and that refuses in words.
        long = "pagination resets move into the search and filter handlers; " * 8 + "the last word is zebra"
        t = self.start()
        rc, out, err = self.unit(t, "--decided", long, "--unknown", "u " * 200 + "and quagga")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("the last word is zebra", out)
        self.assertIn("and quagga", out)
        self.assertNotIn("…", out)

    def test_unit_start_claims_the_pen_and_brief_prints_again(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.assertEqual(self.state(t)["writer"]["unit"], "U-001")
        with open(os.path.join(self.cwd, ".eaos", "writer.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["unit"], "U-001")
        rc, out, _ = self.eaos("unit", "brief", t, "U-001")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith(f"EAOS UNIT BRIEF {t}/U-001"))

    def test_a_second_writing_unit_is_refused_while_the_pen_is_held(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, _ = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 1)
        self.assertIn("WRITER HELD", out)
        self.assertEqual(list(self.state(t)["units"]), ["U-001"])

    def test_edit_and_map_kinds_carry_their_model(self):
        t = self.start()
        rc, out, _ = self.unit(t, "--decided", "none", kind="edit")
        self.assertEqual(rc, 0)
        self.assertIn("kind=edit model=haiku", out)
        rc, out, _ = self.unit(t, kind="map")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state(t)["units"]["U-002"]["model"], "sonnet")

    def test_under_inherit_every_unit_is_inherit(self):
        path = os.path.join(self.tmp.name, "routing.yaml")
        with open(path, "w") as f:
            f.write("models:\n  mode: inherit\n")
        self.env["EAOS_ROUTING"] = path
        t = self.start()
        # under inherit a builder runs on the lead's own model: it would only add cost, so the
        # start is refused unless the lead says why (the tier rule; see WhoBuilds)
        rc, out, err = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 2, out + err)
        rc, out, _ = self.unit(t, "--decided", "none", "--anyway", "the item is large")
        self.assertEqual(rc, 0)
        self.assertIn("model=inherit", out)

    def test_a_rule_learned_in_the_start_call_is_in_the_brief(self):
        t = self.start("--learn", json.dumps({"form": "forbid", "scope": ["src/**"],
                                              "pattern": "eslint-disable", "why": "fix it, do not silence it"}))
        rid = next(r["id"] for r in self.rules()["rules"] if r.get("pattern") == "eslint-disable")
        rc, out, err = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 0, out + err)
        brief = out[out.index("The start call said of these paths:"):] if "The start call said" in out else ""
        self.assertIn(rid, brief, out)
        self.assertIn("fix it, do not silence it", brief, out)

    def test_a_task_closed_with_a_live_unit_leaves_no_pen_behind(self):
        t1 = self.start()
        self.assertEqual(self.unit(t1, "--decided", "none")[0], 0)
        rc, out, err = self.eaos("episode", "close", t1, "--abandon", "--reason", "x")
        self.assertEqual(rc, 0, out + err)
        t2 = self.start()
        rc, out, err = self.unit(t2, "--decided", "none")
        self.assertEqual(rc, 0, out + err)
        with open(os.path.join(self.cwd, ".eaos", "writer.json"), encoding="utf-8") as f:
            w = json.load(f)
        self.assertEqual((w["task"], w["unit"]), (t2, "U-001"))

    def test_a_task_without_the_gate_is_as_before(self):
        rc, out, _ = self.eaos("task", "new", "old shape")
        t = re.search(r"^T-\d+$", out, re.M).group(0)
        rc, out, err = self.eaos("unit", "start", t, "--title", "x")
        self.assertEqual((rc, out.strip()), (0, "U-001"), err)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))


class SpawnModel(UnitCase):
    def test_an_edit_unit_spawned_without_its_model_is_refused_and_costs_no_slot(self):
        t = self.start()
        self.unit(t, "--decided", "none", kind="edit")
        rc, out, _ = self.eaos("spawn", t, "--agent", "eaos-builder", "--unit", f"{t}/U-001", "--model", "")
        self.assertEqual(rc, 1)
        self.assertIn("MODEL MISMATCH", out)
        self.assertIn("model haiku", out)
        self.assertEqual(self.state(t)["spawns"]["count"], 0)

    def test_the_right_model_passes(self):
        t = self.start()
        self.unit(t, "--decided", "none", kind="edit")
        rc, out, _ = self.eaos("spawn", t, "--agent", "eaos-builder", "--unit", f"{t}/U-001", "--model", "haiku")
        self.assertEqual(rc, 0, out)

    def test_a_build_unit_needs_no_model_at_the_spawn(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, _ = self.eaos("spawn", t, "--agent", "eaos-builder", "--unit", f"{t}/U-001")
        self.assertEqual(rc, 0, out)

    def test_a_spawn_that_names_no_unit_is_not_checked(self):
        t = self.start()
        rc, out, _ = self.eaos("spawn", t, "--agent", "eaos-reader", "--model", "opus")
        self.assertEqual(rc, 0, out)

    def test_a_unit_of_another_task_is_not_checked(self):
        t = self.start()
        rc, out, _ = self.eaos("spawn", t, "--agent", "eaos-builder", "--unit", "T-999/U-001", "--model", "opus")
        self.assertEqual(rc, 0, out)


class AskPath(UnitCase):
    def ask(self, t, *qs):
        args = []
        for q in qs:
            args += ["--question", q]
        return self.eaos("unit", "handoff", t, "U-001", *args)

    def test_a_question_makes_the_unit_wait_and_keeps_the_pen(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, err = self.ask(t, "Is the plan a number or a string?", "Does 2 replace 1 everywhere?")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(out.splitlines()[0], "U-001 QUESTION")
        self.assertIn("Q1: Is the plan a number or a string?", out)
        self.assertIn("Q2: Does 2 replace 1 everywhere?", out)
        st = self.state(t)
        self.assertEqual(st["units"]["U-001"]["status"], "asked")
        self.assertEqual(st["writer"]["unit"], "U-001")
        self.assertTrue(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))

    def test_the_answer_becomes_a_decision_and_the_unit_goes_on(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "Is the plan a number or a string?")
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--text", "A number.", "--from", "person")
        self.assertEqual(rc, 0, out + err)
        st = self.state(t)
        u = st["units"]["U-001"]
        self.assertEqual(u["status"], "active")
        self.assertEqual(u["questions"][0]["answered"]["by"], "person")
        self.assertEqual(st["asks"], {"lead": 0, "person": 1})
        decisions = [e for e in st["board"]["entries"].values() if e["type"] == "decision"]
        self.assertEqual(len(decisions), 1)
        self.assertIn("A number.", decisions[0]["summary"])
        rc, out, _ = self.eaos("unit", "brief", t, "U-001")
        self.assertIn("Answered:", out)
        self.assertIn("  - A number.", out)

    def test_an_answer_to_a_unit_that_did_not_ask_is_refused(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, _ = self.eaos("unit", "answer", t, "U-001", "--text", "x")
        self.assertEqual(rc, 1)
        self.assertIn("did not ask", out)

    def test_an_answer_with_only_a_waiver_is_accepted(self):
        self.set_rules(rules=[{"id": "R-001", "form": "forbid", "scope": ["src/**"], "pattern": "debugger",
                               "why": "no debugger"}])
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "may I keep the debugger line?")
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--waive", "R-001=kept for the demo", "--from", "person")
        self.assertEqual(rc, 0, out + err)
        u = self.state(t)["units"]["U-001"]
        self.assertEqual((u["status"], u["waived"][0]["by"]), ("active", "person"))

    def test_a_third_question_is_refused(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        for q in ("first?", "second?"):
            self.assertEqual(self.ask(t, q)[0], 0)
            self.assertEqual(self.eaos("unit", "answer", t, "U-001", "--text", "yes")[0], 0)
        rc, out, _ = self.ask(t, "third?")
        self.assertEqual(rc, 1)
        self.assertIn("QUESTION REFUSED", out)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "active")

    def test_finish_refuses_and_every_view_says_the_unit_waits(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "Is the plan a number or a string?")
        self.eaos("verify", t, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        rc, out, _ = self.eaos("verify", t, "--require")
        self.assertEqual(rc, 1)
        self.assertIn("U-001 is ASKED", out)
        rc, out, _ = self.eaos("status", "--packet", t)
        self.assertIn("U-001 asked", out)
        self.assertIn("answer U-001", out)
        rc, out, _ = self.eaos("audit", t)
        self.assertEqual(rc, 0, out)
        self.assertIn("U-001 waits on an answer", out)
        rc, out, _ = self.eaos("status", t)
        self.assertIn("U-001 waits on an answer", out)
        rc, out, _ = self.eaos("finish", t, "--verdict", "AC-1=verified: ran the tests")
        self.assertNotEqual(rc, 0, out)
        self.assertIn("U-001 is ASKED", out)
        self.assertNotEqual(self.state(t)["status"], "closed")

    def test_a_unit_that_handed_off_ready_cannot_ask(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        rc, out, _ = self.ask(t, "too late?")
        self.assertEqual(rc, 1, out)
        self.assertIn("QUESTION REFUSED", out)
        u = self.state(t)["units"]["U-001"]
        self.assertEqual((u["status"], u["questions"]), ("ready", []))
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))

    def test_a_cancelled_unit_cannot_ask(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.eaos("unit", "cancel", t, "U-001", "--reason", "not needed")
        rc, out, _ = self.ask(t, "still there?")
        self.assertEqual(rc, 1, out)
        self.assertIn("QUESTION REFUSED", out)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "cancelled")

    def test_a_second_question_before_the_answer_is_refused(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.assertEqual(self.ask(t, "first?")[0], 0)
        rc, out, _ = self.ask(t, "second?")
        self.assertEqual(rc, 1, out)
        self.assertIn("QUESTION REFUSED", out)
        u = self.state(t)["units"]["U-001"]
        self.assertEqual((u["status"], len(u["questions"])), ("asked", 1))

    def test_cancelling_an_asked_unit_releases_the_pen(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "first?")
        self.assertEqual(self.eaos("unit", "cancel", t, "U-001", "--reason", "restart as build")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))

    def test_reconcile_does_not_wake_a_unit_that_asked(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, err = self.eaos("board", "post", t, "--type", "finding", "--summary", "plan is used elsewhere",
                                 "--scope", "src/plan.ts", "--invalidates", "U-001")
        self.assertEqual(rc, 0, out + err)
        eid = self.state(t)["units"]["U-001"]["stale_by"]
        self.assertEqual(self.ask(t, "does that change the plan?")[0], 0)
        rc, out, err = self.eaos("board", "reconcile", t, "U-001", "--entry", eid, "--disposition", "acted")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "asked")

    def test_a_unit_that_was_stale_when_it_asked_is_stale_after_the_answer(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.eaos("board", "post", t, "--type", "finding", "--summary", "plan is used elsewhere",
                  "--scope", "src/plan.ts", "--invalidates", "U-001")
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "stale")
        self.assertEqual(self.ask(t, "does that change the plan?")[0], 0)
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--text", "no")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "stale")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("STALE", out + err)

    def test_a_unit_invalidated_while_it_waits_is_stale_after_the_answer(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.assertEqual(self.ask(t, "does the plan stay a number?")[0], 0)
        self.eaos("board", "post", t, "--type", "finding", "--summary", "plan is used elsewhere",
                  "--scope", "src/plan.ts", "--invalidates", "U-001")
        u = self.state(t)["units"]["U-001"]
        self.assertEqual(u["status"], "asked")
        self.assertTrue(u["stale_by"])
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--text", "yes")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "stale")

    def test_an_answer_on_a_blocked_task_is_refused(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "first?")
        rc, out, _ = self.eaos("loopback", t, "--edge", "BUILD->VERIFY", "--class", "hard_blocker",
                               "--attempt", "1", "--issue", "no spawn slot")
        self.assertEqual(rc, 1, out)
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--text", "yes")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("BLOCKED", err)
        st = self.state(t)
        self.assertEqual(st["units"]["U-001"]["status"], "asked")
        self.assertEqual([e for e in st["board"]["entries"].values() if e["type"] == "decision"], [])

    def test_question_with_ready_is_a_usage_error(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, _, err = self.eaos("unit", "handoff", t, "U-001", "--ready", "--question", "x?")
        self.assertEqual(rc, 2)
        self.assertIn("exactly one", err)

    def test_an_answer_needs_text_or_a_waiver(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.ask(t, "first?")
        rc, out, err = self.eaos("unit", "answer", t, "U-001")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("--waive", err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "asked")


class WaiveThroughAnswer(UnitCase):
    """A rule the unit breaks on purpose: it asks, the lead waives the rule in the answer, and
    the waiver holds at that unit's handoff and at finish as `finish --waive` would."""
    RULE = {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"],
            "why": "the user view reads the plan", "waived": [{"at": "t", "task": "T-0", "reason": "x"}]}
    WHY = "the user view does not read this value"

    def refused_and_asked(self):
        self.set_rules(rules=[dict(self.RULE)])
        t = self.start()
        self.assertEqual(self.unit(t, "--decided", "none")[0], 0)
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, _ = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 1, out)
        self.assertIn("rule R-001 (together)", out)
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--question", "user.ts must not change: waive R-001?")[0], 0)
        return t

    def test_the_answered_waiver_lets_the_handoff_and_finish_through_and_is_recorded_once(self):
        t = self.refused_and_asked()
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--waive", f"R-001={self.WHY}")
        self.assertEqual(rc, 0, out + err)
        u = self.state(t)["units"]["U-001"]
        self.assertEqual(u["status"], "active")
        self.assertEqual([(w["rule"], w["reason"], w["by"]) for w in u["waived"]], [("R-001", self.WHY, "lead")])
        waivers = self.rules()["rules"][0]["waived"]
        self.assertEqual(len(waivers), 2)
        self.assertEqual((waivers[-1]["task"], waivers[-1]["reason"]), (t, self.WHY))
        decisions = [e["summary"] for e in self.state(t)["board"]["entries"].values() if e["type"] == "decision"]
        self.assertTrue(any(f"waived R-001: {self.WHY}" in s for s in decisions), decisions)
        rc, out, _ = self.eaos("unit", "brief", t, "U-001")
        self.assertIn(f"  - waived R-001: {self.WHY}", out[out.index("Answered:"):])
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("U-001 READY", out)
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: read src/plan.ts, the plan is 2")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("rule R-001 (together)", out)
        self.assertIn("FLAG: rule R-001 has been waived 2 times", out)     # as finish --waive reports it
        self.assertEqual(self.state(t)["status"], "closed")
        self.assertEqual(len(self.rules()["rules"][0]["waived"]), 2)        # once, not again at finish

    def test_a_waiver_answered_to_one_unit_holds_for_the_next_unit_of_the_task(self):
        t = self.refused_and_asked()
        self.assertEqual(self.eaos("unit", "answer", t, "U-001", "--waive", f"R-001={self.WHY}")[0], 0)
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        rc, out, err = self.unit(t, "--decided", "none", "--scope", "src/other.ts")
        self.assertEqual(rc, 0, out + err)
        self.write("src/other.ts", "export const other = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-002", "--ready")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("U-002 READY", out)
        self.assertEqual(len([w for w in self.rules()["rules"][0]["waived"] if w.get("task") == t]), 1)

    def test_a_waiver_of_no_rule_or_of_a_rule_no_waiver_lifts_is_refused_and_nothing_is_saved(self):
        t = self.refused_and_asked()
        data = self.rules()
        data["rules"].append({"id": "R-002", "form": "require", "scope": ["src/**"], "cmd": "true # R-002", "why": "w"})
        self.write("eaos.rules.json", json.dumps(data))
        before = self.raw_rules()
        for waive in ("R-404=it is not there", "R-002=not needed"):
            rc, out, err = self.eaos("unit", "answer", t, "U-001", "--text", "go on", "--waive", f"R-001={self.WHY}",
                                     "--waive", waive)
            self.assertEqual(rc, 1, out + err)
            self.assertIn("WAIVE REFUSED", out)
            self.assertEqual(self.raw_rules(), before)
            u = self.state(t)["units"]["U-001"]
            self.assertEqual((u["status"], u.get("waived"), u["answers"]), ("asked", None, []))
        self.assertIn("require rule", out)

    def test_a_malformed_waiver_is_a_usage_error(self):
        t = self.refused_and_asked()
        rc, out, err = self.eaos("unit", "answer", t, "U-001", "--waive", "R-001")
        self.assertEqual(rc, 2, out + err)
        self.assertIn('--waive needs R-nnn="why', err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "asked")

    def test_the_asked_hint_names_the_waiver(self):
        t = self.refused_and_asked()
        rc, out, _ = self.eaos("status", t)
        self.assertIn('[--waive R-nnn="why"]', next(ln for ln in out.splitlines() if "ASKED:" in ln))

    def test_handoff_waive_on_a_gated_task_is_a_usage_error_that_says_where_waiving_lives(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready", "--waive", "test", "--reason", "x")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("unit answer", err)
        self.assertIn("--question", err)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "active")
        self.assertEqual(self.state(t).get("checks") or [], [])


class BriefSize(UnitCase):
    def test_a_brief_over_the_aim_and_under_the_limit_starts_with_a_note(self):
        # F2 with a Fable lead: a brief of 1,179 tokens was refused at 1,000 and the second
        # `unit start` cost a whole lead response. Up to 1,500 it starts, and says so on stderr.
        t = self.start()
        long = ["settled point %d: " % i + "the plan value is kept as a number in every layer " * 6 for i in range(12)]
        rc, out, err = self.unit(t, *[a for d in long for a in ("--decided", d)])
        self.assertEqual(rc, 0, out + err)
        m = re.search(r"note: the brief is (\d+) tokens \(your --decided and --unknown lines: (\d+)\); aim under 1000", err)
        self.assertTrue(m, err)
        self.assertGreater(int(m.group(1)), 1000)
        self.assertLessEqual(int(m.group(1)), 1500)
        self.assertNotIn("note:", out)                 # the brief the builder is given does not carry it
        self.assertEqual(list(self.state(t)["units"]), ["U-001"])

    def test_a_brief_under_the_aim_says_nothing(self):
        t = self.start()
        rc, out, err = self.unit(t, "--decided", "use a number")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("note:", err)

    def test_a_brief_over_the_limit_is_refused_when_the_leads_lines_can_bring_it_under(self):
        t = self.start()
        long = ["settled point %d: " % i + "the plan value is kept as a number in every layer " * 9 for i in range(12)]
        args = [a for d in long for a in ("--decided", d)]
        rc, out, err = self.unit(t, *args)
        self.assertEqual(rc, 2, out + err)
        m = re.search(r"brief is (\d+) tokens.*limit of 1500.*take (\d+)", err, re.S)
        self.assertTrue(m, err)
        self.assertGreater(int(m.group(1)), 1500)
        self.assertGreater(int(m.group(2)), 0)
        self.assertIn("name the file", err)
        self.assertEqual(self.state(t).get("units") or {}, {})
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))
        rc, out, err = self.unit(t, *[a for i in range(12) for a in ("--decided", f"settled point {i}")])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(list(self.state(t)["units"]), ["U-001"])

    def test_a_brief_the_leads_lines_cannot_bring_under_the_limit_starts(self):
        crit = [a for i in range(2, 16) for a in ("--criterion", f"AC-{i}: " + "the plan value holds here " * 12)]
        t = self.start(*crit)
        rc, out, err = self.eaos("unit", "start", t, "--kind", "build", "--title", "set the plan",
                                 "--decided", "use a number")      # serves no one criterion: all 15 are in the brief
        self.assertEqual(rc, 0, out + err)
        self.assertIn("  - use a number", out)


class Handoff(UnitCase):
    def test_a_long_assumed_line_reaches_the_lead_whole(self):
        # F1 `eaos10`: an --assumed line was cut at 300 characters; the lead said "the truncated
        # Assumed line" and spent three responses reading the unit's diff to learn the rest.
        t = self.start()
        self.unit(t, "--decided", "none")
        long = "the reset moved into the change handler; " * 9 + "the last word is okapi"
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready", "--assumed", long,
                                 "--not-done", "n " * 200 + "and tapir")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("the last word is okapi", out)
        self.assertIn("and tapir", out)
        self.assertNotIn("…", out)

    def test_ready_runs_the_checks_and_prints_the_message(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready",
                                 "--assumed", "2 is a number", "--not-done", "the docs still say 1")
        self.assertEqual(rc, 0, out + err)
        lines = out.splitlines()
        at = lines.index("U-001 READY")
        self.assertTrue(lines[at + 1].startswith("Changed: "))
        self.assertIn("src/plan.ts", lines[at + 1])
        self.assertTrue(lines[at + 2].startswith("Checks: "))
        self.assertIn("passed", lines[at + 2])
        self.assertEqual(lines[at + 3], "Assumed: 2 is a number")
        self.assertEqual(lines[at + 4], "Not done: the docs still say 1")
        # the sixth line is the lead's next command: `finish`, before it proves anything
        self.assertEqual(lines[at + 5], f"next: eaos finish {t}   (run nothing first: it runs the checks and says "
                                        f"who proves each criterion)")
        self.assertEqual(lines[at + 6], "Return the lines above unchanged, and nothing else.")
        st = self.state(t)
        self.assertEqual(st["units"]["U-001"]["status"], "ready")
        self.assertEqual(st["units"]["U-001"]["handoff"]["assumed"], ["2 is a number"])
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))

    def test_the_ready_message_asks_for_no_verdict(self):
        # F2 with a Fable lead: READY printed the verdict flags, the lead spent five responses
        # proving the criteria, and `finish` then threw its verdicts away because a checker ran.
        t = self.start("--criterion", "AC-2: the plan shows on the page")
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        mine = [ln for ln in out.splitlines() if ln.startswith("next:")]
        self.assertEqual(mine, [f"next: eaos finish {t}   (run nothing first: it runs the checks and says who proves "
                                f"each criterion)"])
        self.assertNotIn("--verdict", out)

    def test_finish_with_no_checker_and_no_verdict_says_the_proof_is_the_leads(self):
        t = self.start("--criterion", "AC-2: the plan shows on the page")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("finish", t)
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("CHECKER REQUIRED", out)
        line = next(ln for ln in out.splitlines() if ln.startswith("VERDICTS NEEDED"))
        self.assertIn("No checker runs on this change, so the proof is yours", line)
        self.assertIn(f'eaos finish {t} --verdict "AC-1=verified: <what ran, what happened>" '
                      f'--verdict "AC-2=verified: <what ran, what happened>"', line)
        self.assertIn("Nothing was reported or closed.", out)
        self.assertNotEqual(self.state(t)["status"], "closed")
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: read src/plan.ts, the plan is 2",
                                 "--verdict", "AC-2=verified: rendered the page, it shows 2")
        self.assertIn(rc, (0, 3), out + err)
        self.assertEqual(self.state(t)["status"], "closed")

    def test_finish_where_a_checker_runs_asks_the_lead_for_no_verdict(self):
        self.file_test_check_as_other()     # size alone needs the checker only where no test check passes
        t = self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.eaos("finish", t)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertNotIn("VERDICTS NEEDED", out)

    def test_a_builder_built_change_with_scenarios_goes_to_the_checker(self):
        # the lead wrote the scenarios for its own work and grades them (see the gate tests);
        # where a builder built it they are a holdout, and only a checker grades them
        t = self.start("--scenario", "t | g | w | th")
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        rc, out, err = self.eaos("finish", t)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertIn("1 scenario(s) need a checker's verdict", out)
        self.assertIn(f"scenarios: {EAOS} scenario list {t} --for checker", out)

    def test_a_unit_that_never_reached_ready_does_not_make_it_a_builders_change(self):
        t = self.start("--scenario", "t | g | w | th")
        self.unit(t, "--decided", "none")
        self.assertEqual(self.eaos("unit", "cancel", t, "U-001", "--reason", "the lead builds it")[0], 0)
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("finish", t)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("VERDICTS NEEDED", out)
        self.assertIn("S-001", out)

    def test_finish_names_each_criterion_still_without_a_verdict_and_the_flag_for_it(self):
        t = self.start("--criterion", "AC-2: the plan shows on the page")
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: read src/plan.ts, the plan is 2")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("VERDICTS NEEDED", out)
        self.assertIn("AC-2", out)
        self.assertIn(f'eaos finish {t} --verdict "AC-2=verified: <what ran, what happened>"', out)
        self.assertNotIn('"AC-1=verified: <', out)       # the one it has is not asked for again
        self.assertEqual(self.state(t)["criteria"]["AC-1"]["verdict"], "verified")     # and it was kept

    def test_finish_with_no_criteria_recorded_says_how_to_give_one(self):
        t = self.start()
        rc, out, err = self.eaos("verify", t, "--require")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("zero criteria recorded: give AC-1 a verdict", out)
        self.assertIn(f'eaos finish {t} --verdict "AC-1=verified: <what ran, what happened>"', out)

    def test_a_board_risk_without_a_verdict_is_named_with_the_command_for_it(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        rc, out, err = self.eaos("board", "post", t, "--type", "risk", "--severity", "high",
                                 "--summary", "the plan may be read as a string elsewhere")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: read src/plan.ts, the plan is 2")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("high RISK(s) without a verdict: R-B-001", out)
        self.assertIn(f'eaos verify {t} --criterion R-B-001 --verdict verified|failed --evidence "<what ran, what happened>"', out)

    def test_finish_does_not_run_a_check_again_on_the_same_tree(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.assertEqual(self.eaos("unit", "handoff", t, "U-001", "--ready")[0], 0)
        before = len(self.state(t)["checks"])
        self.assertGreater(before, 0)
        self.eaos("finish", t, "--verdict", "AC-1=verified: read src/plan.ts, the plan is 2")
        self.assertEqual(len(self.state(t)["checks"]), before)

    def test_ready_is_refused_for_a_broken_learned_rule(self):
        t = self.start("--learn", json.dumps({"form": "forbid", "scope": ["src/**"],
                                              "pattern": "eslint-disable", "why": "fix it, do not silence it"}))
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "// eslint-disable-next-line\nexport const plan = 2\n")
        rc, out, _ = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 1)
        self.assertIn("HANDOFF REFUSED", out)
        self.assertIn("(forbid)", out)
        self.assertEqual(self.state(t)["units"]["U-001"]["status"], "active")

    def test_a_handoff_the_gate_refused_is_in_the_report(self):
        t = self.start("--learn", json.dumps({"form": "forbid", "scope": ["src/**"],
                                              "pattern": "eslint-disable", "why": "fix it, do not silence it"}))
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "// eslint-disable-next-line\nexport const plan = 2\n")
        rc, out, _ = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 1, out)
        self.assertIn("rule R-001 (forbid)", out)
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        self.finish_closes(t)
        self.assertTrue(self.state(t)["caught"])
        with open(os.path.join(self.cwd, ".eaos", t, "artifacts", "final-report.md")) as f:
            line = next(ln for ln in f.read().splitlines() if "Caught before you saw it" in ln)
        self.assertIn("the gate refused: rule R-001 (forbid)", line)

    def test_a_blocked_handoff_says_its_reason_on_a_unit_line(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--blocked", "--reason", "the API key is missing")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("U-001 BLOCKED: the API key is missing", out.splitlines())

    def test_ready_is_refused_for_a_check_the_task_broke(self):
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "test ! -f src/broken"}}))
        self.commit("a test that fails when src/broken exists")
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        self.write("src/broken", "x")
        rc, out, _ = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 1)
        self.assertIn("HANDOFF REFUSED", out)
        self.assertIn("failed", out)

    def finish_closes(self, t):
        verdict = "AC-1=verified: read src/plan.ts, the plan is 2"
        rc, out, err = self.eaos("finish", t, "--verdict", verdict)
        if "CHECKER REQUIRED" in out:
            self.answer_checker(t)
            rc, out, err = self.eaos("finish", t)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["status"], "closed", out)

    def test_a_repository_with_no_test_check_hands_off_and_finishes(self):
        self.write("package.json", json.dumps({"scripts": {"lint": "true"}}))
        self.commit("lint only")
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("U-001 READY", out)
        self.finish_closes(t)

    def test_a_check_failing_as_before_the_task_does_not_block_the_handoff(self):
        self.set_rules(checks=[{"name": "lint", "category": "lint", "cmd": "true"},
                               {"name": "test", "category": "test", "cmd": "echo 'legacy.spec: 1 failing'; exit 1"}])
        self.commit("a test that already fails")
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.eaos("unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        checks = next(ln for ln in out.splitlines() if ln.startswith("Checks: "))
        self.assertIn("test fails as it did before the task", checks)
        self.assertIn("lint passed", checks)

    def test_a_bad_mix_of_flags_runs_no_check(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, _, err = self.eaos("unit", "handoff", t, "U-001", "--ready", "--blocked", "--reason", "x")
        self.assertEqual(rc, 2, err)
        self.assertIn("exactly one", err)
        self.assertEqual(self.state(t).get("checks") or [], [])

    def test_outside_git_the_message_does_not_say_nothing_changed(self):
        plain = os.path.join(self.tmp.name, "plain")
        os.makedirs(os.path.join(plain, "src"))
        with open(os.path.join(plain, "src", "plan.ts"), "w") as f:
            f.write("export const plan = 1\n")
        self.eaos_in(plain, "init")
        rc, out, err = self.eaos_in(plain, "task", "new", "t", "--brief", "--paths", "src/plan.ts",
                                    "--criterion", "AC-1: ok")
        self.assertIn("not a git repository", out)
        t = re.search(r"^T-\d+$", out, re.M).group(0)
        self.assertEqual(self.eaos_in(plain, "unit", "start", t, "--kind", "build", "--title", "x",
                                      "--decided", "none")[0], 0)
        with open(os.path.join(plain, "src", "plan.ts"), "w") as f:
            f.write("export const plan = 2\n")
        rc, out, err = self.eaos_in(plain, "unit", "handoff", t, "U-001", "--ready")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Changed: not read", out.splitlines())


class LeadEdits(UnitCase):
    def edit(self, key=None, sid="s1", path="src/plan.ts"):
        args = ["lead-edit", "--session", sid, "--file", os.path.join(self.cwd, path)]
        return self.eaos(*(args + (["--idempotency-key", key] if key else [])))

    def test_two_files_are_allowed_and_a_third_is_refused(self):
        # the limit counts files, not edit calls: three files here, so the third is the refused one
        t = self.start("--session", "s1")
        self.assertEqual(self.edit("k1")[0], 0)
        self.write("src/plan.ts", "export const plan = 2\n")   # the edit lands
        self.assertEqual(self.edit("k2", path="src/user.ts")[0], 0)
        self.write("src/user.ts", "export const user = 3\n")
        rc, out, _ = self.edit("k3", path="src/other.ts")
        self.assertEqual(rc, 1)
        self.assertIn("LEAD EDITS", out)
        self.assertIn("2 file(s)", out)
        self.assertIn("unit start", out)
        st = self.state(t)
        self.assertEqual(len(st["lead_edits"]), 2)
        self.assertEqual(st["lead_edits_refused"], 1)

    def test_more_edits_to_one_file_are_free_and_count_as_one(self):
        # a real run: three edits to one file were cut after the second and left it half-changed
        t = self.start("--session", "s1")
        for n, k in enumerate(("k1", "k2", "k3", "k4")):
            self.assertEqual(self.edit(k)[0], 0, k)
            self.write("src/plan.ts", f"export const plan = {n + 2}\n")
        st = self.state(t)
        self.assertEqual(len(st["lead_edits"]), 4)
        self.assertEqual({e["file"] for e in st["lead_edits"]}, {"src/plan.ts"})
        self.assertEqual(st.get("lead_edits_refused", 0), 0)

    def test_a_third_file_is_refused_after_two_files_were_edited_several_times(self):
        t = self.start("--session", "s1")
        for n, (k, path) in enumerate((("k1", "src/plan.ts"), ("k2", "src/user.ts"), ("k3", "src/plan.ts"),
                                       ("k4", "src/user.ts"))):
            self.assertEqual(self.edit(k, path=path)[0], 0, k)
            self.write(path, f"export const v = {n}\n")
        rc, out, _ = self.edit("k5", path="src/other.ts")
        self.assertEqual(rc, 1, out)
        self.assertIn("LEAD EDITS", out)
        self.assertIn("2 file(s)", out)
        self.assertEqual(self.state(t)["lead_edits_refused"], 1)
        self.assertEqual(self.edit("k6", path="src/plan.ts")[0], 0)      # a file already counted still goes through

    def test_an_edit_that_never_changed_the_file_is_not_counted(self):
        t = self.start("--session", "s1")
        for k in ("k1", "k2", "k3"):
            self.assertEqual(self.edit(k)[0], 0, k)
        self.assertEqual(len(self.state(t)["lead_edits"]), 1)

    def test_a_file_that_did_not_exist_and_then_does_counts(self):
        self.start("--session", "s1")
        self.assertEqual(self.edit("k1", path="src/new1.ts")[0], 0)
        self.write("src/new1.ts", "x\n")
        self.assertEqual(self.edit("k2", path="src/new2.ts")[0], 0)
        self.write("src/new2.ts", "y\n")
        self.assertEqual(self.edit("k3", path="src/new3.ts")[0], 1)

    def test_on_a_goal_the_item_in_progress_is_counted(self):
        rc, out, err = self.eaos("task", "new", "a goal", "--kind", "goal", "--session", "s1")
        self.assertEqual(rc, 0, out + err)
        g = out.strip().splitlines()[-1]
        intent = os.path.join(self.tmp.name, "intent.md")
        with open(intent, "w") as f:
            f.write("# Intent\n## Requirements\n- R-1 the plan is 2.\n## Acceptance\n- A-1 it is.\n")
        self.assertEqual(self.eaos("goal", "intent", g, "--file", intent)[0], 0)
        self.assertEqual(self.eaos("goal", "lock", g)[0], 0)
        item = self.eaos("goal", "item", g, "--title", "the plan", "--serves", "R-1")[1].strip().splitlines()[-1]
        self.assertEqual(self.eaos("rules", item, "--paths", "src/plan.ts")[0], 0)       # the item's gate
        self.assertEqual(self.eaos("unit", "start", item, "--kind", "read", "--title", "look")[0], 0)  # in progress
        for n, (k, path) in enumerate((("k1", "src/plan.ts"), ("k2", "src/user.ts"))):    # files, not calls
            self.assertEqual(self.edit(k, path=path)[0], 0, k)
            self.write(path, f"export const plan = {n + 2}\n")
        rc, out, _ = self.edit("k3", path="src/other.ts")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"LEAD EDITS: {item}", out)
        self.assertEqual(len(self.state(item)["lead_edits"]), 2)
        self.assertFalse(self.state(g).get("lead_edits"))

    def test_on_a_goal_the_item_just_started_is_counted(self):
        rc, out, err = self.eaos("task", "new", "a goal", "--kind", "goal", "--session", "s1")
        self.assertEqual(rc, 0, out + err)
        g = out.strip().splitlines()[-1]
        intent = os.path.join(self.tmp.name, "intent.md")
        with open(intent, "w") as f:
            f.write("# Intent\n## Requirements\n- R-1 the plan is 2.\n## Acceptance\n- A-1 it is.\n")
        self.assertEqual(self.eaos("goal", "intent", g, "--file", intent)[0], 0)
        self.assertEqual(self.eaos("goal", "lock", g)[0], 0)
        item = self.eaos("goal", "item", g, "--title", "the plan", "--serves", "R-1")[1].strip().splitlines()[-1]
        self.assertEqual(self.eaos("rules", item, "--paths", "src/plan.ts")[0], 0)       # the item's start call only
        for n, (k, path) in enumerate((("k1", "src/plan.ts"), ("k2", "src/user.ts"))):    # files, not calls
            self.assertEqual(self.edit(k, path=path)[0], 0, k)
            self.write(path, f"export const plan = {n + 2}\n")
        rc, out, _ = self.edit("k3", path="src/other.ts")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"LEAD EDITS: {item}", out)
        self.assertEqual(len(self.state(item)["lead_edits"]), 2)
        self.assertFalse(self.state(g).get("lead_edits"))

    def test_the_same_call_seen_twice_counts_once(self):
        t = self.start("--session", "s1")
        self.edit("k1")
        self.edit("k1")
        self.assertEqual(len(self.state(t)["lead_edits"]), 1)

    def test_while_a_unit_holds_the_pen_nothing_is_counted(self):
        t = self.start("--session", "s1")
        self.unit(t, "--decided", "none")
        for k in ("k1", "k2", "k3"):
            self.assertEqual(self.edit(k)[0], 0)
        self.assertEqual(self.state(t).get("lead_edits") or [], [])

    def test_eaos_own_files_and_files_outside_are_not_counted(self):
        t = self.start("--session", "s1")
        self.assertEqual(self.edit("k1", path=".eaos/notes.md")[0], 0)
        self.assertEqual(self.eaos("lead-edit", "--session", "s1", "--file", "/tmp/elsewhere.txt")[0], 0)
        self.assertEqual(self.state(t).get("lead_edits") or [], [])

    def test_a_session_with_no_task_and_a_task_without_the_gate_are_left_alone(self):
        self.assertEqual(self.edit("k1", sid="nobody")[0], 0)
        self.eaos("task", "new", "old shape", "--session", "s2")
        for k in ("a", "b", "c"):
            self.assertEqual(self.edit(k, sid="s2")[0], 0)

    def test_no_limit_in_routing_means_no_limit(self):
        path = os.path.join(self.tmp.name, "routing.yaml")
        with open(path, "w") as f:
            f.write("models:\n  mode: tiered\n")
        self.env["EAOS_ROUTING"] = path
        self.start("--session", "s1")
        for k in ("a", "b", "c", "d"):
            self.assertEqual(self.edit(k)[0], 0)


class WhoBuilds(UnitCase):
    """Delegation by tier: a builder only when the lead's model is dearer than the builder's."""

    SONNET, FABLE = "claude-sonnet-5-5", "claude-fable-5-2"
    FILES = ("src/plan.ts", "src/user.ts", "src/other.ts", "src/lonely.ts")

    def chat(self, model, name="chat.jsonl"):
        """A transcript whose last assistant line of the main chain is on `model`: an earlier
        main-chain line on another model and a later sub-agent line must not count."""
        path = os.path.join(self.tmp.name, name)
        rows = [{"type": "user", "promptId": "p0", "message": {"role": "user", "content": "change the plan to two"}},
                {"type": "assistant", "message": {"model": "claude-opus-5-5", "content": []}},
                {"type": "assistant", "isSidechain": False, "message": {"model": model, "content": []}},
                {"type": "assistant", "isSidechain": True, "message": {"model": "claude-haiku-5-0", "content": []}}]
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        return path

    def lead_on(self, task, model):
        rc, out, err = self.eaos("ask", "record", task, "--transcript", self.chat(model), "--session", "s-1")
        self.assertEqual(rc, 0, out + err)

    def routing(self, delegate):
        with open(ROUTING, encoding="utf-8") as f:
            text = f.read()
        path = os.path.join(self.tmp.name, f"routing-{delegate}.yaml")
        with open(path, "w") as f:
            f.write(text.replace("delegate: tier", f"delegate: {delegate}"))
        self.env["EAOS_ROUTING"] = path

    def edit(self, key, path):
        return self.eaos("lead-edit", "--session", "s1", "--file", os.path.join(self.cwd, path), "--idempotency-key", key)

    def edits(self, n):
        """n edits to n different files that all land -> the exit code of the last."""
        rc = None
        for i, path in enumerate(self.FILES[:n]):
            rc = self.edit(f"k{i}", path)[0]
            self.write(path, f"export const v = {i}\n")
        return rc

    def test_the_model_of_the_last_main_chain_line_is_kept(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        self.assertEqual(self.state(t)["ask"]["lead_model"], self.SONNET)
        self.lead_on(t, self.FABLE)            # refreshed on a later call
        self.assertEqual(self.state(t)["ask"]["lead_model"], self.FABLE)

    def test_a_transcript_that_cannot_be_read_never_fails_the_call(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        rc, out, err = self.eaos("ask", "record", t, "--transcript", os.path.join(self.tmp.name, "gone.jsonl"))
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["ask"]["lead_model"], self.SONNET)      # what was known stays

    def test_a_lead_on_the_builders_model_is_never_refused_and_a_builder_start_is(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        self.assertEqual(self.edits(4), 0)                      # four files, limit 2: nothing is counted
        st = self.state(t)
        self.assertEqual(st.get("lead_edits") or [], [])
        self.assertEqual(st.get("lead_edits_refused", 0), 0)
        rc, out, err = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("you build this one", err)
        self.assertIn(self.SONNET, err)                         # who builds, and why
        self.assertIn("--anyway", err)
        self.assertEqual(self.state(t).get("units") or {}, {})  # nothing was saved
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))
        rc, out, err = self.unit(t, "--decided", "none", "--anyway", "too big")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state(t)["units"]["U-001"]["anyway"], "too big")

    def test_a_reader_or_map_unit_is_never_refused(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        for kind in ("read", "map", "check"):
            rc, out, err = self.unit(t, kind=kind)
            self.assertEqual(rc, 0, f"{kind}: {out}{err}")

    def test_an_empty_anyway_is_not_a_reason(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        rc, out, err = self.unit(t, "--decided", "none", "--anyway", "  ")
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(self.state(t).get("units") or {}, {})

    def test_a_dearer_lead_is_held_to_the_limit_and_may_start_a_builder(self):
        t = self.start("--session", "s1")
        self.lead_on(t, self.FABLE)
        self.assertEqual(self.edits(2), 0)
        rc, out, _ = self.edit("k9", self.FILES[2])
        self.assertEqual(rc, 1, out)
        self.assertIn("LEAD EDITS", out)
        rc, out, err = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("anyway", self.state(t)["units"]["U-001"])

    def test_with_no_transcript_it_is_as_before(self):
        t = self.start("--session", "s1")
        self.assertEqual(self.edits(2), 0)
        self.assertEqual(self.edit("k9", self.FILES[2])[0], 1)
        rc, out, err = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 0, out + err)

    def test_a_model_the_host_wrote_after_the_ask_was_kept_is_read_when_it_is_needed(self):
        # the ask is recorded right after `task new`; a host that had written no line of its own
        # by then must not leave the lead unknown for the rest of the task
        t = self.start("--session", "s1")
        path = self.chat(self.SONNET)
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(ln) for ln in f if ln.strip()]
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(r) for r in rows if r.get("type") != "assistant") + "\n")
        rc, out, err = self.eaos("ask", "record", t, "--transcript", path, "--session", "s-1")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("lead_model", self.state(t)["ask"])
        self.assertIn("builds: not known", self.eaos("status", t)[1])
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        self.assertIn("builds: lead", self.eaos("status", t)[1])
        self.assertEqual(self.edits(4), 0)

    def test_a_lead_model_that_is_not_in_the_order_is_as_before(self):
        t = self.start("--session", "s1")
        self.lead_on(t, "some-new-model-9")
        self.assertEqual(self.edits(2), 0)
        self.assertEqual(self.edit("k9", self.FILES[2])[0], 1)
        self.assertEqual(self.unit(t, "--decided", "none")[0], 0)

    def test_delegate_always_holds_a_lead_on_the_builders_model_to_the_limit(self):
        self.routing("always")
        t = self.start("--session", "s1")
        self.lead_on(t, self.SONNET)
        self.assertEqual(self.edits(2), 0)
        self.assertEqual(self.edit("k9", self.FILES[2])[0], 1)
        self.assertEqual(self.unit(t, "--decided", "none")[0], 0)

    def test_delegate_never_lets_even_a_dearer_lead_build(self):
        self.routing("never")
        t = self.start("--session", "s1")
        self.lead_on(t, self.FABLE)
        self.assertEqual(self.edits(4), 0)
        self.assertEqual(self.unit(t, "--decided", "none")[0], 2)
        self.assertEqual(self.unit(t, "--decided", "none", "--anyway", "isolation")[0], 0)

    def test_a_goal_item_is_always_handed_over(self):
        rc, out, err = self.eaos("task", "new", "a goal", "--kind", "goal", "--session", "s1")
        g = out.strip().splitlines()[-1]
        intent = os.path.join(self.tmp.name, "intent.md")
        with open(intent, "w") as f:
            f.write("# Intent\n## Requirements\n- R-1 the plan is 2.\n## Acceptance\n- A-1 it is.\n")
        self.assertEqual(self.eaos("goal", "intent", g, "--file", intent)[0], 0)
        self.assertEqual(self.eaos("goal", "lock", g)[0], 0)
        item = self.eaos("goal", "item", g, "--title", "the plan", "--serves", "R-1")[1].strip().splitlines()[-1]
        self.assertEqual(self.eaos("rules", item, "--paths", "src/plan.ts")[0], 0)
        self.lead_on(item, self.SONNET)
        self.assertEqual(self.eaos("unit", "start", item, "--kind", "build", "--title", "x", "--decided", "none")[0], 0)
        self.assertIn("builds: builder (goal work is handed over", self.eaos("status", item)[1])

    def test_the_start_call_says_who_builds_from_routing_alone(self):
        def start_line():
            rc, out, err = self.eaos("task", "new", "t", "--brief", "--paths", "src/plan.ts", "--criterion", "AC-1: x",
                                     "--allow-duplicate", "--reason", "again, under another routing")
            self.assertEqual(rc, 0, out + err)
            return [ln for ln in out.splitlines() if ln.startswith("who builds:")]
        thin = "find which files change and do not read them through: the builder reads the code."
        self.assertEqual(start_line(), ["who builds: you, if you run on sonnet or a cheaper model. A builder, if you run "
                                        "on a dearer one (unit start): then " + thin])
        self.routing("always")
        self.assertEqual(start_line(), ["who builds: a builder (unit start); you may edit 2 files yourself. Before it, "
                                        + thin])
        self.routing("never")
        self.assertEqual(start_line(), ["who builds: you."])

    def test_the_start_call_says_you_build_when_the_builder_inherits(self):
        path = os.path.join(self.tmp.name, "routing.yaml")
        with open(path, "w") as f:
            f.write("models:\n  mode: inherit\n")
        self.env["EAOS_ROUTING"] = path
        rc, out, err = self.eaos("task", "new", "t", "--brief", "--paths", "src/plan.ts", "--criterion", "AC-1: x")
        self.assertIn("who builds: you.", out.splitlines())

    def test_status_and_the_packet_say_who_builds(self):
        t = self.start("--session", "s1")
        self.assertIn("builds: not known (the model you run on is not known yet", self.eaos("status", t)[1])
        self.lead_on(t, self.SONNET)
        out = self.eaos("status", t)[1]
        self.assertIn("builds: lead (you run on claude-sonnet-5-5, which is not dearer than the builder's sonnet", out)
        self.assertIn("builds: lead (", self.eaos("status", "--packet", t)[1])
        self.lead_on(t, self.FABLE)
        self.assertIn("builds: builder (you run on claude-fable-5-2, which is dearer than the builder's sonnet",
                      self.eaos("status", t)[1])

    def test_init_says_who_builds_before_anything_is_read(self):
        rc, out, err = self.eaos("init")
        self.assertEqual(rc, 0, out + err)
        mine = [ln for ln in out.splitlines() if ln.startswith("who builds:")]
        self.assertEqual(len(mine), 1, out)
        self.assertIn("do not read them through", mine[0])
        self.routing("never")
        self.assertIn("who builds: you.", self.eaos("init")[1].splitlines())

    def test_a_task_without_the_gate_says_nothing_of_who_builds(self):
        rc, out, _ = self.eaos("task", "new", "old shape")
        t = re.search(r"^T-\d+$", out, re.M).group(0)
        self.assertNotIn("builds:", self.eaos("status", t)[1])


class CheckerBrief(UnitCase):
    """What the checker is told at `finish`: the checks already run on this tree, and the exact
    commands it needs, with the task id filled in."""
    test_check_covers_size = False  # a big change must still reach the checker here: size alone no longer does if a test passed


    def first_round(self):
        t = self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: ran it")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        return t, out

    def test_the_checker_is_told_which_checks_already_ran_on_this_tree(self):
        t, out = self.first_round()
        lines = out.splitlines()
        at = [i for i, ln in enumerate(lines) if "already run against this exact tree" in ln]
        self.assertEqual(len(at), 1, out)
        self.assertEqual(lines[at[0]], "  already run against this exact tree, do not run again: read a check's "
                                       "log instead. Spend your effort on behaviour.")
        # each check on its own line: its id, its recorded result, and its log
        for name, ln in zip(("lint", "test"), lines[at[0] + 1:at[0] + 3]):
            m = re.match(rf"^    {name} (\d{{4}}): passed \(exit 0\), log (\S+)$", ln)
            self.assertTrue(m, ln)
            self.assertRegex(m.group(2), rf"{t}/checks/{m.group(1)}-[a-z]+\.log$", ln)
            self.assertTrue(os.path.isfile(os.path.join(self.cwd, m.group(2))), ln)

    def test_a_criterion_that_cites_a_check_is_named_beside_it(self):
        t = self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        cmd = next(c["cmd"] for c in self.rules()["checks"] if c["name"] == "lint")
        rc, out, err = self.eaos("check", t, "--category", "lint", "--cmd", cmd)
        self.assertEqual(rc, 0, out + err)
        seq = re.search(r"checks/(\d{4})-lint\.log", out).group(1)
        rc, o, e = self.eaos("verify", t, "--criterion", "AC-1", "--verdict", "verified",
                             "--evidence", "lint clean", "--check", f"{seq}-lint")
        self.assertEqual(rc, 0, o + e)
        rc, out, err = self.eaos("finish", t)
        self.assertIn("CHECKER REQUIRED", out)
        # the lint the gate would run is this same command on this same tree: it is not run again, and
        # the brief names the record, its log, and the criterion that rests on it
        lint = [ln for ln in out.splitlines() if ln.startswith("    lint ")]
        self.assertEqual(len(lint), 1, out)
        self.assertRegex(lint[0], rf"^    lint {seq}: passed \(exit 0\), log \S+/{seq}-lint\.log; AC-1 rests on it$")
        test = [ln for ln in out.splitlines() if ln.startswith("    test ")]
        self.assertEqual(len(test), 1, out)
        self.assertNotIn("rest", test[0])

    def test_a_check_failing_as_before_says_so_with_its_log(self):
        from test_eaos_gate import runtime
        mod = runtime()
        state = {"checks": [
            {"seq": 3, "category": "lint", "cmd": "lint", "exit": 1, "stable": True, "snapshot_after": "S",
             "as_before": True, "output_ref": ".eaos/T-9/checks/0003-lint.log"},
            {"seq": 4, "category": "test", "cmd": "test", "exit": 0, "stable": True, "snapshot_after": "S",
             "output_ref": ".eaos/T-9/checks/0004-test.log"},
            {"seq": 5, "category": "test", "cmd": "old", "exit": 0, "stable": True, "snapshot_after": "OLD",
             "output_ref": ".eaos/T-9/checks/0005-test.log"}],
            "criteria": {"AC-1": {"verdict": "verified", "check": "0004-test"},
                         "AC-2": {"verdict": "verified", "check": "0004-test"},
                         "AC-3": {"verdict": "failed", "check": "0003-lint"}}}
        got = mod._ran_here_lines(state, [{"name": "lint", "cmd": "lint"}, {"name": "test", "cmd": "test"},
                                          {"name": "old", "cmd": "old"}], "S")
        self.assertEqual(got, [
            f"lint 0003: exit 1, {mod.ALREADY_FAILING}, log .eaos/T-9/checks/0003-lint.log",
            "test 0004: passed (exit 0), log .eaos/T-9/checks/0004-test.log; AC-1, AC-2 rest on it",
            "old: no result recorded on this snapshot"])

    def test_the_checker_is_told_the_size_of_the_change_and_an_aim(self):
        # F1 `eaos12`: a checker with no bound worked a test harness for 58 responses (3.9M tokens)
        t, out = self.first_round()
        mine = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("size of the change:")]
        self.assertEqual(len(mine), 1, out)
        m = re.match(r"size of the change: (\d+) file\(s\), (\d+) line\(s\)\. Stay in proportion: aim for about "
                     r"(\d+) commands in all", mine[0])
        self.assertTrue(m, mine[0])
        self.assertEqual(int(m.group(1)), 4)
        self.assertGreaterEqual(int(m.group(3)), 10 + 4)
        self.assertLessEqual(int(m.group(3)), 40)
        self.assertIn("several things in one command", mine[0])

    def test_the_checker_is_told_to_install_nothing(self):
        t, out = self.first_round()
        mine = [ln for ln in out.splitlines() if "install nothing" in ln]
        self.assertEqual(len(mine), 1, out)
        self.assertIn("manual_confirmation_required", mine[0])
        self.assertIn("test harness", mine[0])

    def test_the_second_round_carries_the_bounds_too(self):
        t, first = self.first_round()
        self.answer_checker(t)
        self.eaos("verify", t, "--criterion", "AC-1", "--verdict", "failed", "--evidence", "the list is empty")
        self.write("src/new0.ts", "export const fixed = 1\n")
        rc, second, err = self.eaos("finish", t)
        self.assertIn("install nothing", second)
        self.assertIn("size of the change:", second)

    def test_no_check_that_ran_means_no_such_line(self):
        # nothing to draft a test check from at finish either (2026-12-07: finish drafts one)
        self.write("package.json", json.dumps({"scripts": {}}))
        self.set_rules(checks=[])
        t = self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: ran it")
        self.assertIn("CHECKER REQUIRED", out)
        self.assertNotIn("already run against this exact tree", out)

    def test_the_brief_carries_the_exact_commands_with_the_task_id(self):
        t, out = self.first_round()
        self.assertIn(f'{EAOS} verify {t} --criterion AC-1 --verdict "<verdict>" '
                      f'--evidence "<file:line, command, output>"', out)
        self.assertIn(f'{EAOS} board post {t} --type finding --summary "<what is wrong, in 400 characters or less>" '
                      f'--ref "<file:line>"', out)
        self.assertIn(f'{EAOS} board post {t} --type risk --severity "<low|medium|high|blocking>"', out)
        self.assertIn(f"{EAOS} verify {t} --criterion R-B-nnn", out)
        # the verdict form for CHK-1 and P-nnn was already there, once
        self.assertEqual(out.count(f"{EAOS} verify {t} --criterion CHK-1"), 1)

    def test_every_eaos_command_in_the_brief_is_complete_and_ready_to_paste(self):
        # 2026-12: a checker wrapped eaos in a shell function and '--check 0019-see' arrived as one
        # word; the whole verify batch ran again (~91k tokens). Every command carries the full path,
        # every flag literal, and only quoted values to fill in: no bare <...> the shell would read.
        import shlex
        t, out = self.first_round()
        brief = out[out.index("CHECKER REQUIRED"):]
        cmds = [ln.strip() for ln in brief.splitlines() if re.match(r"^\s+/\S+/eaos (verify|board) ", ln)]
        self.assertEqual(len(cmds), 3, brief)    # AC-1, a finding, a risk
        for c in cmds:
            self.assertTrue(c.startswith(EAOS + " "), c)
            argv = shlex.split(c)
            self.assertEqual(argv[0], EAOS, c)
            self.assertNotRegex(re.sub(r'"[^"]*"', "", c), r"[<>|]", c)    # nothing the shell would redirect or pipe
        self.assertNotRegex(brief, r"(?<![\w/])eaos (verify|board) ")    # no bare `eaos verify` left
        self.assertIn(f'{EAOS} verify {t} --criterion CHK-1 --verdict "<verified|failed>" --evidence "', brief)
        self.assertIn("never through a shell function or alias", brief)
        # one command per criterion, with its id
        self.assertEqual(len([c for c in cmds if c.startswith(f"{EAOS} verify {t} --criterion AC-1 ")]), 1, brief)

    def test_the_see_line_of_the_brief_is_ready_to_paste_too(self):
        # the see line is printed whenever no look has passed: the full path, and its placeholders
        # inside quotes (a bare <port> is a redirect to the shell)
        import shlex
        self.env["EAOS_BROWSER"] = sys.executable          # any executable file: a browser is here
        t = self.start()
        for i in range(4):
            self.write(f"src/new{i}.tsx", "export {}\n")
        rc, out, err = self.eaos("finish", t, "--verdict", "AC-1=verified: ran it")
        self.assertIn("CHECKER REQUIRED", out)
        line = next(ln for ln in out.splitlines() if ln.startswith("  a browser is here: "))
        cmd = line[len("  a browser is here: "):].rsplit("; ", 1)[0]
        self.assertTrue(cmd.startswith(f"{EAOS} see {t} "), line)
        self.assertEqual(shlex.split(cmd)[0], EAOS)
        self.assertNotRegex(re.sub(r'"[^"]*"', "", cmd), r"[<>|]", cmd)
        self.assertNotRegex(out[out.index("CHECKER REQUIRED"):], r"(?<![\w/])eaos see ")

    def test_a_printed_verify_command_filled_in_is_taken_as_one_command(self):
        import shlex
        t, out = self.first_round()
        line = next(ln.strip() for ln in out.splitlines()
                    if ln.strip().startswith(f"{EAOS} verify {t} --criterion AC-1 "))
        line = line.replace('"<verdict>"', "failed").replace('"<file:line, command, output>"',
                                                            '"src/new0.ts:1 the list is empty"')
        argv = shlex.split(line)
        rc, o, e = self.eaos(*argv[1:])
        self.assertEqual(rc, 0, o + e)

    def test_a_command_the_brief_prints_is_one_the_runtime_takes(self):
        t, out = self.first_round()
        rc, o, e = self.eaos("board", "post", t, "--type", "finding", "--summary", "a finding", "--ref", "src/new0.ts:1")
        self.assertEqual(rc, 0, o + e)

    def test_the_second_round_gets_the_same_line_and_the_commands(self):
        t, first = self.first_round()
        self.answer_checker(t)
        self.eaos("verify", t, "--criterion", "AC-1", "--verdict", "failed", "--evidence", "the list is empty")
        self.write("src/new0.ts", "export const fixed = 1\n")
        rc, second, err = self.eaos("finish", t)
        self.assertEqual(rc, 1, second + err)
        self.assertIn("second round", second)
        self.assertIn("already run against this exact tree, do not run again: read a check's log instead.", second)
        self.assertRegex(second, r"\n    lint \d{4}: passed \(exit 0\), log \S+\n    test \d{4}: passed")
        self.assertIn(f"eaos board post {t} --type finding", second)


class Index(UnitCase):
    def test_none_found_is_said_plainly_with_the_map_readers_model(self):
        rc, out, _ = self.eaos("index")
        self.assertEqual(rc, 0)
        self.assertIn("index: none found", out)
        self.assertIn("map reader: eaos-reader, model sonnet (pass it at the spawn)", out)

    def test_a_tracked_codemap_says_how_far_behind_it_is(self):
        self.write("CODEMAP.md", "# map\n")
        self.commit("add the codemap")
        rc, out, _ = self.eaos("index")
        self.assertIn("index: CODEMAP.md (codemap; up to date with HEAD)", out)
        self.write("src/plan.ts", "export const plan = 3\n")
        self.commit("move on")
        rc, out, _ = self.eaos("index")
        self.assertIn("index: CODEMAP.md (codemap; 1 commit(s) behind HEAD)", out)

    def test_an_untracked_graph_is_found(self):
        self.write("graphify-out/GRAPH_REPORT.md", "# graph\n")
        later = time.time() + 60        # the file: plainly after the last commit, not in its second
        os.utime(os.path.join(self.cwd, "graphify-out", "GRAPH_REPORT.md"), (later, later))
        os.utime(os.path.join(self.cwd, "graphify-out"), (946684800, 946684800))   # the directory: 2000
        rc, out, _ = self.eaos("index")
        self.assertIn("index: graphify-out (graphify graph; written after the last commit)", out)

    def test_the_start_call_prints_the_index_line(self):
        self.write("CODEMAP.md", "# map\n")
        self.commit("add the codemap")
        rc, out, _ = self.eaos("task", "new", "t", "--brief", "--paths", "src/plan.ts", "--criterion", "AC-1: x")
        self.assertIn("index: CODEMAP.md", out)

    def test_under_inherit_the_map_reader_takes_no_model(self):
        path = os.path.join(self.tmp.name, "routing.yaml")
        with open(path, "w") as f:
            f.write("models:\n  mode: inherit\n")
        self.env["EAOS_ROUTING"] = path
        rc, out, _ = self.eaos("index")
        self.assertIn("map reader: eaos-reader, model inherit", out)
        self.assertNotIn("pass it", out)


from test_eaos_gate import runtime  # noqa: E402


class Models(unittest.TestCase):
    def rows(self, checker):
        base = {"task": "T-001", "session": "s", "measured": True, "in": 1, "out": 1,
                "cache_read": 0, "cache_create": 0, "responses": 1}
        return [dict(base, chat="c1", agent="lead", role="lead", model="claude-opus-5-5"),
                dict(base, chat="c2", agent="eaos-builder", role="builder", model="claude-sonnet-5-5"),
                dict(base, chat="c3", agent="eaos-checker", role="checker", model=checker)]

    def test_built_and_checked_models_are_named(self):
        rt = runtime()
        self.assertEqual(rt.models_note(self.rows("claude-opus-5-5"), "T-001"),
                         " Built on claude-sonnet-5-5, checked on claude-opus-5-5.")

    def test_the_same_model_building_and_checking_is_said(self):
        rt = runtime()
        self.assertEqual(rt.models_note(self.rows("claude-sonnet-5-5"), "T-001"),
                         " Built on claude-sonnet-5-5, checked on claude-sonnet-5-5: the same model "
                         "built it and checked it.")

    def test_no_units_no_note(self):
        rt = runtime()
        self.assertEqual(rt.models_note(self.rows("x")[:1], "T-001"), "")

    def test_with_no_builder_the_lead_built_it(self):
        rt = runtime()
        rows = self.rows("claude-opus-5-5")
        rows = [rows[0], rows[2], dict(rows[2], chat="c4", model="?")]
        self.assertEqual(rt.models_note(rows, "T-001"),
                         " Built on claude-opus-5-5 (the lead), checked on claude-opus-5-5: the same model "
                         "built it and checked it.")


if __name__ == "__main__":
    unittest.main()
