"""Stage 3: Harmonization of RRUFF and INFRA-ART open FTIR datasets.

Performs:
  1. Intensity unit harmonization (%Transmittance -> Absorbance for INFRA-ART;
     excluding non-absorbance digitized scale outliers in RRUFF).
  2. Coverage filtering & linear interpolation onto a shared mid-IR grid
     (452 - 3800 cm^-1, 4 cm^-1 step => 838 features).
  3. High-precision chemical class harmonization across RRUFF IDEAL CHEMISTRY
     and INFRA-ART Chemical information / Sample name metadata.
  4. Leakage-free group_id construction (by mineral name / base material name).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.open_loaders import (
    COMMON_LONG_COLUMNS,
    OpenSpectrumRecord,
    load_flopp_dataset,
    load_ftir_plastics_dataset,
    load_infra_art_dataset,
    load_latvian_herbal_dataset,
    load_mnhn_dataset,
    load_nist_ir_dataset,
    load_openspecy_dataset,
    load_qib_dataset,
    load_rruff_dataset,
    load_swgdrug_dataset,
)
from src.utils import get_project_root, load_config, resolve_path, set_seed


def transmittance_to_absorbance(t_percent: np.ndarray, min_frac: float = 1e-4) -> np.ndarray:
    """Convert %Transmittance to Absorbance: A = -log10(clip(T / 100, min_frac, 1.0)).

    Neden boyle yaptik: INFRA-ART ham .dx dosyalari %Transmittance (%T) olarak
    kaydedilmistir (%T = 2.7 - 105.8). Beer-Lambert yasasi ve RRUFF absorbans
    spektrumlariyla uyumlu olmasi icin yukari yonlu absorbansa ceviriyoruz.
    """
    frac = np.clip(np.asarray(t_percent, dtype=np.float64) / 100.0, min_frac, 1.0)
    return -np.log10(frac)


def classify_rruff_chemistry(ideal_chemistry: str) -> tuple[str, str]:
    """Map RRUFF ``##IDEAL CHEMISTRY`` to harmonized ``(chem_class, superclass)``."""
    c = ideal_chemistry or ""
    if re.search(r"Si\d*", c) and "O" in c:
        return "Silicate", "Inorganic"
    if "CO_3" in c or "CO3" in c:
        return "Carbonate", "Inorganic"
    if "SO_4" in c or "SO4" in c:
        return "Sulfate", "Inorganic"
    if "PO_4" in c or "PO4" in c:
        return "Phosphate", "Inorganic"
    if ("O_" in c or c.endswith("O") or "OH" in c) and not any(
        tok in c
        for tok in ("AsO", "VO_", "CrO", "WO_", "MoO", "BO_", "NO_", "SeO", "TeO", "ClO", "IO")
    ):
        return "Oxide_Hydroxide", "Inorganic"
    return "Other_Inorganic", "Inorganic"


