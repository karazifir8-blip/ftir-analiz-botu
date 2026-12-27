"""Download open-access ATR-FTIR reference libraries into ``data/raw/open/extra/``.

Targets:
  1. SWGDRUG IR Library (JCAMP_051524.zip + compound list XLSX) -> ``Organic_Pharma``
  2. FLOPP & FLOPP-e (ACS Figshare 17070059) -> ``Polymer_Plastic``
  3. Open Specy / Primpke (Zenodo 7772572, selective HTTP Range extraction of
     ``spread_os.csv`` and metadata files from ``databasedata.zip``)
  4. Latvian Herbal Medicines ATR-FTIR (Zenodo 16892975) -> checks availability;
     when access-restricted, logs manual instructions without crashing.
"""

from __future__ import annotations

import json
import re
import zlib
from pathlib import Path
from typing import Any

import httpx

from src.utils import get_project_root


USER_AGENT = "ftir-ml-fetcher/2.0 (chemometrics-portfolio)"


def _stream_download(client: httpx.Client, url: str, dest: Path) -> Path:
    """Download ``url`` to ``dest`` atomically with streaming."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                fh.write(chunk)
    tmp.replace(dest)
    return dest


def _extract_remote_zip_members(
    client: httpx.Client,
    zip_url: str,
    wanted_suffixes: tuple[str, ...],
    dest_dir: Path,
) -> list[str]:
    """Extract only needed files from a large remote ZIP using HTTP Range requests."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    probe = client.get(zip_url, headers={"Range": "bytes=0-0"})
    if probe.status_code != 206 or "content-range" not in probe.headers:
        raise RuntimeError(f"HTTP Range unsupported for {zip_url} (status={probe.status_code})")

    total_size = int(probe.headers["content-range"].split("/")[-1])
    tail_size = min(1024 * 1024, total_size)
    tail = client.get(
        zip_url, headers={"Range": f"bytes={total_size - tail_size}-{total_size - 1}"}
    ).content
    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError("ZIP End-of-Central-Directory signature not found")

    cd_size = int.from_bytes(tail[eocd_pos + 12 : eocd_pos + 16], "little")
    cd_offset = int.from_bytes(tail[eocd_pos + 16 : eocd_pos + 20], "little")
    cd = client.get(
        zip_url, headers={"Range": f"bytes={cd_offset}-{cd_offset + cd_size - 1}"}
    ).content

    entries: dict[str, tuple[int, int, int, int]] = {}
    pos = 0
    while pos + 46 <= len(cd):
        if cd[pos : pos + 4] != b"PK\x01\x02":
            break
        comp_method = int.from_bytes(cd[pos + 10 : pos + 12], "little")
        comp_sz = int.from_bytes(cd[pos + 20 : pos + 24], "little")
        uncomp_sz = int.from_bytes(cd[pos + 24 : pos + 28], "little")
        fn_len = int.from_bytes(cd[pos + 28 : pos + 30], "little")
        ex_len = int.from_bytes(cd[pos + 30 : pos + 32], "little")
        cm_len = int.from_bytes(cd[pos + 32 : pos + 34], "little")
        loc_off = int.from_bytes(cd[pos + 42 : pos + 46], "little")
        fn = cd[pos + 46 : pos + 46 + fn_len].decode("utf-8", errors="replace")
        entries[fn] = (comp_method, comp_sz, uncomp_sz, loc_off)
        pos += 46 + fn_len + ex_len + cm_len

    extracted: list[str] = []
    for member_name, (comp_method, comp_sz, _uncomp_sz, loc_off) in entries.items():
        if not any(member_name.lower().endswith(sfx.lower()) for sfx in wanted_suffixes):
            continue
        out_name = Path(member_name).name
        out_path = dest_dir / out_name
        if out_path.exists() and out_path.stat().st_size > 0:
            extracted.append(out_name)
            continue

        # Local file header is 30 bytes + variable filename/extra; fetch small header first
        lh = client.get(zip_url, headers={"Range": f"bytes={loc_off}-{loc_off + 29}"}).content
        if lh[:4] != b"PK\x03\x04":
            raise RuntimeError(f"Invalid local header for {member_name}")
        l_fn_len = int.from_bytes(lh[26:28], "little")
        l_ex_len = int.from_bytes(lh[28:30], "little")
        data_start = loc_off + 30 + l_fn_len + l_ex_len
        data_end = data_start + comp_sz - 1

        tmp_path = out_path.with_suffix(out_path.suffix + ".part")
        if comp_method == 0:
            with client.stream(
                "GET", zip_url, headers={"Range": f"bytes={data_start}-{data_end}"}
            ) as resp:
                resp.raise_for_status()
                with tmp_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
        elif comp_method == 8:
            dec = zlib.decompressobj(-zlib.MAX_WBITS)
            with client.stream(
                "GET", zip_url, headers={"Range": f"bytes={data_start}-{data_end}"}
            ) as resp:
                resp.raise_for_status()
                with tmp_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        fh.write(dec.decompress(chunk))
                    fh.write(dec.flush())
        else:
            raise RuntimeError(f"Unsupported ZIP compression method {comp_method} for {member_name}")

        tmp_path.replace(out_path)
        extracted.append(out_name)

    return extracted


