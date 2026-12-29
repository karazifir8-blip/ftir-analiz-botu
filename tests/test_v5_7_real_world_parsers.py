"""Regression tests for v5.7 real-world instrument parsers, XRD ranking, and GZip."""

from __future__ import annotations

import struct
import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from src.analytical_modules import analyze_chromatography_bytes, analyze_tga_bytes, analyze_uvvis_bytes
from src.inference import FTIRAnalyzer, _is_bruker_opus_ext, parse_uploaded_spectrum
from src.xrd_reference import match_xrd_phases


@pytest.fixture(autouse=True)
def _disable_live_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def _make_minimal_opus_bytes(
    fxv: float,
    lxv: float,
    npt: int,
    y_vals: np.ndarray,
    block_code: str = "AB",
) -> bytes:
    """Build a synthetic minimal Bruker OPUS binary buffer (valid magic + directory + data/param)."""
    # Magic header (24 bytes): 0x0A0A FEFE, version, dir_offset, max_blocks, cur_blocks
    header_size = 24
    # 2 directory entries: data block + param block (12 bytes each)
    n_blocks = 2
    dir_size = n_blocks * 12
    data_offset = header_size + dir_size
    data_bytes = np.asarray(y_vals, dtype="<f4").tobytes()
    param_offset = data_offset + len(data_bytes)

    def _param(name: str, fmt_type: int, value_bytes: bytes) -> bytes:
        name_b = name.encode("ascii").ljust(4, b"\x00")
        # len in 2-byte words
        word_len = len(value_bytes) // 2
        return name_b + struct.pack("<HH", fmt_type, word_len) + value_bytes

    params = (
        _param("NPT", 0, struct.pack("<i", int(npt)))
        + _param("FXV", 1, struct.pack("<d", float(fxv)))
        + _param("LXV", 1, struct.pack("<d", float(lxv)))
        + b"END\x00\x00\x00\x00\x00"
    )

    header = struct.pack("<4s d iii", b"\x0a\x0a\xfe\xfe", 0.0, header_size, n_blocks, n_blocks)
    # Directory entry: (type_int, len_in_4byte_words, offset_bytes)
    # Data block type: low byte = 15 (AB data), second byte = 1 (AB) / 2 (TR)
    data_type = (1 << 8) | 15 if block_code == "AB" else (2 << 8) | 15
    param_type = (1 << 8) | 31
    d1 = struct.pack("<iii", data_type, len(data_bytes) // 4, data_offset)
    d2 = struct.pack("<iii", param_type, (len(params) + 3) // 4, param_offset)
    return header + d1 + d2 + data_bytes + params


def test_bruker_opus_numeric_extension_helper() -> None:
    assert _is_bruker_opus_ext(".opus")
    assert _is_bruker_opus_ext(".0")
    assert _is_bruker_opus_ext(".0000")
    assert _is_bruker_opus_ext(".0001")
    assert _is_bruker_opus_ext(".12")
    assert not _is_bruker_opus_ext(".spa")
    assert not _is_bruker_opus_ext(".jws")
    assert not _is_bruker_opus_ext(".12345")


def test_bruker_opus_0000_and_dc_trim() -> None:
    # 0.0 to 5200.0 cm^-1 simulates Bruker single-channel FFT DC bin
    npt = 260
    y = 0.05 + 0.5 * np.exp(-0.5 * ((np.linspace(0.0, 5200.0, npt) - 1700.0) / 80.0) ** 2)
    raw = _make_minimal_opus_bytes(fxv=0.0, lxv=5200.0, npt=npt, y_vals=y)

    parsed = parse_uploaded_spectrum(raw, "scan.0000")
    assert parsed.file_format == "bruker-opus (.0000)"
    assert float(parsed.wavenumbers[0]) >= 100.0
    assert float(parsed.wavenumbers[-1]) >= 5100.0
    assert parsed.repair_note is not None
    assert "100 cm⁻¹" in parsed.repair_note


def test_jcamp_xypoints_and_log_epsilon_uvvis() -> None:
    wls = np.linspace(162.4, 207.0, 60)
    vals = 2.2 + 2.5 * np.exp(-0.5 * ((wls - 178.0) / 4.0) ** 2)
    lines = [
        "##TITLE=Benzene",
        "##JCAMP-DX=4.24",
        "##DATA TYPE=UV/VIS SPECTRUM",
        "##XUNITS=Wavelength (nm)",
        "##YUNITS=Logarithm epsilon",
        "##XFACTOR=1.0",
        "##YFACTOR=1.0",
        "##XYPOINTS=(XY..XY)",
        *[f"{x:.4f},{y:.5f}" for x, y in zip(wls, vals)],
        "##END=",
    ]
    res = analyze_uvvis_bytes("\n".join(lines).encode("utf-8"), "benzene_uv.jdx")
    assert res["file_info"]["range_nm"][0] == pytest.approx(162.4, abs=0.1)
    assert res["file_info"]["converted_to_absorbance"] is False
    assert "epsilon" in res["file_info"]["y_unit_detected"].lower()
    assert res["summary"]["lambda_max_nm"] == pytest.approx(178.0, abs=1.5)


def test_utf16_multicolumn_dsc_with_turkish_decimal_scientific() -> None:
    temps = np.linspace(20.0, 320.0, 80)
    hf = -2.5 * np.exp(-0.5 * ((temps - 165.0) / 10.0) ** 2) + 0.1
    rows = [
        "AEM 11/03/2021 12:57:27",
        "HeatFlow :",
        "",
        "Index Time(s)       Sample Temperature(°C) HeatFlow(mW)",
    ]
    for idx, (t_c, h_v) in enumerate(zip(temps, hf), start=1):
        ts = f"{t_c:.6E}".replace(".", ",")
        hs = f"{h_v:.6E}".replace(".", ",")
        tm = f"{(idx - 1) * 2.1:.1E}".replace(".", ",")
        rows.append(f"{idx:<5d} {tm:<13s} {ts:<22s} {hs}")
    raw = ("\r\n".join(rows)).encode("utf-16")
    res = analyze_tga_bytes(raw, "sample_dsc.txt", mode="dsc")
    assert res["file_info"]["temp_range_c"][0] == pytest.approx(20.0, abs=0.5)
    assert res["file_info"]["temp_range_c"][1] == pytest.approx(320.0, abs=0.5)
    assert res["file_info"]["selected_columns"] is not None
    assert "Temperature" in res["file_info"]["selected_columns"]
    assert res["summary"]["dominant_peak_c"] == pytest.approx(165.0, abs=5.0)


def test_multicolumn_hplc_csv_header_selection() -> None:
    rt = np.linspace(0.0, 15.0, 200)
    sig = 2.0 * np.exp(-0.5 * ((rt - 6.5) / 0.25) ** 2)
    bg = 30.0 - 0.5 * rt
    meas = sig + bg
    lines = ["time,measured_signal,true_signal,true_background"]
    for t, m, s, b in zip(rt, meas, sig, bg):
        lines.append(f"{t:.4f},{m:.4f},{s:.4f},{b:.4f}")
    res = analyze_chromatography_bytes("\n".join(lines).encode("utf-8"), "drift.csv")
    assert res["file_info"]["selected_columns"] == "time vs measured_signal"
    assert res["summary"]["dominant_rt"] == pytest.approx(6.5, abs=0.2)


def test_overlap_masked_ftir_search_handles_narrow_mct_range() -> None:
    wn = np.linspace(680.0, 4000.0, 800)
    y = 0.05 + 0.6 * np.exp(-0.5 * ((wn - 1030.0) / 30.0) ** 2) + 0.2 * np.exp(-0.5 * ((wn - 3400.0) / 120.0) ** 2)
    txt = "\n".join(f"{x:.2f} {v:.5f}" for x, v in zip(wn, y)).encode("utf-8")
    analyzer = FTIRAnalyzer()
    res = analyzer.analyze_bytes(txt, "mct_narrow.txt")
    assert len(res["top_matches"]) == 3
    assert np.isfinite(res["top_matches"][0]["similarity"])
    assert res["file_info"]["coverage_warning"] is not None


def test_xrd_false_positive_suppression_quartz_plus_weak_noise() -> None:
    # Real Quartz major reflections + several weak 5% noise peaks that used to inflate 2-3 peak cubic phases
    obs = [
        {"d_spacing_a": 4.257, "relative_intensity_pct": 22.0},
        {"d_spacing_a": 3.343, "relative_intensity_pct": 100.0},
        {"d_spacing_a": 2.457, "relative_intensity_pct": 8.0},
        {"d_spacing_a": 2.282, "relative_intensity_pct": 8.0},
        {"d_spacing_a": 1.818, "relative_intensity_pct": 14.0},
        {"d_spacing_a": 1.541, "relative_intensity_pct": 12.0},
        # Weak noise ripples
        {"d_spacing_a": 2.355, "relative_intensity_pct": 5.0},
        {"d_spacing_a": 2.040, "relative_intensity_pct": 4.5},
        {"d_spacing_a": 2.750, "relative_intensity_pct": 4.0},
    ]
    matches = match_xrd_phases(obs, wavelength_angstrom=1.5406, two_theta_range=(10.0, 75.0), top_k=5)
    assert len(matches) >= 2
    assert "Quartz" in matches[0]["phase_name"]
    # Note: with 1,500 COD phases, Berlinite (AlPO4, Quartz homeotype) ranks #2 closely;
    # non-isostructural false-positive cubic noise phases must stay well below Quartz.
    non_homeotype = [m for m in matches[1:] if "berlinite" not in m["phase_name"].lower()]
    assert non_homeotype
    assert matches[0]["score"] - non_homeotype[0]["score"] >= 10.0


def test_gzip_middleware_compresses_large_responses() -> None:
    app = create_app()
    client = TestClient(app)
    wn = np.linspace(400.0, 4000.0, 900)
    y = 0.05 + 0.5 * np.exp(-0.5 * ((wn - 1700.0) / 40.0) ** 2)
    payload = "\n".join(f"{x:.2f} {v:.5f}" for x, v in zip(wn, y)).encode("utf-8")
    resp = client.post(
        "/analyze",
        files={"file": ("gzip_test.txt", payload)},
        data={"use_ai": "false"},
        headers={"Accept-Encoding": "gzip"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("content-encoding") == "gzip"


def test_jcamp_peak_table_and_reflectance_uvvis() -> None:
    wls = np.linspace(300.0, 800.0, 51)
    refl = np.linspace(5.0, 70.0, 51)
    lines = [
        "##JCAMP-DX=4.24",
        "##DATA TYPE=UV SPECTRUM",
        "##XUNITS=wavelength [nm]",
        "##YUNITS=Reflectance",
        "##PEAK TABLE=(XY..XY)",
        *[f"{x:.1f} {y:.3f}" for x, y in zip(wls, refl)],
        "##END=",
    ]
    res = analyze_uvvis_bytes("\n".join(lines).encode("utf-8"), "refl.jdx")
    assert res["file_info"]["range_nm"] == [300.0, 800.0]
    assert res["file_info"]["converted_to_absorbance"] is False
    assert "reflectance" in res["file_info"]["y_unit_detected"].lower()


def test_mettler_toledo_stare_tga_and_ta_instruments_q500() -> None:
    temps = np.linspace(50.0, 750.0, 80)
    mass_mg = 5.0 - 3.5 / (1.0 + np.exp(-(temps - 350.0) / 25.0))
    # Mettler Toledo STARe format with bracketed unit row
    mt_lines = [
        "Curve:",
        "          Index              t             Ts             Tr          Value",
        "                           [s]           [°C]           [°C]           [mg]",
    ]
    for i, (tc, m) in enumerate(zip(temps, mass_mg)):
        mt_lines.append(f"{i:15d}{i * 10:15d}{tc:15.3f}{tc + 1.0:15.3f}{m:15.5f}")
    r_mt = analyze_tga_bytes("\n".join(mt_lines).encode("utf-8"), "mettler.txt", mode="tga")
    assert r_mt["file_info"]["selected_columns"] == "Ts vs Value"
    assert r_mt["file_info"]["temp_range_c"] == pytest.approx([50.0, 750.0], abs=0.5)
    assert r_mt["summary"]["total_mass_loss_pct"] == pytest.approx(70.0, abs=3.0)

    # TA Instruments Q500 format with Sig1..Sig3, StartOfData, and dummy 0.0 mg first row
    ta_lines = [
        "Instrument\tTGA Q500",
        "Sig1\tTime (min)",
        "Sig2\tTemperature (°C)",
        "Sig3\tWeight (mg)",
        "StartOfData",
        "-3.0\t1.0\t0.0",
    ]
    for i, (tc, m) in enumerate(zip(temps, mass_mg)):
        ta_lines.append(f"{i * 0.5:.3f}\t{tc:.3f}\t{m:.5f}")
    r_ta = analyze_tga_bytes("\n".join(ta_lines).encode("utf-8"), "q500.txt", mode="tga")
    assert r_ta["file_info"]["selected_columns"] == "Temperature (°C) vs Weight (mg)"
    assert r_ta["summary"]["total_mass_loss_pct"] == pytest.approx(70.0, abs=3.0)
    assert r_ta["summary"]["residue_pct"] == pytest.approx(30.0, abs=3.0)