def classify_infra_art_material(
    sample_name: str,
    chemical_info: str,
    sample_description: str,
) -> tuple[str, str]:
    """Map INFRA-ART reference metadata to harmonized ``(chem_class, superclass)``.

    Neden boyle yaptik: Boya baglayicisi (yag, akrilik, recine) iceren karisimlari
    saf inorganik mineral siniflarina dahil etmek yanlis etiket gurultusu yaratir.
    Bu nedenle karisimlari/organikleri 'Organic_or_Paint' olarak ayiriyoruz.
    """
    name = (sample_name or "").lower()
    chem = (chemical_info or "").lower()
    desc = (sample_description or "").lower()
    all_txt = f"{name} | {chem} | {desc}"

    organic_kw = [
        "oil", "acrylic", "alkyd", "lacquer", "resin", "wax", "gum arabic", "watercolor",
        "gouache", "tempera", "casein", "egg", "glue", "gelatin", "cellulose", "starch",
        "polymer", "vinyl", "epoxy", "ester", "phthalo", "azo", "quinacridone",
        "anthraquinone", "anthradquinone", "indigo", "alizarin", "carmine",
        "c.i. pigment", "c.i.", "dye", "nitro-", "binder", "medium", "varnish",
        "shellac", "rosin", "dammar", "mastic", "linseed", "alkanna", "aloe",
        "acetate", "stearate", "urea", "melamine", "coated with", "tannic", "soot",
        "charcoal", "vine black", "bistre", "asphalt", "bitumen", "sepia", "gall",
        "amber", "copal", "sandarac", "elemi", "colophony", "turpentine", "beeswax",
        "carnauba", "paraffin", "polyethylene", "polyvinyl", "polystyrene",
        "polyurethane", "polyamide", "nylon", "protein", "milk", "honey", "sugar",
    ]
    if any(k in all_txt for k in organic_kw) or re.search(r"\bc\d+h\d+", chem):
        return "Organic_or_Paint", "Organic_or_Paint"

    chem_name = f"{chem} {name}"
    has_carb = bool(
        re.search(
            r"co3(?!\w)|carbonate|calcite|chalk|azurite|malachite|dolomite|magnesite|"
            r"cerussite|aragonite|rhodochrosite|siderite|hydrocerussite|whiting",
            chem_name,
        )
    )
    has_sulf = bool(
        re.search(
            r"so4(?!\w)|sulfate|sulphate|gypsum|anhydrite|barite|baryte|blanc fixe|"
            r"antlerite|anglesite|celestite|jarosite",
            chem_name,
        )
    )
    has_phos = bool(
        re.search(r"po4(?!\w)|phosphate|pyrophosphate|apatite|vivianite", chem)
        or ("turquoise" in name and "pearl" not in name and "cobalt" not in name)
    )
    has_sil = bool(
        re.search(
            r"si\d*o\d*|silicate|sio2|silica|quartz|kaolin|clay|feldspar|talc|mica|"
            r"smalt|ultramarine|lazurite|zeolite|serpentine|epidote|diopside|"
            r"aegirine|kyanite|sodalite|attapulgite|bentonite|montmorillonite|"
            r"illite|muscovite|chlorite|biotite|amphibole|olivine|pyroxene|"
            r"green earth|lapis lazuli|slate|raw sienna|burnt sienna|raw umber|burnt umber",
            chem_name,
        )
    )
    non_oxide_oxo = bool(
        re.search(
            r"vanadate|bivo4|nitrate|chromate|cro4|arsenate|borate|bo3|"
            r"tungstate|molybdate|sulfide|sulphide|selenide|cds|cdse|hgs|sb2s",
            chem_name,
        )
    )
    has_ox = (
        not non_oxide_oxo
        and bool(
            re.search(
                r"\bfe2o3\b|\bfe3o4\b|\bfeo\(oh\)|\btio2\b|\bzno\b|\bpb3o4\b|\bpbo\b|"
                r"\bcr2o3\b|\bcuo\b|\bmno2\b|\bsno2\b|\bsb2o3\b|\bal2o3\b|"
                r"iron oxide|titanium dioxide|zinc oxide|cobalt.*aluminate|"
                r"cobalt.*titanate|spinel|goethite|hematite|magnetite|pyrolusite|"
                r"oxide|hydroxide",
                chem_name,
            )
        )
    )

    oxo_hits = [
        cls
        for flag, cls in [
            (has_carb, "Carbonate"),
            (has_sulf, "Sulfate"),
            (has_phos, "Phosphate"),
            (has_sil, "Silicate"),
        ]
        if flag
    ]
    if len(oxo_hits) > 1:
        return "Mixed_Inorganic", "Inorganic"
    if len(oxo_hits) == 1:
        return oxo_hits[0], "Inorganic"
    if has_ox:
        return "Oxide_Hydroxide", "Inorganic"
    return "Other_Inorganic", "Inorganic"


def make_harmonized_group_id(source: str, label: str) -> str:
    """Construct a leakage-resistant group_id by normalizing mineral/pigment base names."""
    base = re.sub(r"\([^)]*\)", "", label.lower()).strip()
    slug = re.sub(r"[^a-z0-9]+", "_", base).strip("_") or "unknown"
    return f"{source.lower()}__{slug}"


def build_common_wavenumber_grid(
    grid_min: float = 452.0,
    grid_max: float = 3800.0,
    grid_step: float = 4.0,
) -> np.ndarray:
    """Create uniform ascending wavenumber grid (cm^-1)."""
    n_steps = int(round((grid_max - grid_min) / grid_step)) + 1
    return np.round(np.linspace(grid_min, grid_max, n_steps), 4)


