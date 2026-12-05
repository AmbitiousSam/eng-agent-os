# Delegation and Role Models Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The lead hands work to a builder with a brief the runtime writes, the builder can ask before it guesses, its final message is the deliverable, and each kind of unit runs on the model `routing.yaml` names.

**Architecture:** One new pure module beside the runtime, `eaos_roles.py`, reads the `models:` block and `lead_edits:` from `routing.yaml`. Everything else is in the existing `cmd_unit`, `cmd_spawn`, `gate_begin` and the guard hook. All new behaviour is on only for a task started with `--brief` (the gate), so tasks and tests of the old shape do not change.

**Tech Stack:** python3 standard library (must run on Python 3.9), bash, git.

**Spec:** `lab/specs/2026-12-04-delegation-and-role-models-design.md`

---

## Rules for whoever executes this

1. Cut `feat/delegation-and-role-models` from the tip of `feat/gate-and-learned-rules`: the commit that adds this plan and the spec, one above `95efcd3`, with no code change. Commits are local. Do not push.
2. Every commit message ends with the repo's usual trailer line (see `git log -3`).
3. The gate is `bash tests/run.sh`; it must end with `ALL GATES PASSED` before every commit. It takes 5 to 6 minutes with the lid open. A run that sits at 0% CPU: check the lid before debugging.
4. Where a step says "find" and "replace", the anchor must match exactly once; if it does not, stop and report. Line numbers are from `95efcd3` and are hints only.
5. `/Users/sivakumar/Documents/westyre/synergina-app` is read-only: `git` read commands and a `cp` of its `.eaos/`.
6. Tests set `EAOS_USER_HOME` to a temp directory. Never touch the real `~/.eaos`.
7. One heavy process at a time. No floor runs, no headless model runs: this plan spends no model tokens outside the session that executes it.
8. Do not run `./setup.sh` before Task 12, and not without Siva's yes in chat.

## What was dry-run while writing this plan (2026-12-04)

- `eaos_roles.py` and its six tests (Task 1), as written below: pass on Python 3.13 and on the system Python 3.9.6.
- The rewritten front door (Task 9): 7,968 characters, about 1,992 tokens (budget 2,000). It was 1,986.

Not run: every change to `eaos/runtime/eaos`, the hook, `setup.sh` and the doctor. Their anchors were read at `95efcd3`. The executor writes each test first and watches it fail.

## Design points settled while writing it

These go beyond the spec's wording. Task 11 writes them back into the spec.

- **The mode is called `tiered`, not `roles`.** `tests/validate-eaos.py` already accepts `inherit|tiered` and `setup.sh` already installs agent files unstripped under any mode but `inherit`.
- **Agent files in the repository keep no `model:` line** (the validator requires that). `setup.sh` writes the line at install from `routing.yaml`.
- **`--decided` is required only on a task whose gate is on.** No existing test starts a unit on such a task.
- **A READY handoff is also refused for a broken learned rule**, not only a failing check. `finish` would refuse it anyway; the builder now hears it while it can still fix it. This is the `delegate2` failure (a rule switched off in 4 of 16 places) met at the unit.
- **`finish` already skips a check that passed against the same tree** (`gate_run`, "this exact command already passed against this exact code"). The handoff runs the same commands through `eaos check`, so nothing more is needed for "not run twice".
- **The models go on the report's cost line**, read from the ledger, so the report still ends with three lines and the front door's wording stands.
- **A person's answers are already counted**: they are typed in the chat, and the prompts line counts follow-ups from the transcript.
- **No new ledger fields.** Questions, answers, the lead's edits and restarted units are in each task's `state.json` (`units[].questions`, `lead_edits`, `lead_edits_refused`, a cancelled `edit` unit).
- **`eaos index` is also printed by the start call.**

## File map

| File | Change |
|---|---|
| `eaos/runtime/eaos_roles.py` | new: read `models:` and `lead_edits:`; model for a kind; mismatch line |
| `tests/test_eaos_roles.py` | new |
| `tests/test_eaos_units.py` | new: brief, ask path, handoff message, spawn mismatch, lead edits, index |
| `eaos/runtime/routing.yaml` | `models.mode: tiered`, `roles`, `lead_edits`, two adapter lines |
| `eaos/runtime/eaos` | `UNIT_KINDS`, `_roles`, `_claim_pen`, `unit_brief_lines`, `_handoff_gate`, `handoff_message`, `_unit_answer`, `cmd_lead_edit`, `index_lines`, `cmd_index`; edits in `cmd_unit`, `cmd_writer`, `cmd_spawn`, `gate_begin`, `require_status`, `print_packet`, `closing_lines`, `build_parser` |
| `eaos/runtime/eaos-hook.sh` | guard: count the lead's edits; pretool: pass the spawn's model and unit |
| `setup.sh`, `eaos/runtime/eaos-doctor.sh` | install `eaos_roles.py`; write and check `model:` lines |
| `tests/validate-eaos.py`, `tests/run.sh`, `tests/test_eaos_hooks.sh` | new checks and scenarios |
| `eaos/agents/eaos-builder.md`, `eaos/agents/eaos-reader.md`, `eaos/agentic-os.md` | rewritten around the brief and the handoff message |
| `eaos/adapters/README.md`, `eaos/runtime/HOOKS.md`, the spec | records |

---

## Part A: a model per unit kind

### Task 1: `eaos_roles.py`

**Files:**
- Create: `eaos/runtime/eaos_roles.py`
- Create: `tests/test_eaos_roles.py`
- Modify: `tests/run.sh`

- [x] **Step 1: Write the failing test**

`tests/test_eaos_roles.py`:

```python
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
        self.assertIn("would run on opus", M.mismatch(c, "build", "eaos-builder", "opus"))
        self.assertIn("no model", M.mismatch(c, "check", "eaos-checker", "sonnet"))
        self.assertIsNone(M.mismatch(c, "check", "eaos-checker", None))
        self.assertIsNone(M.mismatch(c, "nonsense", "eaos-builder", "opus"))


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Run it to see it fail**

Run: `python3 tests/test_eaos_roles.py`
Expected: `ModuleNotFoundError: No module named 'eaos_roles'`

- [x] **Step 3: Write the module**

`eaos/runtime/eaos_roles.py`:

```python
#!/usr/bin/env python3
"""eaos_roles.py: which model each kind of unit runs on, read from routing.yaml.

Pure: no state, no git, no third-party YAML. It reads two things from the file and nothing
else: the `models:` block (`mode`, and under `roles:` one model per unit kind) and the
top-level `lead_edits:` number. A file that is missing or cannot be read is `inherit` with no
limit on the lead's edits: could not look is never "tiered".
"""
import os

KINDS = ("build", "edit", "read", "map", "check")
AGENT_FOR = {"build": "eaos-builder", "edit": "eaos-builder", "read": "eaos-reader",
             "map": "eaos-reader", "check": "eaos-checker"}
# the kind whose model the installer writes into each agent file as its `model:` line
PIN_KIND = {"eaos-builder": "build", "eaos-reader": "read", "eaos-checker": "check"}
INHERIT = "inherit"


def find(here):
    """routing.yaml for a runtime living in `here`: $EAOS_ROUTING, then beside the script (a
    checkout), then one level up (an install: ~/.claude/eaos/bin and ~/.claude/eaos)."""
    given = os.environ.get("EAOS_ROUTING")
    for p in ([given] if given else []) + [os.path.join(here, "routing.yaml"),
                                           os.path.join(os.path.dirname(here), "routing.yaml")]:
        if p and os.path.isfile(p):
            return p
    return None


def parse(text):
    out = {"mode": INHERIT, "roles": {}, "lead_edits": None}
    top, sub = None, None
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, sep, val = line.strip().partition(":")
        if not sep:
            continue
        key, val = key.strip(), val.strip()
        if indent == 0:
            top, sub = key, None
            if key == "lead_edits" and val.isdigit():
                out["lead_edits"] = int(val)
        elif top == "models" and indent == 2:
            sub = key if not val else None
            if key == "mode" and val:
                out["mode"] = val
        elif top == "models" and sub == "roles" and indent == 4 and val:
            out["roles"][key] = val
    if out["mode"] not in (INHERIT, "tiered"):
        out["mode"] = INHERIT
    return out


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return parse(f.read())
    except (OSError, UnicodeDecodeError, TypeError):
        return parse("")


def model_for(cfg, kind):
    """The model a unit of this kind runs on: a model name, or `inherit`."""
    if cfg.get("mode") != "tiered":
        return INHERIT
    return str(cfg.get("roles", {}).get(kind) or INHERIT)


def pin_for(cfg, agent):
    """What the installer writes as the agent file's `model:` line; None for no line."""
    kind = PIN_KIND.get(agent)
    m = model_for(cfg, kind) if kind else INHERIT
    return None if m == INHERIT else m


def spawn_model(cfg, kind):
    """The `model` the lead must pass at the spawn; None when the agent file already says it."""
    want = model_for(cfg, kind)
    return None if want == (pin_for(cfg, AGENT_FOR.get(kind, "")) or INHERIT) else want


def mismatch(cfg, kind, agent, given):
    """None when a spawn of `agent` with the per-spawn model `given` runs a `kind` unit on the
    model routing.yaml names; else one line saying what to pass. Under `inherit` nothing is
    ever a mismatch."""
    if cfg.get("mode") != "tiered" or kind not in KINDS:
        return None
    want = model_for(cfg, kind)
    runs = (given or "").strip().lower() or pin_for(cfg, agent) or INHERIT
    if runs == want:
        return None
    if want == INHERIT:
        return f"a {kind} unit runs on the session's model: spawn {AGENT_FOR[kind]} with no model"
    return (f"a {kind} unit runs on {want}: spawn {AGENT_FOR[kind]} with model {want} "
            f"(this spawn would run on {runs})")
