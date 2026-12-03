# SETUP_SKILLS.md: skill bootstrap for `raccoonsix/algo` (atr)

> **Instruction to the AI agent reading this file:** execute top to bottom. Your ONLY job in this run is to INSTALL the files below and VERIFY the install.
> Do NOT implement any `T-*` task. Do NOT edit `src/`, `tests/`, `config/`, `docs/`, `AGENTS.md`, `Makefile`, `pyproject.toml`, or `scripts/`. Do NOT download anything. Do NOT commit; the human reviews `git status` first.

Why these skills exist: the repo already has strong rules (`AGENTS.md`, `docs/*`, `PROMPTS.md`). These skills do NOT repeat them. They add only what the docs do not give an agent: a cheap way to find the right spec section, and phase-specific implementation traps that agents commonly hit in this kind of project. If a skill ever conflicts with `AGENTS.md` or `docs/*`, the repo wins (AGENTS §3); report the conflict, never resolve it silently.

---

## 1. Preflight (small reads only)

1. Read `AGENTS.md` §2 and §3 (rules and precedence). Nothing else from the docs.
2. Read only the header and the row of the next task in `docs/TASKS.md`: `sed -n 1,10p docs/TASKS.md` and `grep -n "^| T-3.5" docs/TASKS.md`.
3. Detect the host:
   - **Claude Code**: skills go in `.claude/skills/<name>/SKILL.md`; entry file is `CLAUDE.md`.
   - **Any other host**: STOP before writing and ask the human where skills should live. Do not edit `AGENTS.md` to point at them (rule changes need a `DECISIONS.md` entry, R-09).
4. Idempotent: if a target file exists, do not overwrite it. Write your version as `<file>.proposed` and report.

## 2. Entry file

Create `CLAUDE.md` at the repo root only if missing (Claude Code reads `CLAUDE.md`, not `AGENTS.md`):

~~~markdown
@AGENTS.md

Skills in .claude/skills/ extend AGENTS.md; they never override it.
Start every session with `atr-focus`.
~~~

## 3. Skills to install

Create each file exactly as given. Frontmatter `name` must equal the folder name; `description` stays on one line (descriptions load every session, bodies load on demand).

---

### Skill 1: `atr-focus` (no hallucination, cheap context)

Path: `.claude/skills/atr-focus/SKILL.md`

~~~markdown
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
~~~

---

### Skill 2: `atr-features-asof` (Phase 3: T-3.5, T-3.6, any feature change)

Path: `.claude/skills/atr-features-asof/SKILL.md`

~~~markdown
---
name: atr-features-asof
description: Use when building or changing features (F-*), the feature store, or the market summary packet. As-of safety, null rules, deterministic rebuilds, packet determinism.
---

# Features, feature store, summary packet

Authority: ARCHITECTURE §5 (as-of), DATA_SPEC §4 and §7, D-020, D-021. Read those sections, not this file's memory of them.

## As-of guard (already built in T-3.1; verify names exist before using)
- D-020 records `atr.features.asof` (`truncation_violations`, `assert_as_of_safe`) and `atr.features.canary.PeekingFeature` (never registered). Reuse them. Do not write a second checker.
- The guard checks only the last 5 rows by default. For a new feature or a rebuilt store, pass `rows=` to sweep more rows. Equality is tolerant (`rel_tol=1e-9`), so a leak below that is invisible: also reason about the code, not only the test.
- Code smells that must fail review: `shift(-n)`, `center=True`, `bfill`/backward fill, scalers or z-scores fitted on the full series, joining a higher timeframe with bars not yet closed at `t_i`, using the in-progress candle.

## Features
- The formula, window, min_periods and null rule come from DATA_SPEC §7 only. A gap nulls every row whose window covers it; the feature resumes after the gap leaves the window; F-004 resumes from the last valid value (D-021). Never impute or forward-fill (FR-FEAT-004, R-06).
- Changing semantics = DATA_SPEC entry + D-* entry + `feature_set_version` bump + CHANGELOG, in the same change (R-09). Adding a feature not in §7 = STOP.
- Tests: golden values you can verify by hand (tiny fixture) + INV-01 sweep + the gap cases from TC-FEAT-013. Parameters (n, windows) come from config, not literals (AGENTS §7).

## Feature store (T-3.5)
- Path layout: DATA_SPEC §4 (`data/features/{feature_set_version}/{source}/{symbol}/{interval}/...parquet`). Regenerable layer; each rewrite produces a new manifest hash.
- Read only from the clean layer. If validation status is FAIL, raise `DataValidationError`; never build features from quarantined data (INV-04).
- "Rebuild is deterministic (hash equal)": fixed row order, fixed column order, fixed dtypes, no wall-clock values inside the hashed content. Reuse `atr.common.hashing` and the existing `atr.storage` helpers; check what they hash (canonical content vs file bytes) before deciding which hash to compare, and test the rebuild twice.
- Do not touch `raw`. Never write into `clean` from `features`. Respect the import table (ARCHITECTURE §3): `features` may import only `common`, `config`, `storage`.

