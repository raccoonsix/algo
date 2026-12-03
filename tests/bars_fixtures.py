"""Builders for clean-schema bar frames used across the feature tests.

Not a test module. Import helpers from here (``from bars_fixtures import
make_bars``) instead of duplicating frame construction in every test file.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from atr.common.time import interval_ms

# Aligned to the hour grid so `open_time_ms % interval_ms == 0`.
DEFAULT_START_MS = 1_699_999_200_000


def make_bars(
    closes: Sequence[float],
    *,
    missing: Sequence[int] = (),
    interval: str = "1h",
    start_ms: int = DEFAULT_START_MS,
    symbol: str = "SOLUSDT",
    source: str = "bitget",
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
    volumes: Sequence[float] | None = None,
) -> pd.DataFrame:
    """Build a clean-schema frame from a series of closes.

    Parameters
    ----------
    closes:
        One close price per bar.
    missing:
        Row indices that represent gap rows: their OHLCV values are null and
        ``is_missing`` is True.
    interval:
        Bar interval (DATA_SPEC §1).
    start_ms:
        ``open_time_ms`` of the first bar.
    highs, lows, volumes:
        Optional explicit series; default to close*1.01, close*0.99 and
        100+index.
    """
    step = interval_ms(interval)
    count = len(closes)
    open_ms = [start_ms + i * step for i in range(count)]
    high_values = list(highs) if highs is not None else [c * 1.01 for c in closes]
    low_values = list(lows) if lows is not None else [c * 0.99 for c in closes]
    volume_values = list(volumes) if volumes is not None else [100.0 + i for i in range(count)]
    frame = pd.DataFrame(
        {
            "source": [source] * count,
            "symbol": [symbol] * count,
            "interval": [interval] * count,
            "open_time_ms": pd.Series(open_ms, dtype="int64"),
            "close_time_ms": pd.Series([t + step - 1 for t in open_ms], dtype="int64"),
            "open": pd.Series(list(closes), dtype="float64"),
            "high": pd.Series(high_values, dtype="float64"),
            "low": pd.Series(low_values, dtype="float64"),
            "close": pd.Series(list(closes), dtype="float64"),
            "volume": pd.Series(volume_values, dtype="float64"),
            "quote_volume": pd.Series(volume_values, dtype="float64"),
            "trades": pd.Series([10] * count, dtype="Int64"),
            "taker_buy_base": pd.Series([50.0] * count, dtype="Float64"),
            "taker_buy_quote": pd.Series([50.0] * count, dtype="Float64"),
            "is_missing": pd.Series([False] * count, dtype="bool"),
        }
    )
    for index in missing:
        frame.loc[index, ["open", "high", "low", "close", "volume", "quote_volume"]] = float("nan")
        frame.loc[index, "is_missing"] = True
    return frame
