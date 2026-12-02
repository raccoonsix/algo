"""Real-network smoke test (T-2.11) — OPT-IN, marked `network`.

Excluded from `make check` (docs/TEST_PLAN.md §2). Run it manually on a machine
that can reach Bitget:

    pytest tests/test_network_smoke.py -m network -v -s

It fetches >= 30 days of SOLUSDT 1h klines from Bitget (public data, no key),
runs the full pipeline (raw -> validate -> clean + manifest), and prints a
summary. The test asserts only that the pipeline completed and >= 30 days of
CLOSED bars were fetched and passed validation; it prints any WARN/FAIL findings
for the operator to explain and record in the CHANGELOG (T-2.11 / gate G2).

No secrets are used (R-01/R-02). See DECISIONS D-004 for endpoint provenance.
"""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from atr.common.errors import DataValidationError, SourceUnavailableError
from atr.common.time import interval_ms
from atr.config.loader import exchange_api_base, load_config
from atr.ingestion.bitget import DEFAULT_BASE_URL, BitgetClient
from atr.ingestion.pipeline import fetch_and_promote
from atr.validation.framework import ValidationContext

pytestmark = pytest.mark.network

_SYMBOL = "SOLUSDT"
_INTERVAL = "1h"
_DAYS = 30
_HOUR_MS = 3_600_000


def _dump_quarantine(work: Path) -> None:
    """Print any quarantine findings.json for diagnostics."""
    for findings in work.rglob("findings.json"):
        print(f"--- {findings} ---")
        print(findings.read_text(encoding="utf-8"))


@pytest.mark.network
def test_bitget_30_day_smoke(tmp_path: Path) -> None:
    """Fetch >= 30 days, validate, and report the outcome."""
    config = load_config()
    # Cheap connectivity pre-check with a short timeout: if Bitget is not
    # reachable (e.g. blocked network), skip instead of exhausting retries.
    probe = BitgetClient(
        base_url=exchange_api_base() or DEFAULT_BASE_URL, timeout_s=8.0, max_retries=0
    )
    try:
        end_ms = probe.server_time_ms()
    except SourceUnavailableError as exc:
        probe.close()
        pytest.skip(f"Bitget unreachable (network blocked?): {exc}")
    probe.close()
    # Align end to the hour grid, then go back 30 days + a small buffer.
    end_ms -= end_ms % _HOUR_MS
    start_ms = end_ms - (_DAYS + 1) * 24 * _HOUR_MS

    ctx = ValidationContext(
        source=config.data.source,
        symbol=_SYMBOL,
        interval=_INTERVAL,
        interval_ms=interval_ms(_INTERVAL),
        thresholds={
            "gap_max_bars": config.validation.gap_max_bars,
            "gap_max_fraction": config.validation.gap_max_fraction,
            "outlier_ret_warn": config.validation.outlier_ret_warn,
            "outlier_ret_fail": config.validation.outlier_ret_fail,
            "zero_volume_warn_fraction": config.validation.zero_volume_warn_fraction,
        },
    )
    client = BitgetClient(
        base_url=exchange_api_base() or DEFAULT_BASE_URL,
        max_retries=config.ingestion.max_retries,
        requests_per_minute=config.ingestion.requests_per_minute,
        timeout_s=config.ingestion.timeout_s,
    )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        try:
            result = fetch_and_promote(
                client,
                ctx,
                start_ms=start_ms,
                end_ms=end_ms,
                batch_id=f"SMOKE-{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%S')}",
                endpoint="/api/v2/spot/market/candles",
                page_limit=config.ingestion.page_limit,
                clean_root=work / "clean",
                raw_root=work / "raw",
                manifests_root=work / "manifests",
                quarantine_root=work / "quarantine",
                code_version="smoke",
                config_hash="smoke",
            )
        except (httpx.HTTPError, OSError) as exc:  # pragma: no cover - network only
            pytest.skip(f"network unavailable: {exc!r}")
        except DataValidationError as exc:  # pragma: no cover - data dependent
            print(f"\n!!! validation FAILED: {exc}\n")
            _dump_quarantine(work)
            raise

        span_days = 0.0
        if result.clean_files:
            from atr.storage.clean import read_clean

            df = read_clean(config.data.source, _SYMBOL, _INTERVAL, root=work / "clean")
            if not df.empty:
                span_ms = int(df["open_time_ms"].max()) - int(df["open_time_ms"].min())
                span_days = span_ms / (24 * _HOUR_MS)

        summary = {
            "status": result.status,
            "promoted": result.promoted,
            "clean_files": len(result.clean_files),
            "span_days": round(span_days, 2),
            "requested_start_ms": start_ms,
            "requested_end_ms": end_ms,
            "findings": [
                {"rule": f.rule, "severity": f.severity, "detail": f.detail}
                for f in result.report.findings
            ],
        }
        print("\n=== T-2.11 smoke summary ===")
        for key, value in summary.items():
            print(f"{key}: {value}")
        print("============================\n")

        assert result.promoted, f"batch not promoted: {result.status}"
        assert span_days >= _DAYS, f"only fetched {span_days:.1f} days (< {_DAYS})"
        assert result.manifest_path is not None and result.manifest_path.exists()
    client.close()


@pytest.mark.network
def test_bitget_ping() -> None:
    """Minimal connectivity check to Bitget's public server-time endpoint."""
    base = exchange_api_base() or DEFAULT_BASE_URL
    client = BitgetClient(base_url=base, timeout_s=8.0, max_retries=0)
    try:
        now = client.server_time_ms()
    except SourceUnavailableError as exc:
        pytest.skip(f"Bitget unreachable (network blocked?): {exc}")
    finally:
        client.close()
    assert now > 1_600_000_000_000  # after 2020, sanity
    print(f"\nBitget server time: {datetime.fromtimestamp(now / 1000, tz=UTC).isoformat()}")
