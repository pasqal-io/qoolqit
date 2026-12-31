from __future__ import annotations

import networkx as nx
import numpy as np
import pytest
from scipy.spatial.distance import pdist, squareform
from torch_geometric.data import Data

from qoolqit.graphs import BaseGraph, DataGraph, random_coords, random_edge_list


@pytest.mark.parametrize("n_nodes", [5, 10, 50])
def test_basegraph_init(n_nodes: int) -> None:

    n_edges = 2 * n_nodes

    edge_list = random_edge_list(range(n_nodes), n_edges)
    graph = BaseGraph(edge_list)

    # Because a random edge list might leave one disconnected one
    actual_n_nodes = len(graph.nodes)

    max_n_edges = (1 / 2) * actual_n_nodes * (actual_n_nodes - 1)

    assert len(graph.edges) == n_edges
    assert len(graph.sorted_edges) == n_edges
    assert len(graph.sorted_edges) <= max_n_edges
    assert graph.sorted_edges == set(edge_list)
    assert not graph.has_coords

    with pytest.raises(AttributeError):
        graph.distances()

    with pytest.raises(AttributeError):
        graph.min_distance()

    with pytest.raises(AttributeError):
        graph.max_distance()

    no_coords_match = "Trying to compute distances for a graph without coordinates."

    with pytest.raises(AttributeError, match=no_coords_match):
        graph.interactions()

    with pytest.raises(AttributeError, match=no_coords_match):
        graph.interaction_matrix()

    with pytest.raises(AttributeError):
        graph.is_ud_graph()

    with pytest.raises(AttributeError):
        graph.ud_edges(radius=1.0)

    with pytest.raises(AttributeError):
        graph.set_ud_edges(radius=1.0)

    # Now we give the graph a random set of coordinates
    scale = ((actual_n_nodes**0.5) ** 0.5) / 2
    coords = random_coords(actual_n_nodes, scale)

    graph.coords = dict(zip(graph.nodes, coords, strict=True))

    assert graph.has_coords
    assert graph.max_distance() <= 2 * scale
    assert len(graph.ud_edges(radius=0.0)) == 0
    assert len(graph.ud_edges(radius=1.0)) >= 1
    assert len(graph.ud_edges(radius=10.0 * scale)) == max_n_edges


def test_empty_graph() -> None:
    graph = BaseGraph()
    assert len(graph.edges) == 0
    assert len(graph.sorted_edges) == 0

    assert graph.has_coords is False
    assert graph.coords == {}

    assert graph.has_node_weights is False
    assert graph.node_weights == {}

    assert graph.has_edge_weights is False
    assert graph.edge_weights == {}


def test_coords_update_missing_node() -> None:
    graph = BaseGraph.from_nodes([0, 1, 2])
    with pytest.raises(
        ValueError, match="Set of nodes in the given dictionary does not match the graph nodes"
    ):
        graph.coords = {0: (0.3, 0.4), 1: (0.5, 0.6)}


def test_coords_update_extra_node() -> None:
    graph = BaseGraph.from_nodes(["a", "b", "c"])
    with pytest.raises(
        ValueError, match="Set of nodes in the given dictionary does not match the graph nodes"
    ):
        graph.coords = {"a": (0.3, 0.4), "b": (0.5, 0.6), "c": (0.7, 0.8), "d": (0.9, 1.0)}


def test_node_coords_update() -> None:
    graph = BaseGraph.from_nodes([0, 1, 2])
    assert graph.has_coords is False

    # set new coordinates
    new_coords = {0: (0.3, 0.4), 1: (0.5, 0.6), 2: (0.7, 0.8)}
    graph.coords = new_coords
    assert graph.coords == new_coords

    # update coordinates for existing nodes
    graph.nodes[0]["pos"] = (0.9, 1.0)
    assert graph.coords == {0: (0.9, 1.0), 1: (0.5, 0.6), 2: (0.7, 0.8)}


def test_coords_array_follows_node_insertion_order() -> None:
    graph = BaseGraph.from_nodes(["b", "c", "a"])
    graph.coords = {"a": (0.5, 0.6), "b": (0.1, 0.2), "c": (0.3, 0.4)}
    expected = np.array([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]])
    np.testing.assert_array_equal(graph.coords_array, expected, strict=True)


def test_coords_array_without_coords() -> None:
    graph = BaseGraph.from_nodes([0, 1, 2])
    with pytest.raises(ValueError, match="graph without coordinates"):
        _ = graph.coords_array


