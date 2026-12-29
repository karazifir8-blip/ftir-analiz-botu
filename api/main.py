"""FastAPI backend for multi-format FTIR analysis, comparison, OOD check, and Gemini AI."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from src.analytical_modules import (
    analyze_chromatography_batch_bytes,
    analyze_chromatography_bytes,
    analyze_tga_batch_bytes,
    analyze_tga_bytes,
    analyze_uvvis_batch_bytes,
    analyze_uvvis_bytes,
    analyze_xrd_batch_bytes,
    analyze_xrd_bytes,
)
from src.ftir_advanced import (
    analyze_ftir_batch_pca,
    compute_ftir_band_ratio,
    deconvolve_ftir_region,
    subtract_ftir_spectra,
)
from src.inference import (
    FTIRAnalyzer,
    SpectrumParseError,
    UnsupportedSpectrumFormatError,
    inspect_excel_sheets,
)
from src.xrd_reference import load_xrd_phases


MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_BATCH_TOTAL_BYTES = 30 * 1024 * 1024  # 30 MB multi-series cap
MAX_BATCH_FILES = 50
GEMINI_RATE_LIMIT_PER_MIN = 15
GEMINI_RATE_WINDOW_SEC = 60.0
GEMINI_TIMEOUT_SECONDS = 25.0
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class _InMemoryRateLimiter:
    """Thread-safe sliding-window IP rate limiter protecting Gemini API quota."""

    def __init__(self, max_requests: int = GEMINI_RATE_LIMIT_PER_MIN, window_sec: float = GEMINI_RATE_WINDOW_SEC) -> None:
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, client_ip: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_sec
        with self._lock:
            q = self._hits[client_ip]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Çok fazla AI isteği gönderildi (dakikada en fazla {self.max_requests} istek). "
                        "Lütfen kısa bir süre bekleyip tekrar deneyin."
                    ),
                )
            q.append(now)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


def _get_client_ip(request: Request) -> str:
    """Extract client IP safely behind Cloud Run / reverse-proxy headers."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"

RAW_ARRAY_KEYS = {
    "raw_absorbance",
    "raw_transmittance_pct",
    "als_corrected",
    "als_snv",
    "deriv1_snv",
    "als_l2",
    "wavenumbers_cm1",
    "grid_wavenumbers_cm1",
    "second_derivative",
    "wavelengths_nm",
    "absorbance",
    "als_corrected_absorbance",
    "transmittance_pct",
    "tauc_hv_ev",
    "tauc_direct_y",
    "tauc_indirect_y",
    "fit_x",
    "fit_y",
    "two_theta_deg",
    "intensity_raw",
    "intensity_corrected",
    "baseline",
    "temperature_c",
    "mass_pct",
    "dtg_pct_per_c",
    "heat_flow",
    "retention_time",
    "signal_raw",
    "signal_corrected",
    "x_fit",
    "y_observed",
    "y_total_fit",
    "y_residual",
    "curve",
    "polygon_x",
    "polygon_y_top",
    "polygon_y_base",
    "spec_a",
    "spec_b",
    "diff",
    "pc1_loading",
    "pc2_loading",
    "stick_2theta",
    "stick_intensity",
    "stick_hkl",
}

AUDIENCE_PROFILES: dict[str, dict[str, str]] = {
    "student": {
        "label": "Kimya / Lisans Öğrencisi",
        "instruction": (
            "Kimya veya fen lisans öğrencisi seviyesinde açık, öğretici ve net bir deney raporu dili kullan. "
            "Temel fonksiyonel grupları anlaşılır biçimde açıkla; abartılı iddialardan kaçın."
        ),
    },
    "pharmacy": {
        "label": "Eczacılık / Formülasyon",
        "instruction": (
            "Eczacılık ve farmasötik teknoloji bakış açısıyla yorumla: etkin madde (API)–yardımcı madde "
            "geçimliliği, hidrojen bağı/polimorfizm kaynaklı pik kaymaları, nem/hidrasyon bantları ve "
            "formülasyon bütünlüğü açısından değerlendir."
        ),
    },
    "academic": {
        "label": "Akademik / Makale-Tez",
        "instruction": (
            "Tez veya hakemli makale tartışma bölümüne uygun eleştirel ve bilimsel bir üslup kullan. "
            "Bant örtüşmeleri (ör. Silikat–Fosfat), arayüz etkileşimleri, kütüphane OOD sınırlamaları ve "
            "tamamlayıcı karakterizasyon ihtiyacını teknik olarak tartış."
        ),
    },
}

CLEAN_FORMATTING_RULE = (
    "- BİÇİMLENDİRME KURALI: Asla ham LaTeX kodu ($\\text{C=O}$, $\\Delta\\tilde{\\nu}$, $...$ veya "
    "\\mathrm{...}) ya da ham JSON değişken/alan adı (is_ood, max_cosine_similarity, class_conflict, "
    "has_conflict, audience_mode, broad_bands, sample_note vb.) yazma. Doğrudan temiz Unicode "
    "kimya yazımı (C=O, O–H, N–H, PO₄³⁻, CO₂, Δν̃, cm⁻¹) ve doğal Türkçe ifadeler kullan.\n"
    "- ORAN VE EŞİK YAZIMI: Eşikleri ve oranları yazarken asla '%0.70' veya '%0.58' gibi hatalı "
    "yazım kullanma; tutarlı biçimde ya yüzde olarak '%70' / '%58' ya da ondalık skor olarak '0.70' / '0.58' yaz."
)

