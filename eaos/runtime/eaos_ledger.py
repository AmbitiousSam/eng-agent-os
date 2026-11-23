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
