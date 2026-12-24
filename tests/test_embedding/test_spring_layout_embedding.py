from __future__ import annotations

import numpy as np
import pytest
from scipy.spatial.distance import pdist, squareform

from qoolqit.embedding import SpringLayoutConfig, SpringLayoutEmbedder
from qoolqit.embedding.algorithms.spring_layout_embedding import spring_layout_embedding
from qoolqit.graphs import DataGraph


@pytest.mark.parametrize("n_qubits", [3, 5, 10])
def test_spring_layout_embedding(n_qubits: int) -> None:

    graph = DataGraph.random_er(n=n_qubits, p=0.2)
    assert not graph.has_coords
    embedder = SpringLayoutEmbedder()
    embedded_graph = embedder.embed(graph)

    assert embedded_graph.has_coords

    embedded_graph_2 = embedder.embed(graph)
    coords_1 = embedded_graph.coords_array
    coords_2 = embedded_graph_2.coords_array

    assert not np.array_equal(coords_1, coords_2)

    matrix = np.random.default_rng().random((n_qubits, n_qubits))
    with pytest.raises(TypeError, match="requires data of type DataGraph"):
        embedder.embed(matrix)


@pytest.mark.parametrize(
    "coords",
    [
        [[-0.5, 0.0], [0.5, 0.0], [-2.0, 2.0]],
        [
            [0.8468, 1.2528],
            [-0.4905, -0.2855],
            [-0.9455, -0.9925],
            [-1.6275, 1.2430],
            [2.1791, 0.2225],
        ],
        [[np.cos(theta), np.sin(theta)] for theta in np.linspace(0, 2 * np.pi, 8, endpoint=False)],
    ],
)
def test_spring_layout_positions(coords: list | np.ndarray) -> None:
    # weights are set to 1/r^6, where r is the pairwise distance
    expected_interactions = squareform(1 / pdist(coords) ** 6)
    expected_distances = squareform(pdist(coords))

    # embed the interactions
    threshold = 1e-4
    iterations = 500  # sufficiently high to do not stop before threshold
    # A force-directed layout can converge to a local minimum, depending on the random
    # start: this seed converges to the expected positions in all three cases.
    embedded_coords = spring_layout_embedding(
        expected_interactions, iterations=iterations, threshold=threshold, rng=1932091019
    )
    embedded_distances = squareform(pdist(embedded_coords))

    # compare the embedded/expected distance matrices
    # spring_layout sets convergence criteria to |delta_pos| / nnodes < threshold
    expected_tolerance = threshold * len(coords)

    stress = np.linalg.norm(embedded_distances - expected_distances)
    np.testing.assert_allclose(stress, 0.0, atol=expected_tolerance, rtol=0.0)


def test_spring_layout_embedding_ignores_the_diagonal() -> None:
    matrix = np.array([[0.0, 1.0, 0.5], [1.0, 0.0, 0.2], [0.5, 0.2, 0.0]])
    with_node_weights = matrix + np.diag([-1.0, 2.0, -0.5])
    np.testing.assert_array_equal(
        spring_layout_embedding(with_node_weights, iterations=10, threshold=1e-4, rng=1),
        spring_layout_embedding(matrix, iterations=10, threshold=1e-4, rng=1),
    )


def test_spring_layout_embedding_rejects_negative_weights() -> None:
    matrix = np.array([[0.0, -1.0], [-1.0, 0.0]])
    with pytest.raises(ValueError, match="non-negative edge weights"):
        spring_layout_embedding(matrix, iterations=10, threshold=1e-4)


def test_spring_layout_embedder_on_an_empty_graph() -> None:
    assert SpringLayoutEmbedder().embed(DataGraph()).number_of_nodes() == 0


def test_spring_layout_embedding_reproducible_with_rng() -> None:
    matrix = DataGraph.random_er(6, 0.5, rng=4200345668).to_matrix()
    seed = 2654175578
    from_int = spring_layout_embedding(matrix, iterations=10, threshold=1e-4, rng=seed)
    from_generator = spring_layout_embedding(
        matrix, iterations=10, threshold=1e-4, rng=np.random.default_rng(seed)
    )
    np.testing.assert_array_equal(from_int, from_generator, strict=True)


def test_spring_layout_embedding_advances_the_generator() -> None:
    # The algorithm wraps the bit generator in a RandomState: drawing must advance `rng`.
    matrix = DataGraph.random_er(6, 0.5, rng=4200345668).to_matrix()
    rng = np.random.default_rng(3524448365)
    first = spring_layout_embedding(matrix, iterations=10, threshold=1e-4, rng=rng)
    second = spring_layout_embedding(matrix, iterations=10, threshold=1e-4, rng=rng)
    assert not np.array_equal(first, second)


def test_spring_layout_embedder_with_rng_in_config_is_reproducible() -> None:
    graph = DataGraph.random_er(6, 0.5, rng=4200345668)
    config = SpringLayoutConfig(iterations=10, rng=np.random.default_rng(1730699461))
    embedder = SpringLayoutEmbedder(config)
    np.testing.assert_array_equal(
        embedder.embed(graph).coords_array, embedder.embed(graph).coords_array, strict=True
    )
