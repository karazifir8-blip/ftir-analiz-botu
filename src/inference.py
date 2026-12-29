"""Multi-format spectrum parser, single-spectrum inference, and multi-spectrum comparison.

Supports Excel (.xlsx, .xls), plain-text / instrument exports (.txt, .csv,
.tsv, .asc, .dpt including JASCO XYDATA and PerkinElmer #DATA), and JCAMP-DX
(.dx, .jdx), while cleanly rejecting unsupported binary instrument files
(.jws, .spa, etc.) with a clear Turkish error message.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import openpyxl
import xlrd
from scipy.signal import find_peaks, savgol_filter
from sklearn.metrics.pairwise import cosine_similarity

from src.binary_readers import BinarySpectrumError, parse_bruker_opus, parse_nicolet_spa
from src.harmonize import transmittance_to_absorbance
from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    SavitzkyGolayTransformer,
    VectorNormalizer,
    remove_co2_region,
    rubberband_baseline,
)
from src.utils import get_project_root, load_config


UNSUPPORTED_BINARY_EXTS = {
    ".jws",
    ".sp",
    ".spc",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".zip",
}

NATIVE_BINARY_EXTS = {".spa", ".0", ".1", ".2", ".opus"}


def _is_bruker_opus_ext(ext: str) -> bool:
    """Return True for Bruker OPUS extensions (.opus or numeric .0, .1, .0000, .0001...)."""
    e = (ext or "").lower()
    return e == ".opus" or bool(re.fullmatch(r"\.\d{1,4}", e))

BINARY_ERROR_MESSAGE_TR = (
    "Bu ikili cihaz formatı doğrudan okunamıyor; lütfen cihaz yazılımından "
    ".txt, .csv, .xlsx veya .dx olarak dışa aktarın."
)

UV_VIS_ERROR_MESSAGE_TR = (
    "Yüklenen dosya UV-Vis (nm) spektrumu gibi görünüyor; bu uygulama yalnızca "
    "orta-kızılötesi FTIR (400–4000 cm⁻¹) spektrumlarını analiz eder."
)

MAX_EXCEL_ROWS = 50_000
MAX_CONSECUTIVE_EMPTY_ROWS = 100
MAX_SPECTRUM_POINTS = 100_000
MAX_DISPLAY_GRID_POINTS = 5_000
MAX_BATCH_FILES = 50
MAX_BATCH_DISPLAY_POINTS = 1_500

_SUB_TABLE = str.maketrans("0123456789-", "₀₁₂₃₄₅₆₇₈₉₋")
_SUP_TABLE = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


class UnsupportedSpectrumFormatError(ValueError):
    """Raised when an uploaded file is an unsupported binary or non-FTIR format."""


class SpectrumParseError(ValueError):
    """Raised when a supported text/Excel/JCAMP file contains no valid spectral data."""


@dataclass
class ParsedUploadSpectrum:
    """Parsed spectrum normalized to ascending wavenumber and absorbance."""

    filename: str
    file_format: str
    wavenumbers: np.ndarray
    absorbance: np.ndarray
    y_unit_detected: str
    converted_to_absorbance: bool
    n_native_points: int
    metadata: dict[str, str]
    sheet_name: str | None = None
    repair_note: str | None = None


@dataclass
class ParsedGenericXY:
    """Generic 2-column numeric XY curve parsed without FTIR axis restrictions."""

    filename: str
    file_format: str
    x: np.ndarray
    y: np.ndarray
    n_points: int
    metadata: dict[str, str]
    sheet_name: str | None = None


def format_chemical_formula(text: str) -> str:
    """Convert RRUFF ``_n_`` / ``^q^`` and plain formula digits into Unicode subscripts.

    Example: ``Pb_5_(PO_4_)_3_Cl`` -> ``Pb₅(PO₄)₃Cl``, ``CaCO3`` -> ``CaCO₃``.
    """
    if not text:
        return ""
    s = text.replace("[box]", "□")
    s = re.sub(r"_([0-9.\-]+)_", lambda m: m.group(1).translate(_SUB_TABLE), s)
    s = re.sub(r"\^([0-9+\-]+)\^", lambda m: m.group(1).translate(_SUP_TABLE), s)

    def _sub_token(match: re.Match[str]) -> str:
        tok = match.group(0)
        # Keep pigment codes / catalog IDs like PY151, PW6, PR83, BLK6005 untouched
        if re.match(r"^(?:PY|PW|PR|PB|PG|PV|PO|BK|CI|[A-Z]{3,})\d+$", tok):
            return tok
        return re.sub(r"(?<=[A-Za-z\)])(\d+)", lambda d: d.group(1).translate(_SUB_TABLE), tok)

    return re.sub(r"\b[A-Za-z0-9\(\)·]+\b", _sub_token, s)


def _try_parse_locale_float(val: Any) -> float | None:
    """Parse float/int or localized string (comma or dot decimal) safely."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float, np.number)):
        f = float(val)
        return f if np.isfinite(f) else None
    if not isinstance(val, str):
        return None
    s = val.strip().replace("\u00a0", " ")
    if not s or any(ch.isspace() for ch in s):
        # Never merge space-separated pair strings such as "399.26 98.72" into one scalar
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") == 1:
            s = s.replace(",", ".")
        else:
            return None
    try:
        f = float(s)
        return f if np.isfinite(f) else None
    except ValueError:
        return None


def _detect_and_convert_y_unit(
    y_raw: np.ndarray,
    declared_y_unit: str = "",
) -> tuple[np.ndarray, str, bool]:
    """Detect %Transmittance vs Absorbance and convert %T to Absorbance safely."""
    y_arr = np.asarray(y_raw, dtype=np.float64)
    declared_up = (declared_y_unit or "").upper()
    if any(tok in declared_up for tok in ("TRANSMITTANCE", "%T", "TRANS")):
        # Safely clips baseline drift (>100% e.g. 101-105%T) and zero/negative values before log10
        return transmittance_to_absorbance(y_arr), "% Transmittance", True
    if "REFLECTANCE" in declared_up or "%R" in declared_up:
        return y_arr, (declared_y_unit.strip() or "Reflectance"), False
    if any(
        tok in declared_up
        for tok in (
            "ABSORBANCE",
            "ABS",
            "K-M",
            "KUBELKA",
            "EPSILON",
            "LOGARITHM",
            "EXTINCTION",
            "OPTICAL DENSITY",
        )
    ):
        label = declared_y_unit.strip() if (declared_y_unit and declared_y_unit.strip()) else "Absorbance"
        return y_arr, label, False

    y_min = float(np.min(y_arr))
    y_max = float(np.max(y_arr))
    y_med = float(np.median(y_arr))

    if 5.0 < y_max <= 135.0 and y_med > 5.0 and y_min >= -10.0:
        return transmittance_to_absorbance(y_arr), "% Transmittance (auto)", True

    if 0.65 < y_med <= 1.05 and y_min >= -0.05 and (y_med - y_min) > 2.0 * (y_max - y_med):
        abs_y = transmittance_to_absorbance(y_arr * 100.0)
        return abs_y, "Transmittance [0-1] (auto)", True

    return y_arr, "Absorbance (auto)", False


def _validate_mid_ir_axis(wn: np.ndarray, metadata: dict[str, str]) -> None:
    """Validate finite mid-IR range (100-15000 cm^-1) and point count before any heavy step."""
    if len(wn) < 20:
        raise SpectrumParseError(
            f"Yetersiz spektrum noktası ({len(wn)}); en az 20 dalga sayısı noktası gerekir."
        )
    if len(wn) > MAX_SPECTRUM_POINTS:
        raise SpectrumParseError(
            f"Spektrum nokta sayısı çok yüksek ({len(wn)}); en fazla {MAX_SPECTRUM_POINTS} nokta desteklenir."
        )
    if not np.all(np.isfinite(wn)):
        raise SpectrumParseError("Dalga sayısı ekseninde geçersiz (NaN/Sonsuz) değerler var.")

    joined = " ".join(metadata.values()).upper()
    x_unit = metadata.get("XUNITS", metadata.get("Horizontal axis", "")).upper()
    if "NANOMETER" in x_unit or "ULTRAVIOLET" in joined or "V-770" in joined:
        raise UnsupportedSpectrumFormatError(UV_VIS_ERROR_MESSAGE_TR)

    x_min = float(np.min(wn))
    x_max = float(np.max(wn))
    if x_min < 100.0 or x_max > 15_000.0 or (x_max - x_min) < 50.0:
        raise SpectrumParseError(
            f"Dalga sayısı aralığı geçerli FTIR sınırı (100–15000 cm⁻¹) dışında veya çok dar: "
            f"{x_min:.2f}–{x_max:.2f} cm⁻¹."
        )

    if x_max <= 1200.0 and x_min < 350.0:
        raise UnsupportedSpectrumFormatError(UV_VIS_ERROR_MESSAGE_TR)
    if len(np.unique(np.round(wn, 4))) < 20:
        raise SpectrumParseError("Yeterli sayıda benzersiz dalga sayısı noktası bulunamadı (< 20).")


def _repair_turkish_excel_scale(
    wn: np.ndarray,
    y_vals: np.ndarray,
    metadata: dict[str, str],
) -> tuple[np.ndarray, np.ndarray, str | None]:
    """Repair Turkish Excel thousands-separator 10^k inflation (e.g. 399.264912 -> 399264912)."""
    wn_arr = np.asarray(wn, dtype=np.float64).copy()
    y_arr = np.asarray(y_vals, dtype=np.float64).copy()

    repaired_k_x: int | None = None
    repaired_k_y: int | None = None

    abs_x = np.abs(wn_arr)
    large_x_mask = abs_x > 20_000.0
    if np.any(large_x_mask):
        sample_large_x = wn_arr[large_x_mask]
        best_score = (-1.0, -float("inf"))
        best_kx: int | None = None
        for k in range(3, 9):
            scaled = sample_large_x / (10.0 ** k)
            in_band = float(np.mean((scaled >= 200.0) & (scaled <= 5000.0)))
            if in_band < 0.70:
                continue
            med = float(np.median(scaled))
            score = (in_band, -abs(med - 2200.0) + (1.0 if k == 6 else 0.0))
            if score > best_score:
                best_score = score
                best_kx = k

        if best_kx is not None:
            factor_x = 10.0 ** best_kx
            for idx in np.where(large_x_mask)[0]:
                cand = wn_arr[idx] / factor_x
                if 150.0 <= cand <= 6000.0:
                    wn_arr[idx] = cand
                else:
                    # Mixed decimal precision on rare rows
                    for k_row in range(3, 9):
                        c_row = wn_arr[idx] / (10.0 ** k_row)
                        if 200.0 <= c_row <= 5000.0:
                            wn_arr[idx] = c_row
                            break
            repaired_k_x = best_kx

    # Check Y scaling (either co-inflated with X or millions-scale %T/Abs integers)
    abs_y = np.abs(y_arr)
    large_y_mask = abs_y > (500.0 if repaired_k_x is not None else 10_000.0)
    if np.any(large_y_mask):
        declared_up = (metadata.get("YUNITS", "") or "").upper()
        is_trans_declared = any(t in declared_up for t in ("%T", "TRANSMITTANCE", "TRANS"))
        is_abs_declared = any(t in declared_up for t in ("ABSORBANCE", "ABS", "KUBELKA"))

        sample_large_y = y_arr[large_y_mask]
        small_y = y_arr[~large_y_mask]
        target_med: float | None = float(np.median(small_y)) if len(small_y) >= 10 else None

        best_ky: int | None = None
        if repaired_k_x is not None:
            scaled_y_same = sample_large_y / (10.0 ** repaired_k_x)
            if float(np.mean((scaled_y_same >= -10.0) & (scaled_y_same <= 135.0))) >= 0.85:
                best_ky = repaired_k_x

        if best_ky is None:
            best_y_score = (-1.0, -float("inf"))
            for k in range(3, 9):
                scaled = sample_large_y / (10.0 ** k)
                if is_abs_declared:
                    in_rng = float(np.mean((scaled >= -0.5) & (scaled <= 6.0)))
                    med_err = abs(float(np.median(scaled)) - (target_med if target_med is not None else 0.5))
                elif is_trans_declared:
                    in_rng = float(np.mean((scaled >= -5.0) & (scaled <= 130.0)))
                    med_val = float(np.median(scaled))
                    in_rng = in_rng if med_val >= 5.0 else in_rng * 0.5
                    med_err = abs(med_val - (target_med if target_med is not None else 85.0))
                elif target_med is not None:
                    span = max(abs(target_med) * 0.8, 10.0)
                    in_rng = float(np.mean(np.abs(scaled - target_med) <= span))
                    med_err = abs(float(np.median(scaled)) - target_med)
                else:
                    in_rng = float(np.mean((scaled >= -5.0) & (scaled <= 130.0)))
                    med_val = float(np.median(scaled))
                    med_err = abs(med_val - 80.0) if med_val >= 1.0 else abs(med_val - 0.5) + 20.0
                if in_rng < 0.70:
                    continue
                score_y = (in_rng, -med_err + (0.5 if k == 6 else 0.0))
                if score_y > best_y_score:
                    best_y_score = score_y
                    best_ky = k

        if best_ky is not None:
            factor_y = 10.0 ** best_ky
            ref_med = target_med if target_med is not None else float(np.median(sample_large_y / factor_y))
            for idx in np.where(large_y_mask)[0]:
                cand = y_arr[idx] / factor_y
                if -10.0 <= cand <= 140.0 and (ref_med <= 5.0 or cand >= 0.02):
                    y_arr[idx] = cand
                else:
                    best_row_k = best_ky
                    best_row_diff = abs(cand - ref_med)
                    for k_row in range(3, 9):
                        c_row = y_arr[idx] / (10.0 ** k_row)
                        if -10.0 <= c_row <= 140.0 and abs(c_row - ref_med) < best_row_diff:
                            best_row_diff = abs(c_row - ref_med)
                            best_row_k = k_row
                    y_arr[idx] = y_arr[idx] / (10.0 ** best_row_k)
            repaired_k_y = best_ky

    repair_note = None
    if repaired_k_x is not None or repaired_k_y is not None:
        dominant_k = repaired_k_x or repaired_k_y or 6
        exp_sup = str(dominant_k).translate(_SUP_TABLE)
        repair_note = f"Türkçe Excel binlik ayırıcı kayması (×10{exp_sup}) otomatik düzeltildi."

    return wn_arr, y_arr, repair_note


