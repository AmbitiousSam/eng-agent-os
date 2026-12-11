#!/usr/bin/env python3
"""eaos_ledger — the token ledger (measure only).

Reads host transcripts and keeps .eaos/ledger.jsonl. Internal: the runtime, the agents and the
lab scripts read it; the human never does. It never blocks anything and never changes task
state. stdlib only.

Transcript layout this relies on (Claude Code, checked on a real session 2026-11-23):
  lead   <projects>/<slug>/<session-id>.jsonl
  units  <projects>/<slug>/<session-id>/subagents/agent-<id>.jsonl, with agent-<id>.meta.json
         beside it ({"agentType", "description", "toolUseId", "spawnDepth"})
An assistant entry carries message.id, message.model and message.usage. One response is written
as several entries that share message.id, so entries are grouped by it and the largest value of
each counter is taken.

A chat is identified by the message.id of its first model response, not by the session file:
resuming a chat writes a new session file that starts with a copy of the old history, with the
same message ids. Every line is keyed by (chat, agent), so a resumed chat is counted once. Limits,
accepted: if a chat is forked and both branches keep going, the task counts the branch that was
recorded last; if a chat returns to an earlier task, that task counts only its latest stretch
(the lines before it were written under another task and are replaced). A chat resumed from a
session that was never readable cannot be recognised as a resume (an unmeasured line carries no
chat id), and the unmeasured flag of a session is not cleared by a later resume under a new
session file.

When the ledger cannot know how a chat's use divides between tasks, the line says
split = "unknown" and the task reports unmeasured; a task's usage is never negative.

One undercount is not flagged, and is accepted: a resumed or forked session file that does not
carry the old file's last responses, and has already grown past the old count when it is first
recorded, loses those missing responses without notice. In the real resumes checked (2026-11-23)
that was one response per resume: four files of one chat, 338 distinct responses, 337 counted.
A fork with a long tail of its own loses that whole tail. Flagging it would need the last
response id on every line; that is left until a number in use is seen to be wrong by more than
this.

Nothing here raises on odd input: a counter that is not a number counts as 0, an entry whose
message id is not a string is skipped, and a ledger row with a wrong-typed key is dropped.
"""
import glob
import json
import os

ROLES = {"eaos-builder": "builder", "eaos-reader": "reader", "eaos-checker": "checker",
         "eaos-foreman": "foreman"}
FIELDS = ("in", "out", "cache_read", "cache_create")
COUNTED = FIELDS + ("responses",)
# Kept for pricing, apart from the token total: cache_1h is the part of cache_create written to the
# 1h cache (dearer than 5m); dear counts responses priced above the list (fast mode, US-only
# inference). A line written before these were kept has neither: its cache writes are not split.
# cache_unsplit is the part of cache_create from responses whose usage did not say how it splits
# (no cache_creation object): those writes are not priced, never taken for 5m ones.
PRICED = ("cache_1h", "dear", "cache_unsplit")
_USAGE = (("in", "input_tokens"), ("out", "output_tokens"),
          ("cache_read", "cache_read_input_tokens"),
          ("cache_create", "cache_creation_input_tokens"))


