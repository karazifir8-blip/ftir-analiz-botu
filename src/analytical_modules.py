"""Zero-RAM-overhead deterministic analytical engines for UV-Vis, XRD, TGA/DSC, and HPLC/GC.

Uses only NumPy, SciPy, and existing ``src/preprocess.py`` transformers alongside
``parse_generic_xy`` from ``src/inference.py`` so memory footprint stays minimal.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.signal import find_peaks, peak_widths, savgol_filter

from src.inference import (
    MAX_DISPLAY_GRID_POINTS,
    SpectrumParseError,
    _detect_and_convert_y_unit,
    parse_generic_xy,
)
from src.preprocess import ALSBaselineCorrector
from src.xrd_reference import match_xrd_phases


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
) -> dict[str, Any]:
    """Analyze UV-Vis spectrum: auto %T->Abs, λmax peaks, and direct/indirect Tauc Eg."""
    trans_key = (transition_type or "direct").strip().lower()
    if trans_key not in {"direct", "indirect"}:
        raise ValueError("Geçersiz Tauc geçiş tipi; 'direct' veya 'indirect' olmalıdır.")

    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name)
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < 180.0 or x_max > 1200.0 or (x_max - x_min) < 20.0:
        raise SpectrumParseError(
            f"Dalga boyu aralığı UV-Vis sınırı (180–1200 nm) dışında veya çok dar: "
            f"{x_min:.1f}–{x_max:.1f} nm."
        )

    wl, y_u, _ = _to_uniform_grid(parsed.x, parsed.y, min_pts=40, max_pts=3000)
    declared_y = parsed.metadata.get("YUNITS", parsed.metadata.get("Vertical axis", ""))
    abs_y, y_unit_detected, converted = _detect_and_convert_y_unit(y_u, declared_y)
    trans_pct = np.clip(100.0 * (10.0 ** (-np.clip(abs_y, -0.1, 5.0))), 0.0, 112.0)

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
        },
        "spectrum": {
            "wavelengths_nm": np.round(wl, 2).tolist(),
            "absorbance": np.round(abs_y, 5).tolist(),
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
    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name)
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < 2.0 or x_max > 150.0 or (x_max - x_min) < 5.0:
        raise SpectrumParseError(
            f"2θ aralığı XRD sınırı (2°–150°) dışında veya çok dar: {x_min:.2f}°–{x_max:.2f}°."
        )

    tt, y_raw, step_deg = _to_uniform_grid(parsed.x, parsed.y, min_pts=60, max_pts=4000)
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


def analyze_tga_bytes(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
    mode: str = "tga",
) -> dict[str, Any]:
    """Analyze TGA (with DTG steps) or DSC (endo/exo thermal events)."""
    mode_key = (mode or "tga").strip().lower()
    if mode_key not in {"tga", "dsc"}:
        raise ValueError("Geçersiz termal analiz modu; 'tga' veya 'dsc' olmalıdır.")

    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name)
    t_raw = parsed.x.copy()
    y_raw = parsed.y.copy()

    x_unit_hdr = parsed.metadata.get("XUNITS", "").upper()
    kelvin_converted = False
    if (
        "KELVIN" in x_unit_hdr
        or "(K)" in x_unit_hdr
        or x_unit_hdr.endswith(" K")
        or (float(t_raw[-1]) > 1600.0 and float(t_raw[0]) >= 200.0)
    ):
        t_raw = t_raw - 273.15
        kelvin_converted = True

    t_min, t_max = float(t_raw[0]), float(t_raw[-1])
    if t_min < -100.0 or t_max > 1600.0 or (t_max - t_min) < 10.0:
        raise SpectrumParseError(
            f"Sıcaklık ekseni geçerli termal analiz aralığı (-100..1600 °C) dışında: "
            f"{t_min:.1f}–{t_max:.1f} °C."
        )

    temp, y_u, dt = _to_uniform_grid(t_raw, y_raw, min_pts=60, max_pts=2500)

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

        total_loss = round(max(0.0, float(mass_pct[0] - mass_pct[-1])), 2)
        residue = round(float(mass_pct[-1]), 2)
        max_dtg_pk = max(steps, key=lambda s: abs(s["dtg_peak_pct_per_c"]), default=None)

        return {
            "analysis_type": "tga",
            "mode": "tga",
            "file_info": {
                "filename": parsed.filename,
                "format": parsed.file_format,
                "sheet_name": parsed.sheet_name,
                "n_points": parsed.n_points,
                "temp_range_c": [round(t_min, 1), round(t_max, 1)],
                "kelvin_converted": kelvin_converted,
                "converted_to_pct": converted_pct,
            },
            "spectrum": {
                "temperature_c": np.round(temp, 2).tolist(),
                "mass_pct": np.round(mass_pct, 3).tolist(),
                "dtg_pct_per_c": np.round(dtg, 5).tolist(),
            },
            "steps": steps,
            "peaks": steps,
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

    return {
        "analysis_type": "tga",
        "mode": "dsc",
        "file_info": {
            "filename": parsed.filename,
            "format": parsed.file_format,
            "sheet_name": parsed.sheet_name,
            "n_points": parsed.n_points,
            "temp_range_c": [round(t_min, 1), round(t_max, 1)],
            "kelvin_converted": kelvin_converted,
            "converted_to_pct": False,
        },
        "spectrum": {
            "temperature_c": np.round(temp, 2).tolist(),
            "heat_flow": np.round(y_u, 4).tolist(),
            "baseline": np.round(drift, 4).tolist(),
        },
        "steps": [],
        "peaks": dsc_peaks,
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
) -> dict[str, Any]:
    """Analyze HPLC/GC chromatogram: ALS baseline, % peak area, W0.5, plates N, and resolution Rs."""
    sens_key = (peak_sensitivity or "medium").strip().lower()
    if sens_key not in SENSITIVITY_MAP:
        raise ValueError("Geçersiz pik hassasiyeti; 'low', 'medium' veya 'high' seçin.")

    parsed = parse_generic_xy(file_bytes, filename, sheet_name=sheet_name)
    x_min, x_max = float(parsed.x[0]), float(parsed.x[-1])
    if x_min < -1.0 or (x_max - x_min) < 0.05:
        raise SpectrumParseError(
            f"Alıkonma süresi ekseni geçersiz veya çok dar: {x_min:.3f}–{x_max:.3f}."
        )

    rt, y_raw, dt = _to_uniform_grid(parsed.x, parsed.y, min_pts=80, max_pts=4000)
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