def test_coords_array_of_an_empty_graph() -> None:
    np.testing.assert_array_equal(BaseGraph().coords_array, np.empty((0, 2)), strict=True)


def test_node_weights_update_missing_node() -> None:
    graph = BaseGraph.from_nodes([0, 1, 2])
    with pytest.raises(
        ValueError, match="Set of nodes in the given dictionary does not match the graph nodes"
    ):
        graph.node_weights = {0: 0.3, 1: 0.4}


def test_node_weights_update_extra_node() -> None:
    graph = BaseGraph.from_nodes(["a", "b", "c"])
    with pytest.raises(
        ValueError, match="Set of nodes in the given dictionary does not match the graph nodes"
    ):
        graph.node_weights = {"a": 0.3, "b": 0.4, "c": 0.5, "d": 0.6}


def test_node_weights_update() -> None:
    graph = BaseGraph.from_nodes([0, 1, 2])
    assert graph.has_node_weights is False

    # set new weights
    new_weights = {0: 0.3, 1: 0.4, 2: 0.5}
    graph.node_weights = new_weights
    assert graph.node_weights == new_weights

    # update weights for existing nodes
    graph.nodes[0]["weight"] = 0.9
    assert graph.node_weights == {0: 0.9, 1: 0.4, 2: 0.5}


def test_edge_weights_update_missing_edge() -> None:
    graph = BaseGraph([(0, 1), (1, 2), (2, 0)])
    with pytest.raises(
        ValueError, match="Set of edges in the given dictionary does not match the graph's edges"
    ):
        graph.edge_weights = {(0, 1): 0.3, (1, 2): 0.4}


def test_edge_weights_update_extra_edge() -> None:
    graph = BaseGraph([("a", "b"), ("b", "c"), ("c", "a")])
    with pytest.raises(
        ValueError, match="Set of edges in the given dictionary does not match the graph's edges"
    ):
        graph.edge_weights = {
            ("a", "b"): 0.3,
            ("b", "c"): 0.4,
            ("c", "a"): 0.5,
            ("b", "d"): 0.6,
        }


def test_edge_weights_update() -> None:
    graph = BaseGraph([(0, 1), (1, 2), (2, 0)])
    assert graph.has_edge_weights is False

    # set new weights
    new_weights = {(0, 1): 0.3, (1, 2): 0.4, (0, 2): 0.5}
    graph.edge_weights = new_weights
    assert graph.edge_weights == new_weights

    # update weights for existing edges
    graph.edges[0, 1]["weight"] = 0.9
    assert graph.edge_weights == {(0, 1): 0.9, (1, 2): 0.4, (0, 2): 0.5}


@pytest.mark.parametrize("n_nodes", [3, 8, 13])
def test_basegraph_interactions(n_nodes: int) -> None:

    rng = np.random.default_rng(0)
    coords_array = rng.uniform(-1, 1, size=(n_nodes, 2))
    graph = BaseGraph.from_coordinates(list(coords_array))
    assert graph.has_coords

    expected_interactions = {
        (i, j): np.linalg.norm(coords_array[i] - coords_array[j]) ** (-6)
        for i in range(n_nodes)
        for j in range(i + 1, n_nodes)
    }
    expected_interaction_matrix = squareform(1 / pdist(coords_array) ** 6)

    interactions = graph.interactions()
    assert isinstance(interactions, dict)
    for (u, v), interaction in expected_interactions.items():
        np.testing.assert_allclose(interactions[(u, v)], interaction, atol=1e-8)

    np.testing.assert_allclose(graph.interaction_matrix(), expected_interaction_matrix, atol=1e-8)


def test_random_coords_reproducible_with_rng() -> None:
    seed = 3868599972
    side = 3.0
    coords = random_coords(20, side, rng=np.random.default_rng(seed))

    np.testing.assert_array_equal(
        coords, random_coords(20, side, rng=np.random.default_rng(seed)), strict=True
    )
    np.testing.assert_array_less(np.abs(coords), side / 2)