def harmonize_open_datasets(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
    export_long_csv: bool = True,
) -> dict[str, Any]:
    """Load, filter, unit-convert, grid-align, and label-harmonize RRUFF & INFRA-ART."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    set_seed(int(cfg.get("seed", 42)))

    open_dir = resolve_path(cfg["paths"]["raw_open_dir"], root)
    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    processed_dir.mkdir(parents=True, exist_ok=True)

    open_cfg = cfg["open_ftir"]
    rruff_dir = open_dir / open_cfg["rruff_subdir"]
    ia_dir = open_dir / open_cfg["infra_art_subdir"]

    grid_min = float(open_cfg["grid_min_cm1"])
    grid_max = float(open_cfg["grid_max_cm1"])
    grid_step = float(open_cfg["grid_step_cm1"])
    rruff_cutoff = float(open_cfg["rruff_max_intensity_cutoff"])
    target_grid = build_common_wavenumber_grid(grid_min, grid_max, grid_step)

    rruff_records = load_rruff_dataset(rruff_dir)
    ia_records = load_infra_art_dataset(ia_dir)
    all_records: list[OpenSpectrumRecord] = rruff_records + ia_records

    excluded_records: list[dict[str, Any]] = []
    wide_rows: list[dict[str, Any]] = []
    long_frames: list[pd.DataFrame] = []

    wn_cols = [f"wn_{val:g}" for val in target_grid]

    for rec in all_records:
        x_min = float(rec.wavenumbers.min())
        x_max = float(rec.wavenumbers.max())
        y_max = float(rec.intensities.max())

        # Gate 1: Wavenumber coverage
        if x_min > grid_min or x_max < grid_max:
            excluded_records.append(
                {
                    "id": rec.record_id,
                    "source": rec.source,
                    "label": rec.label,
                    "reason": f"coverage_gap ({x_min:.1f}-{x_max:.1f} < {grid_min:.0f}-{grid_max:.0f})",
                }
            )
            continue

        # Gate 2: Scale / unit harmonization
        if rec.source == "INFRA-ART":
            y_abs = transmittance_to_absorbance(rec.intensities)
        else:
            if y_max > rruff_cutoff:
                excluded_records.append(
                    {
                        "id": rec.record_id,
                        "source": rec.source,
                        "label": rec.label,
                        "reason": f"non_absorbance_scale_outlier (y_max={y_max:.2f} > {rruff_cutoff})",
                    }
                )
                continue
            y_abs = rec.intensities

        # Linear interpolation onto common ascending wavenumber grid
        y_grid = np.interp(target_grid, rec.wavenumbers, y_abs)
        if np.isnan(y_grid).any() or np.isinf(y_grid).any():
            excluded_records.append(
                {
                    "id": rec.record_id,
                    "source": rec.source,
                    "label": rec.label,
                    "reason": "nan_or_inf_after_interp",
                }
            )
            continue

        # Gate 3: Chemical label harmonization
        if rec.source == "RRUFF":
            chem_class, superclass = classify_rruff_chemistry(rec.chemical_info)
        else:
            chem_class, superclass = classify_infra_art_material(
                rec.label, rec.chemical_info, rec.description
            )

        group_id = make_harmonized_group_id(rec.source, rec.label)

        row: dict[str, Any] = {
            "id": rec.record_id,
            "sample_id": rec.sample_id,
            "label": rec.label,
            "chem_class": chem_class,
            "material_superclass": superclass,
            "group_id": group_id,
            "technique": rec.technique,
            "instrument": rec.instrument,
            "source": rec.source,
            "supplier_or_locality": rec.supplier_or_locality,
            "chemical_info": rec.chemical_info,
        }
        for col_name, val in zip(wn_cols, y_grid):
            row[col_name] = float(val)
        wide_rows.append(row)

        if export_long_csv:
            n_pts = len(target_grid)
            long_frames.append(
                pd.DataFrame(
                    {
                        "id": [rec.record_id] * n_pts,
                        "sample_id": [rec.sample_id] * n_pts,
                        "label": [rec.label] * n_pts,
                        "chem_class": [chem_class] * n_pts,
                        "technique": [rec.technique] * n_pts,
                        "instrument": [rec.instrument] * n_pts,
                        "source": [rec.source] * n_pts,
                        "wavenumber": target_grid,
                        "intensity": y_grid,
                    }
                )
            )

    wide_df = pd.DataFrame(wide_rows)
    wide_path = processed_dir / "open_harmonized_wide.csv"
    wide_df.to_csv(wide_path, index=False, encoding="utf-8-sig")

    long_path = processed_dir / "open_harmonized_long.csv"
    if export_long_csv and long_frames:
        long_df = pd.concat(long_frames, ignore_index=True)
        # Ensure exact required common schema columns appear first (plus chem_class)
        ordered_cols = COMMON_LONG_COLUMNS + ["chem_class"]
        long_df[ordered_cols].to_csv(long_path, index=False, encoding="utf-8")

    # Compute exact summary crosstabs
    crosstab = pd.crosstab(wide_df["chem_class"], wide_df["source"]).to_dict()
    shared_classes = list(open_cfg["shared_inorganic_classes"])
    shared_sub = wide_df[wide_df["chem_class"].isin(shared_classes)]
    shared_crosstab = pd.crosstab(shared_sub["chem_class"], shared_sub["source"]).to_dict()

    report = {
        "n_raw_rruff": len(rruff_records),
        "n_raw_infra_art": len(ia_records),
        "n_harmonized_total": int(len(wide_df)),
        "n_harmonized_by_source": wide_df["source"].value_counts().to_dict(),
        "n_excluded": len(excluded_records),
        "excluded_summary": pd.DataFrame(excluded_records)["source"].value_counts().to_dict()
        if excluded_records
        else {},
        "excluded_records": excluded_records,
        "wavenumber_grid": {
            "min_cm1": float(target_grid.min()),
            "max_cm1": float(target_grid.max()),
            "step_cm1": grid_step,
            "n_features": int(len(target_grid)),
        },
        "total_nan_count": int(wide_df[wn_cols].isna().sum().sum()),
        "chem_class_by_source": crosstab,
        "shared_inorganic_classes": shared_classes,
        "shared_inorganic_by_source": shared_crosstab,
        "unique_groups_shared_inorganic": {
            src: int(sub["group_id"].nunique())
            for src, sub in shared_sub.groupby("source")
        },
    }

    report_path = processed_dir / "open_harmonization_report.json"
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    return report


def classify_v2_material(rec: OpenSpectrumRecord) -> tuple[str, str]:
    """Map an ``OpenSpectrumRecord`` to ``(chem_class, material_superclass)`` across 4 upper domains.

    Upper categories for Model 1:
      - ``Inorganic``
      - ``Polymer_Plastic``
      - ``Organic_Pharma``
      - ``Natural_Herbal_Paint``
    """
    if rec.source == "RRUFF":
        chem_cls, _ = classify_rruff_chemistry(rec.chemical_info)
        return chem_cls, "Inorganic"

    if rec.source == "INFRA-ART":
        chem_cls, sup = classify_infra_art_material(
            rec.label, rec.chemical_info, rec.description
        )
        if sup == "Organic_or_Paint":
            return chem_cls, "Natural_Herbal_Paint"
        return chem_cls, "Inorganic"

    if rec.source == "SWGDRUG":
        return "Organic_Pharma", "Organic_Pharma"

    if rec.source == "NIST_IR":
        return "Organic_Pharma", "Organic_Pharma"

    if rec.source == "FLOPP":
        return "Polymer_Plastic", "Polymer_Plastic"

    if rec.source == "FTIR_PLASTICS":
        return "Polymer_Plastic", "Polymer_Plastic"

    if rec.source == "LATVIAN_HERBAL":
        return "Natural_Herbal", "Natural_Herbal_Paint"

    if rec.source == "QIB_FOOD":
        return "Natural_Herbal_Paint", "Natural_Herbal_Paint"

    if rec.source == "MNHN":
        desc = rec.description or ""
        lbl_low = rec.label.lower()
        # Extract structured fields from MNHN_CAT=...|CLASSE=...|SUBCLASS=...|MOLFORM=...
        parts_map: dict[str, str] = {}
        for tok in desc.split("|"):
            if "=" in tok:
                k, v = tok.split("=", 1)
                parts_map[k.strip()] = v.strip()
        mcat = parts_map.get("MNHN_CAT", "").upper()
        subclass = parts_map.get("SUBCLASS", "").lower()

        if any(p in lbl_low for p in ("consolidant", "butvar", "mowilith", "mowital", "paraloid", "resin-epoxy", "epoxy")):
            return "Polymer_Plastic", "Polymer_Plastic"
        if mcat == "ORG" or "amber" in lbl_low:
            return "Natural_Herbal_Paint", "Natural_Herbal_Paint"
        if any(p in lbl_low for p in ("winsor", "winson", "prussie")):
            return "Organic_or_Paint", "Natural_Herbal_Paint"
        if mcat == "GEOL":
            return "Rock_Mixture", "Inorganic"

        # Pure MNHN Mineral -> map Strunz Mineral Subclass cleanly to 5 pure inorganic classes
        if "silicate" in subclass or lbl_low in {"jade", "diopside", "lechatelierite", "lussatite"}:
            return "Silicate", "Inorganic"
        if "carbonate" in subclass:
            return "Carbonate", "Inorganic"
        if "sulfate" in subclass or "sulphate" in subclass or lbl_low == "antlerite":
            return "Sulfate", "Inorganic"
        if "phosphate" in subclass or lbl_low == "chalcosiderite":
            return "Phosphate", "Inorganic"
        if "oxyde" in subclass or "oxide" in subclass or "hydroxy" in subclass:
            return "Oxide_Hydroxide", "Inorganic"
        return "Other_Inorganic", "Inorganic"

    if rec.source == "OPEN_SPECY":
        text = f"{rec.label} {rec.chemical_info} {rec.description}".lower()
        natural_tokens = (
            "natural polymer",
            "natural substance",
            "paint",
            "amber",
            "tomato skin",
            "gum rosin",
            "honeycomb",
            "broodcomb",
            "fibre_",
            "cotton",
            "wool",
            "silk",
            "fur_",
            "linen",
            "hemp",
            "cellulose",
            "chitin",
            "natural rubber",
        )
        if any(tok in text for tok in natural_tokens):
            return "Natural_Herbal_Paint", "Natural_Herbal_Paint"
        return "Polymer_Plastic", "Polymer_Plastic"

    return "Other_Organic", "Natural_Herbal_Paint"


def harmonize_open_v2_datasets(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Harmonize RRUFF + INFRA-ART + extra ATR-FTIR datasets into ``open_harmonized_v2_wide.csv``."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    set_seed(int(cfg.get("seed", 42)))

    open_dir = resolve_path(cfg["paths"]["raw_open_dir"], root)
    extra_dir = open_dir / "extra"
    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    processed_dir.mkdir(parents=True, exist_ok=True)

    open_cfg = cfg["open_ftir"]
    rruff_dir = open_dir / open_cfg["rruff_subdir"]
    ia_dir = open_dir / open_cfg["infra_art_subdir"]

    grid_min = float(open_cfg["grid_min_cm1"])
    grid_max = float(open_cfg["grid_max_cm1"])
    grid_step = float(open_cfg["grid_step_cm1"])
    rruff_cutoff = float(open_cfg["rruff_max_intensity_cutoff"])
    target_grid = build_common_wavenumber_grid(grid_min, grid_max, grid_step)
    wn_cols = [f"wn_{val:g}" for val in target_grid]

    all_records: list[OpenSpectrumRecord] = []
    all_records.extend(load_rruff_dataset(rruff_dir))
    all_records.extend(load_infra_art_dataset(ia_dir))
    if (extra_dir / "swgdrug").exists():
        all_records.extend(load_swgdrug_dataset(extra_dir / "swgdrug"))
    if (extra_dir / "flopp").exists():
        all_records.extend(load_flopp_dataset(extra_dir / "flopp"))
    if (extra_dir / "openspecy").exists():
        all_records.extend(load_openspecy_dataset(extra_dir / "openspecy"))
    if (extra_dir / "latvian_herbal").exists():
        all_records.extend(load_latvian_herbal_dataset(extra_dir / "latvian_herbal"))

    excluded: list[dict[str, Any]] = []
    wide_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for rec in all_records:
        if rec.record_id in seen_ids:
            excluded.append({"id": rec.record_id, "source": rec.source, "reason": "duplicate_id"})
            continue
        seen_ids.add(rec.record_id)

        x_min = float(rec.wavenumbers.min())
        x_max = float(rec.wavenumbers.max())
        y_max = float(rec.intensities.max())

        # Keep exact 452-3800 rule for RRUFF/INFRA-ART; allow 650-3800 MCT ATR cutoff for SWGDRUG/OpenSpecy
        if rec.source in {"RRUFF", "INFRA-ART"}:
            if x_min > grid_min or x_max < grid_max:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": "coverage_gap"})
                continue
        else:
            if x_min > 665.0 or x_max < 3750.0:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": f"coverage_gap ({x_min:.1f}-{x_max:.1f})"})
                continue

        if rec.source in {"INFRA-ART", "FLOPP"} or (
            rec.source == "LATVIAN_HERBAL" and y_max > 5.0
        ) or ("TRANSMITTANCE" in (rec.y_unit or "").upper() or "%T" in (rec.y_unit or "").upper()):
            y_abs = transmittance_to_absorbance(rec.intensities)
        else:
            if y_max > rruff_cutoff:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": f"scale_outlier (y_max={y_max:.2f})"})
                continue
            y_abs = rec.intensities

        y_grid = np.interp(target_grid, rec.wavenumbers, y_abs)
        if np.isnan(y_grid).any() or np.isinf(y_grid).any() or float(np.ptp(y_grid)) < 1e-4:
            excluded.append({"id": rec.record_id, "source": rec.source, "reason": "invalid_or_flat_spectrum"})
            continue

        chem_class, material_superclass = classify_v2_material(rec)
        group_id = make_harmonized_group_id(rec.source, rec.label)

        row: dict[str, Any] = {
            "id": rec.record_id,
            "sample_id": rec.sample_id,
            "label": rec.label,
            "chem_class": chem_class,
            "material_superclass": material_superclass,
            "group_id": group_id,
            "technique": rec.technique,
            "instrument": rec.instrument,
            "source": rec.source,
            "supplier_or_locality": rec.supplier_or_locality,
            "chemical_info": rec.chemical_info,
        }
        for col_name, val in zip(wn_cols, y_grid):
            row[col_name] = float(val)
        wide_rows.append(row)

    wide_df = pd.DataFrame(wide_rows)
    out_csv = processed_dir / "open_harmonized_v2_wide.csv"
    wide_df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    report = {
        "n_raw_loaded": len(all_records),
        "n_harmonized_total": int(len(wide_df)),
        "n_harmonized_by_source": wide_df["source"].value_counts().to_dict(),
        "n_harmonized_by_superclass": wide_df["material_superclass"].value_counts().to_dict(),
        "n_excluded": len(excluded),
        "excluded_by_source": pd.DataFrame(excluded)["source"].value_counts().to_dict() if excluded else {},
        "wavenumber_grid": {
            "min_cm1": float(target_grid.min()),
            "max_cm1": float(target_grid.max()),
            "step_cm1": grid_step,
            "n_features": int(len(target_grid)),
        },
        "total_nan_count": int(wide_df[wn_cols].isna().sum().sum()),
        "own_ftir_excluded_from_training": True,
    }
    report_path = processed_dir / "open_harmonization_v2_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def harmonize_open_v3_datasets(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Harmonize all open FTIR datasets (v2 + MNHN + FTIR-Plastics + QIB + NIST) into ``open_harmonized_v3_wide.csv``."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    set_seed(int(cfg.get("seed", 42)))

    open_dir = resolve_path(cfg["paths"]["raw_open_dir"], root)
    extra_dir = open_dir / "extra"
    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    processed_dir.mkdir(parents=True, exist_ok=True)

    open_cfg = cfg["open_ftir"]
    rruff_dir = open_dir / open_cfg["rruff_subdir"]
    ia_dir = open_dir / open_cfg["infra_art_subdir"]

    grid_min = float(open_cfg["grid_min_cm1"])
    grid_max = float(open_cfg["grid_max_cm1"])
    grid_step = float(open_cfg["grid_step_cm1"])
    rruff_cutoff = float(open_cfg["rruff_max_intensity_cutoff"])
    target_grid = build_common_wavenumber_grid(grid_min, grid_max, grid_step)
    wn_cols = [f"wn_{val:g}" for val in target_grid]

    all_records: list[OpenSpectrumRecord] = []
    all_records.extend(load_rruff_dataset(rruff_dir))
    all_records.extend(load_infra_art_dataset(ia_dir))
    if (extra_dir / "swgdrug").exists():
        all_records.extend(load_swgdrug_dataset(extra_dir / "swgdrug"))
    if (extra_dir / "flopp").exists():
        all_records.extend(load_flopp_dataset(extra_dir / "flopp"))
    if (extra_dir / "openspecy").exists():
        all_records.extend(load_openspecy_dataset(extra_dir / "openspecy"))
    if (extra_dir / "latvian_herbal").exists():
        all_records.extend(load_latvian_herbal_dataset(extra_dir / "latvian_herbal"))
    if (extra_dir / "mnhn").exists():
        all_records.extend(load_mnhn_dataset(extra_dir / "mnhn"))
    if (extra_dir / "ftir_plastics").exists():
        all_records.extend(load_ftir_plastics_dataset(extra_dir / "ftir_plastics", max_per_polymer=40))
    if (extra_dir / "qib_chemometrics").exists():
        all_records.extend(load_qib_dataset(extra_dir / "qib_chemometrics"))
    if (extra_dir / "nist_ir").exists():
        all_records.extend(load_nist_ir_dataset(extra_dir / "nist_ir"))

    excluded: list[dict[str, Any]] = []
    wide_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for rec in all_records:
        if rec.source == "OWN_TUBITAK_2209A":
            continue
        if rec.record_id in seen_ids:
            excluded.append({"id": rec.record_id, "source": rec.source, "reason": "duplicate_id"})
            continue
        seen_ids.add(rec.record_id)

        x_min = float(rec.wavenumbers.min())
        x_max = float(rec.wavenumbers.max())
        y_max = float(rec.intensities.max())

        if rec.source in {"RRUFF", "INFRA-ART"}:
            if x_min > grid_min or x_max < grid_max:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": "coverage_gap"})
                continue
        else:
            max_lo = 675.0 if rec.source == "NIST_IR" else 665.0
            if x_min > max_lo or x_max < 3750.0:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": f"coverage_gap ({x_min:.1f}-{x_max:.1f})"})
                continue

        if (
            rec.source in {"INFRA-ART", "FLOPP", "FTIR_PLASTICS"}
            or (rec.source == "LATVIAN_HERBAL" and y_max > 5.0)
            or ("TRANSMIT" in (rec.y_unit or "").upper() or "%T" in (rec.y_unit or "").upper())
        ):
            y_abs = transmittance_to_absorbance(rec.intensities)
        else:
            if y_max > rruff_cutoff:
                excluded.append({"id": rec.record_id, "source": rec.source, "reason": f"scale_outlier (y_max={y_max:.2f})"})
                continue
            y_abs = rec.intensities

        y_grid = np.interp(target_grid, rec.wavenumbers, y_abs)
        if np.isnan(y_grid).any() or np.isinf(y_grid).any() or float(np.ptp(y_grid)) < 1e-4:
            excluded.append({"id": rec.record_id, "source": rec.source, "reason": "invalid_or_flat_spectrum"})
            continue

        chem_class, material_superclass = classify_v2_material(rec)
        group_id = make_harmonized_group_id(rec.source, rec.label)

        row: dict[str, Any] = {
            "id": rec.record_id,
            "sample_id": rec.sample_id,
            "label": rec.label,
            "chem_class": chem_class,
            "material_superclass": material_superclass,
            "group_id": group_id,
            "technique": rec.technique,
            "instrument": rec.instrument,
            "source": rec.source,
            "supplier_or_locality": rec.supplier_or_locality,
            "chemical_info": rec.chemical_info,
        }
        for col_name, val in zip(wn_cols, y_grid):
            row[col_name] = float(val)
        wide_rows.append(row)

    wide_df = pd.DataFrame(wide_rows)
    out_csv = processed_dir / "open_harmonized_v3_wide.csv"
    wide_df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    report = {
        "n_raw_loaded": len(all_records),
        "n_harmonized_total": int(len(wide_df)),
        "n_harmonized_by_source": wide_df["source"].value_counts().to_dict(),
        "n_harmonized_by_superclass": wide_df["material_superclass"].value_counts().to_dict(),
        "n_excluded": len(excluded),
        "excluded_by_source": pd.DataFrame(excluded)["source"].value_counts().to_dict() if excluded else {},
        "wavenumber_grid": {
            "min_cm1": float(target_grid.min()),
            "max_cm1": float(target_grid.max()),
            "step_cm1": grid_step,
            "n_features": int(len(target_grid)),
        },
        "total_nan_count": int(wide_df[wn_cols].isna().sum().sum()),
        "own_ftir_excluded_from_training": True,
    }
    report_path = processed_dir / "open_harmonization_v3_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    import sys

    if "--v3" in sys.argv:
        out = harmonize_open_v3_datasets()
    elif "--v2" in sys.argv:
        out = harmonize_open_v2_datasets()
    else:
        out = harmonize_open_datasets(export_long_csv=True)
    summary = {k: v for k, v in out.items() if k != "excluded_records"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
