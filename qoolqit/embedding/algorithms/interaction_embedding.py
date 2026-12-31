"""Interaction embedding: fit node coordinates to an interaction matrix with scipy.optimize."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.optimize import minimize
from scipy.spatial.distance import cdist

from qoolqit._rng import _check_seed
from qoolqit.embedding.algorithms._matrices import nearly_equal
from qoolqit.embedding.base_embedder import EmbedderConfig


@dataclass
class InteractionEmbedderConfig(EmbedderConfig):
    """Configuration parameters for the interaction embedding.

    Explicit initial positions, one (x, y) row per node:

    ```python
    import numpy as np
    from qoolqit.embedding import InteractionEmbedderConfig

    x0 = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    config = InteractionEmbedderConfig(x0=x0)
    ```

    Random initial positions from a seeded generator:

    ```python
    import numpy as np
    from qoolqit.embedding import InteractionEmbedderConfig

    config = InteractionEmbedderConfig(rng=np.random.default_rng(3083257284))
    ```

    Attributes:
        method: optimization method passed to `scipy.optimize.minimize`.
        maxiter: maximum number of optimizer iterations.
        tol: tolerance for termination.
        x0: initial node positions, of shape (N, 2) for an N x N matrix, or flattened to (2N,).
            If None, positions are drawn uniformly in [0, 1) by `rng`.
        seed: deprecated, use `rng` instead, which gives the same results.
        rng: random generator that draws the initial positions, ignored if `x0` is set.
            When None, a new [`numpy.random.Generator`][numpy.random.Generator] is
            created using entropy from the operating system. Types other than
            `numpy.random.Generator`, like an integer seed, are passed to
            [`numpy.random.default_rng`][numpy.random.default_rng] to instantiate a
            `Generator`. The embedder passes a copy of the config, so a `Generator`
            does not advance: embedding twice with the same config gives the same result.
    """

    method: str = "Nelder-Mead"
    maxiter: int = 200000
    tol: float = 1e-8
    x0: np.ndarray | None = None
    seed: int | None = None
    rng: np.random.Generator | int | None = None

    def __post_init__(self) -> None:
        """Warn that `seed` is deprecated if it is set."""
        _check_seed(self.seed, self.rng, stacklevel=3)  # 3: through `__init__`

    def dict(self) -> dict:
        """Returns the arguments of `interaction_embedding`, passing `seed` as `rng`.

        Raises:
            TypeError: if both `seed` and `rng` are set.
        """
        # `seed` may be set after construction. The warning then points to the embedder,
        # inside `qoolqit`, so Python hides it by default (pytest and `-W default` show it).
        # TODO: on Python >= 3.12, pass `skip_file_prefixes` to `warnings.warn` instead
        # of `stacklevel`, so that the warning points to the user's code.
        _check_seed(self.seed, self.rng, stacklevel=2)
        params = super().dict()
        seed = params.pop("seed")
        if seed is not None:
            params["rng"] = seed  # `rng` gives the same results
        return params


def interaction_embedding(
    matrix: np.ndarray,
    *,
    method: str = "Nelder-Mead",
    x0: np.ndarray | None = None,
    maxiter: int = 200000,
    tol: float = 1e-8,
    rng: np.random.Generator | int | None = None,
) -> npt.NDArray[np.float64]:
    """Embed a matrix into the interaction term of the Rydberg analog model.

    Finds node coordinates whose interactions 1/rᵢⱼ⁶ best approximate the
    off-diagonal entries of `matrix`, using `scipy.optimize.minimize`.

    Args:
        matrix: symmetric N x N target matrix to embed.
        method: optimization method passed to `scipy.optimize.minimize`.
        x0: initial node positions, of shape (N, 2) or flattened to (2N,).
            If None, positions are drawn uniformly in [0, 1) by `rng`.
        maxiter: maximum number of optimizer iterations.
        tol: tolerance for termination.
        rng: random generator that draws the initial positions, ignored if `x0` is set.
            When None, a new [`numpy.random.Generator`][numpy.random.Generator] is
            created using entropy from the operating system. Types other than
            `numpy.random.Generator`, like an integer seed, are passed to
            [`numpy.random.default_rng`][numpy.random.default_rng] to instantiate a
            `Generator`.

    Returns:
        The (N, 2) node coordinates, centered on their median.

    Raises:
        ValueError: if `matrix` is not symmetric.
    """
    matrix = np.asarray(matrix, dtype=np.float64)
    if not nearly_equal(matrix, matrix.T):
        raise ValueError("Data must be a symmetric matrix.")

    def cost_function(new_coords: np.ndarray) -> float:
        """Distance between the matrix and the interaction 1/r⁶."""
        new_coords = np.reshape(new_coords, (len(matrix), 2))
        squared_dist: npt.NDArray[np.float64] = cdist(new_coords, new_coords, metric="sqeuclidean")
        np.fill_diagonal(squared_dist, np.inf)  # 1/inf = 0: no self-interaction
        interactions = 1.0 / (squared_dist * squared_dist * squared_dist)
        return np.linalg.norm(matrix - interactions)

    if x0 is None:
        x0 = np.random.default_rng(rng).random(len(matrix) * 2)

    x0 = np.asarray(x0, dtype=float).flatten()

    res = minimize(
        cost_function,
        x0,
        method=method,
        tol=tol,
        options={"maxiter": maxiter},
    )

    coords = np.reshape(res.x, (len(matrix), 2))

    centered_coords: npt.NDArray[np.float64] = coords - np.median(coords, axis=0)
    return centered_coords
