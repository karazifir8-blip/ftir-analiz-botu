"""Utility helpers for configuration loading, path resolution, and reproducibility."""

from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def get_project_root() -> Path:
    """Return the root directory of the ``ftir-ml`` project."""
    return Path(__file__).resolve().parent.parent


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load YAML configuration from ``config.yaml``."""
    root = get_project_root()
    path = Path(config_path) if config_path is not None else root / "config.yaml"
    if not path.is_absolute():
        path = root / path
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def resolve_path(relative_or_abs: str | Path, project_root: Path | None = None) -> Path:
    """Resolve a path relative to the project root."""
    root = project_root or get_project_root()
    p = Path(relative_or_abs)
    return p if p.is_absolute() else (root / p)


def set_seed(seed: int = 42) -> None:
    """Set deterministic random seeds for Python and NumPy.

    Neden boyle yaptik: Tum deney ve bolme adimlarinin tekrarlanabilir olmasi icin
    rastgelelik kaynagini tek noktadan sabitliyoruz (seed=42).
    """
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