@pytest.mark.parametrize("n_nodes", [5, 10, 50])
def test_basegraph_constructors(n_nodes: int) -> None:
    rng = np.random.default_rng()
    scale = ((n_nodes**0.5) ** 0.5) / 2
    node_set = set(rng.integers(1, 1000, size=n_nodes).tolist())
    coords = dict(zip(node_set, random_coords(len(node_set), scale, rng=rng), strict=True))

    graph1 = BaseGraph.from_nodes(node_set)
    graph2 = BaseGraph.from_coordinates(coords)

    for graph in [graph1, graph2]:
        assert len(graph.edges) == 0
        assert len(graph.sorted_edges) == 0

    assert not graph1.has_coords
    assert graph2.has_coords

    # Set graph1 to have the same coordinates as graph2
    graph1.coords = coords
    random_edges = random_edge_list(node_set, k=5)

    graph1.add_edges_from(random_edges)
    graph2.add_edges_from(random_edges)

    for connected in [True, False, None]:
        assert np.isclose(graph1.min_distance(connected), graph2.min_distance(connected))
        assert np.isclose(graph1.max_distance(connected), graph2.max_distance(connected))

    radius = rng.uniform(0.0, 1.0)

    assert graph1.ud_edges(radius) == graph2.ud_edges(radius)

    # Rescale the coordinates of graph1 by a constant factor
    graph1.rescale_coords(scaling=0.5)

    for connected in [True, False, None]:
        assert np.isclose(graph1.min_distance(connected), 0.5 * graph2.min_distance(connected))
        assert np.isclose(graph1.max_distance(connected), 0.5 * graph2.max_distance(connected))

    assert len(graph1.ud_edges(radius)) >= len(graph2.ud_edges(radius))

    # Respace them so the minimum distance is equal to a constant factor
    graph1.rescale_coords(spacing=radius)
    assert np.isclose(graph1.min_distance(), radius)

    # Since we used the UD radius value, all edges in the UD set are
    # now expected to have exactly this minimum distance
    for edge in graph1.ud_edges(radius):
        assert np.isclose(graph2.distances()[edge], graph2.min_distance())

    # Reset our changes, and rescale again
    graph1.rescale_coords(spacing=graph2.min_distance())
    graph1.rescale_coords(scaling=0.5)

    # Reset edges in both graphs to be equal to their UD sets
    graph1.set_ud_edges(radius)
    graph2.set_ud_edges(radius)

    assert graph1.is_ud_graph()
    assert graph2.is_ud_graph()


def test_from_matrix() -> None:
    graph = BaseGraph.from_matrix(np.array([[1.0, 0.5, 0.0], [0.5, 0.0, -0.3], [0.0, -0.3, 2.0]]))
    assert graph.node_weights == {0: 1.0, 1: 0.0, 2: 2.0}
    assert graph.edge_weights == {(0, 1): 0.5, (1, 2): -0.3}


def test_from_matrix_with_a_zero_diagonal_has_no_node_weights() -> None:
    graph = BaseGraph.from_matrix(np.array([[0.0, 0.5], [0.5, 0.0]]))
    assert dict(graph.nodes(data=True)) == {0: {}, 1: {}}
    assert graph.edge_weights == {(0, 1): 0.5}


def test_from_matrix_keeps_a_small_diagonal() -> None:
    graph = BaseGraph.from_matrix(np.array([[1e-12, 0.5], [0.5, 0.0]]))
    assert graph.node_weights == {0: 1e-12, 1: 0.0}


def test_from_matrix_keeps_small_couplings() -> None:
    matrix = np.array([[0.0, 1e6, 1e-300], [1e6, 0.0, 0.0], [1e-300, 0.0, 0.0]])
    assert BaseGraph.from_matrix(matrix).edge_weights == {(0, 1): 1e6, (0, 2): 1e-300}


def test_from_matrix_returns_an_instance_of_the_class() -> None:
    assert type(DataGraph.from_matrix(np.eye(2))) is DataGraph


@pytest.mark.parametrize(
    "matrix",
    [
        pytest.param([[1.0, 0.0], [0.0, 2.0]], id="diagonal"),
        pytest.param([[0.0, 0.0], [0.0, 0.0]], id="zeros"),
        pytest.param([[2.0]], id="one-node"),
        pytest.param(np.zeros((0, 0)), id="no-nodes"),
        pytest.param([[0.0, -1.0], [-1.0 - 9e-8, 0.0]], id="noise"),
        pytest.param([[0.0, 1e-12], [1e-12 + 1e-20, 0.0]], id="noise-small"),
        pytest.param([[0.0, 1e9], [1e9 + 10.0, 0.0]], id="noise-large"),
        pytest.param([[0.0, 1e6, 1e-3], [1e6, 0.0, 2.0], [2e-3, 2.0, 0.0]], id="noise-huge-ratio"),
        pytest.param([[0.0, 1e9, 0.0], [1e9, 0.0, 1.0], [1e-7, 1.0, 0.0]], id="noise-below-a-zero"),
    ],
)
def test_from_matrix_reads_only_the_upper_triangle(matrix: list[list[float]] | np.ndarray) -> None:
    graph = BaseGraph.from_matrix(np.array(matrix))
    np.testing.assert_array_equal(np.triu(graph.to_matrix()), np.triu(matrix))
    assert graph.number_of_edges() == np.count_nonzero(np.triu(matrix, k=1))


