# CHANGELOG

> Format: Keep a Changelog style. Newest first. Semantic versioning applies to the spec/project as a whole.
> Rule: every task that changes behavior, schema, config, prompts, or docs adds an entry referencing its task ID (e.g. `[T-2.4]`).
> Categories: Added, Changed, Fixed, Removed, Security, Evidence (results and audits), Decisions.

## [Unreleased]

### Added
- Repo skeleton per AGENTS §4: `src/atr/` subpackages, `config/`, `tests/fixtures/`, `data/`, `reports/`; `.gitignore` (ignores `data/`, `reports/`, `.env`); `.env.example` with placeholder names only; project `README.md`. [T-1.1]
- `pyproject.toml`: package `atr` (src layout), `requires-python >=3.11,<3.15`, runtime deps (pandas, numpy, pyarrow, pydantic v2, pyyaml, httpx), dev extras (pytest, hypothesis, ruff, mypy), pytest markers, ruff (line length 100) and mypy (strict) config. [T-1.2]
- `requirements.lock`: fully pinned dependency set generated from a clean `pip install -e ".[dev]"`. [T-1.2]
- `Makefile` with `check`, `test`, `lint`, `typecheck`, `docs-check` (placeholder for T-1.6), `clean`; portable `python -m` invocations. `make check` = ruff + ruff format --check + mypy --strict + pytest (excluding `network`/`llm`/`slow`). [T-1.3]
- `src/atr/__init__.py` (package init) and `tests/test_smoke.py` so `make check` runs against a collectable suite. [T-1.3]
- CLI skeleton `src/atr/cli.py` (`atr --help`, `atr --version` via stdlib `argparse`) wired to the `atr` console script; tests in `tests/test_cli.py`. [T-1.4]
- Import-rule test (INV-13) `tests/test_import_rules.py`: AST scan enforcing the ARCHITECTURE §3 dependency table, with a negative canary proving the guard fails on a violating import. [T-1.5]
- `scripts/docs_check.py` and `make docs-check` (T-1.6): verify every cross-reference ID resolves to its authoritative document (AGENTS §3), with range-expansion and a negative canary; tests in `tests/test_docs_check.py`. [T-1.6]
- `atr.common` foundation (T-1.7): `errors.py` (ARCHITECTURE §8 hierarchy with stable `code`s), `time.py` (UTC ms<->aware-datetime with naive rejection, fixed interval map), `hashing.py` (canonical JSON + SHA-256, file hashing), `ids.py` (stdlib ULID + UUIDv4 run ids, seedable), `logging.py` (JSON-lines formatter with `run_id` and key-name secret redaction). Tests: `tests/test_common_*.py`. [T-1.7]
- `atr.config` (T-1.8): pydantic v2 models mirroring DATA_SPEC §10 (`extra="forbid"` -> unknown keys are errors, INV-14), YAML loader, env-secret access by name, effective-config SHA-256 hash; `config/default.yaml`. Tests: `tests/test_config.py`. [T-1.8]
- Secrets scan test (INV-12) `tests/test_secrets_scan.py`: scans repo files and captured log output for key-like patterns, with a planted-fake-key canary. [T-1.9]
- `atr.storage` run manifest (T-1.10): `RunManifest` model (ARCHITECTURE §6 / FR-RPR-001), `build_manifest` with git-sha + dirty-tree detection, dependency-lock hash, data-manifest hash, and `write_manifest` to `reports/{run_id}/run_manifest.json`; `dirty_tree=True` marks a run `NON_REPRODUCIBLE`. Tests: `tests/test_storage_manifest.py`. [T-1.10]

