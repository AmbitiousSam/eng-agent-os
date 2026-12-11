#!/usr/bin/env python3
"""price.py — re-price floor runs from their transcripts, cache counted, at no new spend.

Usage: price.py [--json] [<task>-<arm> ...]

Reads each run's sessions from $FLOOR_ROOT/meta/<task>-<arm>/measure.json (default ~/.eaos-floor),
the host's transcripts for those sessions and their unit transcripts, and routing.yaml's price
table. Each response is priced on its own model, with 1h and 5m cache writes apart. Tokens are
counted as measure.py counts them (lead sessions merged and deduped by message id, one transcript
per unit). A response whose model has no price row, that ran in fast mode or US-only inference,
or that is past a model's `up_to` prompt size is not priced: its tokens are counted apart and the
run has no dollar total, never a guess. Prints counts and dollars only, never conversation content.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(HERE, "..", "..", "eaos", "runtime")
sys.path.insert(0, HERE)
sys.path.insert(0, RUNTIME)
import eaos_ledger as L  # noqa: E402
import eaos_roles as R  # noqa: E402
import measure as M  # noqa: E402

RUNS = ["F1-bare-p1", "F1-bare", "F1-eaos", "F2-bare-p1", "F2-bare", "F2-eaos",
        "F1-bare-lean", "F1-eaos13-lean", "F1-eaos14-lean", "F1-eaos15-lean", "F1-eaosrun-lean",
        "F2-bare-lean", "F2-eaos13-lean", "F2-eaos14-lean", "F2-eaosrun-lean", "F2-eaosrun2-lean"]
USAGE = (("in", "input_tokens"), ("out", "output_tokens"),
         ("cache_read", "cache_read_input_tokens"), ("cache_create", "cache_creation_input_tokens"))
KEPT = ("in", "out", "cache_read", "cache_create", "cache_1h", "dear")


def prices_from(path=os.path.join(RUNTIME, "routing.yaml")):
    """routing.yaml's price table as {model id: row}, as the runtime reads it."""
    p = R.read(path).get("prices") or {}
    return p.get("models") or {}


def responses(paths, unit=False):
    """One row per model response over the given transcripts, deduped by message id the way
    eaos_ledger.summarize does it (a field's largest value wins; sidechain entries skipped for a
    lead; <synthetic> skipped). Rows keep their own model."""
    by_id, order = {}, []
    for path in paths:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(d, dict) or d.get("type") != "assistant":
                    continue
                if not unit and d.get("isSidechain"):
                    continue
                m = d.get("message")
                if not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
                    continue
                if m.get("model") == "<synthetic>":
                    continue
                rid = m.get("id") or d.get("uuid")
                if not isinstance(rid, str):
                    continue
                u = m["usage"]
                cur = {k: L._num(u.get(src)) for k, src in USAGE}
                cc = u.get("cache_creation")
                cur["cache_1h"] = min(cur["cache_create"], L._num(cc.get("ephemeral_1h_input_tokens"))) \
                    if isinstance(cc, dict) else 0
                cur["dear"] = 1 if u.get("speed") == "fast" or u.get("inference_geo") == "us" else 0
                row = by_id.get(rid)
                if row is None:
                    model = m.get("model")
                    by_id[rid] = dict(cur, model=model if isinstance(model, str) and model else "?")
                    order.append(rid)
                else:
                    for k in KEPT:
                        row[k] = max(row[k], cur[k])
    return [by_id[i] for i in order]


def tokens(r):
    return r["in"] + r["out"] + r["cache_read"] + r["cache_create"]


def price_response(r, prices):
    """(dollars, None) for one response, or (None, why) when it cannot be priced."""
    p = L.price_of(prices, r["model"])
    if p is None:
        return None, f"{r['model']} has no price in routing.yaml"
    if r.get("dear"):
        return None, f"{r['model']} ran in fast mode or with US-only inference"
    prompt = r["in"] + r["cache_read"] + r["cache_create"]
    if p.get("up_to") and prompt > p["up_to"]:
        return None, f"{r['model']} had a prompt over {p['up_to']} tokens"
    h1 = min(r["cache_create"], r.get("cache_1h") or 0)
    return (r["in"] * p["in"] + r["out"] * p["out"] + r["cache_read"] * p["read"]
            + (r["cache_create"] - h1) * p["write_5m"] + h1 * p["write_1h"]) / 1e6, None


def find_transcript(session, config=None):
    base = config or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    hits = sorted(glob.glob(os.path.join(base, "projects", "*", session + ".jsonl")))
    return hits[0] if hits else None


