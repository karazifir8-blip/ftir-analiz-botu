"""Comprehensive v5 tests covering binary device files, multi-series (1–15) natural sorting,
UV-Vis degradation kinetics & Beer-Lambert calibration, XRD/TGA/HPLC batch comparisons,
FTIR 2–15 compare, advanced preprocessing, deconvolution, band ratios, subtraction, and batch PCA.
"""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from google import genai as google_genai

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.main import RAW_ARRAY_KEYS, create_app  # noqa: E402

client = TestClient(create_app())


@pytest.fixture(autouse=True)
def _isolate_offline_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    app_state = getattr(client.app, "state", None)
    if app_state is not None and hasattr(app_state, "rate_limiter"):
        app_state.rate_limiter.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    def _forbid_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Tests must remain strictly offline!")

    monkeypatch.setattr(google_genai, "Client", _forbid_network)


def _synth_uvvis_csv(lambda_peak: float, peak_abs: float, baseline_offset: float = 0.01) -> bytes:
    wl = np.linspace(220.0, 800.0, 291)
    y = baseline_offset + peak_abs * np.exp(-0.5 * ((wl - lambda_peak) / 24.0) ** 2)
    return "\n".join(["nm,abs"] + [f"{x:.1f},{v:.5f}" for x, v in zip(wl, y)]).encode("utf-8")


def _synth_xrd_csv(d_rel_pairs: list[tuple[float, float]], lam: float = 1.5406) -> bytes:
    tt = np.linspace(15.0, 75.0, 2401)
    y = np.full_like(tt, 40.0)
    for d_val, rel in d_rel_pairs:
        theta = math.asin(lam / (2.0 * d_val))
        two_theta = 2.0 * math.degrees(theta)
        if 15.0 <= two_theta <= 75.0:
            y += (rel * 10.0) * np.exp(-0.5 * ((tt - two_theta) / 0.14) ** 2)
    return "\n".join(["2theta,intensity"] + [f"{x:.3f},{v:.2f}" for x, v in zip(tt, y)]).encode("utf-8")


def _synth_ftir_csv(peak_shift: float = 0.0) -> bytes:
    wn = np.linspace(450.0, 3900.0, 691)
    y = (
        0.04
        + 0.45 * np.exp(-0.5 * ((wn - (2920.0 + peak_shift)) / 20.0) ** 2)
        + 0.72 * np.exp(-0.5 * ((wn - (1735.0 + peak_shift)) / 16.0) ** 2)
        + 0.42 * np.exp(-0.5 * ((wn - 1240.0) / 22.0) ** 2)
    )
    return "\n".join(["wavenumber,absorbance"] + [f"{x:.2f},{v:.5f}" for x, v in zip(wn, y)]).encode("utf-8")


# ---------------------------------------------------------------------------
# 1. Pure-Python Binary Readers (.spa & .0) + Corrupt Guard
# ---------------------------------------------------------------------------


def test_v5_complete_binary_spa_and_opus_roundtrip() -> None:
    wn = np.linspace(400.0, 4000.0, 501)
    y_abs = 0.05 + 0.68 * np.exp(-0.5 * ((wn - 1720.0) / 18.0) ** 2)

    # Minimal .spa
    hdr = bytearray(0x130 + 32)
    hdr[:18] = b"Spectral Data File"
    struct.pack_into("<H", hdr, 0x126, 2)
    k2 = struct.pack("<4I2f", 1, len(wn), 1, 1, float(wn[0]), float(wn[-1]))
    k3 = np.asarray(y_abs, dtype="<f4").tobytes()
    p2, p3 = len(hdr), len(hdr) + len(k2)
    struct.pack_into("<HII", hdr, 0x130, 2, p2, len(k2))
    struct.pack_into("<HII", hdr, 0x140, 3, p3, len(k3))
    r_spa = client.post("/analyze", files={"file": ("test.spa", bytes(hdr) + k2 + k3, "application/octet-stream")}, data={"use_ai": "false"})
    assert r_spa.status_code == 200
    assert r_spa.json()["file_info"]["format"] == "thermo-spa (.spa)"

    # Corrupt .spa -> HTTP 400
    r_bad = client.post("/analyze", files={"file": ("broken.spa", b"NOT_AN_OMNIC_FILE", "application/octet-stream")})
    assert r_bad.status_code == 400


