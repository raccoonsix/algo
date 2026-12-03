"""Feature protocol and registry (DATA_SPEC §7, ARCHITECTURE §4).

A feature is a pure function of past and current *closed* bars. Row `i` may use
bars `0..i` only (the as-of rule, ARCHITECTURE §5); a feature that reaches into
the future is caught by the truncation-invariance harness in `atr.features.asof`.

This module holds the framework only: the `Feature` protocol, the spec table
mirroring DATA_SPEC §7, and a registry that maps feature ids to
implementations. The F-001..F-011 implementations land in T-3.2..T-3.4.

May import `common`, `config`, `storage` (ARCHITECTURE §3).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Final, Protocol, runtime_checkable

import pandas as pd
from pydantic import BaseModel, ConfigDict

from atr.common.errors import DataError


@runtime_checkable
class Feature(Protocol):
    """Pure function of closed bars (ARCHITECTURE §4).

    Attributes
    ----------
    id:
        Stable identifier, e.g. ``"F-004"``.
    name:
        Short name used as the output column, e.g. ``"ema_n"``.
    unit:
        Unit of the returned values (DATA_SPEC §7).
    window:
        Number of bars the feature looks back over.
    min_periods:
        Number of bars required before the feature is non-null.
    """

    id: str
    name: str
    unit: str
    window: int
    min_periods: int

    def compute(self, bars: pd.DataFrame) -> pd.Series:
        """Return one value per row of `bars` (the clean schema).

        Row `i` may use bars `0..i` only. The returned Series has the same
        length and order as `bars`; a value that is not available is null
        (``NaN``), never omitted.
        """


class FeatureSpec(BaseModel):
    """Registry entry for one feature (DATA_SPEC §7).

    The spec table is the documented contract; an implementation must agree
    with it (name, unit, window, min_periods).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    formula: str
    unit: str
    window: int | None = None
    min_periods: int | None = None
    null_rule: str = ""


# DATA_SPEC §7, feature registry v1. `window`/`min_periods` are None where the
# spec says "-" (no window, e.g. the constant F-011).
FEATURE_SPECS: Final[dict[str, FeatureSpec]] = {
    spec.id: spec
    for spec in (
        FeatureSpec(
            id="F-001",
            name="ret_1",
            formula="ln(close_i / close_{i-1})",
            unit="log-return (fraction)",
            window=2,
            min_periods=2,
            null_rule="null at first row",
        ),
        FeatureSpec(
            id="F-002",
            name="ret_n",
            formula="ln(close_i / close_{i-n})",
            unit="log-return",
            window=None,
            min_periods=None,
            null_rule="null until n+1 bars",
        ),
        FeatureSpec(
            id="F-003",
            name="sma_n",
            formula="mean(close[i-n+1..i])",
            unit="quote currency",
            window=None,
            min_periods=None,
            null_rule="null until n bars",
        ),
        FeatureSpec(
            id="F-004",
            name="ema_n",
            formula="ema_i = alpha*close_i + (1-alpha)*ema_{i-1}, alpha=2/(n+1)",
            unit="quote currency",
            window=None,
            min_periods=None,
            null_rule="first n-1 rows null (warm-up)",
        ),
        FeatureSpec(
            id="F-005",
            name="rvol_n",
            formula="std(ret_1[i-n+1..i], ddof=1)",
            unit="log-return per bar",
            window=None,
            min_periods=None,
            null_rule="null until enough bars",
        ),
        FeatureSpec(
            id="F-006",
            name="rsi_n",
            formula="Wilder RSI: avg_gain/avg_loss seeded with mean of first n changes",
            unit="0..100",
            window=None,
            min_periods=None,
            null_rule="null until seeded",
        ),
        FeatureSpec(
            id="F-007",
            name="atr_n",
            formula="Wilder-smoothed true range",
            unit="quote currency",
            window=None,
            min_periods=None,
            null_rule="null until seeded",
        ),
        FeatureSpec(
            id="F-008",
            name="vol_z_n",
            formula="(volume_i - mean(volume[i-n+1..i])) / std(volume[i-n+1..i], ddof=1)",
            unit="z-score",
            window=None,
            min_periods=None,
            null_rule="null if std==0",
        ),
        FeatureSpec(
            id="F-009",
            name="range_pct",
            formula="(high_i - low_i) / close_i",
            unit="fraction",
            window=1,
            min_periods=1,
            null_rule="",
        ),
        FeatureSpec(
            id="F-010",
            name="dd_from_high_n",
            formula="close_i / max(close[i-n+1..i]) - 1",
            unit="fraction (<= 0)",
            window=None,
            min_periods=None,
            null_rule="null until n bars",
        ),
        FeatureSpec(
            id="F-011",
            name="periods_per_year",
            formula="365*24*60*60*1000 / interval_ms",
            unit="count",
            window=None,
            min_periods=None,
            null_rule="constant",
        ),
    )
}

