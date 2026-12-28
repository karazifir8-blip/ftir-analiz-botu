"""Modular, leakage-free chemometrics preprocessing pipeline for FTIR/UV-Vis spectra.

All transformers implement scikit-learn's ``BaseEstimator`` and ``TransformerMixin``
interfaces so they can be safely composed inside ``sklearn.pipeline.Pipeline``
and cross-validated with ``GroupKFold`` / ``StratifiedGroupKFold``.
"""

from __future__ import annotations

import warnings
from typing import Any, Literal

import numpy as np
from scipy import sparse
from scipy.signal import savgol_filter
from scipy.spatial import ConvexHull, QhullError
from scipy.sparse.linalg import spsolve
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_array, check_is_fitted


VALID_WAVENUMBER_UNITS = {"cm^-1", "cm-1", "1/cm", "wavenumber", "wavenumbers"}


def als_baseline(
    y: np.ndarray,
    lam: float = 1e5,
    p: float = 0.01,
    n_iter: int = 10,
) -> np.ndarray:
    """Estimate smooth baseline via Asymmetric Least Squares (Eilers & Boelens, 2005).

    Neden boyle yaptik: Spektrumlarda sacilma ve kuvet/substrat kaymasi dusuk
    frekansli baz cizgisi olusturur. ALS, pozitif piklere dusuk agirlik (p),
    baz cizgisine yuksek agirlik (1-p) vererek gercek pik alanini korur.
    """
    y_arr = np.asarray(y, dtype=np.float64)
    if y_arr.ndim != 1:
        raise ValueError(f"Expected 1D spectrum, got shape {y_arr.shape}")
    length = y_arr.shape[0]
    if length < 3:
        raise ValueError("Spectrum must contain at least 3 points for ALS baseline.")
    if lam <= 0:
        raise ValueError(f"lam must be > 0, got {lam}")
    if not (0.0 < p < 1.0):
        raise ValueError(f"p must be strictly between 0 and 1, got {p}")
    if n_iter < 1:
        raise ValueError(f"n_iter must be >= 1, got {n_iter}")

    diff_matrix = sparse.diags([1.0, -2.0, 1.0], [0, -1, -2], shape=(length, length - 2))
    penalty = lam * (diff_matrix @ diff_matrix.T)
    weights = np.ones(length, dtype=np.float64)
    z = y_arr.copy()

    for _ in range(n_iter):
        weight_diag = sparse.diags(weights, 0, shape=(length, length))
        system_matrix = (weight_diag + penalty).tocsc()
        z = spsolve(system_matrix, weights * y_arr)
        weights = np.where(y_arr > z, p, 1.0 - p)

    return z


