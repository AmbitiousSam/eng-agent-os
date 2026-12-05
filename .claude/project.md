# eng-agent-os (EAOS)

**What:** Engineering Agentic OS, v4. A small layer for coding agents. The model leads; EAOS
supplies three things a model cannot give itself and enforces them with a script whose exit codes
are binding: (1) working state that outlives a context (board, goals, `.eaos/` on disk), (2) a check
made without the maker's reasoning (clean-context `eaos-checker`, builder-blind scenarios),
(3) evidence that cannot be talked into existence (checks bound to a code snapshot; `verified`
means executed). The HOST (Claude Code, Cursor, Codex) is the agentic OS: models, tools,
permissions, subagents. EAOS does not manage agents. Personal tool for Siva; distribution is last.

**Stack:** markdown + one python3-stdlib script. No third-party deps.

**Layout (three folders):**
- `eaos/` the product, all the installer copies: `agentic-os.md` (front door, <2000 tokens, gate-enforced),
  `agents/` (eaos-builder, eaos-reader, eaos-checker), `checklists/` (12, on demand, incl. `goal.md`),
  `runtime/` (`eaos` script ~6k lines, helper modules `eaos_{roles,rules,reach,ledger,ask}.py`, `eaos-hook.sh`,
  hook installer, doctor, `routing.yaml`),
  `adapters/` (skill header for Cursor/Codex, capability table), `templates/`.
- `tests/` `bash tests/run.sh` = the whole gate. Pre-push runs it. Counts are in `now.md`.
- `lab/` not product: specs, research, review records, `evals/results/` (run scorecard), E0 protocol.
- `install.sh` (curl one-liner -> `~/.eaos-src`), `setup.sh` (`--dry-run`, `--uninstall` removes every version).

**Installed paths:** `~/.claude/commands/agentic-os.md`, `~/.claude/agents/eaos-*.md` (Cursor loads these too),
`~/.agents/skills/agentic-os/SKILL.md` (generated from the front door; Cursor + Codex), `~/.claude/eaos/`,
four hook entries in `~/.claude/settings.json`.

**Repo:** git@github-personal:AmbitiousSam/eng-agent-os.git · MIT · v3 preserved on branch `v3` (release v3.0.0).

## Key decisions
- One entry point: `/agentic-os <anything>`. Fits one chat = task; bigger = goal (`next | status | accept`).
- Two levels, one product: task level and goal level (locked intent contract R-n/A-n, items serve requirements,
  acceptance of the whole by a clean checker). A separate "factory" project was considered and rejected.
- Exit codes are rules, prompt text is a wish. Run-driven only: no runtime change without a real run showing need.
- Hosts own their subagents (v4.5.0): no headless runner, no paste packet. Verify host capability from docs first.
- Spawn budget follows the work (base + 2/unit + 3/goal item + 2 production, ceiling 60); goal-time spawns are
  charged to the item in progress.
- Every view a lead reads must tell one story (gate test `TestWhatTheLeadSeesAgrees`).
- Local gates are the bar; GitHub CI was deleted as outdated.
- The lead delegates by default (2026-12-04): `lead_edits: 2`, then a builder. A model per unit kind in
  `routing.yaml` (`tiered`): builder sonnet, mechanical edits haiku, lookups haiku, the opening map sonnet,
  lead and checker inherit. `mode: inherit` is the one-word way back. Distribution as a Claude plugin comes
  after this is merged (Siva, 2026-12-04).

## On branches `feat/gate-and-learned-rules` and, above it, `feat/delegation-and-role-models` (neither on `main`; see `now.md` for what is installed)
- A task is two runtime calls: the start call (`task new --brief --paths`) and `finish`. The gate lives in `finish`.
- `eaos/runtime/eaos_rules.py` (rules file, pure) and `eaos_reach.py` (git reads; never writes the index).
- `eaos.rules.json` per repository, `~/.eaos/rules.json` per user (`EAOS_USER_HOME` overrides; tests and
  headless runs must set it).
- Strictness contract: "could not look" is never "nothing found". Unknown reach means the checker runs.
- `lab/floor/` is the comparison harness (bare host against EAOS on F1 and F2; runs under `~/.eaos-floor/`).

## Verification
`bash tests/run.sh` · `bash eaos/runtime/eaos-doctor.sh` · before shipping a runtime change, replay audit /
`goal next` / `status --packet` on a COPY of a real `.eaos/` (synergina).
