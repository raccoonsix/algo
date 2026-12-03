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