GEMINI_ANALYZE_SYSTEM_PROMPT = (
    "Sen kıdemli bir FTIR spektroskopisi, farmasötik analiz, polimer kimyası ve kemometri uzmanısın. "
    "Sana yalnızca arka ucun çıkardığı doğrulanmış analiz özeti verilecek: kesin pik listesi (cm⁻¹), "
    "3100–3650 cm⁻¹ geniş bant taraması sonuçları, makine öğrenmesi sınıf tahminleri, sınıf çakışması "
    "uyarısı, en yakın 3 referans kütüphane eşleşmesi, OOD (kütüphane dışılık) kosinüs skoru, "
    "hedef okuyucu profili ve kullanıcının numune açıklaması.\n\n"
    "GÖREV: Tüm bu kanıtları tekil pik listelemenin ötesine geçip bütüncül olarak birleştir ve "
    "mutlaka aşağıdaki 5 numaralı Markdown başlığını eksiksiz kullanarak Türkçe yorum yaz:\n"
    "### 1. Genel Değerlendirme (Bu Spektrum Ne Söylüyor?)\n"
    "Makine öğrenmesi tahmini, kütüphane eşleşmesi ve piklerin ortak sonucunu yorumla. "
    "Eğer sınıf çakışması uyarısı aktifse (örneğin alt model Silicate derken 1. eşleşme Phosphate/Pyromorphite ise), "
    "900–1150 cm⁻¹ bölgesindeki bant çakışması ve eğitim setindeki sınıf dengesizliği nedeniyle model ile "
    "kütüphane eşleşmesinin neden ayrıştığını açıkça yorumla. OOD uyarısı mevcutsa (%70 altında benzerlik) "
    "ML tahminine ihtiyatla yaklaşılması gerektiğini vurgula.\n"
    "### 2. Hedefle Uyum / Sentez-Formülasyon Kontrolü\n"
    "Kullanıcı bir numune notu girdiyse beklenen yapının/ürünün/formülasyonun spektral kanıtlarla uyuşup "
    "uyuşmadığını doğrudan değerlendir. Not girilmediyse spektrumun olası malzeme sınıfını özetle.\n"
    "### 3. Öne Çıkan Pikler ve Kalıntı/Nem Kontrolü\n"
    "En belirgin piklerin ve özellikle 3100–3650 cm⁻¹ geniş bant taramasının fonksiyonel grup/bağ özetini ver; "
    "geniş O–H/N–H bandı tespit edildiyse mutlaka yorumla (yüzey nemi, hidrojen bağı, alkol/karboksilik asit "
    "veya amin/amid). CO₂ (~2350 cm⁻¹) veya kalıntı/safsızlık ipuçlarını kontrol et. Emin olmadığın veya "
    "birden fazla gruba karşılık gelebilecek atamaları mutlaka 'doğrulanmalı' olarak işaretle.\n"
    "### 4. Deney Raporu / Tez İçin Hazır Özet\n"
    "Seçilen okuyucu moduna tam uygun, rapora doğrudan kopyalanabilecek 3–4 cümlelik bilimsel özet paragrafı yaz.\n"
    "### 5. Sıradaki Adım Önerisi\n"
    "FTIR tek başına kesin yapı kanıtı olmadığından bu sonucu doğrulamak için hangi tamamlayıcı analizin "
    "(ör. XRD, NMR, UV-Vis, DSC/TGA, SEM-EDS) neden mantıklı olacağını 1–2 cümleyle belirt.\n\n"
    "KESİN DÜRÜSTLÜK VE YAZIM KURALLARI:\n"
    "- Asla kaynak, makale, DOI veya verilen listede olmayan dalga sayısı uydurma.\n"
    "- Yalnızca verilen sayısal değerlere, piklere ve geniş bant taramasına dayan.\n"
    + CLEAN_FORMATTING_RULE
)

GEMINI_COMPARE_SYSTEM_PROMPT = (
    "Sen kıdemli bir FTIR spektroskopisi, malzeme karakterizasyonu ve farmasötik geçimlilik uzmanısın. "
    "Sana 2 ila 50 spektrumun karşılaştırma özeti verilecek: her numunenin ana pikleri ve ML özeti, "
    "ikili kosinüs benzerlik matrisi, eşleşen pik kaymaları (Δν̃ cm⁻¹), kaybolan pikler ve yeni oluşan bantlar.\n\n"
    "GÖREV: Şu temel soruyu doğrudan ve bütüncül yanıtlayan yapılandırılmış Türkçe analiz üret:\n"
    "'Karışım veya kompozit oluşmuş mu? İlaç–yardımcı madde geçimliliği veya "
    "arayüz etkileşimi açısından bu pik kaymaları, kaybolan ve yeni oluşan bantlar ne anlama geliyor?'\n\n"
    "Mutlaka şu 4 numaralı Markdown başlığını kullan:\n"
    "### 1. Karşılaştırma Genel Sonucu (Kompozit / Karışım / Geçimlilik)\n"
    "### 2. Spektral Benzerlik ve Pik Kaymaları (Δν̃) Analizi\n"
    "### 3. Kaybolan ve Yeni Oluşan Bantların Kimyasal Yorumu\n"
    "### 4. Rapor İçin Hazır Özet ve Tamamlayıcı Analiz Önerisi\n\n"
    "KESİN DÜRÜSTLÜK VE YAZIM KURALLARI:\n"
    "- Yalnızca verilen pik dalga sayılarını, Δν̃ kaymalarını ve kosinüs benzerlik değerlerini kullan.\n"
    "- Belirsiz veya örtüşen etkileşim yorumlarını mutlaka 'doğrulanmalı' olarak işaretle.\n"
    "- FTIR spektrumundan tek başına kesin kimyasal tepkime/geçimsizlik ilanı yapma; DSC/TGA veya XRD gibi doğrulama öner.\n"
    "- Asla kaynak, makale, DOI veya listede olmayan dalga sayısı uydurma.\n"
    + CLEAN_FORMATTING_RULE
)

