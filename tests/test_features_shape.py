"""Golden tests for F-009..F-011 (TC-FEAT-009..011; T-3.4).

Expected values are hand-computed from DATA_SPEC §7 and written out
literally. Equality is exact to 1e-12 (TEST_PLAN TC-FEAT-001..011).
"""

from __future__ import annotations

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from atr.common.errors import DataError
from atr.features.asof import assert_as_of_safe
from atr.features.indicators import (
    DrawdownFromHighN,
    PeriodsPerYear,
    RangePct,
    build_registry,
)
from bars_fixtures import make_bars

_ABS_TOL = 1e-12

_CLOSES = [100.0, 120.0, 90.0]
_HIGHS = [110.0, 130.0, 95.0]
_LOWS = [90.0, 110.0, 85.0]


def _assert_close(actual: float, expected: float) -> None:
    assert actual == pytest.approx(expected, abs=_ABS_TOL)


# -- TC-FEAT-009: range_pct ---------------------------------------------------
def test_tc_feat_009_range_pct_matches_hand_computed_values() -> None:
    """(high_i - low_i) / close_i."""
    bars = make_bars(_CLOSES, highs=_HIGHS, lows=_LOWS)
    values = RangePct().compute(bars)
    _assert_close(values.iloc[0], (110.0 - 90.0) / 100.0)
    _assert_close(values.iloc[1], (130.0 - 110.0) / 120.0)
    _assert_close(values.iloc[2], (95.0 - 85.0) / 90.0)


def test_range_pct_is_available_from_the_first_row() -> None:
    bars = make_bars(_CLOSES, highs=_HIGHS, lows=_LOWS)
    assert not RangePct().compute(bars).isna().any()


def test_range_pct_is_null_for_a_missing_bar() -> None:
    bars = make_bars(_CLOSES, highs=_HIGHS, lows=_LOWS, missing=[1])
    values = RangePct().compute(bars)
    assert math.isnan(values.iloc[1])
    assert not math.isnan(values.iloc[0])


# -- TC-FEAT-010: dd_from_high_n ----------------------------------------------
def test_tc_feat_010_dd_from_high_n_matches_hand_computed_values() -> None:
    """close_i / max(close[i-n+1..i]) - 1 with n=2."""
    bars = make_bars(_CLOSES)
    values = DrawdownFromHighN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    _assert_close(values.iloc[1], 120.0 / 120.0 - 1.0)
    _assert_close(values.iloc[2], 90.0 / 120.0 - 1.0)


def test_dd_from_high_n_is_null_until_n_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = DrawdownFromHighN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 2 + [False] * 8


def test_dd_from_high_n_is_never_positive() -> None:
    bars = make_bars([100.0 + 10.0 * math.sin(i / 2.0) for i in range(60)])
    values = DrawdownFromHighN(n=14).compute(bars).dropna()
    assert not values.empty
    assert (values <= 0.0).all()


def test_dd_from_high_n_is_null_when_the_window_holds_a_gap() -> None:
    closes = [100.0, 110.0, 120.0, 90.0, 95.0, 99.0]
    bars = make_bars(closes, missing=[2])
    values = DrawdownFromHighN(n=2).compute(bars)
    assert math.isnan(values.iloc[2])
    assert math.isnan(values.iloc[3])


# -- TC-FEAT-011: periods_per_year --------------------------------------------
def test_tc_feat_011_periods_per_year_matches_hand_computed_values() -> None:
    """365 * 24 * 60 * 60 * 1000 / interval_ms."""
    hourly = make_bars([100.0] * 3, interval="1h")
    _assert_close(PeriodsPerYear().compute(hourly).iloc[0], 8760.0)
    daily = make_bars([100.0] * 3, interval="1d")
    _assert_close(PeriodsPerYear().compute(daily).iloc[0], 365.0)
    fifteen = make_bars([100.0] * 3, interval="15m")
    _assert_close(PeriodsPerYear().compute(fifteen).iloc[0], 35040.0)


def test_periods_per_year_is_constant_across_the_series() -> None:
    bars = make_bars([100.0 + i for i in range(10)], interval="1h")
    values = PeriodsPerYear().compute(bars)
    assert values.nunique() == 1


def test_periods_per_year_needs_an_interval() -> None:
    bars = make_bars([100.0]).drop(columns=["interval"])
    with pytest.raises(DataError) as excinfo:
        PeriodsPerYear().compute(bars)
    assert excinfo.value.code == "FEATURE_NO_INTERVAL"


# -- INV-01 on the real features ----------------------------------------------
@given(
    closes=st.lists(
        st.floats(min_value=0.5, max_value=5000.0, allow_nan=False, allow_infinity=False),
        min_size=60,
        max_size=90,
    ),
    row_picks=st.lists(st.integers(min_value=0, max_value=200), min_size=5, max_size=10),
)
@settings(max_examples=20, deadline=None)
def test_inv01_new_features_are_truncation_invariant(
    closes: list[float], row_picks: list[int]
) -> None:
    bars = make_bars(closes)
    rows = sorted({pick % len(bars) for pick in row_picks})
    for feature in (RangePct(), DrawdownFromHighN(n=5), PeriodsPerYear()):
        assert_as_of_safe(feature, bars, rows=rows)


def test_inv01_new_features_pass_on_a_fixed_series() -> None:
    bars = make_bars([100.0 + i * 0.25 for i in range(60)])
    for feature in (RangePct(), DrawdownFromHighN(n=24), PeriodsPerYear()):
        assert_as_of_safe(feature, bars, rows=range(0, 60))


# -- registry wiring ----------------------------------------------------------
def test_build_registry_registers_the_whole_registry_v1() -> None:
    registry = build_registry()
    assert registry.ids() == [f"F-{i:03d}" for i in range(1, 12)]


def test_registry_covers_every_documented_feature() -> None:
    from atr.features.registry import FEATURE_SPECS

    assert sorted(build_registry().ids()) == sorted(FEATURE_SPECS)


def test_registered_features_agree_with_the_spec_table() -> None:
    assert build_registry().spec_mismatches() == []
