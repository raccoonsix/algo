"""Tests for the feature store (T-3.5).

The store is the versioned feature layer under
``data/features/{feature_set_version}/{source}/{symbol}/{interval}/``. Its
central property is determinism: the same input must always produce the same
manifest hash, and a rebuild must not change the stored content.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atr.common.errors import DataError
from atr.features.indicators import build_registry, resolve_params
from atr.features.registry import FeatureRegistry
from atr.features.store import (
    build_and_write_features,
    build_feature_frame,
    feature_dir,
    read_feature_manifest,
    read_features,
)
from bars_fixtures import make_bars

_CLOSES = [100.0 + i * 0.5 for i in range(120)]


def _bars(count: int = 120) -> pd.DataFrame:
    return make_bars(_CLOSES[:count])


# -- layout -------------------------------------------------------------------
def test_write_uses_the_versioned_layout(tmp_path: Path) -> None:
    manifest = build_and_write_features(
        _bars(), feature_set_version="v1", root=tmp_path / "features"
    )
    expected = feature_dir("v1", "bitget", "SOLUSDT", "1h", root=tmp_path / "features")
    assert expected.is_dir()
    files = sorted(expected.rglob("*.parquet"))
    assert files
    for path in files:
        assert path.parent.name.startswith("month=")
        assert path.parent.parent.name.startswith("year=")
    assert manifest.files


def test_the_feature_set_version_partitions_the_store(tmp_path: Path) -> None:
    build_and_write_features(_bars(), feature_set_version="v1", root=tmp_path / "features")
    build_and_write_features(_bars(), feature_set_version="v2", root=tmp_path / "features")
    root = tmp_path / "features"
    assert (root / "v1" / "bitget" / "SOLUSDT" / "1h").is_dir()
    assert (root / "v2" / "bitget" / "SOLUSDT" / "1h").is_dir()


def test_read_returns_the_stored_features(tmp_path: Path) -> None:
    bars = _bars()
    build_and_write_features(bars, feature_set_version="v1", root=tmp_path / "features")
    stored = read_features("v1", "bitget", "SOLUSDT", "1h", root=tmp_path / "features")
    assert len(stored) == len(bars)
    assert stored["open_time_ms"].tolist() == sorted(bars["open_time_ms"].tolist())
    for feature_id in ("F-001", "F-009", "F-011"):
        assert feature_id in stored.columns


def test_read_of_an_unknown_series_is_empty(tmp_path: Path) -> None:
    assert read_features("v1", "SOLUSDT", "BTCUSDT", "1h", root=tmp_path).empty


# -- determinism --------------------------------------------------------------
def test_rebuild_is_deterministic_hash_equal(tmp_path: Path) -> None:
    """The acceptance criterion of T-3.5: a rebuild gives an equal hash."""
    bars = _bars()
    first = build_and_write_features(bars, feature_set_version="v1", root=tmp_path / "features")
    second = build_and_write_features(bars, feature_set_version="v1", root=tmp_path / "features")
    assert first.feature_manifest_hash == second.feature_manifest_hash
    assert [f.sha256 for f in first.files] == [f.sha256 for f in second.files]
    assert [f.content_sha256 for f in first.files] == [f.content_sha256 for f in second.files]


def test_rebuild_into_a_different_root_gives_the_same_hash(tmp_path: Path) -> None:
    bars = _bars()
    first = build_and_write_features(bars, feature_set_version="v1", root=tmp_path / "a")
    second = build_and_write_features(bars, feature_set_version="v1", root=tmp_path / "b")
    assert first.feature_manifest_hash == second.feature_manifest_hash


def test_rebuild_leaves_the_stored_bytes_unchanged(tmp_path: Path) -> None:
    root = tmp_path / "features"
    bars = _bars()
    build_and_write_features(bars, feature_set_version="v1", root=root)
    before = {path: path.read_bytes() for path in sorted(root.rglob("*.parquet"))}
    build_and_write_features(bars, feature_set_version="v1", root=root)
    after = {path: path.read_bytes() for path in sorted(root.rglob("*.parquet"))}
    assert before == after


def test_the_manifest_file_is_byte_identical_after_a_rebuild(tmp_path: Path) -> None:
    root = tmp_path / "features"
    bars = _bars()
    build_and_write_features(bars, feature_set_version="v1", root=root)
    manifest_file = root / "v1" / "bitget" / "SOLUSDT" / "1h" / "manifest.json"
    before = manifest_file.read_bytes()
    build_and_write_features(bars, feature_set_version="v1", root=root)
    assert manifest_file.read_bytes() == before


def test_the_hash_changes_when_the_data_changes(tmp_path: Path) -> None:
    root = tmp_path / "features"
    first = build_and_write_features(_bars(), feature_set_version="v1", root=root)
    other = make_bars([100.0 + i * 0.75 for i in range(120)])
    second = build_and_write_features(other, feature_set_version="v1", root=root)
    assert first.feature_manifest_hash != second.feature_manifest_hash


def test_the_hash_changes_when_the_parameters_change(tmp_path: Path) -> None:
    root = tmp_path / "features"
    first = build_and_write_features(_bars(), feature_set_version="v1", root=root)
    second = build_and_write_features(
        _bars(), feature_set_version="v1", params={"sma_n": 12}, root=root
    )
    assert first.feature_manifest_hash != second.feature_manifest_hash


def test_the_hash_changes_when_the_feature_set_version_changes(tmp_path: Path) -> None:
    root = tmp_path / "features"
    first = build_and_write_features(_bars(), feature_set_version="v1", root=root)
    second = build_and_write_features(_bars(), feature_set_version="v2", root=root)
    assert first.feature_manifest_hash != second.feature_manifest_hash


# -- manifest -----------------------------------------------------------------
def test_the_manifest_records_the_feature_set(tmp_path: Path) -> None:
    root = tmp_path / "features"
    manifest = build_and_write_features(_bars(), feature_set_version="v1", root=root)
    assert manifest.feature_ids == [f"F-{i:03d}" for i in range(1, 12)]
    assert manifest.params == resolve_params(None)
    assert manifest.rows == 120
    assert manifest.first_open_ms is not None
    assert manifest.last_open_ms is not None
    assert manifest.last_open_ms > manifest.first_open_ms


def test_the_manifest_can_be_read_back(tmp_path: Path) -> None:
    root = tmp_path / "features"
    written = build_and_write_features(_bars(), feature_set_version="v1", root=root)
    read = read_feature_manifest("v1", "bitget", "SOLUSDT", "1h", root=root)
    assert read is not None
    assert read.feature_manifest_hash == written.feature_manifest_hash
    assert read.feature_ids == written.feature_ids


def test_a_missing_manifest_is_none(tmp_path: Path) -> None:
    assert read_feature_manifest("v1", "bitget", "SOLUSDT", "1h", root=tmp_path) is None


# -- values -------------------------------------------------------------------
def test_the_stored_values_match_the_registry(tmp_path: Path) -> None:
    bars = _bars()
    registry = build_registry()
    expected = registry.compute_frame(bars).reset_index(drop=True)
    root = tmp_path / "features"
    build_and_write_features(bars, feature_set_version="v1", root=root)
    stored = read_features("v1", "bitget", "SOLUSDT", "1h", root=root)
    for feature_id in expected.columns:
        left = expected[feature_id].to_numpy("float64")
        right = stored[feature_id].to_numpy("float64")
        assert np.allclose(left, right, equal_nan=True), feature_id


def test_a_gap_row_leaves_the_dependent_features_null(tmp_path: Path) -> None:
    """No imputation: a missing bar leaves null features (FR-FEAT-004)."""
    bars = make_bars(_CLOSES, missing=[60])
    root = tmp_path / "features"
    build_and_write_features(bars, feature_set_version="v1", root=root)
    stored = read_features("v1", "bitget", "SOLUSDT", "1h", root=root)
    gap = stored[stored["open_time_ms"] == bars["open_time_ms"].iloc[60]].iloc[0]
    later = stored[stored["open_time_ms"] == bars["open_time_ms"].iloc[90]].iloc[0]
    assert bool(gap["is_missing"]) is True
    assert math.isnan(float(gap["F-001"]))
    assert math.isnan(float(gap["F-003"]))
    assert math.isnan(float(gap["F-009"]))
    # The gap has left the window by row 90: the features report again.
    assert not math.isnan(float(later["F-003"]))
    assert not math.isnan(float(later["F-009"]))


# -- refusals -----------------------------------------------------------------
def test_an_empty_frame_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DataError) as excinfo:
        build_and_write_features(
            pd.DataFrame(), feature_set_version="v1", root=tmp_path / "features"
        )
    assert excinfo.value.code == "FEATURE_NO_DATA"


def test_a_registry_that_disagrees_with_the_spec_is_refused(tmp_path: Path) -> None:
    """A registry that does not match DATA_SPEC section 7 is a defect."""

    class Broken:
        id = "F-003"
        name = "sma_n"
        unit = "not the documented unit"
        window = 24
        min_periods = 24

        def compute(self, bars: pd.DataFrame) -> pd.Series:
            return pd.Series(0.0, index=bars.index)

    registry = FeatureRegistry()
    registry.register(Broken())
    with pytest.raises(DataError) as excinfo:
        build_and_write_features(
            _bars(),
            feature_set_version="v1",
            registry=registry,
            root=tmp_path / "features",
        )
    assert excinfo.value.code == "FEATURE_SPEC_MISMATCH"
    assert not (tmp_path / "features").exists()


def test_mixed_series_are_refused(tmp_path: Path) -> None:
    bars = _bars()
    other = bars.copy()
    other["symbol"] = "BTCUSDT"
    mixed = pd.concat([bars, other], ignore_index=True)
    with pytest.raises(DataError) as excinfo:
        build_and_write_features(mixed, feature_set_version="v1", root=tmp_path / "features")
    assert excinfo.value.code == "FEATURE_MIXED_SERIES"


def test_the_feature_frame_carries_the_bar_identity() -> None:
    bars = _bars(10)
    frame = build_feature_frame(bars, build_registry())
    assert frame["source"].iloc[0] == "bitget"
    assert frame["symbol"].iloc[0] == "SOLUSDT"
    assert frame["interval"].iloc[0] == "1h"
    assert frame["open_time_ms"].tolist() == bars["open_time_ms"].tolist()
    assert frame["close_time_ms"].tolist() == bars["close_time_ms"].tolist()
