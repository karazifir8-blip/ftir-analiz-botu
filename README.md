🇬🇧 **English** | 🇹🇷 [Türkçe](README.tr.md)

# Spectroscopy & Analytical Characterization Workbench (v6.0)

[![Live App](https://img.shields.io/badge/Live%20App-ftir--analiz--app.web.app-0f766e)](https://ftir-analiz-app.web.app)
[![Python](https://img.shields.io/badge/Python-3.13-2563eb)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-059669)](https://fastapi.tiangolo.com/)
[![FTIR Spectra](https://img.shields.io/badge/FTIR%20Reference-4%2C935%20Spectra-7c3aed)](DATA_SOURCES.md)
[![XRD Phases](https://img.shields.io/badge/XRD%20Reference-1%2C500%20Phases-0284c7)](DATA_SOURCES.md)
[![TGA Refs](https://img.shields.io/badge/TGA%20Reference-113%20Materials-d97706)](DATA_SOURCES.md)
[![Tests](https://img.shields.io/badge/Tests-86%20Passing-16a34a)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate)](LICENSE)

An open-source, lightweight **chemometrics and analytical characterization workbench** for chemistry, materials science, and pharmacy laboratories. It unifies **machine learning classification**, **deterministic peak/kinetics engines**, **pure-Python vendor binary parsing**, and **grounded summary-only AI reporting** across five core analytical techniques — deployed cleanly within free-tier cloud memory constraints (`232.84 MB` RSS).

🌐 **Live Workbench:** https://ftir-analiz-app.web.app

---

## Screenshots

| FTIR Pro Workbench (Light Mode) | Powder XRD Phase ID (Dark Mode) |
| :---: | :---: |
| ![FTIR Pro Workbench showing uploaded spectrum, peak markers, and ML classification](docs/screenshots/ftir_workbench.png) | ![Powder XRD diffractogram in dark mode with Bragg peak markers and α-SiO₂ reference stick overlay](docs/screenshots/xrd_phase_dark.png) |

<p align="center">
  <img src="docs/screenshots/tga_multicycle.png" alt="Multi-cycle TGA/DTG dual-axis curve with automatic thermal ramp segment selector" width="82%" />
  <br />
  <em>Multi-cycle TGA/DTG curve with automatic heating/cooling segment selector and physical mass-loss clamping.</em>
</p>

---

## 5 Analytical Modules

| Module | Single-Sample Capabilities | Multi-Series & Advanced Tools |
| :--- | :--- | :--- |
| **FTIR Pro Workbench** | Auto `%T ↔ Absorbance`, `CO₂ + ALS + SNV` preprocessing, 4-superclass ML (`Inorganic`, `Polymer_Plastic`, `Organic_Pharma`, `Natural_Herbal_Paint`), 5-class pure inorganic sub-model, dual-index hybrid search (`ALS+SNV` + `1st Deriv`) over **4,935** references, **Mirror Plot**, `2nd Deriv`, broad `O–H / N–H` band scan | `2–50` spectra overlay & subtraction (`A − kB`), `4–50` sample **Batch PCA**, **Gaussian/Lorentzian Deconvolution**, **Band Ratios**, browser-local **Custom Library** |
| **UV-Vis & Tauc Plot** | Auto `%T → Absorbance`, `λmax` detection, Direct (`n=2`) & Indirect (`n=0.5`) **Tauc optical bandgap (`Eg`)** fitting with linear tangent overlay | `2–50` series **Degradation Kinetics** (`C/C₀`, `% Removal`, pseudo-first-order `k`, `R²`, `t₁/₂`) and **Beer–Lambert Calibration** (`y = mx + b`, unknown concentration lookup) |
| **Powder XRD Diffraction** | `Cu / Co / Mo Kα` anode selection, amorphous background removal, Bragg `d`-spacing, Debye–Scherrer crystallite size (`D`, nm), crystallinity index (%), and vectorized **1-to-1 phase search** across **1,500** crystal phases (`~72.0 ms`) | `2–50` diffractogram **Stacked** comparison + interactive **Stick Overlay** reference patterns |
| **TGA / DSC Thermal Analysis** | Auto Kelvin→`°C` and `mg → %` conversion, dual-axis **DTG (`dm/dT`)**, multi-step mass loss (`T_onset`, `T_max`, `T_endset`), physical `[0–100%]` loss/residue clamping with buoyancy drift note, **113-material** reference hint matcher | **Multi-Cycle Auto Ramp Segmenter** (`1. Heating`, `1. Cooling`, `2. Heating`), `2–50` thermogram **Thermal Stability Table** (`T₅%`, `T₅₀%`, `T_max`, residue) |
| **HPLC / GC Chromatography** | ALS baseline correction, valley-delimited trapezoidal peak integration (`% Area`), `W₀.₅`, theoretical plates (`N`), and adjacent peak resolution (`Rs`) | `2–50` injection overlay and shared retention-time window (`Rt ±0.2 min`) peak-area tracking |

All modules share the **Publication Plot Studio** (series renaming, academic color palettes, line styles, Y-offsets, axis/title customization, `.json` session export/import, **Publication Mode 3x PNG & SVG**), **CSV Export**, and **PDF / Print**.

---

## System Architecture

```mermaid
flowchart TD
    U["Browser Workbench<br/>(HTML · CSS · Plotly.js)"]
    API["FastAPI Backend<br/>(Rate Limit · GZip · CORS · 5 MB Cap)"]
    PARSE["Universal File Parser<br/>(.spa · OPUS .0 · .xlsx · .dx · .txt · .csv)"]
    FTIR["FTIR ML & Chemometrics<br/>(4,935 Refs · float16 · RandomForest)"]
    CALC["Deterministic Engines<br/>(UV-Vis · XRD 1,500 · TGA 113 · HPLC)"]
    AI["Grounded AI Report & Chat<br/>(Numeric Summaries Only · Retry)"]

    U -->|"HTTPS / Multipart"| API
    API --> PARSE
    PARSE --> FTIR
    PARSE --> CALC
    FTIR --> AI
    CALC --> AI
    FTIR --> U
    CALC --> U
    AI --> U
```

---

## Benchmark & Resource Summary (v5.8 → v6.0)

All cross-validation metrics are computed strictly with **`StratifiedGroupKFold(n_splits=5)`** grouped by `group_id` to prevent replicate leakage across folds.

| Metric | v5.8 | v6.0 | Change / Gate |
| :--- | :---: | :---: | :--- |
| **Curated FTIR Reference Library** | 3,628 | **4,935** | **+1,307 (+36.0%)** · `0 NaN` · `2,997` groups |
| **Superclass CV — Balanced Accuracy** | 0.8412 | **0.8651 ± 0.0251** | **+0.0239** (`StratifiedGroupKFold`) |
| **Superclass CV — Macro-F1** | 0.8521 | **0.8688 ± 0.0257** | **+0.0167** |
| **XRD Crystal Phase Library** | 450 | **1,500** (`479.8 KB`) | **+1,050 (+233%)** · `~72.0 ms` search |
| **TGA / DSC Reference Materials** | 71 | **113** (`54.2 KB`) | **+42 (+59.2%)** |
| **Total `models/` Disk Footprint** | 16.86 MB | **22.91 MB** | Largest file `13.99 MB` (`< 45 MB`) ✓ |
| **Loaded Backend Memory (RSS)** | 220.47 MB | **232.84 MB** | Target `< 300 MB`, Render Free 512 MB ✓ |
| **Automated Offline Test Suite** | 81 passed | **86 passed** (`38.50 s`) | 100% offline, 0 regressions ✓ |

See [DATA_SOURCES.md](DATA_SOURCES.md) for the complete list of **9 open FTIR libraries**, **1,500 XRD phases**, **113 TGA materials**, licenses, the FLOPP MCT zero-padded dead-zone fix, and strict exclusion rules.

---

## Real-World Instrument Validation

In addition to the 86 automated offline unit tests, the platform has been verified end-to-end against **35 external open-access instrument files** spanning major vendor formats:

- **FTIR:** Thermo Nicolet OMNIC binary `.SPA` (`BaSO4_0.SPA`, `PSB3_0.SPA`, `SILICA_0.SPA`), Bruker OPUS binary `.0` / `.0000` / `.0001`, standard `.CSV` exports.
- **UV-Vis:** NIST Chemistry WebBook JCAMP-DX (`.jdx`) spectra (acetone, benzene, toluene) and ASCII exports.
- **Powder XRD:** Bruker D5000 `.xy` scans (`D5000_1..5.xy`) and experimental `quartz.xy` (`#1 α-SiO₂ Quartz`, `93.8%` match in `72.0 ms`).
- **TGA / DSC:** Multi-cycle **Mettler Toledo STARe**, **PerkinElmer Pyris**, **TA Instruments Q500** (including leading `m = 0 mg` init-row stripping), cyclic DSC/TGA (`AEM_210311_dsc.txt`, `pytga_pvc.txt`), and buoyancy-drifted curves (`tga_clsox5_1.txt`).
- **HPLC / GC:** Open `hplc-py` overlapping peaks, concentration series, and strong baseline-drift chromatograms.

---

## Supported Instrument & File Formats

- **Vendor Binary Formats (Pure-Python Readers):** Thermo / Nicolet OMNIC (`.spa`), Bruker OPUS (`.0`, `.1`, `.2`, `.0000`, `.opus`)
- **Excel Workbooks:** `.xlsx`, `.xls` (multi-sheet picker, single-column whitespace text, automatic Turkish `10⁶` decimal/thousand-separator drift repair)
- **JCAMP-DX:** `.dx`, `.jdx`
- **Plain Text / Instrument Exports:** `.txt`, `.csv`, `.tsv`, `.asc`, `.dpt`, `.xy`, `.xye`, `.dat` (JASCO `XYDATA`, Bruker `.dpt`, Mettler Toledo STARe, PerkinElmer Pyris, TA Q500, OriginLab; auto delimiter & `,` / `.` decimal detection)

---

## Local Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt
pip install -r api/requirements-api.txt

# 2. Optional: enable AI reports locally via .env
# GEMINI_API_KEY=your_api_key_here

# 3. Start the FastAPI backend (http://127.0.0.1:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# 4. Serve the frontend (in a new terminal)
python -m http.server 5500 --directory web

# 5. Run the offline test suite
pytest -q
```

---

## Open-Source Roadmap

- [ ] Pure-Python readers for **Galactic / Thermo `.spc`** and **JASCO `.jws`** binary files
- [ ] Dedicated **Raman spectroscopy** module (cosmic-ray spike removal, fluorescence baseline, shared mineral/polymer search)
- [ ] Modular **community parser & open-library plugin** specification for easy third-party extensions
- [ ] Expand condensed-phase NIST IR and pharmaceutical excipient reference coverage within the `< 45 MB` artifact budget

---

## Scientific Integrity & Disclaimer

- Personal unpublished laboratory measurements (`OWN_TUBITAK_2209A`: UV-Vis and ATR-FTIR) are **strictly excluded** from model training and open reference libraries to prevent overfitting and data leakage.
- The AI interpretation layer **never receives raw multi-thousand-point spectral arrays**; it receives only deterministically computed peaks, match scores, drift notes, and statistical summaries, marking uncertain assignments as requiring confirmation.
- This platform is intended for **education, exploratory analysis, and preliminary screening**. It does not substitute for pharmacopeial (EP/USP) or accredited industrial quality-control release testing.

---

## License & Contributing

- Released under the [MIT License](LICENSE) (`Copyright (c) 2026 Fikri Emir Yaralı`).
- Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.
- Dataset attributions, DOIs, and exclusions are documented in [DATA_SOURCES.md](DATA_SOURCES.md).
