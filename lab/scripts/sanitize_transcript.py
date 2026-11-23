#!/usr/bin/env python3
"""Copy a Claude Code session's token accounting into a content-free fixture.

Keeps, for assistant entries only: type, isSidechain, timestamp, uuid, message.id, message.model
and the four usage counters. Keeps agentType and spawnDepth from each unit's meta file. Drops
every prompt, reply, tool call and tool result.

Usage: sanitize_transcript.py <session.jsonl> <out-dir>
"""
import glob
import json
import os
import sys

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens",
              "cache_creation_input_tokens")


def clean(src, dst):
    n = 0
    with open(src, encoding="utf-8", errors="replace") as f, \
            open(dst, "w", encoding="utf-8") as out:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            m = d.get("message")
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
                continue
            keep = {"type": "assistant", "isSidechain": bool(d.get("isSidechain")),
                    "timestamp": d.get("timestamp"), "uuid": d.get("uuid"),
                    "message": {"id": m.get("id"), "model": m.get("model"),
                                "usage": {k: m["usage"].get(k) or 0 for k in USAGE_KEYS}}}
            out.write(json.dumps(keep, sort_keys=True) + "\n")
            n += 1
    return n


def main(src, out_dir):
    units_out = os.path.join(out_dir, "session", "subagents")
    os.makedirs(units_out, exist_ok=True)
    print("lead entries:", clean(src, os.path.join(out_dir, "session.jsonl")))
    units = sorted(glob.glob(os.path.join(os.path.splitext(src)[0], "subagents", "agent-*.jsonl")))
    for i, p in enumerate(units):
        name = f"agent-u{i:02d}"
        n = clean(p, os.path.join(units_out, name + ".jsonl"))
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        with open(os.path.join(units_out, name + ".meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": meta.get("agentType"), "spawnDepth": meta.get("spawnDepth")}, f)
        print(name, "entries:", n)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
