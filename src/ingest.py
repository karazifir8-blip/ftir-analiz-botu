"""Data ingestion, parsing, and scientific audit for raw JASCO spectral files.

Parses JASCO ``.txt`` exports (handling Turkish locale comma OR dot decimals
and varying encodings), strictly segregates spectra by physical modality
(UV-Vis ``nm`` vs ATR-FTIR ``cm^-1``) so incompatible axes are never mixed,
and exports clean processed tables + an honest JSON audit report.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.harmonize import build_common_wavenumber_grid, transmittance_to_absorbance
from src.utils import get_project_root, load_config, resolve_path, set_seed


@dataclass
class ParsedSpectrum:
    """Structured container for a single parsed JASCO spectrum."""

    sample_id: str
    filename: str
    encoding: str
    metadata: dict[str, str]
    x_values: np.ndarray
    y_values: np.ndarray
    x_unit: str
    y_unit: str
    modality: str
    stage: str
    uv_time_min: float | None
    is_control: bool
    group_id: str
    warnings: list[str] = field(default_factory=list)


def _decode_bytes(raw_bytes: bytes, encodings: list[str]) -> tuple[str, str]:
    """Decode raw bytes by probing encodings and rejecting UTF-16 mojibake."""
    for enc in encodings:
        try:
            text = raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
        if "XYDATA" in text or "ORIGIN" in text or "DATA TYPE" in text:
            return text, enc
    return raw_bytes.decode("cp1254", errors="replace"), "cp1254-replace"


def _parse_locale_float(token: str) -> float:
    """Convert dot- or comma-decimal numeric string to float."""
    return float(token.strip().replace(",", "."))


def _meta_get_ci(metadata: dict[str, str], *keys: str, default: str = "") -> str:
    """Case-insensitive lookup across parsed JASCO metadata keys."""
    lower_map = {k.lower(): v for k, v in metadata.items()}
    for k in keys:
        if k.lower() in lower_map and lower_map[k.lower()]:
            return lower_map[k.lower()]
    return default


def infer_modality(x_unit: str, data_type: str, model_name: str) -> str:
    """Infer physical spectroscopy modality from JASCO metadata fields.

    Neden boyle yaptik: Ayni klasorde hem UV-Vis (nm) hem FTIR (cm^-1) dosyalari
    bulunabilir; iki farkli fiziksel modaliteyi kesin olarak ayirmak gerekir.
    """
    joined = f"{x_unit} {data_type} {model_name}".upper()
    if any(tok in joined for tok in ("WAVENUMBER", "1/CM", "CM-1", "CM^-1", "INFRARED", "FT/IR", "FTIR")):
        return "ftir"
    if any(tok in joined for tok in ("NANOMETER", "NM", "ULTRAVIOLET", "UV-VIS", "V-770")):
        return "uv_vis"
    return "unknown"


def normalize_x_unit(raw_x_unit: str) -> str:
    """Normalize X-axis unit strings to canonical symbols (``nm`` or ``cm^-1``)."""
    upper = raw_x_unit.strip().upper()
    if "NANOMETER" in upper or upper == "NM" or "[NM]" in upper:
        return "nm"
    if any(tok in upper for tok in ("WAVENUMBER", "1/CM", "CM-1", "CM^-1")):
        return "cm^-1"
    return raw_x_unit.strip() or "unknown"


def parse_sample_label(filename_stem: str) -> tuple[str, str, float | None, bool, str]:
    """Extract standardized sample metadata from filename stem."""
    stem = filename_stem.strip()
    upper = stem.upper()

    if upper in {"KÖ", "KO", "KÖ_0", "KONTROL_ONCESI"}:
        return stem, "control_before_dark", np.nan, True, "control_pre_dark"
    if upper in {"KS", "KONTROL_SONRASI"}:
        return stem, "control_after_dark", 0.0, True, "control_post_dark"

    match = re.search(r"(\d+(?:[.,]\d+)?)\s*dk", stem, flags=re.IGNORECASE)
    if match:
        minutes = float(match.group(1).replace(",", "."))
        return stem, "uv_irradiated", minutes, False, f"uv_{int(minutes)}min"

    if "CEZNO" in upper:
        return stem, "catalyst_ce_zno", np.nan, False, "own_ftir_ce_zno"
    if "GÜMÜŞ" in upper or "GUMUS" in upper or "AG3PO4" in upper:
        return stem, "catalyst_ag3po4", np.nan, False, "own_ftir_ag3po4"
    if "SON ÜRÜN" in upper or "SON URUN" in upper:
        return stem, "catalyst_nanocomposite", np.nan, False, "own_ftir_composite"

    return stem, "unclassified", np.nan, False, f"sample_{stem}"


def parse_jasco_txt(file_path: Path, encodings_to_try: list[str] | None = None) -> ParsedSpectrum:
    """Parse a single JASCO ``.txt`` spectral export with structural validation."""
    encodings = encodings_to_try or ["utf-8-sig", "cp1254", "latin1", "utf-16"]
    raw_bytes = file_path.read_bytes()
    text, used_encoding = _decode_bytes(raw_bytes, encodings)
    lines = text.splitlines()

    metadata: dict[str, str] = {}
    xy_pairs: list[tuple[float, float]] = []
    in_xy = False
    warnings: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not in_xy:
            if stripped == "XYDATA":
                in_xy = True
                continue
            if "\t" in line:
                key, val = line.split("\t", 1)
                metadata[key.strip()] = val.strip()
        else:
            if not stripped or stripped.startswith("["):
                in_xy = False
                continue
            parts = stripped.split("\t")
            if len(parts) < 2:
                parts = stripped.split()
            if len(parts) >= 2:
                xy_pairs.append((_parse_locale_float(parts[0]), _parse_locale_float(parts[1])))
            else:
                warnings.append(f"Unparsed XYDATA line: {stripped}")

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("[") or stripped == "XYDATA":
            continue
        if "\t" in line:
            key, val = line.split("\t", 1)
            k_clean = key.strip()
            if k_clean and k_clean not in metadata:
                metadata[k_clean] = val.strip()

    if not xy_pairs:
        raise ValueError(f"No XYDATA points found in {file_path}")

    arr = np.asarray(xy_pairs, dtype=np.float64)
    x_raw = arr[:, 0]
    y_raw = arr[:, 1]

    if x_raw[0] > x_raw[-1]:
        order = np.argsort(x_raw)
        x_values = x_raw[order]
        y_values = y_raw[order]
    else:
        x_values = x_raw
        y_values = y_raw

    npoints_raw = _meta_get_ci(metadata, "NPOINTS")
    if npoints_raw:
        try:
            expected_n = int(float(npoints_raw.replace(",", ".")))
            if expected_n != len(x_values):
                warnings.append(f"NPOINTS mismatch: header={expected_n}, parsed={len(x_values)}")
        except ValueError:
            warnings.append(f"Invalid NPOINTS header value: {npoints_raw}")

    if np.isnan(x_values).any() or np.isnan(y_values).any():
        warnings.append("NaN values detected in spectral array.")
    if np.isinf(x_values).any() or np.isinf(y_values).any():
        warnings.append("Inf values detected in spectral array.")

    raw_x_unit = _meta_get_ci(metadata, "XUNITS", "Horizontal axis")
    raw_y_unit = _meta_get_ci(metadata, "YUNITS", "Vertical axis", default="Absorbance")
    data_type = _meta_get_ci(metadata, "DATA TYPE")
    model_name = _meta_get_ci(metadata, "Model Name", "Model name")

    x_unit = normalize_x_unit(raw_x_unit)
    modality = infer_modality(raw_x_unit, data_type, model_name)
    sample_id, stage, uv_time_min, is_control, group_id = parse_sample_label(file_path.stem)

    return ParsedSpectrum(
        sample_id=sample_id,
        filename=file_path.name,
        encoding=used_encoding,
        metadata=metadata,
        x_values=x_values,
        y_values=y_values,
        x_unit=x_unit,
        y_unit=raw_y_unit,
        modality=modality,
        stage=stage,
        uv_time_min=uv_time_min,
        is_control=is_control,
        group_id=group_id,
        warnings=warnings,
    )


def _export_modality_group(
    specs: list[ParsedSpectrum],
    jws_stems: set[str],
    jws_sizes: dict[str, int],
    processed_dir: Path,
    prefix: str,
    convert_transmittance_to_abs: bool = False,
) -> dict[str, Any]:
    """Export one modality-pure set of spectra (never mixing nm and cm^-1)."""
    ref_x = specs[0].x_values
    grid_aligned = all(
        len(s.x_values) == len(ref_x) and np.allclose(s.x_values, ref_x, atol=1e-4)
        for s in specs
    )
    step_sizes = np.unique(np.round(np.diff(ref_x), 6)).tolist()
    x_col_names = [f"x_{val:g}" for val in ref_x]

    meta_rows, wide_rows, long_rows = [], [], []
    for idx, spec in enumerate(specs):
        meta_rows.append(
            {
                "sample_order": idx,
                "sample_id": spec.sample_id,
                "filename": spec.filename,
                "stage": spec.stage,
                "uv_time_min": spec.uv_time_min,
                "is_control": spec.is_control,
                "group_id": spec.group_id,
                "modality": spec.modality,
                "x_unit": spec.x_unit,
                "y_unit": spec.y_unit,
                "instrument_model": _meta_get_ci(spec.metadata, "Model Name", "Model name"),
                "accessory": _meta_get_ci(spec.metadata, "Accessory"),
                "institution": _meta_get_ci(spec.metadata, "Company"),
                "measurement_date": _meta_get_ci(spec.metadata, "Measurement Date", "Measurement date"),
                "data_type": _meta_get_ci(spec.metadata, "DATA TYPE"),
                "locale": _meta_get_ci(spec.metadata, "LOCALE"),
                "encoding": spec.encoding,
                "n_points": len(spec.x_values),
                "x_min": float(spec.x_values.min()),
                "x_max": float(spec.x_values.max()),
                "y_min": float(spec.y_values.min()),
                "y_max": float(spec.y_values.max()),
                "has_jws_pair": spec.sample_id in jws_stems,
                "jws_size_bytes": jws_sizes.get(spec.sample_id, 0),
                "warnings": "; ".join(spec.warnings),
            }
        )

        y_vals = spec.y_values if grid_aligned else np.interp(ref_x, spec.x_values, spec.y_values)
        if convert_transmittance_to_abs and "TRANSMITTANCE" in spec.y_unit.upper():
            y_out = transmittance_to_absorbance(y_vals)
            y_col_label = "absorbance"
        else:
            y_out = y_vals
            y_col_label = "absorbance"

        wide_row: dict[str, Any] = {
            "sample_id": spec.sample_id,
            "stage": spec.stage,
            "uv_time_min": spec.uv_time_min,
            "is_control": spec.is_control,
            "group_id": spec.group_id,
            "modality": spec.modality,
            "x_unit": spec.x_unit,
        }
        for col_name, y_v in zip(x_col_names, y_out):
            wide_row[col_name] = float(y_v)
        wide_rows.append(wide_row)

        for x_v, y_v in zip(spec.x_values, y_out if grid_aligned else y_out):
            long_rows.append(
                {
                    "sample_id": spec.sample_id,
                    "stage": spec.stage,
                    "uv_time_min": spec.uv_time_min,
                    "is_control": spec.is_control,
                    "modality": spec.modality,
                    "x_unit": spec.x_unit,
                    "x_value": float(x_v),
                    y_col_label: float(y_v),
                }
            )

    meta_df = pd.DataFrame(meta_rows)
    wide_df = pd.DataFrame(wide_rows)
    long_df = pd.DataFrame(long_rows)

    meta_path = processed_dir / f"{prefix}_metadata.csv"
    wide_path = processed_dir / (f"{prefix}_spectra_wide.csv" if prefix == "own" else f"{prefix}_wide.csv")
    long_path = processed_dir / (f"{prefix}_spectra_long.csv" if prefix == "own" else f"{prefix}_long.csv")

    meta_df.to_csv(meta_path, index=False, encoding="utf-8-sig")
    wide_df.to_csv(wide_path, index=False, encoding="utf-8-sig")
    long_df.to_csv(long_path, index=False, encoding="utf-8-sig")

    return {
        "n_spectra": len(specs),
        "samples": [s.sample_id for s in specs],
        "x_unit": specs[0].x_unit,
        "y_units_raw": sorted({s.y_unit for s in specs}),
        "converted_transmittance_to_abs": convert_transmittance_to_abs,
        "grid_aligned": grid_aligned,
        "n_spectral_points": int(len(ref_x)),
        "x_range": [float(ref_x.min()), float(ref_x.max())],
        "x_step_sizes": step_sizes,
        "total_nan_count": int(wide_df[x_col_names].isna().sum().sum()),
    }


def audit_and_export_own_dataset(
    config: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Audit own raw files (own/ and optional own_ftir/), strictly separating UV-Vis and FTIR."""
    root = project_root or get_project_root()
    cfg = config or load_config(root / "config.yaml")
    set_seed(int(cfg.get("seed", 42)))

    raw_dir = resolve_path(cfg["paths"]["raw_own_dir"], root)
    own_ftir_dir_cfg = cfg["paths"].get("raw_own_ftir_dir")
    raw_ftir_dir = resolve_path(own_ftir_dir_cfg, root) if own_ftir_dir_cfg else None
    processed_dir = resolve_path(cfg["paths"]["processed_dir"], root)
    processed_dir.mkdir(parents=True, exist_ok=True)

    # Collect files, preferring raw_ftir_dir if identical filenames appear in both directories
    seen_names: set[str] = set()
    txt_files: list[Path] = []
    jws_files: list[Path] = []
    for folder in ([raw_ftir_dir, raw_dir] if (raw_ftir_dir and raw_ftir_dir.exists()) else [raw_dir]):
        for p in sorted(folder.glob("*.txt")):
            if p.name not in seen_names:
                seen_names.add(p.name)
                txt_files.append(p)
        for p in sorted(folder.glob("*.jws")):
            if p.name not in seen_names:
                seen_names.add(p.name)
                jws_files.append(p)
    txt_files.sort(key=lambda p: p.name)
    jws_files.sort(key=lambda p: p.name)

    if not txt_files:
        raise FileNotFoundError(f"No .txt spectral files found in {raw_dir}")

    encodings = cfg.get("ingest", {}).get("encodings_to_try")
    sample_order = cfg.get("ingest", {}).get("sample_order", [])
    order_map = {name: idx for idx, name in enumerate(sample_order)}

    parsed: list[ParsedSpectrum] = []
    parse_errors: list[dict[str, str]] = []
    for txt_path in txt_files:
        try:
            parsed.append(parse_jasco_txt(txt_path, encodings))
        except Exception as exc:
            parse_errors.append({"file": txt_path.name, "error": str(exc)})

    jws_stems = {p.stem for p in jws_files}
    jws_sizes = {p.stem: p.stat().st_size for p in jws_files}

    uv_specs = [s for s in parsed if s.modality == "uv_vis"]
    ftir_specs = [s for s in parsed if s.modality == "ftir"]
    uv_specs.sort(key=lambda s: (order_map.get(s.sample_id, 999), s.sample_id))
    ftir_specs.sort(key=lambda s: s.sample_id)

    uv_summary = (
        _export_modality_group(uv_specs, jws_stems, jws_sizes, processed_dir, prefix="own")
        if uv_specs
        else {}
    )
    ftir_summary = (
        _export_modality_group(
            ftir_specs,
            jws_stems,
            jws_sizes,
            processed_dir,
            prefix="own_ftir",
            convert_transmittance_to_abs=True,
        )
        if ftir_specs
        else {}
    )

    # Also export FTIR harmonized onto the shared open_ftir grid (452-3800 cm^-1, 4 cm^-1)
    if ftir_specs:
        open_cfg = cfg["open_ftir"]
        grid = build_common_wavenumber_grid(
            float(open_cfg["grid_min_cm1"]),
            float(open_cfg["grid_max_cm1"]),
            float(open_cfg["grid_step_cm1"]),
        )
        wn_cols = [f"wn_{v:g}" for v in grid]
        harm_rows = []
        for s in ftir_specs:
            abs_y = (
                transmittance_to_absorbance(s.y_values)
                if "TRANSMITTANCE" in s.y_unit.upper()
                else s.y_values
            )
            y_grid = np.interp(grid, s.x_values, abs_y)
            row: dict[str, Any] = {
                "sample_id": s.sample_id,
                "stage": s.stage,
                "group_id": s.group_id,
                "instrument": _meta_get_ci(s.metadata, "Model Name", "Model name"),
                "accessory": _meta_get_ci(s.metadata, "Accessory"),
            }
            for col, val in zip(wn_cols, y_grid):
                row[col] = float(val)
            harm_rows.append(row)
        pd.DataFrame(harm_rows).to_csv(
            processed_dir / "own_ftir_harmonized_wide.csv", index=False, encoding="utf-8-sig"
        )

    audit_report = {
        "n_txt_files": len(txt_files),
        "n_jws_files": len(jws_files),
        "n_parsed_ok": len(parsed),
        "parse_errors": parse_errors,
        "detected_modalities": sorted({s.modality for s in parsed}),
        "modality_segregation_note": (
            "UV-Vis (190-800 nm, V-770) and ATR-FTIR (399-4000 cm^-1, FT/IR-4700typeA) "
            "spectra are strictly separated into independent processed tables and never mixed."
        ),
        "uv_vis_summary": uv_summary,
        "ftir_summary": ftir_summary,
        "small_sample_warning": (
            f"Own UV-Vis (n={len(uv_specs)}) and Own Catalyst ATR-FTIR (n={len(ftir_specs)}) "
            "are strictly excluded from supervised ML training due to small sample counts."
        ),
    }

    with (processed_dir / "own_audit_report.json").open("w", encoding="utf-8") as fh:
        json.dump(audit_report, fh, indent=2, ensure_ascii=False)

    return audit_report


if __name__ == "__main__":
    report = audit_and_export_own_dataset()
    print(json.dumps(report, indent=2, ensure_ascii=False))