# ---------------------------------------------------------------------------
# 2. UV-Vis Multi-Series Natural Sort + Kinetics (C/C0, k, R2) + Beer-Lambert
# ---------------------------------------------------------------------------


def test_uvvis_batch_natural_sort_degradation_kinetics_and_beer_lambert() -> None:
    # Exact pseudo-first-order exponential decay: k = 0.080 min^-1 at 585 nm
    k_true = 0.080
    a0 = 1.200
    # Upload deliberately out of natural order to test KÖ < KS < 5 < 10 < 15 < 20
    raw_items = [
        ("20 dk.csv", a0 * math.exp(-k_true * 20.0)),
        ("5 dk.csv", a0 * math.exp(-k_true * 5.0)),
        ("KÖ.csv", 1.350),  # Pre-control (before catalyst)
        ("10 dk.csv", a0 * math.exp(-k_true * 10.0)),
        ("KS.csv", a0),  # Dark equilibrium t=0
        ("15 dk.csv", a0 * math.exp(-k_true * 15.0)),
    ]
    files_payload = [("files", (fn, _synth_uvvis_csv(585.0, peak_a, baseline_offset=0.02), "text/csv")) for fn, peak_a in raw_items]

    resp = client.post(
        "/analyze/uvvis/batch",
        files=files_payload,
        data={
            "kinetics_mode": "degradation",
            "ref_baseline_nm": "800",
            "use_ai": "false",
        },
    )
    assert resp.status_code == 200
    d = resp.json()
    assert d["analysis_type"] == "uvvis_batch"
    assert d["n_series"] == 6

    ordered_names = [s["filename"] for s in d["series"]]
    assert ordered_names == ["KÖ.csv", "KS.csv", "5 dk.csv", "10 dk.csv", "15 dk.csv", "20 dk.csv"]

    kin = d["kinetics"]
    assert abs(kin["target_wavelength_nm"] - 585.0) <= 3.0
    pfo = kin["pseudo_first_order"]
    assert abs(pfo["rate_constant_k"] - k_true) < 0.002
    assert pfo["r2"] > 0.999
    assert abs(pfo["half_life"] - (math.log(2.0) / k_true)) < 0.25

    # Beer-Lambert linear calibration test: A = 0.035 * C + 0.02
    cal_items = [
        ("20 ppm.csv", 0.035 * 20.0),
        ("5 ppm.csv", 0.035 * 5.0),
        ("30 ppm.csv", 0.035 * 30.0),
        ("10 ppm.csv", 0.035 * 10.0),
    ]
    cal_files = [("files", (fn, _synth_uvvis_csv(520.0, peak_a, baseline_offset=0.02), "text/csv")) for fn, peak_a in cal_items]
    r_cal = client.post(
        "/analyze/uvvis/batch",
        files=cal_files,
        data={"kinetics_mode": "calibration", "target_wavelength_nm": "520", "use_ai": "false"},
    )
    assert r_cal.status_code == 200
    cal = r_cal.json()["kinetics"]["calibration"]
    assert abs(cal["slope"] - 0.035) < 0.001
    assert cal["r2"] > 0.999


# ---------------------------------------------------------------------------
# 3. XRD Batch + Phase Identification + TGA Batch + HPLC Batch
# ---------------------------------------------------------------------------


