from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from qoolqit.embedding.base_embedder import EmbedderConfig
from qoolqit.embedding.graph_embedder import GraphEmbedder, GraphToGraphEmbedder
from qoolqit.embedding.matrix_embedder import MatrixToGraphEmbedder
from qoolqit.graphs import DataGraph


def test_custom_embedders() -> None:

    def some_embedding_algo(
        data: np.ndarray,
        param1: float,  # noqa: ARG001 (matches the config fields below)
    ) -> np.ndarray:
        return np.zeros((len(data), 2))

    # Config does not inherit from EmbedderConfig
    @dataclass
    class WrongTypeConfig:
        param1: float = 1.0

    with pytest.raises(TypeError, match="inheriting from EmbedderConfig"):
        GraphToGraphEmbedder(some_embedding_algo, WrongTypeConfig())  # type: ignore[type-var]

    # Config params don't match algo params
    @dataclass
    class WrongParamConfig(EmbedderConfig):
        param2: float = 1.0

    with pytest.raises(
        TypeError,
        match="Config WrongParamConfig is not compatible with the algorithm some_embedding_algo, "
        "as not all configuration fields correspond to keyword arguments in the algorithm",
    ):
        GraphToGraphEmbedder(some_embedding_algo, WrongParamConfig())

    # Embedding function returns unexpected data
    @dataclass
    class SomeConfig(EmbedderConfig):
        param1: float = 1.0

    def some_wrong_embedding_algo(_data: np.ndarray, param1: float) -> float:
        return param1  # Not an array

    embedder_g2g = GraphToGraphEmbedder(some_wrong_embedding_algo, SomeConfig())
    graph = DataGraph.random_er(5, 0.5)
    with pytest.raises(TypeError, match="to return a numpy array of coordinates"):
        embedder_g2g.embed(graph)

    embedder_m2g = MatrixToGraphEmbedder(some_wrong_embedding_algo, SomeConfig())
    matrix = np.random.default_rng().random((5, 5))
    matrix = matrix + matrix.T
    with pytest.raises(TypeError, match="to return a numpy array of coordinates"):
        embedder_m2g.embed(DataGraph.from_matrix(matrix))


@pytest.mark.parametrize(
    "data, error, match",
    [
        (np.ones(3), ValueError, "Data must be a 2D matrix"),
        (np.array([[0.0, 1.0], [2.0, 0.0]]), ValueError, "Data must be a symmetric matrix"),
        ([[0.0, 1.0], [1.0, 0.0]], TypeError, "requires data of type DataGraph"),
    ],
)
def test_matrix_to_graph_embedder_invalid_input(
    data: object, error: type[Exception], match: str
) -> None:
    embedder = MatrixToGraphEmbedder(lambda data: data, EmbedderConfig())
    with pytest.raises(error, match=match):
        embedder.embed(data)  # type: ignore[arg-type]


def test_embed_passes_config_to_algorithm() -> None:
    @dataclass
    class SomeConfig(EmbedderConfig):
        param1: float = 1.0

    received = []

    def some_embedding_algo(data: np.ndarray, param1: float) -> np.ndarray:
        received.append(param1)
        return np.zeros((len(data), 2))

    embedder = GraphToGraphEmbedder(some_embedding_algo, SomeConfig(param1=2.0))
    embedder.embed(DataGraph())
    assert received == [2.0]


def test_embed_returns_a_copy_of_the_graph_with_coords() -> None:
    graph = DataGraph()
    graph.add_nodes_from(["c", "a", "b"])
    graph.add_edges_from([("c", "a"), ("a", "b")])
    graph.edge_weights = {("c", "a"): 0.5, ("a", "b"): 2.0}
    received = []

    def some_embedding_algo(matrix: np.ndarray) -> np.ndarray:
        received.append(matrix)
        return np.arange(6.0).reshape(3, 2)

    embedded = GraphToGraphEmbedder(some_embedding_algo, EmbedderConfig()).embed(graph)

    np.testing.assert_array_equal(received[0], graph.to_matrix())
    assert list(embedded.nodes) == ["c", "a", "b"]
    assert embedded.edge_weights == graph.edge_weights
    assert embedded.coords == {"c": [0.0, 1.0], "a": [2.0, 3.0], "b": [4.0, 5.0]}
    assert not graph.has_coords


def test_embed_returns_a_graph_with_coords_for_a_matrix() -> None:
    matrix = np.array([[1.0, 0.5, 0.0], [0.5, 0.0, 2.0], [0.0, 2.0, 3.0]])
    coords = np.arange(6.0).reshape(3, 2)
    embedder = MatrixToGraphEmbedder(lambda _: coords, EmbedderConfig())
    with pytest.warns(DeprecationWarning, match="Passing a matrix to `embed`"):
        embedded = embedder.embed(matrix)
    assert not embedded.edges
    np.testing.assert_array_equal(embedded.coords_array, coords)


class AnyInputEmbedder(GraphEmbedder[EmbedderConfig]):
    def validate_input(self, data: object) -> None:
        pass


def test_embed_rejects_coords_that_are_not_2d() -> None:
    def flat_coords_algo(matrix: np.ndarray) -> np.ndarray:
        return np.zeros(len(matrix))

    embedder = AnyInputEmbedder(flat_coords_algo, EmbedderConfig())
    with pytest.raises(ValueError, match="one row of coordinates per node"):
        embedder.embed(DataGraph.from_nodes(range(3)))


@pytest.mark.parametrize("extra_rows", [-1, 1])
def test_embed_rejects_coords_with_the_wrong_number_of_rows(extra_rows: int) -> None:
    def wrong_rows_algo(matrix: np.ndarray) -> np.ndarray:
        return np.zeros((len(matrix) + extra_rows, 2))

    embedder = AnyInputEmbedder(wrong_rows_algo, EmbedderConfig())
    with pytest.raises(ValueError, match=r"one row of coordinates per node \(3\)"):
        embedder.embed(DataGraph.from_nodes(range(3)))