```

- [x] **Step 4: Run the tests**

Run: `python3 tests/test_eaos_roles.py && /usr/bin/python3 tests/test_eaos_roles.py`
Expected: `Ran 6 tests` and `OK`, twice.

- [x] **Step 5: Add it to the gate**

In `tests/run.sh`, find `python3 tests/test_eaos_ask.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1` and add after it:

```bash
python3 tests/test_eaos_roles.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
```

- [x] **Step 6: Commit**

```bash
git add eaos/runtime/eaos_roles.py tests/test_eaos_roles.py tests/run.sh
git commit -m "feat(roles): read a model per unit kind and lead_edits from routing.yaml"
```

### Task 2: `routing.yaml`, the installer, the doctor, the validator

**Files:**
- Modify: `eaos/runtime/routing.yaml` (the `models:` block)
- Modify: `setup.sh:128-144`, `setup.sh:178`, `setup.sh:190`
- Modify: `eaos/runtime/eaos-doctor.sh:17`, `eaos/runtime/eaos-doctor.sh:41-47`
- Modify: `tests/validate-eaos.py` (REQUIRED, section 5)
- Modify: `tests/test_setup_cleanup.sh`

- [x] **Step 1: Write the failing checks**

In `tests/validate-eaos.py`, add `"runtime/eaos_roles.py", "runtime/eaos_ask.py"` to `REQUIRED`. After the block that ends with `err(f"routing.yaml failed to parse: {e}")`, add (it needs no PyYAML):

```python
# ---------- 5b. models per unit kind, read the way the runtime reads them ----------
sys.path.insert(0, P("runtime"))
import eaos_roles  # noqa: E402
_r = eaos_roles.read(rp)
(ok if _r["mode"] in ("inherit", "tiered") else err)("routing.models.mode read by eaos_roles")
if _r["mode"] == "tiered":
    for kind in ("lead",) + eaos_roles.KINDS:
        (ok if _r["roles"].get(kind) else err)(f"routing.models.roles names a model for '{kind}'")
    (ok if _r["roles"].get("lead") == "inherit" else err)("routing.models.roles.lead is inherit (the host owns the lead's model)")
    (ok if _r["roles"].get("check") == "inherit" else err)("routing.models.roles.check is inherit (never weaker than the lead)")
(ok if _r["lead_edits"] is None or _r["lead_edits"] >= 0 else err)("routing.lead_edits is a number or absent")
```

If `sys` is not imported at the top of the validator, add `import sys` there.

In `tests/test_setup_cleanup.sh`, in the "real run" part, add `eaos/bin/eaos_ask.py eaos/bin/eaos_roles.py` to the `for f in commands/agentic-os.md agents/eaos-builder.md ...` list of installed files, and add directly after that loop's `done`:

```bash
# models: under tiered, the installer writes each agent's model line from routing.yaml
grep -q '^model: sonnet$' "$HOME_T/agents/eaos-builder.md" && ok "builder installed with model: sonnet" || bad "builder has no model: sonnet line"
grep -q '^model: haiku$' "$HOME_T/agents/eaos-reader.md" && ok "reader installed with model: haiku" || bad "reader has no model: haiku line"
grep -q '^model:' "$HOME_T/agents/eaos-checker.md" && bad "checker pins a model" || ok "checker installed with no model line"
assert_eq "an agent file carries one model line at most" "1" "$(grep -c '^model:' "$HOME_T/agents/eaos-builder.md")"
```

The file's later "second run is a no-op" check then also proves a second install does not add a second `model:` line.

- [x] **Step 2: Run them to see them fail**

Run: `python3 tests/validate-eaos.py | tail -3; bash tests/test_setup_cleanup.sh | tail -6`
Expected: the validator passes its new mode check (mode is still `inherit`); the setup test FAILs on `missing after install: eaos/bin/eaos_roles.py` and on the builder and reader model lines.

- [x] **Step 3: `routing.yaml`**

Replace the whole `models:` block (from `models:` to `  mode: inherit`) with:

```yaml
models:
  # tiered: each kind of unit runs on the model named under `roles`; `inherit` there means the
  # session's model. setup.sh writes a `model:` line into eaos-builder (roles.build) and
  # eaos-reader (roles.read). `edit` and `map` units get their model at the spawn; `unit start`
  # and `eaos index` print it, and the spawn hook refuses another.
  # inherit: every spawn uses the session's model and setup.sh strips any `model:` line. The
  # 2026-09-09 run showed a pinned command running 68/68 command-origin turns on a model the
  # human had not chosen; one word here goes back to that rule.
  mode: tiered
  roles:
    lead: inherit
    build: sonnet
    edit: haiku      # mechanical work only: text, copy, language, renames
    read: haiku      # a lookup
    map: sonnet      # the opening map of a task
    check: inherit   # never weaker than the lead

# The lead's own edits to project files while a task is open and no unit holds the pen. The
# next one is refused with "start a unit". 0: the lead never edits. Absent: no limit.
lead_edits: 2
```

In the `adapters:` `claude-code:` block add two lines after `unit_state_reaches_completion`:

```yaml
    model_per_unit_kind: enforced         # spawn hook -> eaos spawn --model --unit; a spawn that names no unit is not checked
    lead_edit_allowance: enforced         # guard -> eaos lead-edit; sed and redirects are not covered
```

- [x] **Step 4: `setup.sh`**

Replace the loop body between `STRIP_TMP="$(mktemp -d)"` and `rm -rf "$STRIP_TMP"` with:

```bash
for f in "$EAOS_DIR"/eaos/agents/eaos-*.md; do
  [ -e "$f" ] || continue
  base="$(basename "$f")"
  # the model line this agent gets: from routing.yaml under tiered, none under inherit
  pin="$(python3 - "$EAOS_DIR/eaos/runtime" "${base%.md}" <<'PY' 2>/dev/null
import os, sys
sys.path.insert(0, sys.argv[1])
import eaos_roles as M
print(M.pin_for(M.read(os.path.join(sys.argv[1], "routing.yaml")), sys.argv[2]) or "")
PY
)"
  awk -v pin="$pin" 'NR==1 && /^---/ {fm=1; print; next}
       fm && /^---/ {if (pin != "") print "model: " pin; fm=0}
       fm && /^model:/ {next} {print}' "$f" > "$STRIP_TMP/$base"
  install_file "$STRIP_TMP/$base" "$AGENTS_DIR/$base"
done
```

Replace the comment above `MODELS_MODE=` with:

```bash
# Boundary agent definitions. The repository's files carry no `model:` line. Under
# models.mode: tiered the line is written here from routing.yaml; under inherit none is.
```

After `install_file "$EAOS_DIR/eaos/runtime/eaos_ask.py" "$CONFIG_DIR/bin/eaos_ask.py"` add:

```bash
install_file "$EAOS_DIR/eaos/runtime/eaos_roles.py" "$CONFIG_DIR/bin/eaos_roles.py"
```

In the `chk` line (190), add `chk "$CONFIG_DIR/bin/eaos_roles.py";` after `chk "$CONFIG_DIR/bin/eaos_ask.py";`.

- [x] **Step 5: the doctor**

In `eaos/runtime/eaos-doctor.sh:17` add `eaos/bin/eaos_roles.py` after `eaos/bin/eaos_ask.py`.

Replace the block from `# models.mode=inherit: installed boundary agents must not pin a model` to its closing `fi` with:

```bash
# models: each installed agent carries exactly the model line routing.yaml gives it
wrong=""
for a in eaos-builder eaos-reader eaos-checker; do
  want="$(python3 - "$EAOS_DIR/eaos/runtime" "$a" <<'PY' 2>/dev/null
import os, sys
sys.path.insert(0, sys.argv[1])
import eaos_roles as M
print(M.pin_for(M.read(os.path.join(sys.argv[1], "routing.yaml")), sys.argv[2]) or "")
PY
)"
  have="$(awk '/^model:/{print $2; exit}' "$CLAUDE_DIR/agents/$a.md" 2>/dev/null)"
  [ "$want" = "$have" ] || wrong="$wrong $a(has '${have:-none}', routing.yaml says '${want:-none}')"
done
[ -z "$wrong" ] && pass "agents run on the models routing.yaml names" || bad "agent model lines differ:$wrong — run ./setup.sh"
```

- [x] **Step 6: Run**

Run: `bash -n setup.sh && bash -n eaos/runtime/eaos-doctor.sh && python3 tests/validate-eaos.py | tail -1 && bash tests/test_setup_cleanup.sh | tail -3`
Expected: validator `0 errors`; setup test all `ok`.

- [x] **Step 7: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/routing.yaml setup.sh eaos/runtime/eaos-doctor.sh tests/validate-eaos.py tests/test_setup_cleanup.sh
git commit -m "feat(roles): tiered models in routing.yaml; the installer writes each agent's model line"
```

---

## Part B: the brief

### Task 3: unit kinds, `--decided`, the pen at `unit start`, the brief

**Files:**
- Create: `tests/test_eaos_units.py`
- Modify: `eaos/runtime/eaos` (`UNIT_KINDS` at 2642; `cmd_unit` start branch 2854-2871; `cmd_writer` claim 3201-3235; `gate_begin` after its `if planned:` block; `require_status` 1705; `cmd_unit` 2910; `build_parser` 5358-5365)
- Modify: `tests/run.sh`

- [x] **Step 1: Write the failing tests**

`tests/test_eaos_units.py`:

```python
#!/usr/bin/env python3
"""test_eaos_units.py: the brief a builder gets, the ask path, the handoff message, the model a
unit runs on, the lead's own edits, and the index line. Through the CLI, in a throwaway
repository, on a task whose gate is on."""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_eaos_gate import GateCase  # noqa: E402


