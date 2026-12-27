"""Unit tests for JASCO spectral ingestion and modality segregation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.ingest import (
    audit_and_export_own_dataset,
    parse_jasco_txt,
    parse_sample_label,
)
from src.utils import get_project_root, load_config


def test_parse_sample_label_variants() -> None:
    sid, stage, uv_min, is_ctrl, gid = parse_sample_label("KÖ")
    assert sid == "KÖ"
    assert stage == "control_before_dark"
    assert np.isnan(uv_min)
    assert is_ctrl is True
    assert gid == "control_pre_dark"

    sid, stage, uv_min, is_ctrl, gid = parse_sample_label("KS")
    assert stage == "control_after_dark"
    assert uv_min == 0.0
    assert is_ctrl is True

    sid, stage, uv_min, is_ctrl, gid = parse_sample_label("120 dk UV")
    assert stage == "uv_irradiated"
    assert uv_min == 120.0
    assert is_ctrl is False
    assert gid == "uv_120min"

    assert parse_sample_label("CeZnO (1)")[1] == "catalyst_ce_zno"
    assert parse_sample_label("Gümüş (2)")[1] == "catalyst_ag3po4"
    assert parse_sample_label("son ürün (1)")[1] == "catalyst_nanocomposite"


def test_parse_all_own_jasco_files_segregated_by_modality() -> None:
    root = get_project_root()
    raw_dir = root / "data" / "raw" / "own"
    txt_files = sorted(raw_dir.glob("*.txt"))
    assert len(txt_files) >= 10

    uv_specs, ftir_specs = [], []
    for txt_path in txt_files:
        spec = parse_jasco_txt(txt_path)
        assert not np.isnan(spec.x_values).any()
        assert not np.isnan(spec.y_values).any()
        assert np.all(np.diff(spec.x_values) > 0)
        if spec.modality == "uv_vis":
            assert len(spec.x_values) == 123
            assert spec.x_unit == "nm"
            uv_specs.append(spec)
        elif spec.modality == "ftir":
            assert len(spec.x_values) == 3736
            assert spec.x_unit == "cm^-1"
            ftir_specs.append(spec)

    assert len(uv_specs) == 10
    assert len(ftir_specs) == 3


def test_audit_segregates_uv_vis_and_ftir_cleanly(tmp_path: Path) -> None:
    root = get_project_root()
    cfg = load_config(root / "config.yaml")
    cfg["paths"]["processed_dir"] = str(tmp_path)
    report = audit_and_export_own_dataset(config=cfg, project_root=root)

    assert report["n_parsed_ok"] == 13
    assert set(report["detected_modalities"]) == {"ftir", "uv_vis"}
    assert report["uv_vis_summary"]["n_spectra"] == 10
    assert report["uv_vis_summary"]["x_unit"] == "nm"
    assert report["ftir_summary"]["n_spectra"] == 3
    assert report["ftir_summary"]["x_unit"] == "cm^-1"
    assert (tmp_path / "own_spectra_wide.csv").exists()
    assert (tmp_path / "own_ftir_wide.csv").exists()
    assert (tmp_path / "own_ftir_harmonized_wide.csv").exists()


def test_parse_synthetic_ftir_jasco_txt(tmp_path: Path) -> None:
    ftir_txt = tmp_path / "sample_ftir.txt"
    content = "\n".join(
        [
            "TITLE\tTest FTIR",
            "DATA TYPE\tINFRARED SPECTRUM",
            "ORIGIN\tJASCO",
            "LOCALE\t1055",
            "XUNITS\tWAVENUMBERS (cm-1)",
            "YUNITS\tABSORBANCE",
            "NPOINTS\t4",
            "XYDATA",
            "4000,0\t0,100",
            "3000,0\t0,250",
            "2000,0\t0,150",
            "400,0\t0,300",
            "",
            "[Detailed Information]",
            "Model name\tFT/IR-4600",
        ]
    )
    ftir_txt.write_text(content, encoding="cp1254")
    spec = parse_jasco_txt(ftir_txt)

    assert spec.modality == "ftir"
    assert spec.x_unit == "cm^-1"
    assert list(spec.x_values) == [400.0, 2000.0, 3000.0, 4000.0]
    assert list(spec.y_values) == [0.300, 0.150, 0.250, 0.100]