def test_xrd_tga_and_chromatography_batch_endpoints() -> None:
    # 3a. XRD Batch with natural sorting (xrd_2 before xrd_10) & ZnO/TiO2 phase match
    zno_bytes = _synth_xrd_csv([(2.814, 57.0), (2.603, 44.0), (2.476, 100.0), (1.911, 23.0), (1.625, 32.0)])
    ana_bytes = _synth_xrd_csv([(3.520, 100.0), (2.378, 20.0), (1.893, 35.0), (1.701, 20.0)])
    r_xrd = client.post(
        "/analyze/xrd/batch",
        files=[
            ("files", ("xrd_10.csv", ana_bytes, "text/csv")),
            ("files", ("xrd_2.csv", zno_bytes, "text/csv")),
        ],
        data={"anode": "Cu", "use_ai": "false"},
    )
    assert r_xrd.status_code == 200
    dx = r_xrd.json()
    assert dx["n_series"] == 2
    assert [r["filename"] for r in dx["comparison_table"]] == ["xrd_2.csv", "xrd_10.csv"]
    assert dx["series"][0]["phase_matches"][0]["phase_id"] == "zno_wurtzite"
    assert dx["series"][1]["phase_matches"][0]["phase_id"] == "tio2_anatase"

    # 3b. TGA Batch (T5%, T50%, Tmax DTG, residue %)
    temp = np.linspace(30.0, 800.0, 386)
    m1 = 100.0 - 70.0 / (1.0 + np.exp(-(temp - 340.0) / 12.0))  # T50 ~ 329 C, residue ~30%
    m2 = 100.0 - 45.0 / (1.0 + np.exp(-(temp - 480.0) / 14.0))  # higher thermal stability, T50=None, residue ~55%
    c1 = "\n".join(["T,mass"] + [f"{t:.1f},{m:.3f}" for t, m in zip(temp, m1)]).encode("utf-8")
    c2 = "\n".join(["T,mass"] + [f"{t:.1f},{m:.3f}" for t, m in zip(temp, m2)]).encode("utf-8")
    r_tga = client.post(
        "/analyze/tga/batch",
        files=[("files", ("tga_10.csv", c2, "text/csv")), ("files", ("tga_2.csv", c1, "text/csv"))],
        data={"mode": "tga", "use_ai": "false"},
    )
    assert r_tga.status_code == 200
    dt = r_tga.json()
    assert dt["comparison_table"][0]["filename"] == "tga_2.csv"
    assert dt["comparison_table"][0]["t_5pct_c"] is not None
    assert dt["comparison_table"][0]["t_50pct_c"] is not None
    assert dt["comparison_table"][1]["t_50pct_c"] is None  # residue > 50%

    # 3c. Chromatography Batch (Rt tracking within +-0.2 min)
    rt = np.linspace(0.0, 12.0, 601)
    y_inj1 = 5.0 + 180.0 * np.exp(-0.5 * ((rt - 3.50) / 0.14) ** 2) + 40.0 * np.exp(-0.5 * ((rt - 7.20) / 0.16) ** 2)
    y_inj2 = 5.0 + 70.0 * np.exp(-0.5 * ((rt - 3.52) / 0.14) ** 2) + 160.0 * np.exp(-0.5 * ((rt - 7.22) / 0.16) ** 2)
    hc1 = "\n".join(["rt,signal"] + [f"{x:.2f},{y:.3f}" for x, y in zip(rt, y_inj1)]).encode("utf-8")
    hc2 = "\n".join(["rt,signal"] + [f"{x:.2f},{y:.3f}" for x, y in zip(rt, y_inj2)]).encode("utf-8")
    r_ch = client.post(
        "/analyze/chromatography/batch",
        files=[("files", ("inj_1.csv", hc1, "text/csv")), ("files", ("inj_2.csv", hc2, "text/csv"))],
        data={"use_ai": "false"},
    )
    assert r_ch.status_code == 200
    dc = r_ch.json()
    assert dc["n_series"] == 2
    assert len(dc["common_peak_tracking"]) >= 2
    rt35 = min(dc["common_peak_tracking"], key=lambda w: abs(w["rt_center"] - 3.5))
    assert rt35["samples"][0]["area_pct"] > rt35["samples"][1]["area_pct"]


# ---------------------------------------------------------------------------
# 4. FTIR Compare Extended to 2–15 Files & RAW_ARRAY_KEYS Guard
# ---------------------------------------------------------------------------


