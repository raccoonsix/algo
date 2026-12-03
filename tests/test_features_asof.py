"""As-of harness tests (INV-01, INV-16, T-3.1).

INV-01 (truncation invariance) is a property test: for random bar series and
several row indices, a safe feature computed on ``bars[:i+1]`` must equal row
`i` of the same feature computed on the full series.

INV-16 is the negative test: the guard MUST fail on a deliberately peeking
feature (`atr.features.canary.PeekingFeature`). A guard that cannot fail proves
nothing, so both halves are required.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from atr.common.errors import DataError, LeakageGuardError
from atr.features.asof import (
    assert_as_of_safe,
    assert_features_as_of_safe,
    truncation_violations,
)
from atr.features.canary import PeekingFeature
from bars_fixtures import make_bars


class _RollingMeanFeature:
    """Safe reference feature using pandas windowing."""

    id = "TEST-ROLL-MEAN"
    name = "roll_mean"
    unit = "quote currency"

    def __init__(self, window: int) -> None:
        self.window = window
        self.min_periods = window

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        close = bars["close"].astype("float64")
        return close.rolling(self.window, min_periods=self.min_periods).mean()


class _LagReturnFeature:
    """Safe reference feature computed with an explicit loop."""

    id = "TEST-LAG-RET"
    name = "lag_ret"
    unit = "log-return"
    window = 2
    min_periods = 2

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        close = bars["close"].astype("float64").to_numpy()
        out = np.full(len(close), np.nan)
        for i in range(1, len(close)):
            out[i] = math.log(close[i] / close[i - 1])
        return pd.Series(out, index=bars.index)


_SAFE_FEATURES = (_RollingMeanFeature(5), _LagReturnFeature())


# -- INV-01: truncation invariance -------------------------------------------
@given(
    closes=st.lists(
        st.floats(min_value=0.5, max_value=5000.0, allow_nan=False, allow_infinity=False),
        min_size=40,
        max_size=90,
    ),
    row_picks=st.lists(st.integers(min_value=0, max_value=200), min_size=5, max_size=12),
)
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_inv01_truncation_invariance(closes: list[float], row_picks: list[int]) -> None:
    """Safe features are unchanged by truncating the series after row `i`."""
    bars = make_bars(closes)
    rows = sorted({pick % len(bars) for pick in row_picks})
    for feature in _SAFE_FEATURES:
        assert truncation_violations(feature, bars, rows=rows) == []
        assert_as_of_safe(feature, bars, rows=rows)


def test_inv01_safe_feature_passes_on_a_fixed_series() -> None:
    bars = make_bars([100.0 + i * 0.5 for i in range(50)])
    assert_as_of_safe(_LagReturnFeature(), bars, rows=range(0, 50))
    assert_as_of_safe(_RollingMeanFeature(5), bars, rows=range(0, 50))


def test_harness_reports_no_violations_for_a_safe_feature() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    assert truncation_violations(_RollingMeanFeature(5), bars) == []


# -- INV-16: the peeking canary must be caught --------------------------------
def test_inv16_peeking_canary_is_detected() -> None:
    """The negative test: a peeking feature MUST break truncation invariance."""
    bars = make_bars([100.0 + i for i in range(30)])
    violations = truncation_violations(PeekingFeature(), bars)
    assert violations, "the peeking canary was not caught"
    assert all(v.feature_id == "CANARY-PEEK" for v in violations)


def test_inv16_assert_as_of_safe_raises_for_the_canary() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    with pytest.raises(LeakageGuardError) as excinfo:
        assert_as_of_safe(PeekingFeature(), bars)
    assert excinfo.value.code == "FEATURE_LOOK_AHEAD"
    assert "CANARY-PEEK" in str(excinfo.value)


def test_assert_features_as_of_safe_raises_when_one_feature_peeks() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    with pytest.raises(LeakageGuardError):
        assert_features_as_of_safe([*_SAFE_FEATURES, PeekingFeature()], bars)


def test_assert_features_as_of_safe_passes_for_safe_features() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    assert_features_as_of_safe(_SAFE_FEATURES, bars)


def test_canary_is_not_registered_in_any_registry() -> None:
    """The canary must never be reachable as a real feature."""
    from atr.features.registry import FeatureRegistry

    assert "CANARY-PEEK" not in FeatureRegistry()


# -- harness behaviour -------------------------------------------------------
def test_violation_records_the_row_and_both_values() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    violations = truncation_violations(PeekingFeature(), bars, rows=[10])
    assert len(violations) == 1
    violation = violations[0]
    assert violation.row == 10
    assert not math.isnan(violation.expected)
    assert math.isnan(violation.actual)
    assert "CANARY-PEEK" in violation.describe()


def test_row_outside_the_bar_range_raises() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    with pytest.raises(DataError) as excinfo:
        truncation_violations(_LagReturnFeature(), bars, rows=[10])
    assert excinfo.value.code == "ASOF_ROW_OUT_OF_RANGE"


def test_feature_returning_the_wrong_length_raises() -> None:
    class WrongLength:
        id = "TEST-WRONG"
        name = "wrong"
        unit = "x"
        window = 1
        min_periods = 1

        def compute(self, bars: pd.DataFrame) -> pd.Series:
            return pd.Series([1.0])

    bars = make_bars([100.0 + i for i in range(10)])
    with pytest.raises(DataError) as excinfo:
        truncation_violations(WrongLength(), bars)
    assert excinfo.value.code == "FEATURE_LENGTH_MISMATCH"


def test_empty_bars_produce_no_violations() -> None:
    bars = make_bars([])
    assert truncation_violations(_LagReturnFeature(), bars) == []
