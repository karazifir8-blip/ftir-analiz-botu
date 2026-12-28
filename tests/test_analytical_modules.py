"""Unit and integration tests for multi-sheet parsing, FTIR Pro endpoints,
new analytical modules (UV-Vis/Tauc, XRD, TGA/DSC, HPLC/GC), and 5-module AI chat.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import openpyxl
import pytest
from fastapi.testclient import TestClient
from google import genai as google_genai

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import api.main as api_main  # noqa: E402
from api.main import RAW_ARRAY_KEYS, create_app  # noqa: E402

client = TestClient(create_app())


@pytest.fixture(autouse=True)
def _isolate_offline_gemini(monkeypatch):
    """Ensure tests never call live Gemini servers unless explicitly mocked."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def _forbid_network(*args, **kwargs):
        raise AssertionError("Tests must not instantiate live google.genai.Client!")

    monkeypatch.setattr(google_genai, "Client", _forbid_network)


def _make_ftir_xy(shift_peak: float = 1735.0) -> tuple[np.ndarray, np.ndarray]:
    """Generate a realistic synthetic mid-IR absorbance spectrum (400-4000 cm-1)."""
    wn = np.linspace(400.0, 4000.0, 901)
    y = 0.05 + 0.02 * np.exp(-((wn - 1700.0) / 800.0) ** 2)
    for center, amp, width in [
        (3420.0, 0.35, 110.0),
        (2920.0, 0.50, 22.0),
        (2850.0, 0.32, 18.0),
        (shift_peak, 0.78, 16.0),
        (1460.0, 0.38, 18.0),
        (1240.0, 0.45, 22.0),
        (1060.0, 0.52, 24.0),
        (720.0, 0.28, 15.0),
    ]:
        y += amp * np.exp(-0.5 * ((wn - center) / width) ** 2)
    return wn, y


def _build_multi_sheet_ftir_xlsx() -> bytes:
    """Create a multi-sheet Excel workbook with two distinct FTIR spectra."""
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Blank_Sheet"
    ws1.append(["Wavenumber", "Absorbance"])
    wn, y1 = _make_ftir_xy(shift_peak=1715.0)
    for xv, yv in zip(wn, y1):
        ws1.append([float(xv), float(yv)])

    ws2 = wb.create_sheet("Numune_B")
    ws2.append(["##YUNITS=%T"])
    ws2.append(["Dalga Sayisi (cm-1)", "Gecirgenlik (%T)"])
    wn, y2 = _make_ftir_xy(shift_peak=1650.0)
    trans = 100.0 * (10.0 ** (-y2))
    for xv, tv in zip(wn, trans):
        ws2.append([float(xv), float(tv)])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xy_to_csv_bytes(x: np.ndarray, y: np.ndarray, header: str = "X,Y") -> bytes:
    lines = [header]
    lines.extend(f"{float(xv):.6f},{float(yv):.6f}" for xv, yv in zip(x, y))
    return "\n".join(lines).encode("utf-8")


# ---------------------------------------------------------------------------
# 1. Multi-sheet inspection, FTIR 2nd derivative, sensitivity, & reference mirror
# ---------------------------------------------------------------------------