_KELVIN_HDR_RE = re.compile(
    r"\bKELVIN\b|\b(?:TEMP(?:ERATURE|ERATÜR)?|SICAKLIK)\s*[\(\[/\s]K[\)\]]|\bT\s*[\(\[]K[\)\]]"
)


def _apply_header_unit_hints(header_text: str, metadata: dict[str, str]) -> None:
    """Populate YUNITS/XUNITS hints from human-readable spreadsheet or CSV header text."""
    row_up = header_text.upper()
    if "%T" in row_up or "TRANSMITTANCE" in row_up:
        metadata.setdefault("YUNITS", "% Transmittance")
    elif "ABSORBANCE" in row_up or "KUBELKA" in row_up or re.search(r"\bABS\b", row_up):
        metadata.setdefault("YUNITS", "Absorbance")
    if "NANOMETER" in row_up or "ULTRAVIOLET" in row_up or "V-770" in row_up:
        metadata.setdefault("XUNITS", "NANOMETERS")
    elif _KELVIN_HDR_RE.search(row_up):
        metadata.setdefault("XUNITS", "KELVIN")


def _parse_excel_header_metadata(rows: list[list[Any]]) -> dict[str, str]:
    """Extract YUNITS/XUNITS metadata tags from leading worksheet rows."""
    metadata: dict[str, str] = {}
    for row in rows[:40]:
        cells_txt = [str(v).strip() for v in row if v is not None and str(v).strip() != ""]
        if not cells_txt:
            continue
        for cell_txt in cells_txt:
            cleaned = cell_txt.rstrip(",;")
            if cleaned.startswith("##") and "=" in cleaned:
                k, v = cleaned[2:].split("=", 1)
                metadata.setdefault(k.strip().upper(), v.strip())
        _apply_header_unit_hints(" ".join(cells_txt), metadata)
    return metadata


def _select_xy_column_indices(
    headers: list[str],
    col_arrays: list[np.ndarray],
    prefer_domain: str | None = None,
) -> tuple[int, int]:
    """Select the most appropriate (X, Y) column indices for multi-column exports."""
    n_cols = len(col_arrays)
    if n_cols <= 2:
        return 0, min(1, n_cols - 1)

    hdrs_low = [(h or "").strip().lower() for h in headers]
    if len(hdrs_low) < n_cols:
        hdrs_low.extend([""] * (n_cols - len(hdrs_low)))

    index_cols: set[int] = set()
    for idx in range(n_cols):
        h = hdrs_low[idx]
        if h and re.search(r"^(?:index|idx|no\.?|#|id|point|row|sira|sıra)$", h):
            index_cols.add(idx)
            continue
        arr = col_arrays[idx]
        if idx == 0 and len(arr) >= 20 and np.all(np.isfinite(arr)):
            diffs = np.diff(arr)
            if np.all(np.abs(arr - np.round(arr)) < 1e-6) and np.allclose(diffs, 1.0, atol=1e-6):
                if arr[0] in (0.0, 1.0):
                    index_cols.add(idx)

    domain = (prefer_domain or "").strip().lower()
    domain_specs: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
        "dsc": (
            ("sample temp", "temp", "sıcaklık", "sicaklik", "°c", "celsius", "kelvin", "t(", "ts", "tr"),
            ("heatflow", "heat flow", "dsc", "mw", "w/g", "ısı", "isi", "flux", "value"),
        ),
        "tga": (
            ("sample temp", "temp", "sıcaklık", "sicaklik", "°c", "celsius", "kelvin", "t(", "ts", "tr"),
            ("unsubtracted weight", "weight", "mass", "tg", "kütle", "kutle", "mg", "%", "value"),
        ),
        "chromatography": (
            ("time", "rt", "retention", "min", "dk", "sec", "süre", "sure"),
            ("measured", "signal", "intensity", "absorbance", "mau", "uv", "fid", "response", "detector"),
        ),
        "uvvis": (
            ("wavelength", "nm", "lambda", "wl", "dalga"),
            ("absorbance", "abs", "transmittance", "%t", "intensity", "epsilon"),
        ),
        "xrd": (
            ("2theta", "2-theta", "2_theta", "theta", "angle", "deg"),
            ("intensity", "counts", "cps", "signal", "şiddet", "siddet"),
        ),
        "ftir": (
            ("wavenumber", "cm-1", "cm^-1", "freq", "dalga"),
            ("absorbance", "transmittance", "%t", "intensity", "reflectance"),
        ),
    }

    def _find_best_col(patterns: tuple[str, ...], exclude: set[int]) -> int | None:
        best_idx: int | None = None
        best_rank = len(patterns) + 1
        for c_idx in range(n_cols):
            if c_idx in exclude:
                continue
            h = hdrs_low[c_idx]
            if not h:
                continue
            for p_rank, pat in enumerate(patterns):
                if pat in ("ts", "tr"):
                    matched = bool(re.search(rf"\b{pat}\b", h))
                else:
                    matched = pat in h
                if matched and p_rank < best_rank:
                    best_rank = p_rank
                    best_idx = c_idx
                    break
        return best_idx

    if domain in domain_specs:
        x_pats, y_pats = domain_specs[domain]
        xi = _find_best_col(x_pats, index_cols)
        if xi is not None:
            y_exclude = set(index_cols) | {xi}
            if domain in {"tga", "dsc"}:
                for c_idx in range(n_cols):
                    if c_idx not in y_exclude and re.search(
                        r"\btime\b|\bsüre\b|\bsure\b|\bbaseline\b|\bpurge\b|\bflow\b|\bt\b",
                        hdrs_low[c_idx],
                    ):
                        # Exclude baseline/purge/time columns unless nothing else matches
                        if "weight" not in hdrs_low[c_idx] or "baseline" in hdrs_low[c_idx]:
                            y_exclude.add(c_idx)
                    # Also exclude near-constant zero columns (e.g. PerkinElmer Baseline Weight = 0)
                    elif c_idx not in y_exclude and float(np.ptp(col_arrays[c_idx])) <= 1e-9:
                        y_exclude.add(c_idx)
            yi = _find_best_col(y_pats, y_exclude)
            if yi is None and domain in {"tga", "dsc"}:
                yi = _find_best_col(y_pats, set(index_cols) | {xi})
            if yi is not None:
                return xi, yi
            # Pick first remaining non-index, non-time column for Y
            for c_idx in range(n_cols):
                if c_idx not in y_exclude:
                    return xi, c_idx
            for c_idx in range(n_cols):
                if c_idx not in index_cols and c_idx != xi:
                    return xi, c_idx

    # Even without explicit domain, try any unambiguous header pair (preferring non-index columns)
    if any(hdrs_low):
        for try_dom in ("tga", "dsc", "chromatography", "uvvis", "xrd", "ftir"):
            x_pats, y_pats = domain_specs[try_dom]
            xi = _find_best_col(x_pats, index_cols)
            if xi is not None:
                yi = _find_best_col(y_pats, set(index_cols) | {xi})
                if yi is not None:
                    return xi, yi

    avail = [i for i in range(n_cols) if i not in index_cols]
    if len(avail) >= 2:
        return avail[0], avail[1]
    return 0, 1


def _split_header_aligned_to_data(header_line: str, sample_data_line: str, delim: str, expected_cols: int) -> list[str]:
    """Split a table header line into ``expected_cols`` names, handling fixed-width exports."""
    if delim in ("\t", ";", ","):
        parts = [p.strip() for p in header_line.split(delim)]
        if len(parts) == expected_cols:
            return parts
        parts_ne = [p for p in parts if p]
        if len(parts_ne) == expected_cols:
            return parts_ne

    ws_parts = [p.strip() for p in re.split(r"\s{2,}", header_line.strip()) if p.strip()]
    if len(ws_parts) == expected_cols:
        return ws_parts

    ws_single = [p.strip() for p in header_line.strip().split() if p.strip()]
    if len(ws_single) == expected_cols:
        return ws_single

    # Fixed-width alignment: use the start character offset of each numeric token in sample_data_line
    spans = [m.start() for m in re.finditer(r"\S+", sample_data_line)]
    if len(spans) == expected_cols and len(header_line) >= spans[-1]:
        names: list[str] = []
        for idx, start in enumerate(spans):
            # Look slightly left if header token starts before the number column (right-aligned numbers)
            if idx == 0:
                seg_start = 0
            else:
                seg_start = start
            seg_end = spans[idx + 1] if idx + 1 < expected_cols else len(header_line)
            names.append(header_line[seg_start:seg_end].strip())
        if len(names) == expected_cols and all(names):
            return names

    # Smart fallback for headers like "Index Time(s)       Sample Temperature(°C) HeatFlow(mW)"
    tokens = re.findall(
        r"(?:Sample\s+Temperature|Heat\s*Flow|HeatFlow|Weight|Mass|Index|Time|Temp(?:erature)?)\s*(?:\([^)]*\))?|\S+",
        header_line.strip(),
        flags=re.IGNORECASE,
    )
    if len(tokens) == expected_cols:
        return [t.strip() for t in tokens]

    return ws_single[:expected_cols]


