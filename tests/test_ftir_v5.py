"""Unit and integration tests for v5 upgrades:

- Pure-Python binary readers (.spa and Bruker OPUS .0/.opus + corrupt handling)
- Advanced FTIR preprocessing parameters (rubberband, diamond flatten, range cut, SNR)
- Dual float16 search indices (als_snv, deriv1, hybrid)
- Chemometrics endpoints (/deconvolve, /band-ratio, /subtract, /batch-pca)
- Lightweight powder XRD Search-Match phase identification & stick diagrams
"""

from __future__ import annotations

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
from src.utils import get_project_root  # noqa: E402

client = TestClient(create_app())


@pytest.fixture(autouse=True)
def _isolate_offline_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep v5 tests 100% offline with clean rate limiter and forbidden live Gemini network."""
    app_state = getattr(client.app, "state", None)
    if app_state is not None and hasattr(app_state, "rate_limiter"):
        app_state.rate_limiter.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    def _forbid_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Tests must not call live Gemini API!")

    monkeypatch.setattr(google_genai, "Client", _forbid_network)


def _make_ftir_absorbance(wn: np.ndarray, *, shift: float = 0.0, add_diamond: bool = False) -> np.ndarray:
    y = 0.04 + 0.02 * np.exp(-((wn - 1900.0) / 900.0) ** 2)
    for center, amp, sigma in [
        (3410.0, 0.25, 95.0),
        (2922.0 + shift, 0.48, 20.0),
        (1735.0 + shift, 0.72, 16.0),
        (1458.0, 0.36, 18.0),
        (1165.0, 0.50, 24.0),
        (725.0, 0.24, 15.0),
    ]:
        y += amp * np.exp(-0.5 * ((wn - center) / sigma) ** 2)
    if add_diamond:
        # ATR diamond crystal artifact band inside 1900-2300 cm^-1
        y += 0.65 * np.exp(-0.5 * ((wn - 2110.0) / 30.0) ** 2)
    return y


def _build_synthetic_spa(wn: np.ndarray, y_trans_pct: np.ndarray, title: str = "Polyester Film") -> bytes:
    """Construct a valid minimal Thermo OMNIC .spa binary file (% Transmittance)."""
    header = bytearray(0x130 + 16 * 3)
    header[:18] = b"Spectral Data File"
    title_bytes = title.encode("latin1")[:250]
    header[30 : 30 + len(title_bytes)] = title_bytes
    struct.pack_into("<H", header, 0x126, 3)

    key2_bytes = struct.pack("<4I2f", 1, len(wn), 1, 16, float(wn[0]), float(wn[-1]))
    key3_bytes = np.asarray(y_trans_pct, dtype="<f4").tobytes()
    key27_bytes = b"Final format: % Transmittance\x00Instrument: Nicolet iS10\x00"

    pos2 = len(header)
    pos3 = pos2 + len(key2_bytes)
    pos27 = pos3 + len(key3_bytes)

    struct.pack_into("<HII", header, 0x130, 2, pos2, len(key2_bytes))
    struct.pack_into("<HII", header, 0x140, 3, pos3, len(key3_bytes))
    struct.pack_into("<HII", header, 0x150, 27, pos27, len(key27_bytes))

    return bytes(header) + key2_bytes + key3_bytes + key27_bytes


def _opus_param_entry(name: str, type_idx: int, val: int | float | str) -> bytes:
    if type_idx == 0:
        payload = struct.pack("<i", int(val))
    elif type_idx == 1:
        payload = struct.pack("<d", float(val))
    else:
        raw = str(val).encode("latin1") + b"\x00"
        if len(raw) % 2 == 1:
            raw += b"\x00"
        payload = raw
    return name.encode("ascii")[:3].ljust(4, b"\x00") + struct.pack("<HH", type_idx, len(payload) // 2) + payload


def _build_synthetic_opus(wn: np.ndarray, y_abs: np.ndarray) -> bytes:
    """Construct a valid minimal Bruker OPUS (.0) binary file (Absorbance AB series)."""
    data_bytes = np.asarray(y_abs, dtype="<f4").tobytes()
    param_bytes = (
        _opus_param_entry("NPT", 0, len(wn))
        + _opus_param_entry("FXV", 1, float(wn[0]))
        + _opus_param_entry("LXV", 1, float(wn[-1]))
        + _opus_param_entry("DXU", 3, "WN")
        + b"END\x00\x00\x00\x00\x00"
    )
    # Pad parameter chunk to 4-byte boundary so csize = len // 4
    while len(param_bytes) % 4 != 0:
        param_bytes += b"\x00"

    dir_start = 24
    n_blocks = 2
    off_data = dir_start + 12 * n_blocks
    off_param = off_data + len(data_bytes)

    hdr = bytearray(24)
    hdr[0:4] = b"\x0a\x0a\xfe\xfe"
    struct.pack_into("<I", hdr, 12, dir_start)
    struct.pack_into("<I", hdr, 20, n_blocks)

    entry_data = struct.pack("<BBBBII", 15, 4, 0, 0, len(data_bytes) // 4, off_data)
    entry_param = struct.pack("<BBBBII", 31, 4, 0, 0, len(param_bytes) // 4, off_param)
    return bytes(hdr) + entry_data + entry_param + data_bytes + param_bytes


# ---------------------------------------------------------------------------
# 1. Pure-Python Binary Readers (.spa & Bruker OPUS .0)
# ---------------------------------------------------------------------------


def test_binary_spa_and_opus_readers_and_corrupt_rejection() -> None:
    wn = np.linspace(400.0, 4000.0, 901)
    y_abs = _make_ftir_absorbance(wn)
    y_trans = 100.0 * (10.0 ** (-y_abs))

    # 1a. Valid Thermo OMNIC .spa (%T -> Absorbance conversion checked)
    spa_bytes = _build_synthetic_spa(wn[::-1].copy(), y_trans[::-1].copy())
    resp_spa = client.post(
        "/analyze",
        files={"file": ("poly_test.spa", spa_bytes, "application/octet-stream")},
        data={"use_ai": "false"},
    )
    assert resp_spa.status_code == 200
    d_spa = resp_spa.json()
    assert d_spa["file_info"]["format"] == "thermo-spa (.spa)"
    assert d_spa["file_info"]["converted_to_absorbance"] is True
    assert d_spa["file_info"]["n_native_points"] == 901
    assert any(1715.0 <= p["wavenumber_cm1"] <= 1755.0 for p in d_spa["peaks"])

    # 1b. Valid Bruker OPUS .0
    opus_bytes = _build_synthetic_opus(wn, y_abs)
    resp_opus = client.post(
        "/analyze",
        files={"file": ("sample_scan.0", opus_bytes, "application/octet-stream")},
        data={"use_ai": "false"},
    )
    assert resp_opus.status_code == 200
    d_opus = resp_opus.json()
    assert d_opus["file_info"]["format"] == "bruker-opus (.0)"
    assert d_opus["file_info"]["converted_to_absorbance"] is False
    assert any(1715.0 <= p["wavenumber_cm1"] <= 1755.0 for p in d_opus["peaks"])

    # 1c. Corrupt .0 / .opus cleanly returns HTTP 400 without crashing
    resp_bad_opus = client.post(
        "/analyze",
        files={"file": ("corrupt.0", b"\x00\x00BAD_OPUS_BYTES", "application/octet-stream")},
    )
    assert resp_bad_opus.status_code == 400
    assert "Bruker OPUS" in resp_bad_opus.json()["detail"]


# ---------------------------------------------------------------------------
# 2. Preprocessing Parameters, Baseline Preview, Diamond Flatten & SNR
# ---------------------------------------------------------------------------


def test_preprocessing_options_baseline_diamond_cut_and_snr() -> None:
    wn = np.linspace(400.0, 4000.0, 901)
    y_diamond = _make_ftir_absorbance(wn, add_diamond=True)
    csv_lines = ["wavenumber,absorbance"] + [f"{x:.2f},{y:.5f}" for x, y in zip(wn, y_diamond)]
    csv_bytes = "\n".join(csv_lines).encode("utf-8")

    # Without diamond flatten, 2110 peak appears; with rubberband + flatten_atr_diamond + cut_range, it disappears
    resp_flat = client.post(
        "/analyze",
        files={"file": ("atr_diamond.csv", csv_bytes, "text/csv")},
        data={
            "use_ai": "false",
            "baseline_method": "rubberband",
            "flatten_atr_diamond": "true",
            "cut_min_cm1": "600",
            "cut_max_cm1": "3600",
            "search_mode": "hybrid",
        },
    )
    assert resp_flat.status_code == 200
    d_flat = resp_flat.json()
    assert d_flat["preprocessing"]["baseline_method"] == "rubberband"
    assert d_flat["preprocessing"]["flatten_atr_diamond"] is True
    assert d_flat["preprocessing"]["cut_range_cm1"] == [600.0, 3600.0]
    assert len(d_flat["spectrum"]["baseline"]) == len(d_flat["spectrum"]["wavenumbers_cm1"])
    assert max(d_flat["spectrum"]["wavenumbers_cm1"]) <= 3600.1
    assert min(d_flat["spectrum"]["wavenumbers_cm1"]) >= 599.9
    assert not any(1950.0 <= p["wavenumber_cm1"] <= 2250.0 for p in d_flat["peaks"])
    assert d_flat["diagnostics"]["snr"] > 50.0
    assert d_flat["diagnostics"]["snr_quality"] == "Yüksek"

    # Very noisy spectrum triggers Low SNR quality + warning banner
    rng = np.random.default_rng(42)
    y_noisy = 0.05 + 0.08 * np.exp(-0.5 * ((wn - 1735.0) / 16.0) ** 2) + rng.normal(0.0, 0.03, size=len(wn))
    noisy_csv = "\n".join(["x,y"] + [f"{x:.2f},{y:.5f}" for x, y in zip(wn, y_noisy)]).encode("utf-8")
    resp_noisy = client.post(
        "/analyze",
        files={"file": ("noisy_scan.csv", noisy_csv, "text/csv")},
        data={"use_ai": "false"},
    )
    assert resp_noisy.status_code == 200
    d_noisy = resp_noisy.json()
    assert d_noisy["diagnostics"]["snr_quality"] == "Düşük"
    assert d_noisy["diagnostics"]["snr_warning"]


# ---------------------------------------------------------------------------
# 3. Dual Float16 Reference Matrix & Search Modes (als_snv / deriv1 / hybrid)
# ---------------------------------------------------------------------------


def test_dual_float16_index_and_search_modes() -> None:
    npz_path = get_project_root() / "models" / "reference_library.npz"
    with np.load(npz_path) as lib:
        assert "X_ref_unit" in lib.files
        assert "X_ref_deriv1_unit" in lib.files
        assert lib["X_ref_unit"].dtype == np.float16
        assert lib["X_ref_deriv1_unit"].dtype == np.float16
        assert lib["X_ref_unit"].shape == lib["X_ref_deriv1_unit"].shape

    ftir_dir = get_project_root() / "data" / "raw" / "own_ftir"
    cezno_bytes = (ftir_dir / "CeZnO (1).txt").read_bytes()

    for mode in ("als_snv", "deriv1", "hybrid"):
        resp = client.post(
            "/analyze",
            files={"file": ("CeZnO (1).txt", cezno_bytes, "text/plain")},
            data={"use_ai": "false", "search_mode": mode},
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["preprocessing"]["search_mode"] == mode
        top1 = payload["top_matches"][0]
        assert top1["search_mode"] == mode
        assert "similarity_als_snv" in top1 and "similarity_deriv1" in top1
        if mode == "hybrid":
            expected = 0.60 * top1["similarity_als_snv"] + 0.40 * top1["similarity_deriv1"]
            assert abs(top1["similarity"] - expected) < 1e-3
        elif mode == "deriv1":
            assert abs(top1["similarity"] - top1["similarity_deriv1"]) < 1e-4
        else:
            assert abs(top1["similarity"] - top1["similarity_als_snv"]) < 1e-4


# ---------------------------------------------------------------------------
# 4. Peak Deconvolution (/analyze/ftir/deconvolve)
# ---------------------------------------------------------------------------


def test_ftir_deconvolution_gaussian_and_auto_components() -> None:
    wn = np.linspace(1640.0, 1800.0, 161)
    # 2 overlapping Gaussians: center 1715 (amp 0.50, fwhm 16), center 1742 (amp 0.70, fwhm 14)
    g1 = 0.50 * np.exp(-4.0 * np.log(2.0) * ((wn - 1715.0) / 16.0) ** 2)
    g2 = 0.70 * np.exp(-4.0 * np.log(2.0) * ((wn - 1742.0) / 14.0) ** 2)
    y = 0.05 + g1 + g2

    resp = client.post(
        "/analyze/ftir/deconvolve",
        json={
            "wavenumbers": wn.tolist(),
            "intensities": y.tolist(),
            "wn_min": 1660.0,
            "wn_max": 1785.0,
            "n_components": "2",
            "profile": "gaussian",
        },
    )
    assert resp.status_code == 200
    d = resp.json()
    assert d["n_components"] == 2
    assert d["r2"] > 0.995
    centers = sorted(c["center_cm1"] for c in d["components"])
    assert abs(centers[0] - 1715.0) < 1.5
    assert abs(centers[1] - 1742.0) < 1.5
    total_pct = sum(c["area_pct"] for c in d["components"])
    assert abs(total_pct - 100.0) < 0.5
    assert len(d["y_residual"]) == len(d["x_fit"])

    # Auto component count + Pseudo-Voigt should also converge cleanly
    resp_auto = client.post(
        "/analyze/ftir/deconvolve",
        json={
            "wavenumbers": wn.tolist(),
            "intensities": y.tolist(),
            "wn_min": 1660.0,
            "wn_max": 1785.0,
            "n_components": "auto",
            "profile": "pseudo_voigt",
        },
    )
    assert resp_auto.status_code == 200
    assert resp_auto.json()["r2"] > 0.99


# ---------------------------------------------------------------------------
# 5. Band Area Integration & Index Ratio (/analyze/ftir/band-ratio)
# ---------------------------------------------------------------------------


def test_ftir_band_ratio_known_gaussian_areas() -> None:
    wn = np.linspace(1500.0, 3200.0, 851)
    # Two well-separated bands with equal FWHM=25 cm^-1 and amplitudes 0.80 vs 0.40 -> 2.00 ratio
    y = (
        0.02
        + 0.80 * np.exp(-0.5 * ((wn - 1730.0) / 12.0) ** 2)
        + 0.40 * np.exp(-0.5 * ((wn - 2920.0) / 12.0) ** 2)
    )
    resp = client.post(
        "/analyze/ftir/band-ratio",
        json={
            "wavenumbers": wn.tolist(),
            "intensities": y.tolist(),
            "a_min": 1670.0,
            "a_max": 1790.0,
            "b_min": 2860.0,
            "b_max": 2980.0,
        },
    )
    assert resp.status_code == 200
    d = resp.json()
    assert abs(d["ratio_a_to_b"] - 2.0) < 0.08
    assert len(d["region_a"]["polygon_x"]) > 10
    assert abs(d["region_a"]["peak_wn_cm1"] - 1730.0) <= 3.0


# ---------------------------------------------------------------------------
# 6. Weighted Spectral Subtraction A - k*B (/analyze/ftir/subtract)
# ---------------------------------------------------------------------------


def test_ftir_weighted_subtraction_and_auto_optimize() -> None:
    wn = np.linspace(450.0, 4000.0, 888)
    matrix_b = (
        0.02
        + 0.55 * np.exp(-0.5 * ((wn - 2920.0) / 22.0) ** 2)
        + 0.40 * np.exp(-0.5 * ((wn - 1460.0) / 18.0) ** 2)
    )
    analyte = 0.70 * np.exp(-0.5 * ((wn - 1738.0) / 15.0) ** 2)
    sample_a = 1.40 * matrix_b + analyte

    bytes_a = "\n".join(["x,y"] + [f"{x:.2f},{y:.5f}" for x, y in zip(wn, sample_a)]).encode("utf-8")
    bytes_b = "\n".join(["x,y"] + [f"{x:.2f},{y:.5f}" for x, y in zip(wn, matrix_b)]).encode("utf-8")

    resp = client.post(
        "/analyze/ftir/subtract",
        files={
            "file_a": ("sample_a.csv", bytes_a, "text/csv"),
            "file_b": ("matrix_b.csv", bytes_b, "text/csv"),
        },
        data={"factor_k": "1.0", "auto_optimize": "true"},
    )
    assert resp.status_code == 200
    d = resp.json()
    assert 1.15 <= d["factor_k"] <= 1.65
    assert any(1725.0 <= p["wavenumber_cm1"] <= 1750.0 for p in d["positive_peaks"])
    assert len(d["diff"]) == len(d["wavenumbers_cm1"])


# ---------------------------------------------------------------------------
# 7. Batch PCA Analysis (/analyze/ftir/batch-pca)
# ---------------------------------------------------------------------------


def test_ftir_batch_pca_scores_loadings_and_outlier_flag() -> None:
    wn = np.linspace(450.0, 3900.0, 691)
    files_payload = []
    # 4 closely related spectra + 1 structurally distinct outlier
    for idx in range(4):
        y = _make_ftir_absorbance(wn, shift=idx * 0.8)
        raw = "\n".join(["x,y"] + [f"{x:.2f},{v:.5f}" for x, v in zip(wn, y)]).encode("utf-8")
        files_payload.append(("files", (f"rep_{idx + 1}.csv", raw, "text/csv")))

    y_outlier = 0.03 + 0.90 * np.exp(-0.5 * ((wn - 1030.0) / 30.0) ** 2) + 0.45 * np.exp(-0.5 * ((wn - 800.0) / 22.0) ** 2)
    raw_out = "\n".join(["x,y"] + [f"{x:.2f},{v:.5f}" for x, v in zip(wn, y_outlier)]).encode("utf-8")
    files_payload.append(("files", ("outlier_silicate.csv", raw_out, "text/csv")))

    resp = client.post(
        "/analyze/ftir/batch-pca",
        files=files_payload,
        data={"sample_note": "Paralel sentez grubu", "use_ai": "false"},
    )
    assert resp.status_code == 200
    d = resp.json()
    assert d["n_samples"] == 5
    assert len(d["explained_variance_pct"]) == 3
    assert d["explained_variance_pct"][0] > 60.0
    assert len(d["pc1_loading"]) == len(d["wavenumbers_cm1"])
    assert len(d["pc2_loading"]) == len(d["wavenumbers_cm1"])
    assert d["samples"][4]["filename"] == "outlier_silicate.csv"
    assert d["samples"][4]["is_outlier"] is True

    # Under 4 files must be rejected with HTTP 400
    resp_too_few = client.post("/analyze/ftir/batch-pca", files=files_payload[:3], data={"use_ai": "false"})
    assert resp_too_few.status_code == 400


# ---------------------------------------------------------------------------
# 8. XRD Search-Match Phase Identification & RAW_ARRAY_KEYS Guard
# ---------------------------------------------------------------------------


def _synthesize_xrd_from_d(d_rel_pairs: list[tuple[float, float]], lam: float = 1.5406) -> bytes:
    tt = np.linspace(15.0, 75.0, 3001)
    y = np.full_like(tt, 45.0)
    for d_val, rel in d_rel_pairs:
        theta_rad = math.asin(lam / (2.0 * d_val))
        two_theta = 2.0 * math.degrees(theta_rad)
        if 15.0 <= two_theta <= 75.0:
            y += (rel * 12.0) * np.exp(-0.5 * ((tt - two_theta) / 0.14) ** 2)
    return "\n".join(["two_theta,intensity"] + [f"{x:.3f},{v:.2f}" for x, v in zip(tt, y)]).encode("utf-8")


def test_xrd_search_match_identifies_zno_and_anatase_and_keeps_raw_keys_safe() -> None:
    zno_csv = _synthesize_xrd_from_d(
        [(2.814, 57.0), (2.603, 44.0), (2.476, 100.0), (1.911, 23.0), (1.625, 32.0), (1.477, 27.0)]
    )
    resp_zno = client.post(
        "/analyze/xrd",
        files={"file": ("synth_zno.csv", zno_csv, "text/csv")},
        data={"anode": "Cu", "use_ai": "false"},
    )
    assert resp_zno.status_code == 200
    d_zno = resp_zno.json()
    assert len(d_zno["phase_matches"]) >= 1
    assert d_zno["phase_matches"][0]["phase_id"] == "zno_wurtzite"
    assert d_zno["phase_matches"][0]["matched_peaks"] >= 4
    assert len(d_zno["phase_matches"][0]["stick_2theta"]) == len(d_zno["phase_matches"][0]["stick_intensity"])

    anatase_csv = _synthesize_xrd_from_d(
        [(3.520, 100.0), (2.378, 20.0), (1.893, 35.0), (1.701, 20.0), (1.667, 20.0)]
    )
    resp_ana = client.post(
        "/analyze/xrd",
        files={"file": ("synth_tio2.csv", anatase_csv, "text/csv")},
        data={"anode": "Cu", "use_ai": "false"},
    )
    assert resp_ana.status_code == 200
    assert resp_ana.json()["phase_matches"][0]["phase_id"] == "tio2_anatase"

    # Confirm heavy array keys added in v5 stay excluded from LLM context payloads
    for k in ("deriv1_snv", "pc1_loading", "pc2_loading", "spec_a", "spec_b", "diff", "y_total_fit", "curve"):
        assert k in RAW_ARRAY_KEYS
