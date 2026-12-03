"""Feature store: versioned Parquet feature layer with a deterministic manifest.

DATA_SPEC §4 places the feature layer at
``data/features/{feature_set_version}/{source}/{symbol}/{interval}/`` and marks it
regenerable: it is rewritten only through this module, and every rewrite
produces a manifest hash.

Determinism (T-3.5): the manifest hash is derived from the *content* of the
feature rows, not from the bytes of the Parquet files, so identical inputs
always yield an identical hash. The Parquet byte hashes are recorded separately
as provenance.

May import `common`, `config`, `storage` (ARCHITECTURE §3).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from atr.common.errors import DataError
from atr.common.hashing import hash_json, sha256_hex
from atr.features.indicators import build_registry, resolve_params
from atr.features.registry import FeatureRegistry

FEATURES_ROOT = Path("data") / "features"
MANIFEST_NAME = "manifest.json"

# Columns that identify the series rather than a feature value.
KEY_COLUMNS: tuple[str, ...] = (
    "source",
    "symbol",
    "interval",
    "open_time_ms",
    "close_time_ms",
    "is_missing",
)


@dataclass(frozen=True)
class FeatureFileInfo:
    """Metadata for one written feature parquet file."""

    path: Path
    year: int
    month: int
    rows: int
    sha256: str
    content_sha256: str


class FeatureFileRecord(BaseModel):
    """One feature parquet file as recorded in the feature manifest."""

    model_config = ConfigDict(extra="forbid")

    path: str
    year: int
    month: int
    rows: int
    sha256: str
    content_sha256: str


class FeatureManifest(BaseModel):
    """Provenance manifest for one feature set / series pair (DATA_SPEC §4).

    The manifest carries no timestamp: it describes the content, so an
    unchanged input produces an unchanged manifest.
    """

    model_config = ConfigDict(extra="forbid")

    feature_set_version: str
    source: str
    symbol: str
    interval: str
    feature_ids: list[str]
    params: dict[str, int]
    rows: int
    first_open_ms: int | None
    last_open_ms: int | None
    files: list[FeatureFileRecord] = Field(default_factory=list)
    feature_manifest_hash: str


def feature_dir(
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    *,
    root: str | Path = FEATURES_ROOT,
) -> Path:
    """Return ``data/features/{version}/{source}/{symbol}/{interval}``."""
    return Path(root) / feature_set_version / source / symbol / interval


def _jsonable(value: Any) -> Any:
    """Convert a cell to a JSON-safe scalar (NaN becomes null)."""
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return None if math.isnan(number) else number
    return str(value)


def _content_hash(part: pd.DataFrame) -> str:
    """Hash the content of a feature partition.

    The hash covers the column names and the row values, with nulls encoded as
    JSON ``null``. It is independent of the Parquet encoding, so it is stable
    across rebuilds and across library versions.
    """
    columns = list(part.columns)
    rows: list[list[Any]] = []
    for row in part.itertuples(index=False, name=None):
        rows.append([_jsonable(value) for value in row])
    return hash_json({"columns": columns, "rows": rows})


def _single_value(frame: pd.DataFrame, column: str) -> str:
    """Return the single distinct value of `column`, or raise."""
    values = frame[column].dropna().unique().tolist()
    if len(values) != 1:
        raise DataError(
            f"feature source must hold one {column}, found {sorted(map(str, values))}",
            code="FEATURE_MIXED_SERIES",
        )
    return str(values[0])


def build_feature_frame(
    bars: pd.DataFrame,
    registry: FeatureRegistry,
    *,
    feature_ids: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Compute the feature layer for a clean-schema bar frame.

    The result carries the bar identity columns plus one column per feature id.
    A feature value that is unavailable is null (NaN) — never imputed
    (FR-FEAT-004).

    Raises
    ------
    DataError
        If `bars` is empty or holds more than one series.
    """
    if bars.empty:
        raise DataError("no bars to compute features from", code="FEATURE_NO_DATA")
    ordered = bars.sort_values("open_time_ms").reset_index(drop=True)
    for column in ("open_time_ms", "close_time_ms"):
        if column not in ordered.columns:
            raise DataError(f"feature input needs column {column!r}", code="FEATURE_MISSING_COLUMN")
    source = _single_value(ordered, "source") if "source" in ordered.columns else ""
    symbol = _single_value(ordered, "symbol") if "symbol" in ordered.columns else ""
    interval = _single_value(ordered, "interval") if "interval" in ordered.columns else ""

    values = registry.compute_frame(ordered, feature_ids).reset_index(drop=True)
    out = pd.DataFrame(
        {
            "source": source,
            "symbol": symbol,
            "interval": interval,
            "open_time_ms": ordered["open_time_ms"].astype("int64"),
            "close_time_ms": ordered["close_time_ms"].astype("int64"),
            "is_missing": (
                ordered["is_missing"].astype("bool")
                if "is_missing" in ordered.columns
                else pd.Series([False] * len(ordered), dtype="bool")
            ),
        }
    )
    for feature_id in values.columns:
        out[str(feature_id)] = values[feature_id].to_numpy("float64")
    return out


