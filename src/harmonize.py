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
    load_fastex_kcl_dataset,
    load_flopp_dataset,
    load_infra_art_dataset,
    load_latvian_herbal_dataset,
    load_mnhn_dataset,
    load_nist_ir_dataset,
    load_openspecy_dataset,
    load_qib_dataset,
    load_rruff_dataset,
    load_swgdrug_dataset,
)
from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    VectorNormalizer,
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
        return _classify_nist_material(rec)

    if rec.source == "FLOPP":
        return "Polymer_Plastic", "Polymer_Plastic"

    if rec.source == "FTIR_PLASTICS":
        return "Polymer_Plastic", "Polymer_Plastic"

    if rec.source == "LATVIAN_HERBAL":
        return "Natural_Herbal", "Natural_Herbal_Paint"

    if rec.source == "QIB_FOOD":
        return "Natural_Herbal_Paint", "Natural_Herbal_Paint"

    if rec.source == "FASTEX_KCL":
        txt = f"{rec.label} {rec.chemical_info}".lower()
        synth_fibers = (
            "acrylic", "modacrylic", "aramid", "polyester", "nylon", "polyamide",
            "elastane", "spandex", "acetate", "triacetate", "polypropylene",
            "polyethylene", "pvc", "ptfe", "olefin", "polyacrylonitrile", "kevlar",
            "nomex", "lycra", "dacron", "microfiber",
        )
        nat_fibers = (
            "cotton", "wool", "silk", "linen", "flax", "alpaca", "lyocell",
            "viscose", "hemp", "jute", "rayon", "cashmere", "mohair", "ramie",
            "cellulose", "bamboo", "tencel", "modal", "kapok", "merino", "angora",
            "camel", "yak", "coir", "sisal",
        )
        if any(k in txt for k in synth_fibers):
            return "Polymer_Plastic", "Polymer_Plastic"
        if any(k in txt for k in nat_fibers):
            return "Natural_Herbal_Paint", "Natural_Herbal_Paint"
        return "Polymer_Plastic", "Polymer_Plastic"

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


def _classify_nist_material(rec: OpenSpectrumRecord) -> tuple[str, str]:
    """Map condensed-phase NIST IR spectra cleanly to inorganic, polymer, natural, or pharma/organic."""
    desc = rec.description or ""
    family = ""
    for tok in desc.split("|"):
        if tok.startswith("NIST_FAMILY="):
            family = tok.split("=", 1)[1].strip()
    lbl = (rec.label or "").lower()
    chem = (rec.chemical_info or "").lower()
    all_txt = f"{lbl} | {chem}"

    organic_salts_or_esters = (
        "acetate", "benzoate", "citrate", "stearate", "tartrate", "oxalate",
        "succinate", "lactate", "dodecyl", "lauryl", "formate", "salicylate",
        "phthalate", "tricresyl", "triphenyl", "triethyl", "tributyl", "tris(",
        "dimethyl carbonate", "diethyl carbonate", "propylene carbonate", "ethylene carbonate",
    )
    is_org_ester_salt = any(t in lbl for t in organic_salts_or_esters)

    if not is_org_ester_salt:
        if any(k in all_txt for k in ("calcium carbonate", "sodium carbonate", "sodium bicarbonate", "potassium carbonate")):
            return "Carbonate", "Inorganic"
        if any(k in all_txt for k in ("barium sulfate", "sodium sulfate", "potassium sulfate", "magnesium sulfate", "calcium sulfate", "ammonium sulfate", "sodium thiosulfate")):
            return "Sulfate", "Inorganic"
        if any(k in all_txt for k in ("dihydrogen phosphate", "sodium phosphate", "calcium phosphate", "potassium phosphate")):
            return "Phosphate", "Inorganic"
        if any(k in all_txt for k in ("silicon dioxide", "silica", "talc")):
            return "Silicate", "Inorganic"
        if any(k in all_txt for k in ("zinc oxide", "titanium dioxide", "magnesium oxide", "aluminum oxide", "aluminium oxide", "iron(iii) oxide", "iron oxide", "copper(ii) oxide", "copper oxide", "magnesium hydroxide", "calcium hydroxide")):
            return "Oxide_Hydroxide", "Inorganic"
        if any(k in all_txt for k in ("boric acid", "tetraborate", "ammonium nitrate", "sodium nitrate", "potassium nitrate", "ammonium chloride", "potassium ferricyanide", "potassium thiocyanate", "potassium bromide")):
            return "Other_Inorganic", "Inorganic"

    natural_bio = (
        "cellulose", "starch", "amylose", "dextran", "pectin", "algin",
        "chitosan", "xanthan", "guar", "gelatin", "carnauba", "abietic", "rosin",
    )
    if any(k in lbl for k in natural_bio) and "methyl cellulose" not in lbl and "ethyl cellulose" not in lbl and "carboxymethyl" not in lbl and "hydroxypropyl" not in lbl:
        return "Natural_Herbal_Paint", "Natural_Herbal_Paint"

    polymer_kw = (
        "poly(", "polyethylene", "polypropylene", "polyvinyl", "polydimethylsiloxane",
        "diglycidyl", "epoxy", "phthalic anhydride", "maleic anhydride", "succinic anhydride",
        "diisocyanate", "isoprene", "chloroprene", "acrylate", "methacrylate",
        "caprolactam", "styrene", "stearate", "phthalate", "adipate", "sebacate",
        "paraffin", "octacosane", "eicosane", "triacontane",
    )
    if any(k in lbl for k in polymer_kw) or family in {"resins_monomers_adhesives", "elastomers_additives"}:
        return "Polymer_Plastic", "Polymer_Plastic"

    return "Organic_Pharma", "Organic_Pharma"


