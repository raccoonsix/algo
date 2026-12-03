"""Feature registry tests (DATA_SPEC §7, T-3.1).

The registry is the framework every real feature lands in (T-3.2..T-3.4), so
these tests pin the parts the specs depend on: the spec table itself, the
registration rules, and the consistency check against DATA_SPEC §7.
"""

from __future__ import annotations

import pandas as pd
import pytest
from pydantic import ValidationError

from atr.common.errors import DataError
from atr.features.registry import FEATURE_SPECS, FeatureRegistry, FeatureSpec
from bars_fixtures import make_bars


class _FakeFeature:
    """Minimal object satisfying the `Feature` protocol."""

    id = "F-003"
    name = "sma_n"
    unit = "quote currency"
    window = 24
    min_periods = 24

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        return bars["close"].astype("float64").rolling(24, min_periods=24).mean()


def test_spec_table_covers_f001_to_f011() -> None:
    """DATA_SPEC §7 registers F-001..F-011."""
    assert sorted(FEATURE_SPECS) == [f"F-{i:03d}" for i in range(1, 12)]


@pytest.mark.parametrize(
    ("feature_id", "name", "unit"),
    [
        ("F-001", "ret_1", "log-return (fraction)"),
        ("F-002", "ret_n", "log-return"),
        ("F-003", "sma_n", "quote currency"),
        ("F-004", "ema_n", "quote currency"),
        ("F-005", "rvol_n", "log-return per bar"),
        ("F-006", "rsi_n", "0..100"),
        ("F-007", "atr_n", "quote currency"),
        ("F-008", "vol_z_n", "z-score"),
        ("F-009", "range_pct", "fraction"),
        ("F-010", "dd_from_high_n", "fraction (<= 0)"),
        ("F-011", "periods_per_year", "count"),
    ],
)
def test_spec_names_and_units_match_the_spec(feature_id: str, name: str, unit: str) -> None:
    spec = FEATURE_SPECS[feature_id]
    assert spec.name == name
    assert spec.unit == unit


def test_specs_are_immutable() -> None:
    with pytest.raises(ValidationError):
        FEATURE_SPECS["F-001"].name = "other"


def test_register_and_get() -> None:
    registry = FeatureRegistry()
    feature = _FakeFeature()
    assert registry.register(feature) is feature
    assert registry.get("F-003") is feature
    assert "F-003" in registry
    assert len(registry) == 1
    assert registry.ids() == ["F-003"]


def test_register_rejects_duplicate_id() -> None:
    registry = FeatureRegistry()
    registry.register(_FakeFeature())
    with pytest.raises(DataError) as excinfo:
        registry.register(_FakeFeature())
    assert excinfo.value.code == "FEATURE_DUPLICATE"


def test_register_rejects_object_without_metadata() -> None:
    class Broken:
        id = "F-003"

    with pytest.raises(DataError) as excinfo:
        FeatureRegistry().register(Broken())  # type: ignore[arg-type]
    assert excinfo.value.code == "FEATURE_INVALID"


def test_get_unknown_feature_raises() -> None:
    with pytest.raises(DataError) as excinfo:
        FeatureRegistry().get("F-999")
    assert excinfo.value.code == "FEATURE_NOT_FOUND"


def test_spec_lookup_of_unknown_id_raises() -> None:
    with pytest.raises(DataError) as excinfo:
        FeatureRegistry().spec("F-999")
    assert excinfo.value.code == "FEATURE_SPEC_MISSING"


def test_spec_mismatches_reports_disagreement_with_the_spec() -> None:
    """A feature whose metadata drifts from DATA_SPEC §7 is reported."""
    registry = FeatureRegistry()
    registry.register(_FakeFeature())
    assert registry.spec_mismatches() == []

    class WrongUnit(_FakeFeature):
        unit = "percent"

    registry = FeatureRegistry()
    registry.register(WrongUnit())
    problems = registry.spec_mismatches()
    assert len(problems) == 1
    assert "unit" in problems[0]


def test_spec_mismatches_reports_feature_without_a_spec_entry() -> None:
    class Unknown(_FakeFeature):
        id = "F-999"

    registry = FeatureRegistry()
    registry.register(Unknown())
    problems = registry.spec_mismatches()
    assert len(problems) == 1
    assert "F-999" in problems[0]


def test_spec_mismatches_ignores_window_when_the_spec_has_none() -> None:
    """`n`-parameterized features have no fixed window in DATA_SPEC §7."""

    class RetN(_FakeFeature):
        id = "F-002"
        name = "ret_n"
        unit = "log-return"
        window = 25
        min_periods = 25

    registry = FeatureRegistry()
    registry.register(RetN())
    assert registry.spec_mismatches() == []


def test_compute_frame_has_one_column_per_feature_and_an_open_time_index() -> None:
    registry = FeatureRegistry()
    registry.register(_FakeFeature())
    bars = make_bars([100.0 + i for i in range(30)])
    frame = registry.compute_frame(bars)
    assert list(frame.columns) == ["F-003"]
    assert frame.index.name == "open_time_ms"
    assert list(frame.index) == list(bars["open_time_ms"])


def test_compute_frame_can_select_a_subset() -> None:
    registry = FeatureRegistry()
    registry.register(_FakeFeature())
    bars = make_bars([100.0 + i for i in range(30)])
    with pytest.raises(DataError):
        registry.compute_frame(bars, ["F-404"])


def test_feature_spec_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        FeatureSpec(id="F-001", name="ret_1", formula="x", unit="y", surprise=1)  # type: ignore[call-arg]