_REQUIRED_ATTRS: Final[tuple[str, ...]] = ("id", "name", "unit", "window", "min_periods")


class FeatureRegistry:
    """Maps feature ids to implementations and to their DATA_SPEC §7 entries.

    The registry enforces the documented contract: a registered feature must
    carry the metadata attributes of the :class:`Feature` protocol, its id must
    be unique, and :meth:`spec_mismatches` reports any disagreement with the
    spec table.
    """

    def __init__(self, specs: Mapping[str, FeatureSpec] | None = None) -> None:
        self._specs: dict[str, FeatureSpec] = dict(FEATURE_SPECS if specs is None else specs)
        self._features: dict[str, Feature] = {}

    def register(self, feature: Feature) -> Feature:
        """Register `feature` and return it (allows chaining).

        Raises
        ------
        DataError
            If the object lacks the protocol's metadata attributes, or if its
            id is already registered.
        """
        missing = [a for a in _REQUIRED_ATTRS if not hasattr(feature, a)]
        if missing:
            raise DataError(
                f"feature is missing required attributes: {missing}", code="FEATURE_INVALID"
            )
        feature_id = str(feature.id)
        if not feature_id:
            raise DataError("feature id must not be empty", code="FEATURE_INVALID")
        if feature_id in self._features:
            raise DataError(f"feature {feature_id} is already registered", code="FEATURE_DUPLICATE")
        self._features[feature_id] = feature
        return feature

    def get(self, feature_id: str) -> Feature:
        """Return the registered feature.

        Raises
        ------
        DataError
            If `feature_id` is not registered.
        """
        try:
            return self._features[feature_id]
        except KeyError:
            known = ", ".join(self.ids()) or "none"
            raise DataError(
                f"unknown feature {feature_id!r}; registered: {known}",
                code="FEATURE_NOT_FOUND",
            ) from None

    def ids(self) -> list[str]:
        """Return the registered feature ids, sorted."""
        return sorted(self._features)

    def specs(self) -> list[FeatureSpec]:
        """Return the spec table entries, sorted by id."""
        return [self._specs[fid] for fid in sorted(self._specs)]

    def spec(self, feature_id: str) -> FeatureSpec:
        """Return the spec entry for `feature_id`.

        Raises
        ------
        DataError
            If the id has no spec entry.
        """
        try:
            return self._specs[feature_id]
        except KeyError:
            raise DataError(
                f"no DATA_SPEC entry for feature {feature_id!r}", code="FEATURE_SPEC_MISSING"
            ) from None

    def compute(self, feature_id: str, bars: pd.DataFrame) -> pd.Series:
        """Compute one registered feature over `bars`."""
        return self.get(feature_id).compute(bars)

    def compute_frame(
        self, bars: pd.DataFrame, feature_ids: Iterable[str] | None = None
    ) -> pd.DataFrame:
        """Compute several features into one frame, one column per feature id.

        The frame is indexed by ``open_time_ms`` when `bars` carries it, so the
        result can be joined onto the clean layer directly.
        """
        wanted = list(self._features) if feature_ids is None else list(feature_ids)
        data = {fid: self.compute(fid, bars) for fid in wanted}
        out = pd.DataFrame(data, index=bars.index)
        if "open_time_ms" in bars.columns:
            out.index = pd.Index(bars["open_time_ms"].to_numpy(), name="open_time_ms")
        return out

    def spec_mismatches(self) -> list[str]:
        """Describe registered features that disagree with the spec table.

        An empty list means every registered feature matches DATA_SPEC §7 in
        id, name, unit, window and min_periods.
        """
        problems: list[str] = []
        for feature_id, feature in sorted(self._features.items()):
            spec = self._specs.get(feature_id)
            if spec is None:
                problems.append(f"{feature_id}: no DATA_SPEC section 7 entry")
                continue
            for attr in ("name", "unit"):
                actual = getattr(feature, attr)
                if actual != getattr(spec, attr):
                    problems.append(
                        f"{feature_id}: {attr}={actual!r} but spec says {getattr(spec, attr)!r}"
                    )
            for attr in ("window", "min_periods"):
                expected = getattr(spec, attr)
                if expected is None:
                    continue
                actual = getattr(feature, attr)
                if actual != expected:
                    problems.append(f"{feature_id}: {attr}={actual!r} but spec says {expected!r}")
        return problems

    def __len__(self) -> int:
        return len(self._features)

    def __contains__(self, feature_id: object) -> bool:
        return feature_id in self._features