### Evidence
- **Gate G1 (Foundation) PASSED** [T-1.11]. Verified criteria (TEST_PLAN §10):
  - Repo skeleton matches AGENTS §4: all 12 `src/atr/` subpackages present, `config/`, `tests/`, `data/`, `reports/`, docs under `docs/`.
  - `make check` green in a clean environment: fresh `python -m venv .venv-clean` + `pip install -e ".[dev]"` -> ruff + `ruff format --check` + `mypy --strict src/` (13 files) + pytest **119 passed**, exit 0.
  - Config loads and fails on bad input: `tests/test_config.py` (INV-14); unknown top-level/nested keys and out-of-range values rejected (exit non-zero at load).
  - Import rules test present and passing: `tests/test_import_rules.py` (INV-13), 19 tests incl. violation canary.
  - Secrets scan present and passing: `tests/test_secrets_scan.py` (INV-12), 7 tests incl. planted-fake-key canary.
  - Docs cross-reference check passes: `make docs-check` -> OK.
  - CI-equivalent command documented: `make check` in `AGENTS.md` §5, §6, §10 and `README.md`.

### Changed
- Symbol changed from `BTCUSDT` to `SOLUSDT` across PRD §5, D-003, DATA_SPEC §10 and examples, AI_SPEC §4 example, `config/default.yaml`, and config models/tests; D-003 promoted to ACCEPTED (resolves the PRD §5/D-003 contradiction). [T-2.1]
- Data source changed from placeholder `exchange_x` to `bitget` across PRD §5, D-004, DATA_SPEC, and `config/default.yaml`; D-004 promoted to ACCEPTED (owner choice; endpoint details pending verification). Added `EXCHANGE_API_BASE`/`EXCHANGE_API_KEY`/`EXCHANGE_API_SECRET`/`EXCHANGE_API_PASSPHRASE` to `.env.example` and a local gitignored `.env`. [T-2.1]
- D-004: verified Bitget spot candlestick endpoints (`/api/v2/spot/market/candles`, `/api/v2/spot/market/history-candles`), query params, `granularity` values, response array order `[ts, open, high, low, close, baseVol, usdtVol, quoteVol]`, and rate limit (20/s IP) from official docs; doc URL + verification date recorded. [T-2.1]
- `atr.ingestion` (T-2.1): `ExchangeClient` protocol and raw-response models (`RawRow`, `RawResponse`, `RawKlinesResponse`) in `exchange.py`; `BitgetClient` adapter in `bitget.py` (interval->`granularity` map, verified response parsing, closed-bar filtering via server time, error mapping). Recorded fixture `tests/fixtures/bitget_spot_candles_SOLUSDT_1h.json`; tests in `tests/test_ingestion_bitget.py`. HTTP retry/rate-limiting deferred to T-2.2. [T-2.1]
- HTTP transport layer (T-2.2): `RateLimiter` (sliding-window, `requests_per_minute`) and `HttpClient` (bounded retries on timeout/5xx/429, exponential backoff + seeded jitter, `Retry-After` support, error mapping to `SourceUnavailableError`/`RateLimitError`); wired into `BitgetClient`. Tests: `tests/test_ingestion_http.py` (TC-DATA-017). [T-2.2]
- Raw layer writer (T-2.3): `atr.storage.raw` — append-only `jsonl.gz` per batch at `data/raw/{source}/{symbol}/{interval}/{YYYY-MM}/{batch_id}.jsonl.gz` (month-partitioned, atomic write, refuses overwrite), returning per-file SHA-256. Tests: `tests/test_storage_raw.py`. [T-2.3]
- Validation framework + DV-001..DV-004 (T-2.4): `atr.validation` — `Finding`, `ValidationContext`, `Rule` protocol, `ValidationReport` with status aggregation (`FAIL` > `PASS_WITH_WARNINGS` > `PASS`), and `validate()` runner; rules DV-001 (required columns/dtypes), DV-002 (strictly increasing `open_time_ms`), DV-003 (no duplicate bar key), DV-004 (grid alignment + close_time consistency). Tests: `tests/test_validation_framework.py`. [T-2.4]
- Validation rules DV-005..DV-008 (T-2.5): gaps (WARN/FAIL by `gap_max_bars`/`gap_max_fraction`, TC-DATA-022), OHLC sanity, volume sanity, closed-bars-only (`close_time_ms < fetch_time_ms`); value rules skip synthetic `is_missing` rows. [T-2.5]
- Validation rules DV-009..DV-013 (T-2.6): return outliers (WARN/FAIL), zero-volume fraction, staleness (live), clock skew (live), and stored-data continuity/restatement. `ValidationContext` extended with optional `now_ms`/`server_time_ms`/`local_time_ms`/`stored_bars`; live/continuity rules skip when their inputs are absent. Full DV-001..DV-013 set is now wired into `default_rules()`. [T-2.6]
- Clean layer + promotion pipeline (T-2.7): `atr.storage.clean` (`to_clean_schema`, `reindex_to_grid` with `is_missing`, `write_clean` partitioned Parquet), `atr.storage.quarantine` (`write_quarantine` with `findings.json`), `atr.storage.manifest` `BatchManifest` (DATA_SPEC §6), and `atr.ingestion.pipeline.promote_batch` enforcing INV-04 (FAIL -> quarantine + `DataValidationError`, nothing written to clean). Tests: `tests/test_storage_clean.py`, `tests/test_storage_quarantine_manifest.py`, `tests/test_ingestion_pipeline.py`. [T-2.7]
- Fetcher (T-2.8): `atr.ingestion.fetcher` — `fetch_range` (pagination by `last_open_ms + interval_ms`, dedup, stop on empty/end) and `fetch_incremental` (FR-DATA-002; no-op when nothing new). `atr.storage.clean` gained `read_clean`/`last_stored_open_ms`. Covers INV-15, TC-DATA-016/019/020 (TC-DATA-021 via DV-013). Tests: `tests/test_ingestion_fetcher.py`. [T-2.8]
- Data CLI + fetch/promote orchestration (T-2.9): `atr data fetch|validate|status` subcommands in `atr.cli` (wiring only); `atr.ingestion.pipeline.fetch_and_promote` (fetch -> raw -> validate -> promote/quarantine); `atr.storage.manifest` `read_batch_manifest`/`latest_batch_manifest`. `read_clean` now returns a correctly-typed empty frame for missing series; DV-007 ignores null values (nullable columns). Tests: `tests/test_cli_data.py`. [T-2.9]
- Integration tests with a mocked exchange (T-2.10): `tests/test_integration_data_pipeline.py` drives the real `BitgetClient` over `httpx.MockTransport` through adapter -> HTTP retry/limiter -> fetcher -> validation -> promote/quarantine. Covers TC-DATA-017 (timeout/5xx/429, no partial promotion), TC-DATA-018 (malformed/missing/extra fields), TC-DATA-023 (clock skew WARN/FAIL), TC-DATA-024 (staleness FAIL + downstream blocked). [T-2.10]
- Real-network smoke test (T-2.11): opt-in `@pytest.mark.network` tests in `tests/test_network_smoke.py` (fetch >= 30 days of `SOLUSDT` 1h + full pipeline; connectivity ping). Short-timeout pre-check skips cleanly when Bitget is unreachable. [T-2.11]
- **Bitget adapter fixes found by running the T-2.11 smoke test against the live API (network block had lifted by 2026-12-02):**
  - `server_time_ms()` parsed `body["data"]` as a scalar, but the live `/api/v2/public/time` returns `data` as an OBJECT (`{"serverTime": "<ms>"}`). Every call raised `TypeError` -> `SourceUnavailableError`. Now parses `data["serverTime"]` and still accepts a scalar `data`. The mocked tests had encoded the wrong shape, which masked the defect as "network blocked". [T-2.11]
  - The adapter never used `/api/v2/spot/market/history-candles` even though the path was defined. `/candles` serves only the most recent ~1000-1400 bars and silently ignores an older `startTime`, so no data older than ~42 days (1h) was reachable. The adapter now tries `/candles` first and falls back to `/history-candles` when the response does not begin at the requested window start. Verified live: a 400-day 1h range now yields 9598 bars (was 999). [T-2.11]
  - Both Bitget endpoints return the LATEST `limit` bars of the requested window, so a window wider than `limit` silently dropped its earliest bars. Each request's window is now narrowed to at most `limit` bars. `/history-candles` additionally caps `limit` at 200 (higher values return `code 40020`). [T-2.11]
  - Tests: server-time shape corrected in the mocks (`tests/test_ingestion_bitget.py`, `tests/test_integration_data_pipeline.py`), plus new tests for the scalar-`data` fallback, the history-endpoint limit cap, the endpoint fallback, and the window narrowing. [T-2.11]
  - `test_data_status_empty_series` / `test_data_validate_empty_series_passes` were coupled to the repo's own `data/` being empty; both now run from a temp CWD so they cannot be broken by real stored data. [T-2.11]