def _extract_xy_from_rows(
    rows: list[list[Any]],
    prefer_domain: str | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract (X, Y) from either 2+ numeric columns OR 1 delimited text column."""
    if not rows:
        raise SpectrumParseError("Excel çalışma sayfası boş.")

    max_cols = max((len(r) for r in rows), default=0)
    if max_cols == 0:
        raise SpectrumParseError("Excel çalışma sayfasında veri bulunamadı.")

    col_numeric_rows: list[set[int]] = [set() for _ in range(max_cols)]
    parsed_grid: list[list[float | None]] = []

    for r_idx, row in enumerate(rows):
        parsed_row: list[float | None] = []
        for c_idx in range(max_cols):
            val = row[c_idx] if c_idx < len(row) else None
            num = _try_parse_locale_float(val)
            parsed_row.append(num)
            if num is not None:
                col_numeric_rows[c_idx].add(r_idx)
        parsed_grid.append(parsed_row)

    # Strategy 1: Header-aware selection when >= 3 numeric columns exist and domain/headers hint
    numeric_cols = [c for c in range(max_cols) if len(col_numeric_rows[c]) >= 20]
    if len(numeric_cols) >= 3:
        common_rows = sorted(set.intersection(*(col_numeric_rows[c] for c in numeric_cols)))
        if len(common_rows) >= 20:
            first_data_row = common_rows[0]
            headers_for_cols: list[str] = [""] * len(numeric_cols)
            for hr_idx in range(first_data_row - 1, max(-1, first_data_row - 5), -1):
                hr = rows[hr_idx]
                txt_cells = [str(hr[c]).strip() if c < len(hr) and hr[c] is not None else "" for c in numeric_cols]
                if sum(1 for t in txt_cells if t and _try_parse_locale_float(t) is None) >= 2:
                    headers_for_cols = txt_cells
                    break
            col_arrays = [
                np.asarray([parsed_grid[r][c] for r in common_rows], dtype=np.float64)
                for c in numeric_cols
            ]
            xi_loc, yi_loc = _select_xy_column_indices(headers_for_cols, col_arrays, prefer_domain=prefer_domain)
            return col_arrays[xi_loc], col_arrays[yi_loc]

    # Strategy 2: Standard 2 separate numeric columns
    best_pair: tuple[int, int] | None = None
    best_pair_count = 0
    for c1 in range(max_cols):
        if len(col_numeric_rows[c1]) < 20:
            continue
        for c2 in range(c1 + 1, max_cols):
            common_cnt = len(col_numeric_rows[c1] & col_numeric_rows[c2])
            if common_cnt >= 20 and common_cnt > best_pair_count:
                best_pair = (c1, c2)
                best_pair_count = common_cnt

    if best_pair is not None:
        c1, c2 = best_pair
        xs, ys = [], []
        for r_idx in sorted(col_numeric_rows[c1] & col_numeric_rows[c2]):
            v1 = parsed_grid[r_idx][c1]
            v2 = parsed_grid[r_idx][c2]
            if v1 is not None and v2 is not None:
                xs.append(v1)
                ys.append(v2)
        return np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64)

    # Strategy 3: Single-column text with two space/tab/semicolon/comma separated values per cell
    best_single_xy: tuple[list[float], list[float]] | None = None
    for c_idx in range(max_cols):
        c_xs: list[float] = []
        c_ys: list[float] = []
        for row in rows:
            val = row[c_idx] if c_idx < len(row) else None
            if not isinstance(val, str):
                continue
            pair = _parse_two_floats_from_line(val)
            if pair is not None:
                c_xs.append(pair[0])
                c_ys.append(pair[1])
        if len(c_xs) >= 20 and (best_single_xy is None or len(c_xs) > len(best_single_xy[0])):
            best_single_xy = (c_xs, c_ys)

    if best_single_xy is not None:
        return (
            np.asarray(best_single_xy[0], dtype=np.float64),
            np.asarray(best_single_xy[1], dtype=np.float64),
        )

    raise SpectrumParseError(
        "Excel dosyasında geçerli (X, Y) veri sütun(lar)ı bulunamadı."
    )


def _read_excel_sheets_bounded(file_bytes: bytes, ext: str) -> list[tuple[str, list[list[Any]]]]:
    """Read worksheets safely with row and consecutive-empty-row caps to avoid UI freezes."""
    sheets: list[tuple[str, list[list[Any]]]] = []

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        try:
            for ws in wb.worksheets:
                rows: list[list[Any]] = []
                empty_streak = 0
                for r_idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if r_idx >= MAX_EXCEL_ROWS:
                        break
                    row_list = list(row)
                    if not any(v is not None and str(v).strip() != "" for v in row_list):
                        empty_streak += 1
                        if empty_streak >= MAX_CONSECUTIVE_EMPTY_ROWS:
                            break
                        continue
                    empty_streak = 0
                    rows.append(row_list)
                sheets.append((ws.title, rows))
        finally:
            wb.close()
    elif ext == ".xls":
        wb_xls = xlrd.open_workbook(file_contents=file_bytes)
        for ws_xls in wb_xls.sheets():
            rows = []
            empty_streak = 0
            limit = min(ws_xls.nrows, MAX_EXCEL_ROWS)
            for r_idx in range(limit):
                row_list = ws_xls.row_values(r_idx)
                if not any(v is not None and str(v).strip() != "" for v in row_list):
                    empty_streak += 1
                    if empty_streak >= MAX_CONSECUTIVE_EMPTY_ROWS:
                        break
                    continue
                empty_streak = 0
                rows.append(row_list)
            sheets.append((ws_xls.name, rows))
    else:
        raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)

    return sheets


def inspect_excel_sheets(file_bytes: bytes, filename: str) -> list[str]:
    """Return worksheet names for ``.xlsx`` / ``.xls`` uploads, or ``[]`` for other formats."""
    ext = Path(filename or "").suffix.lower()
    if ext not in {".xlsx", ".xls"}:
        return []
    if not file_bytes:
        raise SpectrumParseError("Yüklenen Excel dosyası boş.")

    if ext == ".xlsx":
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
            try:
                return [str(name) for name in wb.sheetnames]
            finally:
                wb.close()
        except Exception as exc:
            raise SpectrumParseError(f"Excel (.xlsx) sayfaları okunamadı: {exc}") from exc

    try:
        wb_xls = xlrd.open_workbook(file_contents=file_bytes)
        return [str(name) for name in wb_xls.sheet_names()]
    except Exception as exc:
        raise SpectrumParseError(f"Excel (.xls) sayfaları okunamadı: {exc}") from exc


def _parse_excel(
    file_bytes: bytes,
    ext: str,
    sheet_name: str | None = None,
) -> tuple[np.ndarray, np.ndarray, dict[str, str], str | None, str | None]:
    """Scan Excel worksheets (or a specific ``sheet_name``) and return clean FTIR XY."""
    sheet_list = _read_excel_sheets_bounded(file_bytes, ext)
    if not sheet_list:
        raise SpectrumParseError("Excel dosyasında okunabilir sayfa bulunamadı.")

    if sheet_name is not None and sheet_name.strip():
        target = sheet_name.strip()
        matched = [(s_n, rows) for s_n, rows in sheet_list if s_n == target]
        if not matched:
            avail = ", ".join(s_n for s_n, _ in sheet_list)
            raise SpectrumParseError(
                f"Seçilen Excel sayfası ('{target}') bulunamadı. Mevcut sayfalar: {avail}"
            )
        s_n, rows = matched[0]
        if not rows:
            raise SpectrumParseError(f"'{s_n}' sayfası boş.")
        sheet_meta = _parse_excel_header_metadata(rows)
        wn_raw, y_raw = _extract_xy_from_rows(rows)
        wn_rep, y_rep, repair_note = _repair_turkish_excel_scale(wn_raw, y_raw, sheet_meta)
        finite_mask = np.isfinite(wn_rep) & np.isfinite(y_rep)
        wn_rep = wn_rep[finite_mask]
        y_rep = y_rep[finite_mask]
        if len(wn_rep) > 1 and wn_rep[0] > wn_rep[-1]:
            order = np.argsort(wn_rep)
            wn_rep = wn_rep[order]
            y_rep = y_rep[order]
        _validate_mid_ir_axis(wn_rep, sheet_meta)
        return wn_rep, y_rep, sheet_meta, s_n, repair_note

    best_candidate: tuple[tuple[int, float, int], np.ndarray, np.ndarray, dict[str, str], str, str | None] | None = None
    last_error: Exception | None = None

    for s_n, rows in sheet_list:
        if not rows:
            continue
        sheet_meta = _parse_excel_header_metadata(rows)
        try:
            wn_raw, y_raw = _extract_xy_from_rows(rows)
            wn_rep, y_rep, repair_note = _repair_turkish_excel_scale(wn_raw, y_raw, sheet_meta)
            finite_mask = np.isfinite(wn_rep) & np.isfinite(y_rep)
            wn_rep = wn_rep[finite_mask]
            y_rep = y_rep[finite_mask]
            if len(wn_rep) > 1 and wn_rep[0] > wn_rep[-1]:
                order = np.argsort(wn_rep)
                wn_rep = wn_rep[order]
                y_rep = y_rep[order]
            _validate_mid_ir_axis(wn_rep, sheet_meta)
        except UnsupportedSpectrumFormatError as exc:
            last_error = exc
            continue
        except SpectrumParseError as exc:
            last_error = exc
            continue

        clean_bonus = 1 if repair_note is None else 0
        coverage = float(min(wn_rep[-1] - wn_rep[0], 4000.0))
        score = (clean_bonus, round(coverage, 1), len(wn_rep))
        if best_candidate is None or score > best_candidate[0]:
            best_candidate = (score, wn_rep, y_rep, sheet_meta, s_n, repair_note)

    if best_candidate is None:
        if last_error is not None:
            raise last_error
        raise SpectrumParseError("Excel çalışma sayfalarında geçerli FTIR spektrumu bulunamadı.")

    _, wn_ok, y_ok, meta_ok, chosen_sheet, repair_note = best_candidate
    return wn_ok, y_ok, meta_ok, chosen_sheet, repair_note


def _parse_jcamp_bytes(file_bytes: bytes) -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    """Parse JCAMP-DX (.dx / .jdx) supporting AFFN (X++(Y..Y)), ##XYPOINTS, and ##DATA TABLE."""
    text = file_bytes.decode("utf-8", errors="replace")
    header: dict[str, str] = {}
    xy_lines: list[str] = []
    in_xy = False
    xy_mode = ""

    for raw_line in text.splitlines():
        # Strip JCAMP inline comments ($$ ...)
        cleaned = raw_line.split("$$", 1)[0].strip()
        if not cleaned:
            continue
        if cleaned.startswith("##"):
            up = cleaned.upper()
            if (
                up.startswith("##XYDATA=")
                or up.startswith("##XYPOINTS=")
                or up.startswith("##DATA TABLE=")
                or up.startswith("##PEAK TABLE=")
            ):
                key_name, rhs = cleaned[2:].split("=", 1)
                rhs_s = rhs.strip()
                xy_mode = (
                    rhs_s
                    if rhs_s
                    else ("(XY..XY)" if ("XYPOINTS" in key_name.upper() or "PEAK TABLE" in key_name.upper()) else "(X++(Y..Y))")
                )
                header[key_name.strip().upper()] = xy_mode
                in_xy = True
                continue
            if up.startswith("##END="):
                in_xy = False
                continue
            if in_xy:
                in_xy = False
            if "=" in cleaned:
                k, v = cleaned[2:].split("=", 1)
                header[k.strip().upper()] = v.strip()
        elif in_xy:
            xy_lines.append(cleaned)

    if not xy_lines:
        raise SpectrumParseError("JCAMP-DX dosyasında ##XYDATA veya ##XYPOINTS bloğu bulunamadı.")

    x_factor = _try_parse_locale_float(header.get("XFACTOR", "1.0")) or 1.0
    y_factor = _try_parse_locale_float(header.get("YFACTOR", "1.0")) or 1.0
    delta_x_hdr = _try_parse_locale_float(header.get("DELTAX"))
    if delta_x_hdr is not None:
        delta_x = delta_x_hdr
    else:
        first_x = _try_parse_locale_float(header.get("FIRSTX"))
        last_x = _try_parse_locale_float(header.get("LASTX"))
        n_pts = _try_parse_locale_float(header.get("NPOINTS"))
        if first_x is not None and last_x is not None and n_pts is not None and n_pts > 1:
            delta_x = (last_x - first_x) / (n_pts - 1.0)
        else:
            delta_x = 1.0

    xs: list[float] = []
    ys: list[float] = []

    if "XY..XY" in xy_mode.upper():
        for line in xy_lines:
            # Handle semicolon-separated pairs as well as comma/tab/whitespace pairs per line
            chunks = line.split(";") if ";" in line else [line]
            for chunk in chunks:
                parts = [p for p in re.split(r"[,\t\s]+", chunk.strip()) if p]
                vals = [v for p in parts if (v := _try_parse_locale_float(p)) is not None]
                for i in range(0, len(vals) - 1, 2):
                    xs.append(vals[i] * x_factor)
                    ys.append(vals[i + 1] * y_factor)
    else:
        for line in xy_lines:
            if re.search(r"[A-Za-z%@]", line) and not re.search(r"\d[eE][+-]?\d", line):
                raise SpectrumParseError(
                    "Sıkıştırılmış JCAMP-DX (SQZ/DIF/DUP) formatı henüz desteklenmiyor; lütfen AFFN .dx veya .csv/.txt yükleyin."
                )
            nums = line.split()
            if len(nums) < 2:
                continue
            x0 = _try_parse_locale_float(nums[0])
            if x0 is None:
                continue
            x_start = x0 * x_factor
            for offset, tok in enumerate(nums[1:]):
                yv = _try_parse_locale_float(tok)
                if yv is not None:
                    xs.append(x_start + offset * delta_x)
                    ys.append(yv * y_factor)

    if not xs:
        raise SpectrumParseError("JCAMP-DX veri bloğundan geçerli sayısal nokta okunamadı.")

    return np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64), header


