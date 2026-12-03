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
