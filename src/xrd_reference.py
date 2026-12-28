"""Lightweight crystallographic powder XRD phase reference table and search-match engine.

Stores only top verified (d-spacing [Å], relative intensity [%], hkl) peak reflections for
common synthetic laboratory materials, catalysts, pharmaceuticals/excipients, and RRUFF/ICDD
mineral phases (< 100 KB total JSON, < 1 MB RAM).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from src.utils import get_project_root


# Verified crystallographic reflections: (d_spacing_angstrom, rel_intensity_pct, hkl)
XRD_BUILTIN_PHASES: list[dict[str, Any]] = [
    {
        "phase_id": "zno_wurtzite",
        "phase_name": "ZnO (Wurtzite)",
        "formula": "ZnO",
        "crystal_system": "Hexagonal (P6₃mc)",
        "reference_code": "ICDD 36-1451",
        "peaks": [
            [2.814, 57.0, "(100)"], [2.603, 44.0, "(002)"], [2.476, 100.0, "(101)"],
            [1.911, 23.0, "(102)"], [1.625, 32.0, "(110)"], [1.477, 27.0, "(103)"],
            [1.406, 4.0, "(200)"], [1.378, 21.0, "(112)"], [1.359, 12.0, "(201)"],
        ],
    },
    {
        "phase_id": "tio2_anatase",
        "phase_name": "TiO₂ (Anatase)",
        "formula": "TiO₂",
        "crystal_system": "Tetragonal (I4₁/amd)",
        "reference_code": "ICDD 21-1272",
        "peaks": [
            [3.520, 100.0, "(101)"], [2.431, 8.0, "(103)"], [2.378, 20.0, "(004)"],
            [2.332, 10.0, "(112)"], [1.893, 35.0, "(200)"], [1.701, 20.0, "(105)"],
            [1.667, 20.0, "(211)"], [1.494, 6.0, "(213)"], [1.481, 14.0, "(204)"],
            [1.364, 6.0, "(116)"],
        ],
    },
    {
        "phase_id": "tio2_rutile",
        "phase_name": "TiO₂ (Rutile)",
        "formula": "TiO₂",
        "crystal_system": "Tetragonal (P4₂/mnm)",
        "reference_code": "ICDD 21-1276",
        "peaks": [
            [3.247, 100.0, "(110)"], [2.487, 50.0, "(101)"], [2.300, 8.0, "(200)"],
            [2.188, 25.0, "(111)"], [2.054, 10.0, "(210)"], [1.688, 60.0, "(211)"],
            [1.624, 20.0, "(220)"], [1.480, 10.0, "(002)"], [1.360, 20.0, "(301)"],
        ],
    },
    {
        "phase_id": "ag3po4_cubic",
        "phase_name": "Ag₃PO₄ (Silver Phosphate)",
        "formula": "Ag₃PO₄",
        "crystal_system": "Cubic (P4̄3n)",
        "reference_code": "ICDD 06-0505",
        "peaks": [
            [4.246, 18.0, "(110)"], [3.003, 100.0, "(200)"], [2.686, 20.0, "(210)"],
            [2.451, 45.0, "(211)"], [2.125, 8.0, "(220)"], [1.898, 12.0, "(310)"],
            [1.735, 10.0, "(222)"], [1.668, 12.0, "(320)"], [1.606, 15.0, "(321)"],
        ],
    },
    {
        "phase_id": "ag_fcc",
        "phase_name": "Ag (Metallic Silver)",
        "formula": "Ag",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 04-0783",
        "peaks": [
            [2.359, 100.0, "(111)"], [2.044, 40.0, "(200)"], [1.445, 25.0, "(220)"],
            [1.231, 26.0, "(311)"], [1.180, 12.0, "(222)"], [1.022, 4.0, "(400)"],
        ],
    },
    {
        "phase_id": "ceo2_fluorite",
        "phase_name": "CeO₂ (Cerianite / Fluorite)",
        "formula": "CeO₂",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 34-0394",
        "peaks": [
            [3.124, 100.0, "(111)"], [2.706, 28.0, "(200)"], [1.913, 52.0, "(220)"],
            [1.632, 40.0, "(311)"], [1.562, 8.0, "(222)"], [1.353, 6.0, "(400)"],
            [1.241, 14.0, "(331)"], [1.210, 10.0, "(420)"],
        ],
    },
    {
        "phase_id": "cuo_tenorite",
        "phase_name": "CuO (Tenorite)",
        "formula": "CuO",
        "crystal_system": "Monoclinic (C2/c)",
        "reference_code": "ICDD 48-1548",
        "peaks": [
            [2.753, 35.0, "(110)"], [2.524, 100.0, "(-111)"], [2.324, 96.0, "(111)"],
            [1.868, 25.0, "(-202)"], [1.711, 8.0, "(020)"], [1.582, 14.0, "(202)"],
            [1.506, 20.0, "(-113)"], [1.408, 15.0, "(-311)"], [1.376, 18.0, "(220)"],
        ],
    },
    {
        "phase_id": "cu2o_cuprite",
        "phase_name": "Cu₂O (Cuprite)",
        "formula": "Cu₂O",
        "crystal_system": "Cubic (Pn3̄m)",
        "reference_code": "ICDD 05-0667",
        "peaks": [
            [3.020, 12.0, "(110)"], [2.465, 100.0, "(111)"], [2.135, 37.0, "(200)"],
            [1.743, 4.0, "(211)"], [1.510, 27.0, "(220)"], [1.287, 17.0, "(311)"],
            [1.233, 4.0, "(222)"],
        ],
    },
    {
        "phase_id": "cu_fcc",
        "phase_name": "Cu (Metallic Copper)",
        "formula": "Cu",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 04-0836",
        "peaks": [
            [2.088, 100.0, "(111)"], [1.808, 46.0, "(200)"], [1.278, 20.0, "(220)"],
            [1.090, 17.0, "(311)"], [1.044, 5.0, "(222)"],
        ],
    },
    {
        "phase_id": "fe3o4_magnetite",
        "phase_name": "Fe₃O₄ (Magnetite)",
        "formula": "Fe₃O₄",
        "crystal_system": "Cubic Spinel (Fd3̄m)",
        "reference_code": "ICDD 19-0629",
        "peaks": [
            [4.846, 8.0, "(111)"], [2.966, 30.0, "(220)"], [2.532, 100.0, "(311)"],
            [2.424, 8.0, "(222)"], [2.098, 20.0, "(400)"], [1.714, 12.0, "(422)"],
            [1.615, 30.0, "(511)"], [1.484, 40.0, "(440)"], [1.280, 10.0, "(533)"],
        ],
    },
    {
        "phase_id": "fe2o3_hematite",
        "phase_name": "α-Fe₂O₃ (Hematite)",
        "formula": "α-Fe₂O₃",
        "crystal_system": "Trigonal (R3̄c)",
        "reference_code": "ICDD 33-0664",
        "peaks": [
            [3.684, 30.0, "(012)"], [2.700, 100.0, "(104)"], [2.519, 70.0, "(110)"],
            [2.207, 20.0, "(113)"], [1.841, 40.0, "(024)"], [1.694, 45.0, "(116)"],
            [1.599, 15.0, "(122)"], [1.485, 30.0, "(214)"], [1.453, 30.0, "(300)"],
        ],
    },
    {
        "phase_id": "feooh_goethite",
        "phase_name": "α-FeO(OH) (Goethite)",
        "formula": "α-FeOOH",
        "crystal_system": "Orthorhombic (Pnma)",
        "reference_code": "RRUFF / ICDD 29-0713",
        "peaks": [
            [4.980, 12.0, "(020)"], [4.180, 100.0, "(110)"], [2.690, 35.0, "(130)"],
            [2.580, 12.0, "(021)"], [2.452, 50.0, "(111)"], [2.190, 20.0, "(140)"],
            [1.721, 20.0, "(221)"], [1.564, 15.0, "(151)"],
        ],
    },
    {
        "phase_id": "sio2_quartz",
        "phase_name": "α-SiO₂ (Quartz)",
        "formula": "SiO₂",
        "crystal_system": "Trigonal (P3₂21)",
        "reference_code": "ICDD 46-1045",
        "peaks": [
            [4.257, 22.0, "(100)"], [3.343, 100.0, "(101)"], [2.457, 8.0, "(110)"],
            [2.282, 8.0, "(102)"], [2.237, 4.0, "(111)"], [2.128, 6.0, "(200)"],
            [1.818, 14.0, "(112)"], [1.672, 4.0, "(202)"], [1.541, 12.0, "(211)"],
            [1.375, 11.0, "(203)"],
        ],
    },
    {
        "phase_id": "caco3_calcite",
        "phase_name": "CaCO₃ (Calcite)",
        "formula": "CaCO₃",
        "crystal_system": "Trigonal (R3̄c)",
        "reference_code": "ICDD 05-0586",
        "peaks": [
            [3.860, 12.0, "(012)"], [3.035, 100.0, "(104)"], [2.845, 3.0, "(006)"],
            [2.495, 14.0, "(110)"], [2.285, 18.0, "(113)"], [2.095, 18.0, "(202)"],
            [1.913, 17.0, "(018)"], [1.875, 17.0, "(116)"], [1.604, 8.0, "(212)"],
        ],
    },
    {
        "phase_id": "caco3_aragonite",
        "phase_name": "CaCO₃ (Aragonite)",
        "formula": "CaCO₃",
        "crystal_system": "Orthorhombic (Pmcn)",
        "reference_code": "ICDD 41-1475",
        "peaks": [
            [3.396, 100.0, "(111)"], [3.274, 52.0, "(021)"], [2.871, 4.0, "(002)"],
            [2.700, 46.0, "(012)"], [2.481, 33.0, "(200)"], [2.372, 38.0, "(112)"],
            [2.341, 31.0, "(130)"], [2.188, 11.0, "(211)"], [1.976, 65.0, "(221)"],
            [1.877, 25.0, "(041)"],
        ],
    },
    {
        "phase_id": "camgco3_dolomite",
        "phase_name": "CaMg(CO₃)₂ (Dolomite)",
        "formula": "CaMg(CO₃)₂",
        "crystal_system": "Trigonal (R3̄)",
        "reference_code": "RRUFF / ICDD 36-0426",
        "peaks": [
            [3.694, 5.0, "(012)"], [2.886, 100.0, "(104)"], [2.670, 10.0, "(006)"],
            [2.539, 8.0, "(015)"], [2.405, 15.0, "(110)"], [2.193, 30.0, "(113)"],
            [2.015, 18.0, "(202)"], [1.786, 25.0, "(116)"], [1.704, 15.0, "(018)"],
        ],
    },
    {
        "phase_id": "baso4_barite",
        "phase_name": "BaSO₄ (Barite)",
        "formula": "BaSO₄",
        "crystal_system": "Orthorhombic (Pnma)",
        "reference_code": "ICDD 24-1035",
        "peaks": [
            [4.340, 30.0, "(011)"], [3.900, 50.0, "(111)"], [3.577, 30.0, "(002)"],
            [3.444, 95.0, "(210)"], [3.319, 70.0, "(102)"], [3.103, 100.0, "(211)"],
            [2.836, 50.0, "(112)"], [2.729, 45.0, "(020)"], [2.121, 80.0, "(122)"],
        ],
    },
    {
        "phase_id": "mgo_periclase",
        "phase_name": "MgO (Periclase)",
        "formula": "MgO",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 45-0946",
        "peaks": [
            [2.431, 10.0, "(111)"], [2.106, 100.0, "(200)"], [1.489, 52.0, "(220)"],
            [1.270, 5.0, "(311)"], [1.216, 12.0, "(222)"],
        ],
    },
    {
        "phase_id": "al2o3_corundum",
        "phase_name": "α-Al₂O₃ (Corundum / Alumina)",
        "formula": "Al₂O₃",
        "crystal_system": "Trigonal (R3̄c)",
        "reference_code": "ICDD 46-1212",
        "peaks": [
            [3.479, 75.0, "(012)"], [2.551, 90.0, "(104)"], [2.379, 40.0, "(110)"],
            [2.085, 100.0, "(113)"], [1.740, 45.0, "(024)"], [1.601, 85.0, "(116)"],
            [1.404, 30.0, "(214)"], [1.374, 50.0, "(300)"],
        ],
    },
    {
        "phase_id": "caso4_gypsum",
        "phase_name": "CaSO₄·2H₂O (Gypsum)",
        "formula": "CaSO₄·2H₂O",
        "crystal_system": "Monoclinic (C2/c)",
        "reference_code": "ICDD 33-0311",
        "peaks": [
            [7.560, 100.0, "(020)"], [4.280, 55.0, "(12-1)"], [3.790, 22.0, "(040)"],
            [3.060, 60.0, "(14-1)"], [2.873, 30.0, "(002)"], [2.685, 35.0, "(022)"],
            [2.216, 10.0, "(15-2)"], [2.086, 16.0, "(122)"], [1.898, 18.0, "(062)"],
        ],
    },
    {
        "phase_id": "caso4_anhydrite",
        "phase_name": "CaSO₄ (Anhydrite)",
        "formula": "CaSO₄",
        "crystal_system": "Orthorhombic (Amma)",
        "reference_code": "ICDD 37-1496",
        "peaks": [
            [3.873, 6.0, "(111)"], [3.499, 100.0, "(002)"], [2.849, 30.0, "(210)"],
            [2.328, 20.0, "(202)"], [2.209, 20.0, "(212)"], [2.086, 9.0, "(113)"],
            [1.869, 16.0, "(230)"], [1.750, 11.0, "(004)"], [1.648, 15.0, "(232)"],
        ],
    },
    {
        "phase_id": "hydroxyapatite",
        "phase_name": "Ca₁₀(PO₄)₆(OH)₂ (Hydroxyapatite)",
        "formula": "Ca₁₀(PO₄)₆(OH)₂",
        "crystal_system": "Hexagonal (P6₃/m)",
        "reference_code": "ICDD 09-0432",
        "peaks": [
            [3.440, 40.0, "(002)"], [3.170, 12.0, "(102)"], [3.080, 18.0, "(210)"],
            [2.814, 100.0, "(211)"], [2.778, 60.0, "(112)"], [2.720, 60.0, "(300)"],
            [2.631, 25.0, "(202)"], [2.262, 20.0, "(310)"], [1.943, 30.0, "(222)"],
            [1.841, 40.0, "(213)"],
        ],
    },
    {
        "phase_id": "nacl_halite",
        "phase_name": "NaCl (Halite)",
        "formula": "NaCl",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 05-0628",
        "peaks": [
            [3.258, 13.0, "(111)"], [2.821, 100.0, "(200)"], [1.994, 55.0, "(220)"],
            [1.701, 2.0, "(311)"], [1.628, 15.0, "(222)"], [1.410, 6.0, "(400)"],
            [1.261, 11.0, "(420)"],
        ],
    },
    {
        "phase_id": "kcl_sylvite",
        "phase_name": "KCl (Sylvite)",
        "formula": "KCl",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 41-1476",
        "peaks": [
            [3.146, 100.0, "(200)"], [2.224, 59.0, "(220)"], [1.816, 23.0, "(222)"],
            [1.573, 8.0, "(400)"], [1.407, 20.0, "(420)"], [1.284, 13.0, "(422)"],
        ],
    },
    {
        "phase_id": "mgoh2_brucite",
        "phase_name": "Mg(OH)₂ (Brucite)",
        "formula": "Mg(OH)₂",
        "crystal_system": "Trigonal (P3̄m1)",
        "reference_code": "ICDD 07-0239",
        "peaks": [
            [4.770, 90.0, "(001)"], [2.725, 6.0, "(100)"], [2.365, 100.0, "(101)"],
            [1.794, 56.0, "(102)"], [1.573, 36.0, "(110)"], [1.494, 18.0, "(111)"],
            [1.373, 16.0, "(103)"],
        ],
    },
    {
        "phase_id": "caoh2_portlandite",
        "phase_name": "Ca(OH)₂ (Portlandite)",
        "formula": "Ca(OH)₂",
        "crystal_system": "Trigonal (P3̄m1)",
        "reference_code": "ICDD 04-0733",
        "peaks": [
            [4.908, 74.0, "(001)"], [3.112, 23.0, "(100)"], [2.628, 100.0, "(101)"],
            [1.927, 42.0, "(102)"], [1.796, 36.0, "(110)"], [1.687, 21.0, "(111)"],
            [1.484, 13.0, "(201)"],
        ],
    },
    {
        "phase_id": "agcl_chlorargyrite",
        "phase_name": "AgCl (Chlorargyrite)",
        "formula": "AgCl",
        "crystal_system": "Cubic (Fm3̄m)",
        "reference_code": "ICDD 31-1238",
        "peaks": [
            [3.204, 49.0, "(111)"], [2.775, 100.0, "(200)"], [1.962, 50.0, "(220)"],
            [1.673, 16.0, "(311)"], [1.602, 15.0, "(222)"], [1.387, 7.0, "(400)"],
            [1.241, 13.0, "(420)"],
        ],
    },
    {
        "phase_id": "zns_sphalerite",
        "phase_name": "ZnS (Sphalerite)",
        "formula": "ZnS",
        "crystal_system": "Cubic (F4̄3m)",
        "reference_code": "ICDD 05-0566",
        "peaks": [
            [3.123, 100.0, "(111)"], [2.705, 10.0, "(200)"], [1.912, 51.0, "(220)"],
            [1.633, 30.0, "(311)"], [1.351, 6.0, "(400)"], [1.240, 10.0, "(331)"],
        ],
    },
    {
        "phase_id": "si_diamond",
        "phase_name": "Si (Silicon Standard)",
        "formula": "Si",
        "crystal_system": "Cubic (Fd3̄m)",
        "reference_code": "ICDD 27-1402",
        "peaks": [
            [3.135, 100.0, "(111)"], [1.920, 55.0, "(220)"], [1.637, 30.0, "(311)"],
            [1.358, 6.0, "(400)"], [1.246, 11.0, "(331)"], [1.108, 12.0, "(422)"],
        ],
    },
    {
        "phase_id": "kaolinite",
        "phase_name": "Kaolinite (Clay)",
        "formula": "Al₂Si₂O₅(OH)₄",
        "crystal_system": "Triclinic (C1)",
        "reference_code": "RRUFF / ICDD 14-0164",
        "peaks": [
            [7.170, 100.0, "(001)"], [4.370, 60.0, "(020)"], [4.190, 45.0, "(-111)"],
            [3.580, 80.0, "(002)"], [2.560, 35.0, "(130)"], [2.490, 40.0, "(-131)"],
            [2.340, 45.0, "(003)"], [1.620, 20.0, "(312)"], [1.490, 35.0, "(060)"],
        ],
    },
    {
        "phase_id": "talc_clay",
        "phase_name": "Talc",
        "formula": "Mg₃Si₄O₁₀(OH)₂",
        "crystal_system": "Monoclinic (C2/c)",
        "reference_code": "RRUFF / ICDD 13-0558",
        "peaks": [
            [9.350, 100.0, "(002)"], [4.590, 45.0, "(020)"], [3.120, 80.0, "(006)"],
            [2.597, 30.0, "(202)"], [2.480, 40.0, "(-132)"], [1.529, 40.0, "(060)"],
        ],
    },
    {
        "phase_id": "graphite_2h",
        "phase_name": "Graphite (2H)",
        "formula": "C",
        "crystal_system": "Hexagonal (P6₃/mmc)",
        "reference_code": "ICDD 41-1487",
        "peaks": [
            [3.354, 100.0, "(002)"], [2.132, 6.0, "(100)"], [2.032, 16.0, "(101)"],
            [1.677, 10.0, "(004)"], [1.231, 6.0, "(110)"], [1.155, 8.0, "(112)"],
        ],
    },
    {
        "phase_id": "g_c3n4",
        "phase_name": "g-C₃N₄ (Graphitic Carbon Nitride)",
        "formula": "C₃N₄",
        "crystal_system": "Layered Hexagonal",
        "reference_code": "Ref. Photocatalyst",
        "peaks": [
            [6.780, 22.0, "(100)"], [3.250, 100.0, "(002)"],
        ],
    },
    {
        "phase_id": "pyrite_fes2",
        "phase_name": "FeS₂ (Pyrite)",
        "formula": "FeS₂",
        "crystal_system": "Cubic (Pa3̄)",
        "reference_code": "RRUFF / ICDD 42-1340",
        "peaks": [
            [3.128, 35.0, "(111)"], [2.709, 85.0, "(200)"], [2.423, 65.0, "(210)"],
            [2.212, 50.0, "(211)"], [1.916, 40.0, "(220)"], [1.633, 100.0, "(311)"],
            [1.565, 20.0, "(222)"],
        ],
    },
]


def export_xrd_reference_json(models_dir: Path | None = None) -> Path:
    """Write lightweight ``models/xrd_peaks_ref.json`` (< 2 MB) for fast search-match."""
    target_dir = models_dir or (get_project_root() / "models")
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / "xrd_peaks_ref.json"
    payload = {
        "schema_version": "1.0",
        "n_phases": len(XRD_BUILTIN_PHASES),
        "phases": XRD_BUILTIN_PHASES,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def load_xrd_phases(models_dir: Path | None = None) -> list[dict[str, Any]]:
    """Load XRD reference peak phases from ``models/xrd_peaks_ref.json`` (or fallback built-in)."""
    ref_path = (models_dir or (get_project_root() / "models")) / "xrd_peaks_ref.json"
    if ref_path.exists():
        try:
            payload = json.loads(ref_path.read_text(encoding="utf-8"))
            phases = payload.get("phases")
            if isinstance(phases, list) and phases:
                return phases
        except Exception:
            pass
    return XRD_BUILTIN_PHASES


def match_xrd_phases(
    observed_peaks: list[dict[str, Any]],
    wavelength_angstrom: float,
    two_theta_range: tuple[float, float] = (5.0, 90.0),
    d_tol: float = 0.04,
    top_k: int = 5,
    models_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Match observed XRD Bragg peaks against lightweight reference d-spacing library.

    Returns top candidate phases with score (0-100), matched peak count, mean |Δd|, and
    calculated stick diagram ``(stick_2theta, stick_intensity, stick_hkl)`` scaled to
    ``wavelength_angstrom``.
    """
    if not observed_peaks:
        return []

    phases = load_xrd_phases(models_dir=models_dir)
    tt_lo = max(1.0, float(two_theta_range[0]) - 1.5)
    tt_hi = min(160.0, float(two_theta_range[1]) + 1.5)

    obs_sorted = sorted(
        observed_peaks,
        key=lambda p: float(p.get("relative_intensity_pct", 0.0)),
        reverse=True,
    )
    total_obs_int = max(sum(float(p.get("relative_intensity_pct", 0.0)) for p in obs_sorted), 1e-6)

    candidates: list[dict[str, Any]] = []
    for phase in phases:
        raw_pks = phase.get("peaks", [])
        in_window: list[tuple[float, float, str, float]] = []
        all_sticks_tt: list[float] = []
        all_sticks_int: list[float] = []
        all_sticks_hkl: list[str] = []

        for d_a, rel_i, hkl in raw_pks:
            sin_theta = float(wavelength_angstrom) / (2.0 * float(d_a))
            if not (0.01 <= sin_theta <= 0.999):
                continue
            tt_deg = round(2.0 * math.degrees(math.asin(sin_theta)), 3)
            if tt_lo <= tt_deg <= tt_hi:
                in_window.append((float(d_a), float(rel_i), str(hkl), tt_deg))
                all_sticks_tt.append(tt_deg)
                all_sticks_int.append(float(rel_i))
                all_sticks_hkl.append(str(hkl))

        if not in_window:
            continue

        # Greedy strongest-first 1-to-1 peak assignment within ±d_tol (Å)
        in_window_desc = sorted(in_window, key=lambda t: t[1], reverse=True)
        used_obs: set[int] = set()
        matched_ref_int = 0.0
        matched_obs_int = 0.0
        dd_errors: list[float] = []
        top1_matched = False

        for r_idx, (d_ref, int_ref, _hkl, _tt_ref) in enumerate(in_window_desc):
            best_obs_i: int | None = None
            best_dd = d_tol + 1.0
            for o_idx, obs in enumerate(obs_sorted):
                if o_idx in used_obs:
                    continue
                dd = abs(float(obs.get("d_spacing_a", 0.0)) - d_ref)
                if dd <= d_tol and dd < best_dd:
                    best_dd = dd
                    best_obs_i = o_idx
            if best_obs_i is not None:
                used_obs.add(best_obs_i)
                matched_ref_int += int_ref
                matched_obs_int += float(obs_sorted[best_obs_i].get("relative_intensity_pct", 0.0))
                dd_errors.append(best_dd)
                if r_idx == 0:
                    top1_matched = True

        n_matched = len(dd_errors)
        if n_matched < 2 and not (n_matched == 1 and len(in_window) <= 2 and top1_matched):
            continue

        total_ref_int = max(sum(item[1] for item in in_window_desc), 1e-6)
        cov_ref = matched_ref_int / total_ref_int
        cov_obs = matched_obs_int / total_obs_int
        raw_score = (0.68 * cov_ref + 0.32 * cov_obs) * 100.0
        if not top1_matched:
            raw_score *= 0.65
        mean_dd = float(sum(dd_errors) / n_matched)
        # Small tie-breaker reward for sub-0.01 Å d-precision
        score = round(min(100.0, max(0.0, raw_score - mean_dd * 40.0)), 1)

        # Sort sticks by 2theta ascending for clean chart rendering
        stick_order = sorted(range(len(all_sticks_tt)), key=lambda i: all_sticks_tt[i])
        candidates.append(
            {
                "phase_id": phase["phase_id"],
                "phase_name": phase["phase_name"],
                "formula": phase["formula"],
                "crystal_system": phase["crystal_system"],
                "reference_code": phase["reference_code"],
                "score": score,
                "matched_peaks": n_matched,
                "total_ref_peaks": len(in_window),
                "mean_abs_delta_d_a": round(mean_dd, 4),
                "top1_peak_matched": top1_matched,
                "stick_2theta": [all_sticks_tt[i] for i in stick_order],
                "stick_intensity": [all_sticks_int[i] for i in stick_order],
                "stick_hkl": [all_sticks_hkl[i] for i in stick_order],
            }
        )

    candidates.sort(
        key=lambda c: (c["score"], c["matched_peaks"], -c["mean_abs_delta_d_a"]),
        reverse=True,
    )
    return candidates[:top_k]


if __name__ == "__main__":
    p = export_xrd_reference_json()
    print(f"Exported {len(XRD_BUILTIN_PHASES)} XRD phases -> {p} ({p.stat().st_size} bytes)")
