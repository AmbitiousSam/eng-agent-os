# EAOS across hosts

EAOS is markdown plus one runtime script the agent runs. The host (Claude Code, Cursor, Codex) owns
models, tools, permissions and subagents. EAOS does not manage agents; it names three boundaries
(`eaos-builder`, `eaos-reader`, `eaos-checker`) and the host spawns them, each in its own fresh context.
Claude Code and Cursor both load them from `~/.claude/agents/`, where `setup.sh` installs them.

`routing.yaml > adapters` records what each capability actually is per host: **enforced** (the script
or a hook refuses the wrong action), **measured** (recorded, not prevented), **advisory** (a documented
rule), **absent**.

| Capability | Claude Code | Cursor, Codex |
|---|---|---|
| Board, snapshot-bound evidence, scenarios, goals, verdict rules | enforced (script) | enforced (same script) |
| Fresh-context builder, reader, checker | host subagent | host subagent |
| Checker never receives the maker's transcript | advisory (how the lead builds the prompt) | advisory |
| Spawn budget, session binding, stop-time audit | hook, fails open on infrastructure | absent |
| Scenario store unreachable by tools; one writer per workspace | hook (not against a disguised shell command or `sed`) | absent |
| A locked goal carries on from item to item | hook (the stop is refused while a step can start; bounded by the runtime) | advisory (the `next:` line `finish` prints) |
| Queue of asks worked by headless sessions (`eaos run`) | script drives the `claude` CLI: one lean session per ask or goal item | absent (`eaos queue` still keeps the asks) |
| Context ceiling | measured by hook; cannot force a reset | absent |
| Model per unit kind (`routing.yaml > models`) | hook (the spawn's model must be the one named for that kind) | advisory (the session's model, unless the host's own subagent settings say otherwise) |
| The lead's edit allowance (`lead_edits`) | hook (the guard refuses the edit past it) | advisory |

`skill-head.md` is the header `setup.sh` puts in front of the front door when it generates the global
skill for Cursor and Codex. A host with no way to start a fresh context gets one rule from the front
door: say the check needs a new chat and stop; never grade your own work.
