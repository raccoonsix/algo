"""Feature implementations F-001..F-008 (DATA_SPEC §7).

Each feature is a pure function of the closed bars in `bars` (the clean
schema). Row `i` may use bars `0..i` only (ARCHITECTURE §5).

Null rules (DATA_SPEC §7 and §5):

- A row is null when fewer than `min_periods` bars are available.
- A row is null when any bar in its window is missing (``is_missing`` or null
  OHLCV) — "windowed features that include a missing row are null".
- A row is null when the value itself is undefined (e.g. a log-return over a
  non-positive price).

Missing bars therefore never leak into a value: they null the rows whose
window covers them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd

from atr.common.errors import DataError
from atr.common.time import interval_ms
from atr.config.models import FeaturesConfig
from atr.features.registry import FeatureRegistry

# Crypto trades every second of every day: 365 days of 24 hours.
MILLIS_PER_YEAR = 365 * 24 * 60 * 60 * 1000


def _missing_mask(bars: pd.DataFrame) -> np.ndarray:
    """Return a boolean mask of bars that are missing or have a null close."""
    length = len(bars)
    mask = np.zeros(length, dtype=bool)
    if "is_missing" in bars.columns:
        mask |= bars["is_missing"].fillna(True).to_numpy(dtype=bool)
    mask |= bars["close"].isna().to_numpy()
    return mask


def _window_has_missing(mask: np.ndarray, window: int) -> np.ndarray:
    """Mark the rows whose window ``[i-window+1, i]`` contains a missing bar."""
    counts = pd.Series(mask.astype("int64")).rolling(window, min_periods=1).sum().to_numpy()
    return counts > 0


def _apply_null_rules(bars: pd.DataFrame, values: np.ndarray, window: int) -> np.ndarray:
    """Null the values whose window contains a missing bar."""
    if len(values) == 0:
        return values
    invalid = _window_has_missing(_missing_mask(bars), window)
    return np.where(invalid, np.nan, values)


def _validate_n(n: int) -> int:
    if n < 1:
        raise DataError(f"window n must be >= 1, got {n}", code="FEATURE_BAD_PARAM")
    return n


def _wilder_smooth(observations: np.ndarray, n: int) -> np.ndarray:
    """Wilder smoothing (DATA_SPEC §7).

    The seed is the simple mean of the first n observations, which live at
    rows ``1..n`` because row 0 has no previous bar. Rows ``1..n-1`` are
    null. Every later row uses ``avg = (avg_prev*(n-1) + obs_i)/n``. A missing
    observation does not update the average (DECISIONS D-021).

    Returns a series of the same length as `observations`.
    """
    out = np.full(len(observations), np.nan, dtype="float64")
    if len(observations) <= n:
        return out
    seed = observations[1 : n + 1]
    present = seed[~np.isnan(seed)]
    if present.size == 0:
        return out
    average = float(present.mean())
    out[n] = average
    for i in range(n + 1, len(observations)):
        value = observations[i]
        if not np.isnan(value):
            average = (average * (n - 1) + value) / n
        out[i] = average
    return out


def _log_return(close: pd.Series, periods: int) -> np.ndarray:
    """Return ``ln(close_i / close_{i-periods})`` with undefined values nulled."""
    values = np.asarray(np.log(close / close.shift(periods)), dtype="float64").copy()
    values[~np.isfinite(values)] = np.nan
    return values


class Ret1:
    """F-001 — one-bar log return, ``ln(close_i / close_{i-1})``."""

    id = "F-001"
    name = "ret_1"
    unit = "log-return (fraction)"
    window = 2
    min_periods = 2

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the one-bar log return per row.

        Null at the first row and whenever either of the two bars in the
        window is missing.
        """
        close = bars["close"].astype("float64")
        values = _log_return(close, 1)
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class RetN:
    """F-002 — n-bar log return, ``ln(close_i / close_{i-n})``."""

    id = "F-002"
    name = "ret_n"
    unit = "log-return"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n + 1
        self.min_periods = n + 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the n-bar log return per row.

        Null until n+1 bars exist, and whenever any bar in the n+1 bar window
        is missing.
        """
        close = bars["close"].astype("float64")
        values = _log_return(close, self.n)
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class SmaN:
    """F-003 — simple moving average of the close over the last n bars."""

    id = "F-003"
    name = "sma_n"
    unit = "quote currency"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n
        self.min_periods = n

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the n-bar simple moving average per row.

        Null until n bars exist, and whenever any bar in the window is
        missing.
        """
        close = bars["close"].astype("float64")
        values = close.rolling(self.window, min_periods=self.min_periods).mean().to_numpy("float64")
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class EmaN:
    """F-004 — exponential moving average, ``alpha = 2/(n+1)``.

    The recursion is ``ema_i = alpha*close_i + (1-alpha)*ema_{i-1}`` with
    ``ema_0 = close_0`` (DATA_SPEC §7). A missing close does not update the
    average: the row is null and the recursion resumes from the last valid
    value once the gap has left the window (see DECISIONS D-021).
    """

    id = "F-004"
    name = "ema_n"
    unit = "quote currency"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n
        self.min_periods = n
        self.alpha = 2.0 / (n + 1)

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the exponential moving average per row.

        The first n-1 rows are null (warm-up), and any row whose window
        contains a missing bar is null.
        """
        close = bars["close"].astype("float64").to_numpy()
        values = np.full(len(close), np.nan, dtype="float64")
        previous: float = float("nan")
        for i, price in enumerate(close):
            value = float(price)
            if math.isnan(value):
                continue
            if math.isnan(previous):
                previous = value
            else:
                previous = self.alpha * value + (1.0 - self.alpha) * previous
            values[i] = previous
        # Warm-up: the average is only reported once n bars have been seen.
        values[: self.n - 1] = np.nan
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class RvolN:
    """F-005 — sample standard deviation of the one-bar return over n bars."""

    id = "F-005"
    name = "rvol_n"
    unit = "log-return per bar"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n + 1
        self.min_periods = n + 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the rolling sample standard deviation of ``ret_1``.

        The spread uses the n returns ending at row ``i``, so it needs n+1
        bars. Null until then, and whenever a bar in the window is missing.
        """
        close = bars["close"].astype("float64")
        returns = pd.Series(_log_return(close, 1), index=bars.index)
        values = returns.rolling(self.n, min_periods=self.n).std(ddof=1).to_numpy("float64")
        values = np.asarray(values, dtype="float64")
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class RsiN:
    """F-006 — Wilder RSI (DATA_SPEC §7)."""

    id = "F-006"
    name = "rsi_n"
    unit = "0..100"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n + 1
        self.min_periods = n + 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the Wilder RSI per row.

        The average gain and loss are seeded with the simple mean of the
        first n changes and then smoothed with
        ``avg = (avg_prev*(n-1) + change)/n``. When the average loss is zero
        the value is 100 if the average gain is positive, else 50.
        """
        close = bars["close"].astype("float64")
        change = close.diff().to_numpy("float64")
        gain = np.where(np.isnan(change), np.nan, np.maximum(change, 0.0))
        loss = np.where(np.isnan(change), np.nan, np.maximum(-change, 0.0))
        avg_gain = _wilder_smooth(gain, self.n)
        avg_loss = _wilder_smooth(loss, self.n)
        values = np.full(len(close), np.nan, dtype="float64")
        for i in range(len(close)):
            gains = avg_gain[i]
            losses = avg_loss[i]
            if np.isnan(gains) or np.isnan(losses):
                continue
            if losses == 0.0:
                values[i] = 100.0 if gains > 0.0 else 50.0
            else:
                values[i] = 100.0 - 100.0 / (1.0 + gains / losses)
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class AtrN:
    """F-007 — Wilder-smoothed average true range (DATA_SPEC §7)."""

    id = "F-007"
    name = "atr_n"
    unit = "quote currency"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n + 1
        self.min_periods = n + 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the Wilder average true range per row.

        The true range of bar ``i`` is
        ``max(high-low, |high-close_{i-1}|, |low-close_{i-1}|)``; the first n
        true ranges seed the average, which is then smoothed with
        ``avg = (avg_prev*(n-1) + tr)/n``.
        """
        high = bars["high"].astype("float64")
        low = bars["low"].astype("float64")
        close = bars["close"].astype("float64")
        previous_close = close.shift(1)
        true_range = pd.concat(
            [
                high - low,
                (high - previous_close).abs(),
                (low - previous_close).abs(),
            ],
            axis=1,
        ).max(axis=1)
        values = _wilder_smooth(true_range.to_numpy("float64"), self.n)
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class VolZN:
    """F-008 — z-score of the volume over the last n bars."""

    id = "F-008"
    name = "vol_z_n"
    unit = "z-score"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n
        self.min_periods = n

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the volume z-score per row.

        Null when the window's standard deviation is zero (constant volume),
        and whenever a bar in the window is missing.
        """
        volume = bars["volume"].astype("float64")
        window = volume.rolling(self.window, min_periods=self.min_periods)
        mean = window.mean()
        deviation = window.std(ddof=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            values = ((volume - mean) / deviation).to_numpy("float64")
        values = np.asarray(values, dtype="float64").copy()
        values[~np.isfinite(values)] = np.nan
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class RangePct:
    """F-009 — bar range relative to its close, ``(high_i - low_i) / close_i``."""

    id = "F-009"
    name = "range_pct"
    unit = "fraction"
    window = 1
    min_periods = 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the range of each bar as a fraction of its close.

        Null when the bar is missing or the close is not positive.
        """
        high = bars["high"].astype("float64")
        low = bars["low"].astype("float64")
        close = bars["close"].astype("float64")
        with np.errstate(divide="ignore", invalid="ignore"):
            values = ((high - low) / close).to_numpy("float64")
        values = np.asarray(values, dtype="float64").copy()
        values[~np.isfinite(values)] = np.nan
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class DrawdownFromHighN:
    """F-010 — distance below the highest close of the last n bars."""

    id = "F-010"
    name = "dd_from_high_n"
    unit = "fraction (<= 0)"

    def __init__(self, n: int) -> None:
        self.n = _validate_n(n)
        self.window = n
        self.min_periods = n

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return ``close_i / max(close[i-n+1..i]) - 1`` per row.

        The value is never positive. Null until n bars exist, and whenever a
        bar in the window is missing.
        """
        close = bars["close"].astype("float64")
        highest = close.rolling(self.window, min_periods=self.min_periods).max()
        with np.errstate(divide="ignore", invalid="ignore"):
            values = (close / highest - 1.0).to_numpy("float64")
        values = np.asarray(values, dtype="float64").copy()
        values[~np.isfinite(values)] = np.nan
        values = _apply_null_rules(bars, values, self.window)
        return pd.Series(values, index=bars.index, name=self.name)


class PeriodsPerYear:
    """F-011 — number of bars in a year for the series' interval."""

    id = "F-011"
    name = "periods_per_year"
    unit = "count"
    window = 1
    min_periods = 1

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return the constant number of bars per year (crypto trades 24/7).

        Raises
        ------
        DataError
            If `bars` is empty or carries no usable interval.
        """
        if bars.empty:
            return pd.Series([], index=bars.index, dtype="float64", name=self.name)
        if "interval" not in bars.columns:
            raise DataError(
                "periods_per_year needs the interval of the series", code="FEATURE_NO_INTERVAL"
            )
        interval = str(bars["interval"].iloc[0])
        periods = float(MILLIS_PER_YEAR) / float(interval_ms(interval))
        return pd.Series(periods, index=bars.index, dtype="float64", name=self.name)


def resolve_params(params: Mapping[str, int] | None = None) -> dict[str, int]:
    """Return the effective feature parameters.

    The configuration defaults are overridden by `params`; a key absent from
    both falls back to the default.

    Raises
    ------
    DataError
        If a parameter is not a positive integer.
    """
    resolved = dict(FeaturesConfig().params)
    resolved.update(params or {})
    for key, value in resolved.items():
        if int(value) <= 0:
            raise DataError(
                f"feature parameter {key!r} must be positive, got {value}",
                code="FEATURE_BAD_PARAM",
            )
    return {key: int(value) for key, value in resolved.items()}


def build_registry(params: Mapping[str, int] | None = None) -> FeatureRegistry:
    """Build a registry holding the implemented features.

    Parameters
    ----------
    params:
        Feature parameters, e.g. ``config.features.params``. Missing keys fall
        back to the configuration defaults.
    """
    resolved = resolve_params(params)
    registry = FeatureRegistry()
    registry.register(Ret1())
    registry.register(RetN(n=int(resolved["ret_n"])))
    registry.register(SmaN(n=int(resolved["sma_n"])))
    registry.register(EmaN(n=int(resolved["ema_n"])))
    registry.register(RvolN(n=int(resolved["rvol_n"])))
    registry.register(RsiN(n=int(resolved["rsi_n"])))
    registry.register(AtrN(n=int(resolved["atr_n"])))
    registry.register(VolZN(n=int(resolved["vol_z_n"])))
    registry.register(RangePct())
    registry.register(DrawdownFromHighN(n=int(resolved["dd_n"])))
    registry.register(PeriodsPerYear())
    return registry
