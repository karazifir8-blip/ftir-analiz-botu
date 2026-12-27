"""Unit tests for own TÜBİTAK catalyst ATR-FTIR loader and compatibility checks."""

from __future__ import annotations

import numpy as np
import pytest

from src.open_loaders import COMMON_LONG_COLUMNS
from src.own_ftir import (
    load_own_ftir_dataset,
    parse_jasco_own_ftir,
    run_own_ftir_harmonization_and_analysis,
)
from src.utils import get_project_root, load_config


def test_parse_own_ftir_comma_and_dot_decimals() -> None:
    ftir_dir = get_project_root() / "data" / "raw" / "own_ftir"
    records = load_own_ftir_dataset(ftir_dir)
    assert len(records) == 3

    by_id = {r.sample_id: r for r in records}
    assert set(by_id) == {"CeZnO (1)", "Gümüş (2)", "son ürün (1)"}

    for sid, rec in by_id.items():
        assert len(rec.wavenumbers) == 3736
        assert len(rec.intensities) == 3736
        assert rec.wavenumbers[0] == pytest.approx(399.1927, abs=1e-3)
        assert rec.wavenumbers[-1] == pytest.approx(4000.6047, abs=1e-3)
        assert rec.source == "OWN_TUBITAK_2209A"
        assert "FT/IR-4700typeA" in rec.instrument
        assert "ATR PRO ONE" in rec.technique
        assert not rec.warnings

    # CeZnO comma-decimal first point check
    assert by_id["CeZnO (1)"].intensities[0] == pytest.approx(18.1713, abs=1e-4)
    # Gümüş dot-decimal first point check
    assert by_id["Gümüş (2)"].intensities[0] == pytest.approx(76.1297, abs=1e-4)


def test_own_ftir_harmonization_and_preprocessing_compatibility(tmp_path) -> None:
    root = get_project_root()
    cfg = load_config(root / "config.yaml")
    cfg["paths"]["processed_dir"] = str(tmp_path)
    cfg["paths"]["figures_dir"] = str(tmp_path / "figs")

    report = run_own_ftir_harmonization_and_analysis(config=cfg, project_root=root)
    assert report["n_own_ftir"] == 3
    assert report["common_schema_columns"] == COMMON_LONG_COLUMNS
    assert report["compatibility_verdict"]["grid_coverage_ok"] is True

    for chk in report["preprocessing_compatibility"]:
        assert chk["nan_count"] == 0
        assert chk["snv_std"] == pytest.approx(1.0, abs=1e-3)
        assert chk["l2_norm"] == pytest.approx(1.0, abs=1e-3)

    assert (tmp_path / "own_ftir_common_long.csv").exists()
    assert (tmp_path / "own_ftir_harmonized_wide.csv").exists()
    assert (tmp_path / "figs" / "10_own_ftir_3samples_comparison.png").exists()
