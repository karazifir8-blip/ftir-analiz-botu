"""Verification tests for v5.5 upgrades: 450-phase XRD search-match, TGA/DSC hints, and API health."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.main import app
from src.analytical_modules import analyze_tga_bytes
from src.tga_reference import TGA_REFERENCE_TABLE, match_thermal_hints
from src.xrd_reference import load_xrd_phases, match_xrd_phases


@pytest.fixture(autouse=True)
def _no_live_gemini_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def _synth_tga_csv(events: list[tuple[float, float, float]], residue_pct: float = 56.0) -> bytes:
    """Create a synthetic TGA temperature (°C) vs remaining mass (%) CSV."""
    temps = np.linspace(30.0, 900.0, 436)
    mass = np.full_like(temps, 100.0)
    total_drop = max(0.0, 100.0 - residue_pct)
    weight_sum = sum(w for _, _, w in events) or 1.0
    for center, width, weight in events:
        frac = 1.0 / (1.0 + np.exp(-(temps - center) / max(width, 2.0)))
        mass -= (total_drop * (weight / weight_sum)) * frac
    lines = ["Temperature_C,Mass_pct"]
    lines.extend(f"{t:.2f},{m:.4f}" for t, m in zip(temps, mass))
    return "\n".join(lines).encode("utf-8")


def _synth_dsc_csv(peaks: list[tuple[float, float, float]]) -> bytes:
    """Create a synthetic DSC temperature (°C) vs heat flow CSV (negative = endotherm)."""
    temps = np.linspace(25.0, 300.0, 551)
    hf = 0.02 * (temps - 25.0)
    for center, amp, sigma in peaks:
        hf += amp * np.exp(-0.5 * ((temps - center) / sigma) ** 2)
    lines = ["Temperature_C,HeatFlow_mW"]
    lines.extend(f"{t:.2f},{y:.5f}" for t, y in zip(temps, hf))
    return "\n".join(lines).encode("utf-8")


def test_xrd_expanded_library_size_speed_and_accuracy() -> None:
    root = Path(__file__).resolve().parents[1]
    json_path = root / "models" / "xrd_peaks_ref.json"
    assert json_path.exists()
    assert json_path.stat().st_size < 3 * 1024 * 1024

    phases = load_xrd_phases(root / "models")
    assert 1400 <= len(phases) <= 1600

    patterns = {
        "ZnO": ([(2.814, 57), (2.603, 44), (2.476, 100), (1.911, 23), (1.625, 32)], "zno_wurtzite", "Oksit"),
        "Anatase": ([(3.520, 100), (2.378, 20), (1.892, 35), (1.700, 20)], "tio2_anatase", "Oksit"),
        "Quartz": ([(4.257, 22), (3.342, 100), (2.457, 8), (1.818, 14)], "sio2_quartz", "Silikat"),
        "Calcite": ([(3.855, 12), (3.035, 100), (2.495, 14), (2.285, 18)], "caco3_calcite", "Karbonat"),
        "Dolomite": ([(2.886, 100), (2.192, 30), (1.786, 30), (2.670, 10)], "camgco3_dolomite", "Karbonat"),
    }

    # Warm LRU cache before timing
    _ = match_xrd_phases(
        [{"d_spacing_a": d, "relative_intensity_pct": i} for d, i in patterns["ZnO"][0]],
        1.5406,
        (10.0, 80.0),
    )

    t0 = time.perf_counter()
    for pks, expected_id, expected_cat in patterns.values():
        obs = [{"d_spacing_a": d, "relative_intensity_pct": i} for d, i in pks]
        hits = match_xrd_phases(obs, 1.5406, (10.0, 80.0), d_tol=0.04, top_k=3)
        assert hits, f"Expected hits for {expected_id}"
        assert hits[0]["phase_id"] == expected_id
        assert hits[0]["category"] == expected_cat
        assert hits[0]["ref_major_peaks"] >= 1
    avg_ms = (time.perf_counter() - t0) * 1000.0 / len(patterns)
    assert avg_ms < 80.0


def test_tga_reference_table_and_hints_matching() -> None:
    src_path = Path(__file__).resolve().parents[1] / "src" / "tga_reference.py"
    assert src_path.stat().st_size < 100 * 1024
    assert 100 <= len(TGA_REFERENCE_TABLE) <= 150

    # Classic CaCO3 decarbonation around 750 C leaving ~56% CaO residue
    caco3_csv = _synth_tga_csv([(750.0, 14.0, 44.0)], residue_pct=56.0)
    res_tga = analyze_tga_bytes(caco3_csv, "calcite_tga.csv", mode="tga")
    hints = res_tga["thermal_hints"]
    assert "doğrulanmalıdır" in hints["disclaimer"].lower()
    top_codes = [c["code"] for c in hints["candidate_materials"]]
    assert "CACO3" in top_codes

    # DSC paracetamol melting endotherm near 170 C
    dsc_csv = _synth_dsc_csv([(170.0, -4.5, 4.0)])
    res_dsc = analyze_tga_bytes(dsc_csv, "paracetamol_dsc.csv", mode="dsc")
    dsc_codes = [c["code"] for c in res_dsc["thermal_hints"]["candidate_materials"]]
    assert "PARACETAMOL" in dsc_codes

    # Direct hint helper sanity check
    empty_hints = match_thermal_hints(mode="tga", steps=[], residue_pct=96.5)
    assert any(c["code"] == "THERMALLY_STABLE_OXIDE" for c in empty_hints["candidate_materials"])


def test_health_and_tga_api_include_v55_fields() -> None:
    client = TestClient(app)
    r_health = client.get("/health")
    assert r_health.status_code == 200
    h_json = r_health.json()
    assert h_json["n_xrd_reference_phases"] >= 350

    tga_bytes = _synth_tga_csv([(135.0, 8.0, 15.0), (185.0, 8.0, 5.0)], residue_pct=79.5)
    r_tga = client.post(
        "/analyze/tga",
        files={"file": ("gypsum_sample.csv", tga_bytes, "text/csv")},
        data={"mode": "tga", "use_ai": "false"},
    )
    assert r_tga.status_code == 200
    payload = r_tga.json()
    assert "thermal_hints" in payload
    assert payload["thermal_hints"]["n_reference_materials"] >= 60