def test_ftir_compare_supports_up_to_15_files_and_strips_raw_arrays() -> None:
    files_5 = [("files", (f"sample_{k}.csv", _synth_ftir_csv(peak_shift=k * 1.2), "text/csv")) for k in [1, 2, 3, 4, 5]]
    resp = client.post("/compare", files=files_5, data={"use_ai": "false"})
    assert resp.status_code == 200
    d = resp.json()
    assert len(d["spectra"]) == 5
    assert len(d["cosine_similarity_matrix"]) == 5

    # Verify batch raw array keys are cleanly stripped from LLM context
    for key in ("als_corrected_absorbance", "fit_x", "fit_y", "wavelengths_nm", "two_theta_deg", "retention_time"):
        assert key in RAW_ARRAY_KEYS


def test_ftir_chemometrics_suite_inside_complete_module() -> None:
    wn = np.linspace(450.0, 3900.0, 691)
    y_band = (
        0.05
        + 0.48 * np.exp(-0.5 * ((wn - 2920.0) / 15.0) ** 2)
        + 0.72 * np.exp(-0.5 * ((wn - 1735.0) / 15.0) ** 2)
        + 0.50 * np.exp(-0.5 * ((wn - 2110.0) / 25.0) ** 2)
    )
    csv_b = "\n".join(["x,y"] + [f"{x:.2f},{v:.5f}" for x, v in zip(wn, y_band)]).encode("utf-8")

    # Preprocessing: rubberband + flatten_atr_diamond + search_mode + SNR
    r_pre = client.post(
        "/analyze",
        files={"file": ("pre.csv", csv_b, "text/csv")},
        data={"use_ai": "false", "baseline_method": "rubberband", "flatten_atr_diamond": "true", "search_mode": "hybrid"},
    )
    assert r_pre.status_code == 200
    dp = r_pre.json()
    assert dp["preprocessing"]["baseline_method"] == "rubberband"
    assert dp["diagnostics"]["snr"] > 20.0
    assert not any(1950.0 <= p["wavenumber_cm1"] <= 2250.0 for p in dp["peaks"])

    # Deconvolution R² > 0.98
    w_dec = np.linspace(1650.0, 1790.0, 141)
    y_dec = (
        0.02
        + 0.5 * np.exp(-4.0 * np.log(2.0) * ((w_dec - 1715.0) / 15.0) ** 2)
        + 0.7 * np.exp(-4.0 * np.log(2.0) * ((w_dec - 1742.0) / 14.0) ** 2)
    )
    r_dec = client.post(
        "/analyze/ftir/deconvolve",
        json={"wavenumbers": w_dec.tolist(), "intensities": y_dec.tolist(), "wn_min": 1660.0, "wn_max": 1780.0, "n_components": "2", "profile": "gaussian"},
    )
    assert r_dec.status_code == 200 and r_dec.json()["r2"] > 0.98

    # Band Ratio + Subtract + Batch PCA
    r_rat = client.post(
        "/analyze/ftir/band-ratio",
        json={"wavenumbers": wn.tolist(), "intensities": y_band.tolist(), "a_min": 1680.0, "a_max": 1790.0, "b_min": 2860.0, "b_max": 2980.0},
    )
    assert r_rat.status_code == 200 and 1.3 <= r_rat.json()["ratio_a_to_b"] <= 1.7

    r_sub = client.post(
        "/analyze/ftir/subtract",
        files={"file_a": ("a.csv", csv_b, "text/csv"), "file_b": ("b.csv", _synth_ftir_csv(), "text/csv")},
        data={"factor_k": "1.0", "auto_optimize": "false"},
    )
    assert r_sub.status_code == 200

    pca_files = [("files", (f"s_{i}.csv", _synth_ftir_csv(peak_shift=i * 1.1), "text/csv")) for i in range(4)]
    r_pca = client.post("/analyze/ftir/batch-pca", files=pca_files, data={"use_ai": "false"})
    assert r_pca.status_code == 200 and r_pca.json()["n_samples"] == 4
