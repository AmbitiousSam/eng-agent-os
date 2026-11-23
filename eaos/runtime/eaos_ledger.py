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
"""
import glob
import json
import os

ROLES = {"eaos-builder": "builder", "eaos-reader": "reader", "eaos-checker": "checker",
         "eaos-foreman": "foreman"}
FIELDS = ("in", "out", "cache_read", "cache_create")
COUNTED = FIELDS + ("responses",)
_USAGE = (("in", "input_tokens"), ("out", "output_tokens"),
          ("cache_read", "cache_read_input_tokens"),
          ("cache_create", "cache_creation_input_tokens"))


def role_of(agent_type):
    return ROLES.get(agent_type or "", agent_type or "unit")


def summarize(path, unit=False):
    """Token summary of one transcript, or None when it holds no model response.

    A lead transcript (unit=False) skips sidechain entries; a unit transcript keeps them.
    """
    by_id, order = {}, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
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
            if rid is None:
                continue
            cur = {k: int(m["usage"].get(src) or 0) for k, src in _USAGE}
            row = by_id.get(rid)
            if row is None:
                by_id[rid] = dict(cur, model=m.get("model") or "?", at=d.get("timestamp") or "")
                order.append(rid)
            else:
                for k in FIELDS:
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
    out.update(responses=len(rows), ctx_start=ctx[0], ctx_peak=max(ctx),
               model=max(sorted(models), key=models.get),
               first_at=rows[0]["at"], last_at=rows[-1]["at"])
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
        recs.append(dict(s, agent=os.path.basename(p)[len("agent-"):-len(".jsonl")],
                         role=role_of(meta.get("agentType")), agent_type=meta.get("agentType"),
                         description=meta.get("description"),
                         tool_use_id=meta.get("toolUseId"), depth=meta.get("spawnDepth")))
    return recs


def read_lines(ledger_path):
    """Every well-formed line of the ledger, in order. A missing file is an empty ledger."""
    rows = []
    try:
        with open(ledger_path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    rows.append(d)
    except OSError:
        pass
    return rows


def _write(ledger_path, lines):
    if not lines:
        return 0
    with open(ledger_path, "a", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    return len(lines)


def append(ledger_path, records, task, session, host="claude-code", now=""):
    """Append one line per record whose numbers changed since this chat's last line for that
    agent. Returns the number of lines written."""
    last = {}
    for row in read_lines(ledger_path):
        if row.get("session") == session and row.get("measured"):
            last[row.get("agent")] = row
    lines = []
    for rec in records:
        prev = last.get(rec["agent"])
        if prev and all(prev.get(k) == rec.get(k) for k in COUNTED):
            continue
        line = dict(rec, task=task, session=session, host=host, measured=True, at=now)
        if prev:
            base = prev.get("base") if prev.get("task") == task \
                else {k: int(prev.get(k) or 0) for k in COUNTED}
            if base:
                line["base"] = base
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
    base = row.get("base") or {}
    return {k: int(row.get(k) or 0) - int(base.get(k) or 0) for k in COUNTED}


def task_totals(rows, task):
    """Token use of one task, from ledger lines: lead, units, by role, and whether any chat that
    worked it is still unread (then the total is a lower bound)."""
    last, lead_read = {}, {}
    for r in rows:
        if r.get("task") != task:
            continue
        if r.get("agent") == "lead":
            lead_read[r.get("session")] = bool(r.get("measured"))
        if r.get("measured"):
            last[(r.get("session"), r.get("agent"))] = r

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
            "records": len(last), "unmeasured": not all(lead_read.values())}
