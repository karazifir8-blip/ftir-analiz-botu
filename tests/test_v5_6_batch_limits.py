"""Tests for v5.6 upgrades: 50-file / 30 MB batch limits, natural sorting at 25+ scale, and CORS 500 safety."""

from __future__ import annotations

import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from google import genai as google_genai

from api.main import create_app


client = TestClient(create_app())


@pytest.fixture(autouse=True)
def _isolate_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    app_state = getattr(client.app, "state", None)
    if app_state is not None and hasattr(app_state, "rate_limiter"):
        app_state.rate_limiter.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    def _forbid_net(*args: object, **kwargs: object) -> None:
        raise AssertionError("Tests must not call live Gemini API!")

    monkeypatch.setattr(google_genai, "Client", _forbid_net)


def _synth_uvvis_csv(peak_nm: float = 584.0, peak_a: float = 1.0, n_pts: int = 121) -> bytes:
    wl = np.linspace(300.0, 800.0, n_pts)
    abs_y = 0.03 + peak_a * np.exp(-0.5 * ((wl - peak_nm) / 28.0) ** 2)
    return "\n".join(["Wavelength_nm,Absorbance"] + [f"{w:.1f},{a:.5f}" for w, a in zip(wl, abs_y)]).encode("utf-8")


def _synth_ftir_csv(shift: float = 0.0, pad_comment_bytes: int = 0) -> bytes:
    wn = np.linspace(450.0, 3900.0, 440)
    abs_y = (
        0.04
        + 0.35 * np.exp(-0.5 * ((wn - 3400.0) / 110.0) ** 2)
        + 0.50 * np.exp(-0.5 * ((wn - (2920.0 + shift)) / 20.0) ** 2)
        + 0.72 * np.exp(-0.5 * ((wn - (1735.0 + shift)) / 18.0) ** 2)
        + 0.42 * np.exp(-0.5 * ((wn - 1150.0) / 22.0) ** 2)
    )
    rows = []
    if pad_comment_bytes > 0:
        pad_line = "# " + ("A" * 198)
        n_lines = pad_comment_bytes // (len(pad_line) + 1)
        rows.extend([pad_line] * n_lines)
    rows.append("Wavenumber,Absorbance")
    rows.extend(f"{w:.1f},{y:.5f}" for w, y in zip(wn, abs_y))
    return "\n".join(rows).encode("utf-8")


def test_health_exposes_50_file_and_30mb_limits() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["max_upload_mb"] == 5
    assert data["max_batch_files"] == 50
    assert data["max_batch_total_mb"] == 30