def fetch_all_extra_libraries(project_root: Path | None = None) -> dict[str, Any]:
    """Download or check all 4 extra open-access ATR-FTIR libraries cleanly."""
    root = project_root or get_project_root()
    extra_dir = root / "data" / "raw" / "open" / "extra"
    extra_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {"datasets": {}}
    client = httpx.Client(timeout=120.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    try:
        # 1. SWGDRUG IR Library
        swg_dir = extra_dir / "swgdrug"
        swg_dir.mkdir(parents=True, exist_ok=True)
        try:
            html = client.get("https://www.swgdrug.org/ir.htm").text
            jcamp_match = re.search(r'href=["\']([^"\']*JCAMP[^"\']*\.zip)["\']', html, re.I)
            jcamp_rel = jcamp_match.group(1) if jcamp_match else "IR/JCAMP_051524.zip"
            jcamp_url = (
                jcamp_rel
                if jcamp_rel.startswith("http")
                else f"https://www.swgdrug.org/{jcamp_rel.lstrip('/')}"
            )
            jcamp_zip = swg_dir / Path(jcamp_url).name
            if not (jcamp_zip.exists() and jcamp_zip.stat().st_size > 0):
                _stream_download(client, jcamp_url, jcamp_zip)

            xlsx_match = re.search(r'href=["\']([^"\']*Compound[^"\']*\.xlsx)["\']', html, re.I)
            if xlsx_match:
                xlsx_rel = xlsx_match.group(1).replace(" ", "%20")
                xlsx_url = (
                    xlsx_rel
                    if xlsx_rel.startswith("http")
                    else f"https://www.swgdrug.org/{xlsx_rel.lstrip('/')}"
                )
                xlsx_dest = swg_dir / "FTIR_Library_Compound_List_051524.xlsx"
                if not (xlsx_dest.exists() and xlsx_dest.stat().st_size > 0):
                    _stream_download(client, xlsx_url, xlsx_dest)

            report["datasets"]["swgdrug"] = {
                "status": "ok",
                "url": "https://www.swgdrug.org/ir.htm",
                "files": sorted(p.name for p in swg_dir.iterdir() if p.is_file()),
            }
        except Exception as exc:
            report["datasets"]["swgdrug"] = {
                "status": "failed",
                "url": "https://www.swgdrug.org/ir.htm",
                "error": f"{type(exc).__name__}: {exc}",
                "manual_dir": str(swg_dir),
            }

        # 2. FLOPP / FLOPP-e (Figshare 17070059)
        flopp_dir = extra_dir / "flopp"
        flopp_dir.mkdir(parents=True, exist_ok=True)
        try:
            art = client.get("https://api.figshare.com/v2/articles/17070059").json()
            downloaded_flopp = []
            for f_obj in art.get("files", []):
                fname = f_obj.get("name", "")
                dl_url = f_obj.get("download_url", "")
                if not fname or not dl_url:
                    continue
                dest = flopp_dir / fname
                if not (dest.exists() and dest.stat().st_size > 0):
                    _stream_download(client, dl_url, dest)
                downloaded_flopp.append(fname)
            report["datasets"]["flopp"] = {
                "status": "ok",
                "url": "https://acs.figshare.com/articles/dataset/17070059",
                "files": downloaded_flopp,
            }
        except Exception as exc:
            report["datasets"]["flopp"] = {
                "status": "failed",
                "url": "https://acs.figshare.com/articles/dataset/17070059",
                "error": f"{type(exc).__name__}: {exc}",
                "manual_dir": str(flopp_dir),
            }

        # 3. Open Specy / Primpke (Zenodo 7772572)
        os_dir = extra_dir / "openspecy"
        os_dir.mkdir(parents=True, exist_ok=True)
        try:
            z77 = client.get("https://zenodo.org/api/records/7772572").json()
            db_zip_url = None
            for f_obj in z77.get("files", []):
                key = f_obj.get("key") or f_obj.get("name") or ""
                dl = f_obj.get("links", {}).get("self")
                if key == "databasedata.zip" and dl:
                    db_zip_url = dl
            if not db_zip_url:
                db_zip_url = "https://zenodo.org/api/records/7772572/files/databasedata.zip/content"

            wanted = (
                "spread_os.csv",
                "Polymer_Material_Database_AWI_V2_Win.xlsx",
                "polymer_metadata_2.csv",
                "library_metadata.csv",
                "classes_reference_2.csv",
            )
            extracted = _extract_remote_zip_members(client, db_zip_url, wanted, os_dir)
            report["datasets"]["openspecy"] = {
                "status": "ok",
                "url": "https://zenodo.org/records/7772572",
                "files": extracted,
            }
        except Exception as exc:
            report["datasets"]["openspecy"] = {
                "status": "failed",
                "url": "https://zenodo.org/records/7772572",
                "error": f"{type(exc).__name__}: {exc}",
                "manual_dir": str(os_dir),
            }

        # 4. Latvian Herbal Medicines ATR-FTIR (Zenodo 16892975)
        herb_dir = extra_dir / "latvian_herbal"
        herb_dir.mkdir(parents=True, exist_ok=True)
        existing_herbal = [p.name for p in herb_dir.rglob("*.csv")]
        if existing_herbal:
            report["datasets"]["latvian_herbal"] = {
                "status": "ok_local",
                "url": "https://zenodo.org/records/16892975",
                "n_csv": len(existing_herbal),
            }
        else:
            try:
                z_herb = client.get("https://zenodo.org/api/records/16892975").json()
                access_right = z_herb.get("metadata", {}).get("access_right", "unknown")
                herb_files = z_herb.get("files", [])
                if access_right == "restricted" or not herb_files:
                    report["datasets"]["latvian_herbal"] = {
                        "status": "manual_required",
                        "reason": (
                            f"Zenodo 16892975 kaydı 'access_right={access_right}' durumunda olduğu "
                            "için anonim API üzerinden dosya indirmeye kapalıdır (Request Access gerektirir)."
                        ),
                        "url": "https://zenodo.org/records/16892975",
                        "manual_dir": str(herb_dir),
                    }
                else:
                    dl_files = []
                    for f_obj in herb_files:
                        fn = f_obj.get("key") or f_obj.get("name") or ""
                        dl = f_obj.get("links", {}).get("self")
                        if fn and dl:
                            _stream_download(client, dl, herb_dir / fn)
                            dl_files.append(fn)
                    report["datasets"]["latvian_herbal"] = {
                        "status": "ok",
                        "url": "https://zenodo.org/records/16892975",
                        "files": dl_files,
                    }
            except Exception as exc:
                report["datasets"]["latvian_herbal"] = {
                    "status": "failed",
                    "url": "https://zenodo.org/records/16892975",
                    "error": f"{type(exc).__name__}: {exc}",
                    "manual_dir": str(herb_dir),
                }
    finally:
        client.close()

    report_path = extra_dir / "fetch_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = fetch_all_extra_libraries()
    print(json.dumps(out, indent=2, ensure_ascii=False))
