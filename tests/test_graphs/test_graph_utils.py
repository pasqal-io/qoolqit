from __future__ import annotations

import numpy as np
import pytest

from qoolqit.graphs.utils import _is_symmetric


@pytest.mark.parametrize(
    "matrix, expected",
    [
        pytest.param([[1.0, 0.5], [0.5, 2.0]], True, id="symmetric"),
        pytest.param([[-1.0, -0.5], [-0.5, 0.0]], True, id="negative"),
        pytest.param([[0.0, 1e-12], [1e-12, 0.0]], True, id="small"),
        pytest.param([[1.0, 0.0], [0.0, 2.0]], True, id="diagonal"),
        pytest.param([[0.0, 0.0], [0.0, 0.0]], True, id="zeros"),
        pytest.param([[2.0]], True, id="one-node"),
        pytest.param(np.zeros((0, 0)), True, id="no-nodes"),
        pytest.param([[0.0, 1.0], [1.0 + 1e-8, 0.0]], True, id="noise"),
        pytest.param([[0.0, 1e-12], [1e-12 + 1e-20, 0.0]], True, id="noise-small"),
        pytest.param([[0.0, 1e9], [1e9 + 10.0, 0.0]], True, id="noise-large"),
        pytest.param(
            [[0.0, 1e6, 1e-3], [1e6, 0.0, 2.0], [2e-3, 2.0, 0.0]], True, id="noise-huge-ratio"
        ),
        pytest.param([[0.0, 1.0], [2.0, 0.0]], False, id="different"),
        pytest.param([[0.0, 1.0], [-1.0, 0.0]], False, id="opposite-signs"),
        pytest.param([[0.0, 1e-12], [2e-12, 0.0]], False, id="different-small"),
        pytest.param([[0.0, 1.0], [1.0 + 1e-6, 0.0]], False, id="more-than-noise"),
        pytest.param([[1e9, 1.0], [2.0, 0.0]], False, id="large-diagonal"),
        pytest.param([[1.0, 1e-9], [2e-9, 0.0]], False, id="large-diagonal-normalized"),
        pytest.param([[1.0, 1e-17], [3e-17, 1.0]], False, id="noise-only"),
        pytest.param([[1.0, 0.5], [0.0, 2.0]], False, id="upper-triangular"),
        pytest.param([[1.0, 0.0], [0.5, 2.0]], False, id="lower-triangular"),
    ],
)
def test_is_symmetric(matrix: list[list[float]] | np.ndarray, expected: bool) -> None:
    assert _is_symmetric(np.array(matrix)) is expected