- Feature framework (T-3.1): `atr.features` — `Feature` protocol (ARCHITECTURE §4: `id`/`name`/`unit`/`window`/`min_periods` + `compute(bars)`), `FeatureSpec` and the `FEATURE_SPECS` table mirroring DATA_SPEC §7 (`F-001`..`F-011`), and `FeatureRegistry` (duplicate-id rejection, unknown-id errors, `spec_mismatches()` consistency check against the spec table, `compute_frame`). The as-of harness lives in `atr.features.asof` (`truncation_violations`, `assert_as_of_safe`, `assert_features_as_of_safe`) and raises `LeakageGuardError` (`FEATURE_LOOK_AHEAD`); it is production code so the same guard can protect strategies in T-5.5. `atr.features.canary.PeekingFeature` ships a deliberately peeking feature that must never be registered. Tests: `tests/test_features_registry.py`, `tests/test_features_asof.py` (INV-01 property test over random bar series, INV-16 negative test). Design recorded in D-020. [T-3.1]
  - INV-01 runs in `make check` as a hypothesis property test (25 examples, random bar series, several row indices) over two safe reference features — a pandas-rolling one and a loop-based one — so both windowing styles are covered.
  - INV-16 is proven by the canary: `assert_as_of_safe(PeekingFeature(), bars)` raises, and the violation record names the offending row and both values.
  - No F-0xx implementation is registered yet: the F-001..F-011 implementations land in T-3.2..T-3.4, which will run this same harness against them.