def _parse_two_floats_from_line(line: str) -> tuple[float, float] | None:
    """Auto-detect delimiter (tab, semicolon, whitespace, comma) and decimal separator."""
    s = line.strip()
    if not s or s.startswith("#") or s.startswith("["):
        return None

    for sep in ("\t", ";"):
        if sep in s:
            parts = [p.strip() for p in s.split(sep) if p.strip()]
            if len(parts) >= 2:
                x_v = _try_parse_locale_float(parts[0])
                y_v = _try_parse_locale_float(parts[1])
                if x_v is not None and y_v is not None:
                    return x_v, y_v
            return None

    ws_parts = re.split(r"\s+", s)
    if len(ws_parts) >= 2:
        p0 = ws_parts[0].rstrip(",")
        p1 = ws_parts[1].rstrip(",")
        x_v = _try_parse_locale_float(p0)
        y_v = _try_parse_locale_float(p1)
        if x_v is not None and y_v is not None:
            return x_v, y_v

    if "," in s:
        c_parts = [p.strip() for p in s.split(",") if p.strip()]
        if len(c_parts) == 2:
            x_v = _try_parse_locale_float(c_parts[0])
            y_v = _try_parse_locale_float(c_parts[1])
            if x_v is not None and y_v is not None:
                return x_v, y_v

    return None


def _decode_text_bytes(raw_bytes: bytes) -> str:
    """Decode text bytes cleanly (rejecting unexpected binary streams)."""
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        return raw_bytes.decode("utf-16", errors="replace")
    if b"\x00" in raw_bytes[:1024]:
        raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("latin1", errors="replace")


def _parse_numeric_row_tokens(line: str) -> tuple[str, list[float]] | None:
    """Detect row delimiter and parse all numeric columns on a data line.

    Carefully preserves whitespace/tab-delimited comma-decimal scientific values
    such as ``1     0E+0     1,708868E+1     3,363205E-1``.
    """
    s = line.strip()
    if not s or s.startswith("#") or s.startswith("["):
        return None

    for sep in ("\t", ";"):
        if sep in s:
            parts = [p.strip() for p in s.split(sep) if p.strip()]
            if len(parts) >= 2:
                vals = [_try_parse_locale_float(p) for p in parts]
                if all(v is not None for v in vals):
                    return sep, [float(v) for v in vals if v is not None]
            return None

    ws_parts = re.split(r"\s+", s)
    if len(ws_parts) >= 2:
        vals_ws = [_try_parse_locale_float(p.rstrip(",")) for p in ws_parts]
        if all(v is not None for v in vals_ws):
            return "ws", [float(v) for v in vals_ws if v is not None]

    if "," in s:
        c_parts = [p.strip() for p in s.split(",") if p.strip()]
        if len(c_parts) >= 2:
            vals_c = [_try_parse_locale_float(p) for p in c_parts]
            if all(v is not None for v in vals_c):
                return ",", [float(v) for v in vals_c if v is not None]

    return None


def _parse_plain_text(
    file_bytes: bytes,
    prefer_domain: str | None = None,
) -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    """Parse JASCO .txt, PerkinElmer .asc, RRUFF .txt, Bruker .dpt, CSV, TSV, and multi-column exports."""
    text = _decode_text_bytes(file_bytes)
    lines = text.splitlines()

    metadata: dict[str, str] = {}
    has_xydata_tag = any(l.strip() == "XYDATA" for l in lines[:40])
    has_pe_data_tag = any(l.strip() == "#DATA" for l in lines[:60])

    if has_xydata_tag or has_pe_data_tag:
        xs: list[float] = []
        ys: list[float] = []
        in_block = False
        in_pe_gr = False
        for line in lines:
            s = line.strip()
            if not s:
                if has_xydata_tag and in_block and xs:
                    in_block = False
                continue
            if has_xydata_tag:
                if s == "XYDATA":
                    in_block = True
                    continue
                if s.startswith("#####") or s.startswith("["):
                    in_block = False
                    continue
                if not in_block:
                    if "\t" in line:
                        k, v = line.split("\t", 1)
                        metadata[k.strip()] = v.strip()
                    continue
            else:
                if s == "#GR":
                    in_pe_gr = True
                    continue
                if s == "#DATA":
                    in_pe_gr = False
                    in_block = True
                    continue
                if in_pe_gr:
                    if s.upper() in {"%T", "A", "ABS"}:
                        metadata["YUNITS"] = "% Transmittance" if "%T" in s.upper() else "Absorbance"
                    elif "CM" in s.upper():
                        metadata["XUNITS"] = s
                    continue
                if not in_block:
                    continue
            pair = _parse_two_floats_from_line(line)
            if pair is not None:
                xs.append(pair[0])
                ys.append(pair[1])
        if not xs:
            raise SpectrumParseError("Metin dosyasından geçerli (X, Y) sayısal veri çifti okunamadı.")
        return np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64), metadata

    # General multi-column or 2-column delimited text parser
    # Supports TA Instruments (Sig1..SigN + StartOfData), PerkinElmer Pyris 2-row headers,
    # and Mettler Toledo STARe (header + [unit] row).
    sig_headers: list[str] = []
    seen_start_of_data = False
    recent_header_lines: list[str] = []
    by_shape: dict[tuple[str, int], list[list[float]]] = {}
    first_ctx_by_shape: dict[tuple[str, int], tuple[list[str], str]] = {}

    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("##") and "=" in s:
            k, v = s[2:].split("=", 1)
            metadata[k.strip()] = v.strip()
            continue

        if not seen_start_of_data:
            sig_m = re.match(r"^Sig(\d+)\t(.+)$", s, flags=re.IGNORECASE)
            if sig_m:
                sig_headers.append(sig_m.group(2).strip())
                continue
            if s.lower() == "startofdata":
                seen_start_of_data = True
                recent_header_lines = []
                continue

        parsed_row = _parse_numeric_row_tokens(line)
        if parsed_row is not None:
            delim, vals = parsed_row
            key = (delim, len(vals))
            if key not in by_shape:
                by_shape[key] = []
                first_ctx_by_shape[key] = (list(recent_header_lines[-3:]), line)
            by_shape[key].append(vals)
        elif not s.startswith("#"):
            # Keep bracketed unit rows (e.g. "[s] [°C] [mg]") only if they look like unit labels
            is_unit_bracket = s.startswith("[") and any(u in s.lower() for u in ("[s]", "[mg]", "[%]", "[°c]", "c]", "[mw]", "[min]"))
            if is_unit_bracket or (not s.startswith("[") and any(ch.isalpha() for ch in s)):
                recent_header_lines.append(line)
                if len(recent_header_lines) > 6:
                    recent_header_lines.pop(0)

    if not by_shape:
        raise SpectrumParseError("Metin dosyasından geçerli (X, Y) sayısal veri çifti okunamadı.")

    # Choose dominant (delimiter, column_count) table with the most rows
    best_key = max(by_shape.keys(), key=lambda k: (len(by_shape[k]), k[1]))
    delim, n_cols = best_key
    data_rows = by_shape[best_key]
    mat = np.asarray(data_rows, dtype=np.float64)

    if n_cols == 2:
        return mat[:, 0], mat[:, 1], metadata

    hdr_history, sample_data_line = first_ctx_by_shape[best_key]
    headers: list[str] = [""] * n_cols
    hdr_label_used = False

    if sig_headers and len(sig_headers) == n_cols:
        headers = sig_headers
        hdr_label_used = True
    elif hdr_history:
        # Handle PerkinElmer Pyris 2-line tab header (preserving leading empty tab stripped by data row)
        if delim == "\t":
            tab_rows: list[list[str]] = []
            for hl in hdr_history:
                raw_parts = [p.strip() for p in hl.split("\t")]
                # Drop single leading empty cell if data line also starts with tab
                if raw_parts and raw_parts[0] == "" and len(raw_parts) == n_cols + 1:
                    raw_parts = raw_parts[1:]
                elif hl.lstrip() != hl and len(raw_parts) == n_cols + 1 and raw_parts[0] == "":
                    raw_parts = raw_parts[1:]
                if len(raw_parts) == n_cols:
                    tab_rows.append(raw_parts)
            if tab_rows:
                headers = [
                    " ".join(r[c] for r in tab_rows if r[c]).strip()
                    for c in range(n_cols)
                ]
                hdr_label_used = any(headers)

        if not hdr_label_used:
            # Prefer the header line immediately above any bracketed unit row (e.g. Mettler Toledo STARe)
            candidate_line = hdr_history[-1]
            if len(hdr_history) >= 2 and "[" in candidate_line and any(
                u in candidate_line.lower() for u in ("[s]", "[mg]", "[%]", "c]", "[mw]", "[min]")
            ):
                candidate_line = hdr_history[-2]
            headers = _split_header_aligned_to_data(candidate_line, sample_data_line, delim, n_cols)
            hdr_label_used = any(headers)

    col_arrays = [mat[:, c] for c in range(n_cols)]
    xi, yi = _select_xy_column_indices(headers, col_arrays, prefer_domain=prefer_domain)
    if hdr_label_used and xi < len(headers) and yi < len(headers) and headers[xi] and headers[yi]:
        metadata["SELECTED_COLUMNS"] = f"{headers[xi]} vs {headers[yi]}"
        _apply_header_unit_hints(headers[xi] + " " + headers[yi], metadata)
    return col_arrays[xi], col_arrays[yi], metadata


def parse_generic_xy(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    prefer_domain: str | None = None,
    sort_x: bool = True,
) -> ParsedGenericXY:
    """General-purpose XY curve parser for UV-Vis, XRD, TGA/DSC, and HPLC/GC uploads.

    Reuses Excel, text/CSV/TSV/ASC/DPT, binary (.spa / Bruker OPUS), and JCAMP-DX readers
    without applying FTIR mid-IR axis restrictions, enforcing header-aware multi-column
    selection, NaN/Inf cleanup, ascending X order, Turkish decimal support, and the
    100,000-point cap.
    """
    if not file_bytes:
        raise SpectrumParseError("Yüklenen dosya boş.")

    ext = Path(filename or "data.txt").suffix.lower()
    if ext in UNSUPPORTED_BINARY_EXTS:
        raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)

    chosen_sheet: str | None = None
    metadata: dict[str, str] = {}

    if ext in {".xlsx", ".xls"}:
        sheet_list = _read_excel_sheets_bounded(file_bytes, ext)
        if not sheet_list:
            raise SpectrumParseError("Excel dosyasında okunabilir sayfa bulunamadı.")
        if sheet_name is not None and sheet_name.strip():
            target = sheet_name.strip()
            matched = [(s_n, rows) for s_n, rows in sheet_list if s_n == target]
            if not matched:
                avail = ", ".join(s_n for s_n, _ in sheet_list)
                raise SpectrumParseError(
                    f"Seçilen Excel sayfası ('{target}') bulunamadı. Mevcut sayfalar: {avail}"
                )
            sheet_list = matched

        best: tuple[int, np.ndarray, np.ndarray, dict[str, str], str] | None = None
        last_err: Exception | None = None
        for s_n, rows in sheet_list:
            if not rows:
                continue
            try:
                meta_s = _parse_excel_header_metadata(rows)
                xs_s, ys_s = _extract_xy_from_rows(rows, prefer_domain=prefer_domain)
                mask = np.isfinite(xs_s) & np.isfinite(ys_s)
                xs_s, ys_s = xs_s[mask], ys_s[mask]
                if len(xs_s) < 20:
                    raise SpectrumParseError(f"'{s_n}' sayfasında en az 20 sayısal nokta bulunamadı.")
                if best is None or len(xs_s) > best[0]:
                    best = (len(xs_s), xs_s, ys_s, meta_s, s_n)
            except SpectrumParseError as exc:
                last_err = exc
                continue
        if best is None:
            raise (last_err or SpectrumParseError("Excel dosyasında geçerli X–Y veri sütunu bulunamadı."))
        _, x_raw, y_raw, metadata, chosen_sheet = best
        fmt = f"excel ({ext})"
    elif ext == ".spa":
        try:
            x_raw, y_raw, metadata = parse_nicolet_spa(file_bytes, filename)
        except BinarySpectrumError as exc:
            raise UnsupportedSpectrumFormatError(str(exc)) from exc
        fmt = "thermo-spa (.spa)"
    elif _is_bruker_opus_ext(ext):
        try:
            x_raw, y_raw, metadata = parse_bruker_opus(file_bytes, filename)
        except BinarySpectrumError as exc:
            raise UnsupportedSpectrumFormatError(str(exc)) from exc
        fmt = f"bruker-opus ({ext})"
    elif ext in {".dx", ".jdx"}:
        x_raw, y_raw, metadata = _parse_jcamp_bytes(file_bytes)
        fmt = f"jcamp-dx ({ext})"
    elif ext in {".txt", ".csv", ".tsv", ".asc", ".dpt", ".xy", ".xye", ".dat", ""}:
        x_raw, y_raw, metadata = _parse_plain_text(file_bytes, prefer_domain=prefer_domain)
        for line in _decode_text_bytes(file_bytes[:8192]).splitlines()[:30]:
            _apply_header_unit_hints(line, metadata)
        fmt = f"text ({ext or '.txt'})"
    else:
        if b"\x00" in file_bytes[:1024]:
            raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)
        x_raw, y_raw, metadata = _parse_plain_text(file_bytes, prefer_domain=prefer_domain)
        for line in _decode_text_bytes(file_bytes[:8192]).splitlines()[:30]:
            _apply_header_unit_hints(line, metadata)
        fmt = f"text ({ext})"

    finite_mask = np.isfinite(x_raw) & np.isfinite(y_raw)
    x_clean = np.asarray(x_raw[finite_mask], dtype=np.float64)
    y_clean = np.asarray(y_raw[finite_mask], dtype=np.float64)

    if len(x_clean) < 20:
        raise SpectrumParseError(f"Yetersiz veri noktası ({len(x_clean)}); en az 20 geçerli nokta gerekir.")
    if len(x_clean) > MAX_SPECTRUM_POINTS:
        raise SpectrumParseError(
            f"Nokta sayısı çok yüksek ({len(x_clean)}); en fazla {MAX_SPECTRUM_POINTS} nokta desteklenir."
        )

    if sort_x and (x_clean[0] > x_clean[-1] or not np.all(np.diff(x_clean) >= 0)):
        order = np.argsort(x_clean, kind="mergesort")
        x_clean = x_clean[order]
        y_clean = y_clean[order]

    return ParsedGenericXY(
        filename=filename,
        file_format=fmt,
        x=x_clean,
        y=y_clean,
        n_points=int(len(x_clean)),
        metadata=metadata,
        sheet_name=chosen_sheet,
    )


