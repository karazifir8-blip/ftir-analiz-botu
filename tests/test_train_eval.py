"""Unit tests for Stage 5/6 modeling components (PLSDA, preprocessing pipelines)."""

from __future__ import annotations

import numpy as np
from sklearn.base import clone

from src.train_eval import PLSDA, _build_spectral_preprocessor
from src.utils import get_project_root, load_config


def test_plsda_fit_predict_and_clone() -> None:
    rng = np.random.default_rng(42)
    X = np.vstack(
        [
            rng.normal(0.0, 0.2, size=(15, 30)),
            rng.normal(3.0, 0.2, size=(15, 30)),
            rng.normal(-3.0, 0.2, size=(15, 30)),
        ]
    )
    y = np.array(["A"] * 15 + ["B"] * 15 + ["C"] * 15)

    clf = PLSDA(n_components=5)
    clf2 = clone(clf)
    clf2.fit(X, y)
    preds = clf2.predict(X)
    assert np.mean(preds == y) > 0.95


def test_plsda_binary_case() -> None:
    rng = np.random.default_rng(42)
    X = np.vstack([rng.normal(1.0, 0.2, (12, 20)), rng.normal(-1.0, 0.2, (12, 20))])
    y = np.array(["Inorganic"] * 12 + ["Organic"] * 12)
    clf = PLSDA(n_components=3).fit(X, y)
    preds = clf.predict(X)
    assert set(preds) <= {"Inorganic", "Organic"}
    assert np.mean(preds == y) > 0.95


def test_spectral_preprocessor_variants() -> None:
    cfg = load_config(get_project_root() / "config.yaml")
    wn_axis = np.linspace(452.0, 3800.0, 838)
    X = np.random.default_rng(42).normal(0.5, 0.1, size=(4, 838))

    assert _build_spectral_preprocessor("raw", wn_axis, cfg) is None
    for variant in ("als_snv", "als_sg1_snv"):
        pipe = _build_spectral_preprocessor(variant, wn_axis, cfg)
        assert pipe is not None
        out = pipe.fit_transform(X)
        assert out.shape == X.shape
        assert np.isfinite(out).all()