- Features F-001..F-004 (T-3.2): `atr.features.indicators` — `Ret1` (F-001), `RetN` (F-002), `SmaN` (F-003), `EmaN` (F-004), plus `build_registry(params)` which registers them from `config.features.params`. All are pure functions of the closed bars, take `n` from config, and null the rows whose window covers a missing bar. Tests: `tests/test_features_indicators.py` — hand-computed golden values for each formula (TC-FEAT-001..004), warm-up/null behaviour (TC-FEAT-012), gap-inside-window behaviour (TC-FEAT-013), and INV-01 re-run against the real features. [T-3.2]
  - Null rules are now stated explicitly in DATA_SPEC §7 and recorded in D-021: a gap nulls the rows whose window covers it, and F-004's recursion resumes from the last valid value instead of propagating the gap to the end of the series.
  - `feature_set_version` stays `v1`: DATA_SPEC §7 already defines F-001..F-011 as registry v1, and this task implements part of that set rather than adding to a released one. The version is bumped only if a shipped definition changes.
- Features F-005..F-008 (T-3.3): `atr.features.indicators` — `RvolN` (F-005, sample std of the one-bar return), `RsiN` (F-006, Wilder RSI), `AtrN` (F-007, Wilder-smoothed true range), `VolZN` (F-008, volume z-score), all registered by `build_registry`. Tests: `tests/test_features_oscillators.py` — hand-computed golden values (TC-FEAT-005..008), degenerate-series behaviour (TC-FEAT-014: constant and zero volume null the z-score, a constant price series gives rvol 0 and RSI 50, no infinity or NaN leaks into a reported value), gap handling, and INV-01 against the new features. [T-3.3]
  - The Wilder seeding is now stated explicitly in DATA_SPEC §7: the seed is the mean of the first n observations at rows `1..n`, so the first reported row is row `n`.
