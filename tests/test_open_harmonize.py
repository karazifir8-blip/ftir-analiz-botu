"""Unit tests for open FTIR dataset loaders and Stage 3 harmonization logic."""

from __future__ import annotations

import numpy as np
import pytest

from src.harmonize import (
    build_common_wavenumber_grid,
    classify_infra_art_material,
    classify_rruff_chemistry,
    make_harmonized_group_id,
    transmittance_to_absorbance,
)
from src.open_loaders import (
    COMMON_LONG_COLUMNS,
    parse_jcamp_affn_dx,
    parse_rruff_txt,
    records_to_common_long_df,
)
from src.utils import get_project_root


def test_transmittance_to_absorbance_conversion() -> None:
    t = np.array([100.0, 10.0, 1.0, 105.0, 0.0])
    a = transmittance_to_absorbance(t)
    assert a[0] == pytest.approx(0.0, abs=1e-12)
    assert a[1] == pytest.approx(1.0, abs=1e-12)
    assert a[2] == pytest.approx(2.0, abs=1e-12)
    # >100% transmittance drift clipped to 0.0 absorbance rather than negative
    assert a[3] == pytest.approx(0.0, abs=1e-12)
    assert np.isfinite(a[4])


def test_parse_rruff_handles_wrapped_header_text() -> None:
    rruff_dir = get_project_root() / "data" / "raw" / "open" / "RAW"
    matches = sorted(rruff_dir.glob("Cummingtonite__R260010*.txt"))
    assert len(matches) == 1
    rec = parse_rruff_txt(matches[0])
    assert rec.source == "RRUFF"
    assert rec.label == "Cummingtonite"
    assert len(rec.wavenumbers) > 500
    assert np.all(np.diff(rec.wavenumbers) > 0)
    assert len(rec.warnings) >= 1


def test_parse_infra_art_jcamp_dx() -> None:
    ia_dx = (
        get_project_root()
        / "data"
        / "raw"
        / "open"
        / "INFRA-ART_FTIR_Reference_Materials"
        / "INFRA-ART_FTIR_Reference_Materials"
        / "spectra"
        / "raw"
        / "BLK1005.dx"
    )
    header, wn, vals, warnings = parse_jcamp_affn_dx(ia_dx)
    assert len(wn) == 3621
    assert len(vals) == 3621
    assert wn[0] == pytest.approx(380.0)
    assert wn[-1] == pytest.approx(4000.0)
    assert not warnings
    assert "% Transmittance" in header.get("YUNITS", "")


def test_chemical_class_mappers_precision() -> None:
    assert classify_rruff_chemistry("CaCO_3_")[0] == "Carbonate"
    assert classify_rruff_chemistry("NaFe^3+^Si_2_O_6_")[0] == "Silicate"
    assert classify_rruff_chemistry("Ca_5_(PO_4_)_3_F")[0] == "Phosphate"
    assert classify_rruff_chemistry("Fe_2_O_3_")[0] == "Oxide_Hydroxide"

    # INFRA-ART tricky cases
    assert classify_infra_art_material("Alba Albula", "CaCO3", "Powder")[0] == "Carbonate"
    assert classify_infra_art_material("Aegirine", "NaFeSi2O6", "Powder")[0] == "Silicate"
    assert classify_infra_art_material(
        "Cobalt Blue (turquoise dark)", "Cobalt Chrome Aluminate", "Powder"
    )[0] == "Oxide_Hydroxide"
    assert classify_infra_art_material(
        "Alizarin Crimson (Gouache)", "Gum arabic + C.I. Pigment Red 83", "Paint"
    )[0] == "Organic_or_Paint"
    assert classify_infra_art_material(
        "Vivianite (dark blue)", "Iron phosphate, Fe3(PO4)2·8H2O", "Powder"
    )[0] == "Phosphate"


def test_common_long_schema_and_group_id_normalization() -> None:
    rruff_dir = get_project_root() / "data" / "raw" / "open" / "RAW"
    first_file = sorted(rruff_dir.glob("Actinolite__R040063*.txt"))[0]
    rec = parse_rruff_txt(first_file)
    df = records_to_common_long_df([rec])
    assert list(df.columns) == COMMON_LONG_COLUMNS
    assert len(df) == len(rec.wavenumbers)

    g1 = make_harmonized_group_id("INFRA-ART", "Vivianite (dark blue)")
    g2 = make_harmonized_group_id("INFRA-ART", "Vivianite (grey blue)")
    assert g1 == g2 == "infra-art__vivianite"

    grid = build_common_wavenumber_grid(452.0, 3800.0, 4.0)
    assert len(grid) == 838
    assert grid[0] == 452.0
    assert grid[-1] == 3800.0
