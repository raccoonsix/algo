"""Golden tests for F-001..F-004 (TC-FEAT-001..004, 012, 013; T-3.2).

Expected values are hand-computed from DATA_SPEC §7 and written out literally,
so a change in the implementation cannot silently redefine the formula.
Equality is exact to 1e-12 (TEST_PLAN TC-FEAT-001..011).

INV-01 (truncation invariance) is re-run against the real features here, on top
of the property test in `tests/test_features_asof.py`.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from atr.common.errors import DataError
from atr.features.asof import assert_as_of_safe
from atr.features.indicators import EmaN, Ret1, RetN, SmaN, build_registry
from bars_fixtures import make_bars

_ABS_TOL = 1e-12


def _assert_close(actual: float, expected: float) -> None:
    assert actual == pytest.approx(expected, abs=_ABS_TOL)


# -- TC-FEAT-001: ret_1 -------------------------------------------------------
def test_tc_feat_001_ret_1_matches_hand_computed_values() -> None:
    """ln(close_i / close_{i-1}) on closes 100, 110, 121, 133.1."""
    bars = make_bars([100.0, 110.0, 121.0, 133.1])
    values = Ret1().compute(bars)
    assert math.isnan(values.iloc[0])
    _assert_close(values.iloc[1], math.log(110.0 / 100.0))
    _assert_close(values.iloc[2], math.log(121.0 / 110.0))
    _assert_close(values.iloc[3], math.log(133.1 / 121.0))


# -- TC-FEAT-002: ret_n -------------------------------------------------------
def test_tc_feat_002_ret_n_matches_hand_computed_values() -> None:
    """ln(close_i / close_{i-n}) with n=2 on closes 100, 110, 121, 133.1."""
    bars = make_bars([100.0, 110.0, 121.0, 133.1])
    values = RetN(n=2).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    _assert_close(values.iloc[2], math.log(121.0 / 100.0))
    _assert_close(values.iloc[3], math.log(133.1 / 110.0))


def test_ret_n_uses_the_configured_window() -> None:
    bars = make_bars([100.0, 110.0, 121.0, 133.1, 146.41])
    values = RetN(n=3).compute(bars)
    assert math.isnan(values.iloc[2])
    _assert_close(values.iloc[3], math.log(133.1 / 100.0))


# -- TC-FEAT-003: sma_n -------------------------------------------------------
def test_tc_feat_003_sma_n_matches_hand_computed_values() -> None:
    """mean(close[i-n+1..i]) with n=3 on closes 10, 20, 30, 40."""
    bars = make_bars([10.0, 20.0, 30.0, 40.0])
    values = SmaN(n=3).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    _assert_close(values.iloc[2], 20.0)
    _assert_close(values.iloc[3], 30.0)


# -- TC-FEAT-004: ema_n -------------------------------------------------------
def test_tc_feat_004_ema_n_matches_hand_computed_values() -> None:
    """alpha = 2/(n+1) = 0.5, ema_0 = close_0, on closes 10, 20, 30, 40."""
    bars = make_bars([10.0, 20.0, 30.0, 40.0])
    values = EmaN(n=3).compute(bars)
    assert math.isnan(values.iloc[0])
    assert math.isnan(values.iloc[1])
    _assert_close(values.iloc[2], 22.5)  # 0.5*30 + 0.5*(0.5*20 + 0.5*10)
    _assert_close(values.iloc[3], 31.25)  # 0.5*40 + 0.5*22.5


# -- TC-FEAT-012: warm-up / null behaviour ------------------------------------
def test_tc_feat_012_ret_1_is_null_at_the_first_row_only() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = Ret1().compute(bars)
    assert values.isna().tolist() == [True] + [False] * 9


def test_tc_feat_012_ret_n_is_null_until_n_plus_one_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = RetN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 3 + [False] * 7


def test_tc_feat_012_sma_n_is_null_until_n_bars() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = SmaN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 2 + [False] * 8


def test_tc_feat_012_ema_n_nulls_the_first_n_minus_one_rows() -> None:
    bars = make_bars([100.0 + i for i in range(10)])
    values = EmaN(n=3).compute(bars)
    assert values.isna().tolist() == [True] * 2 + [False] * 8


def test_features_are_null_on_a_series_shorter_than_min_periods() -> None:
    bars = make_bars([100.0, 101.0])
    assert RetN(n=3).compute(bars).isna().all()
    assert SmaN(n=3).compute(bars).isna().all()
    assert EmaN(n=3).compute(bars).isna().all()


# -- TC-FEAT-013: a gap row inside the window nulls the dependent features ----
def test_tc_feat_013_gap_row_inside_the_window_nulls_dependent_features() -> None:
    """Closes 10, 20, 30, <gap>, 50, 60, 70."""
    bars = make_bars([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0], missing=[3])
    assert bars.loc[3, "is_missing"]

    ret_1 = Ret1().compute(bars)
    assert math.isnan(ret_1.iloc[3])
    assert math.isnan(ret_1.iloc[4])  # window [3, 4] holds the gap
    _assert_close(ret_1.iloc[5], math.log(60.0 / 50.0))

    ret_n = RetN(n=2).compute(bars)
    assert math.isnan(ret_n.iloc[3])
    assert math.isnan(ret_n.iloc[4])
    assert math.isnan(ret_n.iloc[5])  # window [3, 4, 5] holds the gap
    _assert_close(ret_n.iloc[6], math.log(70.0 / 50.0))

    sma = SmaN(n=3).compute(bars)
    assert math.isnan(sma.iloc[3])
    assert math.isnan(sma.iloc[4])
    assert math.isnan(sma.iloc[5])
    _assert_close(sma.iloc[6], 60.0)  # mean(50, 60, 70)

    ema = EmaN(n=3).compute(bars)
    assert math.isnan(ema.iloc[3])
    assert math.isnan(ema.iloc[4])
    assert math.isnan(ema.iloc[5])
    # The gap does not update the average: it resumes from the last valid
    # value (22.5 after row 2) and only reports again once the gap leaves
    # the window (DECISIONS D-021).
    _assert_close(ema.iloc[6], 59.0625)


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
def test_inv01_real_features_are_truncation_invariant(
    closes: list[float], row_picks: list[int]
) -> None:
    bars = make_bars(closes)
    rows = sorted({pick % len(bars) for pick in row_picks})
    for feature in (Ret1(), RetN(n=5), SmaN(n=5), EmaN(n=5)):
        assert_as_of_safe(feature, bars, rows=rows)


def test_inv01_real_features_pass_on_a_fixed_series() -> None:
    bars = make_bars([100.0 + i * 0.25 for i in range(60)])
    for feature in (Ret1(), RetN(n=24), SmaN(n=24), EmaN(n=24)):
        assert_as_of_safe(feature, bars, rows=range(0, 60))


# -- registry wiring ----------------------------------------------------------
def test_build_registry_registers_the_implemented_features() -> None:
    registry = build_registry()
    for feature_id in ("F-001", "F-002", "F-003", "F-004"):
        assert feature_id in registry


def test_build_registry_uses_the_configured_parameters() -> None:
    registry = build_registry({"ret_n": 10, "sma_n": 12, "ema_n": 14})
    assert registry.get("F-002").window == 11
    assert registry.get("F-003").window == 12
    assert registry.get("F-004").window == 14


def test_registered_features_agree_with_the_spec_table() -> None:
    assert build_registry().spec_mismatches() == []


def test_feature_parameters_must_be_positive() -> None:
    with pytest.raises(DataError) as excinfo:
        RetN(n=0)
    assert excinfo.value.code == "FEATURE_BAD_PARAM"


def test_compute_frame_produces_one_column_per_feature() -> None:
    bars = make_bars([100.0 + i for i in range(30)])
    frame = build_registry().compute_frame(bars, ["F-001", "F-002", "F-003", "F-004"])
    assert list(frame.columns) == ["F-001", "F-002", "F-003", "F-004"]
    assert not np.isinf(frame.to_numpy(dtype="float64")).any()
