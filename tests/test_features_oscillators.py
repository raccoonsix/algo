"""Golden tests for F-005..F-008 (TC-FEAT-005..008, 014; T-3.3).

Expected values are hand-computed from DATA_SPEC §7 and written out
literally, so a change in the implementation cannot silently redefine the
formula. Equality is exact to 1e-12 (TEST_PLAN TC-FEAT-001..011).

TC-FEAT-014 covers the degenerate series: constant prices, constant and zero
volume. A constant window must produce the documented value or a null, never
an infinity or a NaN in a reported value.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from atr.features.asof import assert_as_of_safe
from atr.features.indicators import AtrN, RsiN, RvolN, VolZN, build_registry
from bars_fixtures import make_bars

_ABS_TOL = 1e-12

_CLOSES = [10.0, 11.0, 10.0, 12.0, 13.0]
_HIGHS = [11.0, 12.0, 11.0, 13.0, 14.0]
_LOWS = [9.0, 10.0, 9.0, 11.0, 12.0]
_VOLUMES = [10.0, 20.0, 30.0, 40.0, 50.0]


def _assert_close(actual: float, expected: float) -> None:
    assert actual == pytest.approx(expected, abs=_ABS_TOL)


def _std2(a: float, b: float) -> float:
    """Sample standard deviation (ddof=1) of two values."""
    return abs(a - b) / math.sqrt(2.0)


# -- TC-FEAT-005: rvol_n ------------------------------------------------------
def test_tc_feat_005_rvol_n_matches_hand_computed_values() -> None:
    """Sample std (ddof=1) of the one-bar return over the last n bars, n=2."""
    bars = make_bars(_CLOSES)
    values = RvolN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    _assert_close(values.iloc[2], _std2(math.log(11.0 / 10.0), math.log(10.0 / 11.0)))
    _assert_close(values.iloc[3], _std2(math.log(10.0 / 11.0), math.log(12.0 / 10.0)))
    _assert_close(values.iloc[4], _std2(math.log(12.0 / 10.0), math.log(13.0 / 12.0)))


def test_rvol_n_is_null_until_n_plus_one_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = RvolN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 3 + [False] * 7


# -- TC-FEAT-006: rsi_n -------------------------------------------------------
def test_tc_feat_006_rsi_n_matches_hand_computed_values() -> None:
    """Wilder RSI with n=2 on closes 10, 11, 10, 12, 13."""
    bars = make_bars(_CLOSES)
    values = RsiN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    # Seed: mean gain = (1 + 0) / 2 = 0.5, mean loss = (0 + 1) / 2 = 0.5.
    _assert_close(values.iloc[2], 100.0 - 100.0 / (1.0 + 0.5 / 0.5))
    # avg_gain = (0.5 + 2) / 2 = 1.25, avg_loss = (0.5 + 0) / 2 = 0.25.
    _assert_close(values.iloc[3], 100.0 - 100.0 / (1.0 + 1.25 / 0.25))
    # avg_gain = (1.25 + 1) / 2 = 1.125, avg_loss = (0.25 + 0) / 2 = 0.125.
    _assert_close(values.iloc[4], 100.0 - 100.0 / (1.0 + 1.125 / 0.125))


def test_rsi_n_is_100_when_there_are_no_losses() -> None:
    """A rising series has no average loss, so the RSI is 100."""
    bars = make_bars([10.0, 11.0, 12.0, 13.0, 14.0])
    values = RsiN(n=2).compute(bars)
    _assert_close(values.iloc[2], 100.0)
    _assert_close(values.iloc[3], 100.0)
    _assert_close(values.iloc[4], 100.0)


def test_rsi_n_stays_within_0_to_100() -> None:
    bars = make_bars([100.0 + 10.0 * math.sin(i / 3.0) for i in range(60)])
    values = RsiN(n=14).compute(bars).dropna()
    assert not values.empty
    assert ((values >= 0.0) & (values <= 100.0)).all()


# -- TC-FEAT-007: atr_n -------------------------------------------------------
def test_tc_feat_007_atr_n_matches_hand_computed_values() -> None:
    """Wilder-smoothed true range with n=2."""
    bars = make_bars(_CLOSES, highs=_HIGHS, lows=_LOWS)
    values = AtrN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    # TR_1 = max(12-10, |12-10|, |10-10|) = 2; TR_2 = max(11-9, |11-11|, |9-11|) = 2.
    # Seed = (2 + 2) / 2 = 2; TR_3 = max(13-11, |13-10|, |11-10|) = 3; TR_4 = 2.
    _assert_close(values.iloc[2], 2.0)
    _assert_close(values.iloc[3], (2.0 * 1 + 3.0) / 2)
    _assert_close(values.iloc[4], (2.5 * 1 + 2.0) / 2)


def test_atr_n_is_null_until_n_plus_one_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = AtrN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 3 + [False] * 7


# -- TC-FEAT-008: vol_z_n -----------------------------------------------------
def test_tc_feat_008_vol_z_n_matches_hand_computed_values() -> None:
    """Z-score of the volume over the last n bars, n=2, volumes 10..50."""
    bars = make_bars(_CLOSES, volumes=_VOLUMES)
    values = VolZN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    for row in range(1, 5):
        _assert_close(values.iloc[row], 1.0 / math.sqrt(2.0))


def test_vol_z_n_is_null_until_n_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = VolZN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 2 + [False] * 8


# -- TC-FEAT-014: degenerate series -------------------------------------------
def test_tc_feat_014_constant_volume_makes_the_z_score_null() -> None:
    """std == 0 -> the z-score is null, not a division by zero."""
    bars = make_bars(_CLOSES, volumes=[5.0] * 5)
    assert VolZN(n=2).compute(bars).isna().all()


def test_tc_feat_014_zero_volume_makes_the_z_score_null() -> None:
    bars = make_bars(_CLOSES, volumes=[0.0] * 5)
    assert VolZN(n=2).compute(bars).isna().all()


def test_tc_feat_014_constant_prices_give_a_zero_spread_and_a_neutral_rsi() -> None:
    """A constant series has no gains and no losses: rvol 0, rsi 50."""
    bars = make_bars([10.0] * 5)
    rvol = RvolN(n=2).compute(bars)
    assert math.isnan(rvol.iloc[0])
    assert math.isnan(rvol.iloc[1])
    _assert_close(rvol.iloc[2], 0.0)
    _assert_close(rvol.iloc[3], 0.0)
    rsi = RsiN(n=2).compute(bars)
    _assert_close(rsi.iloc[2], 50.0)
    _assert_close(rsi.iloc[3], 50.0)


def test_tc_feat_014_reported_values_are_never_infinite_or_nan() -> None:
    """No feature may leak an infinity or a NaN into a reported value."""
    bars = make_bars(
        [100.0 + i for i in range(40)],
        volumes=[0.0] * 20 + [10.0] * 20,
    )
    registry = build_registry()
    for feature_id in registry.ids():
        values = registry.compute(feature_id, bars).dropna().to_numpy("float64")
        assert np.isfinite(values).all(), feature_id


# -- gap handling (DATA_SPEC §5) ----------------------------------------------
def test_gap_inside_the_window_nulls_the_dependent_features() -> None:
    """A missing bar nulls the rows whose window covers it."""
    closes = [10.0, 11.0, 10.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    bars = make_bars(closes, missing=[3])
    for feature in (RvolN(n=2), RsiN(n=2), AtrN(n=2)):
        values = feature.compute(bars)
        assert math.isnan(values.iloc[3]), feature.id
        assert math.isnan(values.iloc[4]), feature.id
    vol_z = VolZN(n=2).compute(bars)
    assert math.isnan(vol_z.iloc[3])
    assert math.isnan(vol_z.iloc[4])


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
def test_inv01_oscillators_are_truncation_invariant(
    closes: list[float], row_picks: list[int]
) -> None:
    bars = make_bars(closes)
    rows = sorted({pick % len(bars) for pick in row_picks})
    for feature in (RvolN(n=5), RsiN(n=5), AtrN(n=5), VolZN(n=5)):
        assert_as_of_safe(feature, bars, rows=rows)


def test_inv01_oscillators_pass_on_a_fixed_series() -> None:
    bars = make_bars([100.0 + i * 0.25 for i in range(60)])
    for feature in (RvolN(n=14), RsiN(n=14), AtrN(n=14), VolZN(n=14)):
        assert_as_of_safe(feature, bars, rows=range(0, 60))


# -- registry wiring ----------------------------------------------------------
def test_build_registry_registers_eight_features() -> None:
    registry = build_registry()
    assert registry.ids() == [
        "F-001",
        "F-002",
        "F-003",
        "F-004",
        "F-005",
        "F-006",
        "F-007",
        "F-008",
    ]


def test_registered_features_agree_with_the_spec_table() -> None:
    assert build_registry().spec_mismatches() == []