def _estimate_spectrum_snr(y_als: np.ndarray) -> float:
    """Estimate signal-to-noise ratio from baseline-corrected peak amplitude vs high-freq MAD noise."""
    arr = np.asarray(y_als, dtype=np.float64)
    if len(arr) < 10:
        return 0.0
    sig_amp = float(np.percentile(arr, 99.5) - np.percentile(arr, 5.0))
    diff2 = np.diff(arr, n=2)
    med_d2 = float(np.median(diff2))
    mad_noise = float(np.median(np.abs(diff2 - med_d2))) / (0.6745 * np.sqrt(6.0))
    return max(0.0, sig_amp / max(mad_noise, 1e-6))


def harmonize_open_v4_datasets(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
    max_per_group: int = 20,
    dup_cos_threshold: float = 0.992,
) -> dict[str, Any]:
    """Pruned, balanced, deduplicated v4 harmonization -> ``open_harmonized_v4_wide.csv``.

    Explicitly excludes:
      - ``FTIR_PLASTICS`` (redundant 6-plastic scans already represented by OpenSpecy/FLOPP)
      - ``MNHN`` ``GEOL`` (``Rock_Mixture`` impure mixtures; retains only clean ``MIN`` & ``ORG``)
      - Group replicates beyond ``max_per_group`` (ranked by spectral coverage + SNR)
      - Near-duplicate spectra (cosine > ``dup_cos_threshold``) within same (superclass, base name)
      - ``OWN_TUBITAK_2209A`` measurements (strictly held out)
    """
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
    # NOTE: FTIR_PLASTICS intentionally omitted in v4 to eliminate redundant 6-plastic dominance.
    if (extra_dir / "qib_chemometrics").exists():
        all_records.extend(load_qib_dataset(extra_dir / "qib_chemometrics"))
    if (extra_dir / "nist_ir").exists():
        all_records.extend(load_nist_ir_dataset(extra_dir / "nist_ir"))

    pruned_counts: dict[str, dict[str, int]] = {}

    def _rec_prune(source: str, reason: str) -> None:
        bucket = pruned_counts.setdefault(reason, {})
        bucket[source] = bucket.get(source, 0) + 1

    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for rec in all_records:
        if rec.source == "OWN_TUBITAK_2209A":
            continue
        if rec.source == "MNHN" and "MNHN_CAT=GEOL" in (rec.description or ""):
            _rec_prune(rec.source, "mnhn_geol_excluded")
            continue
        if rec.record_id in seen_ids:
            _rec_prune(rec.source, "duplicate_id")
            continue
        seen_ids.add(rec.record_id)

        x_min = float(rec.wavenumbers.min())
        x_max = float(rec.wavenumbers.max())
        y_max = float(rec.intensities.max())

        if rec.source in {"RRUFF", "INFRA-ART"}:
            if x_min > grid_min or x_max < grid_max:
                _rec_prune(rec.source, "coverage_gap")
                continue
        else:
            max_lo = 675.0 if rec.source == "NIST_IR" else 665.0
            if x_min > max_lo or x_max < 3750.0:
                _rec_prune(rec.source, "coverage_gap")
                continue

        if (
            rec.source in {"INFRA-ART", "FLOPP"}
            or (rec.source == "LATVIAN_HERBAL" and y_max > 5.0)
            or ("TRANSMIT" in (rec.y_unit or "").upper() or "%T" in (rec.y_unit or "").upper())
        ):
            y_abs = transmittance_to_absorbance(rec.intensities)
        else:
            if y_max > rruff_cutoff:
                _rec_prune(rec.source, "scale_outlier")
                continue
            y_abs = rec.intensities

        y_grid = np.interp(target_grid, rec.wavenumbers, y_abs)
        if np.isnan(y_grid).any() or np.isinf(y_grid).any() or float(np.ptp(y_grid)) < 1e-4:
            _rec_prune(rec.source, "invalid_or_flat")
            continue

        chem_class, material_superclass = classify_v2_material(rec)
        if chem_class == "Rock_Mixture":
            _rec_prune(rec.source, "mnhn_geol_excluded")
            continue

        group_id = make_harmonized_group_id(rec.source, rec.label)
        norm_name = re.sub(r"\([^)]*\)", "", rec.label.lower()).strip()
        norm_name = re.sub(r"[^a-z0-9]+", "_", norm_name).strip("_") or group_id
        coverage_span = max(0.0, min(x_max, grid_max) - max(x_min, grid_min))

        candidates.append(
            {
                "id": rec.record_id,
                "sample_id": rec.sample_id,
                "label": rec.label,
                "chem_class": chem_class,
                "material_superclass": material_superclass,
                "group_id": group_id,
                "norm_name": norm_name,
                "technique": rec.technique,
                "instrument": rec.instrument,
                "source": rec.source,
                "supplier_or_locality": rec.supplier_or_locality,
                "chemical_info": rec.chemical_info,
                "coverage_span": coverage_span,
                "y_grid": y_grid,
            }
        )

    # Batch preprocess once to score SNR & unit vectors for capping + deduplication
    prep_cfg = cfg["preprocessing"]
    Y_mat = np.vstack([c["y_grid"] for c in candidates])
    Y_co2 = CO2RegionRemover(
        x_axis=target_grid,
        low=float(prep_cfg["co2_band"]["min_wavenumber"]),
        high=float(prep_cfg["co2_band"]["max_wavenumber"]),
        x_unit="cm^-1",
    ).fit_transform(Y_mat)
    Y_als = ALSBaselineCorrector(
        lam=float(prep_cfg["als_baseline"]["lam_ftir_default"]),
        p=float(prep_cfg["als_baseline"]["p"]),
        n_iter=int(prep_cfg["als_baseline"]["n_iter"]),
    ).fit_transform(Y_co2)
    Y_snv = SNVTransformer().fit_transform(Y_als)
    Y_unit = VectorNormalizer("l2").fit_transform(Y_snv).astype(np.float32)

    for idx, cand in enumerate(candidates):
        cand["snr"] = _estimate_spectrum_snr(Y_als[idx])
        cand["unit_vec"] = Y_unit[idx]

    # Step A: Cap each group_id to at most `max_per_group` best (coverage, SNR) entries
    by_group: dict[str, list[dict[str, Any]]] = {}
    for cand in candidates:
        by_group.setdefault(cand["group_id"], []).append(cand)

    capped: list[dict[str, Any]] = []
    for gid, items in by_group.items():
        items.sort(key=lambda c: (-round(c["coverage_span"], 1), -c["snr"], c["id"]))
        kept = items[:max_per_group]
        capped.extend(kept)
        for dropped in items[max_per_group:]:
            _rec_prune(dropped["source"], "capped_per_group")

    # Step B: Near-duplicate elimination (cos > 0.992) within (material_superclass, norm_name)
    by_identity: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for cand in capped:
        by_identity.setdefault((cand["material_superclass"], cand["norm_name"]), []).append(cand)

    final_cands: list[dict[str, Any]] = []
    for _key, items in by_identity.items():
        items.sort(key=lambda c: (-round(c["coverage_span"], 1), -c["snr"], c["id"]))
        kept_vecs: list[np.ndarray] = []
        for cand in items:
            vec = cand["unit_vec"]
            if kept_vecs:
                sims = np.dot(np.vstack(kept_vecs), vec)
                if float(np.max(sims)) > dup_cos_threshold:
                    _rec_prune(cand["source"], "near_duplicate_cos_gt_0.992")
                    continue
            kept_vecs.append(vec)
            final_cands.append(cand)

    # Restore deterministic sorted order by (source, id)
    final_cands.sort(key=lambda c: (c["source"], c["id"]))

    wide_rows: list[dict[str, Any]] = []
    for cand in final_cands:
        row: dict[str, Any] = {
            "id": cand["id"],
            "sample_id": cand["sample_id"],
            "label": cand["label"],
            "chem_class": cand["chem_class"],
            "material_superclass": cand["material_superclass"],
            "group_id": cand["group_id"],
            "technique": cand["technique"],
            "instrument": cand["instrument"],
            "source": cand["source"],
            "supplier_or_locality": cand["supplier_or_locality"],
            "chemical_info": cand["chemical_info"],
        }
        for col_name, val in zip(wn_cols, cand["y_grid"]):
            row[col_name] = float(val)
        wide_rows.append(row)

    wide_df = pd.DataFrame(wide_rows)
    out_csv = processed_dir / "open_harmonized_v4_wide.csv"
    wide_df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    v3_report_path = processed_dir / "open_harmonization_v3_report.json"
    v3_counts: dict[str, Any] = {}
    if v3_report_path.exists():
        v3_counts = json.loads(v3_report_path.read_text(encoding="utf-8")).get("n_harmonized_by_source", {})

    report = {
        "n_raw_loaded": len(all_records),
        "n_harmonized_total": int(len(wide_df)),
        "max_per_group": max_per_group,
        "dup_cos_threshold": dup_cos_threshold,
        "n_harmonized_by_source": wide_df["source"].value_counts().to_dict(),
        "n_harmonized_v3_by_source": v3_counts,
        "n_harmonized_by_superclass": wide_df["material_superclass"].value_counts().to_dict(),
        "pruned_summary": pruned_counts,
        "wavenumber_grid": {
            "min_cm1": float(target_grid.min()),
            "max_cm1": float(target_grid.max()),
            "step_cm1": grid_step,
            "n_features": int(len(target_grid)),
        },
        "total_nan_count": int(wide_df[wn_cols].isna().sum().sum()),
        "own_ftir_excluded_from_training": True,
    }
    report_path = processed_dir / "open_harmonization_v4_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def harmonize_open_v5_datasets(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
    max_per_group: int = 25,
    dup_cos_threshold: float = 0.995,
) -> dict[str, Any]:
    """Expanded, balanced, deduplicated v5 harmonization -> ``open_harmonized_v5_wide.csv``.

    Includes:
      - ``RRUFF``, ``INFRA-ART``, ``SWGDRUG``, ``QIB_FOOD``, ``MNHN`` (MIN & ORG only),
        ``NIST_IR`` (expanded condensed-phase), ``FLOPP`` (sub-variant recovery),
        ``OPEN_SPECY`` (smart ATR/Transmission/Reflectance recovery), ``FASTEX_KCL``
        (textile & fiber ATR-FTIR), and ``LATVIAN_HERBAL`` (if present locally).

    Strictly excludes:
      - ``FTIR_PLASTICS`` redundant 6-plastic dump
      - ``MNHN`` ``GEOL`` impure rock mixtures
      - Near-duplicate spectra (cosine > ``dup_cos_threshold``) within same (superclass, base name)
      - Replicates exceeding ``max_per_group`` per ``group_id``
      - ``OWN_TUBITAK_2209A`` measurements (strictly held out)
    """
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
    if (extra_dir / "fastex_kcl").exists():
        all_records.extend(load_fastex_kcl_dataset(extra_dir / "fastex_kcl"))
    if (extra_dir / "latvian_herbal").exists():
        all_records.extend(load_latvian_herbal_dataset(extra_dir / "latvian_herbal"))
    if (extra_dir / "mnhn").exists():
        all_records.extend(load_mnhn_dataset(extra_dir / "mnhn"))
    # NOTE: FTIR_PLASTICS intentionally excluded in v5 as well.
    if (extra_dir / "qib_chemometrics").exists():
        all_records.extend(load_qib_dataset(extra_dir / "qib_chemometrics"))
    if (extra_dir / "nist_ir").exists():
        all_records.extend(load_nist_ir_dataset(extra_dir / "nist_ir"))

    pruned_counts: dict[str, dict[str, int]] = {}

    def _rec_prune(source: str, reason: str) -> None:
        bucket = pruned_counts.setdefault(reason, {})
        bucket[source] = bucket.get(source, 0) + 1

    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for rec in all_records:
        if rec.source == "OWN_TUBITAK_2209A":
            continue
        if rec.source == "MNHN" and "MNHN_CAT=GEOL" in (rec.description or ""):
            _rec_prune(rec.source, "mnhn_geol_excluded")
            continue
        if rec.record_id in seen_ids:
            _rec_prune(rec.source, "duplicate_id")
            continue
        seen_ids.add(rec.record_id)

        x_min = float(rec.wavenumbers.min())
        x_max = float(rec.wavenumbers.max())
        y_max = float(rec.intensities.max())

        if rec.source in {"RRUFF", "INFRA-ART"}:
            if x_min > grid_min or x_max < grid_max:
                _rec_prune(rec.source, "coverage_gap")
                continue
        else:
            if rec.source == "FLOPP":
                max_lo = 690.0
            elif rec.source in {"NIST_IR", "FASTEX_KCL"}:
                max_lo = 675.0
            else:
                max_lo = 665.0
            if x_min > max_lo or x_max < 3750.0:
                _rec_prune(rec.source, "coverage_gap")
                continue

        if (
            rec.source in {"INFRA-ART", "FLOPP"}
            or (rec.source in {"LATVIAN_HERBAL", "FASTEX_KCL"} and y_max > 5.0)
            or ("TRANSMIT" in (rec.y_unit or "").upper() or "%T" in (rec.y_unit or "").upper())
        ):
            y_abs = transmittance_to_absorbance(rec.intensities)
        else:
            if y_max > rruff_cutoff:
                _rec_prune(rec.source, "scale_outlier")
                continue
            y_abs = rec.intensities

        y_grid = np.interp(target_grid, rec.wavenumbers, y_abs)
        if np.isnan(y_grid).any() or np.isinf(y_grid).any() or float(np.ptp(y_grid)) < 1e-4:
            _rec_prune(rec.source, "invalid_or_flat")
            continue

        chem_class, material_superclass = classify_v2_material(rec)
        if chem_class == "Rock_Mixture":
            _rec_prune(rec.source, "mnhn_geol_excluded")
            continue

        # Keep group_id strictly at base material/family level for leakage-free StratifiedGroupKFold
        if rec.source in {"FLOPP", "FASTEX_KCL"} and rec.chemical_info:
            group_basis = rec.chemical_info
        else:
            group_basis = rec.label
        group_id = make_harmonized_group_id(rec.source, group_basis)

        norm_name = re.sub(r"\([^)]*\)", "", group_basis.lower()).strip()
        norm_name = re.sub(r"[^a-z0-9]+", "_", norm_name).strip("_") or group_id
        coverage_span = max(0.0, min(x_max, grid_max) - max(x_min, grid_min))

        candidates.append(
            {
                "id": rec.record_id,
                "sample_id": rec.sample_id,
                "label": rec.label,
                "chem_class": chem_class,
                "material_superclass": material_superclass,
                "group_id": group_id,
                "norm_name": norm_name,
                "technique": rec.technique,
                "instrument": rec.instrument,
                "source": rec.source,
                "supplier_or_locality": rec.supplier_or_locality,
                "chemical_info": rec.chemical_info,
                "coverage_span": coverage_span,
                "y_grid": y_grid,
            }
        )

    prep_cfg = cfg["preprocessing"]
    Y_mat = np.vstack([c["y_grid"] for c in candidates])
    Y_co2 = CO2RegionRemover(
        x_axis=target_grid,
        low=float(prep_cfg["co2_band"]["min_wavenumber"]),
        high=float(prep_cfg["co2_band"]["max_wavenumber"]),
        x_unit="cm^-1",
    ).fit_transform(Y_mat)
    Y_als = ALSBaselineCorrector(
        lam=float(prep_cfg["als_baseline"]["lam_ftir_default"]),
        p=float(prep_cfg["als_baseline"]["p"]),
        n_iter=int(prep_cfg["als_baseline"]["n_iter"]),
    ).fit_transform(Y_co2)
    Y_snv = SNVTransformer().fit_transform(Y_als)
    Y_unit = VectorNormalizer("l2").fit_transform(Y_snv).astype(np.float32)

    for idx, cand in enumerate(candidates):
        cand["snr"] = _estimate_spectrum_snr(Y_als[idx])
        cand["unit_vec"] = Y_unit[idx]

    # Step A: Near-duplicate elimination (cos > dup_cos_threshold) FIRST so capping keeps max diverse variants!
    by_identity: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for cand in candidates:
        by_identity.setdefault((cand["material_superclass"], cand["norm_name"]), []).append(cand)

    deduped: list[dict[str, Any]] = []
    for _key, items in by_identity.items():
        items.sort(key=lambda c: (-round(c["coverage_span"], 1), -c["snr"], c["id"]))
        kept_vecs: list[np.ndarray] = []
        for cand in items:
            vec = cand["unit_vec"]
            if kept_vecs:
                sims = np.dot(np.vstack(kept_vecs), vec)
                if float(np.max(sims)) > dup_cos_threshold:
                    _rec_prune(cand["source"], f"near_duplicate_cos_gt_{dup_cos_threshold:g}")
                    continue
            kept_vecs.append(vec)
            deduped.append(cand)

    # Step B: Group cap at `max_per_group` best (coverage, SNR) unique variants
    by_group: dict[str, list[dict[str, Any]]] = {}
    for cand in deduped:
        by_group.setdefault(cand["group_id"], []).append(cand)

    final_cands: list[dict[str, Any]] = []
    for _gid, items in by_group.items():
        items.sort(key=lambda c: (-round(c["coverage_span"], 1), -c["snr"], c["id"]))
        final_cands.extend(items[:max_per_group])
        for dropped in items[max_per_group:]:
            _rec_prune(dropped["source"], "capped_per_group")

    final_cands.sort(key=lambda c: (c["source"], c["id"]))

    wide_rows: list[dict[str, Any]] = []
    for cand in final_cands:
        row: dict[str, Any] = {
            "id": cand["id"],
            "sample_id": cand["sample_id"],
            "label": cand["label"],
            "chem_class": cand["chem_class"],
            "material_superclass": cand["material_superclass"],
            "group_id": cand["group_id"],
            "technique": cand["technique"],
            "instrument": cand["instrument"],
            "source": cand["source"],
            "supplier_or_locality": cand["supplier_or_locality"],
            "chemical_info": cand["chemical_info"],
        }
        for col_name, val in zip(wn_cols, cand["y_grid"]):
            row[col_name] = float(val)
        wide_rows.append(row)

    wide_df = pd.DataFrame(wide_rows)
    out_csv = processed_dir / "open_harmonized_v5_wide.csv"
    wide_df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    v4_report_path = processed_dir / "open_harmonization_v4_report.json"
    v4_counts: dict[str, Any] = {}
    if v4_report_path.exists():
        v4_counts = json.loads(v4_report_path.read_text(encoding="utf-8")).get("n_harmonized_by_source", {})

    report = {
        "n_raw_loaded": len(all_records),
        "n_harmonized_total": int(len(wide_df)),
        "max_per_group": max_per_group,
        "dup_cos_threshold": dup_cos_threshold,
        "n_harmonized_by_source": wide_df["source"].value_counts().to_dict(),
        "n_harmonized_v4_by_source": v4_counts,
        "n_harmonized_by_superclass": wide_df["material_superclass"].value_counts().to_dict(),
        "n_unique_groups": int(wide_df["group_id"].nunique()),
        "pruned_summary": pruned_counts,
        "wavenumber_grid": {
            "min_cm1": float(target_grid.min()),
            "max_cm1": float(target_grid.max()),
            "step_cm1": grid_step,
            "n_features": int(len(target_grid)),
        },
        "total_nan_count": int(wide_df[wn_cols].isna().sum().sum()),
        "own_ftir_excluded_from_training": True,
    }
    report_path = processed_dir / "open_harmonization_v5_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    import sys

    if "--v5" in sys.argv:
        out = harmonize_open_v5_datasets()
    elif "--v4" in sys.argv:
        out = harmonize_open_v4_datasets()
    elif "--v3" in sys.argv:
        out = harmonize_open_v3_datasets()
    elif "--v2" in sys.argv:
        out = harmonize_open_v2_datasets()
    else:
        out = harmonize_open_datasets(export_long_csv=True)
    summary = {k: v for k, v in out.items() if k != "excluded_records"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