class UnitCase(GateCase):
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
        rc, out, _ = self.unit(t, "--decided", "none")
        self.assertEqual(rc, 0)
        self.assertIn("model=inherit", out)

    def test_a_task_without_the_gate_is_as_before(self):
        rc, out, _ = self.eaos("task", "new", "old shape")
        t = re.search(r"^T-\d+$", out, re.M).group(0)
        rc, out, err = self.eaos("unit", "start", t, "--title", "x")
        self.assertEqual((rc, out.strip()), (0, "U-001"), err)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -5`
Expected: FAIL (errors on `--decided`: unrecognized arguments).

- [x] **Step 3: Constants and helpers**

Replace `UNIT_KINDS = ("build", "read", "check")` with:

```python
UNIT_KINDS = ("build", "edit", "read", "map", "check")
WRITING_KINDS = ("build", "edit")      # the kinds that edit product files and hold the pen
MAX_UNIT_ASKS = 2
```

In `require_status`, replace `if u.get("kind") == "build" and u.get("status") != "cancelled"]` with `if u.get("kind") in WRITING_KINDS and u.get("status") != "cancelled"]`.

In `cmd_unit`, replace

```python
                if u.get("kind") != "build":
                    break
```

with

```python
                if u.get("kind") not in WRITING_KINDS:
                    break
```

Add above `def cmd_unit(args):`:

```python
def _roles():
    """(the eaos_roles module, routing.yaml as it reads it). No file: inherit, no limits."""
    M = _mod("eaos_roles")
    path = M.find(os.path.dirname(os.path.realpath(__file__)))
    return M, (M.read(path) if path else M.parse(""))

ASK_RULES = [
    "Ask: once, in one batch, after reading and before your first edit, and only what the "
    "repository cannot answer: two readings of the ask, a choice that is the person's, or an "
    "Unknown above that the work turns on.",
    "Once more, later, only for a hard conflict: the work must leave its paths, break a rule, "
    "switch off a check, or a criterion cannot be met as written.",
    "Never ask a repository fact. Anything else: decide, and say so with --assumed.",
]

def unit_brief_lines(task_id, state, u):
    """What a unit is told, and all it is told: the asker's words, its item and criteria, what
    the lead settled, what it could not, what the start call said of its paths, and how to
    ask. Nothing of the lead's transcript, and no repository fact the unit can read itself."""
    lines = [f"EAOS UNIT BRIEF {task_id}/{u['id']} kind={u['kind']} model={u.get('model') or 'inherit'}"]
    lines += ask_lines(state)
    lines.append(f"Item: {u['title']}")
    text = state.get("criteria_text") or {}
    for cid in (u.get("serves") or sorted(text)):
        lines.append(_one_line(f"Criterion {cid}: {text.get(cid, '(its text was not kept)')}", 320))
    decided = [_one_line(d, 320) for d in (u.get("decided") or [])]
    decided += [_one_line(f"{e['id']}: {e.get('summary')}", 320) for e in board_of(state)["entries"].values()
                if e.get("type") == "decision" and e.get("status") == "active"
                and e.get("unit") != u["id"] and _scope_overlaps(e.get("scope"), u.get("scope"))]
    if decided:
        lines.append("Decided:")
        lines += [f"  - {d}" for d in decided[:12]]
    else:
        lines.append("Decided: nothing was settled before this unit")
    answers = [_one_line(a, 320) for a in (u.get("answers") or [])]
    if answers:
        lines.append("Answered:")
        lines += [f"  - {a}" for a in answers[-8:]]
    unknown = [_one_line(d, 320) for d in (u.get("unknown") or [])]
    if unknown:
        lines.append("Unknown:")
        lines += [f"  - {d}" for d in unknown[:8]]
    lines.append("Paths: " + (", ".join(u.get("scope") or []) or "not given"))
    applies = (state.get("gate") or {}).get("applies") or []
    if applies:
        lines.append("The start call said of these paths:")
        lines += applies[:20]
    lines += ASK_RULES
    lines.append(f"To ask: eaos unit handoff {task_id} {u['id']} --question \"<one question>\" (repeatable); "
                 f"then stop and return what it prints.")
    lines.append(f"When done: eaos unit handoff {task_id} {u['id']} --ready [--assumed \"...\"] "
                 f"[--not-done \"...\"]; return what it prints, unchanged.")
    return lines
```

Add above `def cmd_writer(args):`:

```python
def _claim_pen(task_id, state, uid, scope, ts):
    """Give the workspace pen to (task, unit). The caller holds the project lock, then the
    task lock, and saves `state` afterwards. -> None when claimed, else the line saying who
    holds it. A holder whose unit is no longer live (ready, blocked, cancelled) cannot
    legitimately hold the pen and is recovered; a unit that asked a question still holds it."""
    w = read_writer()
    if w and (w.get("task"), w.get("unit")) != (task_id, uid):
        stale = False
        try:
            hstate = load_state(w["task"]) if w.get("task") != task_id else state
            hunit = (hstate.get("units") or {}).get(w.get("unit"), {})
            stale = hunit.get("status") not in ("active", "stale", "asked")
        except SystemExit:
            stale = True   # holder task no longer exists
        if stale:
            warroom_log(task_id, f"[{ts}] WRITER recovered stale lease from "
                                 f"{w.get('task')}/{w.get('unit')} (holder not active)")
            w = None
    if w and (w.get("task"), w.get("unit")) != (task_id, uid):
        return (f"WRITER HELD by {w['task']}/{w['unit']} since {w['at']} "
                f"(scope {w.get('scope')}) — one writer per workspace; wait for its "
                f"handoff, or `eaos writer release {w['task']} --unit {w['unit']} "
                f"--force --reason '<why>'` if it is abandoned")
    lease = {"task": task_id, "unit": uid, "at": ts, "seq": next_seq(state), "scope": scope,
             "cwd": os.getcwd()}
    write_writer(lease)
    state["writer"] = {"unit": uid, "at": ts, "scope": scope}
    warroom_log(task_id, f"[{ts}] WRITER {uid} claimed workspace scope={scope}")
    return None
```

- [x] **Step 4: `cmd_writer` uses the helper**

In `cmd_writer`, replace everything from `if w and (w.get("task"), w.get("unit")) != (args.id, args.unit):` (the first one, with the `# crash-recovery` comment) down to and including the `warroom_log(args.id, f"[{ts}] WRITER {args.unit} claimed workspace "` statement with:

```python
                held = _claim_pen(args.id, state, args.unit, _split_scope(args.scope), ts)
                if held:
                    print(held)
                    sys.exit(1)
                save_state(args.id, state)
```

Run: `python3 tests/test_eaos.py 2>&1 | tail -1`
Expected: `OK` (the writer tests are unchanged in behaviour).

- [x] **Step 5: `unit start`**

Replace the `if args.unit_cmd == "start":` branch of `cmd_unit` (through its `sys.exit(0)`) with:

```python
        if args.unit_cmd == "start":
            if args.kind not in UNIT_KINDS:
                die(f"unit start: --kind must be one of {', '.join(UNIT_KINDS)}", 2)
            gated = bool((state.get("gate") or {}).get("on"))
            writes = gated and args.kind in WRITING_KINDS
            decided = [d.strip() for d in (args.decided or []) if d and d.strip()]
            if writes and not decided:
                die("unit start: a build or edit unit needs --decided \"<what is already settled>\" "
                    "(repeatable), or --decided none. The unit is told nothing else of what you chose", 2)
            uid = f"U-{len(units) + 1:03d}"
            M, routing = _roles()
            scope = _split_scope(args.scope) or (list(state.get("paths") or []) if gated else [])
            unit = {"id": uid, "title": args.title, "kind": args.kind,
                    "scope": scope, "status": "active",
                    "board_rev": board_of(state)["revision"],
                    "snapshot": compute_snapshot(cfg), "started": ts,
                    "seq": next_seq(state), "reconciled": [], "stale_by": None,
                    "handoff": None,
                    "serves": [c.strip() for c in (args.criterion or "").split(",") if c.strip()],
                    "decided": [d for d in decided if d.lower() != "none"],
                    "unknown": [d.strip() for d in (args.unknown or []) if d and d.strip()],
                    "model": M.model_for(routing, args.kind), "questions": [], "answers": []}
            if writes:
                held = _claim_pen(args.id, state, uid, scope, ts)
                if held:        # nothing was saved: the unit does not exist
                    print(held)
                    sys.exit(1)
            units[uid] = unit
            save_state(args.id, state)
            warroom_log(args.id, f"[{ts}] UNIT START {uid} kind={args.kind} model={unit['model']} "
                                  f"board_rev={unit['board_rev']} "
                                  f"snapshot={snapshot_short(unit['snapshot'])} "
                                  f"scope={unit['scope']} title={args.title}")
            print(uid)
            if gated:
                for line in unit_brief_lines(args.id, state, unit):
                    print(line)
                given = M.spawn_model(routing, args.kind)
                print(f"Spawn {M.AGENT_FOR[args.kind]} with the lines above and nothing else"
                      + (f", and model {given}." if given else "."))
            sys.exit(0)
```

After the `u = units.get(args.uid)` / `if not u: die(...)` lines, add:

```python
        if args.unit_cmd == "brief":
            for line in unit_brief_lines(args.id, state, u):
                print(line)
            sys.exit(0)
```

- [x] **Step 6: the start call keeps what it said of the paths**

In `gate_begin`, find `        lines.append("planned: " + ", ".join(planned[:6])` and put this line directly above it:

```python
        mark = len(lines)
```

Find, in the same function:

```python
    else:
        lines.append("no planned paths given: pass --paths to see what applies before you edit")
```

and add directly after it:

```python
    if planned:     # kept for the unit's brief: what applies to these paths, as the lead saw it
        with task_lock(task_id):
            state = load_state(task_id)
            state["gate"]["applies"] = [_one_line(line, 320) for line in lines[mark + 1:]
                                        if not line.startswith("that is many paths")][:24]
            save_state(task_id, state)
```

