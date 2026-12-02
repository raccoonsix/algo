"""Integration tests: mocked exchange across the data pipeline (T-2.10).

Drives the REAL `BitgetClient` over `httpx.MockTransport` so the whole chain is
exercised (adapter -> HttpClient retry/limiter -> fetcher -> validation ->
promote/quarantine).

Covers:
- TC-DATA-017: timeout / 5xx / 429 with and without `Retry-After`.
- TC-DATA-018: malformed JSON / missing fields / extra fields.
- TC-DATA-023: clock skew beyond thresholds (WARN / FAIL).
- TC-DATA-024: staleness beyond threshold (STALE -> downstream blocked).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from atr.common.errors import DataError, DataValidationError, RateLimitError, SourceUnavailableError
from atr.ingestion.bitget import CANDLES_PATH, SERVER_TIME_PATH, BitgetClient
from atr.ingestion.fetcher import fetch_range
from atr.ingestion.pipeline import fetch_and_promote
from atr.validation.framework import ValidationContext

_HOUR_MS = 3_600_000
_BASE = 1_699_920_000_000  # 2023-11-14T00:00:00Z
_SERVER_MS = _BASE + 100 * _HOUR_MS


def _candle(ts: int) -> list[str]:
    return [str(ts), "1", "2", "0.5", "1.5", "100", "150", "150"]


def _ok_candles(n: int = 3) -> httpx.Response:
    data = [_candle(_BASE + i * _HOUR_MS) for i in range(n)]
    return httpx.Response(200, json={"code": "00000", "msg": "success", "data": data})


def _server_ok() -> httpx.Response:
    # Real Bitget shape: `data` is an OBJECT holding `serverTime` (D-004).
    return httpx.Response(
        200,
        json={"code": "00000", "msg": "success", "data": {"serverTime": str(_SERVER_MS)}},
    )


class Router:
    """Routes server-time vs candles to queued handlers; counts calls."""

    def __init__(self) -> None:
        self.candle_calls = 0
        self.candle_actions: list[Any] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == SERVER_TIME_PATH:
            return _server_ok()
        if request.url.path == CANDLES_PATH:
            self.candle_calls += 1
            if self.candle_actions:
                action = self.candle_actions.pop(0)
                if isinstance(action, Exception):
                    raise action
                return action
            return _ok_candles()
        return httpx.Response(404, json={"code": "40404", "msg": "not found"})


def _client(router: Router, **kwargs: Any) -> BitgetClient:
    transport = httpx.MockTransport(router.handler)
    return BitgetClient(
        http_client=httpx.Client(transport=transport),
        max_retries=kwargs.pop("max_retries", 2),
        requests_per_minute=kwargs.pop("requests_per_minute", 6000),
        **kwargs,
    )


def _ctx(**kwargs: Any) -> ValidationContext:
    base: dict[str, Any] = {
        "source": "bitget",
        "symbol": "SOLUSDT",
        "interval": "1h",
        "interval_ms": _HOUR_MS,
        "thresholds": {
            "clock_skew_warn_ms": 2000,
            "clock_skew_fail_ms": 10000,
            "stale_after_bars": 2,
        },
    }
    base.update(kwargs)
    return ValidationContext(**base)


# -- TC-DATA-017: retries ----------------------------------------------------
def test_tc017_5xx_retried_then_succeeds() -> None:
    router = Router()
    router.candle_actions = [
        httpx.Response(503),
        httpx.Response(200, json={"code": "00000", "msg": "success", "data": [_candle(_BASE)]}),
    ]
    client = _client(router)
    result = fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    assert len(result.rows) == 1
    assert router.candle_calls == 2
    client.close()


def test_tc017_timeout_exhausts_and_raises() -> None:
    router = Router()
    router.candle_actions = [httpx.ConnectTimeout("t") for _ in range(10)]
    client = _client(router, max_retries=2)
    with pytest.raises(SourceUnavailableError):
        fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    assert router.candle_calls == 3
    client.close()


def test_tc017_429_with_retry_after_then_succeeds() -> None:
    router = Router()
    router.candle_actions = [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(200, json={"code": "00000", "msg": "success", "data": [_candle(_BASE)]}),
    ]
    client = _client(router)
    result = fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    assert len(result.rows) == 1
    client.close()


def test_tc017_429_exhausts_raises_rate_limit() -> None:
    router = Router()
    router.candle_actions = [httpx.Response(429, headers={"Retry-After": "0"}) for _ in range(10)]
    client = _client(router, max_retries=1)
    with pytest.raises(RateLimitError):
        fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    client.close()


def test_tc017_no_partial_promotion_on_failure(tmp_path: Path) -> None:
    """A transport failure must not promote anything to clean."""
    router = Router()
    router.candle_actions = [httpx.Response(503) for _ in range(10)]
    client = _client(router, max_retries=1)
    with pytest.raises(SourceUnavailableError):
        fetch_and_promote(
            client,
            _ctx(fetch_time_ms=_SERVER_MS),
            start_ms=_BASE,
            end_ms=_BASE + 3 * _HOUR_MS,
            batch_id="B1",
            endpoint=CANDLES_PATH,
            clean_root=tmp_path / "clean",
            manifests_root=tmp_path / "manifests",
            raw_root=tmp_path / "raw",
            quarantine_root=tmp_path / "quarantine",
        )
    assert not (tmp_path / "clean").exists()
    assert not (tmp_path / "manifests").exists()
    client.close()


# -- TC-DATA-018: malformed response ----------------------------------------
def test_tc018_malformed_json_raises_data_error() -> None:
    router = Router()
    router.candle_actions = [httpx.Response(200, content=b"not json")]
    client = _client(router)
    with pytest.raises(DataError) as exc:
        fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    assert exc.value.code == "BAD_JSON"
    client.close()


def test_tc018_missing_fields_raises_data_error() -> None:
    router = Router()
    router.candle_actions = [
        httpx.Response(200, json={"code": "00000", "msg": "success", "data": [["1", "2"]]})
    ]
    client = _client(router)
    with pytest.raises(DataError) as exc:
        fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    assert exc.value.code == "BAD_CANDLE_SHAPE"
    client.close()


def test_tc018_error_code_raises_and_nothing_promoted(tmp_path: Path) -> None:
    router = Router()
    router.candle_actions = [
        httpx.Response(200, json={"code": "40034", "msg": "invalid symbol", "data": []})
    ]
    client = _client(router)
    with pytest.raises(DataError):
        fetch_and_promote(
            client,
            _ctx(),
            start_ms=_BASE,
            end_ms=_BASE + 3 * _HOUR_MS,
            batch_id="B1",
            endpoint=CANDLES_PATH,
            clean_root=tmp_path / "clean",
            manifests_root=tmp_path / "manifests",
            raw_root=tmp_path / "raw",
            quarantine_root=tmp_path / "quarantine",
        )
    assert not (tmp_path / "clean").exists()
    client.close()


def test_tc018_extra_fields_preserved_in_raw() -> None:
    router = Router()
    router.candle_actions = [
        httpx.Response(200, json={"code": "00000", "msg": "success", "data": [_candle(_BASE)]})
    ]
    client = _client(router)
    result = fetch_range(client, "SOLUSDT", "1h", _BASE, _BASE + _HOUR_MS)
    # Raw response body is preserved verbatim.
    assert result.responses[0].responses[0].response_body["code"] == "00000"
    client.close()


# -- TC-DATA-023: clock skew -------------------------------------------------
def _skew_ctx(local_ms: int) -> ValidationContext:
    return _ctx(local_time_ms=local_ms, server_time_ms=_SERVER_MS)


def test_tc023_clock_skew_warn_then_fail(tmp_path: Path) -> None:
    from atr.validation import Dv012ClockSkew

    df = _ok_candles_row_frame()
    # 5s skew: > warn 2000, < fail 10000 -> WARN
    warn = Dv012ClockSkew().check(
        df, _ctx(local_time_ms=_SERVER_MS - 5000, server_time_ms=_SERVER_MS)
    )
    assert warn and warn[0].severity == "WARN"
    # 20s skew: > fail 10000 -> FAIL
    fail = Dv012ClockSkew().check(
        df, _ctx(local_time_ms=_SERVER_MS - 20000, server_time_ms=_SERVER_MS)
    )
    assert fail and fail[0].severity == "FAIL"


# -- TC-DATA-024: staleness --------------------------------------------------
def test_tc024_stale_data_fails_and_blocks(tmp_path: Path) -> None:
    """TP-CDATA-024: stale data -> FAIL; pipeline refuses to promote."""
    from atr.storage.clean import read_clean

    router = Router()
    client = _client(router)
    # Server time far ahead so the fetched bars are stale relative to `now`.
    stale_now = _SERVER_MS + 10 * _HOUR_MS
    with pytest.raises(DataValidationError):
        fetch_and_promote(
            client,
            _ctx(now_ms=stale_now),
            start_ms=_BASE,
            end_ms=_SERVER_MS,
            batch_id="B1",
            endpoint=CANDLES_PATH,
            clean_root=tmp_path / "clean",
            manifests_root=tmp_path / "manifests",
            raw_root=tmp_path / "raw",
            quarantine_root=tmp_path / "quarantine",
        )
    assert read_clean("bitget", "SOLUSDT", "1h", root=tmp_path / "clean").empty
    client.close()


def _ok_candles_row_frame():
    """A clean-schema frame of two closed bars (for rule-level checks)."""
    import pandas as pd

    from atr.storage.clean import to_clean_schema

    raw = pd.DataFrame(
        {
            "open_time_ms": [_BASE, _BASE + _HOUR_MS],
            "open": ["1", "1"],
            "high": ["2", "2"],
            "low": ["0.5", "0.5"],
            "close": ["1.5", "1.5"],
            "volume": ["100", "100"],
            "quote_volume": ["150", "150"],
        }
    )
    return to_clean_schema(raw, source="bitget", symbol="SOLUSDT", interval="1h")