def _num(v):
    """A counter as an int; anything that is not a finite, non-negative number is 0."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    try:
        return max(0, int(v))
    except (ValueError, OverflowError):
        return 0


def role_of(agent_type):
    if not isinstance(agent_type, str) or not agent_type:
        return "unit"
    return ROLES.get(agent_type, agent_type)


def summarize(path, unit=False):
    """Token summary of one transcript, or None when it holds no model response.

    A lead transcript (unit=False) skips sidechain entries; a unit transcript keeps them.
    """
    by_id, order = {}, []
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
            usage = m["usage"]
            cur = {k: _num(usage.get(src)) for k, src in _USAGE}
            cc = usage.get("cache_creation")
            cur["cache_1h"] = min(cur["cache_create"], _num(cc.get("ephemeral_1h_input_tokens"))) \
                if isinstance(cc, dict) else 0
            cur["cache_unsplit"] = 0 if isinstance(cc, dict) else cur["cache_create"]
            cur["dear"] = 1 if usage.get("speed") == "fast" or usage.get("inference_geo") == "us" else 0
            row = by_id.get(rid)
            if row is None:
                model, at = m.get("model"), d.get("timestamp")
                by_id[rid] = dict(cur, model=model if isinstance(model, str) and model else "?",
                                  at=at if isinstance(at, str) else "")
                order.append(rid)
            else:
                for k in FIELDS + PRICED:
                    row[k] = max(row[k], cur[k])
    if not order:
        return None
    rows = [by_id[i] for i in order]
    ctx = [r["in"] + r["cache_read"] + r["cache_create"] for r in rows]
    models = {}
    for r in rows:
        models[r["model"]] = models.get(r["model"], 0) + 1
    out = {k: sum(r[k] for r in rows) for k in FIELDS}
    out["total"] = sum(out[k] for k in FIELDS)
    out.update({k: sum(r[k] for r in rows) for k in PRICED})
    out.update(first_id=order[0], responses=len(rows), ctx_start=ctx[0], ctx_peak=max(ctx),
               model=max(sorted(models), key=models.get),
               models=models, first_at=rows[0]["at"], last_at=rows[-1]["at"])
    return out


def units_dir(main_transcript):
    """The directory the host keeps a session's unit transcripts under."""
    return os.path.splitext(main_transcript)[0]


def collect(main_transcript):
    """Records for one session: the lead first, then every unit found below it, at any depth."""
    recs = []
    if os.path.isfile(main_transcript):
        lead = summarize(main_transcript)
        if lead:
            recs.append(dict(lead, agent="lead", role="lead"))
    chat = recs[0]["first_id"] if recs else None
    pattern = os.path.join(units_dir(main_transcript), "**", "agent-*.jsonl")
    for p in sorted(glob.glob(pattern, recursive=True)):
        s = summarize(p, unit=True)
        if not s:
            continue
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        if not isinstance(meta, dict):
            meta = {}
        atype = meta.get("agentType") if isinstance(meta.get("agentType"), str) else None
        recs.append(dict(s, agent=os.path.basename(p)[len("agent-"):-len(".jsonl")],
                         role=role_of(atype), agent_type=atype,
                         description=meta.get("description"),
                         tool_use_id=meta.get("toolUseId"), depth=meta.get("spawnDepth")))
    for r in recs:
        r["chat"] = chat
    return recs