- Features F-009..F-011 (T-3.4): `atr.features.indicators` — `RangePct` (F-009), `DrawdownFromHighN` (F-010), `PeriodsPerYear` (F-011). Tests: `tests/test_features_shape.py` — hand-computed golden values (TC-FEAT-009..011), gap handling, and INV-01 against the new features. **Feature registry v1 (F-001..F-011) is now complete**, so `feature_set_version: v1` is fully implemented. [T-3.4]
- Feature store + CLI (T-3.5): `atr.features.store` — the versioned feature layer at `data/features/{feature_set_version}/{source}/{symbol}/{interval}/year=YYYY/month=MM/part-YYYY-MM.parquet` (deterministic file names, month-partitioned like the clean layer) with `manifest.json` beside it recording the feature-set version, the feature ids, the effective parameters, the row count, the bar range, the per-file hashes and the **feature manifest hash**. `atr features build` (CLI) computes the layer from the stored clean series and writes the store. The manifest hash is derived from the *content* of the feature rows, not from the Parquet bytes, so a rebuild of the same input yields an equal hash and an identical manifest file. `atr.features.indicators.resolve_params` was extracted so the store and the registry resolve parameters the same way. Tests: `tests/test_features_store.py` (TC-FEAT-015: rebuild determinism, hash sensitivity to data/params/version, layout, refusals), `tests/test_cli_features.py`. Design recorded in D-022; layout and hash semantics documented in DATA_SPEC §4.1. [T-3.5]
  - The store refuses a registry that disagrees with DATA_SPEC §7 (`FEATURE_SPEC_MISMATCH`), a frame holding more than one series (`FEATURE_MIXED_SERIES`), and an empty frame (`FEATURE_NO_DATA`); nothing is written in those cases.
  - Feature columns are named by feature id (`F-001`..`F-011`); unavailable values stay null (no imputation, FR-FEAT-004).
  - `atr features build` on an empty clean series reports `NO_DATA` and exits 2. `atr data` / `atr features` without a subcommand now print the help and exit 1 instead of exiting through argparse.

### Evidence
- **Gate G2 (Data pipeline) PASSED** [T-2.12]. Verified criteria (TEST_PLAN §10):
  - `make check` green: ruff + `ruff format --check` + `mypy --strict src/` (26 files) + pytest **264 passed** (2 network tests deselected), exit 0.
  - TC-DATA-001..024 pass as mocked tests (`tests/test_validation_framework.py`, `tests/test_storage_clean.py`, `tests/test_storage_raw.py`, `tests/test_ingestion_bitget.py`, `tests/test_ingestion_fetcher.py`, `tests/test_integration_data_pipeline.py`).
  - INV-04 (`test_inv04_fail_writes_nothing_to_clean`) and INV-15 (`test_inv15_same_range_twice_identical`) pass.
  - Manifests written (`test_write_batch_manifest_round_trip`, `test_promote_good_batch_writes_clean_and_manifest`).
  - Quarantine works (`tests/test_storage_quarantine_manifest.py`, 7 passed).
  - Real-network smoke test: **PASSED** against the live Bitget API on 2026-12-02 — see the T-2.11 evidence entry below.
