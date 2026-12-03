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
    resolve_params,
)
from atr.features.registry import (
    FEATURE_SPECS,
    Feature,
    FeatureRegistry,
    FeatureSpec,
)
from atr.features.store import (
    FEATURES_ROOT,
    FeatureFileInfo,
    FeatureFileRecord,
    FeatureManifest,
    build_and_write_features,
    build_feature_frame,
    compute_manifest_hash,
    feature_dir,
    feature_manifest_path,
    read_feature_manifest,
    read_features,
    write_feature_manifest,
    write_features,
)

__all__ = [
    "AsOfViolation",
    "AtrN",
    "DrawdownFromHighN",
    "EmaN",
    "FEATURES_ROOT",
    "FEATURE_SPECS",
    "Feature",
    "FeatureFileInfo",
    "FeatureFileRecord",
    "FeatureManifest",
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
    "build_and_write_features",
    "build_feature_frame",
    "build_registry",
    "compute_manifest_hash",
    "feature_dir",
    "feature_manifest_path",
    "read_feature_manifest",
    "read_features",
    "resolve_params",
    "truncation_violations",
    "write_feature_manifest",
    "write_features",
]
