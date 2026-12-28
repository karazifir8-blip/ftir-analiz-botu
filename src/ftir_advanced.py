"""Advanced FTIR chemometrics engine for v5 Workbench.

Provides peak deconvolution (Gaussian / Lorentzian / Pseudo-Voigt), local-baseline
band area integration & index ratios, weighted A - k*B spectral subtraction, and
batch PCA exploratory analysis across 4-20 samples.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import curve_fit, minimize_scalar
from scipy.signal import find_peaks, savgol_filter
from sklearn.decomposition import PCA

from src.inference import (
    MAX_BATCH_DISPLAY_POINTS,
    MAX_BATCH_FILES,
    MAX_DISPLAY_GRID_POINTS,
    SpectrumParseError,
    _extract_peaks,
    compute_snr_diagnostics,
    parse_uploaded_spectrum,
)
from src.preprocess import ALSBaselineCorrector, CO2RegionRemover, SNVTransformer


# ---------------------------------------------------------------------------
# 1. Regional Peak Deconvolution
# ---------------------------------------------------------------------------


def _gaussian_comp(x: np.ndarray, amp: float, center: float, fwhm: float) -> np.ndarray:
    return amp * np.exp(-4.0 * np.log(2.0) * ((x - center) / max(fwhm, 1e-4)) ** 2)


def _lorentzian_comp(x: np.ndarray, amp: float, center: float, fwhm: float) -> np.ndarray:
    return amp / (1.0 + 4.0 * ((x - center) / max(fwhm, 1e-4)) ** 2)


def _pseudo_voigt_comp(
    x: np.ndarray, amp: float, center: float, fwhm: float, eta: float
) -> np.ndarray:
    return amp * (
        eta * (1.0 / (1.0 + 4.0 * ((x - center) / max(fwhm, 1e-4)) ** 2))
        + (1.0 - eta) * np.exp(-4.0 * np.log(2.0) * ((x - center) / max(fwhm, 1e-4)) ** 2)
    )


def _seed_component_centers(xw: np.ndarray, y_obs: np.ndarray, target_k: int) -> list[float]:
    """Propose initial peak centers from maxima + negative 2nd-derivative shoulder minima."""
    span = max(float(np.ptp(y_obs)), 1e-6)
    candidates: list[tuple[float, float]] = []

    pks, _ = find_peaks(y_obs, prominence=0.02 * span, distance=max(2, len(xw) // 25))
    for i in pks.tolist():
        candidates.append((float(y_obs[i]), float(xw[i])))

    win = min(11, len(y_obs) if len(y_obs) % 2 == 1 else len(y_obs) - 1)
    if win >= 5:
        d2 = savgol_filter(y_obs, window_length=win, polyorder=3, deriv=2, mode="interp")
        d2_span = max(float(np.ptp(d2)), 1e-9)
        sh_idx, _ = find_peaks(-d2, prominence=0.05 * d2_span, distance=max(2, len(xw) // 25))
        for i in sh_idx.tolist():
            cx = float(xw[i])
            if all(abs(cx - existing_x) > max(4.0, (xw[-1] - xw[0]) * 0.04) for _, existing_x in candidates):
                candidates.append((float(y_obs[i]) * 0.9, cx))

    candidates.sort(key=lambda t: t[0], reverse=True)
    selected = [cx for _, cx in candidates[:target_k]]
    if len(selected) < target_k:
        lo, hi = float(xw[0]), float(xw[-1])
        pad = 0.12 * (hi - lo)
        grid = np.linspace(lo + pad, hi - pad, target_k).tolist()
        for g in grid:
            if len(selected) >= target_k:
                break
            if all(abs(g - cx) > 3.0 for cx in selected):
                selected.append(float(g))
    selected.sort()
    return selected


def _fit_single_k(
    xw: np.ndarray,
    y_obs: np.ndarray,
    k: int,
    profile: str,
) -> dict[str, Any]:
    lo, hi = float(xw[0]), float(xw[-1])
    win_span = max(hi - lo, 1e-3)
    y_span = max(float(np.max(y_obs)), 1e-6)
    centers_init = _seed_component_centers(xw, y_obs, k)
    init_w = np.clip(win_span / max(k * 1.4, 2.0), 4.0, min(140.0, win_span * 0.75))

    p0: list[float] = []
    lb: list[float] = []
    ub: list[float] = []
    step_p = 4 if profile == "pseudo_voigt" else 3

    for cx in centers_init:
        idx_c = int(np.argmin(np.abs(xw - cx)))
        amp0 = max(float(y_obs[idx_c]) * 0.85, 0.05 * y_span)
        p0.extend([amp0, cx, float(init_w)])
        lb.extend([1e-5 * y_span, lo, 2.0])
        ub.extend([2.2 * y_span, hi, max(win_span * 1.4, 20.0)])
        if profile == "pseudo_voigt":
            p0.append(0.45)
            lb.append(0.0)
            ub.append(1.0)

    def _model_fn(x: np.ndarray, *params: float) -> np.ndarray:
        acc = np.zeros_like(x, dtype=np.float64)
        for j in range(k):
            base = j * step_p
            a, c, w = params[base], params[base + 1], params[base + 2]
            if profile == "lorentzian":
                acc += _lorentzian_comp(x, a, c, w)
            elif profile == "pseudo_voigt":
                acc += _pseudo_voigt_comp(x, a, c, w, params[base + 3])
            else:
                acc += _gaussian_comp(x, a, c, w)
        return acc

    popt, _ = curve_fit(
        _model_fn,
        xw,
        y_obs,
        p0=p0,
        bounds=(lb, ub),
        maxfev=8000,
    )

    y_fit = _model_fn(xw, *popt)
    residual = y_obs - y_fit
    ss_res = float(np.sum(residual ** 2))
    ss_tot = float(np.sum((y_obs - np.mean(y_obs)) ** 2))
    r2 = 1.0 - (ss_res / max(ss_tot, 1e-12)) if ss_tot > 1e-12 else 0.0
    rmse = float(np.sqrt(np.mean(residual ** 2)))
    nrmse_pct = (rmse / max(float(np.ptp(y_obs)), 1e-9)) * 100.0
    n_pts = len(xw)
    n_params = len(popt)
    bic = n_pts * np.log(max(ss_res / max(n_pts, 1), 1e-16)) + n_params * np.log(max(n_pts, 2))

    comps: list[dict[str, Any]] = []
    for j in range(k):
        base = j * step_p
        a, c, w = float(popt[base]), float(popt[base + 1]), float(popt[base + 2])
        eta = float(popt[base + 3]) if profile == "pseudo_voigt" else (1.0 if profile == "lorentzian" else 0.0)
        if profile == "lorentzian":
            curve = _lorentzian_comp(xw, a, c, w)
        elif profile == "pseudo_voigt":
            curve = _pseudo_voigt_comp(xw, a, c, w, eta)
        else:
            curve = _gaussian_comp(xw, a, c, w)
        area = max(0.0, float(np.trapezoid(curve, xw)))
        comps.append(
            {
                "center_cm1": round(c, 2),
                "amplitude": round(a, 5),
                "fwhm_cm1": round(w, 2),
                "eta_lorentz": round(eta, 3),
                "area": round(area, 4),
                "curve": curve,
            }
        )

    total_area = max(sum(item["area"] for item in comps), 1e-12)
    comps.sort(key=lambda c: c["center_cm1"], reverse=True)
    for idx, c in enumerate(comps, start=1):
        c["id"] = idx
        c["area_pct"] = round((c["area"] / total_area) * 100.0, 2)

    return {
        "n_components": k,
        "bic": float(bic),
        "r2": round(float(r2), 5),
        "rmse": round(rmse, 6),
        "nrmse_pct": round(float(nrmse_pct), 3),
        "y_fit": y_fit,
        "y_residual": residual,
        "components": comps,
    }


def deconvolve_ftir_region(
    wavenumbers: list[float] | np.ndarray,
    intensities: list[float] | np.ndarray,
    wn_min: float,
    wn_max: float,
    n_components: str | int = "auto",
    profile: str = "gaussian",
) -> dict[str, Any]:
    """Deconvolve overlapping FTIR bands in ``[wn_min, wn_max]`` into Gaussian/Lorentzian/Pseudo-Voigt."""
    prof_key = (profile or "gaussian").strip().lower()
    if prof_key not in {"gaussian", "lorentzian", "pseudo_voigt"}:
        raise ValueError("Geçersiz profil; 'gaussian', 'lorentzian' veya 'pseudo_voigt' seçin.")

    wn_arr = np.asarray(wavenumbers, dtype=np.float64)
    y_arr = np.asarray(intensities, dtype=np.float64)
    if wn_arr.ndim != 1 or wn_arr.shape != y_arr.shape or len(wn_arr) < 12:
        raise SpectrumParseError("Dekonvolüsyon için geçerli X–Y spektrum dizileri gerekir.")

    valid = np.isfinite(wn_arr) & np.isfinite(y_arr)
    wn_arr, y_arr = wn_arr[valid], y_arr[valid]
    if len(wn_arr) > 1 and wn_arr[0] > wn_arr[-1]:
        order = np.argsort(wn_arr, kind="mergesort")
        wn_arr, y_arr = wn_arr[order], y_arr[order]

    lo, hi = min(float(wn_min), float(wn_max)), max(float(wn_min), float(wn_max))
    if hi - lo < 15.0:
        raise ValueError("Dekonvolüsyon aralığı en az 15 cm⁻¹ genişliğinde olmalıdır.")

    mask = (wn_arr >= lo) & (wn_arr <= hi)
    xw = wn_arr[mask]
    yw = y_arr[mask]
    if len(xw) < 12:
        raise SpectrumParseError(
            f"Seçilen {lo:.1f}–{hi:.1f} cm⁻¹ aralığında en az 12 veri noktası olmalıdır (bulunan: {len(xw)})."
        )

    # Cap dense windows while preserving minimum resolution for fast optimization
    if len(xw) > 360:
        grid = np.linspace(float(xw[0]), float(xw[-1]), 300)
        yw = np.interp(grid, xw, yw)
        xw = grid

    # Local linear endpoint baseline inside selected window
    end_k = min(3, max(1, len(yw) // 15))
    y0_loc = float(np.median(yw[:end_k]))
    y1_loc = float(np.median(yw[-end_k:]))
    base_loc = np.interp(xw, [xw[0], xw[-1]], [y0_loc, y1_loc])
    y_obs = np.maximum(0.0, yw - base_loc)
    if float(np.ptp(y_obs)) < 1e-6:
        raise SpectrumParseError("Seçilen pencerede taban üzerinde anlamlı pik genliği yok.")

    auto_mode = str(n_components).strip().lower() == "auto"
    if auto_mode:
        span = max(float(np.ptp(y_obs)), 1e-6)
        pks, _ = find_peaks(y_obs, prominence=0.03 * span, distance=max(2, len(xw) // 25))
        win = min(11, len(y_obs) if len(y_obs) % 2 == 1 else len(y_obs) - 1)
        n_sh = 0
        if win >= 5:
            d2 = savgol_filter(y_obs, window_length=win, polyorder=3, deriv=2, mode="interp")
            sh, _ = find_peaks(-d2, prominence=0.08 * max(float(np.ptp(d2)), 1e-9), distance=max(2, len(xw) // 25))
            n_sh = len(sh)
        max_auto_k = min(5, max(2, max(len(pks), n_sh) + 1))
        best_fit: dict[str, Any] | None = None
        for k_cand in range(2, max_auto_k + 1):
            try:
                cand_fit = _fit_single_k(xw, y_obs, k_cand, prof_key)
                if best_fit is None or cand_fit["bic"] < best_fit["bic"] - 4.0:
                    best_fit = cand_fit
            except Exception:
                continue
        if best_fit is None:
            raise SpectrumParseError("Seçilen bölgede dekonvolüsyon modeli yakınsayamadı.")
        fit = best_fit
    else:
        try:
            k_req = int(n_components)
        except ValueError as exc:
            raise ValueError("Bileşen sayısı 'auto' veya 2–6 arasında tam sayı olmalıdır.") from exc
        if not (2 <= k_req <= 6):
            raise ValueError("Bileşen sayısı 2 ile 6 arasında olmalıdır.")
        try:
            fit = _fit_single_k(xw, y_obs, k_req, prof_key)
        except Exception as exc:
            raise SpectrumParseError(f"Dekonvolüsyon optimizasyonu yakınsayamadı: {exc}") from exc

    # Reverse all output curves cleanly to standard descending cm^-1 axis
    rev_x = np.round(xw[::-1], 2).tolist()
    out_comps = []
    for c in fit["components"]:
        curve_rev = np.round(c["curve"][::-1], 5).tolist()
        out_comps.append(
            {
                "id": c["id"],
                "center_cm1": c["center_cm1"],
                "amplitude": c["amplitude"],
                "fwhm_cm1": c["fwhm_cm1"],
                "eta_lorentz": c["eta_lorentz"],
                "area": c["area"],
                "area_pct": c["area_pct"],
                "curve": curve_rev,
            }
        )

    return {
        "window_cm1": [round(float(xw[0]), 1), round(float(xw[-1]), 1)],
        "profile": prof_key,
        "auto_selected": auto_mode,
        "n_components": fit["n_components"],
        "r2": fit["r2"],
        "rmse": fit["rmse"],
        "nrmse_pct": fit["nrmse_pct"],
        "x_fit": rev_x,
        "y_observed": np.round(y_obs[::-1], 5).tolist(),
        "y_total_fit": np.round(fit["y_fit"][::-1], 5).tolist(),
        "y_residual": np.round(fit["y_residual"][::-1], 5).tolist(),
        "components": out_comps,
    }


# ---------------------------------------------------------------------------
# 2. Local Band Area Integration & Index Ratios
# ---------------------------------------------------------------------------


def _integrate_window(
    wn_asc: np.ndarray,
    y_asc: np.ndarray,
    w_min: float,
    w_max: float,
    label: str,
) -> dict[str, Any]:
    lo, hi = min(float(w_min), float(w_max)), max(float(w_min), float(w_max))
    if hi - lo < 5.0:
        raise ValueError(f"{label} penceresi çok dar ({lo:.1f}–{hi:.1f} cm⁻¹).")

    mask = (wn_asc >= lo) & (wn_asc <= hi)
    xs = wn_asc[mask]
    ys = y_asc[mask]
    if len(xs) < 4:
        raise SpectrumParseError(
            f"{label} ({lo:.0f}–{hi:.0f} cm⁻¹) bölgesinde yeterli spektrum noktası bulunamadı ({len(xs)})."
        )

    base = np.interp(xs, [xs[0], xs[-1]], [ys[0], ys[-1]])
    y_corr = np.maximum(0.0, ys - base)
    area = max(0.0, float(np.trapezoid(y_corr, xs)))
    pk_i = int(np.argmax(y_corr))

    return {
        "range_cm1": [round(float(xs[0]), 1), round(float(xs[-1]), 1)],
        "area": round(area, 4),
        "peak_max": round(float(y_corr[pk_i]), 4),
        "peak_wn_cm1": round(float(xs[pk_i]), 1),
        "polygon_x": np.round(xs[::-1], 2).tolist(),
        "polygon_y_top": np.round(np.maximum(ys, base)[::-1], 5).tolist(),
        "polygon_y_base": np.round(base[::-1], 5).tolist(),
    }


def compute_ftir_band_ratio(
    wavenumbers: list[float] | np.ndarray,
    intensities: list[float] | np.ndarray,
    a_min: float,
    a_max: float,
    b_min: float,
    b_max: float,
) -> dict[str, Any]:
    """Integrate two FTIR band windows over local linear baselines and compute Area A / Area B."""
    wn_arr = np.asarray(wavenumbers, dtype=np.float64)
    y_arr = np.asarray(intensities, dtype=np.float64)
    if wn_arr.ndim != 1 or wn_arr.shape != y_arr.shape or len(wn_arr) < 12:
        raise SpectrumParseError("İntegrasyon için geçerli spektrum dizileri gerekir.")

    valid = np.isfinite(wn_arr) & np.isfinite(y_arr)
    wn_arr, y_arr = wn_arr[valid], y_arr[valid]
    if len(wn_arr) > 1 and wn_arr[0] > wn_arr[-1]:
        order = np.argsort(wn_arr, kind="mergesort")
        wn_arr, y_arr = wn_arr[order], y_arr[order]

    reg_a = _integrate_window(wn_arr, y_arr, a_min, a_max, "Bölge A")
    reg_b = _integrate_window(wn_arr, y_arr, b_min, b_max, "Bölge B")
    ratio = round(reg_a["area"] / reg_b["area"], 4) if reg_b["area"] > 1e-8 else None

    return {
        "region_a": reg_a,
        "region_b": reg_b,
        "ratio_a_to_b": ratio,
        "peak_height_ratio": (
            round(reg_a["peak_max"] / reg_b["peak_max"], 4) if reg_b["peak_max"] > 1e-8 else None
        ),
    }


# ---------------------------------------------------------------------------
# 3. Weighted Spectral Subtraction: A - k * B
# ---------------------------------------------------------------------------


def subtract_ftir_spectra(
    file_a_bytes: bytes,
    filename_a: str,
    file_b_bytes: bytes,
    filename_b: str,
    factor_k: float = 1.0,
    auto_optimize: bool = False,
    sheet_a: str | None = None,
    sheet_b: str | None = None,
    als_lam: float = 1e5,
) -> dict[str, Any]:
    """Compute baseline-aligned weighted difference ``A - k * B`` and extract net peaks."""
    if not auto_optimize and not (0.0 <= float(factor_k) <= 5.0):
        raise ValueError("Çıkarma katsayısı k 0.0 ile 5.0 arasında olmalıdır.")

    pa = parse_uploaded_spectrum(file_a_bytes, filename_a, sheet_name=sheet_a)
    pb = parse_uploaded_spectrum(file_b_bytes, filename_b, sheet_name=sheet_b)

    lo = max(float(pa.wavenumbers.min()), float(pb.wavenumbers.min()))
    hi = min(4000.0, min(float(pa.wavenumbers.max()), float(pb.wavenumbers.max())))
    if hi - lo < 100.0:
        raise SpectrumParseError(
            f"İki spektrumun ortak dalga sayısı aralığı çok dar ({lo:.1f}–{hi:.1f} cm⁻¹)."
        )

    n_pts = min(max(60, int(round((hi - lo) / 4.0)) + 1), MAX_DISPLAY_GRID_POINTS)
    wn = np.linspace(lo, hi, n_pts, dtype=np.float64)
    raw_mat = np.vstack([np.interp(wn, pa.wavenumbers, pa.absorbance), np.interp(wn, pb.wavenumbers, pb.absorbance)])

    co2 = CO2RegionRemover(x_axis=wn, low=2280.0, high=2400.0, x_unit="cm^-1").fit_transform(raw_mat)
    als = ALSBaselineCorrector(lam=float(als_lam), p=0.01, n_iter=10).fit_transform(co2)
    spec_a = als[0]
    spec_b = als[1]

    k_used = float(factor_k)
    if auto_optimize:
        def _obj(k_val: float) -> float:
            d = spec_a - k_val * spec_b
            neg_pen = np.mean(np.maximum(0.0, -d)) * 3.0
            return float(np.mean(np.abs(d)) + neg_pen)

        res_opt = minimize_scalar(_obj, bounds=(0.05, 3.0), method="bounded")
        k_used = float(res_opt.x)

    diff = spec_a - k_used * spec_b
    peaks_pos, _ = _extract_peaks(wn, np.maximum(0.0, diff), np.maximum(0.0, diff), peak_sensitivity="medium")

    return {
        "analysis_type": "ftir_subtract",
        "file_a": {"filename": pa.filename, "sheet_name": pa.sheet_name},
        "file_b": {"filename": pb.filename, "sheet_name": pb.sheet_name},
        "shared_range_cm1": [round(lo, 1), round(hi, 1)],
        "factor_k": round(k_used, 3),
        "auto_optimized": bool(auto_optimize),
        "wavenumbers_cm1": np.round(wn[::-1], 2).tolist(),
        "spec_a": np.round(spec_a[::-1], 5).tolist(),
        "spec_b": np.round(spec_b[::-1], 5).tolist(),
        "diff": np.round(diff[::-1], 5).tolist(),
        "positive_peaks": peaks_pos[:15],
        "summary": {
            "n_positive_peaks": len(peaks_pos),
            "residual_abs_mean": round(float(np.mean(np.abs(diff))), 4),
            "positive_fraction_pct": round(float(np.mean(diff >= 0.0) * 100.0), 1),
        },
    }


# ---------------------------------------------------------------------------
# 4. Batch PCA Exploratory Analysis (4-50 Spectra)
# ---------------------------------------------------------------------------


def analyze_ftir_batch_pca(
    file_items: list[tuple[str, bytes]],
    analyzer: Any | None = None,
) -> dict[str, Any]:
    """Run leakage-safe CO2+ALS+SNV preprocessing and PCA across 4-50 FTIR spectra."""
    if not (4 <= len(file_items) <= MAX_BATCH_FILES):
        raise ValueError(
            f"Toplu PCA analizi için 4 ile {MAX_BATCH_FILES} arası dosya gerekir (gelen: {len(file_items)})."
        )

    parsed_list = [parse_uploaded_spectrum(b, fn) for fn, b in file_items]
    lo = max(float(p.wavenumbers.min()) for p in parsed_list)
    hi = min(4000.0, min(float(p.wavenumbers.max()) for p in parsed_list))
    if hi - lo < 200.0:
        raise SpectrumParseError(
            f"Numunelerin ortak dalga sayısı aralığı çok dar ({lo:.1f}–{hi:.1f} cm⁻¹)."
        )

    n_pts = min(max(80, int(round((hi - lo) / 4.0)) + 1), MAX_BATCH_DISPLAY_POINTS)
    wn = np.linspace(lo, hi, n_pts, dtype=np.float64)
    raw_mat = np.vstack([np.interp(wn, p.wavenumbers, p.absorbance) for p in parsed_list])

    co2_mat = CO2RegionRemover(x_axis=wn, low=2280.0, high=2400.0, x_unit="cm^-1").fit_transform(raw_mat)
    als_mat = ALSBaselineCorrector(lam=1e5, p=0.01, n_iter=10).fit_transform(co2_mat)
    snv_mat = SNVTransformer().fit_transform(als_mat)

    n_comp = min(3, len(parsed_list) - 1)
    pca = PCA(n_components=n_comp, random_state=42)
    scores = pca.fit_transform(snv_mat)
    evr = [round(float(v * 100.0), 2) for v in pca.explained_variance_ratio_]

    # Robust Euclidean distance from PC-space median centroid for outlier flagging
    # Using median/MAD avoids single-outlier variance inflation masking outliers in N=5 batches.
    pc_med = np.median(scores, axis=0)
    dists = np.linalg.norm(scores - pc_med, axis=1)
    med_d = float(np.median(dists))
    mad_d = float(np.median(np.abs(dists - med_d))) / 0.6745
    outlier_thr = max(med_d * 2.5, med_d + 3.0 * mad_d, 1e-4)

    # Optional superclass inference on production grid
    super_preds: list[str | None] = [None] * len(parsed_list)
    if analyzer is not None:
        try:
            X_model = np.vstack([np.interp(analyzer.wn_axis, p.wavenumbers, p.absorbance) for p in parsed_list])
            super_preds = [str(c) for c in analyzer.pipe_super.predict(X_model)]
        except Exception:
            pass

    samples_out: list[dict[str, Any]] = []
    for idx, parsed in enumerate(parsed_list):
        diag = compute_snr_diagnostics(als_mat[idx])
        sc = scores[idx]
        d_val = float(dists[idx])
        samples_out.append(
            {
                "index": idx + 1,
                "filename": parsed.filename,
                "pc1": round(float(sc[0]), 4),
                "pc2": round(float(sc[1]), 4) if n_comp >= 2 else 0.0,
                "pc3": round(float(sc[2]), 4) if n_comp >= 3 else 0.0,
                "snr": diag["snr"],
                "snr_quality": diag["snr_quality"],
                "predicted_superclass": super_preds[idx],
                "distance_pc": round(d_val, 3),
                "is_outlier": bool(d_val > outlier_thr and len(parsed_list) >= 5),
            }
        )

    load1 = pca.components_[0][::-1]
    load2 = pca.components_[1][::-1] if n_comp >= 2 else np.zeros_like(load1)

    return {
        "analysis_type": "ftir_batch_pca",
        "n_samples": len(parsed_list),
        "shared_range_cm1": [round(lo, 1), round(hi, 1)],
        "wavenumbers_cm1": np.round(wn[::-1], 2).tolist(),
        "explained_variance_pct": evr,
        "pc1_loading": np.round(load1, 5).tolist(),
        "pc2_loading": np.round(load2, 5).tolist(),
        "samples": samples_out,
        "summary": {
            "n_samples": len(parsed_list),
            "n_outliers": sum(1 for s in samples_out if s["is_outlier"]),
            "pc1_var_pct": evr[0] if len(evr) > 0 else 0.0,
            "pc2_var_pct": evr[1] if len(evr) > 1 else 0.0,
            "cum_var_2pc_pct": round(sum(evr[:2]), 2),
        },
    }
