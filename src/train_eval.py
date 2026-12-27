"""Stage 5 (Fair Baseline Models) & Stage 6 (RRUFF <-> INFRA-ART Domain Shift).

All models and scalers run strictly inside scikit-learn Pipelines under
group-aware cross-validation (StratifiedGroupKFold) or Leave-One-Source-Out
evaluation to guarantee zero sample/mineral leakage.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.decomposition import PCA
from sklearn.dummy import DummyClassifier
from sklearn.cross_decomposition import PLSRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelBinarizer, StandardScaler
from sklearn.svm import LinearSVC

from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    SavitzkyGolayTransformer,
    validate_no_group_leakage,
)
from src.utils import get_project_root, load_config, resolve_path, set_seed


class PLSDA(BaseEstimator, ClassifierMixin):
    """Partial Least Squares Discriminant Analysis (PLS-DA) classifier.

    Neden boyle yaptik: Kemometri literaturunde coklu dogrusal baglantiya
    (multicollinearity) sahip spektral veriler icin PLS-DA klasik temel
    referans modelidir.
    """

    def __init__(self, n_components: int = 15) -> None:
        self.n_components = n_components

    def fit(self, X: np.ndarray, y: np.ndarray) -> PLSDA:
        y_arr = np.asarray(y)
        self.classes_ = np.unique(y_arr)
        self._lb = LabelBinarizer()
        Y_bin = self._lb.fit_transform(y_arr)
        if Y_bin.ndim == 1 or Y_bin.shape[1] == 1:
            # Binary case: construct 2-column indicator matrix for clean argmax
            pos = Y_bin.ravel()
            Y_bin = np.column_stack([1 - pos, pos])
        n_comp = min(self.n_components, X.shape[0] - 1, X.shape[1])
        self._pls = PLSRegression(n_components=max(1, n_comp))
        self._pls.fit(X, Y_bin)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        scores = self._pls.predict(X)
        idx = np.argmax(scores, axis=1)
        return self.classes_[idx]


def _build_spectral_preprocessor(
    variant: str,
    wn_axis: np.ndarray,
    cfg: dict[str, Any],
) -> Pipeline | None:
    prep_cfg = cfg["preprocessing"]
    als_lam = float(prep_cfg["als_baseline"]["lam_ftir_default"])
    als_p = float(prep_cfg["als_baseline"]["p"])
    als_iter = int(prep_cfg["als_baseline"]["n_iter"])
    sg_win = int(prep_cfg["savgol"]["window_length_ftir_default"])
    sg_poly = int(prep_cfg["savgol"]["polyorder"])
    co2_low = float(prep_cfg["co2_band"]["min_wavenumber"])
    co2_high = float(prep_cfg["co2_band"]["max_wavenumber"])
    step = float(cfg["open_ftir"]["grid_step_cm1"])

    if variant == "raw":
        return None
    if variant == "als_snv":
        return Pipeline(
            [
                ("co2", CO2RegionRemover(x_axis=wn_axis, low=co2_low, high=co2_high, x_unit="cm^-1")),
                ("als", ALSBaselineCorrector(lam=als_lam, p=als_p, n_iter=als_iter)),
                ("snv", SNVTransformer()),
            ]
        )
    if variant == "als_sg1_snv":
        return Pipeline(
            [
                ("co2", CO2RegionRemover(x_axis=wn_axis, low=co2_low, high=co2_high, x_unit="cm^-1")),
                ("als", ALSBaselineCorrector(lam=als_lam, p=als_p, n_iter=als_iter)),
                ("sg1", SavitzkyGolayTransformer(window_length=sg_win, polyorder=sg_poly, deriv=1, delta=step)),
                ("snv", SNVTransformer()),
            ]
        )
    raise ValueError(f"Unknown preprocessing variant: {variant}")


def _build_model_map(cfg: dict[str, Any], seed: int) -> dict[str, BaseEstimator]:
    mod_cfg = cfg.get("modeling", {})
    return {
        "DummyMajority": DummyClassifier(strategy="most_frequent"),
        "PLSDA": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", PLSDA(n_components=int(mod_cfg.get("pls_n_components", 15)))),
            ]
        ),
        "LogisticRegression": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        C=float(mod_cfg.get("logreg_c", 1.0)),
                        max_iter=2000,
                        class_weight="balanced",
                        random_state=seed,
                    ),
                ),
            ]
        ),
        "LinearSVC": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LinearSVC(
                        C=float(mod_cfg.get("linearsvc_c", 1.0)),
                        dual=False,
                        max_iter=10000,
                        tol=1e-3,
                        class_weight="balanced",
                        random_state=seed,
                    ),
                ),
            ]
        ),
        "RandomForest": Pipeline(
            [
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=int(mod_cfg.get("rf_n_estimators", 300)),
                        class_weight="balanced",
                        random_state=seed,
                        n_jobs=-1,
                    ),
                )
            ]
        ),
    }


def _evaluate_grouped_cv(
    X_pre_map: dict[str, np.ndarray],
    y: np.ndarray,
    groups: np.ndarray,
    dataset_name: str,
    cfg: dict[str, Any],
    seed: int,
    n_splits: int = 5,
) -> list[dict[str, Any]]:
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    splits = list(splitter.split(next(iter(X_pre_map.values())), y, groups))
    validate_no_group_leakage(splits, groups)

    models = _build_model_map(cfg, seed)
    results: list[dict[str, Any]] = []

    for prep_name, X_mat in X_pre_map.items():
        for model_name, base_est in models.items():
            fold_macro_f1, fold_bal_acc, fold_acc = [], [], []
            oof_true, oof_pred = [], []
            t0 = time.perf_counter()

            for tr_idx, va_idx in splits:
                est = clone(base_est)
                est.fit(X_mat[tr_idx], y[tr_idx])
                pred = est.predict(X_mat[va_idx])
                fold_macro_f1.append(f1_score(y[va_idx], pred, average="macro", zero_division=0))
                fold_bal_acc.append(balanced_accuracy_score(y[va_idx], pred))
                fold_acc.append(accuracy_score(y[va_idx], pred))
                oof_true.extend(y[va_idx].tolist())
                oof_pred.extend(pred.tolist())

            elapsed = time.perf_counter() - t0
            results.append(
                {
                    "benchmark": dataset_name,
                    "preprocessing": prep_name,
                    "model": model_name,
                    "n_samples": int(len(y)),
                    "n_groups": int(len(np.unique(groups))),
                    "n_classes": int(len(np.unique(y))),
                    "macro_f1_mean": float(np.mean(fold_macro_f1)),
                    "macro_f1_std": float(np.std(fold_macro_f1)),
                    "oof_macro_f1": float(f1_score(oof_true, oof_pred, average="macro", zero_division=0)),
                    "bal_acc_mean": float(np.mean(fold_bal_acc)),
                    "bal_acc_std": float(np.std(fold_bal_acc)),
                    "acc_mean": float(np.mean(fold_acc)),
                    "fit_eval_sec": round(elapsed, 2),
                }
            )

    return results


def _evaluate_cross_domain(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    direction_name: str,
    prep_name: str,
    cfg: dict[str, Any],
    seed: int,
    shared_classes: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    models = _build_model_map(cfg, seed)
    rows: list[dict[str, Any]] = []
    best_model_details: dict[str, Any] = {}
    best_f1 = -1.0

    for model_name, base_est in models.items():
        est = clone(base_est)
        est.fit(X_train, y_train)
        pred = est.predict(X_test)
        macro_f1 = float(f1_score(y_test, pred, average="macro", zero_division=0))
        bal_acc = float(balanced_accuracy_score(y_test, pred))
        acc = float(accuracy_score(y_test, pred))
        per_class = classification_report(
            y_test, pred, labels=shared_classes, output_dict=True, zero_division=0
        )

        rows.append(
            {
                "experiment": direction_name,
                "preprocessing": prep_name,
                "model": model_name,
                "n_train": int(len(y_train)),
                "n_test": int(len(y_test)),
                "macro_f1": macro_f1,
                "balanced_accuracy": bal_acc,
                "accuracy": acc,
                "per_class_f1": {
                    cls: round(float(per_class[cls]["f1-score"]), 4) for cls in shared_classes
                },
            }
        )

        if model_name != "DummyMajority" and macro_f1 > best_f1:
            best_f1 = macro_f1
            cm = confusion_matrix(y_test, pred, labels=shared_classes)
            best_model_details = {
                "model": model_name,
                "preprocessing": prep_name,
                "macro_f1": macro_f1,
                "balanced_accuracy": bal_acc,
                "accuracy": acc,
                "confusion_matrix": cm.tolist(),
                "labels": shared_classes,
            }

    return rows, best_model_details


def _plot_harmonized_mean_spectra_and_domain_pca(
    shared_df: pd.DataFrame,
    X_raw: np.ndarray,
    X_als_snv: np.ndarray,
    wn_axis: np.ndarray,
    shared_classes: list[str],
    seed: int,
    out_path: Path,
) -> dict[str, Any]:
    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5), dpi=160)

    # Top row: Mean raw absorbance vs ALS+SNV for RRUFF and INFRA-ART on Carbonate & Silicate
    for ax, mat, title in [
        (axes[0, 0], X_raw, "(a) Harmonized Absorbance Class Means (Raw Scale)"),
        (axes[0, 1], X_als_snv, "(b) After CO2 Interp + ALS Baseline + SNV"),
    ]:
        for cls, color in [("Carbonate", "#1f77b4"), ("Silicate", "#d62728"), ("Oxide_Hydroxide", "#2ca02c")]:
            for src, ls in [("RRUFF", "-"), ("INFRA-ART", "--")]:
                mask = (shared_df["chem_class"] == cls) & (shared_df["source"] == src)
                if np.any(mask):
                    mean_spec = mat[mask.to_numpy()].mean(axis=0)
                    ax.plot(wn_axis, mean_spec, linestyle=ls, color=color, linewidth=1.6, label=f"{cls} ({src})")
        ax.invert_xaxis()
        ax.set_xlabel("Wavenumber [cm⁻¹]")
        ax.set_ylabel("Intensity")
        ax.set_title(title)
        ax.grid(True, alpha=0.25)
        if ax is axes[0, 0]:
            ax.legend(fontsize=7.5, ncol=2, loc="upper left")

    # Bottom row: PCA colored by source (RRUFF vs INFRA-ART)
    pca_info: dict[str, Any] = {}
    for ax, mat, key, title in [
        (axes[1, 0], X_raw, "raw", "(c) Domain Shift PCA — Raw Harmonized Absorbance"),
        (axes[1, 1], X_als_snv, "als_snv", "(d) Domain Shift PCA — After ALS + SNV"),
    ]:
        pca = PCA(n_components=2, random_state=seed)
        scores = pca.fit_transform(mat)
        for src, col, marker in [("RRUFF", "#1f77b4", "o"), ("INFRA-ART", "#ff7f0e", "^")]:
            m = (shared_df["source"] == src).to_numpy()
            ax.scatter(scores[m, 0], scores[m, 1], c=col, marker=marker, alpha=0.55, s=26, label=f"{src} (n={m.sum()})")
        ax.set_xlabel(f"PC1 ({pca.explained_variance_ratio_[0]*100:.1f}% var)")
        ax.set_ylabel(f"PC2 ({pca.explained_variance_ratio_[1]*100:.1f}% var)")
        ax.set_title(title)
        ax.grid(True, alpha=0.25)
        ax.legend(fontsize=8)
        pca_info[key] = np.round(pca.explained_variance_ratio_, 4).tolist()

    fig.suptitle(
        "RRUFF vs INFRA-ART Harmonized Spectra & Instrumental Domain Shift (n=1,142 Pure Inorganic)",
        fontsize=12.5,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return pca_info


def _plot_stage5_baselines(stage5_df: pd.DataFrame, out_path: Path) -> None:
    benchmarks = [
        ("RRUFF_Inorganic_5Class", "RRUFF 5-Class Inorganic\n(Grouped by Mineral, n=666)"),
        ("INFRA_ART_Inorganic_5Class", "INFRA-ART 5-Class Inorganic\n(Grouped by Material, n=476)"),
        ("INFRA_ART_Inorganic_vs_Organic", "INFRA-ART Inorganic vs Organic/Paint\n(Grouped by Material, n=1,066)"),
    ]
    models_order = ["DummyMajority", "PLSDA", "LogisticRegression", "LinearSVC", "RandomForest"]
    preps_order = ["raw", "als_snv", "als_sg1_snv"]
    colors = {"raw": "#7f7f7f", "als_snv": "#1f77b4", "als_sg1_snv": "#2ca02c"}

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.2), dpi=160, sharey=True)
    x = np.arange(len(models_order))
    width = 0.25

    for ax, (bkey, btitle) in zip(axes, benchmarks):
        sub = stage5_df[stage5_df["benchmark"] == bkey]
        for j, prep in enumerate(preps_order):
            psub = sub[sub["preprocessing"] == prep].set_index("model").reindex(models_order)
            means = psub["macro_f1_mean"].to_numpy()
            stds = psub["macro_f1_std"].to_numpy()
            ax.bar(
                x + (j - 1) * width,
                means,
                width=width,
                yerr=stds,
                capsize=2.5,
                color=colors[prep],
                alpha=0.88,
                label=prep,
            )
        ax.set_xticks(x)
        ax.set_xticklabels(models_order, rotation=28, ha="right", fontsize=8.5)
        ax.set_ylim(0, 1.05)
        ax.set_title(btitle, fontsize=10)
        ax.grid(True, axis="y", alpha=0.25)
        if ax is axes[0]:
            ax.set_ylabel("5-Fold Group CV Macro-F1")
            ax.legend(title="Preprocessing", fontsize=8, loc="upper left")

    fig.suptitle(
        "Stage 5: Fair Leakage-Free Baseline Model Comparison (StratifiedGroupKFold, seed=42)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_stage6_domain_shift(
    stage5_df: pd.DataFrame,
    stage6_df: pd.DataFrame,
    best_r2i: dict[str, Any],
    best_i2r: dict[str, Any],
    out_path: Path,
) -> None:
    fig = plt.figure(figsize=(15.5, 9.2), dpi=160)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.0])

    # Top panel (spanning 2 cols): In-domain CV vs RRUFF->INFRA-ART vs INFRA-ART->RRUFF
    ax_top = fig.add_subplot(gs[0, :])
    models = ["PLSDA", "LogisticRegression", "LinearSVC", "RandomForest"]
    preps = ["raw", "als_snv", "als_sg1_snv"]

    labels_x = []
    in_domain_vals = []
    r2i_vals = []
    i2r_vals = []

    for m in models:
        for p in preps:
            labels_x.append(f"{m}\n({p})")
            v_rruff = stage5_df[
                (stage5_df["benchmark"] == "RRUFF_Inorganic_5Class")
                & (stage5_df["model"] == m)
                & (stage5_df["preprocessing"] == p)
            ]["macro_f1_mean"].iloc[0]
            v_ia = stage5_df[
                (stage5_df["benchmark"] == "INFRA_ART_Inorganic_5Class")
                & (stage5_df["model"] == m)
                & (stage5_df["preprocessing"] == p)
            ]["macro_f1_mean"].iloc[0]
            in_domain_vals.append(0.5 * (v_rruff + v_ia))

            r2i_vals.append(
                stage6_df[
                    (stage6_df["experiment"] == "RRUFF_to_INFRA_ART")
                    & (stage6_df["model"] == m)
                    & (stage6_df["preprocessing"] == p)
                ]["macro_f1"].iloc[0]
            )
            i2r_vals.append(
                stage6_df[
                    (stage6_df["experiment"] == "INFRA_ART_to_RRUFF")
                    & (stage6_df["model"] == m)
                    & (stage6_df["preprocessing"] == p)
                ]["macro_f1"].iloc[0]
            )

    x = np.arange(len(labels_x))
    w = 0.26
    ax_top.bar(x - w, in_domain_vals, width=w, color="#4c72b0", label="Mean In-Domain Group-CV Macro-F1")
    ax_top.bar(x, r2i_vals, width=w, color="#dd8452", label="Cross-Domain: Train RRUFF → Test INFRA-ART")
    ax_top.bar(x + w, i2r_vals, width=w, color="#55a868", label="Cross-Domain: Train INFRA-ART → Test RRUFF")
    ax_top.set_xticks(x)
    ax_top.set_xticklabels(labels_x, fontsize=7.8)
    ax_top.set_ylim(0, 1.0)
    ax_top.set_ylabel("Macro-F1 Score (5 Inorganic Classes)")
    ax_top.set_title("Stage 6: In-Domain Group-CV vs Cross-Domain (RRUFF ↔ INFRA-ART) Macro-F1")
    ax_top.grid(True, axis="y", alpha=0.25)
    ax_top.legend(fontsize=8.5, loc="upper right")

    # Bottom confusion matrices for best RRUFF->INFRA-ART and INFRA-ART->RRUFF
    for col_idx, (details, title_prefix) in enumerate(
        [(best_r2i, "Train RRUFF → Test INFRA-ART"), (best_i2r, "Train INFRA-ART → Test RRUFF")]
    ):
        ax_cm = fig.add_subplot(gs[1, col_idx])
        cm = np.asarray(details["confusion_matrix"], dtype=float)
        row_sums = np.maximum(cm.sum(axis=1, keepdims=True), 1.0)
        cm_norm = cm / row_sums
        cls_labels = details["labels"]
        im = ax_cm.imshow(cm_norm, cmap="Blues", vmin=0.0, vmax=1.0)
        ax_cm.set_xticks(np.arange(len(cls_labels)))
        ax_cm.set_yticks(np.arange(len(cls_labels)))
        ax_cm.set_xticklabels(cls_labels, rotation=28, ha="right", fontsize=8)
        ax_cm.set_yticklabels(cls_labels, fontsize=8)
        ax_cm.set_xlabel("Predicted Class")
        ax_cm.set_ylabel("True Class")
        ax_cm.set_title(
            f"{title_prefix}\nBest: {details['model']} ({details['preprocessing']}) — Macro-F1={details['macro_f1']:.3f}",
            fontsize=9.5,
        )
        for i in range(cm.shape[0]):
            for j in range(cm.shape[1]):
                val_txt = f"{int(cm[i, j])}\n({cm_norm[i, j]*100:.0f}%)"
                ax_cm.text(
                    j,
                    i,
                    val_txt,
                    ha="center",
                    va="center",
                    fontsize=7.5,
                    color="white" if cm_norm[i, j] > 0.55 else "black",
                )
        fig.colorbar(im, ax=ax_cm, fraction=0.046, pad=0.04)

    fig.suptitle(
        "Stage 6 Domain Shift Evaluation: ATR-FTIR (INFRA-ART) ↔ Heterogeneous IR (RRUFF)",
        fontsize=12.5,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def run_stage5_and_stage6(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Execute Stage 5 (Baselines) and Stage 6 (Domain Shift / LOSO) end-to-end."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    seed = int(cfg.get("seed", 42))
    set_seed(seed)

    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    reports_dir = resolve_path(cfg["paths"]["reports_dir"], root)
    figures_dir = resolve_path(cfg["paths"]["figures_dir"], root)
    reports_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(processed_dir / "open_harmonized_wide.csv")
    wn_cols = [c for c in df.columns if c.startswith("wn_")]
    wn_axis = np.array([float(c[3:]) for c in wn_cols], dtype=np.float64)
    X_all = df[wn_cols].to_numpy(dtype=np.float64)

    # Precompute row-wise stateless preprocessing matrices once per variant
    # (Neden boyle yaptik: Tum on isleme adimlari satir-bazli oldugundan ornekler
    # arasi sizinti olmaz; bir kez hesaplamak CV dongusunu hizlandirir.)
    prep_variants = ["raw", "als_snv", "als_sg1_snv"]
    X_all_prep: dict[str, np.ndarray] = {"raw": X_all}
    for var in ["als_snv", "als_sg1_snv"]:
        pipe = _build_spectral_preprocessor(var, wn_axis, cfg)
        assert pipe is not None
        X_all_prep[var] = pipe.fit_transform(X_all)

    shared_classes = sorted(cfg["open_ftir"]["shared_inorganic_classes"])
    n_splits = int(cfg["validation"]["n_splits"])

    # --- STAGE 5 BENCHMARKS ---
    stage5_rows: list[dict[str, Any]] = []

    # 5A: RRUFF 5-Class Inorganic
    m_rruff = (df["source"] == "RRUFF") & (df["chem_class"].isin(shared_classes))
    idx_rruff = np.where(m_rruff.to_numpy())[0]
    stage5_rows.extend(
        _evaluate_grouped_cv(
            {k: v[idx_rruff] for k, v in X_all_prep.items()},
            df.loc[m_rruff, "chem_class"].to_numpy(),
            df.loc[m_rruff, "group_id"].to_numpy(),
            "RRUFF_Inorganic_5Class",
            cfg,
            seed,
            n_splits=n_splits,
        )
    )

    # 5B: INFRA-ART 5-Class Inorganic
    m_ia = (df["source"] == "INFRA-ART") & (df["chem_class"].isin(shared_classes))
    idx_ia = np.where(m_ia.to_numpy())[0]
    stage5_rows.extend(
        _evaluate_grouped_cv(
            {k: v[idx_ia] for k, v in X_all_prep.items()},
            df.loc[m_ia, "chem_class"].to_numpy(),
            df.loc[m_ia, "group_id"].to_numpy(),
            "INFRA_ART_Inorganic_5Class",
            cfg,
            seed,
            n_splits=n_splits,
        )
    )

    # 5C: INFRA-ART Pure Inorganic vs Organic_or_Paint (excluding Mixed_Inorganic)
    m_ia_bin = (df["source"] == "INFRA-ART") & (df["chem_class"] != "Mixed_Inorganic")
    idx_ia_bin = np.where(m_ia_bin.to_numpy())[0]
    y_ia_bin = np.where(
        df.loc[m_ia_bin, "material_superclass"].to_numpy() == "Organic_or_Paint",
        "Organic_or_Paint",
        "Pure_Inorganic",
    )
    stage5_rows.extend(
        _evaluate_grouped_cv(
            {k: v[idx_ia_bin] for k, v in X_all_prep.items()},
            y_ia_bin,
            df.loc[m_ia_bin, "group_id"].to_numpy(),
            "INFRA_ART_Inorganic_vs_Organic",
            cfg,
            seed,
            n_splits=n_splits,
        )
    )

    # 5D: Pooled RRUFF + INFRA-ART 5-Class Inorganic
    m_pool = df["chem_class"].isin(shared_classes)
    idx_pool = np.where(m_pool.to_numpy())[0]
    stage5_rows.extend(
        _evaluate_grouped_cv(
            {k: v[idx_pool] for k, v in X_all_prep.items()},
            df.loc[m_pool, "chem_class"].to_numpy(),
            df.loc[m_pool, "group_id"].to_numpy(),
            "Pooled_Inorganic_5Class",
            cfg,
            seed,
            n_splits=n_splits,
        )
    )

    stage5_df = pd.DataFrame(stage5_rows)
    stage5_df.to_csv(reports_dir / "stage5_baseline_results.csv", index=False)

    # --- STAGE 6: DOMAIN SHIFT / LEAVE-ONE-SOURCE-OUT ---
    stage6_rows: list[dict[str, Any]] = []
    best_r2i: dict[str, Any] = {"macro_f1": -1.0}
    best_i2r: dict[str, Any] = {"macro_f1": -1.0}

    y_rruff = df.loc[m_rruff, "chem_class"].to_numpy()
    y_ia = df.loc[m_ia, "chem_class"].to_numpy()

    for prep in prep_variants:
        X_r = X_all_prep[prep][idx_rruff]
        X_i = X_all_prep[prep][idx_ia]

        r2i_rows, r2i_best = _evaluate_cross_domain(
            X_r, y_rruff, X_i, y_ia, "RRUFF_to_INFRA_ART", prep, cfg, seed, shared_classes
        )
        stage6_rows.extend(r2i_rows)
        if r2i_best and r2i_best["macro_f1"] > best_r2i["macro_f1"]:
            best_r2i = r2i_best

        i2r_rows, i2r_best = _evaluate_cross_domain(
            X_i, y_ia, X_r, y_rruff, "INFRA_ART_to_RRUFF", prep, cfg, seed, shared_classes
        )
        stage6_rows.extend(i2r_rows)
        if i2r_best and i2r_best["macro_f1"] > best_i2r["macro_f1"]:
            best_i2r = i2r_best

    # Experiment 6B: Within-INFRA-ART Supplier Shift (Kremer Pigments vs Other Suppliers)
    ia_sub_df = df.loc[m_ia].copy()
    is_kremer = (ia_sub_df["supplier_or_locality"] == "Kremer Pigments").to_numpy()
    # Keep only classes present in both splits (note Phosphate check)
    supplier_rows: list[dict[str, Any]] = []
    for direction, tr_mask, te_mask in [
        ("INFRA_ART_Kremer_to_Others", is_kremer, ~is_kremer),
        ("INFRA_ART_Others_to_Kremer", ~is_kremer, is_kremer),
    ]:
        # Remove groups with identical normalized mineral/pigment name across suppliers to avoid overlap leakage!
        tr_df = ia_sub_df.iloc[np.where(tr_mask)[0]]
        te_df = ia_sub_df.iloc[np.where(te_mask)[0]]
        overlap_groups = set(tr_df["group_id"]) & set(te_df["group_id"])
        te_clean_mask = te_mask & (~ia_sub_df["group_id"].isin(overlap_groups).to_numpy())
        present_classes = sorted(set(ia_sub_df.loc[tr_mask, "chem_class"]) & set(ia_sub_df.loc[te_clean_mask, "chem_class"]))
        for prep in ["raw", "als_snv"]:
            X_tr_s = X_all_prep[prep][idx_ia[tr_mask]]
            y_tr_s = y_ia[tr_mask]
            X_te_s = X_all_prep[prep][idx_ia[te_clean_mask]]
            y_te_s = y_ia[te_clean_mask]
            s_rows, _ = _evaluate_cross_domain(
                X_tr_s, y_tr_s, X_te_s, y_te_s, direction, prep, cfg, seed, present_classes
            )
            supplier_rows.extend(s_rows)

    stage6_df = pd.DataFrame(stage6_rows)
    supplier_df = pd.DataFrame(supplier_rows)
    stage6_df.to_csv(reports_dir / "stage6_domain_shift_results.csv", index=False)
    supplier_df.to_csv(reports_dir / "stage6_supplier_shift_results.csv", index=False)

    # Experiment 6C: Shared Exact-Mineral Cosine Similarity (RRUFF vs INFRA-ART)
    rruff_shared_df = df.loc[m_pool & (df["source"] == "RRUFF")].copy()
    ia_shared_df = df.loc[m_pool & (df["source"] == "INFRA-ART")].copy()
    rruff_min_norm = {
        row["label"].lower().strip(): idx for idx, row in rruff_shared_df.iterrows()
    }
    matched_sims: list[dict[str, Any]] = []
    seen_minerals: set[str] = set()
    for ia_idx, ia_row in ia_shared_df.iterrows():
        key = ia_row["label"].lower().strip()
        if key in rruff_min_norm and key not in seen_minerals:
            seen_minerals.add(key)
            r_idx = rruff_min_norm[key]
            sim_raw = float(cosine_similarity(X_all_prep["raw"][[ia_idx]], X_all_prep["raw"][[r_idx]])[0, 0])
            sim_als = float(cosine_similarity(X_all_prep["als_snv"][[ia_idx]], X_all_prep["als_snv"][[r_idx]])[0, 0])
            sim_sg1 = float(cosine_similarity(X_all_prep["als_sg1_snv"][[ia_idx]], X_all_prep["als_sg1_snv"][[r_idx]])[0, 0])
            matched_sims.append(
                {
                    "mineral": ia_row["label"],
                    "chem_class": ia_row["chem_class"],
                    "cos_raw": round(sim_raw, 4),
                    "cos_als_snv": round(sim_als, 4),
                    "cos_als_sg1_snv": round(sim_sg1, 4),
                }
            )

    # Experiment 6D: Zero-shot inference check on user's 3 real JASCO ATR-FTIR catalyst spectra
    # (Strictly test-only; never included in training or cross-validation!)
    own_ftir_path = processed_dir / "own_ftir_harmonized_wide.csv"
    own_ftir_zeroshot: list[dict[str, Any]] = []
    if own_ftir_path.exists():
        own_df = pd.read_csv(own_ftir_path)
        X_own_raw = own_df[wn_cols].to_numpy(dtype=np.float64)
        pipe_als_snv = _build_spectral_preprocessor("als_snv", wn_axis, cfg)
        assert pipe_als_snv is not None
        X_own_als = pipe_als_snv.fit_transform(X_own_raw)

        # Train Pooled RF (als_snv) & INFRA-ART LogReg (als_snv) on open data only
        rf_pool = clone(_build_model_map(cfg, seed)["RandomForest"]).fit(
            X_all_prep["als_snv"][idx_pool], df.loc[m_pool, "chem_class"].to_numpy()
        )
        rf_rruff = clone(_build_model_map(cfg, seed)["RandomForest"]).fit(
            X_all_prep["als_snv"][idx_rruff], y_rruff
        )
        pred_pool = rf_pool.predict(X_own_als)
        prob_pool = rf_pool.predict_proba(X_own_als)
        pred_rruff = rf_rruff.predict(X_own_als)
        cls_names = list(rf_pool.classes_)

        for i, row in own_df.iterrows():
            top_probs = {
                cls_names[k]: round(float(prob_pool[i, k]), 4)
                for k in np.argsort(prob_pool[i])[::-1]
            }
            own_ftir_zeroshot.append(
                {
                    "sample_id": row["sample_id"],
                    "stage": row["stage"],
                    "pred_pooled_rf_als_snv": str(pred_pool[i]),
                    "pred_rruff_rf_als_snv": str(pred_rruff[i]),
                    "pooled_rf_probs": top_probs,
                }
            )

        # Plot own 3 catalyst ATR-FTIR spectra (Absorbance)
        fig9 = figures_dir / "09_own_catalyst_ftir_spectra.png"
        fig, (ax_raw, ax_als) = plt.subplots(1, 2, figsize=(13, 4.8), dpi=160)
        for i, row in own_df.iterrows():
            lbl = f"{row['sample_id']} → Pred: {pred_pool[i]}"
            ax_raw.plot(wn_axis, X_own_raw[i], linewidth=1.8, label=row["sample_id"])
            ax_als.plot(wn_axis, X_own_als[i], linewidth=1.8, label=lbl)
        for ax, t in [
            (ax_raw, "Own JASCO FT/IR-4700typeA ATR Spectra (Absorbance)"),
            (ax_als, "After ALS + SNV & Zero-Shot Open-Model Prediction"),
        ]:
            ax.invert_xaxis()
            ax.axvline(939.0, color="purple", linestyle=":", linewidth=1.0, alpha=0.7)
            ax.axvline(541.0, color="teal", linestyle=":", linewidth=1.0, alpha=0.7)
            ax.set_xlabel("Wavenumber [cm⁻¹]")
            ax.set_ylabel("Intensity")
            ax.set_title(t, fontsize=10)
            ax.grid(True, alpha=0.25)
            ax.legend(fontsize=8)
        fig.suptitle(
            "Own TÜBİTAK Catalyst ATR-FTIR (n=3, Test-Only Zero-Shot Check — Never Used in Training)",
            fontsize=11.5,
            fontweight="bold",
        )
        fig.tight_layout()
        fig.savefig(fig9, bbox_inches="tight")
        plt.close(fig)

    # Generate figures
    fig6 = figures_dir / "06_open_harmonized_mean_spectra.png"
    fig7 = figures_dir / "07_stage5_baseline_comparison.png"
    fig8 = figures_dir / "08_stage6_domain_shift_rruff_infra_art.png"

    pca_domain_info = _plot_harmonized_mean_spectra_and_domain_pca(
        df.loc[m_pool],
        X_all_prep["raw"][idx_pool],
        X_all_prep["als_snv"][idx_pool],
        wn_axis,
        shared_classes,
        seed,
        fig6,
    )
    _plot_stage5_baselines(stage5_df, fig7)
    _plot_stage6_domain_shift(stage5_df, stage6_df, best_r2i, best_i2r, fig8)

    # Build concise summary JSON
    best_stage5 = (
        stage5_df[stage5_df["model"] != "DummyMajority"]
        .sort_values("macro_f1_mean", ascending=False)
        .groupby("benchmark", as_index=False)
        .first()
        .to_dict(orient="records")
    )
    best_stage6 = (
        stage6_df[stage6_df["model"] != "DummyMajority"]
        .sort_values("macro_f1", ascending=False)
        .groupby(["experiment", "preprocessing"], as_index=False)
        .first()
        .to_dict(orient="records")
    )

    summary = {
        "stage5_best_per_benchmark": best_stage5,
        "stage6_best_per_direction_and_prep": best_stage6,
        "stage6_overall_best_rruff_to_infra_art": best_r2i,
        "stage6_overall_best_infra_art_to_rruff": best_i2r,
        "stage6_supplier_shift_best": (
            supplier_df[supplier_df["model"] != "DummyMajority"]
            .sort_values("macro_f1", ascending=False)
            .groupby(["experiment", "preprocessing"], as_index=False)
            .first()
            .to_dict(orient="records")
        ),
        "matched_mineral_cosine_similarity_summary": {
            "n_matched_minerals": len(matched_sims),
            "mean_cos_raw": round(float(np.mean([m["cos_raw"] for m in matched_sims])), 4) if matched_sims else None,
            "mean_cos_als_snv": round(float(np.mean([m["cos_als_snv"] for m in matched_sims])), 4) if matched_sims else None,
            "mean_cos_als_sg1_snv": round(float(np.mean([m["cos_als_sg1_snv"] for m in matched_sims])), 4) if matched_sims else None,
            "examples": matched_sims[:10],
        },
        "domain_pca_explained_variance": pca_domain_info,
        "own_catalyst_ftir_zeroshot": own_ftir_zeroshot,
        "figures_generated": [
            str(p.relative_to(root))
            for p in ([fig6, fig7, fig8] + ([figures_dir / "09_own_catalyst_ftir_spectra.png"] if own_ftir_zeroshot else []))
        ],
    }

    with (reports_dir / "stage5_6_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    return summary


if __name__ == "__main__":
    res = run_stage5_and_stage6()
    print(json.dumps(res, indent=2, ensure_ascii=False))