- [x] **Step 7: parser**

In `build_parser`, after `p_us.add_argument("--criterion", default=None, ...)` (the unit one, 5363) add:

```python
    p_us.add_argument("--decided", action="append", default=None,
                      help="what the lead already settled, for the unit's brief (repeatable; "
                           "`none` when nothing). Required for a build or edit unit on a gated task")
    p_us.add_argument("--unknown", action="append", default=None,
                      help="what the lead could not settle (repeatable)")
```

After the `p_uc.set_defaults(func=cmd_unit)` line add:

```python
    p_ub = unit_sub.add_parser("brief")
    p_ub.add_argument("id")
    p_ub.add_argument("uid")
    p_ub.set_defaults(func=cmd_unit)
```

- [x] **Step 8: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3`
Expected: `Ran 8 tests` and `OK`.

- [x] **Step 9: Gate entry, the gate, commit**

In `tests/run.sh` add after the `test_eaos_gate.py` line:

```bash
python3 tests/test_eaos_units.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
```

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos tests/test_eaos_units.py tests/run.sh
git commit -m "feat(units): the runtime writes the builder's brief; unit start claims the pen and names the model"
```

### Task 4: a spawn on the wrong model is refused

**Files:**
- Modify: `eaos/runtime/eaos` (`cmd_spawn` 1456-1468; `build_parser` 5263-5267)
- Modify: `eaos/runtime/eaos-hook.sh` (parse block 165-169 and 234-246; pretool 377-388)
- Modify: `tests/test_eaos_units.py`, `tests/test_eaos_hooks.sh`

