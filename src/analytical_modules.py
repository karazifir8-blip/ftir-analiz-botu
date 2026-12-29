"""Zero-RAM-overhead deterministic analytical engines for UV-Vis, XRD, TGA/DSC, and HPLC/GC.

Uses only NumPy, SciPy, and existing ``src/preprocess.py`` transformers alongside
``parse_generic_xy`` from ``src/inference.py`` so memory footprint stays minimal.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import find_peaks, peak_widths, savgol_filter
from scipy.stats import linregress

from src.inference import (
    MAX_BATCH_FILES,
    MAX_DISPLAY_GRID_POINTS,
    SpectrumParseError,
    _detect_and_convert_y_unit,
    parse_generic_xy,
)
from src.preprocess import ALSBaselineCorrector
from src.tga_reference import match_thermal_hints
from src.xrd_reference import match_xrd_phases


def natural_sort_key(filename: str) -> tuple[int, float, list[tuple[int, float | str]], str]:
    """Natural human-scientific sort order: KÖ < KS < numeric times/conc (5 < 10 < 120) < alpha."""
    stem = Path(filename or "sample").stem.strip()
    lower = stem.lower()
    if re.search(r"(?:^|[\s_\-.])k[oö](?:$|[\s_\-.])", lower):
        return (0, -2.0, [], lower)
    if re.search(r"(?:^|[\s_\-.])ks(?:$|[\s_\-.])", lower):
        return (0, -1.0, [], lower)

    tokens: list[tuple[int, float | str]] = []
    for part in re.split(r"(\d+(?:[.,]\d+)?)", lower):
        if not part:
            continue
        if re.fullmatch(r"\d+(?:[.,]\d+)?", part):
            try:
                tokens.append((0, float(part.replace(",", "."))))
                continue
            except ValueError:
                pass
        tokens.append((1, part))
    return (1, 0.0, tokens, lower)


def extract_series_metadata_from_filename(filename: str) -> dict[str, Any]:
    """Extract numeric time/concentration value, unit, and control role from spectrum filename."""
    stem = Path(filename or "sample").stem.strip() or "numune"
    lower = stem.lower()

    if re.search(r"(?:^|[\s_\-.])k[oö](?:$|[\s_\-.])", lower):
        return {"series_label": stem, "role": "pre_control", "numeric_value": None, "value_unit": ""}
    if re.search(r"(?:^|[\s_\-.])ks(?:$|[\s_\-.])", lower):
        return {"series_label": stem, "role": "zero_control", "numeric_value": 0.0, "value_unit": "dk"}

    unit_match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(dk|dakika|min|saat|hr|h|sn|sec|s|ppm|mg/ml|mg/l|ug/ml|µg/ml|mm|µm|um|m|%)\b",
        lower,
    )
    if unit_match:
        val = float(unit_match.group(1).replace(",", "."))
        unit = unit_match.group(2)
        role = "zero_control" if abs(val) < 1e-12 else "point"
        return {"series_label": stem, "role": role, "numeric_value": val, "value_unit": unit}

    num_match = re.search(r"(\d+(?:[.,]\d+)?)", lower)
    if num_match:
        val = float(num_match.group(1).replace(",", "."))
        role = "zero_control" if abs(val) < 1e-12 else "point"
        return {"series_label": stem, "role": role, "numeric_value": val, "value_unit": ""}

    return {"series_label": stem, "role": "point", "numeric_value": None, "value_unit": ""}


def _sort_batch_items(
    file_items: list[tuple[str, bytes]],
    sheet_names: list[str | None] | None = None,
    series_values: list[Any] | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Pair upload order metadata BEFORE sorting naturally so sheet/value overrides stay aligned."""
    records: list[dict[str, Any]] = []
    for orig_idx, (fname, fbytes) in enumerate(file_items):
        sheet = sheet_names[orig_idx] if sheet_names and orig_idx < len(sheet_names) else None
        user_val = None
        if isinstance(series_values, dict):
            stem = Path(fname).stem
            if fname in series_values:
                user_val = series_values[fname]
            elif stem in series_values:
                user_val = series_values[stem]
        elif isinstance(series_values, list) and orig_idx < len(series_values):
            user_val = series_values[orig_idx]

        records.append(
            {
                "orig_idx": orig_idx,
                "filename": fname,
                "file_bytes": fbytes,
                "sheet_name": (str(sheet).strip() or None) if sheet else None,
                "user_value": user_val,
                "sort_key": natural_sort_key(fname),
            }
        )

    records.sort(key=lambda r: (r["sort_key"], r["orig_idx"]))
    return records


XRD_ANODE_WAVELENGTHS_A: dict[str, float] = {
    "Cu": 1.5406,
    "Co": 1.78897,
    "Mo": 0.71073,
}

SENSITIVITY_MAP: dict[str, tuple[float, int]] = {
    "low": (0.06, 15),
    "medium": (0.025, 28),
    "high": (0.01, 45),
}