def test_inspect_sheets_and_targeted_sheet_selection():
    xlsx_bytes = _build_multi_sheet_ftir_xlsx()

    res_inspect = client.post(
        "/inspect-sheets",
        files={"file": ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res_inspect.status_code == 200
    ins = res_inspect.json()
    assert ins["is_excel"] is True
    assert ins["sheets"] == ["Blank_Sheet", "Numune_B"]

    # Non-Excel returns empty sheet list
    csv_bytes = _xy_to_csv_bytes(*_make_ftir_xy())
    res_csv = client.post(
        "/inspect-sheets",
        files={"file": ("sample.csv", csv_bytes, "text/csv")},
    )
    assert res_csv.status_code == 200
    assert res_csv.json()["is_excel"] is False
    assert res_csv.json()["sheets"] == []

    # Target second sheet specifically via /analyze
    res_analyze = client.post(
        "/analyze",
        files={"file": ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"sheet_name": "Numune_B", "use_ai": "false"},
    )
    assert res_analyze.status_code == 200
    data = res_analyze.json()
    assert data["file_info"]["sheet_name"] == "Numune_B"
    assert data["file_info"]["converted_to_absorbance"] is True

    # Target specific sheets via /compare and check raw_transmittance_pct presence
    res_compare = client.post(
        "/compare",
        files=[
            ("files", ("multi.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("ref.csv", csv_bytes, "text/csv")),
        ],
        data={"sheet_names": json.dumps(["Numune_B", None]), "use_ai": "false"},
    )
    assert res_compare.status_code == 200
    cmp_data = res_compare.json()
    assert cmp_data["spectra"][0]["sheet_name"] == "Numune_B"
    assert len(cmp_data["spectra"][0]["raw_transmittance_pct"]) == len(cmp_data["wavenumbers_cm1"])


def test_ftir_second_derivative_sensitivity_and_reference_mirror():
    wn, y = _make_ftir_xy()
    # Add small extra shoulders to observe sensitivity spread
    y += 0.08 * np.exp(-0.5 * ((wn - 1540.0) / 10.0) ** 2)
    y += 0.06 * np.exp(-0.5 * ((wn - 1375.0) / 10.0) ** 2)
    y += 0.05 * np.exp(-0.5 * ((wn - 910.0) / 10.0) ** 2)
    csv_bytes = _xy_to_csv_bytes(wn, y)

    res_low = client.post(
        "/analyze",
        files={"file": ("spec.csv", csv_bytes, "text/csv")},
        data={"peak_sensitivity": "low", "use_ai": "false"},
    )
    res_high = client.post(
        "/analyze",
        files={"file": ("spec.csv", csv_bytes, "text/csv")},
        data={"peak_sensitivity": "high", "use_ai": "false"},
    )
    assert res_low.status_code == 200
    assert res_high.status_code == 200

    low_data = res_low.json()
    high_data = res_high.json()
    assert len(low_data["spectrum"]["second_derivative"]) == len(low_data["spectrum"]["wavenumbers_cm1"])
    assert len(low_data["peaks"]) <= 16
    assert len(high_data["peaks"]) <= 32
    assert len(high_data["peaks"]) >= len(low_data["peaks"])

    # Invalid sensitivity rejected cleanly
    res_bad = client.post(
        "/analyze",
        files={"file": ("spec.csv", csv_bytes, "text/csv")},
        data={"peak_sensitivity": "ultra", "use_ai": "false"},
    )
    assert res_bad.status_code == 400

    # Zero-RAM Reference Mirror endpoint
    top_match = low_data["top_matches"][0]
    ref_idx = top_match["ref_index"]
    res_ref = client.get(f"/reference/{ref_idx}")
    assert res_ref.status_code == 200
    ref_data = res_ref.json()
    assert ref_data["ref_index"] == ref_idx
    assert ref_data["label"] == top_match["label"]
    assert len(ref_data["wavenumbers_cm1"]) > 500
    assert len(ref_data["als_snv_unit"]) == len(ref_data["wavenumbers_cm1"])

    assert client.get("/reference/-1").status_code == 404
    assert client.get("/reference/9999999").status_code == 404


# ---------------------------------------------------------------------------
# 2. UV-Vis & Tauc Plot
# ---------------------------------------------------------------------------


def test_uvvis_tauc_band_gap_and_transmittance_conversion():
    wl = np.linspace(250.0, 750.0, 501)
    hv = 1239.84 / wl
    eg_true = 3.20
    # Synthetic direct-allowed semiconductor edge + excitonic peak near 365 nm
    alpha = np.where(hv > eg_true, 1.8 * np.sqrt(np.maximum(0.0, hv - eg_true)) / hv, 0.0)
    abs_spec = 0.04 + alpha + 0.35 * np.exp(-0.5 * ((wl - 365.0) / 14.0) ** 2)
    csv_abs = _xy_to_csv_bytes(wl, abs_spec, header="Wavelength(nm),Absorbance")

    res = client.post(
        "/analyze/uvvis",
        files={"file": ("zno_uv.csv", csv_abs, "text/csv")},
        data={"transition_type": "direct", "use_ai": "false"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["analysis_type"] == "uvvis"
    assert data["file_info"]["converted_to_absorbance"] is False
    assert 2.85 <= data["summary"]["eg_direct_ev"] <= 3.55
    assert data["tauc"]["direct"]["r2"] > 0.90
    assert len(data["tauc"]["direct"]["fit_x"]) == 2
    assert 340.0 <= data["summary"]["lambda_max_nm"] <= 385.0

    # Test auto %T conversion via Excel upload
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "UV_T"
    ws.append(["##YUNITS=%T"])
    trans_pct = 100.0 * (10.0 ** (-abs_spec))
    for wv, tv in zip(wl, trans_pct):
        ws.append([float(wv), float(tv)])
    buf = io.BytesIO()
    wb.save(buf)

    res_t = client.post(
        "/analyze/uvvis",
        files={"file": ("zno_uv_t.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"sheet_name": "UV_T", "transition_type": "indirect", "use_ai": "false"},
    )
    assert res_t.status_code == 200
    data_t = res_t.json()
    assert data_t["file_info"]["converted_to_absorbance"] is True
    assert data_t["tauc"]["transition_type"] == "indirect"

    # Out of range wavelength must return 400
    bad_wl = np.linspace(40.0, 140.0, 101)
    bad_csv = _xy_to_csv_bytes(bad_wl, np.ones_like(bad_wl))
    res_bad = client.post(
        "/analyze/uvvis",
        files={"file": ("bad_uv.csv", bad_csv, "text/csv")},
        data={"use_ai": "false"},
    )
    assert res_bad.status_code == 400


# ---------------------------------------------------------------------------
# 3. XRD Bragg & Debye-Scherrer
# ---------------------------------------------------------------------------


def test_xrd_bragg_and_scherrer_calculations():
    tt = np.linspace(10.0, 70.0, 3001)  # step = 0.02 deg
    # Gaussian sigma corresponding to exact FWHM = 0.45 deg -> sigma = FWHM / 2.35482
    fwhm_true = 0.45
    sigma = fwhm_true / 2.35482
    bg = 120.0 + 40.0 * np.exp(-tt / 25.0)
    y = bg.copy()
    for pos, height in [(25.30, 1200.0), (37.80, 480.0), (48.05, 650.0)]:
        y += height * np.exp(-0.5 * ((tt - pos) / sigma) ** 2)

    csv_xrd = _xy_to_csv_bytes(tt, y, header="TwoTheta,Intensity")
    res_cu = client.post(
        "/analyze/xrd",
        files={"file": ("anatase.csv", csv_xrd, "text/csv")},
        data={"anode": "Cu", "shape_factor_k": "0.9", "peak_sensitivity": "medium", "use_ai": "false"},
    )
    assert res_cu.status_code == 200
    d_cu = res_cu.json()
    assert d_cu["analysis_type"] == "xrd"
    assert d_cu["summary"]["n_peaks"] == 3
    assert abs(d_cu["summary"]["strongest_peak_2theta"] - 25.30) <= 0.10
    assert 0.0 < d_cu["summary"]["crystallinity_index_pct"] < 100.0

    pk1 = d_cu["peaks"][0]
    expected_d = 1.5406 / (2.0 * np.sin(np.deg2rad(pk1["two_theta_deg"] / 2.0)))
    assert abs(pk1["d_spacing_a"] - expected_d) < 0.01

    expected_scherrer_nm = (0.9 * 1.5406) / (10.0 * np.deg2rad(fwhm_true) * np.cos(np.deg2rad(25.30 / 2.0)))
    assert abs(pk1["crystallite_nm"] - expected_scherrer_nm) / expected_scherrer_nm < 0.15

    # Switching anode to Co (1.78897 A) scales Bragg d-spacing up linearly
    res_co = client.post(
        "/analyze/xrd",
        files={"file": ("anatase.csv", csv_xrd, "text/csv")},
        data={"anode": "Co", "use_ai": "false"},
    )
    assert res_co.status_code == 200
    pk1_co = res_co.json()["peaks"][0]
    assert pk1_co["d_spacing_a"] > pk1["d_spacing_a"] * 1.12


# ---------------------------------------------------------------------------
# 4. TGA / DTG & DSC
# ---------------------------------------------------------------------------


def test_tga_kelvin_mg_conversion_and_dsc_peaks():
    temp_c = np.linspace(30.0, 800.0, 771)
    # 20 mg starting mass: loses 4 mg around 120 C (20%) and 10 mg around 450 C (50%), 6 mg residue (30%)
    sig1 = 1.0 / (1.0 + np.exp(-(temp_c - 120.0) / 10.0))
    sig2 = 1.0 / (1.0 + np.exp(-(temp_c - 450.0) / 14.0))
    mass_mg = 20.0 - 4.0 * sig1 - 10.0 * sig2
    temp_k = temp_c + 273.15

    res_tga = client.post(
        "/analyze/tga",
        files={"file": ("sample_tga.csv", _xy_to_csv_bytes(temp_k, mass_mg, header="Temp(K),Mass(mg)"), "text/csv")},
        data={"mode": "tga", "use_ai": "false"},
    )
    assert res_tga.status_code == 200
    tga = res_tga.json()
    assert tga["mode"] == "tga"
    assert tga["file_info"]["kelvin_converted"] is True
    assert tga["file_info"]["converted_to_pct"] is True
    assert tga["summary"]["n_steps"] == 2
    assert abs(tga["summary"]["total_mass_loss_pct"] - 70.0) < 2.0
    assert abs(tga["summary"]["residue_pct"] - 30.0) < 2.0

    t_peaks = sorted(s["t_max_dtg_c"] for s in tga["steps"])
    assert abs(t_peaks[0] - 120.0) < 8.0
    assert abs(t_peaks[1] - 450.0) < 8.0

    # DSC mode: one endothermic trough at 165 C and one exothermic peak at 295 C
    heat_flow = (
        0.15
        + 0.0005 * temp_c
        - 2.4 * np.exp(-0.5 * ((temp_c - 165.0) / 7.0) ** 2)
        + 1.8 * np.exp(-0.5 * ((temp_c - 295.0) / 8.0) ** 2)
    )
    res_dsc = client.post(
        "/analyze/tga",
        files={"file": ("sample_dsc.csv", _xy_to_csv_bytes(temp_c, heat_flow, header="Temp(C),HeatFlow(mW)"), "text/csv")},
        data={"mode": "dsc", "use_ai": "false"},
    )
    assert res_dsc.status_code == 200
    dsc = res_dsc.json()
    assert dsc["mode"] == "dsc"
    assert dsc["summary"]["n_peaks"] >= 2
    directions = {p["direction"] for p in dsc["peaks"]}
    assert any("Endotermik" in d for d in directions)
    assert any("Ekzotermik" in d for d in directions)


# ---------------------------------------------------------------------------
# 5. HPLC / GC Chromatography
# ---------------------------------------------------------------------------


def test_chromatography_integration_plates_and_resolution():
    rt = np.linspace(0.0, 12.0, 1201)  # 0.01 min step
    sigma = 0.15
    y = (
        5.0
        + 100.0 * np.exp(-0.5 * ((rt - 4.20) / sigma) ** 2)
        + 200.0 * np.exp(-0.5 * ((rt - 7.80) / sigma) ** 2)
    )
    res = client.post(
        "/analyze/chromatography",
        files={"file": ("hplc_run.csv", _xy_to_csv_bytes(rt, y, header="Time(min),Signal(mAU)"), "text/csv")},
        data={"peak_sensitivity": "medium", "use_ai": "false"},
    )
    assert res.status_code == 200
    chrom = res.json()
    assert chrom["analysis_type"] == "chromatography"
    assert chrom["summary"]["n_peaks"] == 2
    total_pct = sum(p["area_pct"] for p in chrom["peaks"])
    assert abs(total_pct - 100.0) < 0.2
    assert abs(chrom["peaks"][0]["area_pct"] - 33.33) < 2.0
    assert abs(chrom["peaks"][1]["area_pct"] - 66.67) < 2.0
    assert abs(chrom["summary"]["dominant_rt"] - 7.80) < 0.05
    assert chrom["summary"]["mean_plates_n"] > 1000
    assert chrom["peaks"][1]["resolution_prev"] > 5.0


# ---------------------------------------------------------------------------
# 6. Contextual Chat across all 5 modules & array stripping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("atype", ["uvvis", "xrd", "tga", "chromatography"])
def test_chat_strips_raw_arrays_for_all_modalities(monkeypatch, atype):
    captured: dict[str, str] = {}

    class _FakeModels:
        def generate_content(self, *, model, contents, config=None):
            captured["model"] = model
            captured["contents"] = contents
            return SimpleNamespace(text="Özet yorum hazır.")

    class _FakeClient:
        def __init__(self, api_key=None):
            self.models = _FakeModels()

    monkeypatch.setenv("GEMINI_API_KEY", "fake-offline-key")
    monkeypatch.setattr(google_genai, "Client", _FakeClient)

    raw_context = {
        "analysis_type": atype,
        "summary": {"status": "ok"},
        "peaks": [{"val": 1}],
        "wavenumbers_cm1": [4000.0, 3990.0],
        "second_derivative": [0.1, -0.2],
        "wavelengths_nm": [300.0, 350.0],
        "absorbance": [0.5, 0.8],
        "transmittance_pct": [31.6, 15.8],
        "tauc_hv_ev": [4.13, 3.54],
        "tauc_direct_y": [1.2, 0.5],
        "tauc_indirect_y": [0.8, 0.4],
        "two_theta_deg": [25.3, 37.8],
        "intensity_raw": [1200.0, 500.0],
        "intensity_corrected": [1080.0, 390.0],
        "baseline": [120.0, 110.0],
        "temperature_c": [100.0, 200.0],
        "mass_pct": [99.0, 92.0],
        "dtg_pct_per_c": [-0.01, -0.15],
        "heat_flow": [0.2, -1.5],
        "retention_time": [4.2, 7.8],
        "signal_raw": [100.0, 200.0],
        "signal_corrected": [95.0, 195.0],
    }

    res = client.post(
        "/chat",
        json={
            "analysis_context": raw_context,
            "audience_mode": "academic",
            "analysis_type": atype,
            "history": [],
            "message": "Sonucu makale diliyle özetler misin?",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["reply"] == "Özet yorum hazır."

    sent_prompt = captured["contents"]
    for array_key in RAW_ARRAY_KEYS:
        assert f'"{array_key}"' not in sent_prompt