@pytest.mark.parametrize("dtype", [int, np.float32, object])
def test_from_matrix_converts_the_weights_to_float(dtype: type) -> None:
    graph = BaseGraph.from_matrix(np.array([[1, 2], [2, 0]], dtype=dtype))
    weights = [*graph.node_weights.values(), *graph.edge_weights.values()]
    assert weights == [1.0, 0.0, 2.0]
    assert all(type(weight) is float for weight in weights)


def test_from_matrix_does_not_modify_its_input() -> None:
    matrix = np.array([[1.0, 0.5], [0.5, 2.0]])
    copy = matrix.copy()
    BaseGraph.from_matrix(matrix)
    np.testing.assert_array_equal(matrix, copy)


@pytest.mark.parametrize(
    "matrix",
    [
        pytest.param([[0.0, 1.0], [2.0, 0.0]], id="different"),
        pytest.param([[0.0, 1.0], [-1.0, 0.0]], id="opposite-signs"),
        pytest.param([[0.0, 1e-12], [2e-12, 0.0]], id="different-small"),
        pytest.param([[0.0, 1.0], [1.0 + 1.2e-7, 0.0]], id="more-than-noise"),
        pytest.param([[1e9, 1.0], [2.0, 0.0]], id="large-diagonal"),
        pytest.param([[1.0, 1e-9], [2e-9, 0.0]], id="large-diagonal-normalized"),
        pytest.param([[1.0, 1e-17], [3e-17, 1.0]], id="noise-only"),
        pytest.param([[1.0, 0.5], [0.0, 2.0]], id="upper-triangular"),
        pytest.param([[1.0, 0.0], [0.5, 2.0]], id="lower-triangular"),
    ],
)
def test_from_matrix_rejects_a_non_symmetric_matrix(matrix: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="Matrix must be symmetric"):
        BaseGraph.from_matrix(np.array(matrix))


@pytest.mark.parametrize("shape", [(3,), (1, 3)])
def test_from_matrix_rejects_a_non_square_matrix(shape: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="Expected a 2D square matrix, got an array of shape"):
        BaseGraph.from_matrix(np.ones(shape))


@pytest.mark.parametrize("value", [np.inf, -np.inf, np.nan])
@pytest.mark.parametrize("index", [(0, 0), (0, 1)])
def test_from_matrix_rejects_non_finite_entries(value: float, index: tuple[int, int]) -> None:
    matrix = np.zeros((2, 2))
    matrix[index] = value
    with pytest.raises(ValueError, match="must not have infinite or NaN entries"):
        BaseGraph.from_matrix(matrix)


@pytest.mark.parametrize("n_nodes", [5, 10, 50])
def test_to_matrix_unweighted(n_nodes: int) -> None:
    graph = BaseGraph.from_nodes(range(n_nodes))
    graph.add_edges_from(random_edge_list(range(n_nodes), k=2 * n_nodes))
    assert not graph.has_node_weights
    assert not graph.has_edge_weights

    matrix = graph.to_matrix()

    np.testing.assert_equal(matrix, matrix.T)
    np.testing.assert_equal(np.diag(matrix), np.zeros(n_nodes))

    for i, j in graph.sorted_edges:
        assert matrix[i, j] == 1.0
        assert matrix[j, i] == 1.0

    non_edges = graph.all_node_pairs - graph.sorted_edges
    for i, j in non_edges:
        assert matrix[i, j] == 0.0
        assert matrix[j, i] == 0.0


