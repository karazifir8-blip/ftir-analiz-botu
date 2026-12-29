"""End-to-end tests for multi-format spectrum parsing, OOD checks, and FastAPI endpoints."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from fastapi.testclient import TestClient

from api.main import app
from src.utils import get_project_root


client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolate_offline_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests run strictly offline with GEMINI_API_KEY cleared and fresh rate limiter."""
    import google.genai as genai_mod

    app.state.rate_limiter.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    def _forbid_live_gemini(*args: object, **kwargs: object) -> None:
        raise AssertionError("Testlerde canlı Gemini ağına çıkılamaz; genai.Client mocklanmalıdır.")

    monkeypatch.setattr(genai_mod, "Client", _forbid_live_gemini)


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["max_upload_mb"] == 5
    assert data["ai_rate_limit_per_min"] == 15
    assert data["n_reference_spectra"] == 4935
    assert data["n_inorganic_5class_spectra"] == 1310
    assert set(data["superclass_classes"]) == {
        "Inorganic",
        "Natural_Herbal_Paint",
        "Organic_Pharma",
        "Polymer_Plastic",
    }
    assert data["source_counts"]["OPEN_SPECY"] == 1202
    assert data["source_counts"]["INFRA-ART"] == 1052
    assert data["source_counts"]["SWGDRUG"] == 829
    assert data["source_counts"]["RRUFF"] == 711
    assert data["source_counts"]["NIST_IR"] == 397
    assert data["source_counts"]["MNHN"] == 352
    assert data["source_counts"]["FLOPP"] == 246
    assert data["source_counts"]["FASTEX_KCL"] == 127
    assert data["source_counts"]["QIB_FOOD"] == 19
    assert "FTIR_PLASTICS" not in data["source_counts"]
    assert data["own_ftir_excluded_from_training"] is True

    # Ensure model artifacts stay compact (< 45 MB each; xrd_peaks_ref < 2 MB) for Render Free & GitHub
    models_dir = get_project_root() / "models"
    for artifact in models_dir.iterdir():
        if artifact.is_file():
            assert artifact.stat().st_size < 45 * 1024 * 1024
    assert (models_dir / "xrd_peaks_ref.json").stat().st_size < 2 * 1024 * 1024


def test_analyze_real_cezno_and_son_urun_txt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    ftir_dir = get_project_root() / "data" / "raw" / "own_ftir"

    # 1. CeZnO (1).txt (comma decimal)
    cezno_bytes = (ftir_dir / "CeZnO (1).txt").read_bytes()
    resp1 = client.post(
        "/analyze",
        files={"file": ("CeZnO (1).txt", cezno_bytes, "text/plain")},
        data={"sample_note": "Ce katkılı ZnO", "use_ai": "true"},
    )
    assert resp1.status_code == 200
    d1 = resp1.json()
    assert d1["file_info"]["n_native_points"] == 3736
    assert d1["file_info"]["converted_to_absorbance"] is True
    assert d1["predictions"]["superclass"]["predicted"] == "Inorganic"
    assert d1["predictions"]["inorganic_5class"]["predicted"] == "Oxide_Hydroxide"
    assert d1["spectrum"]["wavenumbers_cm1"][0] > d1["spectrum"]["wavenumbers_cm1"][-1]
    assert d1["spectrum"]["wavenumbers_cm1"][-1] < 410.0
    assert any(395.0 <= p["wavenumber_cm1"] <= 410.0 for p in d1["peaks"])
    assert len(d1["top_matches"]) == 3
    labels_1 = [m["label"] for m in d1["top_matches"]]
    assert len(set(labels_1)) == 3
    assert d1["ai_interpretation"]["status"] == "missing_api_key"

    # 2. son ürün (1).txt (dot decimal)
    son_bytes = (ftir_dir / "son ürün (1).txt").read_bytes()
    resp2 = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"sample_note": "Ce-ZnO / Ag3PO4 nanokompozit", "use_ai": "false"},
    )
    assert resp2.status_code == 200
    d2 = resp2.json()
    assert d2["file_info"]["n_native_points"] == 3736
    assert d2["class_conflict"]["has_conflict"] is True
    assert d2["class_conflict"]["ml_class"] == "Silicate"
    assert d2["class_conflict"]["top_match_class"] == "Phosphate"
    assert "Pb₅(PO₄)₃Cl" in d2["top_matches"][0]["chemical_info"]
    peak_wns = [p["wavenumber_cm1"] for p in d2["peaks"]]
    assert any(930.0 <= w <= 950.0 for w in peak_wns)
    assert any(530.0 <= w <= 552.0 for w in peak_wns)
    assert d2["ai_interpretation"]["status"] == "disabled_by_user"


