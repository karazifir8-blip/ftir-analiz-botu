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
    """Parse in-memory JCAMP-DX AFFN ``(X++(Y..Y))`` text into ascending arrays."""
    header: dict[str, str] = {}
    xy_lines: list[str] = []
    in_xy = False

    for raw_line in text.splitlines():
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
                header[key.strip().upper()] = val.strip()
        elif in_xy:
            xy_lines.append(stripped)

    if not xy_lines:
        raise ValueError(f"No XYDATA parsed from JCAMP text {source_name}")

    y_factor = float(header.get("YFACTOR", "1.0"))
    x_factor = float(header.get("XFACTOR", "1.0"))
    delta_x = float(header.get("DELTAX", "1.0"))

    xs: list[float] = []
    ys: list[float] = []
    for line in xy_lines:
        nums = line.split()
        if len(nums) < 2:
            continue
        x_start = float(nums[0]) * x_factor
        for offset, y_tok in enumerate(nums[1:]):
            xs.append(x_start + offset * delta_x)
            ys.append(float(y_tok) * y_factor)

    wn = np.asarray(xs, dtype=np.float64)
    vals = np.asarray(ys, dtype=np.float64)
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

            stem = Path(member).stem
            mat_head = re.split(r"[._]", stem)[0].strip()
            mat_label = re.sub(r"\s+\d+$", "", mat_head).strip() or stem
            sub_lib = "FLOPP-e" if "FLOPP-e" in member else "FLOPP"
            slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")[:48]

            records.append(
                OpenSpectrumRecord(
                    record_id=f"flopp__{sub_lib.lower()}__{slug}",
                    sample_id=f"{sub_lib}_{slug}",
                    label=mat_label,
                    technique="ATR-FTIR / uFTIR",
                    instrument="Thermo Nicolet iN10",
                    source="FLOPP",
                    wavenumbers=wn,
                    intensities=vals,
                    y_unit="% Transmittance",
                    chemical_info=stem,
                    supplier_or_locality=sub_lib,
                    description=f"FLOPP polymer particle spectrum ({stem})",
                    file_path=f"{zips[0].name}::{member}",
                )
            )
    return records


def load_openspecy_dataset(openspecy_dir: Path) -> list[OpenSpectrumRecord]:
    """Load Open Specy / Primpke FTIR spectra (``spread_os.csv`` + ``Metadata_raw.csv``).

    Explicitly filters ``SpectrumType == 'FTIR'``, primary scan ``Itteration == 0``,
    ``ATR`` or ``Transmission`` collection mode, and non-blank ``SpectrumIdentity``.
    """
    spread_path = openspecy_dir / "spread_os.csv"
    meta_path = openspecy_dir / "Metadata_raw.csv"
    if not spread_path.exists() or not meta_path.exists():
        return []

    meta = pd.read_csv(meta_path, encoding="latin1", low_memory=False)
    if "SpectrumType" in meta.columns:
        meta = meta[meta["SpectrumType"].astype(str).str.upper() == "FTIR"]
    if "SpectralCollectionMode" in meta.columns:
        meta = meta[meta["SpectralCollectionMode"].isin(["ATR", "Transmission"])]
    if "Itteration" in meta.columns:
        meta = meta[meta["Itteration"] == 0]

    meta = meta[meta["SpectrumIdentity"].notna()].copy()
    bad_names = {"nan", "blank", "empty", "none", "unknown", "umweltprobe"}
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
        identity = str(row["SpectrumIdentity"]).strip()
        nat_syn = "" if pd.isna(row.get("Natural /Synthetic")) else str(row.get("Natural /Synthetic")).strip()
        plastic_other = "" if pd.isna(row.get("Plastic/other")) else str(row.get("Plastic/other")).strip()
        mode = str(row.get("SpectralCollectionMode", "FTIR")).strip()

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
                chemical_info=nat_syn or plastic_other or identity,
                supplier_or_locality=str(row.get("Source", "") or "Open Specy"),
                description=f"{nat_syn} | {plastic_other}".strip(" |"),
                file_path=str(spread_path),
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
