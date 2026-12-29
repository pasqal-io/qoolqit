from __future__ import annotations

import numpy as np
import pytest

from qoolqit.graphs.utils import _is_symmetric, _is_triangular, _noise_tolerance


@pytest.mark.parametrize(
    "matrix, expected",
    [
        pytest.param([[0.0, 2.0], [3.0, 0.0]], 3e-7, id="off-diagonal"),
        pytest.param([[0.0, 2.0], [-3.0, 0.0]], 3e-7, id="negative-off-diagonal"),
        pytest.param([[0.0, 2e-12], [3e-12, 0.0]], 3e-19, id="small-off-diagonal"),
        pytest.param([[0.0, 2e9], [3e9, 0.0]], 3e2, id="large-off-diagonal"),
        pytest.param([[1e3, 2.0], [3.0, 0.0]], 3e-7, id="diagonal-too-small-to-count"),
        pytest.param([[1e9, 2.0], [3.0, 0.0]], 1e-5, id="large-diagonal"),
        pytest.param([[-1e9, 2.0], [3.0, 0.0]], 1e-5, id="large-negative-diagonal"),
        pytest.param([[1.0, 0.0], [0.0, 0.5]], 1e-14, id="diagonal-only"),
        pytest.param([[0.0, 0.0], [0.0, 0.0]], 0.0, id="zeros"),
        pytest.param([[2.0]], 2e-14, id="one-node"),
        pytest.param(np.zeros((0, 0)), 0.0, id="no-nodes"),
    ],
)
def test_noise_tolerance(matrix: list[list[float]] | np.ndarray, expected: float) -> None:
    assert _noise_tolerance(np.array(matrix)) == pytest.approx(expected, abs=0.0)


@pytest.mark.parametrize(
    "matrix, expected",
    [
        pytest.param([[1.0, 0.5], [0.5, 2.0]], True, id="symmetric"),
        pytest.param([[-1.0, -0.5], [-0.5, 0.0]], True, id="negative"),
        pytest.param([[0.0, 1e-12], [1e-12, 0.0]], True, id="small"),
        pytest.param([[1.0, 0.0], [0.0, 2.0]], True, id="diagonal"),
        pytest.param([[0.0, 0.0], [0.0, 0.0]], True, id="zeros"),
        pytest.param([[0.0, 1.0], [1.0 + 1e-8, 0.0]], True, id="noise"),
        pytest.param([[0.0, 1e-12], [1e-12 + 1e-20, 0.0]], True, id="noise-small"),
        pytest.param([[0.0, 1e9], [1e9 + 10.0, 0.0]], True, id="noise-large"),
        pytest.param(
            [[0.0, 1e6, 1e-3], [1e6, 0.0, 2.0], [2e-3, 2.0, 0.0]], True, id="noise-huge-ratio"
        ),
        pytest.param([[1.0, 1e-17], [3e-17, 1.0]], True, id="noise-only"),
        pytest.param([[1e9, 1e-8], [3e-8, 1e9]], True, id="noise-only-large"),
        pytest.param([[1e-9, 1e-26], [3e-26, 1e-9]], True, id="noise-only-small"),
        pytest.param([[0.0, 1.0], [2.0, 0.0]], False, id="different"),
        pytest.param([[0.0, 1.0], [-1.0, 0.0]], False, id="opposite-signs"),
        pytest.param([[0.0, 1e-12], [2e-12, 0.0]], False, id="different-small"),
        pytest.param([[0.0, 1.0], [1.0 + 1e-6, 0.0]], False, id="more-than-noise"),
        pytest.param([[1e9, 1.0], [2.0, 0.0]], False, id="large-diagonal"),
        pytest.param([[1.0, 1e-9], [2e-9, 0.0]], False, id="large-diagonal-normalized"),
        pytest.param([[1.0, 0.5], [0.0, 2.0]], False, id="upper-triangular"),
        pytest.param([[1.0, 0.0], [0.5, 2.0]], False, id="lower-triangular"),
    ],
)
def test_is_symmetric(matrix: list[list[float]], expected: bool) -> None:
    assert _is_symmetric(np.array(matrix)) is expected


@pytest.mark.parametrize(
    "matrix, expected",
    [
        pytest.param([[1.0, 0.5], [0.0, 2.0]], True, id="upper"),
        pytest.param([[1.0, 0.0], [0.5, 2.0]], True, id="lower"),
        pytest.param([[-1.0, -0.5], [0.0, 0.0]], True, id="upper-negative"),
        pytest.param([[0.0, 1e-12], [0.0, 0.0]], True, id="upper-small"),
        pytest.param([[0.0, 0.0], [1e-12, 0.0]], True, id="lower-small"),
        pytest.param([[1.0, 0.0], [0.0, 2.0]], True, id="diagonal"),
        pytest.param([[0.0, 0.0], [0.0, 0.0]], True, id="zeros"),
        pytest.param([[1.0, 1.0], [1e-8, 2.0]], True, id="upper-noise"),
        pytest.param([[1.0, -1e-8], [1.0, 2.0]], True, id="lower-noise"),
        pytest.param([[0.0, 1e9], [10.0, 0.0]], True, id="upper-noise-large"),
        pytest.param([[1.0, 1e-17], [3e-17, 1.0]], True, id="noise-only"),
        pytest.param([[1.0, 0.5], [0.5, 2.0]], False, id="symmetric"),
        pytest.param([[0.0, 1e-12], [1e-12, 0.0]], False, id="symmetric-small"),
        pytest.param([[1.0, 1.0], [1e-6, 2.0]], False, id="more-than-noise"),
        pytest.param([[1e9, 1.0], [2.0, 0.0]], False, id="large-diagonal"),
        pytest.param([[1.0, 1e-9], [2e-9, 0.0]], False, id="large-diagonal-normalized"),
        pytest.param([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]], False, id="cyclic"),
        pytest.param(
            [[0.0, 1e-8, 0.0], [0.0, 0.0, 1e-8], [1e-8, 0.0, 0.0]], False, id="cyclic-small"
        ),
    ],
)
def test_is_triangular(matrix: list[list[float]], expected: bool) -> None:
    assert _is_triangular(np.array(matrix)) is expected
