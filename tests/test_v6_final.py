"""Offline verification suite for v6.0 platform upgrades."""

from __future__ import annotations

import json
import sys
import time
import types as py_types
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from api.main import _call_gemini, create_app
from src.analytical_modules import analyze_tga_bytes, analyze_xrd_bytes
from src.xrd_reference import load_xrd_phases, match_xrd_phases


@pytest.fixture(autouse=True)
def _disable_live_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep all v6.0 tests 100% offline with zero live LLM traffic."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def _make_multicycle_dsc_csv() -> bytes:
    """Synthetic Heating (30->300°C) -> Cooling (300->30°C) -> Heating (30->320°C) curve."""
    t1 = np.linspace(30.0, 300.0, 120)
    y1 = -2.5 * np.exp(-0.5 * ((t1 - 155.0) / 8.0) ** 2)

    t2 = np.linspace(300.0, 30.0, 100)
    y2 = 2.0 * np.exp(-0.5 * ((t2 - 125.0) / 7.0) ** 2)

    t3 = np.linspace(30.0, 320.0, 130)
    y3 = -3.0 * np.exp(-0.5 * ((t3 - 230.0) / 8.0) ** 2)

    ts = np.concatenate([t1, t2, t3])
    ys = np.concatenate([y1, y2, y3])
    lines = ["Temperature_C,HeatFlow_mW"] + [f"{t:.3f},{y:.5f}" for t, y in zip(ts, ys)]
    return "\n".join(lines).encode("utf-8")


def _make_buoyancy_drifted_tga_csv() -> bytes:
    """Synthetic TGA curve that drops slightly below 0% (residue ~ -0.6%, loss ~ 100.6%)."""
    t = np.linspace(30.0, 800.0, 220)
    # Smooth step around 360°C dropping from 100.0 down to -0.60
    mass = 100.0 - 100.6 / (1.0 + np.exp(-(t - 360.0) / 22.0))
    lines = ["Temp_C,Mass_pct"] + [f"{ti:.2f},{mi:.4f}" for ti, mi in zip(t, mass)]
    return "\n".join(lines).encode("utf-8")


def _make_synthetic_xrd_xy(d_lines: list[tuple[float, float]], lam: float = 1.54184) -> bytes:
    tt = np.linspace(10.0, 80.0, 1400)
    y = np.full_like(tt, 25.0)
    for d_val, rel_i in d_lines:
        s = lam / (2.0 * d_val)
        if 0.0 < s < 1.0:
            center = float(2.0 * np.degrees(np.arcsin(s)))
            y += rel_i * 10.0 * np.exp(-0.5 * ((tt - center) / 0.16) ** 2)
    lines = [f"{a:.4f} {b:.3f}" for a, b in zip(tt, y)]
    return "\n".join(lines).encode("utf-8")