def parse_uploaded_spectrum(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
) -> ParsedUploadSpectrum:
    """Universal FTIR spectrum parser supporting Excel, text/CSV/ASC/DPT, .spa, OPUS, and JCAMP-DX."""
    if not file_bytes:
        raise SpectrumParseError("Yüklenen dosya boş.")

    ext = Path(filename).suffix.lower()
    if ext in UNSUPPORTED_BINARY_EXTS:
        raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)

    if ext in {".xlsx", ".xls"}:
        wn_raw, y_raw, metadata, chosen_sheet, repair_note = _parse_excel(
            file_bytes, ext, sheet_name=sheet_name
        )
        fmt = f"excel ({ext})"
    elif ext == ".spa":
        try:
            wn_raw, y_raw, metadata = parse_nicolet_spa(file_bytes, filename)
        except BinarySpectrumError as exc:
            raise UnsupportedSpectrumFormatError(str(exc)) from exc
        fmt = "thermo-spa (.spa)"
        chosen_sheet, repair_note = None, None
    elif _is_bruker_opus_ext(ext):
        try:
            wn_raw, y_raw, metadata = parse_bruker_opus(file_bytes, filename)
        except BinarySpectrumError as exc:
            raise UnsupportedSpectrumFormatError(str(exc)) from exc
        fmt = f"bruker-opus ({ext})"
        chosen_sheet, repair_note = None, None
    elif ext in {".dx", ".jdx"}:
        wn_raw, y_raw, metadata = _parse_jcamp_bytes(file_bytes)
        fmt = f"jcamp-dx ({ext})"
        chosen_sheet, repair_note = None, None
    elif ext in {".txt", ".csv", ".tsv", ".asc", ".dpt", ""}:
        wn_raw, y_raw, metadata = _parse_plain_text(file_bytes, prefer_domain="ftir")
        fmt = f"text ({ext or '.txt'})"
        wn_raw, y_raw, repair_note = _repair_turkish_excel_scale(wn_raw, y_raw, metadata)
        chosen_sheet = None
    else:
        if b"\x00" in file_bytes[:1024]:
            raise UnsupportedSpectrumFormatError(BINARY_ERROR_MESSAGE_TR)
        wn_raw, y_raw, metadata = _parse_plain_text(file_bytes, prefer_domain="ftir")
        fmt = f"text ({ext})"
        wn_raw, y_raw, repair_note = _repair_turkish_excel_scale(wn_raw, y_raw, metadata)
        chosen_sheet = None

    finite_mask = np.isfinite(wn_raw) & np.isfinite(y_raw)
    wn_raw = wn_raw[finite_mask]
    y_raw = y_raw[finite_mask]

    if len(wn_raw) > 1 and wn_raw[0] > wn_raw[-1]:
        order = np.argsort(wn_raw)
        wn_raw = wn_raw[order]
        y_raw = y_raw[order]

    # Trim low-frequency FFT DC tail (e.g. Bruker single-channel 0..100 cm^-1) cleanly
    if len(wn_raw) >= 20 and float(wn_raw[0]) < 100.0 and float(wn_raw[-1]) >= 1200.0:
        trim_mask = (wn_raw >= 100.0) & (wn_raw <= 15_000.0)
        if int(np.sum(trim_mask)) >= 20:
            wn_raw = wn_raw[trim_mask]
            y_raw = y_raw[trim_mask]
            trim_note = "100 cm⁻¹ altındaki düşük frekanslı cihaz tarama ucu otomatik kırpıldı."
            repair_note = f"{repair_note} {trim_note}".strip() if repair_note else trim_note

    _validate_mid_ir_axis(wn_raw, metadata)
    declared_y = metadata.get("YUNITS", metadata.get("Vertical axis", ""))
    abs_y, y_unit_detected, converted = _detect_and_convert_y_unit(y_raw, declared_y)
    if not np.all(np.isfinite(abs_y)):
        raise SpectrumParseError("Şiddet değerlerinde geçersiz (NaN/Sonsuz) veri tespit edildi.")

    return ParsedUploadSpectrum(
        filename=filename,
        file_format=fmt,
        wavenumbers=wn_raw,
        absorbance=abs_y,
        y_unit_detected=y_unit_detected,
        converted_to_absorbance=converted,
        n_native_points=int(len(wn_raw)),
        metadata=metadata,
        sheet_name=chosen_sheet,
        repair_note=repair_note,
    )


def compute_snr_diagnostics(als_1d: np.ndarray) -> dict[str, Any]:
    """Compute MAD-based high-frequency SNR and Turkish quality classification."""
    arr = np.asarray(als_1d, dtype=np.float64)
    if len(arr) < 10:
        return {"snr": 0.0, "snr_quality": "Düşük", "snr_warning": "Spektrum noktası yetersiz."}
    sig_amp = max(float(np.percentile(arr, 99.5) - np.percentile(arr, 5.0)), 0.0)
    diff2 = np.diff(arr, n=2)
    med = float(np.median(diff2))
    noise_mad = float(np.median(np.abs(diff2 - med))) / (0.6745 * np.sqrt(6.0))
    snr = round(float(sig_amp / max(noise_mad, 1e-5)), 1)
    if snr >= 50.0:
        return {"snr": snr, "snr_quality": "Yüksek", "snr_warning": None}
    if snr >= 20.0:
        return {"snr": snr, "snr_quality": "Orta", "snr_warning": None}
    return {
        "snr": snr,
        "snr_quality": "Düşük",
        "snr_warning": (
            f"Sinyal-gürültü oranı düşük (SNR = {snr}); zayıf parmak izi bantları "
            "ve referans eşleşmeleri dikkatli yorumlanmalıdır."
        ),
    }


def _strength_label(rel_pct: float, is_edge: bool = False) -> str:
    if rel_pct >= 70.0:
        base = "Çok Güçlü"
    elif rel_pct >= 40.0:
        base = "Güçlü"
    elif rel_pct >= 15.0:
        base = "Orta"
    else:
        base = "Zayıf"
    return f"{base} (Sınır Bandı)" if is_edge else base


def _build_native_display_grid(wn_asc: np.ndarray, step: float = 4.0) -> np.ndarray:
    """Create a ~4 cm^-1 grid spanning the file's full native mid-IR range without clipping."""
    x_lo = float(wn_asc[0])
    x_hi = min(4000.0, float(wn_asc[-1]))
    if x_hi <= x_lo:
        x_hi = float(wn_asc[-1])
    n_pts = min(max(25, int(round((x_hi - x_lo) / step)) + 1), MAX_DISPLAY_GRID_POINTS)
    return np.linspace(x_lo, x_hi, n_pts)


def classify_ir_region(wn_cm1: float, is_broad: bool = False) -> str:
    """Deterministic rule-based functional-group IR region hint in Turkish."""
    if wn_cm1 >= 3100.0:
        return (
            "Geniş O–H / N–H Gerilme (H-bağı / Nem)"
            if is_broad
            else "O–H / N–H Gerilme Bölgesi"
        )
    if wn_cm1 > 3000.0:
        return "Aromatik / Alkenik =C–H Gerilmesi"
    if wn_cm1 >= 2800.0:
        return "Alifatik C–H (CH₂ / CH₃) Gerilmesi"
    if wn_cm1 > 2400.0:
        return "S–H / P–H / Overton Bölgesi"
    if wn_cm1 >= 2100.0:
        return "Üçlü Bağ (C≡N / C≡C) / CO₂ Bölgesi"
    if wn_cm1 >= 1850.0:
        return "Anhidrit / Kombinasyon Bandı"
    if wn_cm1 >= 1680.0:
        return "Karbonil (C=O: Ester / Keton / Asit)"
    if wn_cm1 >= 1580.0:
        return "Amid I (C=O) / Aromatik C=C / H₂O"
    if wn_cm1 >= 1480.0:
        return "Amid II (N–H / C–N) / Aromatik Halka"
    if wn_cm1 >= 1350.0:
        return "CH₂ / CH₃ Eğilme / Karbonat (CO₃²⁻)"
    if wn_cm1 >= 1180.0:
        return "C–O / C–N Gerilme / Amid III / SO₄²⁻"
    if wn_cm1 >= 900.0:
        return "Parmak İzi: C–O–C / Si–O–Si / PO₄³⁻"
    if wn_cm1 >= 650.0:
        return "Parmak İzi: Aromatik =C–H Düzlem Dışı / C–Cl"
    return "Düşük Dalga Sayısı: Metal–Oksit (M–O) / Örgü"


def _abs_to_transmittance_pct(abs_vals: np.ndarray) -> np.ndarray:
    """Convert Absorbance array back to downward %Transmittance curve for display."""
    clipped = np.clip(np.asarray(abs_vals, dtype=np.float64), -0.05, 5.0)
    return np.clip(100.0 * (10.0 ** (-clipped)), 0.0, 112.0)