def test_analyze_in_memory_excel_xlsx_with_turkish_commas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    wn = np.linspace(450.0, 3800.0, 500)
    # Synthetic carbonate-like transmittance spectrum (%T)
    abs_syn = (
        0.02
        + 0.65 * np.exp(-0.5 * ((wn - 1420.0) / 35.0) ** 2)
        + 0.35 * np.exp(-0.5 * ((wn - 875.0) / 14.0) ** 2)
    )
    t_pct = 100.0 * (10.0 ** (-abs_syn))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FTIR_Olcum"
    # Leading metadata / text rows & an extra text label column in Col A
    ws.append(["Cihaz Raporu", "Numune: Kalsit Test", None])
    ws.append(["Not", "Turkce virgul formatli %T verisi", None])
    ws.append(["Etiket", "Dalga Sayisi (cm-1)", "Gecirgenlik (%T)"])
    for i, (w_val, t_val) in enumerate(zip(wn, t_pct)):
        ws.append(
            [
                f"pt_{i}",
                f"{w_val:.2f}".replace(".", ","),
                f"{t_val:.4f}".replace(".", ","),
            ]
        )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    resp = client.post(
        "/analyze",
        files={
            "file": (
                "synthetic_carbonate.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"sample_note": "Excel test", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["file_info"]["format"] == "excel (.xlsx)"
    assert data["file_info"]["n_native_points"] == 500
    assert data["file_info"]["converted_to_absorbance"] is True
    peak_wns = [p["wavenumber_cm1"] for p in data["peaks"]]
    assert any(1400.0 <= w <= 1440.0 for w in peak_wns)
    assert len(data["top_matches"]) == 3


def test_analyze_in_memory_csv_and_ood_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    wn = np.linspace(452.0, 3800.0, 400)
    # Deliberately unusual high-frequency oscillating spectrum to trigger OOD (< 0.70)
    y_ood = 0.05 + 0.4 * np.abs(np.sin(wn / 37.0)) * np.exp(-((wn - 2200.0) / 900.0) ** 2)

    lines = ["wavenumber;absorbance"]
    for w_val, y_val in zip(wn, y_ood):
        lines.append(f"{w_val:.2f};{y_val:.5f}".replace(".", ","))
    csv_bytes = "\n".join(lines).encode("utf-8")

    resp = client.post(
        "/analyze",
        files={"file": ("ood_test.csv", csv_bytes, "text/csv")},
        data={"sample_note": "Bilinmeyen sentetik spektrum", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["file_info"]["format"] == "text (.csv)"
    assert data["ood"]["is_ood"] is True
    assert data["ood"]["max_cosine_similarity"] < 0.70
    assert "düşük benzerlik" in data["ood"]["warning"]


def test_analyze_jcamp_dx_and_perkinelmer_asc() -> None:
    ia_base = (
        get_project_root()
        / "data"
        / "raw"
        / "open"
        / "INFRA-ART_FTIR_Reference_Materials"
        / "INFRA-ART_FTIR_Reference_Materials"
        / "spectra"
    )
    dx_bytes = (ia_base / "raw" / "BLK1005.dx").read_bytes()
    resp_dx = client.post(
        "/analyze",
        files={"file": ("BLK1005.dx", dx_bytes, "application/octet-stream")},
        data={"use_ai": "false"},
    )
    assert resp_dx.status_code == 200
    assert resp_dx.json()["file_info"]["format"] == "jcamp-dx (.dx)"

    asc_bytes = (ia_base / "baseline_corrected" / "BLK1005_1.ASC").read_bytes()
    resp_asc = client.post(
        "/analyze",
        files={"file": ("BLK1005_1.ASC", asc_bytes, "text/plain")},
        data={"use_ai": "false"},
    )
    assert resp_asc.status_code == 200
    assert resp_asc.json()["file_info"]["n_native_points"] == 3621


def test_reject_unsupported_binary_and_uv_vis_with_http_400() -> None:
    jws_bytes = (get_project_root() / "data" / "raw" / "own" / "KÖ.jws").read_bytes()
    resp_jws = client.post(
        "/analyze",
        files={"file": ("KÖ.jws", jws_bytes, "application/octet-stream")},
    )
    assert resp_jws.status_code == 400
    assert "ikili cihaz formatı" in resp_jws.json()["detail"]

    resp_spa = client.post(
        "/analyze",
        files={"file": ("sample.spa", b"\x00\x01\x02BINARY_SPA", "application/octet-stream")},
    )
    assert resp_spa.status_code == 400
    assert "ikili cihaz formatı" in resp_spa.json()["detail"]

    uv_bytes = (get_project_root() / "data" / "raw" / "own" / "5 dk UV.txt").read_bytes()
    resp_uv = client.post(
        "/analyze",
        files={"file": ("5 dk UV.txt", uv_bytes, "text/plain")},
    )
    assert resp_uv.status_code == 400
    assert "UV-Vis" in resp_uv.json()["detail"]


def test_gemini_payload_sends_peaks_only_not_raw_arrays(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Gemini receives extracted peaks & matches only, never full spectral arrays."""
    captured: dict[str, str] = {}

    class _FakeResp:
        text = "### Pik Atamaları\n- **940 cm⁻¹**: PO4 gerilme bandı (doğrulanmalı)"

    class _FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> _FakeResp:
            captured["model"] = model
            captured["contents"] = contents
            return _FakeResp()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    son_bytes = (get_project_root() / "data" / "raw" / "own_ftir" / "son ürün (1).txt").read_bytes()
    resp = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"sample_note": "Ce-ZnO/Ag3PO4", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ai_interpretation"]["status"] == "ok"
    assert "940" in data["ai_interpretation"]["text"]
    assert "peaks_cm1" in captured["contents"]
    assert "raw_absorbance" not in captured["contents"]
    assert "wavenumbers_cm1" not in captured["contents"]


def test_format_chemical_formula_helper() -> None:
    from src.inference import format_chemical_formula

    assert format_chemical_formula("Pb_5_(PO_4_)_3_Cl") == "Pb₅(PO₄)₃Cl"
    assert format_chemical_formula("CaCO3") == "CaCO₃"
    assert format_chemical_formula("PY151") == "PY151"


def test_analyze_audience_mode_and_holistic_prompt_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _FakeResp:
        text = "### 1. Genel Değerlendirme (Bu Spektrum Ne Söylüyor?)\nÖrnek yorum."

    class _FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> _FakeResp:
            captured["model"] = model
            captured["contents"] = contents
            captured["system_instruction"] = getattr(config, "system_instruction", "")
            return _FakeResp()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    son_bytes = (get_project_root() / "data" / "raw" / "own_ftir" / "son ürün (1).txt").read_bytes()

    # Invalid audience_mode rejected with HTTP 400
    bad_resp = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"audience_mode": "invalid_role", "use_ai": "false"},
    )
    assert bad_resp.status_code == 400

    # Valid pharmacy mode forwarded cleanly with 5-section holistic system instruction
    resp = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"sample_note": "Formülasyon testi", "audience_mode": "pharmacy", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["audience_mode"] == "pharmacy"
    sys_inst = str(captured["system_instruction"])
    for expected_heading in (
        "1. Genel Değerlendirme",
        "2. Hedefle Uyum",
        "3. Öne Çıkan Pikler",
        "4. Deney Raporu / Tez İçin Hazır Özet",
        "5. Sıradaki Adım Önerisi",
    ):
        assert expected_heading in sys_inst
    assert '"audience_mode": "pharmacy"' in str(captured["contents"])
    assert '"class_conflict"' in str(captured["contents"])


def test_compare_three_real_catalyst_spectra_and_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    ftir_dir = get_project_root() / "data" / "raw" / "own_ftir"
    files_payload = [
        ("files", ("CeZnO (1).txt", (ftir_dir / "CeZnO (1).txt").read_bytes(), "text/plain")),
        ("files", ("Gümüş (2).txt", (ftir_dir / "Gümüş (2).txt").read_bytes(), "text/plain")),
        ("files", ("son ürün (1).txt", (ftir_dir / "son ürün (1).txt").read_bytes(), "text/plain")),
    ]

    # Without API key -> graceful fallback with full comparison math
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/compare",
        files=files_payload,
        data={
            "sample_note": "Ce-ZnO + Ag3PO4 kompozit sentezi",
            "audience_mode": "academic",
            "use_ai": "true",
        },
    )
    assert resp.status_code == 200
    comp = resp.json()
    assert comp["audience_mode"] == "academic"
    assert comp["target_sample"] == "son ürün (1).txt"
    assert len(comp["spectra"]) == 3
    sim = comp["cosine_similarity_matrix"]
    assert len(sim) == 3 and len(sim[0]) == 3
    assert sim[0][0] == pytest.approx(1.0, abs=1e-4)
    # son ürün should strongly match Gümüş (Ag3PO4)
    assert sim[1][2] > 0.70
    assert "matched_shifts" in comp["peak_comparison_summary"]
    assert "disappeared_peaks" in comp["peak_comparison_summary"]
    assert "new_peaks" in comp["peak_comparison_summary"]
    assert comp["ai_interpretation"]["status"] == "missing_api_key"

    # With mocked Gemini -> ensure compact shifts/matrix sent, never raw spectral arrays
    captured: dict[str, str] = {}

    class _FakeResp:
        text = "### 1. Karşılaştırma Genel Sonucu (Kompozit / Karışım / Geçimlilik)\nUyumlu."

    class _FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> _FakeResp:
            captured["contents"] = contents
            return _FakeResp()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    resp_ai = client.post(
        "/compare",
        files=files_payload,
        data={"sample_note": "Kompozit testi", "audience_mode": "student", "use_ai": "true"},
    )
    assert resp_ai.status_code == 200
    assert resp_ai.json()["ai_interpretation"]["status"] == "ok"
    assert "peak_comparison_summary" in captured["contents"]
    assert "cosine_similarity_matrix" in captured["contents"]
    assert '"raw_absorbance":' not in captured["contents"]
    assert '"als_corrected":' not in captured["contents"]
    assert '"als_l2":' not in captured["contents"]
    assert '"wavenumbers_cm1":' not in captured["contents"]


def test_compare_two_in_memory_files_and_validation_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    wn = np.linspace(500.0, 3600.0, 400)
    abs_a = 0.02 + 0.70 * np.exp(-0.5 * ((wn - 1600.0) / 22.0) ** 2)
    abs_b = 0.02 + 0.72 * np.exp(-0.5 * ((wn - 1620.0) / 22.0) ** 2) + 0.35 * np.exp(
        -0.5 * ((wn - 1050.0) / 18.0) ** 2
    )

    csv_a = ("\n".join(["wn,abs", *[f"{w:.2f},{y:.5f}" for w, y in zip(wn, abs_a)]])).encode("utf-8")
    csv_b = ("\n".join(["wn,abs", *[f"{w:.2f},{y:.5f}" for w, y in zip(wn, abs_b)]])).encode("utf-8")

    resp = client.post(
        "/compare",
        files=[
            ("files", ("ref_a.csv", csv_a, "text/csv")),
            ("files", ("mix_b.csv", csv_b, "text/csv")),
        ],
        data={"use_ai": "false"},
    )
    assert resp.status_code == 200
    comp = resp.json()
    shifts = comp["peak_comparison_summary"]["matched_shifts"]
    assert any(abs(s["delta_cm1"] - 20.0) < 6.0 for s in shifts)
    new_pks = comp["peak_comparison_summary"]["new_peaks"]
    assert any(1035.0 <= p["wavenumber_cm1"] <= 1065.0 for p in new_pks)

    # Validation: 1 file -> 400
    one_resp = client.post(
        "/compare",
        files=[("files", ("ref_a.csv", csv_a, "text/csv"))],
    )
    assert one_resp.status_code == 400

    # Validation: 4 files -> 200 (v5.6 supports 2–50), 51 files -> 400
    four_resp = client.post(
        "/compare",
        files=[("files", (f"f{i}.csv", csv_a, "text/csv")) for i in range(4)],
        data={"use_ai": "false"},
    )
    assert four_resp.status_code == 200

    over_fifty_resp = client.post(
        "/compare",
        files=[("files", (f"f{i}.csv", csv_a, "text/csv")) for i in range(51)],
        data={"use_ai": "false"},
    )
    assert over_fifty_resp.status_code == 400

    # Validation: binary .jws rejected inside /compare -> 400
    jws_resp = client.post(
        "/compare",
        files=[
            ("files", ("ref_a.csv", csv_a, "text/csv")),
            ("files", ("bad.jws", b"\x00\x01\x02JWS", "application/octet-stream")),
        ],
    )
    assert jws_resp.status_code == 400


def test_chat_endpoint_missing_key_and_grounded_context(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_ctx = {
        "mode": "single",
        "file_info": {"filename": "son ürün (1).txt"},
        "peaks": [{"wavenumber_cm1": 941.1, "relative_strength_pct": 100.0}],
        "raw_absorbance": [0.1, 0.2, 0.3],  # must be stripped before Gemini
    }

    # 1. Missing API key -> graceful 200 status="missing_api_key"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp_no_key = client.post(
        "/chat",
        json={
            "analysis_context": sample_ctx,
            "audience_mode": "student",
            "history": [],
            "message": "Bu sonucu raporuma nasıl yazarım?",
        },
    )
    assert resp_no_key.status_code == 200
    assert resp_no_key.json()["status"] == "missing_api_key"

    # 2. Blank message rejected
    resp_blank = client.post(
        "/chat",
        json={
            "analysis_context": sample_ctx,
            "audience_mode": "student",
            "history": [],
            "message": "   ",
        },
    )
    assert resp_blank.status_code == 400

    # 3. Mocked Gemini receives grounded context + history, WITHOUT raw_absorbance
    captured: dict[str, str] = {}

    class _FakeResp:
        text = "Tartışma bölümüne şu şekilde yazabilirsiniz: 941.1 cm⁻¹ bandı PO₄³⁻ grubuna işaret etmektedir (doğrulanmalı)."

    class _FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> _FakeResp:
            captured["contents"] = contents
            return _FakeResp()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    resp_ok = client.post(
        "/chat",
        json={
            "analysis_context": sample_ctx,
            "audience_mode": "pharmacy",
            "history": [
                {"role": "user", "content": "İlk soru"},
                {"role": "assistant", "content": "İlk yanıt"},
            ],
            "message": "Tartışma paragrafı yazar mısın?",
        },
    )
    assert resp_ok.status_code == 200
    body = resp_ok.json()
    assert body["status"] == "ok"
    assert body["audience_mode"] == "pharmacy"
    assert "941.1" in body["reply"]
    assert "raw_absorbance" not in captured["contents"]
    assert "941.1" in captured["contents"]
    assert "İlk soru" in captured["contents"]


def _build_realistic_transmittance_curve(n_pts: int = 400) -> tuple[np.ndarray, np.ndarray]:
    wn = np.linspace(399.264912, 4000.364384, n_pts)
    abs_curve = (
        -0.005  # baseline slightly >100%T (~101.16%T)
        + 0.72 * np.exp(-0.5 * ((wn - 1737.863216) / 20.0) ** 2)
        + 0.50 * np.exp(-0.5 * ((wn - 1058.919984) / 24.0) ** 2)
    )
    t_pct = 100.0 * (10.0 ** (-abs_curve))
    return wn, t_pct


def test_analyze_turkish_excel_10e6_distortion_and_pct_gt_100(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repair Turkish Excel ×10^6 integer inflation (e.g. 399264912, 98723174, 101158247) cleanly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    wn, t_pct = _build_realistic_transmittance_curve(400)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sayfa1"
    ws.append(["##YUNITS=%T", None])
    for i, (w_val, t_val) in enumerate(zip(wn, t_pct)):
        if i == 25:
            # Mixed row: string float preserved alongside ×10^6 integer rows
            ws.append([int(round(w_val * 1_000_000)), f"{t_val:.2f}"])
        else:
            ws.append([int(round(w_val * 1_000_000)), int(round(t_val * 1_000_000))])

    # Add trailing empty-formatted row to ensure bounded reader stops immediately
    ws.cell(row=5000, column=1, value=None)

    buf = io.BytesIO()
    wb.save(buf)

    resp = client.post(
        "/analyze",
        files={
            "file": (
                "aleyna_sayfa1_distorted.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"sample_note": "Türkçe Excel ×10^6 testi", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    info = data["file_info"]
    assert info["sheet_name"] == "Sayfa1"
    assert info["converted_to_absorbance"] is True
    assert info["native_range_cm1"][0] == pytest.approx(399.26, abs=0.5)
    assert info["native_range_cm1"][1] == pytest.approx(4000.36, abs=0.5)
    assert info["repair_note"] is not None
    assert "×10⁶" in info["repair_note"]
    peak_wns = [p["wavenumber_cm1"] for p in data["peaks"]]
    assert any(1715.0 <= w <= 1760.0 for w in peak_wns)
    assert all(np.isfinite(data["spectrum"]["als_corrected"]))


def test_analyze_excel_single_column_space_delimited_and_multisheet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Support single-column space-delimited floats and select the cleanest worksheet across tabs."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    wn, t_pct = _build_realistic_transmittance_curve(350)

    # Case A: Single-column worksheet only
    wb_single = openpyxl.Workbook()
    ws_single = wb_single.active
    ws_single.title = "Sayfa2"
    ws_single.append(["##YUNITS=%T"])
    for w_val, t_val in zip(wn, t_pct):
        ws_single.append([f"{w_val:.6f} {t_val:.6f} "])

    buf_single = io.BytesIO()
    wb_single.save(buf_single)

    resp_a = client.post(
        "/analyze",
        files={
            "file": (
                "single_col_space.xlsx",
                buf_single.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"use_ai": "false"},
    )
    assert resp_a.status_code == 200
    d_a = resp_a.json()
    assert d_a["file_info"]["sheet_name"] == "Sayfa2"
    assert d_a["file_info"]["repair_note"] is None
    assert any(1040.0 <= p["wavenumber_cm1"] <= 1080.0 for p in d_a["peaks"])

    # Case B: Workbook with distorted Sayfa1 + clean single-column Sayfa2 -> prefers clean Sayfa2
    wb_multi = openpyxl.Workbook()
    ws1 = wb_multi.active
    ws1.title = "Sayfa1"
    ws1.append(["##YUNITS=%T", None])
    for w_val, t_val in zip(wn, t_pct):
        ws1.append([int(round(w_val * 1_000_000)), int(round(t_val * 1_000_000))])

    ws2 = wb_multi.create_sheet("Sayfa2")
    ws2.append(["##YUNITS=%T"])
    for w_val, t_val in zip(wn, t_pct):
        ws2.append([f"{w_val:.6f} {t_val:.6f} "])

    buf_multi = io.BytesIO()
    wb_multi.save(buf_multi)

    resp_b = client.post(
        "/analyze",
        files={
            "file": (
                "multisheet_student.xlsx",
                buf_multi.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"use_ai": "false"},
    )
    assert resp_b.status_code == 200
    d_b = resp_b.json()
    assert d_b["file_info"]["sheet_name"] == "Sayfa2"
    assert d_b["file_info"]["repair_note"] is None


def test_invalid_wavenumber_range_http_400_and_gemini_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject out-of-range X immediately with HTTP 400 and handle slow Gemini timeout cleanly."""
    # 1. Invalid X range (e.g. index 1..50 instead of 100..15000 cm^-1) -> immediate HTTP 400
    wn_bad = np.linspace(1.0, 50.0, 50)
    y_bad = np.ones_like(wn_bad) * 0.2
    csv_bad = ("\n".join(["x,y", *[f"{w:.2f},{y:.3f}" for w, y in zip(wn_bad, y_bad)]])).encode("utf-8")
    resp_bad = client.post(
        "/analyze",
        files={"file": ("bad_axis.csv", csv_bad, "text/csv")},
        data={"use_ai": "false"},
    )
    assert resp_bad.status_code == 400
    assert "100–15000" in resp_bad.json()["detail"]

    # 2. Gemini timeout returns ML + peaks immediately with status="timeout"
    import time
    import api.main as api_main
    import google.genai as genai_mod

    class _SlowModels:
        def generate_content(self, model: str, contents: str, config: object) -> object:
            time.sleep(0.5)
            return type("R", (), {"text": "late"})()

    class _SlowClient:
        def __init__(self, api_key: str) -> None:
            self.models = _SlowModels()

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(api_main, "GEMINI_TIMEOUT_SECONDS", 0.1)
    monkeypatch.setattr(genai_mod, "Client", _SlowClient)

    son_bytes = (get_project_root() / "data" / "raw" / "own_ftir" / "son ürün (1).txt").read_bytes()
    resp_timeout = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"sample_note": "Timeout test", "use_ai": "true"},
    )
    assert resp_timeout.status_code == 200
    body = resp_timeout.json()
    assert body["predictions"]["superclass"]["predicted"] == "Inorganic"
    assert len(body["peaks"]) > 0
    assert body["ai_interpretation"]["status"] == "timeout"
    assert "zaman aşımı" in body["ai_interpretation"]["note"].lower()


def test_gemini_error_transparency_and_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify default model is gemini-3.5-flash-lite and HTTP error details surface safely."""
    import api.main as api_main
    import google.genai as genai_mod

    assert api_main.DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"

    class _FakeClientError(Exception):
        def __init__(self) -> None:
            self.code = 404
            self.status = "NOT_FOUND"
            self.message = "Requested model unavailable AQ.Ab8RN6SecretShouldBeRedacted999"
            super().__init__(self.message)

    class _ErrModels:
        def generate_content(self, model: str, contents: str, config: object) -> object:
            raise _FakeClientError()

    class _ErrClient:
        def __init__(self, api_key: str) -> None:
            self.models = _ErrModels()

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(genai_mod, "Client", _ErrClient)

    son_bytes = (get_project_root() / "data" / "raw" / "own_ftir" / "son ürün (1).txt").read_bytes()
    resp_a = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"use_ai": "true"},
    )
    assert resp_a.status_code == 200
    ai_info = resp_a.json()["ai_interpretation"]
    assert ai_info["status"] == "api_error"
    assert ai_info["model"] == "gemini-3.5-flash-lite"
    assert "HTTP 404 NOT_FOUND" in ai_info["note"]
    assert "SecretShouldBeRedacted" not in ai_info["note"]
    assert "[REDACTED]" in ai_info["note"]

    resp_c = client.post(
        "/chat",
        json={
            "analysis_context": {"mode": "single", "peaks": [{"wavenumber_cm1": 941.1}]},
            "audience_mode": "student",
            "history": [],
            "message": "Neden hata verdi?",
        },
    )
    assert resp_c.status_code == 200
    c_body = resp_c.json()
    assert c_body["status"] == "api_error"
    assert "HTTP 404 NOT_FOUND" in c_body["note"]
    assert "SecretShouldBeRedacted" not in c_body["note"]


def test_expanded_library_organic_broad_oh_ir_region_and_transmittance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify organic classification, 3100-3650 broad O-H scan, IR region hints, %T view, and clean AI rules."""
    captured: dict[str, str] = {}

    class _FakeResp:
        text = "### 1. Genel Değerlendirme (Bu Spektrum Ne Söylüyor?)\nOrganik ester/amid bileşiği (doğrulanmalı)."

    class _FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> _FakeResp:
            captured["contents"] = contents
            captured["system_instruction"] = str(getattr(config, "system_instruction", ""))
            return _FakeResp()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai_mod

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(genai_mod, "Client", _FakeClient)

    wn = np.linspace(450.0, 3900.0, 1200)
    # Synthetic organic ester/amide spectrum with a gentle broad 3430 O-H dome, sharp C=O, and 1140/1060 fingerprint
    abs_org = (
        0.02
        + 0.24 * np.exp(-0.5 * ((wn - 3430.0) / 135.0) ** 2)
        + 0.36 * np.exp(-0.5 * ((wn - 2930.0) / 26.0) ** 2)
        + 0.80 * np.exp(-0.5 * ((wn - 1720.0) / 15.0) ** 2)
        + 0.42 * np.exp(-0.5 * ((wn - 1595.0) / 16.0) ** 2)
        + 0.58 * np.exp(-0.5 * ((wn - 1140.0) / 16.0) ** 2)
        + 0.52 * np.exp(-0.5 * ((wn - 1060.0) / 16.0) ** 2)
    )
    csv_bytes = ("\n".join(["wn,abs", *[f"{w:.2f},{y:.5f}" for w, y in zip(wn, abs_org)]])).encode("utf-8")

    resp = client.post(
        "/analyze",
        files={"file": ("friend_organic_sample.csv", csv_bytes, "text/csv")},
        data={"sample_note": "Arkadaşımın organik sentez numunesi", "use_ai": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()

    # 1. Predicted superclass is non-Inorganic
    super_pred = data["predictions"]["superclass"]["predicted"]
    assert super_pred in {"Organic_Pharma", "Polymer_Plastic", "Natural_Herbal_Paint"}
    assert super_pred in data["predictions"]["inorganic_5class"]["note"]

    # 2. Broad O-H/N-H band (3100-3650 cm^-1) detected & forwarded
    assert len(data["broad_bands"]) >= 1
    assert any(3300.0 <= b["wavenumber_cm1"] <= 3550.0 for b in data["broad_bands"])
    peak_wns = [p["wavenumber_cm1"] for p in data["peaks"]]
    assert any(3300.0 <= w <= 3550.0 for w in peak_wns)
    assert any(1125.0 <= w <= 1155.0 for w in peak_wns)
    assert any(1045.0 <= w <= 1075.0 for w in peak_wns)

    # 3. Rule-based IR region populated on every peak & downward %T curve present
    for p in data["peaks"]:
        assert p.get("ir_region")
        assert "intensity_transmittance_pct" in p
    trans_curve = data["spectrum"]["raw_transmittance_pct"]
    assert len(trans_curve) == len(data["spectrum"]["wavenumbers_cm1"])
    assert min(trans_curve) < 50.0 and max(trans_curve) <= 105.0

    # 4. Clean Gemini formatting rules, %0.70 fix & broad bands included without raw arrays
    assert "broad_bands_3100_3650_cm1" in captured["contents"]
    assert "raw_transmittance_pct" not in captured["contents"]
    assert "LaTeX kodu" in captured["system_instruction"]
    assert "%0.70" in captured["system_instruction"]
    assert "diagnostics" in data
    assert data["diagnostics"]["has_moisture_oh"] is True
    assert data["diagnostics"]["main_peak_cm1"] is not None


def test_upload_5mb_limit_and_ip_rate_limit() -> None:
    """Enforce 5 MB file upload cap (HTTP 413) and 15/min IP rate limit on AI calls (HTTP 429)."""
    oversized = b"x" * (5 * 1024 * 1024 + 64)
    resp_big_analyze = client.post(
        "/analyze",
        files={"file": ("too_big.csv", oversized, "text/csv")},
        data={"use_ai": "false"},
    )
    assert resp_big_analyze.status_code == 413
    assert "5 MB" in resp_big_analyze.json()["detail"]

    resp_big_compare = client.post(
        "/compare",
        files=[
            ("files", ("a.csv", b"400,0.1\n500,0.2\n", "text/csv")),
            ("files", ("b_big.csv", oversized, "text/csv")),
        ],
        data={"use_ai": "false"},
    )
    assert resp_big_compare.status_code == 413
    assert "5 MB" in resp_big_compare.json()["detail"]

    # Rate limit: 15 AI calls allowed per minute per IP; 16th returns HTTP 429
    headers_ip1 = {"X-Forwarded-For": "198.51.100.10"}
    chat_payload = {
        "analysis_context": {"mode": "single", "peaks": [{"wavenumber_cm1": 941.1}]},
        "audience_mode": "student",
        "history": [],
        "message": "Kısa soru",
    }
    for _ in range(15):
        r = client.post("/chat", json=chat_payload, headers=headers_ip1)
        assert r.status_code == 200

    r_16 = client.post("/chat", json=chat_payload, headers=headers_ip1)
    assert r_16.status_code == 429
    assert "15" in r_16.json()["detail"]

    # Different IP remains unaffected
    r_ip2 = client.post("/chat", json=chat_payload, headers={"X-Forwarded-For": "203.0.113.77"})
    assert r_ip2.status_code == 200

    # Pure ML + peaks analysis (use_ai=false) still works even when AI quota reached
    son_bytes = (get_project_root() / "data" / "raw" / "own_ftir" / "son ürün (1).txt").read_bytes()
    r_no_ai = client.post(
        "/analyze",
        files={"file": ("son ürün (1).txt", son_bytes, "text/plain")},
        data={"use_ai": "false"},
        headers=headers_ip1,
    )
    assert r_no_ai.status_code == 200






