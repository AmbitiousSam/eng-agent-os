#!/usr/bin/env python3
"""eaos_roles.py: which model each kind of unit runs on, read from routing.yaml.

Pure: no state, no git, no third-party YAML. It reads four things from the file and nothing
else: the `models:` block (`mode`, `order`: the model names, cheapest first, and under `roles:`
one model per unit kind), the top-level `lead_edits:` number, the top-level `delegate:` word
(tier, always, never) and the `prices:` table (dollars per million tokens, one model id a line;
a row with a column missing or not a number is no price, never a guess). A file that is missing or cannot be read is `inherit` with no limit on
the lead's edits: could not look is never "tiered".
"""
import os

KINDS = ("build", "edit", "read", "map", "check")
AGENT_FOR = {"build": "eaos-builder", "edit": "eaos-builder", "read": "eaos-reader",
             "map": "eaos-reader", "check": "eaos-checker"}
# the kind whose model the installer writes into each agent file as its `model:` line
PIN_KIND = {"eaos-builder": "build", "eaos-reader": "read", "eaos-checker": "check"}
INHERIT = "inherit"
DEFAULT_ORDER = ("haiku", "sonnet", "opus", "fable", "mythos")    # cheapest first
DELEGATE = ("tier", "always", "never")
PRICE_COLUMNS = ("in", "out", "read", "write_5m", "write_1h")


def _price_row(val):
    """`{in: 4, out: 20, read: 0.2, write_5m: 5, write_1h: 8}` -> a dict of floats, or None when a
    column is missing or is not a non-negative number. `up_to` (an int) rides along when given."""
    if not (val.startswith("{") and val.endswith("}")):
        return None
    row = {}
    for part in val[1:-1].split(","):
        k, sep, v = part.partition(":")
        if not sep:
            return None
        try:
            row[k.strip()] = float(v.strip().strip("'\""))
        except ValueError:
            return None
    if any(c not in row or row[c] < 0 or row[c] != row[c] for c in PRICE_COLUMNS):
        return None
    out = {c: row[c] for c in PRICE_COLUMNS}
    if "up_to" in row and row["up_to"] > 0:
        out["up_to"] = int(row["up_to"])
    return out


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
    out = {"mode": INHERIT, "roles": {}, "lead_edits": None, "order": list(DEFAULT_ORDER), "delegate": "tier",
           "prices": {"models": {}, "source": None, "as_of": None}}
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
            elif key == "delegate" and val.lower() in DELEGATE:
                out["delegate"] = val.lower()
        elif top == "models" and indent == 2:
            sub = key if not val else None
            if key == "mode" and val:
                out["mode"] = val
            elif key == "order" and val:
                names = [n.strip().strip("'\"").lower() for n in val.strip("[]").split(",")]
                out["order"] = [n for n in names if n] or list(DEFAULT_ORDER)
        elif top == "models" and sub == "roles" and indent == 4 and val:
            out["roles"][key] = val
        elif top == "prices" and indent == 2 and val:
            if key in ("source", "as_of"):
                out["prices"][key] = val.strip("'\"")
            else:
                row = _price_row(val)
                if row:
                    out["prices"]["models"][key.strip("'\"")] = row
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


def tier_of(cfg, model):
    """How dear a model is: the index in `order` (cheapest first) of the first name that occurs
    in the model id, case-insensitive (`claude-sonnet-5-5` is sonnet). None when no name does."""
    low = str(model or "").lower()
    for i, name in enumerate(cfg.get("order") or DEFAULT_ORDER):
        if name and name in low:
            return i
    return None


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
    a = "an" if kind[0] in "aeiou" else "a"
    if want == INHERIT:
        return f"{a} {kind} unit runs on the session's model: spawn {AGENT_FOR[kind]} with no model"
    return (f"{a} {kind} unit runs on {want}: spawn {AGENT_FOR[kind]} with model {want} "
            f"(this spawn would run on {runs})")


def unspawnable(cfg):
    """One line per kind that cannot be spawned on its model: under `tiered`, a kind on
    `inherit` whose agent file the installer pins to another kind's model. A spawn with no
    model runs the pin, and the host has no way to pass "inherit" at a spawn."""
    out = []
    for kind in KINDS if cfg.get("mode") == "tiered" else ():
        agent = AGENT_FOR[kind]
        pin = pin_for(cfg, agent)
        if pin and model_for(cfg, kind) == INHERIT:
            out.append(f"routing.models.roles.{kind} is inherit but {agent} is pinned to {pin} "
                       f"(roles.{PIN_KIND[agent]}): set {kind} to a model, or "
                       f"{PIN_KIND[agent]} to inherit")
    return out