def host_usd(meta):
    """The host's own price for a run: each session's turns carry a running total_cost_usd, so a
    session's figure is its largest, summed over sessions. None when no turn had one."""
    best = {}
    for t in sorted(glob.glob(os.path.join(meta, "turn-*.json"))):
        try:
            with open(t, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        usd = d.get("total_cost_usd") if isinstance(d, dict) else None
        if isinstance(usd, (int, float)) and not isinstance(usd, bool):
            sid = d.get("session_id") or t
            best[sid] = max(best.get(sid, 0.0), float(usd))
    return sum(best.values()) if best else None


def price_run(task, arm, prices, root=None, config=None):
    root = root or os.environ.get("FLOOR_ROOT") or os.path.expanduser("~/.eaos-floor")
    with open(os.path.join(root, "meta", f"{task}-{arm}", "measure.json"), encoding="utf-8") as f:
        meas = json.load(f)
    leads = [p for p in (find_transcript(s, config) for s in meas.get("sessions") or []) if p]
    if not leads:
        raise FileNotFoundError(f"no transcript found for {task}-{arm}")
    lead = responses(leads)
    units = [responses([u], unit=True) for u in M.unit_files(leads)]
    # A run kept as it stood before its session was resumed (the *-p1 runs) shares its transcript
    # with the later run: keep the lead responses measure.py counted then, and no units if it had none.
    kept = (meas.get("lead") or {}).get("responses")
    cut = isinstance(kept, int) and 0 < kept < len(lead)
    if cut:
        lead = lead[:kept]
        if meas.get("unit_count") == 0:
            units = []
    groups = [("lead", lead)] + [("unit", rows) for rows in units]
    out = {"run": f"{task}-{arm}", "tokens": 0, "lead_usd": 0.0, "unit_usd": 0.0,
           "unpriced_tokens": 0, "why": [], "unknown_models": [], "models": {},
           "read": 0, "input": 0, "responses": 0, "cut": cut}
    for side, rows in groups:
        for r in rows:
            n = tokens(r)
            out["tokens"] += n
            out["responses"] += 1
            out["read"] += r["cache_read"]
            out["input"] += r["in"] + r["cache_read"] + r["cache_create"]
            out["models"][r["model"]] = out["models"].get(r["model"], 0) + n
            usd, why = price_response(r, prices)
            if usd is None:
                out["unpriced_tokens"] += n
                if why not in out["why"]:
                    out["why"].append(why)
                if L.price_of(prices, r["model"]) is None and r["model"] not in out["unknown_models"]:
                    out["unknown_models"].append(r["model"])
                continue
            out[side + "_usd"] += usd
    out["priced_usd"] = out["lead_usd"] + out["unit_usd"]
    out["usd"] = out["priced_usd"] if not out["unpriced_tokens"] else None
    out["hit"] = out["read"] / out["input"] if out["input"] else None
    out["measure_tokens"] = meas.get("total_tokens")
    out["matches_measure"] = out["tokens"] == meas.get("total_tokens")
    out["host_usd"] = host_usd(os.path.join(root, "meta", f"{task}-{arm}"))
    return out


def table(rows):
    lines = ["| Run | Tokens | measure.py | Dollars | Hit rate | Lead $ | Unit $ | Unpriced tokens | Host's $ |",
             "|---|---|---|---|---|---|---|---|---|"]
    for o in rows:
        usd = f"${o['usd']:.2f}" if o["usd"] is not None else f"not priced (${o['priced_usd']:.2f} priced)"
        hit = f"{o['hit'] * 100:.1f}%" if o["hit"] is not None else "-"
        lines.append(f"| {o['run']} | {o['tokens']:,} | {'same' if o['matches_measure'] else o['measure_tokens']} "
                     f"| {usd} | {hit} | ${o['lead_usd']:.2f} | ${o['unit_usd']:.2f} | {o['unpriced_tokens']:,} "
                     f"| {'-' if o['host_usd'] is None else '$%.2f' % o['host_usd']} |")
    return "\n".join(lines)


def main(argv):
    as_json = "--json" in argv
    runs = [a for a in argv if a != "--json"] or RUNS
    prices = prices_from()
    if not prices:
        sys.exit("routing.yaml has no price table that could be read")
    rows = []
    for name in runs:
        task, _, arm = name.partition("-")
        try:
            rows.append(price_run(task, arm, prices))
        except (OSError, ValueError) as e:
            print(f"{name}: not priced ({e})", file=sys.stderr)
    print(json.dumps(rows, indent=2, sort_keys=True) if as_json else table(rows))
    for o in rows:
        if o["why"]:
            print(f"{o['run']}: " + "; ".join(o["why"]), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