def test_uvvis_batch_supports_26_files_and_rejects_51() -> None:
    # 26 series uploaded out of order: KÖ, KS, and 24 time points (5..120 dk)
    series_defs: list[tuple[str, float]] = [("KÖ.csv", 0.03), ("KS.csv", 1.20)]
    for t in range(5, 125, 5):
        series_defs.append((f"{t} dk.csv", 1.20 * math.exp(-0.02 * t)))
    assert len(series_defs) == 26

    shuffled = list(reversed(series_defs))
    files_payload = [("files", (fn, _synth_uvvis_csv(peak_a=amp), "text/csv")) for fn, amp in shuffled]

    resp = client.post(
        "/analyze/uvvis/batch",
        files=files_payload,
        data={"kinetics_mode": "degradation", "target_wavelength_nm": "584", "use_ai": "false"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_series"] == 26
    assert [s["filename"] for s in body["series"]][:5] == ["KÖ.csv", "KS.csv", "5 dk.csv", "10 dk.csv", "15 dk.csv"]
    assert body["series"][-1]["filename"] == "120 dk.csv"
    assert len(body["series"][0]["spectrum"]["wavelengths_nm"]) <= 1400

    # 51 files exceeds max 50 ceiling -> HTTP 400
    over_50 = [("files", (f"sample_{i}.csv", _synth_uvvis_csv(n_pts=45), "text/csv")) for i in range(51)]
    r_over = client.post("/analyze/uvvis/batch", files=over_50, data={"use_ai": "false"})
    assert r_over.status_code == 400


def test_ftir_compare_and_batch_pca_support_over_20_files_and_reject_over_50() -> None:
    # 26 FTIR files to /compare (above old 15 ceiling)
    cmp_payload = [
        ("files", (f"cmp_{i:02d}.csv", _synth_ftir_csv(shift=(i % 5) * 1.5), "text/csv"))
        for i in range(26)
    ]
    r_cmp = client.post("/compare", files=cmp_payload, data={"use_ai": "false"})
    assert r_cmp.status_code == 200
    d_cmp = r_cmp.json()
    assert len(d_cmp["spectra"]) == 26
    assert len(d_cmp["cosine_similarity_matrix"]) == 26
    assert len(d_cmp["wavenumbers_cm1"]) <= 1500

    # 24 FTIR files to /analyze/ftir/batch-pca (above old 20 ceiling)
    pca_payload = [
        ("files", (f"pca_{i:02d}.csv", _synth_ftir_csv(shift=(i % 6) * 2.0), "text/csv"))
        for i in range(24)
    ]
    r_pca = client.post("/analyze/ftir/batch-pca", files=pca_payload, data={"use_ai": "false"})
    assert r_pca.status_code == 200
    d_pca = r_pca.json()
    assert d_pca["n_samples"] == 24
    assert len(d_pca["samples"]) == 24

    # 51 files -> HTTP 400 on both /compare and /analyze/ftir/batch-pca
    tiny = _synth_ftir_csv()
    over_50 = [("files", (f"s_{i}.csv", tiny, "text/csv")) for i in range(51)]
    assert client.post("/compare", files=over_50, data={"use_ai": "false"}).status_code == 400
    assert client.post("/analyze/ftir/batch-pca", files=over_50, data={"use_ai": "false"}).status_code == 400


def test_batch_total_30mb_cap_and_cors_on_unhandled_500(monkeypatch: pytest.MonkeyPatch) -> None:
    # 5 x ~4.6 MB = ~23 MB (> old 20 MB limit, <= new 30 MB limit) passes size check -> 200 OK
    big_ok_bytes = _synth_ftir_csv(pad_comment_bytes=4_550_000)
    assert len(big_ok_bytes) < 5 * 1024 * 1024
    ok_23mb = [("files", (f"ok_{i}.csv", big_ok_bytes, "text/csv")) for i in range(5)]
    r_ok = client.post("/compare", files=ok_23mb, data={"use_ai": "false"})
    assert r_ok.status_code == 200

    # 7 x ~4.6 MB = ~32.2 MB (> 30 MB limit, each < 5 MB) -> HTTP 413
    over_30mb = [("files", (f"big_{i}.csv", big_ok_bytes, "text/csv")) for i in range(7)]
    r_413 = client.post("/compare", files=over_30mb, data={"use_ai": "false"})
    assert r_413.status_code == 413
    assert "30 MB" in r_413.json()["detail"]

    # Unhandled internal error inside endpoint still returns CORS headers cleanly
    err_app = create_app()
    err_client = TestClient(err_app, raise_server_exceptions=False)

    def _boom(*args: object, **kwargs: object) -> dict[str, object]:
        raise RuntimeError("simulated unexpected crash")

    monkeypatch.setattr("api.main.analyze_uvvis_bytes", _boom)
    r_500 = err_client.post(
        "/analyze/uvvis",
        files={"file": ("uv.csv", _synth_uvvis_csv(), "text/csv")},
        data={"use_ai": "false"},
        headers={"Origin": "https://ftir-analiz-app.web.app"},
    )
    assert r_500.status_code == 500
    assert r_500.headers.get("access-control-allow-origin") == "https://ftir-analiz-app.web.app"
