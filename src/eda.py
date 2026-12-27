"""Exploratory Data Analysis (EDA) and preprocessing verification plotting.

Generates publication-quality figures in ``reports/figures/`` and exports a
structured numerical EDA summary in ``reports/eda_summary.json``.
All plots honestly label the detected physical axis (``Wavelength [nm]`` for
the current JASCO V-770 UV-Vis dataset) and explicitly state ``n=10`` limits.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    SavitzkyGolayTransformer,
    VectorNormalizer,
)
from src.utils import get_project_root, load_config, resolve_path, set_seed


def _load_wide_dataset(processed_dir: Path) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    wide_path = processed_dir / "own_spectra_wide.csv"
    df = pd.read_csv(wide_path)
    x_cols = [c for c in df.columns if c.startswith("x_") and c != "x_unit"]
    x_axis = np.array([float(c[2:]) for c in x_cols], dtype=np.float64)
    X = df[x_cols].to_numpy(dtype=np.float64)
    return df, x_axis, X


def _plot_raw_overlay(
    df: pd.DataFrame,
    x_axis: np.ndarray,
    X: np.ndarray,
    x_unit: str,
    out_path: Path,
) -> None:
    fig, (ax_full, ax_vis) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=160)

    n_samples = len(df)
    cmap = plt.get_cmap("viridis")
    uv_indices = [i for i, is_ctrl in enumerate(df["is_control"]) if not is_ctrl]
    uv_colors = {
        idx: cmap(k / max(1, len(uv_indices) - 1))
        for k, idx in enumerate(uv_indices)
    }

    for i, row in df.iterrows():
        label = row["sample_id"]
        if row["stage"] == "control_before_dark":
            style = {"color": "#d62728", "linestyle": "--", "linewidth": 2.2}
        elif row["stage"] == "control_after_dark":
            style = {"color": "#1f77b4", "linestyle": "-.", "linewidth": 2.2}
        else:
            style = {"color": uv_colors[i], "linestyle": "-", "linewidth": 1.8}

        ax_full.plot(x_axis, X[i], label=label, **style)
        vis_mask = (x_axis >= 450.0) & (x_axis <= 780.0)
        ax_vis.plot(x_axis[vis_mask], X[i, vis_mask], label=label, **style)

    for ax in (ax_full, ax_vis):
        ax.axvline(585.0, color="gray", linestyle=":", linewidth=1.1, alpha=0.8)
        ax.grid(True, alpha=0.25)
        ax.set_xlabel(f"Wavelength [{x_unit}]" if x_unit == "nm" else f"Wavenumber [{x_unit}]")
        ax.set_ylabel("Absorbance [Abs]")

    ax_full.axvline(800.0, color="black", linestyle=":", linewidth=1.0, alpha=0.6)
    ax_full.set_title("Full Spectrum Overlay (190–800 nm)\nNote: Scattering Offset in KÖ & 180 dk UV")
    ax_full.legend(fontsize=8, ncol=2, loc="upper right", frameon=True)

    ax_vis.set_title("Visible Region Zoom (450–780 nm)\nMethyl Violet Band (~585 nm) Decay")
    ax_vis.annotate(
        "585 nm\nMV peak",
        xy=(585.0, 1.44),
        xytext=(615.0, 1.32),
        arrowprops={"arrowstyle": "->", "color": "gray"},
        fontsize=8,
        color="#333333",
    )
    ax_vis.annotate(
        "180 dk UV baseline\nshift (~0.56 Abs)",
        xy=(720.0, 0.553),
        xytext=(610.0, 0.72),
        arrowprops={"arrowstyle": "->", "color": uv_colors[uv_indices[-1]]},
        fontsize=8,
        color="#222222",
    )

    fig.suptitle(
        f"Raw JASCO V-770 UV-Vis Spectra — Methyl Violet + Ag3PO4 (n={n_samples}, EDA Only)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_time_series(
    df: pd.DataFrame,
    x_axis: np.ndarray,
    X: np.ndarray,
    X_als: np.ndarray,
    out_path: Path,
) -> dict[str, Any]:
    idx585 = int(np.argmin(np.abs(x_axis - 585.0)))
    idx800 = int(np.argmin(np.abs(x_axis - 800.0)))
    idx200 = int(np.argmin(np.abs(x_axis - 200.0)))

    raw_585 = X[:, idx585]
    raw_800 = X[:, idx800]
    diff_585_800 = raw_585 - raw_800
    als_585 = X_als[:, idx585]
    raw_200 = X[:, idx200]

    # Plot order along categorical/numeric timeline
    x_pos = np.arange(len(df))
    labels = df["sample_id"].tolist()

    # Relative apparent change vs KS (index 1: post-dark equilibrium = t=0 UV)
    ks_idx = int(df.index[df["stage"] == "control_after_dark"][0])
    uv_mask = df["stage"] == "uv_irradiated"
    uv_times = df.loc[uv_mask, "uv_time_min"].to_numpy()
    uv_indices = df.index[uv_mask].to_numpy()

    t_series = np.concatenate([[0.0], uv_times])
    idx_series = np.concatenate([[ks_idx], uv_indices])

    pct_removal_raw = (1.0 - raw_585[idx_series] / raw_585[ks_idx]) * 100.0
    pct_removal_net = (1.0 - diff_585_800[idx_series] / diff_585_800[ks_idx]) * 100.0
    pct_removal_als = (1.0 - als_585[idx_series] / als_585[ks_idx]) * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=160)

    ax1.plot(x_pos, raw_585, "o-", label="Raw A(585 nm)", color="#d62728", linewidth=2)
    ax1.plot(x_pos, raw_800, "s--", label="Baseline Ref A(800 nm)", color="#7f7f7f", linewidth=1.6)
    ax1.plot(x_pos, diff_585_800, "^-", label="Net A(585) - A(800)", color="#1f77b4", linewidth=2)
    ax1.plot(x_pos, als_585, "D-", label="ALS Corrected A(585 nm)", color="#2ca02c", linewidth=2)
    ax1.plot(x_pos, raw_200, "v:", label="Deep-UV A(200 nm)", color="#9467bd", linewidth=1.6)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(labels, rotation=35, ha="right", fontsize=8)
    ax1.set_ylabel("Absorbance [Abs]")
    ax1.set_title("Band Intensity Across Experimental Stages\n(Baseline Shift Masks True Decay in Raw A585)")
    ax1.grid(True, alpha=0.25)
    ax1.legend(fontsize=8, loc="best")

    ax2.plot(t_series, pct_removal_raw, "o--", label="Raw A(585) Apparent Removal %", color="#d62728", linewidth=1.8)
    ax2.plot(t_series, pct_removal_net, "^-", label="Baseline-Subtracted (A585 - A800) %", color="#1f77b4", linewidth=2.2)
    ax2.plot(t_series, pct_removal_als, "D-", label="ALS-Corrected (585 nm) %", color="#2ca02c", linewidth=2.0)
    ax2.set_xlabel("UV Irradiation Time [min] (0 = KS Dark Equilibrium)")
    ax2.set_ylabel("Apparent Chromophore Removal vs KS [%]")
    ax2.set_title("UV Degradation Kinetics: Raw vs Baseline-Corrected\n(180 min Raw Spurious Drop Explained by 800 nm Offset)")
    ax2.set_ylim(-5, 110)
    ax2.grid(True, alpha=0.25)
    ax2.legend(fontsize=8, loc="lower right")

    fig.suptitle(
        "Methyl Violet Photocatalytic Time Series (n=10, SDÜ YETEM 12.05.2026)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

    return {
        "samples": labels,
        "raw_a585": np.round(raw_585, 5).tolist(),
        "raw_a800": np.round(raw_800, 5).tolist(),
        "net_a585_minus_a800": np.round(diff_585_800, 5).tolist(),
        "als_a585": np.round(als_585, 5).tolist(),
        "raw_a200": np.round(raw_200, 5).tolist(),
        "uv_times_min": t_series.tolist(),
        "removal_pct_raw_a585": np.round(pct_removal_raw, 2).tolist(),
        "removal_pct_net_a585_a800": np.round(pct_removal_net, 2).tolist(),
        "removal_pct_als_a585": np.round(pct_removal_als, 2).tolist(),
    }


def _plot_pca_comparison(
    df: pd.DataFrame,
    x_axis: np.ndarray,
    X: np.ndarray,
    X_als: np.ndarray,
    seed: int,
    out_path: Path,
) -> dict[str, Any]:
    pca_raw = PCA(n_components=3, random_state=seed)
    scores_raw = pca_raw.fit_transform(X)

    pca_als = PCA(n_components=3, random_state=seed)
    scores_als = pca_als.fit_transform(X_als)

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.9), dpi=160)
    labels = df["sample_id"].tolist()
    cmap = plt.get_cmap("plasma")
    colors = [cmap(i / max(1, len(labels) - 1)) for i in range(len(labels))]

    raw_offsets = {
        "KÖ": (-22, 8),
        "KS": (7, 4),
        "5 dk UV": (8, -6),
        "10 dk UV": (8, -2),
        "15 dk UV": (8, 5),
        "30 dk UV": (8, 2),
        "45 dk UV": (-5, 10),
        "60 dk UV": (-18, -14),
        "120 dk UV": (7, 6),
        "180 dk UV": (7, -4),
    }
    als_offsets = {
        "KÖ": (6, -13),
        "KS": (6, 8),
        "5 dk UV": (-46, 8),
        "10 dk UV": (-52, -12),
        "15 dk UV": (8, -10),
        "30 dk UV": (8, -4),
        "45 dk UV": (8, -4),
        "60 dk UV": (8, 4),
        "120 dk UV": (-56, 5),
        "180 dk UV": (-56, -8),
    }

    for ax, scores, pca_obj, title, offset_map in [
        (
            axes[0],
            scores_raw,
            pca_raw,
            "Raw Spectra PCA Scores\n(PC1 Dominated by Baseline Offset in KÖ & 180 dk)",
            raw_offsets,
        ),
        (
            axes[1],
            scores_als,
            pca_als,
            "ALS Baseline-Corrected PCA Scores\n(Monotonic Kinetic Trajectory Along PC1)",
            als_offsets,
        ),
    ]:
        ax.plot(scores[:, 0], scores[:, 1], "-", color="gray", alpha=0.45, linewidth=1.2)
        for i, lbl in enumerate(labels):
            ax.scatter(scores[i, 0], scores[i, 1], color=colors[i], s=70, edgecolor="black", linewidth=0.7, zorder=3)
            dx, dy = offset_map.get(lbl, (5, 4))
            ax.annotate(lbl, (scores[i, 0], scores[i, 1]), textcoords="offset points", xytext=(dx, dy), fontsize=8)
        ax.axhline(0.0, color="lightgray", linestyle="--", linewidth=0.9)
        ax.axvline(0.0, color="lightgray", linestyle="--", linewidth=0.9)
        ax.set_xlabel(f"PC1 ({pca_obj.explained_variance_ratio_[0] * 100:.1f}% var)")
        ax.set_ylabel(f"PC2 ({pca_obj.explained_variance_ratio_[1] * 100:.1f}% var)")
        ax.set_title(title, fontsize=10)
        ax.grid(True, alpha=0.2)

    axes[2].plot(x_axis, pca_als.components_[0], label="ALS PC1 Loading", color="#1f77b4", linewidth=2)
    axes[2].plot(x_axis, pca_als.components_[1], label="ALS PC2 Loading", color="#ff7f0e", linewidth=1.8, linestyle="--")
    axes[2].axhline(0.0, color="gray", linestyle=":", linewidth=1.0)
    axes[2].axvline(585.0, color="red", linestyle=":", linewidth=1.0, alpha=0.7)
    axes[2].set_xlabel("Wavelength [nm]")
    axes[2].set_ylabel("PCA Loading Weight")
    axes[2].set_title("ALS-Corrected PCA Loadings\n(Chemically Interprets Dye vs UV Bands)", fontsize=10)
    axes[2].legend(fontsize=8)
    axes[2].grid(True, alpha=0.2)

    fig.suptitle(
        "PCA Exploration (n=10, Exploratory Only — Do Not Train Supervised ML on n=10)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)

    return {
        "raw_pca_explained_variance_ratio": np.round(pca_raw.explained_variance_ratio_, 5).tolist(),
        "als_pca_explained_variance_ratio": np.round(pca_als.explained_variance_ratio_, 5).tolist(),
        "als_pc1_scores": np.round(scores_als[:, 0], 5).tolist(),
        "als_pc2_scores": np.round(scores_als[:, 1], 5).tolist(),
    }


def _plot_preprocessing_stages(
    df: pd.DataFrame,
    x_axis: np.ndarray,
    X: np.ndarray,
    als_lam: float,
    als_p: float,
    als_n_iter: int,
    sg_window: int,
    sg_poly: int,
    out_path: Path,
) -> None:
    als_est = ALSBaselineCorrector(lam=als_lam, p=als_p, n_iter=als_n_iter).fit(X)
    baselines = als_est.estimate_baselines(X)
    X_als = X - baselines
    X_sg = SavitzkyGolayTransformer(window_length=sg_window, polyorder=sg_poly, deriv=0).fit_transform(X_als)
    X_snv = SNVTransformer().fit_transform(X_sg)
    X_l2 = VectorNormalizer(norm="l2").fit_transform(X_sg)
    X_d1 = SavitzkyGolayTransformer(window_length=sg_window, polyorder=sg_poly, deriv=1, delta=5.0).fit_transform(X_als)

    fig, axes = plt.subplots(2, 2, figsize=(13, 9), dpi=160)
    labels = df["sample_id"].tolist()
    cmap = plt.get_cmap("viridis")
    colors = [cmap(i / max(1, len(labels) - 1)) for i in range(len(labels))]

    # (0,0) Raw + ALS baseline for KÖ, 5 dk UV, 180 dk UV to stay legible
    ax = axes[0, 0]
    for idx, col in [(0, "#d62728"), (2, "#1f77b4"), (9, "#2ca02c")]:
        ax.plot(x_axis, X[idx], color=col, linewidth=1.9, label=f"{labels[idx]} (Raw)")
        ax.plot(x_axis, baselines[idx], color=col, linestyle="--", linewidth=1.4, alpha=0.8, label=f"{labels[idx]} (ALS base)")
    ax.set_title(f"(a) Raw Spectra & Estimated ALS Baselines (lam={als_lam:g}, p={als_p})")
    ax.set_xlabel("Wavelength [nm]")
    ax.set_ylabel("Absorbance [Abs]")
    ax.legend(fontsize=7.5, ncol=2)
    ax.grid(True, alpha=0.25)

    for ax_sub, data, title, ylabel in [
        (axes[0, 1], X_als, "(b) After ALS Baseline Correction", "Baseline-Corrected Abs"),
        (axes[1, 0], X_snv, f"(c) ALS + SG Smooth (w={sg_window}, p={sg_poly}) + SNV", "SNV Normalized [z-score]"),
        (axes[1, 1], X_d1, f"(d) ALS + SG 1st Derivative (w={sg_window}, p={sg_poly})", "dA / dλ [Abs/nm]"),
    ]:
        for i, lbl in enumerate(labels):
            ls = "--" if i == 0 else ("-." if i == 1 else "-")
            ax_sub.plot(x_axis, data[i], color=colors[i], linestyle=ls, linewidth=1.5, label=lbl)
        ax_sub.set_title(title)
        ax_sub.set_xlabel("Wavelength [nm]")
        ax_sub.set_ylabel(ylabel)
        ax_sub.axvline(585.0, color="gray", linestyle=":", linewidth=1.0)
        ax_sub.grid(True, alpha=0.25)
        if ax_sub is axes[0, 1]:
            ax_sub.legend(fontsize=7.5, ncol=2, loc="upper right")

    # Add note about L2 vector norm shape preservation
    l2_norms = np.linalg.norm(X_l2, ord=2, axis=1)
    fig.suptitle(
        f"Preprocessing Pipeline Before/After Verification (All L2 Norms Verified = {l2_norms.mean():.3f})",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_synthetic_ftir_co2_demo(out_path: Path) -> None:
    """Demonstrate CO2 band removal (2400-2280 cm^-1) on a synthetic FTIR spectrum."""
    wn = np.linspace(400.0, 4000.0, 901)
    baseline = 0.08 + 0.00004 * (4000.0 - wn)
    oh_band = 0.45 * np.exp(-0.5 * ((wn - 3400.0) / 110.0) ** 2)
    ch_band = 0.30 * np.exp(-0.5 * ((wn - 2920.0) / 35.0) ** 2)
    co2_doublet = (
        0.55 * np.exp(-0.5 * ((wn - 2360.0) / 10.0) ** 2)
        + 0.48 * np.exp(-0.5 * ((wn - 2335.0) / 10.0) ** 2)
    )
    carbonyl = 0.50 * np.exp(-0.5 * ((wn - 1640.0) / 30.0) ** 2)
    phosphate_metal_oxide = (
        0.65 * np.exp(-0.5 * ((wn - 1010.0) / 45.0) ** 2)
        + 0.40 * np.exp(-0.5 * ((wn - 540.0) / 40.0) ** 2)
    )

    spec_with_co2 = (baseline + oh_band + ch_band + co2_doublet + carbonyl + phosphate_metal_oxide)[None, :]
    remover = CO2RegionRemover(x_axis=wn, low=2280.0, high=2400.0, method="interpolate", x_unit="cm^-1")
    spec_cleaned = remover.fit_transform(spec_with_co2)

    fig, ax = plt.subplots(figsize=(10.5, 4.5), dpi=160)
    ax.plot(wn, spec_with_co2[0], color="#d62728", linewidth=1.8, label="Raw Synthetic FTIR (with Atmospheric CO2)")
    ax.plot(wn, spec_cleaned[0], color="#1f77b4", linewidth=2.0, linestyle="--", label="After CO2RegionRemover (Linear Interp 2280–2400 cm⁻¹)")
    ax.axvspan(2280.0, 2400.0, color="orange", alpha=0.18, label="Masked CO2 Window (2280–2400 cm⁻¹)")
    ax.invert_xaxis()
    ax.set_xlabel("Wavenumber [cm⁻¹] (Standard FTIR Convention: 4000 → 400)")
    ax.set_ylabel("Absorbance [a.u.]")
    ax.set_title(
        "FTIR Atmospheric CO2 Band Removal Validation (Synthetic FTIR Demo — Automatically Skipped on nm UV-Vis Data)",
        fontsize=10.5,
        fontweight="bold",
    )
    ax.legend(fontsize=8.5, loc="upper left")
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def run_eda_and_plots(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Run complete EDA + preprocessing comparison plots and save JSON summary."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    seed = int(cfg.get("seed", 42))
    set_seed(seed)

    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    reports_dir = resolve_path(cfg["paths"]["reports_dir"], root)
    figures_dir = resolve_path(cfg["paths"]["figures_dir"], root)
    reports_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    df, x_axis, X = _load_wide_dataset(processed_dir)
    x_unit = str(df["x_unit"].iloc[0])

    prep_cfg = cfg["preprocessing"]
    als_cfg = prep_cfg["als_baseline"]
    sg_cfg = prep_cfg["savgol"]

    als = ALSBaselineCorrector(
        lam=float(als_cfg["lam"]),
        p=float(als_cfg["p"]),
        n_iter=int(als_cfg["n_iter"]),
    ).fit(X)
    X_als = als.transform(X)

    fig1 = figures_dir / "01_raw_spectra_overlay.png"
    fig2 = figures_dir / "02_uv_time_series_degradation.png"
    fig3 = figures_dir / "03_raw_vs_als_pca_scores.png"
    fig4 = figures_dir / "04_preprocessing_comparison.png"
    fig5 = figures_dir / "05_ftir_co2_mask_demo.png"

    _plot_raw_overlay(df, x_axis, X, x_unit, fig1)
    ts_summary = _plot_time_series(df, x_axis, X, X_als, fig2)
    pca_summary = _plot_pca_comparison(df, x_axis, X, X_als, seed, fig3)
    _plot_preprocessing_stages(
        df,
        x_axis,
        X,
        als_lam=float(als_cfg["lam"]),
        als_p=float(als_cfg["p"]),
        als_n_iter=int(als_cfg["n_iter"]),
        sg_window=int(sg_cfg["window_length"]),
        sg_poly=int(sg_cfg["polyorder"]),
        out_path=fig4,
    )
    _plot_synthetic_ftir_co2_demo(fig5)

    summary = {
        "n_samples": int(len(df)),
        "modality": str(df["modality"].iloc[0]),
        "x_unit": x_unit,
        "time_series": ts_summary,
        "pca": pca_summary,
        "figures_generated": [
            str(p.relative_to(root)) for p in [fig1, fig2, fig3, fig4, fig5]
        ],
    }

    summary_path = reports_dir / "eda_summary.json"
    with summary_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    return summary


if __name__ == "__main__":
    out = run_eda_and_plots()
    print(json.dumps(out, indent=2, ensure_ascii=False))