def read_lines(ledger_path):
    """Every well-formed line of the ledger, in order. A missing file is an empty ledger."""
    rows = []
    try:
        with open(ledger_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(d, dict):
                    continue
                if any(d.get(k) is not None and not isinstance(d[k], str)
                       for k in ("task", "session", "chat", "agent", "role")):
                    continue
                for k in COUNTED + PRICED:
                    if k in d:
                        d[k] = _num(d[k])
                if "models" in d and not isinstance(d["models"], dict):
                    del d["models"]
                if "base" in d:
                    if isinstance(d["base"], dict):
                        d["base"] = {k: _num(v) for k, v in d["base"].items()}
                    else:
                        del d["base"]
                rows.append(d)
    except OSError:
        pass
    return rows


def _write(ledger_path, lines):
    if not lines:
        return 0
    lead = ""
    try:
        with open(ledger_path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                lead = "\n"   # a write was cut short; keep the new line parseable
    except OSError:
        pass
    with open(ledger_path, "a", encoding="utf-8") as f:
        f.write(lead)
        for line in lines:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    return len(lines)


def append(ledger_path, records, task, session, host="claude-code", now=""):
    """Append one line per record whose numbers changed since the previous line for that agent.
    The previous line is this session's own latest measured line, else the chat's latest.
    Returns the number of lines written."""
    own, chat_last, lead_rows = {}, {}, []
    for row in read_lines(ledger_path):
        if row.get("agent") == "lead" and row.get("session") == session:
            lead_rows.append(row)
        if row.get("measured"):
            key = (row.get("chat") or row.get("session"), row.get("agent"))
            chat_last[key] = row
            if row.get("session") == session:
                own[key] = row
    after_unreadable = bool(lead_rows) and not lead_rows[-1].get("measured")
    other_task_unread = False   # an unreadable stretch on another task since the last good read
    for r in lead_rows:
        if r.get("measured"):
            other_task_unread = False
        elif r.get("task") != task:
            other_task_unread = True
    lines = []
    for rec in records:
        chat = rec.get("chat") or session
        key = (chat, rec["agent"])
        lead = rec["agent"] == "lead"
        prev = own.get(key) or chat_last.get(key)
        if prev and not (lead and after_unreadable) \
                and all(prev.get(k) == rec.get(k) for k in COUNTED + PRICED if k in rec):
            continue
        line = dict(rec, task=task, session=session, chat=chat, host=host, measured=True, at=now)
        unknown = lead and other_task_unread
        if prev:
            if prev.get("task") == task:
                base = prev.get("base")
                unknown = unknown or (lead and bool(prev.get("split")))
            else:
                # an older line kept no 1h count: its base leaves it out, so the split is not known
                base = {k: _num(prev.get(k)) for k in COUNTED + PRICED if k in COUNTED or k in prev}
                if any(_num(rec.get(k)) < base[k] for k in COUNTED):
                    base = {k: min(base[k], _num(rec.get(k))) for k in base}
                    unknown = unknown or lead
                unknown = unknown or (lead and prev.get("split") == "unknown")
            if base:
                line["base"] = base
        if unknown:
            line["split"] = "unknown"
        lines.append(line)
    return _write(ledger_path, lines)


def append_unmeasured(ledger_path, task, session, host="claude-code", now=""):
    """Record that this chat's transcript could not be read. Written once per stretch."""
    mine = [r for r in read_lines(ledger_path)
            if r.get("session") == session and r.get("agent") == "lead"]
    if mine and not mine[-1].get("measured") and mine[-1].get("task") == task:
        return 0
    return _write(ledger_path, [{"task": task, "session": session, "agent": "lead",
                                 "role": "lead", "host": host, "measured": False, "at": now}])


def usage(row):
    """What one line adds to its task: its count minus what the chat had used before the task."""
    base = row.get("base") if isinstance(row.get("base"), dict) else {}
    return {k: max(0, _num(row.get(k)) - _num(base.get(k))) for k in COUNTED}


def _latest(rows, task):
    """-> ({(chat, agent): the line that counts}, {session: whether its lead was read})."""
    last, lead_read = {}, {}
    for r in rows:
        if r.get("task") != task:
            continue
        if r.get("agent") == "lead":
            lead_read[r.get("session")] = bool(r.get("measured"))
        if r.get("measured"):
            last[(r.get("chat") or r.get("session"), r.get("agent"))] = r
    return last, lead_read


def task_totals(rows, task):
    """Token use of one task, from ledger lines: lead, units, by role, and whether any chat that
    worked it is still unread or could not be split (then the total is not exact)."""
    last, lead_read = _latest(rows, task)

    def zero():
        return {k: 0 for k in COUNTED}

    lead, units, by_role = zero(), zero(), {}
    for r in last.values():
        u = usage(r)
        side = lead if r.get("agent") == "lead" else units
        role = by_role.setdefault(r.get("role") or "unit", zero())
        for k in COUNTED:
            side[k] += u[k]
            role[k] += u[k]
    total = sum(lead[k] + units[k] for k in FIELDS)
    return {"task": task, "lead": lead, "units": units, "by_role": by_role, "total": total,
            "records": len(last), "unmeasured": not all(lead_read.values())
            or any(r.get("split") == "unknown" for r in last.values())}


def price_of(prices, model):
    """The price row of a model id, from routing.yaml's table ({id: row}). An id takes the row of
    the longest table id it starts with, when what follows is nothing, a date (-20250514) or a
    bracket ([1m]), or a date then a bracket. Anything else is None: a price is never guessed from a near name."""
    if not isinstance(model, str) or not model or not isinstance(prices, dict):
        return None
    best = None
    for key in prices:
        if not isinstance(key, str) or not key or not model.startswith(key):
            continue
        rest = model[len(key):]
        if rest.endswith("]") and "[" in rest:
            rest = rest[:rest.index("[")]           # a bracket ([1m]) after the id, dated or not
        if rest and not (len(rest) == 9 and rest[0] == "-" and rest[1:].isdigit()):
            continue
        if best is None or len(key) > len(best):
            best = key
    return prices[best] if best is not None else None


def _line_cost(r, prices):
    """(dollars, model) for one line's part of its task, or (None, why) when it cannot be priced."""
    model = r.get("model")
    models = r.get("models") if isinstance(r.get("models"), dict) else {}
    if len([m for m, n in models.items() if _num(n)]) > 1:
        return None, f"a chat of {r.get('role') or 'unit'} ran on more than one model ({', '.join(sorted(models))})"
    p = price_of(prices, model)
    if p is None:
        return None, f"{model if isinstance(model, str) and model != '?' else 'a model not recorded'} has no price in routing.yaml"
    if _num(r.get("dear")):
        return None, f"{model} ran in fast mode or with US-only inference, which is priced above the list"
    if p.get("up_to") and not (0 < _num(r.get("ctx_peak")) <= p["up_to"]):
        return None, (f"{model} had a prompt over {p['up_to']} tokens (or its size was not kept), which is "
                      f"priced higher, and the ledger does not keep each response's size")
    u = usage(r)
    base = r.get("base") if isinstance(r.get("base"), dict) else {}
    if u["cache_create"] and ("cache_1h" not in r or (base.get("cache_create") and "cache_1h" not in base)):
        return None, ("cache writes recorded before the ledger kept 1h apart from 5m (the 1h write costs more): "
                      "record the chat again to price it")
    if u["cache_create"] and _num(r.get("cache_unsplit")) - _num(base.get("cache_unsplit")) > 0:
        return None, ("cache writes the host did not split into 1h and 5m (its usage had no cache_creation; "
                      "the 1h write costs more), so they are not priced")
    h1 = min(u["cache_create"], max(0, _num(r.get("cache_1h")) - _num(base.get("cache_1h"))))
    usd = (u["in"] * p["in"] + u["out"] * p["out"] + u["cache_read"] * p["read"]
           + (u["cache_create"] - h1) * p["write_5m"] + h1 * p["write_1h"]) / 1e6
    return usd, model


def task_cost(rows, task, prices):
    """One task's cost in dollars, priced with the cache counted, from ledger lines and routing.yaml's
    price table. usd is None unless every line could be priced (why says what was not, never 0);
    by_role and by_model add up the lines that were. hit = cache_read / (in + cache_read +
    cache_create) over every measured line, priced or not; None when there was no input."""
    last, _ = _latest(rows, task)
    usd, why, by_role, by_model = 0.0, [], {}, {}
    read = inp = 0
    for r in last.values():
        u = usage(r)
        read += u["cache_read"]
        inp += u["in"] + u["cache_read"] + u["cache_create"]
        cost, said = _line_cost(r, prices)
        if cost is None:
            if said not in why:
                why.append(said)
            continue
        usd += cost
        role = r.get("role") or "unit"
        by_role[role] = by_role.get(role, 0.0) + cost
        by_model[said] = by_model.get(said, 0.0) + cost
    return {"task": task, "usd": usd if last and not why else None, "why": why, "by_role": by_role,
            "by_model": by_model, "read": read, "input": inp, "hit": read / inp if inp else None}