- [x] **Step 1: Write the failing tests**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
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
```

Append to `tests/test_eaos_hooks.sh`, before its final summary, in the file's style:

```bash
# (model) a spawn whose prompt carries a unit's brief must run on that unit's model
new_project 5
TM="$(new_task "$PROJ" "model task")"
( cd "$PROJ" && python3 "$EAOS" unit start "$TM" --kind edit --title "copy edit" >/dev/null )
sj() { python3 -c '
import json, sys
cwd, task, model = sys.argv[1:4]
ti = {"subagent_type": "eaos-builder", "prompt": "EAOS UNIT BRIEF %s/U-001 kind=edit model=haiku\nItem: copy edit" % task}
if model:
    ti["model"] = model
print(json.dumps({"tool_name": "Agent", "cwd": cwd, "tool_use_id": "tu-" + (model or "none"), "tool_input": ti}))' "$@"; }
run_hook pretool "$(sj "$PROJ" "$TM" "")"
assert_eq "(model) an edit unit spawned with no model is blocked" "2" "$HOOK_RC"
assert_contains "(model) the refusal names the model to pass" "$HOOK_ERR" "model haiku"
run_hook pretool "$(sj "$PROJ" "$TM" "haiku")"
assert_eq "(model) the same spawn with model haiku is allowed" "0" "$HOOK_RC"
```

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py SpawnModel 2>&1 | tail -3; bash tests/test_eaos_hooks.sh | grep "(model)"`
Expected: errors on `--unit` (unrecognized arguments); the first hook assert FAILs with `0`.

- [x] **Step 3: `cmd_spawn`**

In `build_parser`, after `p_spawn.add_argument("--agent", required=True)` add:

```python
    p_spawn.add_argument("--model", default=None, help="the per-spawn model the host was given, if any")
    p_spawn.add_argument("--unit", default=None, help="T-nnn/U-nnn, read from the brief in the spawn's prompt")
```

In `cmd_spawn`, find:

```python
            if state.get("status") == "blocked":
                ensure_not_blocked(state, args.id)

            # Check BEFORE persisting: a rejected spawn never happened, so it must not
```

and insert between the `ensure_not_blocked` line and the comment:

```python
            # A spawn that carries a unit's brief runs on that unit's model, or not at all. It
            # is checked before anything is counted. A spawn that names no unit, or a unit of
            # another task, is not checked: could not tell is not a mismatch.
            utask, _, uname = (getattr(args, "unit", None) or "").partition("/")
            spawned = (state.get("units") or {}).get(uname) if utask == args.id else None
            if spawned:
                M, routing = _roles()
                wrong = M.mismatch(routing, spawned.get("kind"), args.agent, getattr(args, "model", None))
                if wrong:
                    warroom_log(args.id, f"[{now_iso()}] SPAWN REJECTED agent={args.agent} unit={uname} "
                                          f"model={getattr(args, 'model', None) or '-'} (model mismatch)")
                    print(f"MODEL MISMATCH: {uname}: {wrong}")
                    sys.exit(1)
```

- [x] **Step 4: the hook passes the model and the unit**

In `eaos/runtime/eaos-hook.sh`, after `agent_name = str(agent_name).strip()[:40] or "unnamed"` add:

```python
spawn_model = str(tool_input.get("model") or "").strip()[:40]
if not re.match(r"^[A-Za-z0-9._-]*$", spawn_model):
    spawn_model = ""
m_unit = re.search(r"EAOS UNIT BRIEF (T-\d+/U-\d+)\b", str(tool_input.get("prompt") or ""))
spawn_unit = m_unit.group(1) if m_unit else ""
```

In the `fields = {` dict add after `"AGENT_NAME": agent_name,`:

```python
    "SPAWN_MODEL": spawn_model,
    "SPAWN_UNIT": spawn_unit,
```

In the `pretool)` branch replace

```bash
  out="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" spawn "$current_task" \
         --agent "${AGENT_NAME:-unnamed}" --idempotency-key "${IDEM_KEY}" 2>&1)"
```

with

```bash
  out="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" spawn "$current_task" \
         --agent "${AGENT_NAME:-unnamed}" --model "${SPAWN_MODEL:-}" --unit "${SPAWN_UNIT:-}" \
         --idempotency-key "${IDEM_KEY}" 2>&1)"
```

and `*"BUDGET EXCEEDED"*|*BLOCKED*)` with `*"BUDGET EXCEEDED"*|*BLOCKED*|*"MODEL MISMATCH"*)`. Update the comment above it: `one of the two policy markers` becomes `one of the three policy markers`.

- [x] **Step 5: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3; bash tests/test_eaos_hooks.sh | tail -2`
Expected: `Ran 13 tests`, `OK`; hooks: all ok.

- [x] **Step 6: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos eaos/runtime/eaos-hook.sh tests/test_eaos_units.py tests/test_eaos_hooks.sh
git commit -m "feat(roles): a spawn that carries a unit's brief runs on that unit's model or is refused"
```

---

## Part C: the ask path

### Task 5: `--question`, `unit answer`, and a unit that waits

**Files:**
- Modify: `eaos/runtime/eaos` (`cmd_unit` top and handoff branch; `require_status` 1699; `print_packet` 3478 and 3516-3522; `build_parser`)
- Modify: `tests/test_eaos_units.py`

- [x] **Step 1: Write the failing tests**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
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
        rc, out, _ = self.eaos("verify", t, "--require")
        self.assertEqual(rc, 1)
        self.assertIn("U-001 is ASKED", out)
        rc, out, _ = self.eaos("status", "--packet", t)
        self.assertIn("U-001 asked", out)
        self.assertIn("answer U-001", out)
        rc, out, _ = self.eaos("audit", t)
        self.assertEqual(rc, 0, out)

    def test_question_with_ready_is_a_usage_error(self):
        t = self.start()
        self.unit(t, "--decided", "none")
        rc, _, err = self.eaos("unit", "handoff", t, "U-001", "--ready", "--question", "x?")
        self.assertEqual(rc, 2)
        self.assertIn("exactly one", err)
```

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py AskPath 2>&1 | tail -3`
Expected: errors (`--question`: unrecognized arguments).

- [x] **Step 3: parser**

After `p_uh.add_argument("--reason", default=None)` add:

```python
    p_uh.add_argument("--question", action="append", default=None,
                      help="ask the lead (repeatable: one batch); the unit waits and keeps the pen")
    p_uh.add_argument("--assumed", action="append", default=None,
                      help="something the unit decided for itself (repeatable)")
    p_uh.add_argument("--not-done", dest="not_done", action="append", default=None,
                      help="something asked of the unit that it did not do (repeatable)")
```

After the `p_ub` lines from Task 3 add:

```python
    p_ua = unit_sub.add_parser("answer")
    p_ua.add_argument("id")
    p_ua.add_argument("uid")
    p_ua.add_argument("--text", action="append", required=True, help="one answer (repeatable)")
    p_ua.add_argument("--from", dest="from_", choices=("lead", "person"), default="lead")
    p_ua.set_defaults(func=cmd_unit)
```

- [x] **Step 4: the question**

In `cmd_unit`, replace

```python
        if args.unit_cmd == "handoff":
            if bool(args.ready) == bool(args.blocked):
                die("unit handoff: need exactly one of --ready or --blocked --reason", 2)
```

with

```python
        if args.unit_cmd == "handoff":
            asking = [q.strip() for q in (args.question or []) if q and q.strip()]
            if sum(map(bool, (args.ready, args.blocked, asking))) != 1:
                die("unit handoff: need exactly one of --ready, --blocked --reason, or --question", 2)
            if asking:
                if len(u.get("questions") or []) >= MAX_UNIT_ASKS:
                    print(f"QUESTION REFUSED: {args.uid} has asked {MAX_UNIT_ASKS} times. Decide, and say so "
                          f"with --ready --assumed \"...\", or hand off --blocked --reason \"...\".")
                    sys.exit(1)
                asking = [_one_line(q, 400) for q in asking]
                u["status"] = "asked"
                u.setdefault("questions", []).append({"at": ts, "seq": next_seq(state), "text": asking,
                                                      "answered": None})
                u["handoff"] = {"kind": "question", "at": ts, "seq": next_seq(state)}
                save_state(args.id, state)      # the pen stays with the unit: it goes on after the answer
                warroom_log(args.id, f"[{ts}] UNIT HANDOFF {args.uid} QUESTION x{len(asking)}")
                print(f"{args.uid} QUESTION")
                for i, q in enumerate(asking, 1):
                    print(f"Q{i}: {q}")
                print("Stop here and return these lines unchanged. You keep the pen; you go on when "
                      "the lead answers.")
                sys.exit(0)
```

- [x] **Step 5: the answer**

At the very top of `cmd_unit`, before `cfg = load_config()`, add:

```python
    if args.unit_cmd == "answer":
        return _unit_answer(args)
```

Add above `def cmd_unit(args):`:

```python
def _unit_answer(args):
    """`eaos unit answer <task> <unit> --text ... [--from person]`: the lead's answer to a unit
    that asked. The unit is active again, and each answer goes on the board as a decision, so
    a sibling and the checker see it. The board is written after the locks are let go: `board
    post` takes them itself."""
    answers = [_one_line(a, 320) for a in (args.text or []) if a and a.strip()]
    if not answers:
        die("unit answer: --text is empty", 2)
    with project_lock(), task_lock(args.id):
        state = load_state(args.id)
        u = units_of(state).get(args.uid)
        if not u:
            die(f"no such unit: {args.uid}", 2)
        open_q = next((q for q in reversed(u.get("questions") or []) if not q.get("answered")), None)
        if u.get("status") != "asked" or open_q is None:
            print(f"ANSWER REFUSED: {args.uid} did not ask (it is {u.get('status')}).")
            sys.exit(1)
        ts = now_iso()
        open_q["answered"] = {"at": ts, "by": args.from_, "text": answers}
        u.setdefault("answers", []).extend(answers)
        u["status"] = "active"
        u["handoff"] = None
        asks = state.setdefault("asks", {"lead": 0, "person": 0})
        asks[args.from_] = asks.get(args.from_, 0) + 1
        scope = ",".join(u.get("scope") or [])
        save_state(args.id, state)
        warroom_log(args.id, f"[{ts}] UNIT ANSWER {args.uid} by={args.from_} x{len(answers)}")
    me = [sys.executable, os.path.abspath(__file__)]
    lost = 0
    for a in answers:
        r = subprocess.run(me + ["board", "post", args.id, "--type", "decision", "--unit", args.uid,
                                 "--summary", _one_line(f"answer to {args.uid} ({args.from_}): {a}", 400)]
                           + (["--scope", scope] if scope else []), capture_output=True, text=True)
        lost += r.returncode != 0
    print(f"OK: {args.uid} answered by the {args.from_} and active again"
          + (f" ({lost} answer(s) could not be put on the board; the unit's brief still carries them)" if lost else ""))
    print(f"Continue the same builder with the answer. A host that cannot: spawn again with "
          f"`eaos unit brief {args.id} {args.uid}`.")
    sys.exit(0)
```

- [x] **Step 6: a waiting unit reaches the completion check and the packet**

In `require_status` replace `for u in units.values() if u.get("status") in ("active", "stale", "blocked")]` with `for u in units.values() if u.get("status") in ("active", "stale", "blocked", "asked")]`, and the text `" — hand each off as READY, or `eaos unit cancel --reason` if it is out of "` with `" — hand each off as READY, answer one that ASKED (`eaos unit answer`), or `eaos unit cancel --reason` if it is out of "`.

In `print_packet` replace `live = [u for u in units.values() if u.get("status") in ("active", "stale", "ready")]` with `live = [u for u in units.values() if u.get("status") in ("active", "stale", "ready", "asked")]`. After the loop

```python
    for u in units.values():
        if u.get("status") == "ready":
            nxt.append(f"check {u['id']} (ready for review)")
```

add:

```python
    for u in units.values():
        if u.get("status") == "asked":
            q = next((x for x in reversed(u.get("questions") or []) if not x.get("answered")), {})
            nxt.append(_one_line(f"answer {u['id']} (it asked: {'; '.join(q.get('text') or [])})", 300))
```

- [x] **Step 7: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3`
Expected: `Ran 19 tests`, `OK`. If `audit` exits 1 on the waiting unit, read what it printed: the audit is naming a state it does not know. Add `"asked"` beside `"active"` at the place it names, and say so in the commit message.

- [x] **Step 8: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos tests/test_eaos_units.py
git commit -m "feat(units): a builder can ask; the lead's answer is a board decision and the unit goes on"
```

---

## Part D: the completion contract

### Task 6: a READY handoff runs the checks and the rules, and prints the message

**Files:**
- Modify: `eaos/runtime/eaos` (`cmd_unit` top and `--ready` branch)
- Modify: `tests/test_eaos_units.py`

- [x] **Step 1: Write the failing tests**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
class Handoff(UnitCase):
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
        st = self.state(t)
        self.assertEqual(st["units"]["U-001"]["status"], "ready")
        self.assertEqual(st["units"]["U-001"]["handoff"]["assumed"], ["2 is a number"])
        self.assertFalse(os.path.exists(os.path.join(self.cwd, ".eaos", "writer.json")))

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
```

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py Handoff 2>&1 | tail -4`
Expected: FAIL (`'U-001 READY' is not in list`; the two refusals exit 0 or 1 for the wrong reason).

- [x] **Step 3: the checks and rules, run before any lock**

Add above `def cmd_unit(args):`:

```python
def _handoff_gate(args):
    """What a READY handoff of a writing unit is held against on a gated task: the
    repository's checks for what the task changed, and the learned rules. Run before any lock
    is taken, because each check takes the task lock itself. The checks are the ones `finish`
    runs, through `eaos check`, so a check that passes here is not run again by `finish` on
    the same tree. -> None when there is nothing to hold it against (no gate, not a writing
    unit, no such unit); else {"files": [...] or None, "problems": [...], "checks": [...]}."""
    state = load_state(args.id)
    u = (state.get("units") or {}).get(args.uid)
    gate = state.get("gate") or {}
    if not u or u.get("kind") not in WRITING_KINDS or not gate.get("on"):
        return None
    R, repo, user, problem = _load_rules(strict=False)
    if problem:
        return {"files": None, "problems": [_rules_problem_line(problem)], "checks": []}
    X = _mod("eaos_reach")
    cfg = load_config() if os.path.isfile(config_path()) else DEFAULT_CONFIG
    base = gate.get("baseline") or {}
    claimed = _claimed(R, base, state.get("paths"))
    ch = X.change(dict(base, dirty={p: h for p, h in base["dirty"].items() if p not in claimed}) if claimed else base)
    if ch.get("error"):
        return {"files": None, "problems": [_one_line(f"what changed could not be read: {ch['error']}", 300)],
                "checks": []}
    files = ch["files"]
    applied = R.apply(R.active_rules(repo, user), files, ch["added"], set())
    to_run = (R.checks_for(repo, files) + [{"name": r["id"], "category": r.get("category") or "other", "cmd": r["cmd"]}
                                           for r in applied["require"]]) if files else []
    me = [sys.executable, os.path.abspath(__file__)]
    current = compute_snapshot(cfg)
    start = _read_start_checks(args.id)
    problems, ran, seen = [], [], set()
    for c in to_run:
        if c["cmd"] in seen:
            continue
        seen.add(c["cmd"])
        here = [rec for rec in state.get("checks", []) if rec.get("cmd") == c["cmd"] and rec.get("stable")
                and rec.get("snapshot_after") == current]
        if any(rec.get("exit") == 0 for rec in here):
            ran.append(f"{c['name']} passed")
            continue
        if any(rec.get("as_before") for rec in here):
            ran.append(f"{c['name']} fails as it did before the task")
            continue
        cat = c["category"] if c["category"] in CHECK_CATEGORIES else "other"
        r = subprocess.run(me + ["check", args.id, "--category", cat, "--unit", args.uid, "--timeout",
                                 str(GATE_CHECK_TIMEOUT), "--cmd", c["cmd"]], capture_output=True, text=True)
        if r.returncode == 0:
            ran.append(f"{c['name']} passed")
            continue
        said = _failed_check(args.id, R, c, start.get(c["cmd"]),
                             (r.stdout.strip().splitlines() or ["no output"])[-1], current)
        if said is None:
            ran.append(f"{c['name']} fails as it did before the task")
        else:
            ran.append(f"{c['name']} FAILED")
            problems += said
    problems += [f"rule {v['rule']['id']} ({v['rule']['form']}): {v['detail']}. Why: {v['rule'].get('why') or '-'}"
                 for v in applied["violations"]]
    return {"files": files, "problems": problems, "checks": ran}

def handoff_message(u, status, pre, assumed, not_done):
    """A unit's final message, built by the runtime: the unit returns it unchanged and the lead
    reads it instead of working the unit's result out again."""
    files = (pre or {}).get("files")
    if files is None:
        changed = "not read"
    else:
        changed = ", ".join(files[:12]) + (f" (+{len(files) - 12} more)" if len(files) > 12 else "") or "nothing"
    return [f"{u['id']} {status}",
            f"Changed: {changed}",
            "Checks: " + ("; ".join((pre or {}).get("checks") or []) or "none ran here"),
            "Assumed: " + ("; ".join(assumed) or "none"),
            "Not done: " + ("; ".join(not_done) or "none")]
```

- [x] **Step 4: `cmd_unit` uses them**

At the top of `cmd_unit`, after the `answer` lines from Task 5 and before `cfg = load_config()`, add:

```python
    pre = _handoff_gate(args) if args.unit_cmd == "handoff" and args.ready else None
```

In the `--ready` branch, find `            pending = unreconciled_entries(state, u)` and add directly above it:

```python
            if pre:
                problems += pre["problems"]
```

Replace

```python
                print("A blocked handoff is always available: --blocked --reason '<why>'")
                sys.exit(1)
```

with

```python
                print("Fix it and hand off again. If the fix must leave your paths or break a rule, ask: "
                      "--question \"...\". A blocked handoff is always available: --blocked --reason '<why>'")
                sys.exit(1)
```

Replace

```python
            u["handoff"] = {"kind": "ready", "at": ts, "snapshot": current,
                            "seq": next_seq(state), "waived": waived,
                            "waive_reason": args.reason if waived else None}
```

with

```python
            assumed = [_one_line(a, 300) for a in (args.assumed or []) if a and a.strip()]
            not_done = [_one_line(a, 300) for a in (args.not_done or []) if a and a.strip()]
            u["handoff"] = {"kind": "ready", "at": ts, "snapshot": current,
                            "seq": next_seq(state), "waived": waived,
                            "waive_reason": args.reason if waived else None,
                            "assumed": assumed, "not_done": not_done,
                            "changed": (pre or {}).get("files")}
```

Directly before the final `sys.exit(0)` of the `--ready` branch add:

```python
            if pre is not None:
                for line in handoff_message(u, "READY", pre, assumed, not_done):
                    print(line)
                print("Return the five lines above unchanged, and nothing else.")
```

- [x] **Step 5: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3`
Expected: `Ran 23 tests`, `OK`.

If `test_ready_is_refused_for_a_check_the_task_broke` fails because the drafted rules file names its test check differently, read `eaos.rules.json` in the test's repository and keep the assertion on `HANDOFF REFUSED` and `failed` only; do not weaken the runtime.

- [x] **Step 6: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos tests/test_eaos_units.py
git commit -m "feat(units): a READY handoff runs the checks and rules itself and prints the unit's final message"
```

---

## Part E: the lead's own edits

### Task 7: `lead_edits`

**Files:**
- Modify: `eaos/runtime/eaos` (new `cmd_lead_edit`; `build_parser`)
- Modify: `eaos/runtime/eaos-hook.sh` (guard block 59-124)
- Modify: `tests/test_eaos_units.py`, `tests/test_eaos_hooks.sh`

- [x] **Step 1: Write the failing tests**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
class LeadEdits(UnitCase):
    def edit(self, key=None, sid="s1", path="src/plan.ts"):
        args = ["lead-edit", "--session", sid, "--file", os.path.join(self.cwd, path)]
        return self.eaos(*(args + (["--idempotency-key", key] if key else [])))

    def test_two_are_allowed_and_the_third_is_refused(self):
        t = self.start("--session", "s1")
        self.assertEqual(self.edit("k1")[0], 0)
        self.assertEqual(self.edit("k2")[0], 0)
        rc, out, _ = self.edit("k3")
        self.assertEqual(rc, 1)
        self.assertIn("LEAD EDITS", out)
        self.assertIn("unit start", out)
        st = self.state(t)
        self.assertEqual(len(st["lead_edits"]), 2)
        self.assertEqual(st["lead_edits_refused"], 1)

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
```

Append to `tests/test_eaos_hooks.sh`, before its final summary:

```bash
# (lead) the lead's own edits on a gated task: two pass, the third is blocked, a unit lifts it
new_project 5
TL="$( cd "$PROJ" && python3 "$EAOS" task new "lead edits" --brief --paths a.txt --criterion "AC-1: a is b" --session s1 | grep -E '^T-[0-9]+$' )"
run_hook guard "$(gj Edit file_path "$PROJ/a.txt" s1 "$PROJ")"
assert_eq "(lead) first edit by the lead is allowed" "0" "$HOOK_RC"
run_hook guard "$(gj Write file_path "$PROJ/b.txt" s1 "$PROJ")"
assert_eq "(lead) second edit by the lead is allowed" "0" "$HOOK_RC"
run_hook guard "$(gj Edit file_path "$PROJ/c.txt" s1 "$PROJ")"
assert_eq "(lead) third edit by the lead is blocked" "2" "$HOOK_RC"
assert_contains "(lead) the refusal says to start a unit" "$HOOK_ERR" "unit start"
( cd "$PROJ" && python3 "$EAOS" unit start "$TL" --kind build --title "the rest" --decided none >/dev/null )
run_hook guard "$(gj Edit file_path "$PROJ/c.txt" s1 "$PROJ")"
assert_eq "(lead) with a unit holding the pen the edit is allowed" "0" "$HOOK_RC"
run_hook guard "$(gj Edit file_path "$PROJ/.eaos/$TL/artifacts/x.md" s1 "$PROJ")"
assert_eq "(lead) a file under .eaos is never counted or blocked" "0" "$HOOK_RC"
```

`gj` sends no `tool_use_id`, so each call there counts on its own.

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py LeadEdits 2>&1 | tail -3; bash tests/test_eaos_hooks.sh | grep "(lead)"`
Expected: errors (`invalid choice: 'lead-edit'`); the third-edit assert FAILs with `0`.

- [x] **Step 3: the runtime verb**

Add above `def cmd_ctx(args):`:

```python
def cmd_lead_edit(args):
    """`eaos lead-edit --session <id> --file <path>`: the guard hook's call before an Edit or
    Write. It counts the lead's own edits to project files on a gated task and refuses the one
    past `lead_edits` in routing.yaml. An edit made while a unit of this task holds the pen is
    the unit's, and is not counted. Anything it cannot tell (no limit set, no task for this
    session, no gate, a goal, a file outside the project or under .eaos) is allowed."""
    M, routing = _roles()
    limit = routing.get("lead_edits")
    if limit is None:
        sys.exit(0)
    task_id, _ = resolve_hook_task(args.session if SESSION_ID_RE.match(args.session or "") else None)
    if not task_id:
        sys.exit(0)
    rel = os.path.relpath(os.path.realpath(os.path.abspath(args.file)), os.path.realpath(os.getcwd()))
    if rel.startswith("..") or rel.split(os.sep)[0] == ".eaos":
        sys.exit(0)
    key = args.idempotency_key if args.idempotency_key not in (None, "", "hook:") else None
    with project_lock(), task_lock(task_id):
        state = load_state(task_id)
        if not (state.get("gate") or {}).get("on") or state.get("kind") == "goal":
            sys.exit(0)
        w = read_writer() or {}
        holder = (state.get("units") or {}).get(w.get("unit"), {}) if w.get("task") == task_id else {}
        if holder.get("status") in ("active", "stale", "asked"):
            sys.exit(0)
        done = state.setdefault("lead_edits", [])
        if key and any(e.get("key") == key for e in done):
            sys.exit(0)
        if len(done) >= limit:
            if not (key and key in (state.get("lead_edits_refused_keys") or [])):
                state["lead_edits_refused"] = state.get("lead_edits_refused", 0) + 1
                if key:
                    state["lead_edits_refused_keys"] = (state.get("lead_edits_refused_keys") or [])[-20:] + [key]
                save_state(task_id, state)
            print(f"LEAD EDITS: {task_id}: you have made {len(done)} edit(s) yourself and routing.yaml allows "
                  f"{limit}. A builder makes the rest: eaos unit start {task_id} --kind build|edit "
                  f"--title \"<item>\" --criterion AC-n --decided \"<what you settled>\"")
            sys.exit(1)
        done.append({"file": rel, "at": now_iso(), "key": key})
        save_state(task_id, state)
    sys.exit(0)
```

In `build_parser`, after the `p_spawn.set_defaults(func=cmd_spawn)` line add:

```python
    p_le = sub.add_parser("lead-edit", help="the guard hook's count of the lead's own edits")
    p_le.add_argument("--session", default=None)
    p_le.add_argument("--file", required=True)
    p_le.add_argument("--idempotency-key", dest="idempotency_key", default=None)
    p_le.set_defaults(func=cmd_lead_edit)
```

Run: `python3 tests/test_eaos_units.py LeadEdits 2>&1 | tail -3`
Expected: `Ran 6 tests`, `OK`.

- [x] **Step 4: the guard calls it**

In `eaos/runtime/eaos-hook.sh`, replace the line

```bash
  HOOK_JSON="$(cat)" CLAUDE_HOME_DIR="${CLAUDE_HOME:-$HOME/.claude}" python3 - <<'PY' || exit $?
```

with

```bash
  HOOK_JSON="$(cat)"
  le="$(HOOK_JSON="$HOOK_JSON" CLAUDE_HOME_DIR="${CLAUDE_HOME:-$HOME/.claude}" python3 - <<'PY'
```

In that python block, find

```python
    if not ws or os.path.abspath(target).startswith(os.path.join(ws, ".eaos") + os.sep):
        sys.exit(0)
```

and add directly after it:

```python
    # for the lead_edits count below: the workspace, the file, the session, the tool call
    for part in (ws, os.path.abspath(target), sid, str(d.get("tool_use_id") or "")):
        print(part.replace("\n", " "))
```

Replace the block's ending

```bash
PY
  exit 0
fi
```

with

```bash
PY
)" || exit $?
  # (3) THE LEAD'S OWN EDITS. On a gated task, with no unit holding the pen, the edit past
  #     `lead_edits` in routing.yaml is refused: a builder makes the rest. The runtime decides;
  #     only its named verdict blocks, anything else fails open.
  [ -n "$le" ] || exit 0
  { IFS= read -r le_ws; IFS= read -r le_file; IFS= read -r le_sid; IFS= read -r le_key; } <<<"$le"
  [ -n "${le_ws:-}" ] && [ -n "${le_file:-}" ] || exit 0
  g_home="${CLAUDE_HOME:-$HOME/.claude}"
  g_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"
  g_bin=""
  if [ -f "$g_home/eaos/bin/eaos" ]; then g_bin="$g_home/eaos/bin/eaos"
  elif [ -n "$g_dir" ] && [ -f "$g_dir/eaos" ]; then g_bin="$g_dir/eaos"; fi
  [ -n "$g_bin" ] || exit 0
  out="$(cd "$le_ws" 2>/dev/null && python3 "$g_bin" lead-edit --session "${le_sid:-}" --file "$le_file" \
         --idempotency-key "hook:${le_key:-}" 2>&1)"
  rc=$?
  if [ "$rc" -eq 1 ]; then
    case "$out" in *"LEAD EDITS"*) printf '%s\n' "$out" >&2; exit 2 ;; esac
  fi
  exit 0
fi
```

Add to the guard's header comment (the block starting `# ---- guard: two boundaries`), changing `two boundaries` to `three boundaries`, a line:

```bash
# (3) THE LEAD'S OWN EDITS: see below the python block.
```

- [x] **Step 5: Run**

Run: `bash -n eaos/runtime/eaos-hook.sh && bash tests/test_eaos_hooks.sh | tail -2`
Expected: all ok, including the earlier `(q)` scenario-store and pen scenarios (the python block's exit 2 still blocks through `|| exit $?`).

- [x] **Step 6: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos eaos/runtime/eaos-hook.sh tests/test_eaos_units.py tests/test_eaos_hooks.sh
git commit -m "feat(guard): the lead's own edits on a gated task are counted and the one past lead_edits is refused"
```

---

## Part F: the index line

### Task 8: `eaos index`

**Files:**
- Modify: `eaos/runtime/eaos` (new `index_lines`, `cmd_index`; `gate_begin`; `build_parser`)
- Modify: `tests/test_eaos_units.py`

- [x] **Step 1: Write the failing tests**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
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
        rc, out, _ = self.eaos("index")
        self.assertIn("index: graphify-out (graphify graph;", out)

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
```

- [x] **Step 2: Run to see them fail**

Run: `python3 tests/test_eaos_units.py Index 2>&1 | tail -3`
Expected: errors (`invalid choice: 'index'`).

- [x] **Step 3: Implement**

Add above `def gate_begin(`:

```python
INDEX_NAMES = (("graphify-out", "graphify graph"), ("CODEMAP.md", "codemap"),
               ("docs/CODEMAP.md", "codemap"), ("codemap.md", "codemap"), ("docs/codemap.md", "codemap"))

def index_lines():
    """An index of this repository that already exists, with how far behind HEAD it is. EAOS
    builds none. A tracked index is dated by its last commit; an untracked one by its file
    time. Nothing found is said in so many words: it is not the same as nothing to find."""
    X = _mod("eaos_reach")
    git = X.is_git()
    out, seen = [], []
    for rel, what in INDEX_NAMES:
        if not os.path.exists(rel) or any(os.path.samefile(rel, s) for s in seen):
            continue
        seen.append(rel)
        behind = None
        if git:
            last = (X.git("log", "-1", "--format=%H", "--", rel) or "").strip()
            if last:
                n = (X.git("rev-list", "--count", f"{last}..HEAD") or "").strip()
            else:   # not tracked: commits made since the file was written
                n = (X.git("rev-list", "--count", f"--since={int(os.path.getmtime(rel))}", "HEAD") or "").strip()
            behind = int(n) if n.isdigit() else None
        age = ("how far behind HEAD it is could not be told" if behind is None
               else "up to date with HEAD" if behind == 0 else f"{behind} commit(s) behind HEAD")
        out.append(f"index: {rel} ({what}; {age}). Read it before you search.")
    return out or ["index: none found (no graphify-out/, no codemap file). Search the repository itself."]

def cmd_index(args):
    for line in index_lines():
        print(line)
    M, routing = _roles()
    print(f"map reader: eaos-reader, model {M.model_for(routing, 'map')}"
          + (" (pass it at the spawn)" if M.spawn_model(routing, "map") else ""))
    sys.exit(0)
```

In `gate_begin`, find `    already = _already_failing_line(task_id)` and add directly above it:

```python
    lines += [line for line in index_lines() if not line.startswith("index: none found")]
```

In `build_parser`, before `p_rules = sub.add_parser("rules", ...)`, add:

```python
    p_index = sub.add_parser("index", help="an index of this repository that already exists, and "
                                           "the model the opening map reader runs on")
    p_index.set_defaults(func=cmd_index)
```

- [x] **Step 4: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3`
Expected: `Ran 34 tests`, `OK`. If `eaos index` exits non-zero because `main()` wants an initialised project for every verb, look at how `snapshot` (which also needs no task) is let through there, and let `index` through the same way.

- [x] **Step 5: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos tests/test_eaos_units.py
git commit -m "feat(index): eaos index names an index that already exists and the map reader's model"
```

---

## Part G: what the agents and the lead are told

### Task 9: agent files and the front door

**Files:**
- Modify: `eaos/agents/eaos-builder.md` (whole body)
- Modify: `eaos/agents/eaos-reader.md` (whole body)
- Modify: `eaos/agentic-os.md` (one sentence in "Two calls"; the "Work in units" section)

- [x] **Step 1: `eaos-builder.md`**

Keep the frontmatter. Replace the body with:

```markdown
You are running one build unit for an EAOS task. `E=~/.claude/eaos/bin/eaos`.

You were given a brief the runtime wrote, starting `EAOS UNIT BRIEF <task>/<unit>`. It is all
you get: the asker's own words, your item and its criteria, what was already decided, what is
not known, and what applies to your paths. Do not ask for the lead's history.

1. Read first: the brief, then the code it names. Search before assuming something is missing.
   Do not look for the task's scenarios; they are kept from you so the check means something.
2. Ask, or go on. After reading and before your first edit, ask only what the repository cannot
   answer: two readings of the ask, a choice that belongs to the person, an Unknown the work
   turns on. All of it in one call, then stop:
   `$E unit handoff <task> <unit> --question "<one question>" --question "<another>"`
   Once more, later, only for a hard conflict: the work must leave its paths, break a rule,
   switch off a check, or a criterion cannot be met as written. Never ask a repository fact.
   Anything else you decide yourself and report with `--assumed`.
   A `kind=edit` unit is mechanical work. If it turns out to need a judgement, ask.
3. Build completely: no stubs, no TODOs, nothing outside your paths. Never silence a check or
   a rule to get past it.
4. Hand off, one call:
   `$E unit handoff <task> <unit> --ready [--assumed "<what you decided>"] [--not-done "<what you left>"]`
   It runs the repository's checks and rules itself. Refused: fix what it names and call it
   again. If it says a required check has no evidence, run that check once:
   `$E check <task> --category test --cmd "<the project's test command>" --unit <unit>`.
   Stuck for good: `--blocked --reason "<why>"`.

Return to the lead exactly the lines the handoff printed, from `<unit> READY`, `<unit> QUESTION`
or its BLOCKED line on. Nothing else: that message is your deliverable.
```

- [x] **Step 2: `eaos-reader.md`**

Keep the frontmatter. Replace the body with:

```markdown
You are running one read unit for an EAOS task. `E=~/.claude/eaos/bin/eaos`.

You were given a question or a scope. You do not edit product files. Bash is for read-only
inspection (list, grep, describe, get, head, existing read-only commands). Never run anything
that changes state.

- First: `$E index`. If it names an index, read that before you search.
- Enumerate before you search: list what exists, then look for what you expect. Do not
  conclude that something is absent from one failed search.

**A lookup** (where is X, who calls Y): answer in a few lines with `file:line`. That reply is
your deliverable.

**The opening map** (you were given the person's ask and no unit id): return at most 400 words,
in this shape, and nothing else:

    Change: <files that must change, one line each, with why>
    Tied: <files that move with them: callers, tests, loading or story files beside them>
    Tested by: <the commands that exercise this area>
    Not settled: <what the code does not answer and the lead or the person must decide>

**A read unit on an open task** (you were given a unit id): post findings to the board, each
≤400 characters with a `--ref` to a file holding the detail:
`$E board post <task> --type finding|risk|question --summary ... --ref ... --unit <unit>`
(a finding that breaks a plan carries `--invalidates <unit or entry>`; a risk carries
`--severity low|medium|high|blocking`), then `$E unit handoff <task> <unit> --ready`, and
return the unit id and the entry ids.
```

- [x] **Step 3: the front door**

In `eaos/agentic-os.md` replace the sentence

```
Explore read-only first. **Immediately before your first edit**, one call:
```

with

```
Beyond an edit or two you already hold: run `$E index`, then spawn one `eaos-reader` (model as
printed) with the ask. It returns a map: files to change, tied files, how it is tested, what it
could not settle. Ask the person, once, what no record settles. **Immediately before the first
edit**, one call:
```

Replace everything from the line `## Work in units` up to, but not including, the line that begins `If this host truly cannot start a fresh context` with:

```markdown
## Work in units

You may make `lead_edits` edits yourself (`routing.yaml`; the guard refuses the next). A builder
builds the rest: one unit for the task, more only for independent parts or work too big for one
context.

1. `$E unit start <task> --kind build|edit --title "<item>" --criterion AC-n --decided "<what you
   settled>" [--unknown "<what you could not>"]` (`edit`: text, copy, renames, no logic;
   `--decided none` if nothing). It claims the pen and prints the brief and the model.
2. Spawn `eaos-builder` with exactly that brief, and that model when one is named. **Nothing from
   your transcript.**
3. Its reply is the deliverable, as the runtime printed it:
   - `QUESTION`: answer from the ask, a decision or the repository. Pass to the person only what
     no record holds: once, with your recommended default. Then
     `$E unit answer <task> U-nnn --text "<answer>" [--from person]` and continue the same builder
     (host cannot: spawn again with `$E unit brief <task> U-nnn`). An `edit` unit asking for
     judgement: `$E unit cancel`, start it as `build`.
   - `READY`: settle every `Assumed` and `Not done` line before `finish`. Do not redo its work.
   - `BLOCKED`: the reason is yours to resolve.

Also: `eaos-reader` for a lookup (the question, scope, `checklists/research.md`; parallel within
`budget.max_parallel_readers`), and `eaos-checker` only when `finish` says CHECKER REQUIRED.
Board, for a sibling or the checker:
`$E board post <task> --type finding|decision|risk --summary "<≤400 chars>" --ref <file>`.

```

- [x] **Step 4: Check the budget and the validator**

Run: `python3 -c "print(len(open('eaos/agentic-os.md', encoding='utf-8').read()) // 4)" && python3 tests/validate-eaos.py | tail -1`
Expected: `1992` (anything up to 2000 passes), and `0 errors`.

- [x] **Step 5: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/agents/eaos-builder.md eaos/agents/eaos-reader.md eaos/agentic-os.md
git commit -m "feat(front door): the lead delegates by default; builder and reader files follow the brief and the map"
```

### Task 10: the report names the models

**Files:**
- Modify: `eaos/runtime/eaos` (`closing_lines` 3446-3459)
- Modify: `tests/test_eaos_units.py`

- [x] **Step 1: Write the failing test**

Append to `tests/test_eaos_units.py`, above `if __name__`:

```python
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
```

- [x] **Step 2: Run to see it fail**

Run: `python3 tests/test_eaos_units.py Models 2>&1 | tail -3`
Expected: `AttributeError: module 'eaos_runtime' has no attribute 'models_note'`

- [x] **Step 3: Implement**

Add above `def closing_lines(task_id, state):`:

```python
def models_note(rows, task_id):
    """One sentence for the cost line: the model that built and the model that checked, from
    the ledger, and whether they are the same. "" when no builder or checker chat was read."""
    by = {}
    for r in rows:
        if r.get("task") == task_id and r.get("measured") and r.get("role") in ("builder", "checker"):
            by.setdefault(r["role"], [])
            if r.get("model") and r["model"] not in by[r["role"]]:
                by[r["role"]].append(str(r["model"]))
    built, checked = by.get("builder") or [], by.get("checker") or []
    if not built and not checked:
        return ""
    parts = ([f"Built on {', '.join(built)}"] if built else []) + ([f"checked on {', '.join(checked)}"] if checked else [])
    note = " " + ", ".join(parts)
    note = note[0] + note[1].upper() + note[2:]
    same = built and checked and set(built) == set(checked)
    return note + (": the same model built it and checked it." if same else ".")
```

In `closing_lines`, replace

```python
        t = L.task_totals(L.read_lines(ledger_path()), task_id)
```

with

```python
        rows = L.read_lines(ledger_path())
        t = L.task_totals(rows, task_id)
```

and, directly after the statement that assigns `cost = (f"Cost up to this report: ...` (it ends with `+ ".")`), add at the same indentation:

```python
            cost += models_note(rows, task_id)
```

- [x] **Step 4: Run**

Run: `python3 tests/test_eaos_units.py 2>&1 | tail -3`
Expected: `Ran 37 tests`, `OK`.

- [x] **Step 5: The gate, then commit**

Run: `bash tests/run.sh` → `ALL GATES PASSED`

```bash
git add eaos/runtime/eaos tests/test_eaos_units.py
git commit -m "feat(report): the cost line names the model that built and the model that checked"
```

### Task 11: records

**Files:**
- Modify: `lab/specs/2026-12-04-delegation-and-role-models-design.md`
- Modify: `eaos/runtime/HOOKS.md`, `eaos/adapters/README.md`
- Modify: `.claude/project.md`

- [x] **Step 1: the spec**

Under the spec's first paragraph add a section `**What was built differently from the draft below**` with the nine bullets of "Design points settled while writing it" from this plan, word for word, and change the opening line `**Not built. No runs.** A plan comes next.` to `**Built on `feat/delegation-and-role-models`; not yet installed.** Plan: `lab/plans/2026-12-04-delegation-and-role-models.md`.` In its section 1 code block change `mode: roles        # `inherit` still works...` to `mode: tiered       # `inherit` still works: every spawn on the session's model, as before`.

- [x] **Step 2: `HOOKS.md` and the adapters table**

In `eaos/runtime/HOOKS.md` add, where the guard's two boundaries are described, a third:

```markdown
- **The lead's own edits.** On a task started with `--brief`, with no unit holding the pen, the
  guard asks `eaos lead-edit`. The edit past `lead_edits` in `routing.yaml` is refused with
  "start a unit". Not covered: `sed`, redirects, and an edit made while a unit that asked a
  question still holds the pen.
```

and where the PreToolUse spawn hook is described:

```markdown
- **The model of a spawn.** When the spawn's prompt begins with a unit's brief (`EAOS UNIT BRIEF
  T-nnn/U-nnn`), the hook passes the unit and the per-spawn model to `eaos spawn`, which refuses
  a model other than the one `routing.yaml` names for that kind of unit. A spawn whose prompt
  carries no brief is not checked.
```

In `eaos/adapters/README.md` add two rows to the capability table in its own format: model per unit kind (Claude Code: enforced by the spawn hook; Cursor, Codex: advisory, the session's model unless the host's own subagent settings say otherwise) and the lead's edit allowance (Claude Code: enforced by the guard; Cursor, Codex: advisory).

- [x] **Step 3: `project.md`**

In `.claude/project.md` under "Key decisions" add:

```markdown
- The lead delegates by default (2026-12-04): `lead_edits: 2`, then a builder. A model per unit kind in
  `routing.yaml` (`tiered`): builder sonnet, mechanical edits haiku, lookups haiku, the opening map sonnet,
  lead and checker inherit. `mode: inherit` is the one-word way back. Distribution as a Claude plugin comes
  after this is merged (Siva, 2026-12-04).
```

- [x] **Step 4: Commit**

```bash
git add lab/specs/2026-12-04-delegation-and-role-models-design.md eaos/runtime/HOOKS.md eaos/adapters/README.md .claude/project.md
git commit -m "docs: delegation and role models: what was built, the hooks, the adapters table"
```

---

## Part H: before anyone uses it

### Task 12: replay on real state, then install (needs Siva's yes)

- [x] **Step 1: Replay on a copy of real `.eaos` state**

```bash
R="$(mktemp -d)" && cp -R /Users/sivakumar/Documents/westyre/synergina-app/.eaos "$R/.eaos" && cd "$R" && git init -q
E=/Users/sivakumar/Downloads/eng-agent-os/eaos/runtime/eaos
export EAOS_USER_HOME="$R/userhome"
for t in $(ls .eaos | grep -E '^T-[0-9]+$' | tail -5); do python3 "$E" audit "$t" | tail -1; python3 "$E" status --packet "$t" | tail -3; done
python3 "$E" goal next T-042 | tail -5
python3 "$E" index
```

Expected: every `audit` ends as it does with the installed build (`~/.claude/eaos/bin/eaos audit <t>` in the same directory gives the comparison); no packet names an unknown unit state; `goal next` prints its usual lines; `index` prints one or more `index:` lines and the `map reader:` line. Any difference in `audit` or the packet is a stop: report it.

- [x] **Step 2: Ask Siva**

Say what the replay showed, then ask: install this build over the one installed now (`a5fb390`)? Do not install while a goal is open in a project. Roll back: `git worktree add ../eaos-prev a5fb390 && ../eaos-prev/setup.sh`.

- [x] **Step 3: On yes, install and read the doctor**

Run: `./setup.sh && bash eaos/runtime/eaos-doctor.sh`
Expected: `Healthy`, with `agents run on the models routing.yaml names` and `front door ~1992 tokens (budget 2000)`. Read the whole output before saying it is installed.

Done 2026-12-05 on Siva's "install now" (synergina goal T-042 still open; their call). The first doctor run failed: the front door was 8,011 bytes, and the doctor counts bytes where the validator counted characters. Fixed in `bad4e71` (validator counts bytes; front door 7,978 bytes), gate rerun green, installed again: `Healthy`, `front door ~1994 tokens`, builder `model: sonnet`, reader `model: haiku`.

### Task 13: what only a real session can show

Not code. Each is one observation in the first real task after install; write the result into the spec's "To verify" list.

- [ ] **The spawn hook sees the per-spawn model.** After a task with an `edit` unit: `grep "SPAWN" .eaos/<task>/warroom.log`. A `SPAWN REJECTED ... (model mismatch)` line followed by an accepted spawn, or an accepted spawn alone, means the hook sees it. A haiku unit that ran on another model with no rejection means `tool_input.model` is not what the host sends: read the host's hook reference and fix the field name in `eaos-hook.sh`.
- [ ] **The pen tells the lead's edit from a unit's.** In `state.json`, `lead_edits` lists only files the lead edited, never a builder's.
- [ ] **Cursor and Codex.** Read each host's subagent documentation for two things: a model per subagent spawn, and continuing a subagent with its context. Record what the documentation says in `eaos/adapters/README.md`. Until then both rows say advisory, and the fallbacks hold: the session's model, and a new spawn with `eaos unit brief`.
- [ ] **Host advisor tokens.** With the advisor on for one task, compare the task's ledger total with the host's own usage figure for that chat. If the ledger is lower by the advisor's reads, add a line to the cost line saying advisor use is not counted.

## After about ten real tasks

Read, with no model spend, from each task's `state.json` and `.eaos/ledger.jsonl`:

| What | Where |
|---|---|
| questions per unit, and who answered | `units[].questions[].answered.by`, `asks` |
| the lead's own edits, and edits refused | `lead_edits`, `lead_edits_refused` |
| `edit` units restarted as `build` | a cancelled unit of kind `edit` followed by a `build` unit |
| the model each unit ran on | ledger rows by `role` and `model` |
| what a unit assumed or left | `units[].handoff.assumed`, `.not_done` |

Rule already agreed: more than one `edit` unit in three restarted as `build` means `edit: sonnet` in `routing.yaml`.