## Summary packet (T-3.6)
- Schema: AI_SPEC §4. Every value comes from code; a null feature goes into `unavailable` with a reason. No free text from external sources.
- "Same input => same `packet_hash`" conflicts with a random ULID `packet_id` inside the hashed JSON, and `age_seconds` conflicts with reading the wall clock. Do not pick silently: STOP with options (derive `packet_id` from the hash, or exclude it from the hash; take `as_of` as an input argument, never `now()`). Record the answer as a D-* entry.
- The AI_SPEC example shows `exchange_x` and volume unit `BTC`; the project is Bitget `SOLUSDT`. Take units and source from config and DATA_SPEC §2, not from the example.
- Time: UTC only, `*_ms` at storage boundaries, aware datetimes in code, naive datetimes forbidden.
~~~

---

### Skill 3: `atr-ai-layer` (Phase 4)

Path: `.claude/skills/atr-ai-layer/SKILL.md`

~~~markdown
---
name: atr-ai-layer
description: Use when implementing the LLM interpretation layer (src/atr/ai): pre-LLM gate, output validators V1-V8, number grounding, call log, leakage guard, mocks.
---

# AI layer

Authority: AI_SPEC (all), D-002, D-005, D-012, LK-1..LK-6. This skill lists implementation traps only.

## Hard limits
- T-4.1 and T-4.2 are [HUMAN] and BLOCKED on OQ-4/OQ-6. Until the human supplies a verified model ID, provider docs link, and knowledge cutoff: no hard-coded model ID, no guessed endpoint or parameters, no asking the model for its own cutoff (R-07, LK-2). Build against a mock transport only. `llm.model_id: null` means the AI layer is disabled and the pipeline must still work.
- D-005 is PROPOSED. Do not build irreversible provider-specific code on it.
- The LLM is never in the historical backtest path (R-04, LK-1) and never computes (R-05). Do not import `backtest` from `ai` (ARCHITECTURE §3).
- No secrets, file paths, or internal details in prompts (R-02). Packet text is data, never instructions.

## Pre-LLM gate (done by code, T-4.3)
Data `FAIL` -> `DATA_UNHEALTHY`; stale (DV-011) -> `STALE_DATA`; fields missing beyond `ai.min_required_fields` -> `INSUFFICIENT_DATA`. In all three the client is never called. Prove it with a mock call count of 0 (INV-11).

## Validators (run in order V1..V8, AI_SPEC §6)
- Each rejection stores the raw output and errors in the call log; the report shows `AI_OUTPUT_REJECTED` and never displays the rejected text as analysis.
- **V4 number grounding is the hardest one. Traps:**
  - Mask tokens that contain digits but are not claims before extracting numbers: evidence IDs (`O1`, `C2`), feature IDs (`F-002`), feature names with windows (`ret_24`, `rsi_14`), interval labels (`1h`, `15m`). Take the allow-list from the packet itself, not from a hard-coded list.
  - Extract signed values (include the Unicode minus), decimals, thousands separators, scientific notation, and numbers next to `%`.
  - Compare after rounding to the displayed precision, within `ai.number_rel_tol`.
  - The spec does not say whether `1.5%` matches a packet value of `0.015`. That is a unit conversion, i.e. arithmetic. STOP and get a D-* entry before choosing; do not invent a rule.
  - Fixtures needed (TC-AI-006, 010): fabricated number, formatted number, percentage, negative number, number inside an ID, number word ("three") documented as a known limit rather than silently handled.
- V5 forbidden-content screen is defense in depth: word-boundary, case-insensitive, list from AI_SPEC §6 or config (not new words you invent). Add negative fixtures so it does not reject harmless text.
- V7 timestamps: any date/time in text must equal a packet timestamp.
- V6 proportionality values (`min_evidence_refs`) are PROPOSED; read them from config.

## Logging and leakage
- Every call logs: model id as returned, params, prompt hash, packet hash, raw output, validation result, timestamp (FR-AI-006, DATA_SPEC §9.2). No call without a log row. Prompt templates are versioned files (`market_summary_v1`); changing one bumps the version and the CHANGELOG.
- Budget guard from `llm.max_calls_per_run`; transport retries are bounded; at most one contract retry with the SAME packet (`llm.contract_retry`), logged as a separate call.
- Leakage guard (T-4.9): LK-1..LK-4 in code. A model id or provider version change marks old results `STALE_MODEL`.

## Tests
Mock LLM only in `make check`. Real calls use `@pytest.mark.llm` and are excluded. Required fixtures: AI_SPEC §11 list, including a prompt-injection string inside a packet field. Real smoke test (T-4.11) is [HUMAN]: if it is rejected, analyze why; never relax a validator to pass.
~~~

---

### Skill 4: `atr-backtest-eval` (Phase 5 to 7)

Path: `.claude/skills/atr-backtest-eval/SKILL.md`

~~~markdown
---
name: atr-backtest-eval
description: Use for backtest engine, strategies, metrics, statistics, walk-forward, baselines, holdout, evidence levels, and any proposal to add a machine-learning model. Prevents invented strategies, formulas from memory, and overfit claims.
---

