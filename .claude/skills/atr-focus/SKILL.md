---
name: atr-focus
description: Use at the start of every atr session and before any claim about the repo, a library, an exchange, or an LLM provider. Finds the exact spec section cheaply, forces verify-before-claim, bounds output size.
---

# Focus protocol

Principle: save tokens on reading and repeating, never on verifying. The docs total ~2,200 lines; never read them whole.

## 1. Session start (one task per session)
1. AGENTS.md is already loaded. Do not re-read it.
2. `sed -n 1,10p docs/TASKS.md` for the current phase and next task, then `grep -n "^| T-X.Y" docs/TASKS.md` for the one row you need. Check its dependencies are DONE.
3. Look up only the spec IDs that row references (table below). Do not read other docs "for context", even if a prompt template says "read every file in docs/" (that is the one-time kickoff P0 only).
4. Recent history, if needed: `grep -n "T-3\." docs/CHANGELOG.md | tail -5`, not the whole file.

## 2. Where to look (grep the ID, then read that section only)
| Need | Location |
|---|---|
| Absolute rules R-01..R-13, STOP format, DoD, commands | AGENTS §2, §9, §10, §5 |
| Requirement text (FR-*, NFR-*), Evidence Ladder, open questions OQ-* | PRD §6, §7, §8.2, §12 |
| Decision status (PROPOSED/OPEN is not final) | DECISIONS index table at top, then the one D-* entry |
| Import rules, interfaces, as-of rule, error taxonomy | ARCHITECTURE §3, §4, §5, §8 |
| Schemas, DV-* rules, F-* features, registry, ledger, config keys | DATA_SPEC §2, §5, §7, §8, §9, §10 |
| LLM contract, packet, validators V1..V8, leakage LK-* | AI_SPEC §4, §5, §6, §8 |
| Invariants INV-*, TC-* cases, backtest protocol, E-level rules, gates | TEST_PLAN §3, §4, §5, §6, §10, §11 |
Example: `grep -n "F-006" docs/DATA_SPEC.md` then `sed -n '<start>,<end>p'`.

## 3. Verify before you claim (R-07)
- Function/class/CLI/config key: open its definition or run `--help` first. If it is not in the repo, it does not exist yet. Commands marked [planned] do not exist until their task is DONE.
- Third-party API: check the pinned version in `requirements.lock`, then read the installed source or `python -c "import x; help(x.y)"`. Never trust memory of a signature.
- Exchange fields, LLM model IDs, provider parameters, knowledge cutoffs, fee levels: only from official docs the human provides or that DECISIONS already records with a verification date. Otherwise STOP.
- Numbers (metrics, thresholds, dates): only from command output, config, or a cited doc line. No arithmetic by hand (R-05 spirit applies to you too).
- Label statements in reports: VERIFIED (opened/ran it, cite path or command), INFERRED (state the premise), UNKNOWN (say so).

## 4. STOP instead of guessing
Use AGENTS §9 format: `STOP: <what> | Options: <A/B> | Recommendation: <X> | Blocks: <task id>`. Typical triggers: spec silent, a D-* still PROPOSED/OPEN, a new dependency (R-13), a new threshold, tests that only pass if a test changes (R-12).

## 5. Keep output small
- `pytest -q -x --tb=short 2>&1 | tail -40`; `ruff check --output-format=concise | head -50`. Re-run only the failing test for detail.
- Edit with small patches. Do not rewrite files. Do not re-open a file you already read unless it changed.
- Never paste logs, whole docs, or data frames into the chat. Cite IDs and file:line.

## 6. Closing report (<= 12 lines, matches PROMPTS P4)
Task ID; files changed; real `make check` summary line (counts); DoD items with evidence; R-01..R-13 concerns; assumptions/STOPs; what was NOT verified. PROPOSE `DONE`, do not set it (PROMPTS rule is stricter than AGENTS §6.7; the stricter one applies). If `make check` could not run, say so; the status is not DONE.
