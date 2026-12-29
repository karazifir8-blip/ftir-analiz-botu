"""Train and export production FTIR models, dual search index (ALS+SNV & 1st deriv), and XRD reference.

Strictly trains ONLY on ``data/processed/open_harmonized_v4_wide.csv`` (with fallback to
``v3`` / ``v2`` / ``open_harmonized_wide.csv``). Own TÜBİTAK ``own_ftir`` / UV-Vis measurements
are never included in training.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    SavitzkyGolayTransformer,
    VectorNormalizer,
)
from src.utils import get_project_root, load_config, resolve_path, set_seed
from src.xrd_reference import export_xrd_reference_json


def _make_prep_steps(wn_axis: np.ndarray, cfg: dict[str, Any]) -> list[tuple[str, Any]]:
    prep_cfg = cfg["preprocessing"]
    return [
        (
            "co2",
            CO2RegionRemover(
                x_axis=wn_axis,
                low=float(prep_cfg["co2_band"]["min_wavenumber"]),
                high=float(prep_cfg["co2_band"]["max_wavenumber"]),
                x_unit="cm^-1",
            ),
        ),
        (
            "als",
            ALSBaselineCorrector(
                lam=float(prep_cfg["als_baseline"]["lam_ftir_default"]),
                p=float(prep_cfg["als_baseline"]["p"]),
                n_iter=int(prep_cfg["als_baseline"]["n_iter"]),
            ),
        ),
        ("snv", SNVTransformer()),
    ]


def export_production_artifacts(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Train production superclass & 5-class inorganic models and export reference index."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    seed = int(cfg.get("seed", 42))
    set_seed(seed)

    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    models_dir = root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    open_csv_v5 = processed_dir / "open_harmonized_v5_wide.csv"
    open_csv_v4 = processed_dir / "open_harmonized_v4_wide.csv"
    open_csv_v3 = processed_dir / "open_harmonized_v3_wide.csv"
    open_csv_v2 = processed_dir / "open_harmonized_v2_wide.csv"
    if open_csv_v5.exists():
        open_csv = open_csv_v5
    elif open_csv_v4.exists():
        open_csv = open_csv_v4
    elif open_csv_v3.exists():
        open_csv = open_csv_v3
    elif open_csv_v2.exists():
        open_csv = open_csv_v2
    else:
        open_csv = processed_dir / "open_harmonized_wide.csv"
    df = pd.read_csv(open_csv)
    assert "OWN_TUBITAK_2209A" not in set(df["source"]), (
        "Scientific guard violated: own TÜBİTAK data must never be in training CSV"
    )

    wn_cols = [c for c in df.columns if c.startswith("wn_")]
    wn_axis = np.array([float(c[3:]) for c in wn_cols], dtype=np.float64)
    X_all = df[wn_cols].to_numpy(dtype=np.float64)

    # Precompute CO2+ALS matrix once; derive both ALS+SNV and 1st-deriv+SNV unit reference indices
    prep_cfg = cfg["preprocessing"]
    X_all_co2 = CO2RegionRemover(
        x_axis=wn_axis,
        low=float(prep_cfg["co2_band"]["min_wavenumber"]),
        high=float(prep_cfg["co2_band"]["max_wavenumber"]),
        x_unit="cm^-1",
    ).fit_transform(X_all)
    X_all_als = ALSBaselineCorrector(
        lam=float(prep_cfg["als_baseline"]["lam_ftir_default"]),
        p=float(prep_cfg["als_baseline"]["p"]),
        n_iter=int(prep_cfg["als_baseline"]["n_iter"]),
    ).fit_transform(X_all_co2)
    X_all_als_snv = SNVTransformer().fit_transform(X_all_als)
    X_all_sg1 = SavitzkyGolayTransformer(
        window_length=int(prep_cfg["savgol"]["window_length_ftir_default"]),
        polyorder=int(prep_cfg["savgol"]["polyorder"]),
        deriv=1,
        delta=float(cfg["open_ftir"]["grid_step_cm1"]),
    ).fit_transform(X_all_als)
    X_all_sg1_snv = SNVTransformer().fit_transform(X_all_sg1)

    # Model 1: 4-class Upper Domain Classifier
    # (Inorganic, Polymer_Plastic, Organic_Pharma, Natural_Herbal_Paint)
    y_super = df["material_superclass"].to_numpy()
    groups_all = df["group_id"].to_numpy()

    # Honest leakage-free StratifiedGroupKFold CV score.
    # CO2RegionRemover, ALSBaselineCorrector, and SNVTransformer are strictly row-wise
    # (zero cross-sample statistics), so reusing precomputed X_all_als_snv is mathematically
    # identical to refitting inside each fold while avoiding 5x redundant sparse solves.
    cv_splitter = StratifiedGroupKFold(n_splits=5)
    cv_bacc: list[float] = []
    cv_mf1: list[float] = []
    for tr_idx, te_idx in cv_splitter.split(X_all_als_snv, y_super, groups_all):
        rf_cv = RandomForestClassifier(
            n_estimators=150,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=seed,
            n_jobs=-1,
        )
        rf_cv.fit(X_all_als_snv[tr_idx], y_super[tr_idx])
        preds = rf_cv.predict(X_all_als_snv[te_idx])
        cv_bacc.append(float(balanced_accuracy_score(y_super[te_idx], preds)))
        cv_mf1.append(float(f1_score(y_super[te_idx], preds, average="macro")))

    superclass_cv = {
        "cv_method": "StratifiedGroupKFold(n_splits=5)",
        "balanced_accuracy_mean": round(float(np.mean(cv_bacc)), 4),
        "balanced_accuracy_std": round(float(np.std(cv_bacc)), 4),
        "macro_f1_mean": round(float(np.mean(cv_mf1)), 4),
        "macro_f1_std": round(float(np.std(cv_mf1)), 4),
    }

    rf_super = RandomForestClassifier(
        n_estimators=220,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    rf_super.fit(X_all_als_snv, y_super)
    super_steps = _make_prep_steps(wn_axis, cfg)
    for _, step_est in super_steps:
        step_est.fit(X_all[:2])
    pipe_super = Pipeline(super_steps + [("clf", rf_super)])

    # Model 2: 5-class Pure Inorganic (Silicate, Oxide_Hydroxide, Carbonate, Phosphate, Sulfate)
    shared_classes = sorted(cfg["open_ftir"]["shared_inorganic_classes"])
    inorg_mask = df["chem_class"].isin(shared_classes).to_numpy()
    X_inorg_prep = X_all_als_snv[inorg_mask]
    y_inorg = df.loc[inorg_mask, "chem_class"].to_numpy()

    rf_inorg = RandomForestClassifier(
        n_estimators=220,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    rf_inorg.fit(X_inorg_prep, y_inorg)
    inorg_steps = _make_prep_steps(wn_axis, cfg)
    for _, step_est in inorg_steps:
        step_est.fit(X_all[:2])
    pipe_inorg = Pipeline(inorg_steps + [("clf", rf_inorg)])

    super_path = models_dir / "model_superclass.joblib"
    inorg_path = models_dir / "model_inorganic_5class.joblib"
    joblib.dump(pipe_super, super_path, compress=3)
    joblib.dump(pipe_inorg, inorg_path, compress=3)

    # Save dual compact reference library (float16 L2-unit matrices keep npz & RAM ultra-lean)
    l2_norm = VectorNormalizer(norm="l2")
    X_ref_unit = l2_norm.fit_transform(X_all_als_snv).astype(np.float16)
    X_ref_deriv1_unit = l2_norm.fit_transform(X_all_sg1_snv).astype(np.float16)

    npz_path = models_dir / "reference_library.npz"
    np.savez_compressed(
        npz_path,
        wn_axis=wn_axis.astype(np.float64),
        X_ref_unit=X_ref_unit,
        X_ref_deriv1_unit=X_ref_deriv1_unit,
    )
    xrd_ref_path = export_xrd_reference_json(models_dir=models_dir)

    meta_records = []
    for _, row in df.iterrows():
        meta_records.append(
            {
                "id": str(row["id"]),
                "sample_id": str(row["sample_id"]),
                "label": str(row["label"]),
                "chem_class": str(row["chem_class"]),
                "material_superclass": str(row["material_superclass"]),
                "source": str(row["source"]),
                "technique": str(row["technique"]),
                "instrument": str(row["instrument"]),
                "chemical_info": "" if pd.isna(row["chemical_info"]) else str(row["chemical_info"]),
                "supplier_or_locality": ""
                if pd.isna(row["supplier_or_locality"])
                else str(row["supplier_or_locality"]),
            }
        )

    meta_payload = {
        "n_reference_spectra": len(meta_records),
        "n_inorganic_5class_spectra": int(inorg_mask.sum()),
        "own_ftir_excluded_from_training": True,
        "dataset_source_file": open_csv.name,
        "source_counts": df["source"].value_counts().to_dict(),
        "superclass_cv_summary": superclass_cv,
        "grid_min_cm1": float(wn_axis.min()),
        "grid_max_cm1": float(wn_axis.max()),
        "grid_step_cm1": float(cfg["open_ftir"]["grid_step_cm1"]),
        "n_features": int(len(wn_axis)),
        "superclass_classes": [str(c) for c in pipe_super.classes_],
        "inorganic_5class_classes": [str(c) for c in pipe_inorg.classes_],
        "records": meta_records,
    }
    meta_path = models_dir / "reference_meta.json"
    with meta_path.open("w", encoding="utf-8") as fh:
        json.dump(meta_payload, fh, ensure_ascii=False)

    return {
        "dataset_file": open_csv.name,
        "n_open_spectra": int(len(df)),
        "n_inorganic_5class": int(inorg_mask.sum()),
        "source_counts": df["source"].value_counts().to_dict(),
        "superclass_counts": pd.Series(y_super).value_counts().to_dict(),
        "superclass_cv_summary": superclass_cv,
        "inorganic_5class_counts": pd.Series(y_inorg).value_counts().to_dict(),
        "artifacts": {
            "model_superclass": str(super_path.relative_to(root)),
            "model_inorganic_5class": str(inorg_path.relative_to(root)),
            "reference_library": str(npz_path.relative_to(root)),
            "reference_meta": str(meta_path.relative_to(root)),
            "xrd_peaks_ref": str(xrd_ref_path.relative_to(root)),
        },
    }


if __name__ == "__main__":
    summary = export_production_artifacts()
    print(json.dumps(summary, indent=2, ensure_ascii=False))
