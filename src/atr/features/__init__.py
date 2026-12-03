"""`atr.features` — feature registry, as-of harness, market summary (ARCHITECTURE §3).

May import `common`, `config`, `storage` only.
"""

from atr.features.asof import (
    AsOfViolation,
    assert_as_of_safe,
    assert_features_as_of_safe,
    truncation_violations,
)
from atr.features.canary import PeekingFeature
from atr.features.indicators import (
    AtrN,
    DrawdownFromHighN,
    EmaN,
    PeriodsPerYear,
    RangePct,
    Ret1,
    RetN,
    RsiN,
    RvolN,
    SmaN,
    VolZN,
    build_registry,
)
from atr.features.registry import (
    FEATURE_SPECS,
    Feature,
    FeatureRegistry,
    FeatureSpec,
)

__all__ = [
    "AsOfViolation",
    "AtrN",
    "DrawdownFromHighN",
    "EmaN",
    "FEATURE_SPECS",
    "Feature",
    "FeatureRegistry",
    "FeatureSpec",
    "PeekingFeature",
    "PeriodsPerYear",
    "RangePct",
    "Ret1",
    "RetN",
    "RsiN",
    "RvolN",
    "SmaN",
    "VolZN",
    "assert_as_of_safe",
    "assert_features_as_of_safe",
    "build_registry",
    "truncation_violations",
]