def test_multicycle_dsc_segment_detection_and_selection() -> None:
    raw = _make_multicycle_dsc_csv()
    res1 = analyze_tga_bytes(raw, "cycle_demo.csv", mode="dsc")
    assert len(res1["segments"]) == 3
    assert [s["label"] for s in res1["segments"]] == ["1. Isıtma", "1. Soğutma", "2. Isıtma"]
    assert res1["active_segment"] == 1
    assert any(abs(p["t_peak_c"] - 155.0) <= 10.0 for p in res1["peaks"])

    client = TestClient(create_app())
    resp = client.post(
        "/analyze/tga",
        files={"file": ("cycle_demo.csv", raw, "text/csv")},
        data={"mode": "dsc", "ramp_segment": "3", "use_ai": "false"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["active_segment"] == 3
    assert len(body["segments"]) == 3
    assert any(abs(p["t_peak_c"] - 230.0) <= 10.0 for p in body["peaks"])

    bad_resp = client.post(
        "/analyze/tga",
        files={"file": ("cycle_demo.csv", raw, "text/csv")},
        data={"mode": "dsc", "ramp_segment": "9", "use_ai": "false"},
    )
    assert bad_resp.status_code == 400


def test_tga_physical_mass_loss_and_residue_clamping() -> None:
    raw = _make_buoyancy_drifted_tga_csv()
    res = analyze_tga_bytes(raw, "buoyancy_drift.csv", mode="tga")
    assert res["summary"]["total_mass_loss_pct"] == 100.0
    assert res["summary"]["residue_pct"] == 0.0
    drift_note = res["file_info"].get("drift_note") or ""
    assert "0–100%" in drift_note
    assert len(res["segments"]) == 1


def test_gemini_silent_retry_on_transient_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-offline-test-key")

    class _FakeTransientError(Exception):
        code = 503
        status = "UNAVAILABLE"

    call_count = {"n": 0}

    def _fake_generate_content(**_kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise _FakeTransientError("Service temporarily unavailable")
        out = MagicMock()
        out.text = "Geçici 503 sonrası başarıyla üretilen doğrulama raporu."
        return out

    fake_client = MagicMock()
    fake_client.models.generate_content.side_effect = _fake_generate_content

    fake_genai_mod = py_types.ModuleType("google.genai")
    fake_genai_mod.Client = MagicMock(return_value=fake_client)
    fake_types_mod = py_types.ModuleType("google.genai.types")
    fake_types_mod.GenerateContentConfig = lambda **kw: kw
    fake_types_mod.HttpOptions = lambda **kw: kw
    fake_genai_mod.types = fake_types_mod

    fake_google_pkg = py_types.ModuleType("google")
    fake_google_pkg.genai = fake_genai_mod

    with (
        patch.dict(
            sys.modules,
            {
                "google": fake_google_pkg,
                "google.genai": fake_genai_mod,
                "google.genai.types": fake_types_mod,
            },
        ),
        patch.object(api_main.time, "sleep", return_value=None),
    ):
        result = _call_gemini(
            system_instruction="Test instruction",
            contents="Test content",
            use_ai=True,
        )

    assert call_count["n"] == 2
    assert result["status"] == "ok"
    assert result["enabled"] is True
    assert "başarıyla üretilen" in (result["text"] or "")


def test_expanded_xrd_library_speed_and_accuracy() -> None:
    phases = load_xrd_phases()
    assert len(phases) >= 1400
    xrd_json = Path("models/xrd_peaks_ref.json")
    assert xrd_json.exists()
    assert xrd_json.stat().st_size < 3 * 1024 * 1024

    # Synthetic ZnO (wurtzite), TiO2 (anatase), and alpha-SiO2 (quartz)
    cases = [
        ("zno.xy", [(2.814, 57), (2.603, 44), (2.476, 100), (1.911, 23), (1.625, 32), (1.477, 29)], "ZnO"),
        ("anatase.xy", [(3.520, 100), (2.378, 22), (1.892, 35), (1.667, 20), (1.481, 14)], "Anatase"),
        ("quartz.xy", [(4.257, 22), (3.343, 100), (2.457, 10), (2.282, 10), (1.818, 14), (1.542, 12)], "Quartz"),
    ]
    for fname, lines, expected_kw in cases:
        res = analyze_xrd_bytes(_make_synthetic_xrd_xy(lines), fname)
        assert res["phase_matches"], f"No phase match for {fname}"
        assert expected_kw.lower() in res["phase_matches"][0]["phase_name"].lower(), (
            f"Expected {expected_kw} #1 for {fname}, got {res['phase_matches'][0]['phase_name']}"
        )
        t0 = time.perf_counter()
        match_xrd_phases(res["peaks"], 1.54184, (10.0, 80.0), top_k=5)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert elapsed_ms < 150.0, f"XRD search too slow: {elapsed_ms:.1f} ms"


def test_v6_ftir_library_integrity_and_own_ftir_exclusion() -> None:
    meta_path = Path("models/reference_meta.json")
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["n_reference_spectra"] >= 4500
    assert meta["own_ftir_excluded_from_training"] is True

    sources = {rec["source"] for rec in meta["records"]}
    assert "OWN_TUBITAK_2209A" not in sources
    assert "FTIR_PLASTICS" not in sources

    # File-size hard gates (< 45 MB per file in models/)
    for art in Path("models").iterdir():
        if art.is_file():
            assert art.stat().st_size < 45 * 1024 * 1024, f"{art.name} exceeds 45 MB limit"
