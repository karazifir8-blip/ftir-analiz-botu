"""Unit tests for chemometrics preprocessing transformers and CV group safety."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.base import clone

from src.preprocess import (
    ALSBaselineCorrector,
    CO2RegionRemover,
    SNVTransformer,
    SavitzkyGolayTransformer,
    VectorNormalizer,
    als_baseline,
    build_preprocessing_pipeline,
    make_group_splitter,
    remove_co2_region,
    validate_no_group_leakage,
)


def _gaussian(x: np.ndarray, center: float, sigma: float, amp: float) -> np.ndarray:
    return amp * np.exp(-0.5 * ((x - center) / sigma) ** 2)


def test_als_baseline_removes_smooth_drift() -> None:
    x = np.linspace(400.0, 4000.0, 400)
    drift = 0.5 + 0.0002 * (x - 400.0) + 1e-7 * (x - 2000.0) ** 2
    peaks = _gaussian(x, 1650.0, 35.0, 0.8) + _gaussian(x, 3400.0, 60.0, 0.6)
    y = drift + peaks

    est_base = als_baseline(y, lam=1e5, p=0.01, n_iter=10)
    corrected = y - est_base

    # Baseline regions far from peaks should be close to 0
    bg_mask = (x < 1400.0) | ((x > 1900.0) & (x < 3000.0))
    assert np.mean(np.abs(corrected[bg_mask])) < 0.03
    # Peak maximum at 1650 cm^-1 should stay close to true amplitude 0.8
    idx_1650 = int(np.argmin(np.abs(x - 1650.0)))
    assert corrected[idx_1650] == pytest.approx(0.8, abs=0.05)


def test_als_invalid_parameters_raise() -> None:
    y = np.array([1.0, 2.0, 3.0, 4.0])
    with pytest.raises(ValueError):
        als_baseline(y, lam=0.0)
    with pytest.raises(ValueError):
        als_baseline(y, p=1.2)
    with pytest.raises(ValueError):
        als_baseline(y, n_iter=0)
    with pytest.raises(ValueError):
        als_baseline(np.array([1.0, 2.0]))


def test_snv_properties_and_constant_row_safety() -> None:
    X = np.array(
        [
            [1.0, 2.0, 4.0, 5.0, 8.0],
            [3.0, 3.0, 3.0, 3.0, 3.0],
        ]
    )
    out = SNVTransformer().fit_transform(X)
    assert np.mean(out[0]) == pytest.approx(0.0, abs=1e-12)
    assert np.std(out[0]) == pytest.approx(1.0, abs=1e-12)
    assert np.all(out[1] == 0.0)
    assert not np.isnan(out).any()


def test_vector_normalizer_l2_l1_and_zero_row() -> None:
    X = np.array([[3.0, 4.0, 0.0], [0.0, 0.0, 0.0]])
    out_l2 = VectorNormalizer(norm="l2").fit_transform(X)
    assert np.linalg.norm(out_l2[0], ord=2) == pytest.approx(1.0, abs=1e-12)
    assert np.all(out_l2[1] == 0.0)

    out_l1 = VectorNormalizer(norm="l1").fit_transform(X)
    assert np.linalg.norm(out_l1[0], ord=1) == pytest.approx(1.0, abs=1e-12)
    assert np.all(out_l1[1] == 0.0)


def test_savgol_smoothing_and_derivative_zero_crossing() -> None:
    rng = np.random.default_rng(42)
    x = np.linspace(0.0, 100.0, 201)
    clean = _gaussian(x, 50.0, 8.0, 1.0)[None, :]
    noisy = clean + rng.normal(0.0, 0.03, size=clean.shape)

    smoothed = SavitzkyGolayTransformer(window_length=11, polyorder=2, deriv=0).fit_transform(noisy)
    assert np.std(smoothed - clean) < np.std(noisy - clean)

    d1 = SavitzkyGolayTransformer(window_length=11, polyorder=2, deriv=1, delta=0.5).fit_transform(clean)
    center_idx = int(np.argmin(np.abs(x - 50.0)))
    assert abs(d1[0, center_idx]) < 1e-6
    assert d1[0, center_idx - 5] > 0.0
    assert d1[0, center_idx + 5] < 0.0


def test_savgol_invalid_window_raises() -> None:
    X = np.ones((2, 10))
    with pytest.raises(ValueError):
        SavitzkyGolayTransformer(window_length=6, polyorder=2).fit_transform(X)
    with pytest.raises(ValueError):
        SavitzkyGolayTransformer(window_length=11, polyorder=2).fit_transform(X)


def test_co2_region_remover_ftir_and_uv_vis_guard() -> None:
    wavenumbers = np.linspace(400.0, 4000.0, 361)
    clean_ftir = (_gaussian(wavenumbers, 1650.0, 40.0, 0.9) + 0.1)[None, :]
    co2_artifact = _gaussian(wavenumbers, 2350.0, 18.0, 0.7)[None, :]
    with_co2 = clean_ftir + co2_artifact

    remover = CO2RegionRemover(x_axis=wavenumbers, method="interpolate", x_unit="cm^-1")
    cleaned = remover.fit_transform(with_co2)
    idx_2350 = int(np.argmin(np.abs(wavenumbers - 2350.0)))
    idx_1650 = int(np.argmin(np.abs(wavenumbers - 1650.0)))
    assert cleaned[0, idx_2350] < 0.15
    assert cleaned[0, idx_1650] == pytest.approx(with_co2[0, idx_1650], abs=1e-12)

    dropped, kept_axis = remove_co2_region(with_co2, wavenumbers, method="drop", x_unit="cm^-1")
    assert dropped.shape[1] < with_co2.shape[1]
    assert not np.any((kept_axis >= 2280.0) & (kept_axis <= 2400.0))

    # Guard on UV-Vis (nm) must warn and leave data untouched
    nm_axis = np.linspace(190.0, 800.0, 123)
    uv_X = np.ones((2, 123)) * 0.5
    with pytest.warns(UserWarning, match="Skipping CO2"):
        out_uv = CO2RegionRemover(x_axis=nm_axis, x_unit="nm").fit_transform(uv_X)
    assert np.allclose(out_uv, uv_X)

    with pytest.raises(ValueError):
        CO2RegionRemover(x_axis=nm_axis, x_unit="nm", strict_unit_check=True).fit_transform(uv_X)


def test_pipeline_zero_cross_sample_leakage_and_clone() -> None:
    rng = np.random.default_rng(42)
    x_axis = np.linspace(400.0, 4000.0, 181)
    X_train = rng.normal(1.0, 0.2, size=(12, 181))
    X_train_alt = rng.normal(50.0, 5.0, size=(12, 181))
    X_test = rng.normal(2.0, 0.3, size=(4, 181))

    pipe1 = build_preprocessing_pipeline(
        x_axis=x_axis,
        x_unit="cm^-1",
        als_lam=1e4,
        savgol_window=9,
        normalization="snv",
    )
    pipe2 = clone(pipe1)

    pipe1.fit(X_train)
    pipe2.fit(X_train_alt)

    out1 = pipe1.transform(X_test)
    out2 = pipe2.transform(X_test)
    # Row-wise preprocessing must not leak training distribution into test transform
    assert np.allclose(out1, out2, atol=1e-12)


def test_group_splitter_prevents_group_leakage() -> None:
    rng = np.random.default_rng(42)
    X = rng.normal(size=(30, 20))
    # 10 distinct groups, 3 replicates per group
    groups = np.repeat(np.arange(10), 3)
    y = np.repeat(np.array([0, 1, 0, 1, 0, 1, 0, 1, 0, 1]), 3)

    splitter = make_group_splitter("StratifiedGroupKFold", n_splits=5, seed=42)
    splits = list(splitter.split(X, y, groups))
    assert len(splits) == 5
    validate_no_group_leakage(splits, groups)