def rubberband_baseline(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Estimate lower-envelope rubberband baseline using ``scipy.spatial.ConvexHull``.

    Sorts ascending along ``x`` if needed, traces the lower convex hull boundary from
    ``x_min`` to ``x_max``, linearly interpolates, and preserves the input point order.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    y_arr = np.asarray(y, dtype=np.float64)
    if x_arr.ndim != 1 or y_arr.ndim != 1 or x_arr.shape[0] != y_arr.shape[0]:
        raise ValueError("x and y must be 1D arrays of equal length for rubberband_baseline.")
    n = x_arr.shape[0]
    if n < 3:
        return y_arr.copy()

    reversed_order = bool(x_arr[0] > x_arr[-1] or not np.all(np.diff(x_arr) >= 0))
    if reversed_order:
        order = np.argsort(x_arr, kind="mergesort")
        x_s = x_arr[order]
        y_s = y_arr[order]
    else:
        order = None
        x_s = x_arr
        y_s = y_arr

    x_span = max(float(x_s[-1] - x_s[0]), 1e-12)
    y_span = max(float(np.ptp(y_s)), 1e-12)
    pts = np.column_stack([(x_s - x_s[0]) / x_span, (y_s - float(np.min(y_s))) / y_span])

    try:
        hull = ConvexHull(pts)
        verts = hull.vertices
        # Counter-clockwise traversal starting at leftmost vertex (0) walks the lower hull up to rightmost vertex
        zero_matches = np.where(verts == 0)[0]
        if len(zero_matches) == 0:
            v_left = int(np.argmin(x_s[verts]))
        else:
            v_left = int(zero_matches[0])
        rolled = np.roll(verts, -v_left)
        right_pos = int(np.argmax(x_s[rolled]))
        lower_idx = rolled[: right_pos + 1]
        # Ensure strictly increasing X anchors for np.interp
        keep_idx = [int(lower_idx[0])]
        for vi in lower_idx[1:].tolist():
            if x_s[vi] > x_s[keep_idx[-1]]:
                keep_idx.append(int(vi))
        if keep_idx[-1] != n - 1 and x_s[-1] > x_s[keep_idx[-1]]:
            keep_idx.append(n - 1)
        base_s = np.interp(x_s, x_s[keep_idx], y_s[keep_idx])
    except (QhullError, ValueError):
        base_s = np.interp(x_s, [x_s[0], x_s[-1]], [y_s[0], y_s[-1]])

    if order is not None:
        base_out = np.empty_like(base_s)
        base_out[order] = base_s
        return base_out
    return base_s


def snv(X: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    """Apply Standard Normal Variate (row-wise zero-mean, unit-std) normalization.

    Neden boyle yaptik: Her ornek kendi ortalamasi ve standart sapmasiyla
    olceklendigi icin satirlar arasi (train/test) veri sizintisi yaratmaz ve
    parcacik boyutu / optik yol uzunlugu kaynakli carpimsal sacilmayi azaltir.
    """
    arr = np.asarray(X, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D array (n_samples, n_features), got {arr.shape}")
    means = np.mean(arr, axis=1, keepdims=True)
    stds = np.std(arr, axis=1, keepdims=True)
    centered = arr - means
    safe_stds = np.where(stds > eps, stds, 1.0)
    out = centered / safe_stds
    # Zero out flat rows safely rather than dividing by tiny eps
    flat_mask = (stds <= eps).ravel()
    if np.any(flat_mask):
        out[flat_mask] = 0.0
    return out


def vector_normalize(
    X: np.ndarray,
    norm: Literal["l2", "l1"] = "l2",
    eps: float = 1e-12,
) -> np.ndarray:
    """Normalize each spectrum row to unit L2 or L1 norm."""
    arr = np.asarray(X, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D array (n_samples, n_features), got {arr.shape}")
    if norm == "l2":
        norms = np.linalg.norm(arr, ord=2, axis=1, keepdims=True)
    elif norm == "l1":
        norms = np.linalg.norm(arr, ord=1, axis=1, keepdims=True)
    else:
        raise ValueError(f"Unsupported norm='{norm}'. Expected 'l2' or 'l1'.")

    safe_norms = np.where(norms > eps, norms, 1.0)
    out = arr / safe_norms
    zero_mask = (norms <= eps).ravel()
    if np.any(zero_mask):
        out[zero_mask] = 0.0
    return out


def savgol_smooth_and_deriv(
    X: np.ndarray,
    window_length: int = 11,
    polyorder: int = 2,
    deriv: int = 0,
    delta: float = 1.0,
) -> np.ndarray:
    """Apply Savitzky-Golay smoothing and/or derivative along spectral axis."""
    arr = np.asarray(X, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D array (n_samples, n_features), got {arr.shape}")
    if window_length < 3 or window_length % 2 == 0:
        raise ValueError(f"window_length must be an odd integer >= 3, got {window_length}")
    if polyorder < 0 or polyorder >= window_length:
        raise ValueError(f"polyorder must satisfy 0 <= polyorder < window_length, got {polyorder}")
    if deriv < 0:
        raise ValueError(f"deriv must be >= 0, got {deriv}")
    if window_length > arr.shape[1]:
        raise ValueError(
            f"window_length ({window_length}) cannot exceed n_features ({arr.shape[1]})."
        )

    return savgol_filter(
        arr,
        window_length=window_length,
        polyorder=polyorder,
        deriv=deriv,
        delta=delta,
        axis=1,
        mode="interp",
    )


def remove_co2_region(
    X: np.ndarray,
    x_axis: np.ndarray,
    low: float = 2280.0,
    high: float = 2400.0,
    method: Literal["interpolate", "zero", "drop"] = "interpolate",
    x_unit: str = "cm^-1",
    strict_unit_check: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Handle atmospheric CO2 band (2280-2400 cm^-1) for FTIR spectra.

    Neden boyle yaptik: Atmosferik CO2 asimetrik gerilme bandi (2400-2280 cm^-1)
    numune kimyasindan bagimsiz cevresel gurultu tasir. Ancak bu adim YALNIZCA
    dalga sayisi (cm^-1) ekseninde anlamlidir; UV-Vis (nm) verisinde guvenlik
    kilidi devreye girerek veriyi bozmadan atlar.
    """
    arr = np.asarray(X, dtype=np.float64)
    axis = np.asarray(x_axis, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D array (n_samples, n_features), got {arr.shape}")
    if axis.ndim != 1 or axis.shape[0] != arr.shape[1]:
        raise ValueError(
            f"x_axis length ({axis.shape}) must match X columns ({arr.shape[1]})."
        )

    unit_norm = x_unit.strip().lower()
    if unit_norm not in VALID_WAVENUMBER_UNITS:
        msg = (
            f"Skipping CO2 band removal (2280-2400 cm^-1) because x_unit='{x_unit}' "
            "is not an FTIR wavenumber axis."
        )
        if strict_unit_check:
            raise ValueError(msg)
        warnings.warn(msg, UserWarning, stacklevel=2)
        return arr.copy(), axis.copy()

    mask = (axis >= min(low, high)) & (axis <= max(low, high))
    if not np.any(mask):
        return arr.copy(), axis.copy()

    if method == "drop":
        keep = ~mask
        return arr[:, keep].copy(), axis[keep].copy()

    out = arr.copy()
    if method == "zero":
        out[:, mask] = 0.0
        return out, axis.copy()

    if method == "interpolate":
        keep = ~mask
        if np.sum(keep) < 2:
            raise ValueError("Cannot interpolate CO2 region with fewer than 2 anchor points.")
        # np.interp requires sorted x_fp in ascending order
        keep_x = axis[keep]
        order = np.argsort(keep_x)
        sorted_keep_x = keep_x[order]
        target_x = axis[mask]
        for i in range(out.shape[0]):
            sorted_keep_y = out[i, keep][order]
            out[i, mask] = np.interp(target_x, sorted_keep_x, sorted_keep_y)
        return out, axis.copy()

    raise ValueError(f"Unsupported CO2 removal method='{method}'.")


class ALSBaselineCorrector(BaseEstimator, TransformerMixin):
    """Scikit-learn compatible Asymmetric Least Squares baseline corrector."""

    def __init__(self, lam: float = 1e5, p: float = 0.01, n_iter: int = 10) -> None:
        self.lam = lam
        self.p = p
        self.n_iter = n_iter

    def fit(self, X: np.ndarray, y: Any = None) -> ALSBaselineCorrector:
        arr = check_array(X, dtype=np.float64, ensure_min_features=3)
        self.n_features_in_ = arr.shape[1]
        return self

    def estimate_baselines(self, X: np.ndarray) -> np.ndarray:
        check_is_fitted(self, "n_features_in_")
        arr = check_array(X, dtype=np.float64)
        if arr.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected {self.n_features_in_} features, got {arr.shape[1]}."
            )
        baselines = np.vstack(
            [als_baseline(row, lam=self.lam, p=self.p, n_iter=self.n_iter) for row in arr]
        )
        return baselines

    def transform(self, X: np.ndarray) -> np.ndarray:
        arr = check_array(X, dtype=np.float64)
        return arr - self.estimate_baselines(arr)


class SNVTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn compatible Standard Normal Variate (SNV) transformer."""

    def __init__(self, eps: float = 1e-12) -> None:
        self.eps = eps

    def fit(self, X: np.ndarray, y: Any = None) -> SNVTransformer:
        arr = check_array(X, dtype=np.float64)
        self.n_features_in_ = arr.shape[1]
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        check_is_fitted(self, "n_features_in_")
        arr = check_array(X, dtype=np.float64)
        if arr.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected {self.n_features_in_} features, got {arr.shape[1]}."
            )
        return snv(arr, eps=self.eps)


class VectorNormalizer(BaseEstimator, TransformerMixin):
    """Scikit-learn compatible row-wise L2 / L1 vector normalizer."""

    def __init__(self, norm: Literal["l2", "l1"] = "l2", eps: float = 1e-12) -> None:
        self.norm = norm
        self.eps = eps

    def fit(self, X: np.ndarray, y: Any = None) -> VectorNormalizer:
        arr = check_array(X, dtype=np.float64)
        self.n_features_in_ = arr.shape[1]
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        check_is_fitted(self, "n_features_in_")
        arr = check_array(X, dtype=np.float64)
        if arr.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected {self.n_features_in_} features, got {arr.shape[1]}."
            )
        return vector_normalize(arr, norm=self.norm, eps=self.eps)


class SavitzkyGolayTransformer(BaseEstimator, TransformerMixin):
    """Scikit-learn compatible Savitzky-Golay smoothing and derivative transformer."""

    def __init__(
        self,
        window_length: int = 11,
        polyorder: int = 2,
        deriv: int = 0,
        delta: float = 1.0,
    ) -> None:
        self.window_length = window_length
        self.polyorder = polyorder
        self.deriv = deriv
        self.delta = delta

    def fit(self, X: np.ndarray, y: Any = None) -> SavitzkyGolayTransformer:
        arr = check_array(X, dtype=np.float64)
        self.n_features_in_ = arr.shape[1]
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        check_is_fitted(self, "n_features_in_")
        arr = check_array(X, dtype=np.float64)
        if arr.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected {self.n_features_in_} features, got {arr.shape[1]}."
            )
        return savgol_smooth_and_deriv(
            arr,
            window_length=self.window_length,
            polyorder=self.polyorder,
            deriv=self.deriv,
            delta=self.delta,
        )


class CO2RegionRemover(BaseEstimator, TransformerMixin):
    """Scikit-learn compatible atmospheric CO2 band (2280-2400 cm^-1) handler."""

    def __init__(
        self,
        x_axis: np.ndarray | list[float],
        low: float = 2280.0,
        high: float = 2400.0,
        method: Literal["interpolate", "zero", "drop"] = "interpolate",
        x_unit: str = "cm^-1",
        strict_unit_check: bool = False,
    ) -> None:
        self.x_axis = x_axis
        self.low = low
        self.high = high
        self.method = method
        self.x_unit = x_unit
        self.strict_unit_check = strict_unit_check

    def fit(self, X: np.ndarray, y: Any = None) -> CO2RegionRemover:
        arr = check_array(X, dtype=np.float64)
        axis = np.asarray(self.x_axis, dtype=np.float64)
        if axis.shape[0] != arr.shape[1]:
            raise ValueError(
                f"x_axis length ({axis.shape[0]}) != n_features ({arr.shape[1]})."
            )
        self.n_features_in_ = arr.shape[1]
        _, retained_axis = remove_co2_region(
            arr[:1],
            axis,
            low=self.low,
            high=self.high,
            method=self.method,
            x_unit=self.x_unit,
            strict_unit_check=self.strict_unit_check,
        )
        self.retained_x_axis_ = retained_axis
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        check_is_fitted(self, "n_features_in_")
        arr = check_array(X, dtype=np.float64)
        if arr.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected {self.n_features_in_} features, got {arr.shape[1]}."
            )
        out, _ = remove_co2_region(
            arr,
            np.asarray(self.x_axis, dtype=np.float64),
            low=self.low,
            high=self.high,
            method=self.method,
            x_unit=self.x_unit,
            strict_unit_check=self.strict_unit_check,
        )
        return out


def build_preprocessing_pipeline(
    x_axis: np.ndarray | list[float] | None = None,
    x_unit: str = "cm^-1",
    apply_als: bool = True,
    als_lam: float = 1e5,
    als_p: float = 0.01,
    als_n_iter: int = 10,
    apply_co2: bool = True,
    co2_low: float = 2280.0,
    co2_high: float = 2400.0,
    co2_method: Literal["interpolate", "zero", "drop"] = "interpolate",
    apply_savgol: bool = True,
    savgol_window: int = 11,
    savgol_polyorder: int = 2,
    savgol_deriv: int = 0,
    savgol_delta: float = 1.0,
    normalization: Literal["snv", "l2", "l1", "none"] = "snv",
) -> Pipeline:
    """Build a leakage-free ``sklearn.pipeline.Pipeline`` for spectral preprocessing.

    Order of operations:
      1. CO2 region removal (FTIR wavenumber axis only; safely skipped on UV-Vis nm)
      2. ALS baseline correction
      3. Savitzky-Golay smoothing / derivative
      4. Scatter / amplitude normalization (SNV or L2/L1 vector norm)
    """
    steps: list[tuple[str, TransformerMixin]] = []

    if apply_co2 and x_axis is not None:
        steps.append(
            (
                "co2_removal",
                CO2RegionRemover(
                    x_axis=x_axis,
                    low=co2_low,
                    high=co2_high,
                    method=co2_method,
                    x_unit=x_unit,
                    strict_unit_check=False,
                ),
            )
        )

    if apply_als:
        steps.append(
            ("als_baseline", ALSBaselineCorrector(lam=als_lam, p=als_p, n_iter=als_n_iter))
        )

    if apply_savgol:
        steps.append(
            (
                "savgol",
                SavitzkyGolayTransformer(
                    window_length=savgol_window,
                    polyorder=savgol_polyorder,
                    deriv=savgol_deriv,
                    delta=savgol_delta,
                ),
            )
        )

    if normalization == "snv":
        steps.append(("normalize", SNVTransformer()))
    elif normalization in {"l2", "l1"}:
        steps.append(("normalize", VectorNormalizer(norm=normalization)))
    elif normalization != "none":
        raise ValueError(f"Unsupported normalization='{normalization}'.")

    if not steps:
        raise ValueError("At least one preprocessing step must be enabled.")

    return Pipeline(steps=steps)


def make_group_splitter(
    strategy: Literal["StratifiedGroupKFold", "GroupKFold"] = "StratifiedGroupKFold",
    n_splits: int = 5,
    seed: int = 42,
) -> StratifiedGroupKFold | GroupKFold:
    """Create a group-aware CV splitter preventing replicate/sample/batch leakage.

    Neden boyle yaptik: Ayni numunenin teknik tekrarlari veya ayni olcum
    partisi train ve validation setlerine bolunurse sahte yuksek basari cikar.
    """
    if strategy == "StratifiedGroupKFold":
        return StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    if strategy == "GroupKFold":
        return GroupKFold(n_splits=n_splits)
    raise ValueError(f"Unsupported CV strategy: {strategy}")


def validate_no_group_leakage(
    splits: list[tuple[np.ndarray, np.ndarray]],
    groups: np.ndarray | list[Any],
) -> None:
    """Verify zero group overlap between train and validation folds."""
    group_arr = np.asarray(groups)
    for fold_idx, (train_idx, val_idx) in enumerate(splits):
        train_groups = set(group_arr[train_idx].tolist())
        val_groups = set(group_arr[val_idx].tolist())
        overlap = train_groups & val_groups
        if overlap:
            raise AssertionError(
                f"Group leakage detected in fold {fold_idx}: overlapping groups {overlap}"
            )