- **T-2.11 real-network smoke test: PASSED (2026-12-02).** The network block of 2026-10-28 has lifted (`api.bitget.com` now resolves to its real Cloudflare addresses `104.18.14.166` / `104.18.15.166` instead of the intercepting `158.140.186.x`; `scripts/net_probe.py` confirms reachability). `pytest tests/test_network_smoke.py -m network` -> **2 passed**: the 30-day pipeline fetched 30.92 days of `SOLUSDT` 1h with status `PASS`, zero findings, promoted to the clean layer with a manifest written.
  - The earlier "explained failure" (DNS/TLS interception of exchange domains) was an environment policy, not a code defect — but running the test against the live API exposed two REAL adapter defects that the mocks had hidden (server-time response shape, and the unreachable `/history-candles` endpoint). Both are fixed and covered by new tests; see the "Bitget adapter fixes" entry above.
  - Supersedes the 2026-10-28 "NOT PASSED — network unreachable" record. [T-2.11]
- Documented `mingw32-make` as the Windows equivalent of `make` in `AGENTS.md` §5 and `README.md`. [T-1.3]
- DATA_SPEC §10: added the `ai:` config block (`min_required_fields`, `number_rel_tol`, `min_evidence_refs`, `cutoff_margin_days`) and `llm.contract_retry`, which AI_SPEC referenced but the config spec omitted (D-017). [T-1.8]

### Decisions
- Accepted: D-006 (Python >=3.11,<3.15 and core library set), D-007 (storage formats Parquet/JSONL/SQLite). [T-1.2]
- Accepted: D-017 (add `ai:` config block and `llm.contract_retry`), D-018 (`types-PyYAML` dev stub for mypy-strict). [T-1.8]
- Accepted: D-003 (market scope: `SOLUSDT` spot, `1h` primary / `15m` secondary; owner chose an alt pair). [T-2.1]
- Accepted: D-004 (data source: Bitget public REST market data; endpoints verified, OQ-7 terms confirmed by owner). [T-2.1]
- Accepted: D-019 (`pandas-stubs` dev stub for mypy-strict). [T-2.4]
- Accepted: D-020 (as-of guard as a truncation-invariance checker with a float tolerance), D-021 (window-based null rules for features). [T-3.1, T-3.2]
- Accepted: D-022 (feature store: content-derived manifest hash, deterministic file names, id-named columns). [T-3.5]

## [0.0.1] - 2026-10-28

### Added
- Initial documentation baseline (no code): `AGENTS.md`, `PRD.md`, `ARCHITECTURE.md`, `DATA_SPEC.md`, `AI_SPEC.md`, `TEST_PLAN.md`, `TASKS.md`, `DECISIONS.md`, `CHANGELOG.md`.
- Requirement IDs (`FR-*`, `NFR-*`), decision IDs (`D-001..D-016`), validation rules (`DV-001..DV-013`), features (`F-001..F-011`), invariants (`INV-01..INV-16`), test cases (`TC-*`, `BE-*`), tasks (`T-1.1..T-7.5`), gates (`G1..G7`), evidence levels (`E0..E4`), leakage rules (`LK-1..LK-6`).

### Decisions
- Accepted: D-001, D-002, D-008, D-010, D-011, D-012, D-013, D-014, D-015, D-016.
- Proposed (awaiting owner): D-003, D-005, D-006, D-007, D-009.
- Open (owner must decide): D-004.

### Changed relative to the source brief (additions from review)
- LLM restricted to interpretation; historical backtests are deterministic-only, with a leakage policy for any LLM-involved evaluation.
- Added single-use holdout lock, experiment/trial registry with deflated Sharpe, hash-chained paper ledger, evidence ladder, hypothesis pre-registration, cost-stress and robustness requirements.
- Narrowed v1 scope (one pair, long/flat, spot) to keep the project completable.

### Open items blocking implementation
- OQ-1 exchange, OQ-2 symbol/intervals, OQ-3 fee tier, OQ-4 verified LLM model ID and knowledge cutoff, OQ-5 max tolerable drawdown, OQ-6 compute environment and LLM budget, OQ-7 data license. See `PRD.md` §12.