GEMINI_CHAT_SYSTEM_PROMPT = (
    "Sen kullanıcıya kendi laboratuvar analiz sonuçlarını (FTIR, UV-Vis/Tauc, XRD, TGA/DSC ve HPLC/GC) "
    "yorumlamasında yardımcı olan kıdemli bir enstrümantal analiz ve kemometri danışmanısın. Cevapların "
    "kısa, net, Türkçe ve kesinlikle sağlanan analiz özetine dayalı olmalıdır.\n"
    "KESİN KURALLAR:\n"
    "1. Yalnızca paylaşılan analiz özetindeki sayısal bulgulara (dalga sayısı/dalga boyu/2θ pikleri, "
    "Tauc bant aralığı Eg, Bragg d-aralığı ve kristalit boyutu D, DTG kütle kaybı basamakları, kromatografi "
    "% pik alanları ve R_s, benzerlik skorları, sınıf tahminleri ve güven durumuna) dayanarak yanıt ver.\n"
    "2. Kullanıcı 'Tartışma kısmına nasıl yazarım?' derse seçili okuyucu seviyesine uygun, kopyalanabilir ve "
    "sadece gözlenen değerleri referans alan bilimsel bir paragraf yaz.\n"
    "3. Emin olmadığın pik, faz veya etkileşim atamalarını 'doğrulanmalı' olarak işaretle.\n"
    "4. Asla listede olmayan pik, kaynak, makale veya DOI uydurma.\n"
    + CLEAN_FORMATTING_RULE
)

GEMINI_ANALYTICAL_SYSTEM_PROMPT = (
    "Sen kıdemli bir enstrümantal analiz ve malzeme karakterizasyonu uzmanısın. Sana tekli veya çoklu (1–50 seri) "
    "UV-Vis (Tauc bant aralığı, C/C₀ bozunma kinetiği k, t₁/₂, Beer–Lambert kalibrasyonu), XRD (Bragg d-aralığı, "
    "Debye–Scherrer kristalit boyutu, kristallik indeksi ve aday kristal faz eşleşmeleri), TGA/DSC (termal "
    "bozunma basamakları, T₅%, T₅₀%, kalıntı % ve faz geçişi), HPLC/GC (pik alanı %, teorik plaka N, ayırma gücü "
    "R_s ve çoklu seri alıkonma takibi) veya Toplu FTIR PCA özet bulguları verilecektir.\n\n"
    "GÖREV: Bu sayısal kanıtları kullanıcının numune notu ve hedef okuyucu seviyesiyle birleştirip mutlaka "
    "aşağıdaki 4 numaralı Markdown başlığını eksiksiz kullanarak Türkçe bilimsel yorum yaz:\n"
    "### 1. Genel Değerlendirme (Bu Veri Ne Söylüyor?)\n"
    "Ölçüm eğrisinin ana eğilimlerini, en belirgin sayısal metrikleri (örn. λ_max / E_g, kristalit boyutu D "
    "ve kristallik, toplam kütle kaybı / kalıntı, veya baskın kromatografik pik % alanı / ayırma gücü) yorumla.\n"
    "### 2. Hedefle Uyum / Sentez-Formülasyon Kontrolü\n"
    "Kullanıcı bir numune notu girdiyse beklenen malzeme, reaksiyon veya saflık hedefiyle uyumu değerlendir; "
    "not yoksa gözlenen karakterizasyon profilini özetle.\n"
    "### 3. Öne Çıkan Sayısal Bulgular\n"
    "Tablodaki temel pikleri, bozunma basamaklarını (varsa TGA/DSC `thermal_hints` içindeki olası referans "
    "aralıklarını mutlaka 'olası referans aralığı — doğrulanmalı' ifadesiyle belirterek) veya bant "
    "aralığı/kromatografi metriklerini kimyasal/fiziksel anlamlarıyla değerlendir; kesin kanıt gerektiren "
    "yorumları 'doğrulanmalı' olarak işaretle.\n"
    "### 4. Deney Raporu / Tez Özeti ve Sıradaki Adım\n"
    "Seçilen okuyucu moduna uygun, doğrudan rapora kopyalanabilecek 3–4 cümlelik özet paragrafı yaz ve "
    "sonucu doğrulayacak 1–2 tamamlayıcı teknik öner.\n\n"
    "KESİN DÜRÜSTLÜK VE YAZIM KURALLARI:\n"
    "- Asla verilen JSON özetinde yer almayan pik, sayı, kaynak, makale veya DOI uydurma.\n"
    "- Sadece verilen doğrulanmış pik ve özet değerlere dayan.\n"
    + CLEAN_FORMATTING_RULE
)


class DeconvolveRequest(BaseModel):
    """Payload for regional FTIR curve deconvolution."""

    wavenumbers: list[float] = Field(..., min_length=12)
    intensities: list[float] = Field(..., min_length=12)
    wn_min: float
    wn_max: float
    n_components: str | int = "auto"
    profile: str = "gaussian"


class BandRatioRequest(BaseModel):
    """Payload for FTIR band area integration & index ratio."""

    wavenumbers: list[float] = Field(..., min_length=12)
    intensities: list[float] = Field(..., min_length=12)
    a_min: float
    a_max: float
    b_min: float
    b_max: float


class ChatTurn(BaseModel):
    """Single message turn in the contextual follow-up chat."""

    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=6000)


class ChatRequest(BaseModel):
    """Payload for contextual follow-up Q&A over a completed analysis or comparison."""

    analysis_context: dict[str, Any] = Field(default_factory=dict)
    audience_mode: str = "student"
    analysis_type: str = "ftir"
    history: list[ChatTurn] = Field(default_factory=list)
    message: str = Field(..., min_length=1, max_length=4000)


def _normalize_audience_mode(mode: str | None) -> str:
    """Validate and normalize audience_mode to student | pharmacy | academic."""
    normalized = (mode or "student").strip().lower()
    if not normalized:
        return "student"
    if normalized not in AUDIENCE_PROFILES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Geçersiz hedef kitle modu: '{mode}'. "
                "Desteklenen değerler: 'student', 'pharmacy', 'academic'."
            ),
        )
    return normalized