def write_features(
    frame: pd.DataFrame,
    *,
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    root: str | Path = FEATURES_ROOT,
) -> list[FeatureFileInfo]:
    """Write a feature frame to the versioned store, one file per UTC month.

    The file layout mirrors the clean layer
    (``year=YYYY/month=MM/part-YYYY-MM.parquet``) but the names are
    deterministic, so a rebuild overwrites the same files.

    Returns
    -------
    One :class:`FeatureFileInfo` per month partition written.
    """
    if frame.empty:
        raise DataError("no feature rows to write", code="FEATURE_NO_DATA")
    directory = feature_dir(feature_set_version, source, symbol, interval, root=root)
    stamps = pd.to_datetime(frame["open_time_ms"], unit="ms", utc=True)
    years = stamps.dt.year.to_numpy()
    months = stamps.dt.month.to_numpy()
    out: list[FeatureFileInfo] = []
    for year, month in sorted(set(zip(years.tolist(), months.tolist(), strict=True))):
        mask = (years == year) & (months == month)
        part = frame[mask].sort_values("open_time_ms").reset_index(drop=True)
        if part.empty:
            continue
        path = (
            directory
            / f"year={year:04d}"
            / f"month={month:02d}"
            / f"part-{year:04d}-{month:02d}.parquet"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        part.to_parquet(path, index=False)
        out.append(
            FeatureFileInfo(
                path=path,
                year=int(year),
                month=int(month),
                rows=len(part),
                sha256=sha256_hex(path.read_bytes()),
                content_sha256=_content_hash(part),
            )
        )
    return out


def read_features(
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    *,
    root: str | Path = FEATURES_ROOT,
) -> pd.DataFrame:
    """Read the stored feature frame for a series, sorted by `open_time_ms`.

    Returns an empty frame when nothing is stored.
    """
    directory = feature_dir(feature_set_version, source, symbol, interval, root=root)
    if not directory.is_dir():
        return pd.DataFrame()
    files = sorted(directory.rglob("*.parquet"))
    if not files:
        return pd.DataFrame()
    frames = [pd.read_parquet(path) for path in files]
    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined = combined.drop_duplicates("open_time_ms", keep="last")
    return combined.sort_values("open_time_ms").reset_index(drop=True)


def compute_manifest_hash(
    *,
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    feature_ids: list[str],
    params: Mapping[str, int],
    files: list[FeatureFileInfo],
) -> str:
    """Return the feature manifest hash for a written feature set.

    The hash covers the feature-set identity (version, ids, parameters), the
    series identity, and the content hash of every partition. Identical inputs
    therefore give an identical hash, and any change to the data or to the
    feature definitions changes it.
    """
    return hash_json(
        {
            "feature_set_version": feature_set_version,
            "source": source,
            "symbol": symbol,
            "interval": interval,
            "feature_ids": list(feature_ids),
            "params": {key: int(value) for key, value in sorted(params.items())},
            "partitions": [
                {
                    "year": file.year,
                    "month": file.month,
                    "rows": file.rows,
                    "content_sha256": file.content_sha256,
                }
                for file in files
            ],
        }
    )


def build_and_write_features(
    bars: pd.DataFrame,
    *,
    feature_set_version: str,
    params: Mapping[str, int] | None = None,
    feature_ids: Iterable[str] | None = None,
    registry: FeatureRegistry | None = None,
    root: str | Path = FEATURES_ROOT,
) -> FeatureManifest:
    """Compute the feature layer for `bars` and write it to the store.

    The registry is checked against the DATA_SPEC §7 table before anything is
    written: a registry that disagrees with the spec is a defect, not a
    feature set (FR-FEAT-001).

    Raises
    ------
    DataError
        If `bars` is empty, holds more than one series, or the registry
        disagrees with the spec table.
    """
    resolved = resolve_params(params)
    active = build_registry(resolved) if registry is None else registry
    problems = active.spec_mismatches()
    if problems:
        raise DataError(
            f"registry disagrees with DATA_SPEC section 7: {'; '.join(problems)}",
            code="FEATURE_SPEC_MISMATCH",
        )
    frame = build_feature_frame(bars, active, feature_ids=feature_ids)
    source = _single_value(frame, "source")
    symbol = _single_value(frame, "symbol")
    interval = _single_value(frame, "interval")
    files = write_features(
        frame,
        feature_set_version=feature_set_version,
        source=source,
        symbol=symbol,
        interval=interval,
        root=root,
    )
    manifest = FeatureManifest(
        feature_set_version=feature_set_version,
        source=source,
        symbol=symbol,
        interval=interval,
        feature_ids=active.ids(),
        params=resolved,
        rows=len(frame),
        first_open_ms=int(frame["open_time_ms"].min()),
        last_open_ms=int(frame["open_time_ms"].max()),
        files=[
            FeatureFileRecord(
                path=str(file.path),
                year=file.year,
                month=file.month,
                rows=file.rows,
                sha256=file.sha256,
                content_sha256=file.content_sha256,
            )
            for file in files
        ],
        feature_manifest_hash=compute_manifest_hash(
            feature_set_version=feature_set_version,
            source=source,
            symbol=symbol,
            interval=interval,
            feature_ids=active.ids(),
            params=resolved,
            files=files,
        ),
    )
    write_feature_manifest(manifest, root=root)
    return manifest


def feature_manifest_path(
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    *,
    root: str | Path = FEATURES_ROOT,
) -> Path:
    """Return the manifest path inside the feature series directory."""
    return feature_dir(feature_set_version, source, symbol, interval, root=root) / MANIFEST_NAME


def write_feature_manifest(
    manifest: FeatureManifest,
    *,
    root: str | Path = FEATURES_ROOT,
) -> Path:
    """Write the feature manifest next to the parquet files."""
    path = feature_manifest_path(
        manifest.feature_set_version,
        manifest.source,
        manifest.symbol,
        manifest.interval,
        root=root,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        manifest.model_dump_json(indent=2, exclude_none=False) + "\n",
        encoding="utf-8",
    )
    return path


def read_feature_manifest(
    feature_set_version: str,
    source: str,
    symbol: str,
    interval: str,
    *,
    root: str | Path = FEATURES_ROOT,
) -> FeatureManifest | None:
    """Read the feature manifest for a series, or None if absent/invalid."""
    path = feature_manifest_path(feature_set_version, source, symbol, interval, root=root)
    if not path.is_file():
        return None
    try:
        return FeatureManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
