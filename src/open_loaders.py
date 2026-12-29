"""Loaders for open-access FTIR spectral libraries (RRUFF IR & INFRA-ART).

Normalizes heterogeneous raw formats (RRUFF ASCII .txt and INFRA-ART
JCAMP-DX 4.24 .dx + metadata.csv) into a unified long schema:
    (id, sample_id, label, technique, instrument, source, wavenumber, intensity)
plus a clean per-spectrum metadata inventory table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


COMMON_LONG_COLUMNS = [
    "id",
    "sample_id",
    "label",
    "technique",
    "instrument",
    "source",
    "wavenumber",
    "intensity",
]


@dataclass
class OpenSpectrumRecord:
    """In-memory representation of a single loaded open FTIR spectrum."""

    record_id: str
    sample_id: str
    label: str
    technique: str
    instrument: str
    source: str
    wavenumbers: np.ndarray
    intensities: np.ndarray
    y_unit: str
    chemical_info: str = ""
    supplier_or_locality: str = ""
    description: str = ""
    file_path: str = ""
    warnings: list[str] = field(default_factory=list)


def parse_rruff_txt(file_path: Path) -> OpenSpectrumRecord:
    """Parse a single RRUFF Infrared ``.txt`` file safely.

    Neden boyle yaptik: RRUFF dosyalarinin cogunlugu virgul ayiricilidir ancak
    bazi yeni kayitlar TAB/bosluk kullanir ve 3 dosyada baslik metni alt satira
    tasmistir; bu yuzden satir bazli sayisal dogrulama ile okuruz.
    """
    stem = file_path.stem
    parts = stem.split("__")
    mineral_name = parts[0].strip()
    rruff_id = parts[1].strip() if len(parts) > 1 else stem

    header: dict[str, str] = {}
    xs: list[float] = []
    ys: list[float] = []
    warnings: list[str] = []

    text = file_path.read_text(encoding="utf-8", errors="replace")
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("##"):
            if "=" in stripped:
                key, val = stripped[2:].split("=", 1)
                header[key.strip()] = val.strip()
            continue

        tokens = re.split(r"[,\t;\s]+", stripped)
        if len(tokens) == 2:
            try:
                x_val = float(tokens[0])
                y_val = float(tokens[1])
                xs.append(x_val)
                ys.append(y_val)
                continue
            except ValueError:
                pass
        warnings.append(f"Skipped non-numeric line {line_no}: {stripped[:40]}")

    if not xs:
        raise ValueError(f"No valid XY spectral points parsed from {file_path.name}")

    wavenumbers = np.asarray(xs, dtype=np.float64)
    intensities = np.asarray(ys, dtype=np.float64)
    if wavenumbers[0] > wavenumbers[-1]:
        order = np.argsort(wavenumbers)
        wavenumbers = wavenumbers[order]
        intensities = intensities[order]

    desc = header.get("DESCRIPTION", "")
    technique = "ATR-FTIR" if "ATR" in desc.upper() else "IR (Transmission/Powder)"
    record_id = f"rruff__{rruff_id}__{stem.split('__')[-1][:8]}"

    return OpenSpectrumRecord(
        record_id=record_id,
        sample_id=rruff_id,
        label=mineral_name,
        technique=technique,
        instrument="RRUFF_IR_Mixed",
        source="RRUFF",
        wavenumbers=wavenumbers,
        intensities=intensities,
        y_unit="absorbance_or_arbitrary",
        chemical_info=header.get("IDEAL CHEMISTRY", ""),
        supplier_or_locality=header.get("LOCALITY", ""),
        description=desc,
        file_path=str(file_path),
        warnings=warnings,
    )


def parse_jcamp_affn_dx(file_path: Path) -> tuple[dict[str, str], np.ndarray, np.ndarray, list[str]]:
    """Parse an INFRA-ART JCAMP-DX 4.24 AFFN ``(X++(Y..Y))`` ``.dx`` spectrum."""
    header: dict[str, str] = {}
    xs: list[float] = []
    ys: list[float] = []
    warnings: list[str] = []

    text = file_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    # First pass for headers so YFACTOR / DELTAX are known before parsing XYDATA
    in_xy = False
    xy_lines: list[str] = []
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("##"):
            if stripped.startswith("##XYDATA="):
                header["XYDATA"] = stripped.split("=", 1)[1].strip()
                in_xy = True
                continue
            if stripped.startswith("##END="):
                in_xy = False
                continue
            if "=" in stripped and not in_xy:
                key, val = stripped[2:].split("=", 1)
                header[key.strip()] = val.strip()
        elif in_xy:
            xy_lines.append(stripped)

    y_factor = float(header.get("YFACTOR", "1.0"))
    x_factor = float(header.get("XFACTOR", "1.0"))
    delta_x = float(header.get("DELTAX", "1.0"))

    for line in xy_lines:
        nums = line.split()
        if len(nums) < 2:
            continue
        x_start = float(nums[0]) * x_factor
        for offset, y_tok in enumerate(nums[1:]):
            xs.append(x_start + offset * delta_x)
            ys.append(float(y_tok) * y_factor)

    if not xs:
        raise ValueError(f"No XYDATA parsed from JCAMP-DX file {file_path.name}")

    wavenumbers = np.asarray(xs, dtype=np.float64)
    intensities = np.asarray(ys, dtype=np.float64)
    if wavenumbers[0] > wavenumbers[-1]:
        order = np.argsort(wavenumbers)
        wavenumbers = wavenumbers[order]
        intensities = intensities[order]

    expected_n = header.get("NPOINTS")
    if expected_n is not None and int(float(expected_n)) != len(wavenumbers):
        warnings.append(
            f"NPOINTS mismatch: header={expected_n}, parsed={len(wavenumbers)}"
        )

    return header, wavenumbers, intensities, warnings


def load_rruff_dataset(rruff_dir: Path) -> list[OpenSpectrumRecord]:
    """Load all RRUFF ``.txt`` IR spectra from ``rruff_dir``."""
    txt_files = sorted(rruff_dir.glob("*.txt"))
    if not txt_files:
        raise FileNotFoundError(f"No RRUFF .txt files found in {rruff_dir}")
    return [parse_rruff_txt(path) for path in txt_files]


def load_infra_art_dataset(infra_art_dir: Path) -> list[OpenSpectrumRecord]:
    """Load all INFRA-ART raw JCAMP-DX spectra joined with ``metadata.csv``.

    Neden boyle yaptik: Hazir baz cizgisi duzeltilmis .asc dosyalarini kullanmak
    yerine ham .dx (%T) dosyalarini aliyoruz; boylece RRUFF ve INFRA-ART uzerinde
    birebir ayni sızıntısız on isleme hattini adil sekilde uygulayabiliriz.
    """
    meta_path = infra_art_dir / "metadata.csv"
    raw_dir = infra_art_dir / "spectra" / "raw"
    if not meta_path.exists():
        raise FileNotFoundError(f"INFRA-ART metadata.csv not found at {meta_path}")

    meta = pd.read_csv(meta_path, sep=";", encoding="utf-8", encoding_errors="replace")
    records: list[OpenSpectrumRecord] = []

    for _, row in meta.iterrows():
        sample_id = str(row["SampleID"]).strip()
        sample_name = str(row["Sample name"]).strip()
        supplier = str(row["Source"]).strip()
        chem_info = str(row["Chemical information"]).strip()
        desc = str(row["Sample description"]).strip()
        dx_filename = str(row["FTIR_raw_file"]).strip()
        dx_path = raw_dir / dx_filename

        header, wn, vals, warnings = parse_jcamp_affn_dx(dx_path)
        y_unit = header.get("YUNITS", "% Transmittance")

        records.append(
            OpenSpectrumRecord(
                record_id=f"infra_art__{sample_id}",
                sample_id=sample_id,
                label=sample_name,
                technique="ATR-FTIR (Diamond)",
                instrument="PerkinElmer SpectrumTwo / GladiATR",
                source="INFRA-ART",
                wavenumbers=wn,
                intensities=vals,
                y_unit=y_unit,
                chemical_info=chem_info,
                supplier_or_locality=supplier,
                description=desc,
                file_path=str(dx_path),
                warnings=warnings,
            )
        )

    return records


def _parse_jcamp_affn_text(text: str, source_name: str) -> tuple[dict[str, str], np.ndarray, np.ndarray]:
    """Parse in-memory JCAMP-DX AFFN ``(X++(Y..Y))`` or ``(XY..XY)`` text into ascending arrays.

    Handles multi-block LINK/PNNL JCAMP files (e.g., dispersion index block followed
    by absorption index block) by keeping each block isolated and preferring
    absorbance / transmittance / absorption-index spectra over refractive dispersion.
    """
    blocks: list[tuple[dict[str, str], list[str]]] = []
    cur_header: dict[str, str] = {}
    cur_xy: list[str] = []
    in_xy = False

    def _flush_block() -> None:
        nonlocal cur_header, cur_xy, in_xy
        if cur_xy:
            blocks.append((cur_header, cur_xy))
        cur_header = {}
        cur_xy = []
        in_xy = False

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("##"):
            up = stripped.upper()
            if up.startswith("##TITLE=") and (cur_xy or cur_header.get("TITLE")):
                _flush_block()
            if up.startswith("##XYDATA="):
                cur_header["XYDATA"] = stripped.split("=", 1)[1].strip()
                in_xy = True
                continue
            if up.startswith("##END="):
                _flush_block()
                continue
            if "=" in stripped and not in_xy:
                key, val = stripped[2:].split("=", 1)
                cur_header[key.strip().upper()] = val.strip()
        elif in_xy:
            cur_xy.append(stripped)
    _flush_block()

    if not blocks:
        raise ValueError(f"No XYDATA parsed from JCAMP text {source_name}")

    def _block_priority(item: tuple[dict[str, str], list[str]]) -> tuple[int, int]:
        hdr, xlines = item
        yu = hdr.get("YUNITS", "").upper()
        if "DISPERSION" in yu or "REAL REFRACTIVE" in yu:
            return (-1, len(xlines))
        if "ABSORBANCE" in yu:
            return (3, len(xlines))
        if "TRANSMIT" in yu or "TRANSMISS" in yu:
            return (2, len(xlines))
        if "ABSORP" in yu:
            return (1, len(xlines))
        return (0, len(xlines))

    valid_blocks = [b for b in blocks if _block_priority(b)[0] >= 0]
    if not valid_blocks:
        raise ValueError(f"Only refractive dispersion block(s) found in {source_name}")

    header, xy_lines = max(valid_blocks, key=_block_priority)

    def _fval(key: str, default: float) -> float:
        raw = header.get(key)
        if raw is None or not raw.strip():
            return default
        return float(raw.strip().replace(",", "."))

    y_factor = _fval("YFACTOR", 1.0)
    x_factor = _fval("XFACTOR", 1.0)
    delta_x = _fval("DELTAX", 1.0)
    xy_mode = header.get("XYDATA", "").upper()

    num_re = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")

    xs: list[float] = []
    raw_ys: list[float] = []

    if "XY..XY" in xy_mode:
        for line in xy_lines:
            if re.search(r"[A-DF-Za-df-z%@]", line):
                raise ValueError(f"Compressed JCAMP-DX SQZ/DIF unsupported in {source_name}")
            toks = num_re.findall(line)
            if len(toks) >= 2:
                xs.append(float(toks[0]) * x_factor)
                raw_ys.append(float(toks[1]) * y_factor)
    else:
        if "FIRSTX" in header and "LASTX" in header:
            fx_check = _fval("FIRSTX", 0.0)
            lx_check = _fval("LASTX", 0.0)
            if lx_check < fx_check and delta_x > 0:
                delta_x = -delta_x

        for line in xy_lines:
            if re.search(r"[A-DF-Za-df-z%@]", line):
                raise ValueError(f"Compressed JCAMP-DX SQZ/DIF unsupported in {source_name}")
            toks = num_re.findall(line)
            if len(toks) < 2:
                continue
            x_start = float(toks[0]) * x_factor
            for offset, y_tok in enumerate(toks[1:]):
                y_val = float(y_tok) * y_factor
                xs.append(x_start + offset * delta_x)
                raw_ys.append(y_val)

        if (
            "FIRSTX" in header
            and "LASTX" in header
            and "NPOINTS" in header
            and len(raw_ys) >= 20
        ):
            n_pts_hdr = int(round(_fval("NPOINTS", 0.0)))
            if n_pts_hdr == len(raw_ys):
                wn = np.linspace(
                    _fval("FIRSTX", 0.0) * x_factor,
                    _fval("LASTX", 0.0) * x_factor,
                    n_pts_hdr,
                    dtype=np.float64,
                )
                xs = []

    if xs:
        wn = np.asarray(xs, dtype=np.float64)
    vals = np.asarray(raw_ys, dtype=np.float64)

    x_units = header.get("XUNITS", "").upper()
    if any(tok in x_units for tok in ("MICROMETER", "MICRON", "MICRONS", "UM")):
        valid_mask = wn > 0.1
        wn = 10000.0 / wn[valid_mask]
        vals = vals[valid_mask]

    if len(wn) > 1 and wn[0] > wn[-1]:
        order = np.argsort(wn)
        wn = wn[order]
        vals = vals[order]
    return header, wn, vals


def load_swgdrug_dataset(swgdrug_dir: Path) -> list[OpenSpectrumRecord]:
    """Load SWGDRUG IR Library JCAMP spectra from ``JCAMP_*.zip``."""
    import zipfile

    zips = sorted(swgdrug_dir.glob("JCAMP*.zip"))
    if not zips:
        return []

    records: list[OpenSpectrumRecord] = []
    with zipfile.ZipFile(zips[0]) as zf:
        for member in sorted(zf.namelist()):
            if not member.lower().endswith((".jdx", ".dx")):
                continue
            raw_text = zf.read(member).decode("utf-8", errors="replace")
            try:
                header, wn, vals = _parse_jcamp_affn_text(raw_text, member)
            except Exception:
                continue

            stem = Path(member).stem
            idx_match = re.match(r"^#?(\d+)\s*-\s*(.+)$", stem)
            sample_num = idx_match.group(1) if idx_match else stem
            raw_title = idx_match.group(2).strip() if idx_match else header.get("TITLE", stem)
            clean_label = re.sub(r"\s*\(Lot\s*#[^)]+\)\s*$", "", raw_title, flags=re.I).strip() or raw_title

            records.append(
                OpenSpectrumRecord(
                    record_id=f"swgdrug__{sample_num}",
                    sample_id=f"SWGDRUG_{sample_num}",
                    label=clean_label,
                    technique="ATR-FTIR / uFTIR (MCT)",
                    instrument=header.get("SPECTROMETER/DATA SYSTEM", "Nicolet iN10 MX"),
                    source="SWGDRUG",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit=header.get("YUNITS", "ABSORBANCE"),
                    chemical_info=clean_label,
                    supplier_or_locality=header.get("ORIGIN", "SWGDRUG"),
                    description="SWGDRUG Drug/Organic IR Library",
                    file_path=f"{zips[0].name}::{member}",
                )
            )
    return records


def load_flopp_dataset(flopp_dir: Path) -> list[OpenSpectrumRecord]:
    """Load unique polymer spectra from FLOPP & FLOPP-e ``.csv`` folders inside the zip."""
    import zipfile

    zips = sorted(flopp_dir.glob("*.zip"))
    if not zips:
        return []

    records: list[OpenSpectrumRecord] = []
    with zipfile.ZipFile(zips[0]) as zf:
        for member in sorted(zf.namelist()):
            # Load ONLY .csv folders (ignore .jdx/.spa exports of the exact same scans)
            if not member.lower().endswith(".csv"):
                continue
            raw_text = zf.read(member).decode("utf-8", errors="replace")
            xs: list[float] = []
            ys: list[float] = []
            for line in raw_text.splitlines():
                parts = [p.strip() for p in re.split(r"[,\t;]+", line.strip()) if p.strip()]
                if len(parts) >= 2:
                    try:
                        xs.append(float(parts[0]))
                        ys.append(float(parts[1]))
                    except ValueError:
                        continue
            if len(xs) < 20:
                continue

            wn = np.asarray(xs, dtype=np.float64)
            vals = np.asarray(ys, dtype=np.float64)
            if wn[0] > wn[-1]:
                order = np.argsort(wn)
                wn = wn[order]
                vals = vals[order]

            # Trim leading/trailing MCT detector zero-padded dead-zone pixels (e.g. 399-675 cm^-1)
            active_idx = np.flatnonzero(vals > 0.1)
            if len(active_idx) < 100:
                continue
            wn = wn[int(active_idx[0]) : int(active_idx[-1]) + 1]
            vals = vals[int(active_idx[0]) : int(active_idx[-1]) + 1]

            stem = Path(member).stem
            mat_head = re.split(r"[._]", stem)[0].strip()
            mat_family = re.sub(r"\s+\d+$", "", mat_head).strip() or stem
            sub_desc = ""
            parts_dot = stem.split(".", 1)
            if len(parts_dot) == 2 and parts_dot[1].strip():
                sub_desc = re.sub(r"\s+", " ", parts_dot[1].strip())
            display_label = f"{mat_family} ({sub_desc})" if sub_desc else mat_family
            sub_lib = "FLOPP-e" if "FLOPP-e" in member else "FLOPP"
            slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")[:48]

            records.append(
                OpenSpectrumRecord(
                    record_id=f"flopp__{sub_lib.lower()}__{slug}",
                    sample_id=f"{sub_lib}_{slug}",
                    label=display_label,
                    technique="ATR-FTIR / uFTIR",
                    instrument="Thermo Nicolet iN10",
                    source="FLOPP",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit="% Transmittance",
                    chemical_info=mat_family,
                    supplier_or_locality=sub_lib,
                    description=f"FLOPP_FAMILY={mat_family}|FLOPP polymer particle spectrum ({stem})",
                    file_path=f"{zips[0].name}::{member}",
                )
            )
    return records


def load_openspecy_dataset(openspecy_dir: Path) -> list[OpenSpectrumRecord]:
    """Load Open Specy / Primpke FTIR spectra (``spread_os.csv`` + ``Metadata_raw.csv``).

    v6 smart recovery: includes ``ATR``, ``Transmission``, and valid non-saturated
    ``Reflectance`` FTIR scans across primary & first-replicate iterations (``<= 1``),
    relying on downstream harmonization cosine deduplication (``> 0.995``) to keep
    genuinely distinct commercial polymer, rubber, coating, and natural-fiber variants.
    """
    spread_path = openspecy_dir / "spread_os.csv"
    meta_path = openspecy_dir / "Metadata_raw.csv"
    if not spread_path.exists() or not meta_path.exists():
        return []

    meta = pd.read_csv(meta_path, encoding="latin1", low_memory=False)
    if "SpectrumType" in meta.columns:
        meta = meta[meta["SpectrumType"].astype(str).str.upper() == "FTIR"]
    if "SpectralCollectionMode" in meta.columns:
        meta = meta[meta["SpectralCollectionMode"].isin(["ATR", "Transmission", "Reflectance"])]
    if "Itteration" in meta.columns:
        meta = meta[meta["Itteration"].isin([0, 1])]

    meta = meta[meta["SpectrumIdentity"].notna()].copy()
    bad_names = {
        "nan",
        "blank",
        "empty",
        "none",
        "unknown",
        "umweltprobe",
        "other plastic",
        "no match",
        "mixture",
    }
    meta = meta[~meta["SpectrumIdentity"].astype(str).str.strip().str.lower().isin(bad_names)]
    meta = meta.drop_duplicates(subset=["SpectrumID"])

    available_cols = set(pd.read_csv(spread_path, nrows=0).columns.tolist())
    wanted_ids = [sid for sid in meta["SpectrumID"].astype(str) if sid in available_cols]
    if not wanted_ids:
        return []

    df_sp = pd.read_csv(spread_path, usecols=["Wavelength", *wanted_ids], low_memory=False)
    wn = df_sp["Wavelength"].to_numpy(dtype=np.float64)
    order = np.argsort(wn)
    wn = wn[order]

    meta_by_id = meta.set_index("SpectrumID")
    records: list[OpenSpectrumRecord] = []

    for sid in wanted_ids:
        vals = df_sp[sid].to_numpy(dtype=np.float64)[order]
        if np.isnan(vals).any() or np.isinf(vals).any() or float(np.ptp(vals)) < 1e-4:
            continue
        row = meta_by_id.loc[sid]
        mode = str(row.get("SpectralCollectionMode", "FTIR")).strip()
        # Exclude clipped/saturated pseudo-absorbance reflectance scans (capped at 6.0)
        if mode == "Reflectance" and float(np.max(vals)) >= 5.98:
            continue
        identity = str(row["SpectrumIdentity"]).strip()
        nat_syn = "" if pd.isna(row.get("Natural /Synthetic")) else str(row.get("Natural /Synthetic")).strip()
        plastic_other = "" if pd.isna(row.get("Plastic/other")) else str(row.get("Plastic/other")).strip()
        brand = "" if pd.isna(row.get("Brand")) else str(row.get("Brand")).strip()
        src_note = "" if pd.isna(row.get("Source")) else str(row.get("Source")).strip()

        records.append(
            OpenSpectrumRecord(
                record_id=f"openspecy__{sid}",
                sample_id=str(sid),
                label=identity,
                technique=f"FTIR ({mode})",
                instrument="Bruker Tensor/Vertex (HIDA / Primpke)",
                source="OPEN_SPECY",
                wavenumbers=wn,
                intensities=vals,
                y_unit="Absorbance",
                chemical_info=" | ".join(p for p in (nat_syn, plastic_other, brand) if p) or identity,
                supplier_or_locality=src_note or "Open Specy",
                description=f"{nat_syn} | {plastic_other}".strip(" |"),
                file_path=str(spread_path),
            )
        )

    return records


def load_fastex_kcl_dataset(fastex_dir: Path) -> list[OpenSpectrumRecord]:
    """Load FasTEX-KCL textile/fiber ATR-FTIR exported CSV spectra."""
    if not fastex_dir.exists():
        return []
    csv_files = sorted(fastex_dir.rglob("*.csv"))
    if not csv_files:
        return []

    records: list[OpenSpectrumRecord] = []
    for path in csv_files:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        xs: list[float] = []
        ys: list[float] = []
        y_unit_hint = ""
        for line in raw_text.splitlines():
            s = line.strip()
            if not s:
                continue
            low = s.lower()
            if "transmittance" in low or "%t" in low:
                y_unit_hint = "% Transmittance"
                continue
            if "absorbance" in low:
                y_unit_hint = "Absorbance"
                continue
            parts = [p.strip() for p in re.split(r"[,\t;]+", s) if p.strip()]
            if len(parts) >= 2:
                try:
                    x_val = float(parts[0])
                    y_val = float(parts[1])
                    if np.isfinite(x_val) and np.isfinite(y_val):
                        xs.append(x_val)
                        ys.append(y_val)
                except ValueError:
                    continue
        if len(xs) < 100:
            continue

        wn = np.asarray(xs, dtype=np.float64)
        vals = np.asarray(ys, dtype=np.float64)
        if wn[0] > wn[-1]:
            order = np.argsort(wn)
            wn = wn[order]
            vals = vals[order]

        if not y_unit_hint:
            y_unit_hint = "% Transmittance" if float(np.percentile(vals, 90)) > 5.0 else "Absorbance"

        stem = path.stem
        # Derive clean fiber type name from FasTEX filenames (e.g. "Cotton_1_raw" / "Polyester 2")
        fiber_tok = re.split(r"[_\-\s]+", stem.strip())[0].strip()
        fiber_tok = re.sub(r"\d+$", "", fiber_tok).strip()
        clean_label = stem.replace("_", " ").strip()
        family_name = fiber_tok.title() if len(fiber_tok) >= 3 else clean_label
        slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")[:56]

        records.append(
            OpenSpectrumRecord(
                record_id=f"fastex_kcl__{slug}",
                sample_id=f"FASTEX_{slug}",
                label=clean_label,
                technique="ATR-FTIR",
                instrument="FasTEX-KCL Textile Library",
                source="FASTEX_KCL",
                wavenumbers=wn,
                intensities=vals,
                y_unit=y_unit_hint,
                chemical_info=family_name,
                supplier_or_locality="FasTEX-KCL (GitHub)",
                description=f"FASTEX_FAMILY={family_name}|Textile fiber ATR-FTIR ({stem})",
                file_path=str(path),
            )
        )
    return records


def load_latvian_herbal_dataset(herbal_dir: Path) -> list[OpenSpectrumRecord]:
    """Load manually placed CSV spectra from Latvian Herbal Medicines (Zenodo 16892975)."""
    if not herbal_dir.exists():
        return []
    csv_files = sorted(herbal_dir.rglob("*.csv"))
    if not csv_files:
        return []

    records: list[OpenSpectrumRecord] = []
    for path in csv_files:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        xs: list[float] = []
        ys: list[float] = []
        for line in raw_text.splitlines():
            parts = [p.strip() for p in re.split(r"[,\t;]+", line.strip()) if p.strip()]
            if len(parts) >= 2:
                try:
                    xs.append(float(parts[0]))
                    ys.append(float(parts[1]))
                except ValueError:
                    continue
        if len(xs) < 20:
            continue
        wn = np.asarray(xs, dtype=np.float64)
        vals = np.asarray(ys, dtype=np.float64)
        if wn[0] > wn[-1]:
            order = np.argsort(wn)
            wn = wn[order]
            vals = vals[order]

        stem = path.stem
        label = re.sub(r"[_-]?\d+$", "", stem).strip() or stem
        records.append(
            OpenSpectrumRecord(
                record_id=f"latvian_herbal__{stem}",
                sample_id=stem,
                label=label,
                technique="ATR-FTIR",
                instrument="ATR-FTIR",
                source="LATVIAN_HERBAL",
                wavenumbers=wn,
                intensities=vals,
                y_unit="% Transmittance" if float(np.max(vals)) > 5.0 else "Absorbance",
                chemical_info="Natural_Herbal",
                supplier_or_locality="Latvian Herbal (Zenodo 16892975)",
                description="Herbal medicine ATR-FTIR spectrum",
                file_path=str(path),
            )
        )
    return records


def load_mnhn_dataset(mnhn_dir: Path) -> list[OpenSpectrumRecord]:
    """Load MNHN Paris ATR-FTIR ``MIN``, ``GEOL``, and ``ORG`` ``.dx`` spectra."""
    dx_root = mnhn_dir / "dx"
    xlsx_path = mnhn_dir / "Sample_informations.xlsx"
    if not dx_root.exists():
        return []

    meta_by_id: dict[str, dict[str, str]] = {}
    if xlsx_path.exists():
        df_meta = pd.read_excel(xlsx_path, sheet_name="Samples")
        for _, row in df_meta.iterrows():
            sid = str(row.get("ID Sample", "")).strip()
            if sid:
                meta_by_id[sid] = {
                    "db_cat": str(row.get("Spectral Database Category", "")).strip(),
                    "category": str(row.get("Category", "")).strip(),
                    "sample_name": str(row.get("Sample Name", "")).strip(),
                    "nature": str(row.get("Nature/Composition", "")).strip(),
                    "comment": str(row.get("Comment on composition", "")).strip(),
                    "mineral_classe": str(row.get("Mineral Classe", "")).strip(),
                    "mineral_subclass": str(row.get("Mineral Subclass", "")).strip(),
                }

    records: list[OpenSpectrumRecord] = []
    for folder_cat in ("MIN", "GEOL", "ORG"):
        sub_dir = dx_root / folder_cat
        if not sub_dir.exists():
            continue
        for dx_path in sorted(sub_dir.glob("*.dx")):
            raw_text = dx_path.read_text(encoding="utf-8", errors="replace")
            try:
                header, wn, vals = _parse_jcamp_affn_text(raw_text, dx_path.name)
            except Exception:
                continue

            sample_id = header.get("SAMPLE IDENTIFIER", "").strip()
            if not sample_id:
                m_id = re.search(r"MNHN_(\d+)", dx_path.stem)
                sample_id = m_id.group(1) if m_id else dx_path.stem
            meta = meta_by_id.get(sample_id, {})

            nature = meta.get("nature") or header.get("NAMES") or dx_path.stem.split("_MNHN_")[0]
            min_classe = meta.get("mineral_classe", "-")
            min_subclass = meta.get("mineral_subclass", "-")
            molform = header.get("MOLFORM", "")
            db_cat = meta.get("db_cat") or folder_cat

            y_unit_hdr = header.get("YUNITS", "").upper()
            if "TRANSMIT" in y_unit_hdr or (y_unit_hdr in ("", "Y UNITS") and float(np.percentile(vals, 95)) > 10.0):
                y_unit = "% Transmittance"
            else:
                y_unit = "Absorbance"

            records.append(
                OpenSpectrumRecord(
                    record_id=f"mnhn__{folder_cat.lower()}__{sample_id}__{dx_path.stem[:32]}",
                    sample_id=f"MNHN_{sample_id}",
                    label=str(nature).strip(),
                    technique="ATR-FTIR",
                    instrument="Bruker Vertex / Tensor (MNHN Paris)",
                    source="MNHN",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit=y_unit,
                    chemical_info=" | ".join(
                        p for p in (molform, min_subclass if min_subclass != "-" else "", meta.get("comment", "")) if p and p != "-"
                    ) or str(nature),
                    supplier_or_locality=db_cat,
                    description=f"MNHN_CAT={folder_cat}|CLASSE={min_classe}|SUBCLASS={min_subclass}|MOLFORM={molform}",
                    file_path=str(dx_path),
                )
            )
    return records


def load_ftir_plastics_dataset(
    plastics_dir: Path,
    max_per_polymer: int = 40,
) -> list[OpenSpectrumRecord]:
    """Load sampled industrial polymer ATR-FTIR spectra (JASCO CSV) from Zenodo 10736650."""
    if not plastics_dir.exists():
        return []

    records: list[OpenSpectrumRecord] = []
    for pol in ("HDPE", "LDPE", "PET", "PP", "PS", "PVC"):
        pol_dir = plastics_dir / pol
        if not pol_dir.exists():
            continue
        csvs = sorted(pol_dir.glob("*.csv"))
        if len(csvs) > max_per_polymer:
            pick_idx = np.linspace(0, len(csvs) - 1, max_per_polymer, dtype=int)
            csvs = [csvs[i] for i in pick_idx.tolist()]

        for path in csvs:
            text = path.read_text(encoding="utf-8", errors="replace")
            xs: list[float] = []
            ys: list[float] = []
            y_unit = "% Transmittance"
            title = pol
            for line in text.splitlines():
                s = line.strip()
                if not s:
                    continue
                if s.upper().startswith("YUNITS"):
                    if "ABSORB" in s.upper():
                        y_unit = "Absorbance"
                    continue
                if s.upper().startswith("TITLE"):
                    parts_t = s.split(":,", 1)
                    if len(parts_t) == 2 and parts_t[1].strip():
                        title = f"{pol} ({parts_t[1].strip()})"
                    continue
                parts = s.split(",")
                if len(parts) == 2:
                    try:
                        xs.append(float(parts[0]))
                        ys.append(float(parts[1]))
                    except ValueError:
                        continue
            if len(xs) < 100:
                continue

            wn = np.asarray(xs, dtype=np.float64)
            vals = np.asarray(ys, dtype=np.float64)
            if wn[0] > wn[-1]:
                order = np.argsort(wn)
                wn = wn[order]
                vals = vals[order]

            records.append(
                OpenSpectrumRecord(
                    record_id=f"ftir_plastics__{pol.lower()}__{path.stem}",
                    sample_id=f"PLASTIC_{path.stem}",
                    label=pol,
                    technique="ATR-FTIR (Diamond ATR PRO 4x)",
                    instrument="JASCO FT/IR ATR-4X Type A",
                    source="FTIR_PLASTICS",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit=y_unit,
                    chemical_info=title,
                    supplier_or_locality="FTIR-Plastics (Zenodo 10736650)",
                    description=f"Industrial plastic polymer: {pol}",
                    file_path=str(path),
                )
            )
    return records


def load_qib_dataset(qib_dir: Path) -> list[OpenSpectrumRecord]:
    """Load QIBChemometrics CC0-1.0 ATR-FTIR food/oil/wine CSVs into raw records."""
    if not qib_dir.exists():
        return []

    records: list[OpenSpectrumRecord] = []

    # 1. FTIR Food Library (paired X/Y columns)
    food_csv = qib_dir / "FTIR_Library_Spectra.csv"
    if food_csv.exists():
        df_food = pd.read_csv(food_csv, low_memory=False)
        for i in range(0, len(df_food.columns) - 1, 2):
            col_name = str(df_food.columns[i + 1]).strip()
            clean_name = re.sub(r"\.\d+$", "", col_name).strip()
            if clean_name.lower().startswith("water"):
                continue
            sx = pd.to_numeric(df_food.iloc[:, i], errors="coerce")
            sy = pd.to_numeric(df_food.iloc[:, i + 1], errors="coerce")
            mask = sx.notna() & sy.notna()
            if int(mask.sum()) < 50:
                continue
            wn = sx[mask].to_numpy(dtype=np.float64)
            vals = sy[mask].to_numpy(dtype=np.float64)
            if wn[0] > wn[-1]:
                order = np.argsort(wn)
                wn = wn[order]
                vals = vals[order]
            slug = re.sub(r"[^A-Za-z0-9]+", "_", col_name).strip("_")[:48]
            records.append(
                OpenSpectrumRecord(
                    record_id=f"qib_food__{i // 2:02d}__{slug}",
                    sample_id=f"QIB_FOOD_{i // 2:02d}",
                    label=clean_name,
                    technique="ATR-FTIR (Diamond)",
                    instrument="QIBChemometrics FTIR Library",
                    source="QIB_FOOD",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit="Absorbance" if float(np.max(vals)) <= 5.0 else "DRIFT %R",
                    chemical_info=clean_name,
                    supplier_or_locality="QIBChemometrics (CC0-1.0)",
                    description=f"Food / edible oil ATR-FTIR spectrum ({clean_name})",
                    file_path=str(food_csv),
                )
            )

    # 2. Olive Oils CSV (checked via coverage gate in harmonize)
    olive_csv = qib_dir / "FTIR_Spectra_olive_oils.csv"
    if olive_csv.exists():
        df_ol = pd.read_csv(olive_csv, header=2, low_memory=False)
        wn_ol = pd.to_numeric(df_ol.iloc[:, 0], errors="coerce")
        valid = wn_ol.notna()
        wn_arr = wn_ol[valid].to_numpy(dtype=np.float64)
        for c_idx in range(1, min(len(df_ol.columns), 25)):
            vals = pd.to_numeric(df_ol.iloc[:, c_idx][valid], errors="coerce").to_numpy(dtype=np.float64)
            if len(wn_arr) < 50 or np.isnan(vals).any():
                continue
            origin = re.sub(r"\.\d+$", "", str(df_ol.columns[c_idx])).strip()
            records.append(
                OpenSpectrumRecord(
                    record_id=f"qib_olive__{c_idx:03d}",
                    sample_id=f"QIB_OLIVE_{c_idx:03d}",
                    label=f"Olive Oil ({origin})",
                    technique="ATR-FTIR",
                    instrument="QIBChemometrics",
                    source="QIB_FOOD",
                    wavenumbers=wn_arr,
                    intensities=vals,
                    y_unit="Absorbance",
                    chemical_info=origin,
                    supplier_or_locality="QIBChemometrics Olive Oils",
                    description="Olive oil fingerprint ATR-FTIR",
                    file_path=str(olive_csv),
                )
            )

    # 3. Wine CSV (checked via coverage gate in harmonize)
    wine_csv = qib_dir / "Wine_FTIR_Triplicate_Spectra.csv"
    if wine_csv.exists():
        df_w = pd.read_csv(wine_csv, low_memory=False)
        wn_w = pd.to_numeric(df_w.iloc[:, 0], errors="coerce")
        valid = wn_w.notna()
        wn_arr = wn_w[valid].to_numpy(dtype=np.float64)
        for c_idx in range(1, min(len(df_w.columns), 25)):
            vals = pd.to_numeric(df_w.iloc[:, c_idx][valid], errors="coerce").to_numpy(dtype=np.float64)
            if len(wn_arr) < 50 or np.isnan(vals).any():
                continue
            cname = str(df_w.columns[c_idx]).strip()
            records.append(
                OpenSpectrumRecord(
                    record_id=f"qib_wine__{c_idx:03d}",
                    sample_id=f"QIB_WINE_{c_idx:03d}",
                    label=cname,
                    technique="ATR-FTIR",
                    instrument="QIBChemometrics",
                    source="QIB_FOOD",
                    wavenumbers=wn_arr,
                    intensities=vals,
                    y_unit="Absorbance",
                    chemical_info=cname,
                    supplier_or_locality="QIBChemometrics Wine FTIR",
                    description="Wine fingerprint ATR-FTIR",
                    file_path=str(wine_csv),
                )
            )

    return records


def load_nist_ir_dataset(nist_dir: Path) -> list[OpenSpectrumRecord]:
    """Load verified condensed-phase NIST Chemistry WebBook JCAMP-DX spectra."""
    import json

    manifest_path = nist_dir / "nist_manifest.json"
    if not nist_dir.exists() or not manifest_path.exists():
        return []

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records: list[OpenSpectrumRecord] = []
    seen_cas: set[str] = set()

    for entry in manifest.values():
        if entry.get("status") != "ok":
            continue
        cas_id = str(entry.get("cas_id", "")).strip()
        fname = str(entry.get("file", "")).strip()
        if not cas_id or not fname or cas_id in seen_cas:
            continue
        jdx_path = nist_dir / fname
        if not jdx_path.exists():
            continue

        raw_text = jdx_path.read_text(encoding="utf-8", errors="replace")
        try:
            header, wn, vals = _parse_jcamp_affn_text(raw_text, fname)
        except Exception:
            continue

        state_str = header.get("STATE", entry.get("state", ""))
        if any(bad in state_str.lower() for bad in ("gas", "vapor", "vapour")):
            continue

        y_hdr = header.get("YUNITS", "").upper()
        if "TRANSMIT" in y_hdr or "TRANSMISS" in y_hdr:
            # NIST often stores transmittance as 0..1 fraction rather than 0..100 %
            if float(np.max(vals)) <= 1.5:
                vals = vals * 100.0
            y_unit = "% Transmittance"
        elif "ABSORB" in y_hdr or "ABSORPT" in y_hdr:
            y_unit = "Absorbance"
        else:
            # Heuristic fallback: baseline near 0.7..1.0 and peaks going down -> fractional transmittance
            if float(np.median(vals)) > 0.3 and float(np.max(vals)) <= 1.2:
                vals = vals * 100.0
                y_unit = "% Transmittance"
            else:
                y_unit = "Absorbance"

        seen_cas.add(cas_id)
        title = str(entry.get("title") or header.get("TITLE") or entry.get("name") or cas_id).strip()
        molform = header.get("MOLFORM", "").strip()
        family_tag = str(entry.get("family", "")).strip()
        records.append(
            OpenSpectrumRecord(
                record_id=f"nist_ir__{cas_id}",
                sample_id=cas_id,
                label=title,
                technique=f"Condensed-Phase IR ({state_str[:42]})",
                instrument=header.get("SPECTROMETER/DATA SYSTEM", "NIST WebBook FTIR/IR"),
                source="NIST_IR",
                wavenumbers=wn,
                intensities=vals,
                y_unit=y_unit,
                chemical_info=molform or state_str,
                supplier_or_locality=header.get("ORIGIN", "NIST Chemistry WebBook"),
                description=f"STATE={state_str}|NIST_FAMILY={family_tag}",
                file_path=str(jdx_path),
            )
        )

    return records


def records_to_common_long_df(records: list[OpenSpectrumRecord]) -> pd.DataFrame:
    """Convert loaded ``OpenSpectrumRecord`` objects into the common long DataFrame schema."""
    frames: list[pd.DataFrame] = []
    for rec in records:
        n = len(rec.wavenumbers)
        frames.append(
            pd.DataFrame(
                {
                    "id": [rec.record_id] * n,
                    "sample_id": [rec.sample_id] * n,
                    "label": [rec.label] * n,
                    "technique": [rec.technique] * n,
                    "instrument": [rec.instrument] * n,
                    "source": [rec.source] * n,
                    "wavenumber": rec.wavenumbers.astype(np.float64),
                    "intensity": rec.intensities.astype(np.float64),
                }
            )
        )
    if not frames:
        return pd.DataFrame(columns=COMMON_LONG_COLUMNS)
    return pd.concat(frames, ignore_index=True)