def _extract_broad_bands(
    wn_asc: np.ndarray,
    raw_asc: np.ndarray,
    als_asc: np.ndarray,
    full_span: float,
) -> list[dict[str, Any]]:
    """Detect broad hydrogen-bonded O–H / N–H bands (3100–3650 cm⁻¹) via light smoothing.

    Neden böyle yaptık: Keskin ``find_peaks`` algoritması ve ``lam=1e5`` ALS taban düzeltmesi,
    geniş (200–350 cm⁻¹ yarı genişlikli) O–H / N–H bantlarını bazen bastırabilir veya gürültülü
    sırtları tek pik olarak atlayabilir. Bu tarama 3100–3650 cm⁻¹ penceresinde yumuşatılmış eğriyi
    hem ALS hem de lokal taban referanslı ham absorbans üzerinde kontrol eder.
    """
    mask = (wn_asc >= 3100.0) & (wn_asc <= 3650.0)
    indices = np.where(mask)[0]
    if len(indices) < 12:
        return []

    win = min(21, max(5, (len(indices) // 4) * 2 + 1))
    if win % 2 == 0:
        win = max(5, win - 1)
    if win >= len(indices):
        win = len(indices) if len(indices) % 2 == 1 else len(indices) - 1
    if win < 5:
        return []

    als_seg = savgol_filter(als_asc[indices], window_length=win, polyorder=2)
    raw_seg = savgol_filter(raw_asc[indices], window_length=win, polyorder=2)
    # Linear chord baseline across the 3100-3650 cm^-1 window captures broad H-bond humps
    chord = np.linspace(float(raw_seg[0]), float(raw_seg[-1]), len(raw_seg))
    raw_excess = np.maximum(0.0, raw_seg - chord)
    broad_signal = np.maximum(als_seg, raw_excess * 0.85)

    pks_loc, _ = find_peaks(
        broad_signal,
        prominence=max(0.015 * full_span, 0.008),
        distance=max(8, len(indices) // 5),
    )
    if len(pks_loc) == 0:
        best_loc = int(np.argmax(broad_signal))
        # Also detect clear elevated broad dome peaking in interior [3130..3610]
        if 3130.0 <= float(wn_asc[indices[best_loc]]) <= 3610.0 and float(broad_signal[best_loc]) >= max(0.03 * full_span, 0.025):
            pks_loc = np.array([best_loc])

    broad_list: list[dict[str, Any]] = []
    max_ref = max(float(als_asc.max()), float(broad_signal.max()), 1e-6)
    for loc_i in pks_loc.tolist():
        g_idx = int(indices[loc_i])
        wn_val = float(wn_asc[g_idx])
        sig_val = float(max(als_asc[g_idx], broad_signal[loc_i]))
        raw_val = float(raw_asc[g_idx])
        rel_pct = min(100.0, max(0.0, (sig_val / max_ref) * 100.0))
        broad_list.append(
            {
                "grid_idx": g_idx,
                "wavenumber_cm1": round(wn_val, 1),
                "intensity_als": round(float(als_asc[g_idx]), 4),
                "intensity_raw": round(raw_val, 4),
                "intensity_transmittance_pct": round(float(_abs_to_transmittance_pct(np.array([raw_val]))[0]), 2),
                "relative_strength_pct": round(rel_pct, 1),
                "strength": f"{_strength_label(rel_pct)} (Geniş Bant)",
                "ir_region": classify_ir_region(wn_val, is_broad=True),
                "is_boundary_band": False,
                "is_broad_band": True,
            }
        )
    return broad_list


PEAK_SENSITIVITY_PROFILES: dict[str, tuple[float, float, int]] = {
    "low": (0.06, 0.02, 16),
    "medium": (0.03, 0.012, 22),
    "high": (0.015, 0.006, 32),
}


def _extract_peaks(
    wn_asc: np.ndarray,
    raw_asc: np.ndarray,
    als_asc: np.ndarray,
    peak_sensitivity: str = "medium",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract significant sharp + broad O–H/N–H + boundary lattice peaks with IR region hints."""
    sens_key = (peak_sensitivity or "medium").strip().lower()
    if sens_key not in PEAK_SENSITIVITY_PROFILES:
        raise ValueError(
            f"Geçersiz pik hassasiyeti: '{peak_sensitivity}'. "
            "Desteklenen değerler: 'low', 'medium', 'high'."
        )
    prom_ratio, min_prom, max_peaks = PEAK_SENSITIVITY_PROFILES[sens_key]

    span = float(max(als_asc.max() - max(0.0, float(np.percentile(als_asc, 10))), 1e-6))
    prom_thr = max(prom_ratio * span, min_prom)

    pk_idx, _ = find_peaks(als_asc, prominence=prom_thr, distance=4)
    if len(pk_idx) == 0:
        pk_idx, _ = find_peaks(als_asc, prominence=max(0.01 * span, 0.003), distance=4)

    candidate_indices = set(pk_idx.tolist())

    # Capture strong metal-oxide lattice absorption rising into the ~400 cm^-1 cutoff (e.g. Ce-ZnO)
    edge_idx: int | None = None
    if len(als_asc) >= 6 and wn_asc[0] <= 460.0:
        if als_asc[0] >= 0.20 and als_asc[0] > als_asc[4] * 1.15:
            edge_idx = 0
            candidate_indices.add(0)

    broad_candidates = _extract_broad_bands(wn_asc, raw_asc, als_asc, span)
    broad_idx_map: dict[int, dict[str, Any]] = {}
    for bc in broad_candidates:
        b_wn = bc["wavenumber_cm1"]
        matched_sharp = next(
            (i for i in candidate_indices if abs(float(wn_asc[i]) - b_wn) <= 40.0),
            None,
        )
        if matched_sharp is not None:
            broad_idx_map[matched_sharp] = bc
        else:
            b_idx = int(bc["grid_idx"])
            candidate_indices.add(b_idx)
            broad_idx_map[b_idx] = bc

    max_pk_val = (
        float(max(als_asc[i] for i in candidate_indices))
        if candidate_indices
        else float(max(als_asc.max(), 1e-6))
    )
    max_pk_val = max(max_pk_val, 1e-6)

    peaks: list[dict[str, Any]] = []
    for idx in sorted(candidate_indices, reverse=True):
        wn_val = float(wn_asc[idx])
        als_val = float(als_asc[idx])
        raw_val = float(raw_asc[idx])
        t_val = float(_abs_to_transmittance_pct(np.array([raw_val]))[0])
        is_edge = edge_idx is not None and idx == edge_idx
        is_broad = idx in broad_idx_map
        rel_pct = min(100.0, max(0.0, (als_val / max_pk_val) * 100.0))
        if is_broad and broad_idx_map[idx]["relative_strength_pct"] > rel_pct:
            rel_pct = float(broad_idx_map[idx]["relative_strength_pct"])
        strength_txt = _strength_label(rel_pct, is_edge=is_edge)
        if is_broad and "Geniş Bant" not in strength_txt:
            strength_txt = f"{strength_txt} (Geniş Bant)"

        peaks.append(
            {
                "wavenumber_cm1": round(wn_val, 1),
                "intensity_als": round(als_val, 4),
                "intensity_raw": round(raw_val, 4),
                "intensity_transmittance_pct": round(t_val, 2),
                "relative_strength_pct": round(rel_pct, 1),
                "strength": strength_txt,
                "ir_region": classify_ir_region(wn_val, is_broad=is_broad),
                "is_boundary_band": is_edge,
                "is_broad_band": is_broad,
            }
        )

    if len(peaks) > max_peaks:
        # Always preserve broad O-H/N-H and boundary bands + top strong fingerprint peaks
        priority = [p for p in peaks if p["is_broad_band"] or p["is_boundary_band"]]
        others = [p for p in peaks if not (p["is_broad_band"] or p["is_boundary_band"])]
        others = sorted(others, key=lambda p: p["relative_strength_pct"], reverse=True)[: max(0, max_peaks - len(priority))]
        peaks = sorted(priority + others, key=lambda p: p["wavenumber_cm1"], reverse=True)

    clean_broad = [
        {k: v for k, v in b.items() if k != "grid_idx"}
        for b in broad_candidates
    ]
    return peaks, clean_broad


def _match_peaks_two(
    peaks_a: list[dict[str, Any]],
    peaks_b: list[dict[str, Any]],
    name_a: str,
    name_b: str,
    tol_cm1: float = 25.0,
) -> dict[str, Any]:
    """Match peaks between two spectra within ``±tol_cm1`` to compute Δν shifts."""
    used_b: set[int] = set()
    shifts: list[dict[str, Any]] = []
    disappeared: list[dict[str, Any]] = []

    for pa in peaks_a:
        wa = pa["wavenumber_cm1"]
        best_j = None
        best_diff = tol_cm1 + 1.0
        for j, pb in enumerate(peaks_b):
            if j in used_b:
                continue
            diff = abs(pb["wavenumber_cm1"] - wa)
            if diff <= tol_cm1 and diff < best_diff:
                best_diff = diff
                best_j = j
        if best_j is not None:
            used_b.add(best_j)
            pb = peaks_b[best_j]
            shifts.append(
                {
                    "ref_sample": name_a,
                    "target_sample": name_b,
                    "peak_ref_cm1": wa,
                    "peak_target_cm1": pb["wavenumber_cm1"],
                    "delta_cm1": round(pb["wavenumber_cm1"] - wa, 1),
                    "als_ref": pa["intensity_als"],
                    "als_target": pb["intensity_als"],
                }
            )
        else:
            disappeared.append(
                {
                    "source_sample": name_a,
                    "wavenumber_cm1": wa,
                    "intensity_als": pa["intensity_als"],
                    "strength": pa["strength"],
                }
            )

    new_peaks = [
        {
            "target_sample": name_b,
            "wavenumber_cm1": pb["wavenumber_cm1"],
            "intensity_als": pb["intensity_als"],
            "strength": pb["strength"],
        }
        for j, pb in enumerate(peaks_b)
        if j not in used_b
    ]

    return {
        "matched_shifts": shifts,
        "disappeared_peaks": disappeared,
        "new_peaks": new_peaks,
    }


class FTIRAnalyzer:
    """Loads exported production models & reference library and runs single/compare inference."""

    def __init__(self, models_dir: Path | None = None, config_path: Path | None = None) -> None:
        root = get_project_root()
        self.cfg = load_config(config_path or (root / "config.yaml"))
        m_dir = models_dir or (root / "models")

        self.pipe_super = joblib.load(m_dir / "model_superclass.joblib")
        self.pipe_inorg = joblib.load(m_dir / "model_inorganic_5class.joblib")

        npz = np.load(m_dir / "reference_library.npz")
        self.wn_axis: np.ndarray = npz["wn_axis"].astype(np.float64)
        self.X_ref_unit: np.ndarray = npz["X_ref_unit"]
        self.X_ref_deriv1_unit: np.ndarray | None = (
            npz["X_ref_deriv1_unit"] if "X_ref_deriv1_unit" in npz else None
        )

        with (m_dir / "reference_meta.json").open("r", encoding="utf-8") as fh:
            self.meta_payload = json.load(fh)
        self.ref_records: list[dict[str, Any]] = self.meta_payload["records"]

        self.inorg_class_counts: dict[str, int] = {}
        for rec in self.ref_records:
            cc = str(rec.get("chem_class", ""))
            self.inorg_class_counts[cc] = self.inorg_class_counts.get(cc, 0) + 1

        prep_cfg = self.cfg["preprocessing"]
        self.co2_low = float(prep_cfg["co2_band"]["min_wavenumber"])
        self.co2_high = float(prep_cfg["co2_band"]["max_wavenumber"])
        self.als_lam = float(prep_cfg["als_baseline"]["lam_ftir_default"])
        self.als_p = float(prep_cfg["als_baseline"]["p"])
        self.als_iter = int(prep_cfg["als_baseline"]["n_iter"])

        self._co2 = CO2RegionRemover(
            x_axis=self.wn_axis, low=self.co2_low, high=self.co2_high, x_unit="cm^-1"
        ).fit(np.zeros((1, len(self.wn_axis))))
        self._als = ALSBaselineCorrector(
            lam=self.als_lam, p=self.als_p, n_iter=self.als_iter
        ).fit(np.zeros((1, len(self.wn_axis))))
        self._snv = SNVTransformer().fit(np.zeros((1, len(self.wn_axis))))
        self._sg1 = SavitzkyGolayTransformer(
            window_length=int(prep_cfg["savgol"]["window_length_ftir_default"]),
            polyorder=int(prep_cfg["savgol"]["polyorder"]),
            deriv=1,
            delta=float(self.cfg["open_ftir"]["grid_step_cm1"]),
        ).fit(np.zeros((1, len(self.wn_axis))))

    def _preprocess_for_display(
        self,
        wn_asc: np.ndarray,
        abs_asc: np.ndarray,
        baseline_method: str = "als",
        als_lam: float = 100000.0,
        flatten_atr_diamond: bool = False,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Interpolate onto native ~4 cm^-1 range and apply optional ATR diamond flatten, CO2 & baseline."""
        disp_wn = _build_native_display_grid(wn_asc, step=4.0)
        disp_raw = np.interp(disp_wn, wn_asc, abs_asc)[None, :]
        work = disp_raw
        if flatten_atr_diamond:
            work, _ = remove_co2_region(
                work, disp_wn, low=1900.0, high=2300.0, method="interpolate", x_unit="cm^-1"
            )
        disp_co2 = CO2RegionRemover(
            x_axis=disp_wn, low=self.co2_low, high=self.co2_high, x_unit="cm^-1"
        ).fit_transform(work)
        if baseline_method == "rubberband":
            disp_base = rubberband_baseline(disp_wn, disp_co2[0])
        else:
            disp_base = (
                ALSBaselineCorrector(lam=float(als_lam), p=self.als_p, n_iter=self.als_iter)
                .fit(disp_co2)
                .estimate_baselines(disp_co2)[0]
            )
        disp_als = disp_co2[0] - disp_base
        return disp_wn, disp_raw[0], disp_als, disp_base

    def _find_top_dedup_matches(
        self,
        snv_1d: np.ndarray,
        deriv1_snv_1d: np.ndarray | None = None,
        top_k: int = 3,
        search_mode: str = "hybrid",
        overlap_mask: np.ndarray | None = None,
    ) -> list[dict[str, Any]]:
        """Find top-k distinct mineral/material matches via als_snv, deriv1, or 60/40 hybrid search.

        When ``overlap_mask`` is supplied (for narrower spectra such as MCT 650–4000 cm⁻¹),
        both query and reference vectors are sliced to the true overlapping wavenumber band,
        re-centered, and L2-normalized so padded edges never bias cosine similarity.
        """
        mode_key = (search_mode or "hybrid").strip().lower()
        if mode_key not in {"als_snv", "deriv1", "hybrid"}:
            raise ValueError(
                f"Geçersiz arama modu: '{search_mode}'. Desteklenenler: 'als_snv', 'deriv1', 'hybrid'."
            )

        if overlap_mask is not None:
            q_sub = snv_1d[overlap_mask].astype(np.float32)
            q_sub = q_sub - float(np.mean(q_sub))
            q_unit = q_sub / max(float(np.linalg.norm(q_sub, ord=2)), 1e-12)
            X_sub = self.X_ref_unit[:, overlap_mask].astype(np.float32)
            X_sub = X_sub - np.mean(X_sub, axis=1, keepdims=True)
            X_norms = np.maximum(np.linalg.norm(X_sub, axis=1, keepdims=True), 1e-12)
            sim_als = (X_sub / X_norms) @ q_unit

            if self.X_ref_deriv1_unit is not None and deriv1_snv_1d is not None:
                d_sub = deriv1_snv_1d[overlap_mask].astype(np.float32)
                d_sub = d_sub - float(np.mean(d_sub))
                q_d1_unit = d_sub / max(float(np.linalg.norm(d_sub, ord=2)), 1e-12)
                Xd_sub = self.X_ref_deriv1_unit[:, overlap_mask].astype(np.float32)
                Xd_sub = Xd_sub - np.mean(Xd_sub, axis=1, keepdims=True)
                Xd_norms = np.maximum(np.linalg.norm(Xd_sub, axis=1, keepdims=True), 1e-12)
                sim_d1 = (Xd_sub / Xd_norms) @ q_d1_unit
            else:
                sim_d1 = sim_als
        else:
            q_norm = float(np.linalg.norm(snv_1d, ord=2))
            q_unit = (snv_1d / max(q_norm, 1e-12)).astype(np.float32)
            sim_als = self.X_ref_unit.astype(np.float32) @ q_unit

            if self.X_ref_deriv1_unit is not None and deriv1_snv_1d is not None:
                d1_norm = float(np.linalg.norm(deriv1_snv_1d, ord=2))
                q_d1_unit = (deriv1_snv_1d / max(d1_norm, 1e-12)).astype(np.float32)
                sim_d1 = self.X_ref_deriv1_unit.astype(np.float32) @ q_d1_unit
            else:
                sim_d1 = sim_als

        if mode_key == "als_snv":
            sims = sim_als
        elif mode_key == "deriv1":
            sims = sim_d1
        else:
            sims = 0.60 * sim_als + 0.40 * sim_d1

        sorted_idx = np.argsort(sims)[::-1]

        top_matches: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for r_idx in sorted_idx.tolist():
            rec = self.ref_records[r_idx]
            norm_name = re.sub(r"\s*\([^)]*\)", "", rec["label"].lower()).strip()
            if norm_name in seen_names:
                continue
            seen_names.add(norm_name)
            top_matches.append(
                {
                    "rank": len(top_matches) + 1,
                    "ref_index": int(r_idx),
                    "similarity": round(float(sims[r_idx]), 4),
                    "similarity_als_snv": round(float(sim_als[r_idx]), 4),
                    "similarity_deriv1": round(float(sim_d1[r_idx]), 4),
                    "search_mode": mode_key,
                    "id": rec["id"],
                    "sample_id": rec["sample_id"],
                    "label": rec["label"],
                    "chem_class": rec["chem_class"],
                    "material_superclass": rec.get("material_superclass", rec["chem_class"]),
                    "source": rec["source"],
                    "technique": rec["technique"],
                    "chemical_info": format_chemical_formula(rec["chemical_info"]),
                    "chemical_info_raw": rec["chemical_info"],
                }
            )
            if len(top_matches) >= top_k:
                break
        return top_matches

    def get_reference_spectrum(self, ref_index: int) -> dict[str, Any]:
        """Return zero-overhead unit-normalized reference spectrum & metadata for Mirror Plot."""
        if ref_index < 0 or ref_index >= len(self.ref_records):
            raise KeyError(f"Referans indeksi aralık dışında: {ref_index}")
        rec = self.ref_records[ref_index]
        vec = self.X_ref_unit[ref_index]
        return {
            "ref_index": int(ref_index),
            "id": rec["id"],
            "sample_id": rec["sample_id"],
            "label": rec["label"],
            "chem_class": rec["chem_class"],
            "material_superclass": rec.get("material_superclass", rec["chem_class"]),
            "source": rec["source"],
            "technique": rec["technique"],
            "instrument": rec.get("instrument", ""),
            "chemical_info": format_chemical_formula(rec.get("chemical_info", "")),
            "wavenumbers_cm1": np.round(self.wn_axis[::-1], 2).tolist(),
            "als_snv_unit": np.round(vec[::-1].astype(np.float64), 6).tolist(),
        }

    def analyze_bytes(
        self,
        file_bytes: bytes,
        filename: str,
        ood_threshold: float = 0.70,
        sheet_name: str | None = None,
        peak_sensitivity: str = "medium",
        baseline_method: str = "als",
        als_lam: float = 100000.0,
        flatten_atr_diamond: bool = False,
        cut_min_cm1: float | None = None,
        cut_max_cm1: float | None = None,
        search_mode: str = "hybrid",
    ) -> dict[str, Any]:
        """Parse uploaded bytes, apply configurable preprocessing, and run ML + hybrid reference search."""
        base_key = (baseline_method or "als").strip().lower()
        if base_key not in {"als", "rubberband"}:
            raise ValueError(f"Geçersiz taban yöntemi: '{baseline_method}'. 'als' veya 'rubberband' seçin.")
        lam_val = float(als_lam)
        if not (1e2 <= lam_val <= 1e8):
            raise ValueError(f"ALS lambda değeri 1e2–1e8 arasında olmalıdır (gelen: {als_lam}).")
        mode_key = (search_mode or "hybrid").strip().lower()
        if mode_key not in {"als_snv", "deriv1", "hybrid"}:
            raise ValueError(f"Geçersiz arama modu: '{search_mode}'. 'als_snv', 'deriv1' veya 'hybrid' seçin.")

        parsed = parse_uploaded_spectrum(file_bytes, filename, sheet_name=sheet_name)
        proc_wn = parsed.wavenumbers
        proc_abs = parsed.absorbance
        applied_cut: list[float] | None = None

        if cut_min_cm1 is not None or cut_max_cm1 is not None:
            c_lo = float(cut_min_cm1) if cut_min_cm1 is not None else float(proc_wn.min())
            c_hi = float(cut_max_cm1) if cut_max_cm1 is not None else float(proc_wn.max())
            lo_w, hi_w = min(c_lo, c_hi), max(c_lo, c_hi)
            if hi_w - lo_w < 100.0:
                raise ValueError("Kırpılmış dalga sayısı aralığı en az 100 cm⁻¹ olmalıdır.")
            cmask = (proc_wn >= lo_w) & (proc_wn <= hi_w)
            if int(np.sum(cmask)) < 20:
                raise SpectrumParseError(
                    f"Belirtilen kırpma aralığında ({lo_w:.0f}–{hi_w:.0f} cm⁻¹) yeterli nokta bulunamadı."
                )
            proc_wn = proc_wn[cmask]
            proc_abs = proc_abs[cmask]
            applied_cut = [round(float(proc_wn[0]), 2), round(float(proc_wn[-1]), 2)]

        x_min, x_max = float(proc_wn.min()), float(proc_wn.max())

        coverage_warning = None
        if x_min > float(self.wn_axis[0]) or x_max < float(self.wn_axis[-1]):
            coverage_warning = (
                f"Yüklenen spektrum ({x_min:.1f}–{x_max:.1f} cm⁻¹) tam model aralığını "
                f"({self.wn_axis[0]:.0f}–{self.wn_axis[-1]:.0f} cm⁻¹) kapsamıyor; "
                "ML çıkarımı için sınır bölgeler sabit tutularak enterpolasyon yapıldı."
            )

        # 1. Native display range (preserves e.g. 399.2 cm^-1 Zn-O band without clipping)
        disp_wn, disp_raw, disp_als, disp_base = self._preprocess_for_display(
            proc_wn,
            proc_abs,
            baseline_method=base_key,
            als_lam=lam_val,
            flatten_atr_diamond=bool(flatten_atr_diamond),
        )
        disp_trans = _abs_to_transmittance_pct(disp_raw)
        peaks, broad_bands = _extract_peaks(
            disp_wn, disp_raw, disp_als, peak_sensitivity=peak_sensitivity
        )

        # Savitzky-Golay 2nd derivative curve aligned cleanly with display wavenumbers
        dx_disp = float(np.median(np.diff(disp_wn))) if len(disp_wn) > 2 else 4.0
        sg_win = min(13, len(disp_als) if len(disp_als) % 2 == 1 else len(disp_als) - 1)
        if sg_win >= 5:
            second_deriv = savgol_filter(
                disp_als,
                window_length=sg_win,
                polyorder=3,
                deriv=2,
                delta=max(dx_disp, 1e-3),
                mode="interp",
            )
        else:
            second_deriv = np.zeros_like(disp_als)

        # Deterministic moisture, CO2, and SNR diagnostics on native spectrum
        co2_mask = (disp_wn >= self.co2_low) & (disp_wn <= self.co2_high)
        has_co2_band = False
        co2_prom = 0.0
        if np.any(co2_mask):
            left_idx = max(0, int(np.where(co2_mask)[0][0]) - 1)
            right_idx = min(len(disp_wn) - 1, int(np.where(co2_mask)[0][-1]) + 1)
            if right_idx > left_idx:
                co2_interp = np.interp(
                    disp_wn[co2_mask],
                    [disp_wn[left_idx], disp_wn[right_idx]],
                    [disp_raw[left_idx], disp_raw[right_idx]],
                )
                co2_prom = float(np.max(np.abs(disp_raw[co2_mask] - co2_interp)))
                raw_span = max(float(np.ptp(disp_raw)), 1e-6)
                has_co2_band = co2_prom >= max(0.015, 0.03 * raw_span)

        snr_diag = compute_snr_diagnostics(disp_als)
        main_peak = max(peaks, key=lambda p: p["relative_strength_pct"], default=None)
        diagnostics = {
            "n_peaks": len(peaks),
            "main_peak_cm1": main_peak["wavenumber_cm1"] if main_peak else None,
            "has_moisture_oh": len(broad_bands) > 0,
            "moisture_peak_cm1": broad_bands[0]["wavenumber_cm1"] if broad_bands else None,
            "has_co2_band": has_co2_band,
            "co2_prominence": round(co2_prom, 4),
            "snr": snr_diag["snr"],
            "snr_quality": snr_diag["snr_quality"],
            "snr_warning": snr_diag["snr_warning"],
        }

        # 2. Harmonized 452-3800 cm^-1 grid for ML models & dual cosine library search
        y_grid = np.interp(self.wn_axis, proc_wn, proc_abs)[None, :]
        if flatten_atr_diamond:
            y_grid, _ = remove_co2_region(
                y_grid, self.wn_axis, low=1900.0, high=2300.0, method="interpolate", x_unit="cm^-1"
            )
        y_co2 = self._co2.transform(y_grid)
        y_als_grid = self._als.transform(y_co2)
        y_als_snv = self._snv.transform(y_als_grid)
        snv_1d = y_als_snv[0]
        deriv1_snv_1d = self._snv.transform(self._sg1.transform(y_als_grid))[0]

        super_probs_arr = self.pipe_super.predict_proba(y_grid)[0]
        super_classes = [str(c) for c in self.pipe_super.classes_]
        super_probs = {
            cls: round(float(prob), 4)
            for cls, prob in sorted(zip(super_classes, super_probs_arr), key=lambda t: t[1], reverse=True)
        }
        super_pred = super_classes[int(np.argmax(super_probs_arr))]

        inorg_probs_arr = self.pipe_inorg.predict_proba(y_grid)[0]
        inorg_classes = [str(c) for c in self.pipe_inorg.classes_]
        inorg_probs = {
            cls: round(float(prob), 4)
            for cls, prob in sorted(zip(inorg_classes, inorg_probs_arr), key=lambda t: t[1], reverse=True)
        }
        inorg_pred = inorg_classes[int(np.argmax(inorg_probs_arr))]

        overlap_mask = (self.wn_axis >= x_min - 2.0) & (self.wn_axis <= x_max + 2.0)
        n_overlap = int(np.sum(overlap_mask))
        active_mask = overlap_mask if (100 <= n_overlap < len(self.wn_axis) - 20) else None

        top_matches = self._find_top_dedup_matches(
            snv_1d,
            deriv1_snv_1d=deriv1_snv_1d,
            top_k=3,
            search_mode=mode_key,
            overlap_mask=active_mask,
        )

        # Class conflict check between Model 2 and Top-1 library match
        top1_class = top_matches[0]["chem_class"] if top_matches else None
        inorg_5_set = set(inorg_classes)
        has_conflict = bool(
            super_pred == "Inorganic"
            and top1_class in inorg_5_set
            and top1_class != inorg_pred
        )
        n_pred_cnt = self.inorg_class_counts.get(inorg_pred, 0)
        n_top1_cnt = self.inorg_class_counts.get(str(top1_class or ""), 0)
        conflict_warning = (
            f"Bant çakışması / sınıf dengesizliği uyarısı: Alt sınıf tahmini ('{inorg_pred}') "
            f"ile 1. kütüphane eşleşmesinin sınıfı ('{top1_class}') farklıdır. Özellikle 900–1150 cm⁻¹ "
            f"bölgesinde bant örtüşmeleri ve eğitim setindeki sınıf dağılımı ({inorg_pred}: {n_pred_cnt}, "
            f"{top1_class}: {n_top1_cnt}) nedeniyle kütüphane eşleşmesi ile pikler birlikte değerlendirilmelidir."
            if has_conflict
            else None
        )

        max_sim = float(top_matches[0]["similarity"]) if top_matches else 0.0
        is_ood = max_sim < ood_threshold
        ood_warning = (
            "Bu spektrum eğitim kütüphanesindeki referanslara düşük benzerlik gösteriyor; "
            "ML tahminine ihtiyatla yaklaşın."
            if is_ood
            else None
        )

        return {
            "file_info": {
                "filename": parsed.filename,
                "format": parsed.file_format,
                "n_native_points": parsed.n_native_points,
                "native_range_cm1": [round(x_min, 2), round(x_max, 2)],
                "y_unit_detected": parsed.y_unit_detected,
                "converted_to_absorbance": parsed.converted_to_absorbance,
                "coverage_warning": coverage_warning,
                "sheet_name": parsed.sheet_name,
                "repair_note": parsed.repair_note,
            },
            "preprocessing": {
                "baseline_method": base_key,
                "als_lam": lam_val,
                "flatten_atr_diamond": bool(flatten_atr_diamond),
                "cut_range_cm1": applied_cut,
                "search_mode": mode_key,
                "peak_sensitivity": (peak_sensitivity or "medium").strip().lower(),
            },
            "spectrum": {
                "wavenumbers_cm1": np.round(disp_wn[::-1], 2).tolist(),
                "raw_absorbance": np.round(disp_raw[::-1], 5).tolist(),
                "raw_transmittance_pct": np.round(disp_trans[::-1], 2).tolist(),
                "baseline": np.round(disp_base[::-1], 5).tolist(),
                "als_corrected": np.round(disp_als[::-1], 5).tolist(),
                "second_derivative": np.round(second_deriv[::-1], 6).tolist(),
                "grid_wavenumbers_cm1": np.round(self.wn_axis[::-1], 2).tolist(),
                "als_snv": np.round(snv_1d[::-1], 5).tolist(),
                "deriv1_snv": np.round(deriv1_snv_1d[::-1], 5).tolist(),
            },
            "peaks": peaks,
            "broad_bands": broad_bands,
            "diagnostics": diagnostics,
            "predictions": {
                "superclass": {
                    "predicted": super_pred,
                    "probabilities": super_probs,
                },
                "inorganic_5class": {
                    "predicted": inorg_pred,
                    "probabilities": inorg_probs,
                    "applicable": super_pred == "Inorganic",
                    "note": (
                        None
                        if super_pred == "Inorganic"
                        else f"Üst model bu spektrumu '{super_pred}' olarak sınıfladığı için 5-sınıflı inorganik alt tahmin ikincil bilgi amaçlıdır."
                    ),
                },
            },
            "class_conflict": {
                "has_conflict": has_conflict,
                "ml_class": inorg_pred,
                "top_match_class": top1_class,
                "warning": conflict_warning,
            },
            "top_matches": top_matches,
            "ood": {
                "max_cosine_similarity": round(max_sim, 4),
                "threshold": ood_threshold,
                "is_ood": is_ood,
                "warning": ood_warning,
            },
        }

    def compare_spectra(
        self,
        files: list[tuple[str, bytes]],
        sheet_names: list[str | None] | None = None,
    ) -> dict[str, Any]:
        """Compare 2 to 50 FTIR spectra: overlay, cosine similarity, and peak shifts (Δν)."""
        if not (2 <= len(files) <= MAX_BATCH_FILES):
            raise SpectrumParseError(
                f"Çoklu karşılaştırma için 2 ile {MAX_BATCH_FILES} arası spektrum gerekir (gelen: {len(files)})."
            )

        parsed_list = [
            parse_uploaded_spectrum(
                b,
                fn,
                sheet_name=(sheet_names[idx] if sheet_names and idx < len(sheet_names) else None),
            )
            for idx, (fn, b) in enumerate(files)
        ]
        overlap_lo = max(float(p.wavenumbers.min()) for p in parsed_list)
        overlap_hi = min(4000.0, min(float(p.wavenumbers.max()) for p in parsed_list))
        if overlap_hi - overlap_lo < 200.0:
            raise SpectrumParseError(
                f"Spektrumların ortak dalga sayısı aralığı çok dar ({overlap_lo:.1f}–{overlap_hi:.1f} cm⁻¹)."
            )

        n_pts = min(max(50, int(round((overlap_hi - overlap_lo) / 4.0)) + 1), MAX_BATCH_DISPLAY_POINTS)
        shared_wn = np.linspace(overlap_lo, overlap_hi, n_pts)

        raw_mat = np.vstack([np.interp(shared_wn, p.wavenumbers, p.absorbance) for p in parsed_list])
        co2_mat = CO2RegionRemover(
            x_axis=shared_wn, low=self.co2_low, high=self.co2_high, x_unit="cm^-1"
        ).fit_transform(raw_mat)
        als_mat = ALSBaselineCorrector(
            lam=self.als_lam, p=self.als_p, n_iter=self.als_iter
        ).fit_transform(co2_mat)
        l2_mat = VectorNormalizer("l2").fit_transform(als_mat)

        cos_matrix = np.round(cosine_similarity(l2_mat), 4).tolist()

        items: list[dict[str, Any]] = []
        per_sample_peaks: list[list[dict[str, Any]]] = []

        for idx, parsed in enumerate(parsed_list):
            pks, _ = _extract_peaks(shared_wn, raw_mat[idx], als_mat[idx])
            per_sample_peaks.append(pks)

            # Quick single-spectrum library top-1 & ML summary
            y_grid = np.interp(self.wn_axis, parsed.wavenumbers, parsed.absorbance)[None, :]
            snv_1d = self._snv.transform(self._als.transform(self._co2.transform(y_grid)))[0]
            top1 = self._find_top_dedup_matches(snv_1d, top_k=1)[0]
            super_pred = str(self.pipe_super.predict(y_grid)[0])
            inorg_pred = str(self.pipe_inorg.predict(y_grid)[0])

            items.append(
                {
                    "index": idx,
                    "filename": parsed.filename,
                    "format": parsed.file_format,
                    "sheet_name": parsed.sheet_name,
                    "repair_note": parsed.repair_note,
                    "y_unit_detected": parsed.y_unit_detected,
                    "converted_to_absorbance": parsed.converted_to_absorbance,
                    "native_range_cm1": [
                        round(float(parsed.wavenumbers.min()), 2),
                        round(float(parsed.wavenumbers.max()), 2),
                    ],
                    "raw_absorbance": np.round(raw_mat[idx][::-1], 5).tolist(),
                    "raw_transmittance_pct": np.round(_abs_to_transmittance_pct(raw_mat[idx])[::-1], 2).tolist(),
                    "als_corrected": np.round(als_mat[idx][::-1], 5).tolist(),
                    "als_l2": np.round(l2_mat[idx][::-1], 5).tolist(),
                    "peaks": pks,
                    "ml_summary": {
                        "superclass": super_pred,
                        "inorganic_5class": inorg_pred,
                        "top_match": top1,
                    },
                }
            )

        # Pairwise peak shifts across consecutive & component-vs-final pairs
        pairwise_comparisons: list[dict[str, Any]] = []
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                diff_info = _match_peaks_two(
                    per_sample_peaks[i],
                    per_sample_peaks[j],
                    items[i]["filename"],
                    items[j]["filename"],
                )
                pairwise_comparisons.append(
                    {
                        "pair": f"{items[i]['filename']} → {items[j]['filename']}",
                        "cosine_similarity_als_l2": cos_matrix[i][j],
                        **diff_info,
                    }
                )

        # Aggregate target (last uploaded file) vs initial reference component(s) (0 .. N-2)
        target_idx = len(items) - 1
        target_name = items[target_idx]["filename"]
        target_peaks = per_sample_peaks[target_idx]

        # Match each peak in target against closest peak across all earlier components
        ref_union_peaks: list[tuple[str, dict[str, Any]]] = []
        for i in range(target_idx):
            for p in per_sample_peaks[i]:
                ref_union_peaks.append((items[i]["filename"], p))

        matched_target_shifts: list[dict[str, Any]] = []
        new_in_target: list[dict[str, Any]] = []
        matched_ref_keys: set[tuple[int, int]] = set()

        for pt in target_peaks:
            wt = pt["wavenumber_cm1"]
            best_match: tuple[int, int, str, dict[str, Any], float] | None = None
            for i in range(target_idx):
                for p_idx, pr in enumerate(per_sample_peaks[i]):
                    diff = abs(wt - pr["wavenumber_cm1"])
                    if diff <= 25.0:
                        if best_match is None or diff < best_match[4]:
                            best_match = (i, p_idx, items[i]["filename"], pr, diff)
            if best_match is not None:
                ref_i, ref_p_idx, ref_name, pr, _ = best_match
                matched_ref_keys.add((ref_i, ref_p_idx))
                matched_target_shifts.append(
                    {
                        "ref_sample": ref_name,
                        "target_sample": target_name,
                        "peak_ref_cm1": pr["wavenumber_cm1"],
                        "peak_target_cm1": wt,
                        "delta_cm1": round(wt - pr["wavenumber_cm1"], 1),
                        "als_ref": pr["intensity_als"],
                        "als_target": pt["intensity_als"],
                    }
                )
            else:
                new_in_target.append(
                    {
                        "target_sample": target_name,
                        "wavenumber_cm1": wt,
                        "intensity_als": pt["intensity_als"],
                        "strength": pt["strength"],
                    }
                )

        disappeared_from_refs: list[dict[str, Any]] = []
        for i in range(target_idx):
            for p_idx, pr in enumerate(per_sample_peaks[i]):
                # Also check if any peak in target matches within +-25 cm^-1
                has_close = any(abs(pt["wavenumber_cm1"] - pr["wavenumber_cm1"]) <= 25.0 for pt in target_peaks)
                if not has_close and (i, p_idx) not in matched_ref_keys:
                    disappeared_from_refs.append(
                        {
                            "source_sample": items[i]["filename"],
                            "wavenumber_cm1": pr["wavenumber_cm1"],
                            "intensity_als": pr["intensity_als"],
                            "strength": pr["strength"],
                        }
                    )

        return {
            "wavenumbers_cm1": np.round(shared_wn[::-1], 2).tolist(),
            "shared_range_cm1": [round(float(shared_wn[0]), 2), round(float(shared_wn[-1]), 2)],
            "spectra": items,
            "cosine_similarity_matrix": cos_matrix,
            "target_sample": target_name,
            "peak_comparison_summary": {
                "matched_shifts": matched_target_shifts,
                "disappeared_peaks": disappeared_from_refs,
                "new_peaks": new_in_target,
            },
            "pairwise_comparisons": pairwise_comparisons,
        }
