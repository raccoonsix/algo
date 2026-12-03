"""Tests for the `atr features ...` subcommands (T-3.5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atr.cli import main
from bars_fixtures import make_bars


def _write_config(path: Path) -> Path:
    path.write_text(
        "project: {env: dev, seed: 42}\n"
        "data: {source: bitget, symbol: SOLUSDT, interval: 1h}\n"
        "features: {feature_set_version: v1, params: {ret_n: 24, sma_n: 24, ema_n: 24, "
        "rvol_n: 24, rsi_n: 14, atr_n: 14, vol_z_n: 24, dd_n: 168}}\n",
        encoding="utf-8",
    )
    return path


def _write_clean_series(root: Path, count: int = 120) -> None:
    from atr.storage.clean import write_clean

    bars = make_bars([100.0 + i * 0.5 for i in range(count)])
    write_clean(
        bars,
        source="bitget",
        symbol="SOLUSDT",
        interval="1h",
        batch_id="B1",
        root=root / "data" / "clean",
    )


# -- help / wiring ------------------------------------------------------------
def test_features_help_exits() -> None:
    with pytest.raises(SystemExit):
        main(["features", "--help"])


def test_features_without_a_subcommand_exits(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["features"]) == 1


# -- features build -----------------------------------------------------------
def test_features_build_writes_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = _write_config(tmp_path / "c.yaml")
    _write_clean_series(tmp_path)
    monkeypatch.chdir(tmp_path)
    rc = main(["--config", str(cfg), "features", "build"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "OK"
    assert payload["rows"] == 120
    assert payload["feature_set_version"] == "v1"
    assert payload["feature_ids"] == [f"F-{i:03d}" for i in range(1, 12)]
    assert payload["feature_manifest_hash"]
    assert (tmp_path / "data" / "features" / "v1" / "bitget" / "SOLUSDT" / "1h").is_dir()
    assert list((tmp_path / "data" / "features").rglob("*.parquet"))


def test_features_build_is_reproducible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running the command twice gives the same manifest hash."""
    cfg = _write_config(tmp_path / "c.yaml")
    _write_clean_series(tmp_path)
    monkeypatch.chdir(tmp_path)
    main(["--config", str(cfg), "features", "build"])
    first = json.loads(capsys.readouterr().out)["feature_manifest_hash"]
    main(["--config", str(cfg), "features", "build"])
    second = json.loads(capsys.readouterr().out)["feature_manifest_hash"]
    assert first == second


def test_features_build_on_an_empty_series_reports_no_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = _write_config(tmp_path / "c.yaml")
    monkeypatch.chdir(tmp_path)
    rc = main(["--config", str(cfg), "features", "build"])
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "NO_DATA"
    assert not (tmp_path / "data" / "features").exists()


def test_features_build_uses_the_configured_feature_set_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        "project: {env: dev, seed: 42}\n"
        "data: {source: bitget, symbol: SOLUSDT, interval: 1h}\n"
        "features: {feature_set_version: v2}\n",
        encoding="utf-8",
    )
    _write_clean_series(tmp_path)
    monkeypatch.chdir(tmp_path)
    rc = main(["--config", str(cfg), "features", "build"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["feature_set_version"] == "v2"
    assert (tmp_path / "data" / "features" / "v2" / "bitget" / "SOLUSDT" / "1h").is_dir()
