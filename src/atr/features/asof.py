"""As-of harness: truncation-invariance checking (INV-01, INV-16).

ARCHITECTURE §5 defines the canonical test for the as-of rule: for any row
`i`, a feature computed on ``bars[:i+1]`` must equal row `i` of the same
feature computed on the full series. A feature that peeks into the future
fails this check, because truncating the series removes the bar it read.

This module provides that check as reusable production code so it can guard
features (here) and strategies (T-5.5) alike, and so a negative test can
prove the guard actually fails (INV-16).

May import `common`, `config`, `storage` (ARCHITECTURE §3).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

import pandas as pd

from atr.common.errors import DataError, LeakageGuardError
from atr.features.registry import Feature

# Rows checked by default when the caller does not name any.
DEFAULT_CHECK_ROWS: Final[int] = 5

# ARCHITECTURE §5 asks for bit-identical equality. Rolling implementations
# accumulate floating-point error in a running sum, so the practical form of
# that requirement is an equality within these tolerances.
REL_TOL: Final[float] = 1e-9
ABS_TOL: Final[float] = 1e-12


@dataclass(frozen=True)
class AsOfViolation:
    """One row where the feature disagrees with its truncated recomputation."""

    feature_id: str
    row: int
    expected: float
    actual: float

    def describe(self) -> str:
        """Return a one-line description of the mismatch."""
        return f"{self.feature_id} row {self.row}: full={self.expected!r} truncated={self.actual!r}"


def _close(left: float, right: float, rel_tol: float, abs_tol: float) -> bool:
    """Compare two values, treating NaN as equal only to NaN."""
    left_nan = math.isnan(left)
    right_nan = math.isnan(right)
    if left_nan or right_nan:
        return left_nan and right_nan
    return math.isclose(left, right, rel_tol=rel_tol, abs_tol=abs_tol)


def _resolve_rows(total: int, rows: Sequence[int] | None) -> list[int]:
    """Return the row indices to check."""
    if rows is None:
        return list(range(max(0, total - DEFAULT_CHECK_ROWS), total))
    resolved: list[int] = []
    for row in rows:
        if row < 0 or row >= total:
            raise DataError(
                f"row {row} is outside the bar range 0..{total - 1}",
                code="ASOF_ROW_OUT_OF_RANGE",
            )
        resolved.append(row)
    return resolved


def truncation_violations(
    feature: Feature,
    bars: pd.DataFrame,
    *,
    rows: Sequence[int] | None = None,
    rel_tol: float = REL_TOL,
    abs_tol: float = ABS_TOL,
) -> list[AsOfViolation]:
    """Return the rows where `feature` breaks truncation invariance.

    Parameters
    ----------
    feature:
        The feature under test.
    bars:
        Clean-schema bars, oldest first.
    rows:
        Row indices to check. Defaults to the last `DEFAULT_CHECK_ROWS` rows.
    rel_tol, abs_tol:
        Tolerances for the equality check (see module docstring).

    Returns
    -------
    One :class:`AsOfViolation` per row whose truncated recomputation differs
    from the full-series value. An empty list means the feature is as-of safe
    on the checked rows.
    """
    total = len(bars)
    if total == 0:
        return []
    full = feature.compute(bars)
    if len(full) != total:
        raise DataError(
            f"feature {feature.id} returned {len(full)} values for {total} bars",
            code="FEATURE_LENGTH_MISMATCH",
        )
    violations: list[AsOfViolation] = []
    for row in _resolve_rows(total, rows):
        truncated = feature.compute(bars.iloc[: row + 1])
        if len(truncated) != row + 1:
            raise DataError(
                f"feature {feature.id} returned {len(truncated)} values for {row + 1} bars",
                code="FEATURE_LENGTH_MISMATCH",
            )
        expected = float(full.iloc[row])
        actual = float(truncated.iloc[-1])
        if not _close(expected, actual, rel_tol, abs_tol):
            violations.append(AsOfViolation(feature.id, row, expected, actual))
    return violations


def assert_as_of_safe(
    feature: Feature,
    bars: pd.DataFrame,
    *,
    rows: Sequence[int] | None = None,
    rel_tol: float = REL_TOL,
    abs_tol: float = ABS_TOL,
) -> None:
    """Raise `LeakageGuardError` if `feature` breaks truncation invariance.

    Raises
    ------
    LeakageGuardError
        If the feature reads information from the future (INV-01, INV-16).
    """
    violations = truncation_violations(feature, bars, rows=rows, rel_tol=rel_tol, abs_tol=abs_tol)
    if violations:
        raise LeakageGuardError(
            "as-of rule violated: " + "; ".join(v.describe() for v in violations),
            code="FEATURE_LOOK_AHEAD",
        )


def assert_features_as_of_safe(
    features: Iterable[Feature],
    bars: pd.DataFrame,
    *,
    rows: Sequence[int] | None = None,
    rel_tol: float = REL_TOL,
    abs_tol: float = ABS_TOL,
) -> None:
    """Raise `LeakageGuardError` if any of `features` breaks the as-of rule."""
    for feature in features:
        assert_as_of_safe(feature, bars, rows=rows, rel_tol=rel_tol, abs_tol=abs_tol)