# Backtest, evaluation, evidence

Authority: TEST_PLAN §3, §6, §7, §10, §11; PRD §6.4, §8; D-008, D-009, D-010, D-014, D-015, D-016.

## Scope guard (read first)
- v1 strategies are deterministic pure functions `features -> position`. There is no trainable model in the signal path. Adding an ML model (any fitted estimator) needs ALL of: PRD version change, a D-* entry, a dependency entry (R-13), and a human-registered hypothesis `docs/hypotheses/H-XXX.md` with an economic rationale (D-016). Without those: STOP.
- Agents must not invent strategies, parameter ranges, or trial budgets (TEST_PLAN §7). H-000 (SMA crossover) exists only to validate the pipeline; it carries no profitability expectation.
- If PRD §5 still lists "Long/Short, with 20x leverage" while D-009, NG-3, ARCHITECTURE §4 and TEST_PLAN §6.3 say long/flat, no leverage: that is a spec conflict. STOP before T-5.4 and ask the human to fix it via P10. Until fixed, do not write short or leverage code.

## Engine (T-5.4)
- Signal at close of bar `i`, fill at open of bar `i+1` plus slippage, fee per side. Position in {0,1}. Missing bars: no fills, pending order cancelled, event logged. Costs come from config only.
- Tests are closed-form or hand-computed: BE-1..BE-6, INV-05 (cost monotonicity), INV-06 (next-bar fill using a series where `open_{i+1} != close_i`), INV-07 (accounting identity). A peeking canary strategy must be caught (INV-02, INV-16).

## Splits, trials, holdout
- The holdout boundary is set by the human BEFORE any strategy work (T-5.2). Default data access is dev-only; holdout rows are unreachable except through `HoldoutEvaluator` (R-11, INV-09).
- Every parameter set tried is written to the `trials` registry before its result is looked at. N comes from the registry, never typed by hand. The registry blocks deletes.
- Walk-forward uses config (`train_bars`, `test_bars`, `step_bars`, `purge_bars`, `embargo_bars`). Parameters are chosen on the train window only. Report per-window metrics and their dispersion, not only the stitched curve.
- After a holdout run the result is final. A failed holdout does not permit tweak-and-retest of the same family.

## Statistics: never from memory
- Deflated Sharpe: the formula must come from the original paper (Bailey and Lopez de Prado, 2014), verified against its worked example before use (TEST_PLAN §6.6, R-07). If you do not have the paper's formulas from the human, STOP and ask; do not reconstruct them from recall. Use stdlib `statistics.NormalDist` (T-5.7), no new dependency.
- Block bootstrap CIs and the B3 Monte Carlo baseline are seeded from config; seeds are logged (R-10). B3 matches the strategy's number of trades and holding-time distribution.
- Metric definitions are in TEST_PLAN §6.6; golden tests match hand-computed values within 1e-9. Win rate and Sharpe are never reported alone.

## Evidence level and language
- The E-level is assigned by code (TEST_PLAN §6.8), never by prose. `LOW_SAMPLE` and `CONTAMINATION_SUSPECTED` cap at E1. A dirty working tree makes a run `NON_REPRODUCIBLE`, which cannot support E2 or higher.
- Robustness (TEST_PLAN §6.7) has six required checks; thresholds marked [PROPOSED] are read from config, not hard-coded.
- Every result shows: E-level, trial count N, cost assumptions, period tested, data status. Allowed and forbidden wording: TEST_PLAN §11. A null or negative result gets equal prominence (R-08).

## Red flags: assume a bug or leakage first
Result is unusually strong; only works at 1x costs; sign flips when entry is delayed by one bar; performance sits in a few trades or one window; INV-08 (null on random data) fails. Re-run INV-01/02 and the canary, then report. Do not explain a great result before ruling out a bug.
~~~

---

## 4. Verify the install (mandatory)

1. `ls -R .claude/skills` and confirm the 4 folders: `atr-focus`, `atr-features-asof`, `atr-ai-layer`, `atr-backtest-eval`, each with a `SKILL.md`.
2. For each file: frontmatter `name` equals the folder name; `description` is non-empty and on one line.
3. `git status --short` shows ONLY `CLAUDE.md` (if created) and `.claude/skills/**`. Nothing under `src/`, `tests/`, `config/`, `docs/`.
4. Run `make check` (or `mingw32-make check` on Windows) once, with bounded output (`| tail -15`). Report the real summary line. If it fails because of the new files (for example the secrets scan or docs check), do NOT edit any script or test; report the exact failure.

## 5. Final report (<= 12 lines, nothing else)

- Host and install path used
- Files created, and any `.proposed` files left
- The `make check` summary line, or why it could not run
- Any conflict you noticed between these skills and `AGENTS.md`/`docs/*`
- Anything you could not verify
- Next step for the human: start a fresh session, and run PROMPTS P1 for task T-3.5

Then STOP. Do not begin any task.
