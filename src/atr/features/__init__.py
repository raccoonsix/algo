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
from atr.features.registry import (
    FEATURE_SPECS,
    Feature,
    FeatureRegistry,
    FeatureSpec,
)

__all__ = [
    "AsOfViolation",
    "FEATURE_SPECS",
    "Feature",
    "FeatureRegistry",
    "FeatureSpec",
    "PeekingFeature",
    "assert_as_of_safe",
    "assert_features_as_of_safe",
    "truncation_violations",
]
