from __future__ import annotations

import numpy as np
import pytest

from qoolqit.graphs.utils import _is_symmetric, _is_triangular, _noise_tolerance

UPPER = np.array([[1.0, 0.5, 0.2], [0.0, 0.0, 0.3], [0.0, 0.0, 2.0]])
SYMMETRIC = UPPER + np.triu(UPPER, k=1).T
NEITHER = np.array([[1.0, 0.5, 0.0], [0.0, 0.0, 0.3], [0.2, 0.0, 2.0]])

# Rounding noise, relative to the largest off-diagonal entry of the matrices above.
NOISE = 1e-8 * np.array([[0.0, 1.0, -1.0], [-1.0, 0.0, 1.0], [1.0, -1.0, 0.0]])

# The result of the checks must not depend on the scale of the matrix.
scales = pytest.mark.parametrize("scale", [1.0, 1e-12, 1e9])


@pytest.mark.parametrize(
    "matrix, expected",
    [
        ([[0.0, 2.0], [-3.0, 0.0]], 3e-7),
        ([[1e3, 2.0], [-3.0, 0.0]], 3e-7),
        ([[-1e9, 2.0], [-3.0, 0.0]], 1e-5),
        ([[1.0, 0.0], [0.0, 0.5]], 1e-14),
        ([[0.0, 0.0], [0.0, 0.0]], 0.0),
        (np.zeros((0, 0)), 0.0),
    ],
    ids=["off-diagonal", "small-diagonal", "large-diagonal", "diagonal-only", "zeros", "empty"],
)
def test_noise_tolerance(matrix: list[list[float]], expected: float) -> None:
    assert _noise_tolerance(np.array(matrix)) == pytest.approx(expected, abs=0.0)


@scales
@pytest.mark.parametrize(
    "matrix",
    [SYMMETRIC, SYMMETRIC + NOISE, np.array([[1.0, 1e-17], [3e-17, 1.0]]), np.zeros((0, 0))],
    ids=["exact", "noisy", "noise-only", "empty"],
)
def test_is_symmetric(matrix: np.ndarray, scale: float) -> None:
    assert _is_symmetric(scale * matrix)


@scales
@pytest.mark.parametrize(
    "matrix",
    [UPPER, NEITHER, np.array([[1e9, 1.0], [2.0, 0.0]])],
    ids=["triangular", "neither", "large-diagonal"],
)
def test_is_not_symmetric(matrix: np.ndarray, scale: float) -> None:
    assert not _is_symmetric(scale * matrix)


@scales
@pytest.mark.parametrize(
    "matrix",
    [UPPER, UPPER.T, UPPER + NOISE, UPPER.T + NOISE, np.diag([1.0, 2.0])],
    ids=["upper", "lower", "noisy-upper", "noisy-lower", "diagonal"],
)
def test_is_triangular(matrix: np.ndarray, scale: float) -> None:
    assert _is_triangular(scale * matrix)


@scales
@pytest.mark.parametrize(
    "matrix",
    [SYMMETRIC, NEITHER, np.array([[1e9, 1.0], [2.0, 0.0]])],
    ids=["symmetric", "neither", "large-diagonal"],
)
def test_is_not_triangular(matrix: np.ndarray, scale: float) -> None:
    assert not _is_triangular(scale * matrix)