@pytest.mark.parametrize("n_nodes", [5, 10, 50])
def test_to_matrix_weighted(n_nodes: int) -> None:
    graph = BaseGraph.from_nodes(range(n_nodes))
    graph.add_edges_from(random_edge_list(range(n_nodes), k=2 * n_nodes))
    rng = np.random.default_rng()
    graph.node_weights = {i: rng.random() for i in graph.nodes}
    graph.edge_weights = {e: rng.random() for e in graph.sorted_edges}

    matrix = graph.to_matrix()

    np.testing.assert_equal(matrix, matrix.T)
    np.testing.assert_allclose(np.diag(matrix), list(graph.node_weights.values()))

    for (i, j), weight in graph.edge_weights.items():
        assert matrix[i, j] == weight
        assert matrix[j, i] == weight


@pytest.mark.parametrize("n_nodes", [3, 7, 21])
@pytest.mark.parametrize("seed", [12345, 5481], ids=[f"seed{i}" for i in range(2)])
def test_to_matrix_roundtrip(n_nodes: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    matrix = rng.normal(0, 1, size=(n_nodes, n_nodes))
    # zero out some elements for testing
    rows, cols = rng.integers(n_nodes, size=3), rng.integers(n_nodes, size=3)
    matrix[rows, cols] = 0.0
    matrix[cols, rows] = 0.0
    matrix += matrix.T

    graph = BaseGraph.from_matrix(matrix)
    np.testing.assert_allclose(graph.to_matrix(), matrix, atol=1e-8)


def test_edge_weights_accepts_either_orientation() -> None:
    # Regression test for #447: setting edge_weights should not depend on
    # knowing which of (u, v) / (v, u) the graph happens to report internally.
    graph = BaseGraph()
    graph.add_edges_from([(0, 1), (1, 2), (2, 0)])

    graph.edge_weights = {(0, 1): 0.3, (1, 2): 0.4, (2, 0): 0.5}

    assert graph.edge_weights == {(0, 1): 0.3, (0, 2): 0.5, (1, 2): 0.4}


def test_to_matrix_custom_node_labels_and_none_weights() -> None:
    # Ensure `to_matrix()` respects `self.nodes` ordering and handles None weights.
    # Also ensures it works with non-0..N-1 node labels.
    graph = BaseGraph.from_nodes(["b", "a", "c"])  # preserve explicit order
    graph.add_edges_from([("b", "a"), ("a", "c")])

    # Mix of real weights and None
    graph.node_weights = {"b": 2.0, "a": None, "c": -3.0}
    # NOTE: order is not guaranteed because BaseGraph maintains arbitrarily sorted edges
    graph.edge_weights = {("a", "b"): None, ("a", "c"): 0.25}

    matrix = graph.to_matrix()
    expected = np.array(
        [
            [2.0, 1.0, 0.0],
            [1.0, 0.0, 0.25],
            [0.0, 0.25, -3.0],
        ],
    )
    np.testing.assert_equal(matrix, expected)


@pytest.mark.parametrize("wrong_input", ["hello", Data()])
def test_from_nx_wrong_input(wrong_input: object) -> None:
    with pytest.raises(TypeError, match="Input must be a networkx Graph"):
        BaseGraph.from_nx(wrong_input)


@pytest.mark.parametrize("wrong_node_attr", [{"hello": 1.0}, {"pos": (1.0, 1.0), "world": 3.0}])
def test_from_wrong_node_attrs_name(wrong_node_attr: dict[str, object]) -> None:
    G = nx.Graph()
    G.add_node(0, **wrong_node_attr)
    G.add_node(1, **wrong_node_attr)
    with pytest.raises(ValueError, match="not allowed in node attributes"):
        BaseGraph.from_nx(G)


@pytest.mark.parametrize("wrong_edge_attr", [{"hello": 1.0}, {"weight": (1.0, 1.0), "world": 3.0}])
def test_from_wrong_edge_attrs_name(wrong_edge_attr: dict[str, object]) -> None:
    G = nx.Graph()
    G.add_edge(0, 1, **wrong_edge_attr)
    G.add_edge(1, 2, **wrong_edge_attr)
    with pytest.raises(ValueError, match="not allowed in edge attributes"):
        BaseGraph.from_nx(G)


def test_from_nx() -> None:
    """Test importing a NetworkX graph without any weights or positions."""
    G = nx.triangular_lattice_graph(1, 2, with_positions=False)
    g = BaseGraph.from_nx(G)

    # Check whether we copied nodes and edges correctly
    assert set(g.nodes) == set(range(4))
    assert set(g.edges) == {(0, 1), (0, 2), (1, 2), (1, 3), (2, 3)}

    # Check whether the coords exist and are all None
    assert all(v is None for v in g.coords.values())
    assert all(v is None for v in g.node_weights.values())
    assert all(v is None for v in g.edge_weights.values())


def test_from_nx_with_weights_and_pos() -> None:
    """Test importing a NetworkX graph that has node/edge weights and positions."""
    G = nx.Graph()

    G.add_node(0, weight=1.0, pos=(0.0, 0.0))
    G.add_node(1, weight=2.0, pos=(1.0, 0.0))
    G.add_node(2, weight=3.0, pos=(0.5, 1.0))

    G.add_edge(0, 1, weight=0.1)
    G.add_edge(1, 2, weight=0.2)
    G.add_edge(2, 0, weight=0.3)

    g = BaseGraph.from_nx(G)

    assert set(g.nodes) == {0, 1, 2}
    assert set(g.edges) == {(0, 1), (1, 2), (0, 2)}

    assert g.node_weights == {0: 1.0, 1: 2.0, 2: 3.0}
    assert g.edge_weights == {(0, 1): 0.1, (1, 2): 0.2, (0, 2): 0.3}

    assert g.coords == {
        0: (0.0, 0.0),
        1: (1.0, 0.0),
        2: (0.5, 1.0),
    }


def test_from_nx_not_all_node_weights() -> None:
    G = nx.Graph()
    G.add_node(0, weight=1.0)
    G.add_node(1)  # missing weight
    G.add_edge(0, 1, weight=0.5)

    with pytest.raises(ValueError, match="Node attribute `weight` must be defined for all nodes"):
        BaseGraph.from_nx(G)


def test_from_nx_not_all_edges_weights() -> None:
    G = nx.Graph()
    G.add_node(0, weight=1.0)
    G.add_node(1, weight=2.0)
    G.add_node(2, weight=2.0)
    G.add_edge(0, 1, weight=0.5)
    G.add_edge(0, 2)  # missing weight

    with pytest.raises(ValueError, match="Edge attribute `weight` must be defined for all edges"):
        BaseGraph.from_nx(G)


def test_from_nx_not_all_pos() -> None:
    G = nx.Graph()
    G.add_node(0, pos=(1.0, 0))
    G.add_node(1)  # missing pos
    G.add_edge(0, 1, weight=0.5)

    with pytest.raises(ValueError, match="Node attribute `pos` must be defined for all nodes"):
        BaseGraph.from_nx(G)


@pytest.mark.parametrize("wrong_node_weight", ["hello", [1, 2, 3], 2j])
def test_from_nx_wrong_node_weight(wrong_node_weight: object) -> None:
    """Test that non-numeric node weights raise TypeError."""
    G = nx.Graph()
    G.add_node(0, weight=wrong_node_weight)
    G.add_node(1, weight=3.0)
    G.add_edge(0, 1, weight=0.5)

    with pytest.raises(
        TypeError,
        match="In node 0 the `weight` attribute must be a real number",
    ):
        BaseGraph.from_nx(G)


@pytest.mark.parametrize("wrong_edge_weight", ["hello", [1, 2, 3], 2j])
def test_from_nx_edge_weight_type(wrong_edge_weight: object) -> None:
    """Test that non-numeric node weights raise TypeError."""
    G = nx.Graph()
    G.add_node(0, weight=1.0)
    G.add_node(1, weight=2.0)
    G.add_edge(0, 1, weight=wrong_edge_weight)
    G.add_edge(1, 0)

    with pytest.raises(
        TypeError,
        match=r"In edge \(0, 1\), the attribute `weight` must be a real number",
    ):
        BaseGraph.from_nx(G)


@pytest.mark.parametrize(
    "wrong_node_pos", ["hello", ("hello", "world"), (1.0, 2.0, 3.0), (1.0, 2.0j)]
)
def test_from_nx_wrong_pos_attr(wrong_node_pos: object) -> None:
    """Test that non-tuple/list positions raise TypeError."""
    G = nx.Graph()
    G.add_node(0, weight=1.0, pos=wrong_node_pos)
    G.add_node(1, weight=2.0, pos=(1.0, 1.0))
    G.add_edge(0, 1, weight=0.5)

    with pytest.raises(
        TypeError,
        match="In node 0 the `pos` attribute must be a 2D tuple/list of real numbers",
    ):
        BaseGraph.from_nx(G)