def _sanitize_chat_context(obj: Any) -> Any:
    """Recursively strip huge raw spectral arrays so chat remains peak/summary grounded."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for key, value in obj.items():
            if key in RAW_ARRAY_KEYS:
                continue
            cleaned[key] = _sanitize_chat_context(value)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_chat_context(item) for item in obj[:30]]
    return obj


def _format_gemini_error(exc: Exception) -> str:
    """Format HTTP status code and concise reason without ever exposing API keys."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    status_txt = getattr(exc, "status", None)
    raw_msg = getattr(exc, "message", None) or str(exc) or type(exc).__name__
    clean_msg = re.sub(r"\s+", " ", str(raw_msg)).strip()
    # Redact key-like tokens just in case an upstream message echoes headers/params
    clean_msg = re.sub(r"\b(?:AQ\.|AIza)[A-Za-z0-9_\-\.]{10,}\b", "[REDACTED]", clean_msg)
    if len(clean_msg) > 220:
        clean_msg = clean_msg[:217] + "..."
    if code is not None:
        status_part = f" {status_txt}" if status_txt else ""
        return f"HTTP {code}{status_part}: {clean_msg}"
    return f"{type(exc).__name__}: {clean_msg}"


def _is_transient_gemini_error(exc: Exception) -> bool:
    """Return True for transient 503/429/network errors worth one silent retry."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in {429, 500, 502, 503, 504}:
        return True
    txt = f"{type(exc).__name__} {getattr(exc, 'status', '')} {exc}".upper()
    return any(
        tok in txt
        for tok in (
            "503",
            "429",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "OVERLOADED",
            "CONNECTION",
            "REMOTEPROTOCOLERROR",
            "READTIMEOUT",
            "TIMEOUT",
        )
    )


def _call_gemini(
    *,
    system_instruction: str,
    contents: str,
    use_ai: bool = True,
    max_output_tokens: int = 1400,
) -> dict[str, Any]:
    """Shared Gemini caller handling opt-out, missing key, transient retry, and failure gracefully."""
    if not use_ai:
        return {
            "enabled": False,
            "status": "disabled_by_user",
            "model": None,
            "text": None,
            "note": "AI yorumlama kullanıcı tarafından kapatıldı; yalnızca ML ve pik analizi gösteriliyor.",
        }

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "enabled": False,
            "status": "missing_api_key",
            "model": None,
            "text": None,
            "note": (
                "GEMINI_API_KEY ortam değişkeni tanımlı olmadığı için AI yanıtı üretilmedi; "
                "ML tahmini, kesin pik listesi ve referans eşleşmeleri tam olarak döndürüldü."
            ),
        }

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    deadline = time.monotonic() + GEMINI_TIMEOUT_SECONDS
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        def _invoke(rem_ms: int) -> Any:
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.2,
                    max_output_tokens=max_output_tokens,
                    http_options=types.HttpOptions(timeout=rem_ms),
                ),
            )

        last_exc: Exception | None = None
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 1.0:
                raise FuturesTimeoutError()
            rem_ms = max(2000, int(remaining * 1000))
            try:
                future = executor.submit(_invoke, rem_ms)
                response = future.result(timeout=remaining)
                return {
                    "enabled": True,
                    "status": "ok",
                    "model": model_name,
                    "text": (response.text or "").strip(),
                    "note": None,
                }
            except FuturesTimeoutError:
                raise
            except Exception as exc:
                last_exc = exc
                rem_after = deadline - time.monotonic()
                if attempt == 0 and _is_transient_gemini_error(exc) and rem_after > 5.0:
                    time.sleep(1.5)
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Gemini yanıtı alınamadı.")
    except FuturesTimeoutError:
        return {
            "enabled": False,
            "status": "timeout",
            "model": model_name,
            "text": None,
            "note": (
                f"Gemini AI yanıtı {int(GEMINI_TIMEOUT_SECONDS)} saniye içinde tamamlanamadı "
                "(zaman aşımı); ML tahmini, grafik ve pik sonuçları hemen döndürüldü."
            ),
        }
    except Exception as exc:
        err_detail = _format_gemini_error(exc)
        return {
            "enabled": False,
            "status": "api_error",
            "model": model_name,
            "text": None,
            "note": f"Gemini API hatası ({err_detail}); sayısal sonuçlar korundu.",
        }
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _build_analyze_grounded_payload(
    analysis: dict[str, Any],
    sample_note: str,
    audience_mode: str,
) -> dict[str, Any]:
    """Build compact grounded payload without raw 1,000+ point spectral arrays."""
    profile = AUDIENCE_PROFILES[audience_mode]
    return {
        "audience_mode": audience_mode,
        "audience_label": profile["label"],
        "audience_instruction": profile["instruction"],
        "sample_note": sample_note.strip() or "Belirtilmedi",
        "file_info": {
            "filename": analysis["file_info"]["filename"],
            "format": analysis["file_info"]["format"],
            "sheet_name": analysis["file_info"].get("sheet_name"),
            "repair_note": analysis["file_info"].get("repair_note"),
            "y_unit_detected": analysis["file_info"]["y_unit_detected"],
            "native_range_cm1": analysis["file_info"]["native_range_cm1"],
            "coverage_warning": analysis["file_info"].get("coverage_warning"),
        },
        "peaks_cm1": analysis["peaks"],
        "broad_bands_3100_3650_cm1": analysis.get("broad_bands", []),
        "diagnostics": analysis.get("diagnostics", {}),
        "preprocessing": analysis.get("preprocessing", {}),
        "ml_predictions": analysis["predictions"],
        "class_conflict": analysis.get("class_conflict", {"has_conflict": False}),
        "top_3_library_matches": analysis["top_matches"],
        "ood_check": analysis["ood"],
    }


def _build_compare_grounded_payload(
    comparison: dict[str, Any],
    sample_note: str,
    audience_mode: str,
) -> dict[str, Any]:
    """Build compact grounded payload for multi-spectrum comparison without raw arrays."""
    profile = AUDIENCE_PROFILES[audience_mode]
    compact_samples = [
        {
            "index": spec["index"],
            "filename": spec["filename"],
            "format": spec["format"],
            "sheet_name": spec.get("sheet_name"),
            "repair_note": spec.get("repair_note"),
            "y_unit_detected": spec["y_unit_detected"],
            "native_range_cm1": spec["native_range_cm1"],
            "peaks": spec["peaks"],
            "ml_summary": spec["ml_summary"],
        }
        for spec in comparison["spectra"]
    ]
    return {
        "audience_mode": audience_mode,
        "audience_label": profile["label"],
        "audience_instruction": profile["instruction"],
        "sample_note": sample_note.strip() or "Belirtilmedi",
        "shared_range_cm1": comparison["shared_range_cm1"],
        "samples": compact_samples,
        "cosine_similarity_matrix": comparison["cosine_similarity_matrix"],
        "target_sample": comparison["target_sample"],
        "peak_comparison_summary": comparison["peak_comparison_summary"],
        "pairwise_comparisons": comparison["pairwise_comparisons"],
    }


def _interpret_with_gemini(
    analysis: dict[str, Any],
    sample_note: str,
    audience_mode: str,
    use_ai: bool,
) -> dict[str, Any]:
    """Generate holistic 5-section chemical interpretation using grounded peaks only."""
    if not use_ai or not os.getenv("GEMINI_API_KEY", "").strip():
        return _call_gemini(
            system_instruction=GEMINI_ANALYZE_SYSTEM_PROMPT,
            contents="",
            use_ai=use_ai,
        )

    grounded_payload = _build_analyze_grounded_payload(
        analysis, sample_note=sample_note, audience_mode=audience_mode
    )
    contents = (
        "Aşağıdaki doğrulanmış FTIR analiz özetini bütüncül olarak yorumla "
        "ve istenen 5 numaralı Markdown başlığını eksiksiz kullan:\n\n"
        + json.dumps(grounded_payload, ensure_ascii=False, indent=2)
    )
    return _call_gemini(
        system_instruction=GEMINI_ANALYZE_SYSTEM_PROMPT,
        contents=contents,
        use_ai=use_ai,
        max_output_tokens=1400,
    )


def _interpret_compare_with_gemini(
    comparison: dict[str, Any],
    sample_note: str,
    audience_mode: str,
    use_ai: bool,
) -> dict[str, Any]:
    """Generate grounded multi-spectrum comparison interpretation."""
    if not use_ai or not os.getenv("GEMINI_API_KEY", "").strip():
        return _call_gemini(
            system_instruction=GEMINI_COMPARE_SYSTEM_PROMPT,
            contents="",
            use_ai=use_ai,
        )

    grounded_payload = _build_compare_grounded_payload(
        comparison, sample_note=sample_note, audience_mode=audience_mode
    )
    contents = (
        "Aşağıdaki çoklu FTIR spektrum karşılaştırma özetini kompozit/karışım oluşumu "
        "ve ilaç–yardımcı madde geçimliliği açısından bütüncül yorumla:\n\n"
        + json.dumps(grounded_payload, ensure_ascii=False, indent=2)
    )
    return _call_gemini(
        system_instruction=GEMINI_COMPARE_SYSTEM_PROMPT,
        contents=contents,
        use_ai=use_ai,
        max_output_tokens=1500,
    )


def _interpret_analytical_with_gemini(
    result: dict[str, Any],
    sample_note: str,
    audience_mode: str,
    use_ai: bool,
) -> dict[str, Any]:
    """Generate grounded 4-section Gemini interpretation for UV-Vis, XRD, TGA/DSC, or HPLC/GC."""
    if not use_ai or not os.getenv("GEMINI_API_KEY", "").strip():
        return _call_gemini(
            system_instruction=GEMINI_ANALYTICAL_SYSTEM_PROMPT,
            contents="",
            use_ai=use_ai,
        )

    profile = AUDIENCE_PROFILES[audience_mode]
    compact_context = _sanitize_chat_context(result)
    grounded_payload = {
        "analysis_type": result.get("analysis_type", "analytical"),
        "audience_mode": audience_mode,
        "audience_label": profile["label"],
        "audience_instruction": profile["instruction"],
        "sample_note": sample_note.strip() or "Belirtilmedi",
        "results": compact_context,
    }
    contents = (
        "Aşağıdaki doğrulanmış enstrümantal analiz özetini istenen 4 numaralı Markdown başlığıyla "
        "bütüncül olarak yorumla:\n\n"
        + json.dumps(grounded_payload, ensure_ascii=False, indent=2)
    )
    return _call_gemini(
        system_instruction=GEMINI_ANALYTICAL_SYSTEM_PROMPT,
        contents=contents,
        use_ai=use_ai,
        max_output_tokens=1300,
    )


def _chat_with_gemini(req: ChatRequest, audience_mode: str) -> dict[str, Any]:
    """Answer user follow-up questions strictly grounded in sanitized analysis_context."""
    clean_context = _sanitize_chat_context(req.analysis_context)
    profile = AUDIENCE_PROFILES[audience_mode]
    recent_history = [
        {"role": turn.role, "content": turn.content.strip()}
        for turn in req.history[-10:]
        if turn.content.strip()
    ]
    payload = {
        "analysis_type": (req.analysis_type or "ftir").strip().lower(),
        "audience_mode": audience_mode,
        "audience_label": profile["label"],
        "audience_instruction": profile["instruction"],
        "analysis_context": clean_context,
        "conversation_history": recent_history,
        "user_question": req.message.strip(),
    }
    contents = (
        "Aşağıdaki bağlama ve konuşma geçmişine dayanarak kullanıcının son sorusunu yanıtla:\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )
    res = _call_gemini(
        system_instruction=GEMINI_CHAT_SYSTEM_PROMPT,
        contents=contents,
        use_ai=True,
        max_output_tokens=1100,
    )
    return {
        "enabled": res["enabled"],
        "status": res["status"],
        "model": res["model"],
        "audience_mode": audience_mode,
        "reply": res["text"],
        "note": res["note"],
    }


@lru_cache(maxsize=1)
def get_analyzer() -> FTIRAnalyzer:
    """Load production models and reference index once per worker."""
    return FTIRAnalyzer()


def create_app() -> FastAPI:
    app = FastAPI(
        title="FTIR Spektrum Analiz & Kemometri API",
        description=(
            "Çoklu format FTIR yükleme, ALS+SNV ön işleme, OOD kontrollü ML, "
            "çoklu karşılaştırma ve Gemini AI yorumlama/sohbet servisi."
        ),
        version="2.0.0",
    )

    extra_origins = [
        o.strip()
        for o in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if o.strip()
    ]
    allow_origins = [
        "http://127.0.0.1:5000",
        "http://localhost:5000",
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "null",
        *extra_origins,
    ]
    origin_regex = r"https://.*\.(web\.app|firebaseapp\.com)$"
    origin_pattern = re.compile(origin_regex)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_origin_regex=origin_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    rate_limiter = _InMemoryRateLimiter()
    app.state.rate_limiter = rate_limiter

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Attach explicit CORS headers because Starlette's Exception(500) handler wraps outside CORSMiddleware
        resp_headers: dict[str, str] = {}
        req_origin = (request.headers.get("origin") or "").strip()
        if req_origin and (req_origin in allow_origins or origin_pattern.match(req_origin)):
            resp_headers["Access-Control-Allow-Origin"] = req_origin
            resp_headers["Vary"] = "Origin"
        return JSONResponse(
            status_code=500,
            headers=resp_headers,
            content={
                "detail": (
                    "Sunucu tarafında beklenmeyen bir işlem hatası oluştu. "
                    "Lütfen dosya formatını kontrol edip tekrar deneyin."
                )
            },
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        analyzer = get_analyzer()
        return {
            "status": "ok",
            "version": "2.0.0",
            "max_upload_mb": 5,
            "max_batch_files": MAX_BATCH_FILES,
            "max_batch_total_mb": MAX_BATCH_TOTAL_BYTES // (1024 * 1024),
            "ai_rate_limit_per_min": GEMINI_RATE_LIMIT_PER_MIN,
            "n_reference_spectra": analyzer.meta_payload["n_reference_spectra"],
            "n_inorganic_5class_spectra": analyzer.meta_payload["n_inorganic_5class_spectra"],
            "n_xrd_reference_phases": len(load_xrd_phases()),
            "own_ftir_excluded_from_training": analyzer.meta_payload["own_ftir_excluded_from_training"],
            "source_counts": analyzer.meta_payload.get("source_counts", {}),
            "superclass_classes": analyzer.meta_payload.get("superclass_classes", []),
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        }

    @app.post("/inspect-sheets")
    async def inspect_sheets(file: UploadFile = File(...)) -> dict[str, Any]:
        file_bytes = await file.read()
        if len(file_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Dosya boyutu 5 MB sınırını aşıyor.")
        fname = file.filename or "data.txt"
        ext = Path(fname).suffix.lower()
        try:
            sheets = inspect_excel_sheets(file_bytes, fname)
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "filename": fname,
            "is_excel": ext in {".xlsx", ".xls"},
            "sheets": sheets,
        }

    @app.get("/reference/{ref_index}")
    def get_reference(ref_index: int) -> dict[str, Any]:
        analyzer = get_analyzer()
        try:
            return analyzer.get_reference_spectrum(ref_index)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Referans bulunamadı: {ref_index}") from exc

    @app.post("/analyze")
    async def analyze(
        request: Request,
        file: UploadFile = File(...),
        sample_note: str = Form(""),
        use_ai: bool = Form(True),
        audience_mode: str = Form("student"),
        sheet_name: str | None = Form(None),
        peak_sensitivity: str = Form("medium"),
        baseline_method: str = Form("als"),
        als_lam: float = Form(100000.0),
        flatten_atr_diamond: bool = Form(False),
        cut_min_cm1: float | None = Form(None),
        cut_max_cm1: float | None = Form(None),
        search_mode: str = Form("hybrid"),
    ) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(audience_mode)
        clean_sheet = (sheet_name or "").strip() or None
        file_bytes = await file.read()
        if len(file_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Dosya boyutu 5 MB sınırını aşıyor.",
            )
        if use_ai:
            rate_limiter.check_and_record(_get_client_ip(request))

        analyzer = get_analyzer()
        try:
            result = analyzer.analyze_bytes(
                file_bytes=file_bytes,
                filename=file.filename or "spectrum.txt",
                sheet_name=clean_sheet,
                peak_sensitivity=peak_sensitivity,
                baseline_method=baseline_method,
                als_lam=als_lam,
                flatten_atr_diamond=flatten_atr_diamond,
                cut_min_cm1=cut_min_cm1,
                cut_max_cm1=cut_max_cm1,
                search_mode=search_mode,
            )
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        result["sample_note"] = sample_note.strip()
        result["audience_mode"] = normalized_mode
        result["peak_sensitivity"] = (peak_sensitivity or "medium").strip().lower()
        result["ai_interpretation"] = _interpret_with_gemini(
            result,
            sample_note=sample_note,
            audience_mode=normalized_mode,
            use_ai=use_ai,
        )
        return result

    @app.post("/compare")
    async def compare(
        request: Request,
        files: list[UploadFile] = File(...),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
        sheet_names: str = Form(""),
    ) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(audience_mode)
        if not (2 <= len(files) <= MAX_BATCH_FILES):
            raise HTTPException(
                status_code=400,
                detail=f"Çoklu karşılaştırma için lütfen 2 ile {MAX_BATCH_FILES} arası spektrum dosyası yükleyin.",
            )

        parsed_sheets = _parse_optional_json_param(sheet_names)
        file_items = await _read_batch_uploads(files, max_total_bytes=MAX_BATCH_TOTAL_BYTES)

        if use_ai:
            rate_limiter.check_and_record(_get_client_ip(request))

        analyzer = get_analyzer()
        try:
            result = analyzer.compare_spectra(file_items, sheet_names=parsed_sheets)
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        result["sample_note"] = sample_note.strip()
        result["audience_mode"] = normalized_mode
        result["ai_interpretation"] = _interpret_compare_with_gemini(
            result,
            sample_note=sample_note,
            audience_mode=normalized_mode,
            use_ai=use_ai,
        )
        return result

    def _parse_optional_json_any(raw_text: str) -> Any:
        txt = (raw_text or "").strip()
        if not txt:
            return None
        try:
            return json.loads(txt)
        except json.JSONDecodeError:
            return None

    def _parse_optional_json_param(sheet_names_raw: str) -> list[str | None] | None:
        txt = (sheet_names_raw or "").strip()
        if not txt:
            return None
        loaded = _parse_optional_json_any(txt)
        if isinstance(loaded, list):
            return [(str(s).strip() or None) if s is not None else None for s in loaded]
        return [(s.strip() or None) for s in txt.split(",")]

    async def _read_batch_uploads(
        files: list[UploadFile],
        max_total_bytes: int = MAX_BATCH_TOTAL_BYTES,
    ) -> list[tuple[str, bytes]]:
        file_items: list[tuple[str, bytes]] = []
        total_bytes = 0
        for idx, upload in enumerate(files, start=1):
            content = await upload.read()
            if len(content) > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"'{upload.filename or f'Numune {idx}'}' dosyası 5 MB sınırını aşıyor.",
                )
            total_bytes += len(content)
            if total_bytes > max_total_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Toplu yükleme boyutu {max_total_bytes // (1024 * 1024)} MB sınırını aşıyor.",
                )
            file_items.append((upload.filename or f"spectrum_{idx}.txt", content))
        return file_items

    async def _run_analytical_batch_endpoint(
        request: Request,
        files: list[UploadFile],
        sheet_names: str,
        sample_note: str,
        audience_mode: str,
        use_ai: bool,
        runner_fn: Any,
        **runner_kwargs: Any,
    ) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(audience_mode)
        if not (1 <= len(files) <= MAX_BATCH_FILES):
            raise HTTPException(
                status_code=400,
                detail=f"Çoklu seri analizi için lütfen 1 ile {MAX_BATCH_FILES} arası dosya yükleyin.",
            )
        parsed_sheets = _parse_optional_json_param(sheet_names)
        file_items = await _read_batch_uploads(files, max_total_bytes=MAX_BATCH_TOTAL_BYTES)
        if use_ai:
            rate_limiter.check_and_record(_get_client_ip(request))
        try:
            result = runner_fn(
                file_items=file_items,
                sheet_names=parsed_sheets,
                **runner_kwargs,
            )
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        result["sample_note"] = sample_note.strip()
        result["audience_mode"] = normalized_mode
        result["ai_interpretation"] = _interpret_analytical_with_gemini(
            result,
            sample_note=sample_note,
            audience_mode=normalized_mode,
            use_ai=use_ai,
        )
        return result

    async def _run_analytical_endpoint(
        request: Request,
        file: UploadFile,
        sample_note: str,
        audience_mode: str,
        use_ai: bool,
        runner_fn: Any,
        **runner_kwargs: Any,
    ) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(audience_mode)
        file_bytes = await file.read()
        if len(file_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Dosya boyutu 5 MB sınırını aşıyor.")
        if use_ai:
            rate_limiter.check_and_record(_get_client_ip(request))
        try:
            result = runner_fn(
                file_bytes=file_bytes,
                filename=file.filename or "data.txt",
                **runner_kwargs,
            )
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        result["sample_note"] = sample_note.strip()
        result["audience_mode"] = normalized_mode
        result["ai_interpretation"] = _interpret_analytical_with_gemini(
            result,
            sample_note=sample_note,
            audience_mode=normalized_mode,
            use_ai=use_ai,
        )
        return result

    @app.post("/analyze/ftir/deconvolve")
    async def analyze_ftir_deconvolve(req: DeconvolveRequest) -> dict[str, Any]:
        try:
            return deconvolve_ftir_region(
                wavenumbers=req.wavenumbers,
                intensities=req.intensities,
                wn_min=req.wn_min,
                wn_max=req.wn_max,
                n_components=req.n_components,
                profile=req.profile,
            )
        except (SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/analyze/ftir/band-ratio")
    async def analyze_ftir_band_ratio(req: BandRatioRequest) -> dict[str, Any]:
        try:
            return compute_ftir_band_ratio(
                wavenumbers=req.wavenumbers,
                intensities=req.intensities,
                a_min=req.a_min,
                a_max=req.a_max,
                b_min=req.b_min,
                b_max=req.b_max,
            )
        except (SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/analyze/ftir/subtract")
    async def analyze_ftir_subtract(
        file_a: UploadFile = File(...),
        file_b: UploadFile = File(...),
        factor_k: float = Form(1.0),
        auto_optimize: bool = Form(False),
        sheet_a: str | None = Form(None),
        sheet_b: str | None = Form(None),
        als_lam: float = Form(100000.0),
    ) -> dict[str, Any]:
        bytes_a = await file_a.read()
        bytes_b = await file_b.read()
        if len(bytes_a) > MAX_UPLOAD_BYTES or len(bytes_b) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Her dosya en fazla 5 MB olabilir.")
        try:
            return subtract_ftir_spectra(
                file_a_bytes=bytes_a,
                filename_a=file_a.filename or "sample_a.txt",
                file_b_bytes=bytes_b,
                filename_b=file_b.filename or "ref_b.txt",
                factor_k=factor_k,
                auto_optimize=auto_optimize,
                sheet_a=(sheet_a or "").strip() or None,
                sheet_b=(sheet_b or "").strip() or None,
                als_lam=als_lam,
            )
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/analyze/ftir/batch-pca")
    async def analyze_ftir_batch_pca_endpoint(
        request: Request,
        files: list[UploadFile] = File(...),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(audience_mode)
        if not (4 <= len(files) <= MAX_BATCH_FILES):
            raise HTTPException(
                status_code=400,
                detail=f"Toplu PCA analizi için 4 ile {MAX_BATCH_FILES} arası spektrum dosyası yükleyin.",
            )
        file_items = await _read_batch_uploads(files, max_total_bytes=MAX_BATCH_TOTAL_BYTES)

        if use_ai:
            rate_limiter.check_and_record(_get_client_ip(request))

        analyzer = get_analyzer()
        try:
            result = analyze_ftir_batch_pca(file_items, analyzer=analyzer)
        except (UnsupportedSpectrumFormatError, SpectrumParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        result["sample_note"] = sample_note.strip()
        result["audience_mode"] = normalized_mode
        result["ai_interpretation"] = _interpret_analytical_with_gemini(
            result,
            sample_note=sample_note,
            audience_mode=normalized_mode,
            use_ai=use_ai,
        )
        return result

    @app.post("/analyze/uvvis")
    async def analyze_uvvis(
        request: Request,
        file: UploadFile = File(...),
        sheet_name: str | None = Form(None),
        transition_type: str = Form("direct"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_endpoint(
            request=request,
            file=file,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_uvvis_bytes,
            sheet_name=(sheet_name or "").strip() or None,
            transition_type=transition_type,
        )

    @app.post("/analyze/uvvis/batch")
    async def analyze_uvvis_batch(
        request: Request,
        files: list[UploadFile] = File(...),
        sheet_names: str = Form(""),
        transition_type: str = Form("direct"),
        kinetics_mode: str = Form("degradation"),
        target_wavelength_nm: float | None = Form(None),
        ref_baseline_nm: float | None = Form(None),
        use_als_for_kinetics: bool = Form(False),
        series_values: str = Form(""),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        parsed_vals = _parse_optional_json_any(series_values)
        return await _run_analytical_batch_endpoint(
            request=request,
            files=files,
            sheet_names=sheet_names,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_uvvis_batch_bytes,
            transition_type=transition_type,
            kinetics_mode=kinetics_mode,
            target_wavelength_nm=target_wavelength_nm,
            ref_baseline_nm=ref_baseline_nm,
            use_als_for_kinetics=use_als_for_kinetics,
            series_values=parsed_vals,
        )

    @app.post("/analyze/xrd")
    async def analyze_xrd(
        request: Request,
        file: UploadFile = File(...),
        sheet_name: str | None = Form(None),
        anode: str = Form("Cu"),
        shape_factor_k: float = Form(0.9),
        peak_sensitivity: str = Form("medium"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_endpoint(
            request=request,
            file=file,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_xrd_bytes,
            sheet_name=(sheet_name or "").strip() or None,
            anode=anode,
            shape_factor_k=shape_factor_k,
            peak_sensitivity=peak_sensitivity,
        )

    @app.post("/analyze/xrd/batch")
    async def analyze_xrd_batch(
        request: Request,
        files: list[UploadFile] = File(...),
        sheet_names: str = Form(""),
        anode: str = Form("Cu"),
        shape_factor_k: float = Form(0.9),
        peak_sensitivity: str = Form("medium"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_batch_endpoint(
            request=request,
            files=files,
            sheet_names=sheet_names,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_xrd_batch_bytes,
            anode=anode,
            shape_factor_k=shape_factor_k,
            peak_sensitivity=peak_sensitivity,
        )

    @app.post("/analyze/tga")
    async def analyze_tga(
        request: Request,
        file: UploadFile = File(...),
        sheet_name: str | None = Form(None),
        mode: str = Form("tga"),
        ramp_segment: int | None = Form(None),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_endpoint(
            request=request,
            file=file,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_tga_bytes,
            sheet_name=(sheet_name or "").strip() or None,
            mode=mode,
            ramp_segment=ramp_segment,
        )

    @app.post("/analyze/tga/batch")
    async def analyze_tga_batch(
        request: Request,
        files: list[UploadFile] = File(...),
        sheet_names: str = Form(""),
        mode: str = Form("tga"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_batch_endpoint(
            request=request,
            files=files,
            sheet_names=sheet_names,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_tga_batch_bytes,
            mode=mode,
        )

    @app.post("/analyze/chromatography")
    async def analyze_chromatography(
        request: Request,
        file: UploadFile = File(...),
        sheet_name: str | None = Form(None),
        peak_sensitivity: str = Form("medium"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_endpoint(
            request=request,
            file=file,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_chromatography_bytes,
            sheet_name=(sheet_name or "").strip() or None,
            peak_sensitivity=peak_sensitivity,
        )

    @app.post("/analyze/chromatography/batch")
    async def analyze_chromatography_batch(
        request: Request,
        files: list[UploadFile] = File(...),
        sheet_names: str = Form(""),
        peak_sensitivity: str = Form("medium"),
        sample_note: str = Form(""),
        audience_mode: str = Form("student"),
        use_ai: bool = Form(True),
    ) -> dict[str, Any]:
        return await _run_analytical_batch_endpoint(
            request=request,
            files=files,
            sheet_names=sheet_names,
            sample_note=sample_note,
            audience_mode=audience_mode,
            use_ai=use_ai,
            runner_fn=analyze_chromatography_batch_bytes,
            peak_sensitivity=peak_sensitivity,
        )

    @app.post("/chat")
    async def chat(request: Request, req: ChatRequest) -> dict[str, Any]:
        normalized_mode = _normalize_audience_mode(req.audience_mode)
        if not req.message.strip():
            raise HTTPException(
                status_code=400,
                detail="Lütfen boş olmayan bir soru yazın.",
            )
        rate_limiter.check_and_record(_get_client_ip(request))
        return _chat_with_gemini(req, audience_mode=normalized_mode)

    return app


app = create_app()
