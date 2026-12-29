"""Offline verification suite for v6.1 bilingual AI/i18n & universal demo samples."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from api.main import create_app


@pytest.fixture(autouse=True)
def _disable_live_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep all v6.1 tests 100% offline with zero live network/LLM traffic."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "web" / "samples"


def test_personal_samples_removed_and_size_budget() -> None:
    for old_name in ("CeZnO (1).txt", "Gümüş (2).txt", "son ürün (1).txt"):
        assert not (SAMPLES_DIR / old_name).exists(), f"Personal file still present: {old_name}"

    all_files = [p for p in SAMPLES_DIR.rglob("*") if p.is_file()]
    assert len(all_files) == 9  # 5 single demos + 4 kinetics files
    total_bytes = sum(p.stat().st_size for p in all_files)
    assert total_bytes < 120 * 1024, f"web/samples too large: {total_bytes} bytes"


def test_all_universal_demo_samples_end_to_end() -> None:
    client = TestClient(create_app())

    # 1. FTIR PET film
    r_ftir = client.post(
        "/analyze",
        files={"file": ("demo_ftir_pet_film.csv", (SAMPLES_DIR / "demo_ftir_pet_film.csv").read_bytes(), "text/csv")},
        data={"use_ai": "false", "lang": "en"},
    )
    assert r_ftir.status_code == 200
    d_ftir = r_ftir.json()
    assert d_ftir["lang"] == "en"
    assert d_ftir["predictions"]["superclass"]["predicted"] == "Polymer_Plastic"
    assert "PET" in d_ftir["top_matches"][0]["label"].upper()
    assert d_ftir["ai_interpretation"]["note"].startswith("AI interpretation was disabled")

    # 2. UV-Vis ZnO Tauc Plot (~3.2 eV)
    r_uv = client.post(
        "/analyze/uvvis",
        files={"file": ("demo_uvvis_zno_tauc.csv", (SAMPLES_DIR / "demo_uvvis_zno_tauc.csv").read_bytes(), "text/csv")},
        data={"transition_type": "direct", "use_ai": "false", "lang": "en"},
    )
    assert r_uv.status_code == 200
    eg = r_uv.json()["summary"]["eg_direct_ev"]
    assert eg is not None and 2.8 <= eg <= 3.6

    # 3. UV-Vis 4-point Kinetics Series
    kin_dir = SAMPLES_DIR / "demo_uvvis_kinetics"
    k_uploads = [
        ("files", (p.name, p.read_bytes(), "text/csv"))
        for p in sorted(kin_dir.glob("*.csv"))
    ]
    r_kin = client.post(
        "/analyze/uvvis/batch",
        files=k_uploads,
        data={"kinetics_mode": "degradation", "use_ai": "false", "lang": "en"},
    )
    assert r_kin.status_code == 200
    sm_k = r_kin.json()["summary"]
    assert sm_k["n_series"] == 4
    assert sm_k["kinetics_r2"] is not None and sm_k["kinetics_r2"] >= 0.95

    # 4. XRD Quartz (#1 α-SiO2 Quartz)
    r_xrd = client.post(
        "/analyze/xrd",
        files={"file": ("demo_xrd_quartz.xy", (SAMPLES_DIR / "demo_xrd_quartz.xy").read_bytes(), "text/plain")},
        data={"anode": "Cu", "use_ai": "false", "lang": "en"},
    )
    assert r_xrd.status_code == 200
    top_phase = r_xrd.json()["phase_matches"][0]["phase_name"]
    assert "quartz" in top_phase.lower()

    # 5. TGA 3-step Polymer/CaCO3 composite
    r_tga = client.post(
        "/analyze/tga",
        files={"file": ("demo_tga_polymer_caco3.csv", (SAMPLES_DIR / "demo_tga_polymer_caco3.csv").read_bytes(), "text/csv")},
        data={"mode": "tga", "use_ai": "false", "lang": "en"},
    )
    assert r_tga.status_code == 200
    assert r_tga.json()["summary"]["n_steps"] == 3

    # 6. HPLC 4-peak mixture
    r_hplc = client.post(
        "/analyze/chromatography",
        files={"file": ("demo_hplc_mixture.csv", (SAMPLES_DIR / "demo_hplc_mixture.csv").read_bytes(), "text/csv")},
        data={"use_ai": "false", "lang": "en"},
    )
    assert r_hplc.status_code == 200
    assert r_hplc.json()["summary"]["n_peaks"] == 4


def test_lang_en_and_tr_select_correct_gemini_system_prompts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "offline-mock-key")
    captured: list[dict[str, str]] = []

    def _fake_call_gemini(*, system_instruction: str, contents: str, use_ai: bool = True, max_output_tokens: int = 1400, lang: str = "tr"):
        captured.append({"system": system_instruction, "contents": contents, "lang": lang})
        return {"enabled": True, "status": "ok", "model": "mock", "text": "Mock reply", "note": None}

    client = TestClient(create_app())
    pet_bytes = (SAMPLES_DIR / "demo_ftir_pet_film.csv").read_bytes()
    q_bytes = (SAMPLES_DIR / "demo_xrd_quartz.xy").read_bytes()

    with patch.object(api_main, "_call_gemini", side_effect=_fake_call_gemini):
        # /analyze EN
        r1 = client.post("/analyze", files={"file": ("pet.csv", pet_bytes, "text/csv")}, data={"use_ai": "true", "lang": "en"})
        assert r1.status_code == 200
        # /analyze default TR
        r2 = client.post("/analyze", files={"file": ("pet.csv", pet_bytes, "text/csv")}, data={"use_ai": "true"})
        assert r2.status_code == 200
        # /analyze/xrd EN
        r3 = client.post("/analyze/xrd", files={"file": ("q.xy", q_bytes, "text/plain")}, data={"use_ai": "true", "lang": "en"})
        assert r3.status_code == 200
        # /chat EN
        r4 = client.post(
            "/chat",
            json={
                "analysis_type": "ftir",
                "audience_mode": "academic",
                "lang": "en",
                "analysis_context": {"peaks": [{"wavenumber_cm1": 1715.0}]},
                "message": "Summarize this spectrum.",
            },
        )
        assert r4.status_code == 200
        assert r4.json()["lang"] == "en"

    assert len(captured) == 4
    # EN prompts contain English headings and 'requires verification'
    assert captured[0]["lang"] == "en"
    assert "requires verification" in captured[0]["system"]
    assert "Overall Assessment" in captured[0]["system"]
    # Default TR prompt preserves Turkish
    assert captured[1]["lang"] == "tr"
    assert "doğrulanmalı" in captured[1]["system"]
    assert "Genel Değerlendirme" in captured[1]["system"]
    # XRD EN prompt
    assert captured[2]["lang"] == "en"
    assert "requires verification" in captured[2]["system"]
    # Chat EN prompt
    assert captured[3]["lang"] == "en"
    assert "exclusively in scientific English" in captured[3]["system"]
