"""Pure-Python binary readers for Thermo Nicolet OMNIC (.spa) and Bruker OPUS (.0/.1/.2/.opus).

Implemented strictly with Python's built-in ``struct`` module and ``numpy`` so Render
Docker builds stay fast and RAM overhead remains zero.
"""

from __future__ import annotations

import re
import struct
from typing import Any

import numpy as np


SPA_MAGIC = b"Spectral Data File"
OPUS_MAGIC = b"\x0a\x0a\xfe\xfe"


class BinarySpectrumError(ValueError):
    """Raised when a .spa or Bruker OPUS binary file is corrupt, empty, or unsupported."""


def _sort_ascending(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if len(x) > 1 and (x[0] > x[-1] or not np.all(np.diff(x) >= 0)):
        order = np.argsort(x, kind="mergesort")
        return x[order], y[order]
    return x, y


def parse_nicolet_spa(file_bytes: bytes, filename: str = "sample.spa") -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    """Parse a Thermo / Nicolet OMNIC ``.spa`` binary file into ``(x, y, metadata)``.

    Reads directory entry count at offset ``0x126`` and 16-byte directory entries starting
    at ``0x130`` (`key=2` spectral header, `key=3` float32 intensity array, optional
    `key=27` acquisition history text).
    """
    n_bytes = len(file_bytes)
    if n_bytes < 320 or not file_bytes.startswith(SPA_MAGIC):
        raise BinarySpectrumError(
            f"Geçersiz veya bozuk Thermo OMNIC (.spa) ikili cihaz formatı ({filename})."
        )

    title_raw = file_bytes[30:286].split(b"\x00", 1)[0]
    title = title_raw.decode("latin1", errors="replace").strip()

    n_entries = struct.unpack_from("<H", file_bytes, 0x126)[0]
    dir_start = 0x130
    if n_entries == 0 or n_entries > 256 or dir_start + n_entries * 16 > n_bytes:
        raise BinarySpectrumError(
            f"Geçersiz veya bozuk Thermo OMNIC (.spa) dizin yapısı ({filename})."
        )

    entries: dict[int, list[tuple[int, int]]] = {}
    for i in range(n_entries):
        rec_off = dir_start + i * 16
        key, pos, length = struct.unpack_from("<HII", file_bytes, rec_off)
        if key == 0 and pos == 0 and length == 0:
            break
        if pos >= n_bytes or length == 0 or pos + length > n_bytes:
            raise BinarySpectrumError(
                f"Thermo OMNIC (.spa) blok sınırları dosya boyutunu aşıyor ({filename})."
            )
        entries.setdefault(key, []).append((pos, length))

    if 2 not in entries or 3 not in entries:
        raise BinarySpectrumError(
            f"Thermo OMNIC (.spa) içinde spektrum başlık (key=2) veya veri bloğu (key=3) eksik ({filename})."
        )

    hdr_pos, hdr_len = entries[2][0]
    dat_pos, dat_len = entries[3][0]
    if hdr_len < 24:
        raise BinarySpectrumError(
            f"Thermo OMNIC (.spa) spektrum başlığı (key=2) çok kısa ({filename})."
        )

    data_type_code, n_points, x_unit_code, y_unit_code = struct.unpack_from("<4I", file_bytes, hdr_pos)
    first_x, last_x = struct.unpack_from("<2f", file_bytes, hdr_pos + 16)

    if n_points < 20 or n_points > 500_000 or n_points * 4 > dat_len:
        raise BinarySpectrumError(
            f"Thermo OMNIC (.spa) nokta sayısı ile veri bloğu uyuşmuyor ({filename})."
        )
    if not (np.isfinite(first_x) and np.isfinite(last_x)) or abs(first_x - last_x) < 1e-6:
        raise BinarySpectrumError(
            f"Thermo OMNIC (.spa) eksen sınırları geçersiz ({filename})."
        )

    y_arr = np.frombuffer(file_bytes[dat_pos : dat_pos + n_points * 4], dtype="<f4").astype(np.float64)
    if len(y_arr) != n_points or not np.all(np.isfinite(y_arr)):
        raise BinarySpectrumError(
            f"Thermo OMNIC (.spa) şiddet verisi okunamadı veya NaN/Inf içeriyor ({filename})."
        )

    x_arr = np.linspace(float(first_x), float(last_x), n_points, dtype=np.float64)

    # Extract Final format / metadata from key=27 history block when present
    metadata: dict[str, str] = {"ORIGIN": "Thermo OMNIC (.spa)"}
    if title:
        metadata["TITLE"] = title

    if 27 in entries:
        h27_pos, h27_len = entries[27][0]
        hist_txt = (
            file_bytes[h27_pos : h27_pos + min(h27_len, 16384)]
            .replace(b"\x00", b"\n")
            .decode("latin1", errors="replace")
        )
        fmt_match = re.search(r"Final\s+format:\s*([^\r\n]+)", hist_txt, re.I)
        if fmt_match:
            fmt_str = fmt_match.group(1).strip()
            if "trans" in fmt_str.lower() or "%t" in fmt_str.lower():
                metadata["YUNITS"] = "% Transmittance"
            elif "absorb" in fmt_str.lower():
                metadata["YUNITS"] = "Absorbance"
            elif "kubelka" in fmt_str.lower() or "k-m" in fmt_str.lower():
                metadata["YUNITS"] = "Kubelka-Munk"

    if "YUNITS" not in metadata:
        # Known OMNIC key=2 y_unit_code values: 16/17 -> %Transmittance, 1 -> Absorbance
        if y_unit_code in {16, 17}:
            metadata["YUNITS"] = "% Transmittance"
        elif y_unit_code in {1, 18} or data_type_code == 1:
            metadata["YUNITS"] = "Absorbance"

    if x_unit_code in {3, 4}:
        metadata["XUNITS"] = "NANOMETERS"
    else:
        metadata["XUNITS"] = "WAVENUMBERS"

    x_sorted, y_sorted = _sort_ascending(x_arr, y_arr)
    return x_sorted, y_sorted, metadata


def _parse_opus_param_block(chunk: bytes) -> dict[str, Any]:
    """Decode Bruker OPUS 3-letter ASCII parameter entries until ``END`` sentinel."""
    params: dict[str, Any] = {}
    cursor = 0
    n_len = len(chunk)
    while cursor + 8 <= n_len:
        raw_name = chunk[cursor : cursor + 3]
        try:
            name = raw_name.decode("ascii")
        except UnicodeDecodeError:
            break
        if name == "END":
            break
        if not name.strip("\x00 "):
            break

        type_idx, size_u16 = struct.unpack_from("<HH", chunk, cursor + 4)
        byte_len = 2 * size_u16
        val_start = cursor + 8
        val_end = val_start + byte_len
        if byte_len == 0 or val_end > n_len:
            break
        val_bytes = chunk[val_start:val_end]

        if type_idx == 0 and len(val_bytes) >= 4:
            params[name] = struct.unpack_from("<i", val_bytes, 0)[0]
        elif type_idx == 1 and len(val_bytes) >= 8:
            params[name] = struct.unpack_from("<d", val_bytes, 0)[0]
        elif type_idx in {2, 3, 4}:
            params[name] = val_bytes.split(b"\x00", 1)[0].decode("latin1", errors="replace").strip()

        cursor = val_end
    return params


def parse_bruker_opus(
    file_bytes: bytes, filename: str = "sample.0"
) -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    """Parse a Bruker OPUS binary file (``.0``, ``.1``, ``.2``, ``.opus``) into ``(x, y, metadata)``."""
    n_bytes = len(file_bytes)
    if n_bytes < 48 or not file_bytes.startswith(OPUS_MAGIC):
        raise BinarySpectrumError(
            f"Geçersiz veya bozuk Bruker OPUS (.0/.opus) ikili cihaz formatı ({filename})."
        )

    first_dir_ptr = struct.unpack_from("<I", file_bytes, 12)[0]
    n_blocks_hdr = struct.unpack_from("<I", file_bytes, 20)[0]

    cursor = first_dir_ptr if 24 <= first_dir_ptr < n_bytes - 12 else 24
    hdr_limit = min(n_bytes, cursor + 12 * max(min(n_blocks_hdr or 64, 256), 1), 4096)

    blocks: list[tuple[int, int, int, int, int]] = []
    while cursor + 12 <= hdr_limit:
        data_type = file_bytes[cursor]
        channel_type = file_bytes[cursor + 1]
        text_type = file_bytes[cursor + 2]
        chunk_size, offset = struct.unpack_from("<II", file_bytes, cursor + 4)
        if offset == 0 or chunk_size == 0:
            break
        byte_len = 4 * chunk_size
        if offset + byte_len > n_bytes:
            raise BinarySpectrumError(
                f"Bruker OPUS blok boyutları bozuk veya dosya kesik ({filename})."
            )
        blocks.append((data_type, channel_type, text_type, chunk_size, offset))
        cursor += 12

    if not blocks:
        raise BinarySpectrumError(
            f"Bruker OPUS içinde geçerli veri bloğu bulunamadı ({filename})."
        )

    # Index series blocks and their corresponding parameter blocks
    series_blocks: dict[tuple[int, int], tuple[int, int]] = {}
    param_blocks: dict[tuple[int, int], dict[str, Any]] = {}
    extra_meta: dict[str, Any] = {}

    for dtype, ctype, _ttype, csize, off in blocks:
        chunk = file_bytes[off : off + 4 * csize]
        if dtype in {7, 11, 15}:
            series_blocks.setdefault((dtype, ctype), (csize, off))
        elif dtype in {23, 27, 31}:
            param_blocks[(dtype, ctype)] = _parse_opus_param_block(chunk)
        elif dtype in {32, 48, 160}:
            extra_meta.update(_parse_opus_param_block(chunk))

    # Candidate selection priority: processed AB/TR (dtype=15) -> ScSm (7,4) -> ScRf (11,4)
    chosen_key: tuple[int, int] | None = None
    paired_param_key: tuple[int, int] | None = None

    ab_keys = sorted(k for k in series_blocks if k[0] == 15)
    if ab_keys:
        chosen_key = ab_keys[0]
        # Bruker stores AB Data Parameter under dtype=31 (same channel or channel 0/4)
        for pk in ((31, chosen_key[1]), (31, 4), (31, 0)):
            if pk in param_blocks:
                paired_param_key = pk
                break
        if paired_param_key is None:
            for k in param_blocks:
                if k[0] == 31:
                    paired_param_key = k
                    break
    elif (7, 4) in series_blocks:
        chosen_key = (7, 4)
        paired_param_key = (23, 4) if (23, 4) in param_blocks else None
    elif (11, 4) in series_blocks:
        chosen_key = (11, 4)
        paired_param_key = (27, 4) if (27, 4) in param_blocks else None
    elif series_blocks:
        chosen_key = next(iter(series_blocks))

    if chosen_key is None:
        raise BinarySpectrumError(
            f"Bruker OPUS dosyasında okunabilir spektrum serisi (AB/ScSm) bulunamadı ({filename})."
        )

    csize, off = series_blocks[chosen_key]
    params = param_blocks.get(paired_param_key, {}) if paired_param_key else {}
    npt = int(params.get("NPT", csize))
    fxv = params.get("FXV")
    lxv = params.get("LXV")

    if fxv is None or lxv is None or npt < 20 or npt > csize:
        raise BinarySpectrumError(
            f"Bruker OPUS eksen parametreleri (NPT/FXV/LXV) eksik veya uyumsuz ({filename})."
        )

    y_arr = np.frombuffer(file_bytes[off : off + npt * 4], dtype="<f4").astype(np.float64)
    if len(y_arr) != npt or not np.all(np.isfinite(y_arr)):
        raise BinarySpectrumError(
            f"Bruker OPUS spektrum verisi geçersiz veya NaN içeriyor ({filename})."
        )

    x_arr = np.linspace(float(fxv), float(lxv), npt, dtype=np.float64)

    metadata: dict[str, str] = {"ORIGIN": "Bruker OPUS"}
    if "INS" in extra_meta:
        metadata["INSTRUMENT"] = str(extra_meta["INS"])
    if "SNM" in extra_meta:
        metadata["TITLE"] = str(extra_meta["SNM"])
    dxu = str(params.get("DXU", "")).upper()
    if dxu in {"NM", "NANOMETER", "NANOMETERS"}:
        metadata["XUNITS"] = "NANOMETERS"
    else:
        metadata["XUNITS"] = "WAVENUMBERS"

    dat = str(params.get("DAT", "")).upper()
    if "TR" in dat or "TRANS" in dat:
        metadata["YUNITS"] = "% Transmittance"
    elif "AB" in dat or "ABS" in dat:
        metadata["YUNITS"] = "Absorbance"

    x_sorted, y_sorted = _sort_ascending(x_arr, y_arr)
    return x_sorted, y_sorted, metadata
