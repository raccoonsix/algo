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
from atr.features.indicators import EmaN, Ret1, RetN, SmaN, build_registry
from atr.features.registry import (
    FEATURE_SPECS,
    Feature,
    FeatureRegistry,
    FeatureSpec,
)

__all__ = [
    "AsOfViolation",
    "EmaN",
    "FEATURE_SPECS",
    "Feature",
    "FeatureRegistry",
    "FeatureSpec",
    "PeekingFeature",
    "Ret1",
    "RetN",
    "SmaN",
    "assert_as_of_safe",
    "assert_features_as_of_safe",
    "build_registry",
    "truncation_violations",
]