def _to_uniform_grid(
    x: np.ndarray,
    y: np.ndarray,
    min_pts: int = 80,
    max_pts: int = MAX_DISPLAY_GRID_POINTS,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Interpolate strictly ascending XY data onto a uniform spacing when irregular or dense."""
    x_min, x_max = float(x[0]), float(x[-1])
    if len(x) >= min_pts and len(x) <= max_pts:
        diffs = np.diff(x)
        med = float(np.median(diffs))
        if med > 0 and float(np.std(diffs)) <= 1e-3 * med:
            return x, y, med

    target_n = int(np.clip(len(x), min_pts, min(max_pts, 3000)))
    x_u = np.linspace(x_min, x_max, target_n, dtype=np.float64)
    y_u = np.interp(x_u, x, y)
    return x_u, y_u, float((x_max - x_min) / max(target_n - 1, 1))


def _classify_uvvis_region(wl_nm: float) -> str:
    if wl_nm < 280.0:
        return "UV-C (<280 nm)"
    if wl_nm < 315.0:
        return "UV-B (280–315 nm)"
    if wl_nm < 400.0:
        return "UV-A (315–400 nm)"
    if wl_nm <= 780.0:
        return "Görünür (400–780 nm)"
    return "Yakın-IR (>780 nm)"


def _fit_tauc_band_gap(hv_asc: np.ndarray, tauc_y: np.ndarray) -> dict[str, Any]:
    """Find steepest high-R² linear absorption edge in Tauc plot to estimate Eg (eV)."""
    n_pts = len(hv_asc)
    y_max = float(np.max(tauc_y))
    if n_pts < 12 or y_max <= 1e-12:
        return {"eg_ev": None, "r2": None, "slope": None, "intercept": None, "fit_x": [], "fit_y": []}

    win = max(6, min(n_pts // 10, 28))
    best: tuple[float, float, float, float, float, float] | None = None

    for start in range(0, n_pts - win + 1):
        xw = hv_asc[start : start + win]
        yw = tauc_y[start : start + win]
        y_mid = float(np.mean(yw))
        if y_mid < 0.05 * y_max or y_mid > 0.85 * y_max:
            continue
        x_mean = float(np.mean(xw))
        y_mean = y_mid
        dx = xw - x_mean
        dy = yw - y_mean
        ss_xx = float(np.sum(dx * dx))
        ss_yy = float(np.sum(dy * dy))
        if ss_xx <= 1e-12 or ss_yy <= 1e-12:
            continue
        slope = float(np.sum(dx * dy) / ss_xx)
        if slope <= 0.0:
            continue
        intercept = y_mean - slope * x_mean
        r2 = float(((np.sum(dx * dy) ** 2) / (ss_xx * ss_yy)))
        if r2 < 0.90:
            continue
        eg = -intercept / slope
        if not (0.4 <= eg <= 6.5):
            continue
        # Balance linear goodness-of-fit and steep absorption onset near middle-lower edge
        score = slope * (r2 ** 4)
        if best is None or score > best[0]:
            best = (score, eg, r2, slope, intercept, float(xw[-1]))

    if best is None:
        return {"eg_ev": None, "r2": None, "slope": None, "intercept": None, "fit_x": [], "fit_y": []}

    _, eg, r2, slope, intercept, x_top = best
    y_top = max(0.0, slope * x_top + intercept)
    return {
        "eg_ev": round(float(eg), 3),
        "r2": round(float(r2), 4),
        "slope": round(float(slope), 5),
        "intercept": round(float(intercept), 5),
        "fit_x": [round(float(eg), 4), round(float(x_top), 4)],
        "fit_y": [0.0, round(float(y_top), 6)],
    }


def analyze_uvvis_bytes(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    transition_type: str = "direct",
    max_pts: int = 3000,
) -> dict[str, Any]:
    """Analyze UV-Vis spectrum: auto %T->Abs, ALS baseline, λmax peaks, and direct/indirect Tauc Eg."""
    trans_key = (transition_type or "direct").strip().lower()
    if trans_key not in {"direct", "indirect"}:
        raise ValueError("Geçersiz Tauc geçiş tipi; 'direct' veya 'indirect' olmalıdır.")

    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name, prefer_domain="uvvis")
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < 150.0 or x_max > 1200.0 or (x_max - x_min) < 20.0:
        raise SpectrumParseError(
            f"Dalga boyu aralığı UV-Vis sınırı (150–1200 nm) dışında veya çok dar: "
            f"{x_min:.1f}–{x_max:.1f} nm."
        )

    wl, y_u, _ = _to_uniform_grid(parsed.x, parsed.y, min_pts=40, max_pts=max_pts)
    declared_y = parsed.metadata.get("YUNITS", parsed.metadata.get("Vertical axis", ""))
    abs_y, y_unit_detected, converted = _detect_and_convert_y_unit(y_u, declared_y)
    trans_pct = np.clip(100.0 * (10.0 ** (-np.clip(abs_y, -0.1, 5.0))), 0.0, 112.0)

    als_corr_mat = ALSBaselineCorrector(lam=1e5, p=0.01, n_iter=10).fit_transform(abs_y[None, :])
    abs_als = np.maximum(0.0, als_corr_mat[0])

    # Smooth gently only for derivative-free peak stability while returning true absorbance
    span = max(float(np.ptp(abs_y)), 1e-6)
    win = min(9, len(abs_y) if len(abs_y) % 2 == 1 else len(abs_y) - 1)
    abs_smooth = savgol_filter(abs_y, win, 2, mode="interp") if win >= 5 else abs_y
    pk_idx, _ = find_peaks(abs_smooth, prominence=max(0.03 * span, 0.015), distance=max(3, len(wl) // 50))
    if len(pk_idx) == 0 and float(np.max(abs_y)) > 0.02:
        pk_idx = np.array([int(np.argmax(abs_y))])

    max_abs = max(float(np.max(abs_y[pk_idx])) if len(pk_idx) else float(np.max(abs_y)), 1e-6)
    peaks = []
    for idx in pk_idx.tolist():
        val_a = float(abs_y[idx])
        val_wl = float(wl[idx])
        peaks.append(
            {
                "wavelength_nm": round(val_wl, 2),
                "absorbance": round(val_a, 4),
                "transmittance_pct": round(float(trans_pct[idx]), 2),
                "relative_strength_pct": round(min(100.0, max(0.0, (val_a / max_abs) * 100.0)), 1),
                "region": _classify_uvvis_region(val_wl),
            }
        )
    peaks.sort(key=lambda p: p["absorbance"], reverse=True)
    peaks = peaks[:20]

    # Tauc plot curves (photon energy ascending)
    hv = (1239.84 / wl[::-1]).astype(np.float64)
    abs_hv = abs_y[::-1]
    baseline_floor = max(0.0, float(np.percentile(abs_hv, 3)))
    alpha_rel = np.maximum(0.0, abs_hv - baseline_floor)
    tauc_direct_y = (alpha_rel * hv) ** 2.0
    tauc_indirect_y = np.sqrt(np.maximum(0.0, alpha_rel * hv))

    direct_fit = _fit_tauc_band_gap(hv, tauc_direct_y)
    indirect_fit = _fit_tauc_band_gap(hv, tauc_indirect_y)
    selected_fit = direct_fit if trans_key == "direct" else indirect_fit

    return {
        "analysis_type": "uvvis",
        "file_info": {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": parsed.n_points,
            "range_nm": [round(x_min, 2), round(x_max, 2)],
            "y_unit_detected": y_unit_detected,
            "converted_to_absorbance": converted,
            "selected_columns": parsed.metadata.get("SELECTED_COLUMNS"),
        },
        "spectrum": {
            "wavelengths_nm": np.round(wl, 2).tolist(),
            "absorbance": np.round(abs_y, 5).tolist(),
            "als_corrected_absorbance": np.round(abs_als, 5).tolist(),
            "transmittance_pct": np.round(trans_pct, 2).tolist(),
            "tauc_hv_ev": np.round(hv, 4).tolist(),
            "tauc_direct_y": np.round(tauc_direct_y, 6).tolist(),
            "tauc_indirect_y": np.round(tauc_indirect_y, 6).tolist(),
        },
        "tauc": {
            "transition_type": trans_key,
            "direct": direct_fit,
            "indirect": indirect_fit,
        },
        "peaks": peaks,
        "summary": {
            "n_peaks": len(peaks),
            "lambda_max_nm": peaks[0]["wavelength_nm"] if peaks else None,
            "max_absorbance": peaks[0]["absorbance"] if peaks else None,
            "eg_direct_ev": direct_fit["eg_ev"],
            "eg_indirect_ev": indirect_fit["eg_ev"],
            "eg_selected_ev": selected_fit["eg_ev"],
            "r2_selected": selected_fit["r2"],
        },
    }


def analyze_xrd_bytes(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    anode: str = "Cu",
    shape_factor_k: float = 0.9,
    peak_sensitivity: str = "medium",
    max_pts: int = 4000,
) -> dict[str, Any]:
    """Analyze powder XRD pattern: ALS baseline, Bragg d-spacing, Debye–Scherrer D, crystallinity."""
    anode_clean = (anode or "Cu").strip().capitalize()
    if anode_clean not in XRD_ANODE_WAVELENGTHS_A:
        raise ValueError(
            f"Desteklenmeyen X-ışını anodu: '{anode}'. Desteklenenler: Cu, Co, Mo."
        )
    if not (0.5 <= float(shape_factor_k) <= 1.5):
        raise ValueError("Scherrer şekil faktörü K 0.5–1.5 aralığında olmalıdır.")
    sens_key = (peak_sensitivity or "medium").strip().lower()
    if sens_key not in SENSITIVITY_MAP:
        raise ValueError("Geçersiz pik hassasiyeti; 'low', 'medium' veya 'high' seçin.")

    lam_a = XRD_ANODE_WAVELENGTHS_A[anode_clean]
    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name, prefer_domain="xrd")
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < 2.0 or x_max > 150.0 or (x_max - x_min) < 5.0:
        raise SpectrumParseError(
            f"2θ aralığı XRD sınırı (2°–150°) dışında veya çok dar: {x_min:.2f}°–{x_max:.2f}°."
        )

    tt, y_raw, step_deg = _to_uniform_grid(parsed.x, parsed.y, min_pts=60, max_pts=max_pts)
    y_shift = y_raw - min(0.0, float(np.min(y_raw)))
    corrector = ALSBaselineCorrector(lam=1e5, p=0.01, n_iter=10).fit(y_shift[None, :])
    baseline = corrector.estimate_baselines(y_shift[None, :])[0]
    y_corr = np.maximum(0.0, y_shift - baseline)

    prom_ratio, max_peaks = SENSITIVITY_MAP[sens_key]
    span = max(float(np.max(y_corr)), 1e-6)
    prom_thr = max(prom_ratio * span, 0.01 * span)
    min_dist = max(3, int(round(0.4 / max(step_deg, 1e-4))))

    pk_idx, _ = find_peaks(y_corr, prominence=prom_thr, distance=min_dist)
    if len(pk_idx) == 0 and span > 1e-6:
        pk_idx = np.array([int(np.argmax(y_corr))])

    if len(pk_idx) > 0:
        widths_pts, _, _, _ = peak_widths(y_corr, pk_idx, rel_height=0.5)
    else:
        widths_pts = np.array([])

    max_corr = max(float(np.max(y_corr[pk_idx])) if len(pk_idx) else span, 1e-6)
    peaks: list[dict[str, Any]] = []
    for i, idx in enumerate(pk_idx.tolist()):
        two_theta = float(tt[idx])
        theta_rad = float(np.deg2rad(two_theta / 2.0))
        fwhm_deg = max(float(widths_pts[i]) * step_deg, max(step_deg, 0.02))
        beta_rad = float(np.deg2rad(fwhm_deg))

        sin_t = max(float(np.sin(theta_rad)), 1e-6)
        cos_t = max(float(np.cos(theta_rad)), 1e-6)
        d_angstrom = lam_a / (2.0 * sin_t)
        d_nm = (float(shape_factor_k) * lam_a) / (10.0 * beta_rad * cos_t)

        val_corr = float(y_corr[idx])
        peaks.append(
            {
                "two_theta_deg": round(two_theta, 3),
                "intensity": round(float(y_raw[idx]), 2),
                "intensity_corrected": round(val_corr, 2),
                "relative_intensity_pct": round(min(100.0, (val_corr / max_corr) * 100.0), 1),
                "d_spacing_a": round(float(d_angstrom), 4),
                "fwhm_deg": round(float(fwhm_deg), 4),
                "crystallite_nm": round(float(d_nm), 2),
            }
        )

    peaks.sort(key=lambda p: p["relative_intensity_pct"], reverse=True)
    peaks = peaks[:max_peaks]
    peaks.sort(key=lambda p: p["two_theta_deg"])

    total_area = float(np.trapezoid(np.maximum(0.0, y_shift), tt))
    cryst_area = float(np.trapezoid(y_corr, tt))
    cryst_pct = float(np.clip((cryst_area / max(total_area, 1e-12)) * 100.0, 0.0, 100.0))

    strongest = max(peaks, key=lambda p: p["relative_intensity_pct"], default=None)
    mean_d = (
        round(float(np.mean([p["crystallite_nm"] for p in peaks])), 2)
        if peaks
        else None
    )
    phase_matches = match_xrd_phases(
        observed_peaks=peaks,
        wavelength_angstrom=lam_a,
        two_theta_range=(x_min, x_max),
        d_tol=0.04,
        top_k=5,
    )

    return {
        "analysis_type": "xrd",
        "file_info": {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": parsed.n_points,
            "range_two_theta": [round(x_min, 2), round(x_max, 2)],
            "anode": anode_clean,
            "wavelength_angstrom": lam_a,
            "shape_factor_k": float(shape_factor_k),
            "selected_columns": parsed.metadata.get("SELECTED_COLUMNS"),
        },
        "spectrum": {
            "two_theta_deg": np.round(tt, 4).tolist(),
            "intensity_raw": np.round(y_raw, 3).tolist(),
            "intensity_corrected": np.round(y_corr, 3).tolist(),
            "baseline": np.round(baseline, 3).tolist(),
        },
        "peaks": peaks,
        "phase_matches": phase_matches,
        "summary": {
            "n_peaks": len(peaks),
            "strongest_peak_2theta": strongest["two_theta_deg"] if strongest else None,
            "mean_crystallite_nm": mean_d,
            "crystallinity_index_pct": round(cryst_pct, 1),
            "top_phase_match": phase_matches[0]["phase_name"] if phase_matches else None,
            "top_phase_score": phase_matches[0]["score"] if phase_matches else None,
            "anode": anode_clean,
            "wavelength_angstrom": lam_a,
        },
    }


def _detect_thermal_segments(
    t_raw: np.ndarray,
    min_points: int = 20,
    min_span_c: float = 10.0,
) -> list[dict[str, Any]]:
    """Detect monotonic heating/cooling ramps from time-ordered thermal temperature axis."""
    n = len(t_raw)
    if n < min_points * 2:
        dir_key = "heating" if float(t_raw[-1] - t_raw[0]) >= 0 else "cooling"
        return [
            {
                "index": 1,
                "label": "1. Isıtma" if dir_key == "heating" else "1. Soğutma",
                "direction": dir_key,
                "start_idx": 0,
                "end_idx": n,
                "t_start_c": round(float(t_raw[0]), 1),
                "t_end_c": round(float(t_raw[-1]), 1),
                "n_points": int(n),
            }
        ]

    # Smooth small thermocouple jitter before detecting reversal turning points
    win = max(5, min(21, (n // 40) | 1))
    if win % 2 == 0:
        win += 1
    if n > win + 2:
        kernel = np.ones(win, dtype=np.float64) / float(win)
        pad = win // 2
        t_pad = np.pad(t_raw, (pad, pad), mode="edge")
        t_sm = np.convolve(t_pad, kernel, mode="valid")
    else:
        t_sm = t_raw

    dt = np.diff(t_sm)
    span_total = max(float(np.ptp(t_raw)), 1.0)
    eps = max(1e-4, span_total * 1e-4)
    signs = np.zeros(len(dt), dtype=np.int8)
    signs[dt > eps] = 1
    signs[dt < -eps] = -1

    # Forward-fill plateaus / isothermal holds with previous active direction
    cur_sign = int(signs[signs != 0][0]) if np.any(signs != 0) else 1
    raw_runs: list[tuple[int, int, int]] = []
    run_start = 0
    for i, s in enumerate(signs):
        if s == 0:
            continue
        if s != cur_sign:
            raw_runs.append((run_start, i + 1, cur_sign))
            run_start = i + 1
            cur_sign = int(s)
    raw_runs.append((run_start, n, cur_sign))

    # Keep genuine heating/cooling ramps (>= min_points and >= min_span_c)
    valid_runs: list[tuple[int, int, int]] = []
    for s_idx, e_idx, sgn in raw_runs:
        if (e_idx - s_idx) < min_points:
            continue
        t_span = abs(float(t_raw[e_idx - 1] - t_raw[s_idx]))
        if t_span < min_span_c:
            continue
        # Merge consecutive kept runs that share the same direction (e.g. brief isothermal hold)
        if valid_runs and valid_runs[-1][2] == sgn:
            prev_s, _, _ = valid_runs[-1]
            valid_runs[-1] = (prev_s, e_idx, sgn)
        else:
            valid_runs.append((s_idx, e_idx, sgn))

    if len(valid_runs) <= 1:
        s_idx, e_idx, sgn = (valid_runs[0] if valid_runs else (0, n, 1 if float(t_raw[-1] - t_raw[0]) >= 0 else -1))
        dir_key = "heating" if sgn > 0 else "cooling"
        return [
            {
                "index": 1,
                "label": "1. Isıtma" if dir_key == "heating" else "1. Soğutma",
                "direction": dir_key,
                "start_idx": int(s_idx),
                "end_idx": int(e_idx),
                "t_start_c": round(float(t_raw[s_idx]), 1),
                "t_end_c": round(float(t_raw[e_idx - 1]), 1),
                "n_points": int(e_idx - s_idx),
            }
        ]

    n_heat = 0
    n_cool = 0
    segments: list[dict[str, Any]] = []
    for seg_i, (s_idx, e_idx, sgn) in enumerate(valid_runs, start=1):
        if sgn > 0:
            n_heat += 1
            dir_key = "heating"
            label = f"{n_heat}. Isıtma"
        else:
            n_cool += 1
            dir_key = "cooling"
            label = f"{n_cool}. Soğutma"
        segments.append(
            {
                "index": seg_i,
                "label": label,
                "direction": dir_key,
                "start_idx": int(s_idx),
                "end_idx": int(e_idx),
                "t_start_c": round(float(t_raw[s_idx]), 1),
                "t_end_c": round(float(t_raw[e_idx - 1]), 1),
                "n_points": int(e_idx - s_idx),
            }
        )
    return segments


def analyze_tga_bytes(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    mode: str = "tga",
    max_pts: int = 2500,
    ramp_segment: int | None = None,
) -> dict[str, Any]:
    """Analyze TGA (with DTG steps) or DSC (endo/exo thermal events) with cycle segmentation."""
    mode_key = (mode or "tga").strip().lower()
    if mode_key not in {"tga", "dsc"}:
        raise ValueError("Geçersiz termal analiz modu; 'tga' veya 'dsc' olmalıdır.")

    # Preserve original measurement order so multi-cycle heating/cooling ramps can be detected
    parsed = parse_generic_xy(
        file_bytes,
        filename,
        sheet_name=sheet_name,
        prefer_domain=mode_key,
        sort_x=False,
    )
    t_raw = parsed.x.copy()
    y_raw = parsed.y.copy()

    x_unit_hdr = parsed.metadata.get("XUNITS", "").upper()
    kelvin_converted = False
    if (
        "KELVIN" in x_unit_hdr
        or "(K)" in x_unit_hdr
        or x_unit_hdr.endswith(" K")
        or (float(np.max(t_raw)) > 1600.0 and float(np.min(t_raw)) >= 200.0)
    ):
        t_raw = t_raw - 273.15
        kelvin_converted = True

    if mode_key == "tga":
        # Strip leading dummy initialization rows (e.g. TA Instruments Q500 T=1°C, m=0 mg)
        p95 = float(np.percentile(np.abs(y_raw), 95))
        if p95 > 1e-6:
            first_valid = 0
            while first_valid < min(10, len(y_raw) - 20) and abs(float(y_raw[first_valid])) <= 0.05 * p95:
                first_valid += 1
            if first_valid > 0:
                t_raw = t_raw[first_valid:]
                y_raw = y_raw[first_valid:]

    segments_full = _detect_thermal_segments(t_raw)
    if ramp_segment is not None:
        seg_idx = int(ramp_segment)
        if not (1 <= seg_idx <= len(segments_full)):
            raise ValueError(
                f"Geçersiz termal segment ({seg_idx}); 1 ile {len(segments_full)} arasında olmalıdır."
            )
    else:
        # Default to first heating ramp (or segment 1 if cooling-only)
        first_heat = next((s["index"] for s in segments_full if s["direction"] == "heating"), 1)
        seg_idx = first_heat

    chosen_seg = segments_full[seg_idx - 1]
    t_seg = t_raw[chosen_seg["start_idx"] : chosen_seg["end_idx"]]
    y_seg = y_raw[chosen_seg["start_idx"] : chosen_seg["end_idx"]]

    # Sort selected single segment ascending by temperature and deduplicate equal temperatures
    order = np.argsort(t_seg, kind="mergesort")
    t_seg = t_seg[order]
    y_seg = y_seg[order]
    uniq_mask = np.concatenate(([True], np.diff(t_seg) > 1e-9))
    t_raw = t_seg[uniq_mask]
    y_raw = y_seg[uniq_mask]

    segments_meta = [
        {
            "index": s["index"],
            "label": s["label"],
            "direction": s["direction"],
            "t_start_c": s["t_start_c"],
            "t_end_c": s["t_end_c"],
            "n_points": s["n_points"],
        }
        for s in segments_full
    ]

    t_min, t_max = float(t_raw[0]), float(t_raw[-1])
    if t_min < -100.0 or t_max > 1600.0 or (t_max - t_min) < 10.0:
        raise SpectrumParseError(
            f"Sıcaklık ekseni geçerli termal analiz aralığı (-100..1600 °C) dışında: "
            f"{t_min:.1f}–{t_max:.1f} °C."
        )

    temp, y_u, dt = _to_uniform_grid(t_raw, y_raw, min_pts=60, max_pts=max_pts)

    if mode_key == "tga":
        y0 = float(y_u[0])
        converted_pct = False
        if (y0 > 110.0 or y0 < 80.0) and abs(y0) > 1e-6:
            mass_pct = (y_u / y0) * 100.0
            converted_pct = True
        else:
            mass_pct = y_u

        win = min(15, len(mass_pct) if len(mass_pct) % 2 == 1 else len(mass_pct) - 1)
        win = max(5, win) if len(mass_pct) >= 5 else 3
        if win >= 5:
            dtg = savgol_filter(
                mass_pct, window_length=win, polyorder=2, deriv=1, delta=max(dt, 1e-4), mode="interp"
            )
        else:
            dtg = np.gradient(mass_pct, temp)

        loss_rate = -dtg  # positive rate corresponds to thermal mass loss
        max_rate = max(float(np.max(loss_rate)), 1e-6)
        prom_thr = max(0.08 * max_rate, 0.005)
        pk_idx, _ = find_peaks(loss_rate, prominence=prom_thr, distance=max(4, int(round(12.0 / max(dt, 1e-3)))))
        if len(pk_idx) == 0 and float(mass_pct[0] - mass_pct[-1]) > 2.0:
            pk_idx = np.array([int(np.argmax(loss_rate))])

        steps: list[dict[str, Any]] = []
        n_pts = len(temp)
        for step_no, idx in enumerate(pk_idx.tolist(), start=1):
            pk_rate = float(loss_rate[idx])
            thr = 0.10 * pk_rate
            left = idx
            while left > 0 and loss_rate[left - 1] > thr and loss_rate[left - 1] <= loss_rate[left] * 1.05:
                left -= 1
            right = idx
            while right < n_pts - 1 and loss_rate[right + 1] > thr and loss_rate[right + 1] <= loss_rate[right] * 1.05:
                right += 1

            mass_loss_step = float(mass_pct[left] - mass_pct[right])
            steps.append(
                {
                    "step_no": step_no,
                    "t_onset_c": round(float(temp[left]), 1),
                    "t_max_dtg_c": round(float(temp[idx]), 1),
                    "t_endset_c": round(float(temp[right]), 1),
                    "mass_loss_pct": round(max(0.0, mass_loss_step), 2),
                    "remaining_mass_pct": round(float(mass_pct[right]), 2),
                    "dtg_peak_pct_per_c": round(float(dtg[idx]), 4),
                }
            )

        raw_loss = float(mass_pct[0] - mass_pct[-1])
        raw_res = float(mass_pct[-1])
        total_loss = round(float(np.clip(raw_loss, 0.0, 100.0)), 2)
        residue = round(float(np.clip(raw_res, 0.0, 100.0)), 2)
        drift_note = None
        if raw_loss < -0.05 or raw_loss > 100.05 or raw_res < -0.05 or raw_res > 100.05:
            drift_note = (
                "Kaldırma kuvveti (buoyancy) veya taban çizgisi kayması nedeniyle ham kütle "
                f"değerleri (kayıp: %{raw_loss:.2f}, kalıntı: %{raw_res:.2f}) fiziksel [0–100%] sınırına kırpıldı."
            )
        max_dtg_pk = max(steps, key=lambda s: abs(s["dtg_peak_pct_per_c"]), default=None)
        thermal_hints = match_thermal_hints(
            mode="tga",
            steps=steps,
            total_loss_pct=total_loss,
            residue_pct=residue,
            top_k=5,
        )

        file_info_tga: dict[str, Any] = {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": int(len(t_raw)),
            "temp_range_c": [round(t_min, 1), round(t_max, 1)],
            "kelvin_converted": kelvin_converted,
            "converted_to_pct": converted_pct,
            "selected_columns": parsed.metadata.get("SELECTED_COLUMNS"),
        }
        if drift_note:
            file_info_tga["drift_note"] = drift_note

        return {
            "analysis_type": "tga",
            "mode": "tga",
            "segments": segments_meta,
            "active_segment": seg_idx,
            "file_info": file_info_tga,
            "spectrum": {
                "temperature_c": np.round(temp, 2).tolist(),
                "mass_pct": np.round(mass_pct, 3).tolist(),
                "dtg_pct_per_c": np.round(dtg, 5).tolist(),
            },
            "steps": steps,
            "peaks": steps,
            "thermal_hints": thermal_hints,
            "summary": {
                "mode": "tga",
                "n_steps": len(steps),
                "total_mass_loss_pct": total_loss,
                "residue_pct": residue,
                "max_dtg_temp_c": max_dtg_pk["t_max_dtg_c"] if max_dtg_pk else None,
                "max_dtg_rate_pct_per_c": abs(max_dtg_pk["dtg_peak_pct_per_c"]) if max_dtg_pk else None,
            },
        }

    # DSC Mode: symmetric linear drift removal preserves both endothermic and exothermic peaks
    drift = np.polyval(np.polyfit(temp, y_u, 1), temp)
    hf_corr = y_u - drift
    span = max(float(np.ptp(hf_corr)), 1e-6)
    prom = max(0.05 * span, 1e-5)
    min_dist = max(4, int(round(10.0 / max(dt, 1e-3))))

    exo_idx, _ = find_peaks(hf_corr, prominence=prom, distance=min_dist)
    endo_idx, _ = find_peaks(-hf_corr, prominence=prom, distance=min_dist)

    max_amp = max(float(np.max(np.abs(hf_corr))), 1e-6)
    dsc_peaks: list[dict[str, Any]] = []
    for idx in exo_idx.tolist():
        amp = float(abs(hf_corr[idx]))
        dsc_peaks.append(
            {
                "t_peak_c": round(float(temp[idx]), 1),
                "direction": "Ekzotermik / Pozitif (+)",
                "intensity": round(float(hf_corr[idx]), 4),
                "rel_strength_pct": round((amp / max_amp) * 100.0, 1),
            }
        )
    for idx in endo_idx.tolist():
        amp = float(abs(hf_corr[idx]))
        dsc_peaks.append(
            {
                "t_peak_c": round(float(temp[idx]), 1),
                "direction": "Endotermik / Negatif (−)",
                "intensity": round(float(hf_corr[idx]), 4),
                "rel_strength_pct": round((amp / max_amp) * 100.0, 1),
            }
        )
    dsc_peaks.sort(key=lambda p: p["t_peak_c"])
    strongest_dsc = max(dsc_peaks, key=lambda p: p["rel_strength_pct"], default=None)
    dsc_hints = match_thermal_hints(mode="dsc", peaks=dsc_peaks, top_k=5)

    return {
        "analysis_type": "tga",
        "mode": "dsc",
        "segments": segments_meta,
        "active_segment": seg_idx,
        "file_info": {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": int(len(t_raw)),
            "temp_range_c": [round(t_min, 1), round(t_max, 1)],
            "kelvin_converted": kelvin_converted,
            "converted_to_pct": False,
            "selected_columns": parsed.metadata.get("SELECTED_COLUMNS"),
        },
        "spectrum": {
            "temperature_c": np.round(temp, 2).tolist(),
            "heat_flow": np.round(y_u, 4).tolist(),
            "baseline": np.round(drift, 4).tolist(),
        },
        "steps": [],
        "peaks": dsc_peaks,
        "thermal_hints": dsc_hints,
        "summary": {
            "mode": "dsc",
            "n_peaks": len(dsc_peaks),
            "dominant_peak_c": strongest_dsc["t_peak_c"] if strongest_dsc else None,
            "dominant_direction": strongest_dsc["direction"] if strongest_dsc else None,
            "temp_range_c": [round(t_min, 1), round(t_max, 1)],
        },
    }


def analyze_chromatography_bytes(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    peak_sensitivity: str = "medium",
    max_pts: int = 4000,
) -> dict[str, Any]:
    """Analyze HPLC/GC chromatogram: ALS baseline, % peak area, W0.5, plates N, and resolution Rs."""
    sens_key = (peak_sensitivity or "medium").strip().lower()
    if sens_key not in SENSITIVITY_MAP:
        raise ValueError("Geçersiz pik hassasiyeti; 'low', 'medium' veya 'high' seçin.")

    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name, prefer_domain="chromatography")
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < -1.0 or (x_max - x_min) < 0.05:
        raise SpectrumParseError(
            f"Alıkonma süresi ekseni geçersiz veya çok dar: {x_min:.3f}–{x_max:.3f}."
        )

    rt, y_raw, dt = _to_uniform_grid(parsed.x, parsed.y, min_pts=80, max_pts=max_pts)
    y_shift = y_raw - min(0.0, float(np.min(y_raw)))
    corrector = ALSBaselineCorrector(lam=5e5, p=0.001, n_iter=15).fit(y_shift[None, :])
    baseline = corrector.estimate_baselines(y_shift[None, :])[0]
    y_corr = np.maximum(0.0, y_shift - baseline)

    chrom_thresholds = {"low": (0.05, 15), "medium": (0.02, 30), "high": (0.008, 45)}
    prom_ratio, max_peaks = chrom_thresholds[sens_key]
    span = max(float(np.max(y_corr)), 1e-6)
    prom_thr = max(prom_ratio * span, 0.003 * span)
    pk_idx, _ = find_peaks(y_corr, prominence=prom_thr, distance=max(3, len(rt) // 120))
    if len(pk_idx) == 0 and span > 1e-6:
        pk_idx = np.array([int(np.argmax(y_corr))])

    # Sort detected peaks in retention time order; enforce max_peaks keeping strongest first
    if len(pk_idx) > max_peaks:
        top_sel = np.argsort(y_corr[pk_idx])[::-1][:max_peaks]
        pk_idx = np.sort(pk_idx[top_sel])

    if len(pk_idx) > 0:
        widths_pts, _, _, _ = peak_widths(y_corr, pk_idx, rel_height=0.5)
    else:
        widths_pts = np.array([])

    # Compute valley-delimited integration windows for non-overlapping peak areas
    n_pts = len(rt)
    bounds: list[tuple[int, int]] = []
    for k, pk in enumerate(pk_idx.tolist()):
        h_pk = max(float(y_corr[pk]), 1e-9)
        if k == 0:
            i0 = pk
            while i0 > 0 and y_corr[i0 - 1] > 0.01 * h_pk and y_corr[i0 - 1] <= y_corr[i0] * 1.02:
                i0 -= 1
        else:
            prev_pk = pk_idx[k - 1]
            i0 = prev_pk + int(np.argmin(y_corr[prev_pk : pk + 1]))

        if k == len(pk_idx) - 1:
            i1 = pk
            while i1 < n_pts - 1 and y_corr[i1 + 1] > 0.01 * h_pk and y_corr[i1 + 1] <= y_corr[i1] * 1.02:
                i1 += 1
        else:
            next_pk = pk_idx[k + 1]
            i1 = pk + int(np.argmin(y_corr[pk : next_pk + 1]))
        bounds.append((i0, i1))

    areas = [
        max(0.0, float(np.trapezoid(y_corr[i0 : i1 + 1], rt[i0 : i1 + 1])))
        for i0, i1 in bounds
    ]
    total_area = max(sum(areas), 1e-12)

    peaks: list[dict[str, Any]] = []
    for k, idx in enumerate(pk_idx.tolist()):
        i0, i1 = bounds[k]
        rt_pk = float(rt[idx])
        w05 = max(float(widths_pts[k]) * dt, max(dt, 1e-4))
        plates_n = 5.54 * ((rt_pk / w05) ** 2) if rt_pk > 0 else 0.0
        rs_prev = None
        if k > 0:
            rt_prev = float(rt[pk_idx[k - 1]])
            w05_prev = max(float(widths_pts[k - 1]) * dt, max(dt, 1e-4))
            rs_prev = round(float(1.18 * (rt_pk - rt_prev) / max(w05 + w05_prev, 1e-6)), 2)

        peaks.append(
            {
                "peak_no": k + 1,
                "rt_peak": round(rt_pk, 3),
                "rt_start": round(float(rt[i0]), 3),
                "rt_end": round(float(rt[i1]), 3),
                "height": round(float(y_corr[idx]), 4),
                "area": round(areas[k], 4),
                "area_pct": round((areas[k] / total_area) * 100.0, 2),
                "w05": round(float(w05), 4),
                "plates_n": int(round(plates_n)),
                "resolution_prev": rs_prev,
            }
        )

    dominant = max(peaks, key=lambda p: p["area_pct"], default=None)
    rs_vals = [p["resolution_prev"] for p in peaks if p["resolution_prev"] is not None]
    mean_n = int(round(float(np.mean([p["plates_n"] for p in peaks])))) if peaks else None

    return {
        "analysis_type": "chromatography",
        "file_info": {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": parsed.n_points,
            "rt_range": [round(x_min, 3), round(x_max, 3)],
            "selected_columns": parsed.metadata.get("SELECTED_COLUMNS"),
        },
        "spectrum": {
            "retention_time": np.round(rt, 4).tolist(),
            "signal_raw": np.round(y_raw, 4).tolist(),
            "signal_corrected": np.round(y_corr, 4).tolist(),
            "baseline": np.round(baseline, 4).tolist(),
        },
        "peaks": peaks,
        "summary": {
            "n_peaks": len(peaks),
            "dominant_rt": dominant["rt_peak"] if dominant else None,
            "dominant_area_pct": dominant["area_pct"] if dominant else None,
            "total_area": round(float(sum(areas)), 3),
            "mean_plates_n": mean_n,
            "min_adjacent_rs": round(float(min(rs_vals)), 2) if rs_vals else None,
        },
    }


# ---------------------------------------------------------------------------
# Multi-Series Batch Engines (1–15 Files, Natural Sorting & Kinetics/Metrics)
# ---------------------------------------------------------------------------


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val) if math.isfinite(float(val)) else None
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def analyze_uvvis_batch_bytes(
    file_items: list[tuple[str, bytes]],
    sheet_names: list[str | None] | None = None,
    transition_type: str = "direct",
    kinetics_mode: str = "degradation",
    target_wavelength_nm: float | None = None,
    ref_baseline_nm: float | None = None,
    use_als_for_kinetics: bool = False,
    series_values: list[Any] | dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Analyze 1–50 UV-Vis spectra in natural time/conc order + kinetics & Beer-Lambert fit."""
    if not (1 <= len(file_items) <= MAX_BATCH_FILES):
        raise ValueError(
            f"Çoklu UV-Vis analizi için 1 ile {MAX_BATCH_FILES} arası dosya gerekir (gelen: {len(file_items)})."
        )

    mode_key = (kinetics_mode or "degradation").strip().lower()
    if mode_key not in {"degradation", "calibration"}:
        raise ValueError("Geçersiz kinetik modu; 'degradation' veya 'calibration' olmalıdır.")

    sorted_recs = _sort_batch_items(file_items, sheet_names=sheet_names, series_values=series_values)
    per_series: list[dict[str, Any]] = []

    for idx, rec in enumerate(sorted_recs):
        fname = rec["filename"]
        res = analyze_uvvis_bytes(
            rec["file_bytes"],
            fname,
            sheet_name=rec["sheet_name"],
            transition_type=transition_type,
            max_pts=1400,
        )
        meta = extract_series_metadata_from_filename(fname)
        override_val = _safe_float(rec["user_value"])
        num_val = override_val if override_val is not None else meta["numeric_value"]
        role = meta["role"]
        if override_val is not None:
            role = "zero_control" if abs(override_val) < 1e-12 else "point"

        per_series.append(
            {
                "index": idx + 1,
                "filename": fname,
                "series_label": meta["series_label"],
                "role": role,
                "numeric_value": num_val,
                "value_unit": meta["value_unit"],
                "file_info": res["file_info"],
                "spectrum": res["spectrum"],
                "tauc": res["tauc"],
                "peaks": res["peaks"],
                "summary": res["summary"],
            }
        )

    global_lo = max(s["file_info"]["range_nm"][0] for s in per_series)
    global_hi = min(s["file_info"]["range_nm"][1] for s in per_series)

    # Pick reference spectrum for automatic λmax detection (prefer KS/t=0, else first non-KO, else #0)
    ref_ser = next((s for s in per_series if s["role"] == "zero_control"), None)
    if ref_ser is None:
        ref_ser = next((s for s in per_series if s["role"] != "pre_control"), per_series[0])

    if target_wavelength_nm is not None:
        chosen_nm = float(target_wavelength_nm)
        if chosen_nm < 150.0 or chosen_nm > 1200.0:
            raise ValueError("Hedef dalga boyu 150–1200 nm aralığında olmalıdır.")
    else:
        vis_peaks = [p for p in ref_ser["peaks"] if 380.0 <= p["wavelength_nm"] <= 780.0]
        if vis_peaks:
            chosen_nm = float(vis_peaks[0]["wavelength_nm"])
        elif ref_ser["summary"]["lambda_max_nm"] is not None:
            chosen_nm = float(ref_ser["summary"]["lambda_max_nm"])
        else:
            wl_ref = np.asarray(ref_ser["spectrum"]["wavelengths_nm"], dtype=np.float64)
            abs_ref = np.asarray(ref_ser["spectrum"]["absorbance"], dtype=np.float64)
            chosen_nm = float(wl_ref[int(np.argmax(abs_ref))])
    chosen_nm = round(chosen_nm, 2)

    ref_bl_nm = float(ref_baseline_nm) if ref_baseline_nm is not None else None
    raw_target_vals: list[float] = []
    for s in per_series:
        wl_i = np.asarray(s["spectrum"]["wavelengths_nm"], dtype=np.float64)
        base_key = "als_corrected_absorbance" if use_als_for_kinetics else "absorbance"
        y_i = np.asarray(s["spectrum"][base_key], dtype=np.float64)
        a_val = float(np.interp(chosen_nm, wl_i, y_i))
        if ref_bl_nm is not None:
            y_abs_raw = np.asarray(s["spectrum"]["absorbance"], dtype=np.float64)
            a_val = a_val - float(np.interp(ref_bl_nm, wl_i, y_abs_raw))
        raw_target_vals.append(a_val)

    # C0 (A0): earliest zero_control -> else earliest non-pre_control with positive A -> else first series
    c0_idx = next((i for i, s in enumerate(per_series) if s["role"] == "zero_control"), None)
    if c0_idx is None:
        c0_idx = next(
            (i for i, s in enumerate(per_series) if s["role"] != "pre_control" and raw_target_vals[i] > 1e-6),
            0,
        )
    a0 = max(raw_target_vals[c0_idx], 1e-8)

    kinetics_points: list[dict[str, Any]] = []
    for i, s in enumerate(per_series):
        a_val = raw_target_vals[i]
        c_c0 = max(0.0, a_val / a0)
        rem_pct = (1.0 - c_c0) * 100.0
        ln_val = math.log(a0 / a_val) if (a_val > 1e-6 and a0 > 1e-6) else None
        kinetics_points.append(
            {
                "index": s["index"],
                "filename": s["filename"],
                "series_label": s["series_label"],
                "role": s["role"],
                "value": s["numeric_value"],
                "unit": s["value_unit"],
                "absorbance": round(a_val, 5),
                "c_over_c0": round(c_c0, 4),
                "removal_pct": round(rem_pct, 2),
                "ln_c0_over_c": round(ln_val, 5) if ln_val is not None else None,
                "included_in_fit": bool(s["role"] != "pre_control" and s["numeric_value"] is not None and s["numeric_value"] >= 0),
            }
        )

    # Pseudo-first-order fit: ln(C0/C) = k * t + b
    deg_fit_pts = [
        (float(p["value"]), float(p["ln_c0_over_c"]))
        for p in kinetics_points
        if p["included_in_fit"] and p["ln_c0_over_c"] is not None
    ]
    deg_fit: dict[str, Any] = {
        "rate_constant_k": None,
        "intercept": None,
        "r2": None,
        "half_life": None,
        "fit_x": [],
        "fit_y": [],
        "n_fit_points": len(deg_fit_pts),
    }
    if len(deg_fit_pts) >= 2:
        xs = np.array([t for t, _ in deg_fit_pts], dtype=np.float64)
        ys = np.array([y for _, y in deg_fit_pts], dtype=np.float64)
        if float(np.ptp(xs)) > 1e-9:
            lr = linregress(xs, ys)
            k_val = float(lr.slope)
            b_val = float(lr.intercept)
            r2_val = float(lr.rvalue ** 2) if math.isfinite(float(lr.rvalue)) else 0.0
            x_line = [float(np.min(xs)), float(np.max(xs))]
            y_line = [k_val * x_line[0] + b_val, k_val * x_line[1] + b_val]
            deg_fit = {
                "rate_constant_k": round(k_val, 5),
                "intercept": round(b_val, 5),
                "r2": round(r2_val, 4),
                "half_life": round(math.log(2.0) / k_val, 3) if k_val > 1e-8 else None,
                "fit_x": [round(v, 4) for v in x_line],
                "fit_y": [round(v, 5) for v in y_line],
                "n_fit_points": len(deg_fit_pts),
            }

    # Beer-Lambert calibration fit: A = slope * C + intercept
    cal_pts = [
        (float(p["value"]), float(p["absorbance"]))
        for p in kinetics_points
        if p["included_in_fit"]
    ]
    cal_fit: dict[str, Any] = {
        "slope": None,
        "intercept": None,
        "r2": None,
        "fit_x": [],
        "fit_y": [],
        "n_fit_points": len(cal_pts),
    }
    if len(cal_pts) >= 2:
        cx = np.array([c for c, _ in cal_pts], dtype=np.float64)
        cy = np.array([a for _, a in cal_pts], dtype=np.float64)
        if float(np.ptp(cx)) > 1e-9:
            lr_c = linregress(cx, cy)
            m_val = float(lr_c.slope)
            c_int = float(lr_c.intercept)
            r2_c = float(lr_c.rvalue ** 2) if math.isfinite(float(lr_c.rvalue)) else 0.0
            x_line = [float(np.min(cx)), float(np.max(cx))]
            y_line = [m_val * x_line[0] + c_int, m_val * x_line[1] + c_int]
            cal_fit = {
                "slope": round(m_val, 6),
                "intercept": round(c_int, 5),
                "r2": round(r2_c, 4),
                "fit_x": [round(v, 4) for v in x_line],
                "fit_y": [round(v, 5) for v in y_line],
                "n_fit_points": len(cal_pts),
            }

    max_rem = max((p["removal_pct"] for p in kinetics_points if p["included_in_fit"]), default=None)
    return {
        "analysis_type": "uvvis_batch",
        "n_series": len(per_series),
        "shared_range_nm": [round(global_lo, 2), round(global_hi, 2)],
        "series": per_series,
        "kinetics": {
            "kinetics_mode": mode_key,
            "target_wavelength_nm": chosen_nm,
            "ref_baseline_nm": round(ref_bl_nm, 2) if ref_bl_nm is not None else None,
            "use_als_for_kinetics": bool(use_als_for_kinetics),
            "c0_series": per_series[c0_idx]["filename"],
            "c0_absorbance": round(a0, 5),
            "points": kinetics_points,
            "pseudo_first_order": deg_fit,
            "calibration": cal_fit,
        },
        "summary": {
            "n_series": len(per_series),
            "target_wavelength_nm": chosen_nm,
            "c0_absorbance": round(a0, 5),
            "max_removal_pct": max_rem,
            "rate_constant_k": deg_fit["rate_constant_k"],
            "kinetics_r2": deg_fit["r2"],
            "half_life": deg_fit["half_life"],
            "calibration_r2": cal_fit["r2"],
            "calibration_slope": cal_fit["slope"],
        },
    }


def analyze_xrd_batch_bytes(
    file_items: list[tuple[str, bytes]],
    sheet_names: list[str | None] | None = None,
    anode: str = "Cu",
    shape_factor_k: float = 0.9,
    peak_sensitivity: str = "medium",
) -> dict[str, Any]:
    """Analyze 1–50 powder XRD patterns in natural order with summary table & phase candidates."""
    if not (1 <= len(file_items) <= MAX_BATCH_FILES):
        raise ValueError(
            f"Çoklu XRD analizi için 1 ile {MAX_BATCH_FILES} arası dosya gerekir (gelen: {len(file_items)})."
        )

    sorted_recs = _sort_batch_items(file_items, sheet_names=sheet_names)
    series_out: list[dict[str, Any]] = []
    comparison_table: list[dict[str, Any]] = []

    for idx, rec in enumerate(sorted_recs):
        fname = rec["filename"]
        res = analyze_xrd_bytes(
            rec["file_bytes"],
            fname,
            sheet_name=rec["sheet_name"],
            anode=anode,
            shape_factor_k=shape_factor_k,
            peak_sensitivity=peak_sensitivity,
            max_pts=1400,
        )
        sm = res["summary"]
        strongest_pk = max(res["peaks"], key=lambda p: p["relative_intensity_pct"], default=None)
        top_ph = res["phase_matches"][0] if res["phase_matches"] else None
        meta = extract_series_metadata_from_filename(fname)

        series_out.append(
            {
                "index": idx + 1,
                "filename": fname,
                "series_label": meta["series_label"],
                **res,
            }
        )
        comparison_table.append(
            {
                "index": idx + 1,
                "filename": fname,
                "strongest_2theta": sm["strongest_peak_2theta"],
                "d_spacing_a": strongest_pk["d_spacing_a"] if strongest_pk else None,
                "mean_crystallite_nm": sm["mean_crystallite_nm"],
                "crystallinity_index_pct": sm["crystallinity_index_pct"],
                "n_peaks": sm["n_peaks"],
                "top_phase_match": top_ph["phase_name"] if top_ph else None,
                "top_phase_score": top_ph["score"] if top_ph else None,
            }
        )

    cryst_vals = [r["mean_crystallite_nm"] for r in comparison_table if r["mean_crystallite_nm"] is not None]
    ci_vals = [r["crystallinity_index_pct"] for r in comparison_table if r["crystallinity_index_pct"] is not None]
    return {
        "analysis_type": "xrd_batch",
        "n_series": len(series_out),
        "anode": series_out[0]["summary"]["anode"],
        "wavelength_angstrom": series_out[0]["summary"]["wavelength_angstrom"],
        "series": series_out,
        "comparison_table": comparison_table,
        "phase_matches": series_out[0]["phase_matches"],
        "summary": {
            "n_series": len(series_out),
            "anode": series_out[0]["summary"]["anode"],
            "mean_crystallite_across_series_nm": round(float(np.mean(cryst_vals)), 2) if cryst_vals else None,
            "mean_crystallinity_pct": round(float(np.mean(ci_vals)), 1) if ci_vals else None,
            "primary_phase_candidate": comparison_table[0]["top_phase_match"],
        },
    }


def _temp_at_mass_threshold(temp: list[float], mass_pct: list[float], threshold_pct: float) -> float | None:
    t_arr = np.asarray(temp, dtype=np.float64)
    m_arr = np.asarray(mass_pct, dtype=np.float64)
    if len(t_arr) < 2 or float(m_arr[0]) < threshold_pct:
        return None
    for i in range(1, len(m_arr)):
        if m_arr[i] <= threshold_pct:
            m0, m1 = float(m_arr[i - 1]), float(m_arr[i])
            t0, t1 = float(t_arr[i - 1]), float(t_arr[i])
            if abs(m1 - m0) < 1e-9:
                return round(t1, 1)
            frac = (m0 - threshold_pct) / (m0 - m1)
            return round(t0 + frac * (t1 - t0), 1)
    return None


def analyze_tga_batch_bytes(
    file_items: list[tuple[str, bytes]],
    sheet_names: list[str | None] | None = None,
    mode: str = "tga",
) -> dict[str, Any]:
    """Analyze 1–50 TGA or DSC thermograms and compare thermal stability milestones."""
    if not (1 <= len(file_items) <= MAX_BATCH_FILES):
        raise ValueError(
            f"Çoklu TGA/DSC analizi için 1 ile {MAX_BATCH_FILES} arası dosya gerekir (gelen: {len(file_items)})."
        )

    sorted_recs = _sort_batch_items(file_items, sheet_names=sheet_names)
    series_out: list[dict[str, Any]] = []
    comparison_table: list[dict[str, Any]] = []

    for idx, rec in enumerate(sorted_recs):
        fname = rec["filename"]
        res = analyze_tga_bytes(
            rec["file_bytes"], fname, sheet_name=rec["sheet_name"], mode=mode, max_pts=1200
        )
        sm = res["summary"]
        meta = extract_series_metadata_from_filename(fname)

        if res["mode"] == "tga":
            sp = res["spectrum"]
            t5 = _temp_at_mass_threshold(sp["temperature_c"], sp["mass_pct"], 95.0)
            t50 = _temp_at_mass_threshold(sp["temperature_c"], sp["mass_pct"], 50.0)
            comparison_table.append(
                {
                    "index": idx + 1,
                    "filename": fname,
                    "t_5pct_c": t5,
                    "t_50pct_c": t50,
                    "t_max_dtg_c": sm["max_dtg_temp_c"],
                    "total_loss_pct": sm["total_mass_loss_pct"],
                    "residue_pct": sm["residue_pct"],
                }
            )
        else:
            comparison_table.append(
                {
                    "index": idx + 1,
                    "filename": fname,
                    "n_peaks": sm["n_peaks"],
                    "dominant_peak_c": sm["dominant_peak_c"],
                    "dominant_direction": sm["dominant_direction"],
                    "temp_range_c": res["file_info"]["temp_range_c"],
                }
            )

        series_out.append(
            {
                "index": idx + 1,
                "filename": fname,
                "series_label": meta["series_label"],
                **res,
            }
        )

    return {
        "analysis_type": "tga_batch",
        "mode": series_out[0]["mode"],
        "n_series": len(series_out),
        "series": series_out,
        "comparison_table": comparison_table,
        "summary": {
            "mode": series_out[0]["mode"],
            "n_series": len(series_out),
            "first_sample_t5_c": comparison_table[0].get("t_5pct_c") if series_out[0]["mode"] == "tga" else None,
            "last_sample_residue_pct": comparison_table[-1].get("residue_pct") if series_out[0]["mode"] == "tga" else None,
        },
    }


def analyze_chromatography_batch_bytes(
    file_items: list[tuple[str, bytes]],
    sheet_names: list[str | None] | None = None,
    peak_sensitivity: str = "medium",
) -> dict[str, Any]:
    """Analyze 1–50 HPLC/GC chromatograms and track peak area changes across Rt (±0.2)."""
    if not (1 <= len(file_items) <= MAX_BATCH_FILES):
        raise ValueError(
            f"Çoklu HPLC/GC analizi için 1 ile {MAX_BATCH_FILES} arası dosya gerekir (gelen: {len(file_items)})."
        )

    sorted_recs = _sort_batch_items(file_items, sheet_names=sheet_names)
    series_out: list[dict[str, Any]] = []
    comparison_table: list[dict[str, Any]] = []

    for idx, rec in enumerate(sorted_recs):
        fname = rec["filename"]
        res = analyze_chromatography_bytes(
            rec["file_bytes"],
            fname,
            sheet_name=rec["sheet_name"],
            peak_sensitivity=peak_sensitivity,
            max_pts=1400,
        )
        sm = res["summary"]
        meta = extract_series_metadata_from_filename(fname)

        series_out.append(
            {
                "index": idx + 1,
                "filename": fname,
                "series_label": meta["series_label"],
                **res,
            }
        )
        comparison_table.append(
            {
                "index": idx + 1,
                "filename": fname,
                "n_peaks": sm["n_peaks"],
                "dominant_rt": sm["dominant_rt"],
                "dominant_area_pct": sm["dominant_area_pct"],
                "total_area": sm["total_area"],
                "mean_plates_n": sm["mean_plates_n"],
                "min_adjacent_rs": sm["min_adjacent_rs"],
            }
        )

    # Cluster retention times within +-0.20 tolerance across all series
    clusters: list[list[float]] = []
    for s in series_out:
        for pk in s["peaks"]:
            rt_val = float(pk["rt_peak"])
            placed = False
            for cl in clusters:
                if abs(rt_val - float(np.mean(cl))) <= 0.20:
                    cl.append(rt_val)
                    placed = True
                    break
            if not placed:
                clusters.append([rt_val])

    centers = sorted(round(float(np.mean(cl)), 3) for cl in clusters)
    # Keep up to 10 most prominent/frequent Rt windows
    common_tracking: list[dict[str, Any]] = []
    for center in centers:
        per_sample: list[dict[str, Any]] = []
        total_hit_area = 0.0
        for s in series_out:
            candidates = [pk for pk in s["peaks"] if abs(float(pk["rt_peak"]) - center) <= 0.20]
            best = max(candidates, key=lambda pk: pk["area"], default=None)
            if best is not None:
                total_hit_area += float(best["area_pct"])
            per_sample.append(
                {
                    "filename": s["filename"],
                    "rt_peak": best["rt_peak"] if best else None,
                    "area": best["area"] if best else 0.0,
                    "area_pct": best["area_pct"] if best else 0.0,
                }
            )
        common_tracking.append(
            {
                "rt_center": center,
                "score_weight": total_hit_area,
                "samples": per_sample,
            }
        )

    common_tracking.sort(key=lambda item: item["score_weight"], reverse=True)
    common_tracking = sorted(common_tracking[:10], key=lambda item: item["rt_center"])
    for item in common_tracking:
        item.pop("score_weight", None)

    return {
        "analysis_type": "chromatography_batch",
        "n_series": len(series_out),
        "series": series_out,
        "comparison_table": comparison_table,
        "common_peak_tracking": common_tracking,
        "summary": {
            "n_series": len(series_out),
            "n_tracked_rt_windows": len(common_tracking),
            "first_dominant_rt": comparison_table[0]["dominant_rt"],
        },
    }
