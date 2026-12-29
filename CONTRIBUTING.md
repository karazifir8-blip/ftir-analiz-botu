# Contributing to Spectroscopy & Analytical Characterization Workbench

Thank you for your interest in contributing! This project is designed to remain lightweight, scientifically honest, reproducible, and accessible on free-tier cloud infrastructure.

## Local Development Setup

```bash
# 1. Clone the repository and enter the project directory
git clone https://github.com/karazifir8-blip/ftir-analiz-botu.git
cd ftir-analiz-botu

# 2. Install Python dependencies
pip install -r requirements.txt
pip install -r api/requirements-api.txt

# 3. Optional: enable AI reporting locally via .env (never commit .env!)
# GEMINI_API_KEY=your_api_key_here

# 4. Run the FastAPI backend (http://127.0.0.1:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# 5. Serve the frontend in a separate terminal (http://127.0.0.1:5500)
python -m http.server 5500 --directory web
```

## Required Checks Before Opening a Pull Request

Every pull request must pass both checks locally:

```bash
pytest -q
node --check web/*.js
```

> **Note:** On Windows PowerShell, validate JavaScript files with:
> `Get-ChildItem web\*.js | ForEach-Object { node --check $_.FullName }`

All `pytest` tests **must remain 100% offline** (no live internet requests or external LLM API calls; mock external SDKs and rely on the `GEMINI_API_KEY` clearing fixture).

## Adding a New Instrument File Parser

- Pure-Python binary readers (no heavy C++ compiled dependencies) live in `src/binary_readers.py`; text/Excel/JCAMP-DX readers live in `src/inference.py`.
- Enforce strict buffer-bounds checks, the 5 MB per-file upload limit, and `NaN`/`Inf` sanitization.
- Raise clear, user-friendly `UnsupportedSpectrumFormatError` or `SpectrumParseError` messages instead of crashing on malformed or unsupported vendor files.
- Include an offline unit test in `tests/` (synthetic bytes or tiny public-domain fixture) verifying axis units, orientation, and error handling.

## Adding Open-Access Reference Spectra or Phases

- Verify and document the **open license and DOI/URL** in [DATA_SOURCES.md](DATA_SOURCES.md) before merging.
- For FTIR libraries: include **condensed-phase mid-IR spectra only** (exclude gas/vapor spectra), apply `%T → Absorbance` harmonization, assign a leakage-free base-material `group_id` for `StratifiedGroupKFold`, and deduplicate near-identical scans (`cos > 0.995`).
- Respect strict deployment limits so the app continues running on Render Free (512 MB RAM) and GitHub:
  - No single file inside `models/` may exceed **45 MB** (`models/xrd_peaks_ref.json` should remain `< 3 MB`).
  - Full loaded FastAPI process RSS must remain **under 330 MB** (target `< 300 MB`).
- **Scientific honesty:** Never commit private/unpublished laboratory datasets or personal API keys (`.env` and `data/` are git-ignored). Never send raw multi-thousand-point spectral arrays to an LLM prompt.

## Code Style & Pull Request Guidelines

- Write code, variable names, comments, and docstrings in **English**; keep user-facing web UI text clean and free of internal server/API details.
- Keep functions modular and changes focused on a single feature, parser, dataset, or bug fix.
- Update relevant documentation (`README.md`, `README.tr.md`, `DATA_SOURCES.md`) whenever metrics, supported formats, or datasets change.
