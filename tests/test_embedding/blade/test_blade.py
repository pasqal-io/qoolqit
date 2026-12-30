from __future__ import annotations

import warnings
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import scipy
import torch
from pulser.register.special_layouts import TriangularLatticeLayout

from qoolqit import AnalogDevice, DigitalAnalogDevice, MockDevice
from qoolqit.devices import Device
from qoolqit.embedding import Blade, BladeConfig
from qoolqit.embedding.algorithms.blade import blade as blade_module
from qoolqit.embedding.algorithms.blade._helpers import (
    distance_matrix_from_positions,
    interaction_matrix_from_positions,
    normalized_best_dist,
    normalized_interaction,
)
from qoolqit.embedding.algorithms.blade.blade import (
    _blade,
    _symmetric_interaction_matrix,
    update_positions,
)
from qoolqit.embedding.algorithms.blade.exceptions import (
    DistanceRatioException,
    DuplicatePositionsError,
)


@pytest.mark.parametrize(
    "max_distance_to_walk, expected_distance",
    [
        (np.inf, normalized_best_dist(1e-4)),
        (0, 1),
        (1, 3),
        (20, normalized_best_dist(1e-4)),
    ],
)
def test_update_positions_reaches_distance_limited_by_distance_to_walk(
    max_distance_to_walk: float, expected_distance: float
) -> None:
    qubo = np.array([[0, 1e-4], [0, 0]])
    qubo = qubo + qubo.T

    new_positions = update_positions(
        positions=np.array([[0, 0], [1, 0]]),
        target_interactions=qubo,
        max_distance_to_walk=max_distance_to_walk,
    )

    np.testing.assert_allclose(
        np.linalg.norm(new_positions[0] - new_positions[1]), expected_distance
    )


def test_max_dist_constraint() -> None:
    max_radial_dist = 0.1

    qubo = np.array([[0, 1], [0, 0]])
    qubo = qubo + qubo.T

    new_positions = update_positions(
        positions=np.array([[-0.5, 0], [0.5, 0]]),
        target_interactions=qubo,
        max_radius=max_radial_dist,
    )

    np.testing.assert_allclose(
        np.linalg.norm(new_positions[0] - new_positions[1]), 2 * max_radial_dist, rtol=1e-2
    )


def test_min_dist_constraint() -> None:
    qubo = np.array([[0, normalized_interaction(10 * np.sqrt(2))], [0, 0]])
    qubo = qubo + qubo.T

    new_positions = update_positions(
        positions=np.array([[-10, 0], [0, 10]]),
        target_interactions=qubo,
        min_dist=30,
    )

    np.testing.assert_allclose(np.linalg.norm(new_positions[0] - new_positions[1]), 30, rtol=1e-2)


def test_min_dist_constraint_limited() -> None:
    qubo = np.array([[0, normalized_interaction(1)], [0, 0]])
    qubo = qubo + qubo.T

    new_positions = update_positions(
        positions=np.array([[-1, 0], [1, 0]]),
        target_interactions=qubo,
        min_dist=10,
        max_distance_to_walk=(0, 2, 0),
    )

    expected_positions = np.array([[-3, 0], [3, 0]])
    np.testing.assert_allclose(new_positions, expected_positions)


def test_max_dist_constraint_limited() -> None:
    qubo = np.array([[0, normalized_interaction(1)], [0, 0]])
    qubo = qubo + qubo.T

    new_positions = update_positions(
        positions=np.array([[-10, 0], [10, 0]]),
        target_interactions=qubo,
        max_radius=1,
        max_distance_to_walk=(0, 0, 1),
    )

    expected_positions = np.array([[-9, 0], [9, 0]])
    np.testing.assert_allclose(new_positions, expected_positions)


def test_weight_differences_discrepancy() -> None:
    pairs_curr_dists = np.array([1.1, 50])
    pairs_curr_weights = normalized_interaction(pairs_curr_dists)

    pairs_target_dists = np.array([1, 45])
    pairs_target_weights = normalized_interaction(pairs_target_dists)

    pairs_weight_diffs = normalized_interaction(pairs_target_dists) - normalized_interaction(
        pairs_curr_dists
    )
    pairs_dist_diffs = pairs_target_dists - pairs_curr_dists

    assert pairs_weight_diffs[0] > 10 * pairs_weight_diffs[1]
    assert 10 * np.abs(pairs_dist_diffs[0]) < np.abs(pairs_dist_diffs[1])

    initial_positions = np.array([-pairs_curr_dists[0], 0, pairs_curr_dists[1]]).reshape(-1, 1)

    target_pairwise_distances = np.array(
        [
            [0, pairs_target_dists[0], np.sum(pairs_curr_dists)],
            [0, 0, pairs_target_dists[1]],
            [0, 0, 0],
        ]
    )

    target_interactions = normalized_interaction(target_pairwise_distances, fmt="triu")
    target_interactions += target_interactions.T

    for weight_relative_threshold in (0, 0.1, 0.9, 1):
        new_positions = update_positions(
            positions=initial_positions,
            target_interactions=target_interactions,
            weight_relative_threshold=weight_relative_threshold,
        )

        new_interactions = interaction_matrix_from_positions(new_positions)

        np.testing.assert_allclose(
            new_interactions[0, 1],
            weight_relative_threshold * pairs_curr_weights[0]
            + (1 - weight_relative_threshold) * pairs_target_weights[0],
        )
        np.testing.assert_allclose(new_interactions[1, 2], pairs_curr_weights[1], rtol=1e-2)


@pytest.fixture
def small_weight_difference_params() -> SimpleNamespace:
    pairs_curr_dists = np.array([1 + 1e-5, 3])
    pairs_curr_weights = normalized_interaction(pairs_curr_dists)

    pairs_target_dists = np.array([1, 3 + 1])
    pairs_target_weights = normalized_interaction(pairs_target_dists)

    pairs_weight_diffs = normalized_interaction(pairs_target_dists) - normalized_interaction(
        pairs_curr_dists
    )
    pairs_dist_diffs = pairs_target_dists - pairs_curr_dists

    expected_min_weight_diff_ratio = 1e1
    expected_min_temperature_ratio = 1e3

    weight_diff_ratio = np.abs(pairs_weight_diffs[1] / pairs_weight_diffs[0])
    temperature_ratio = np.abs(
        (pairs_dist_diffs[1] / pairs_weight_diffs[1])
        / (pairs_dist_diffs[0] / pairs_weight_diffs[0])
    )

    assert expected_min_weight_diff_ratio < weight_diff_ratio < 10 * expected_min_weight_diff_ratio
    assert expected_min_temperature_ratio < temperature_ratio < 10 * expected_min_temperature_ratio

    initial_positions = np.array([-pairs_curr_dists[0], 0, 1, 1 + pairs_curr_dists[1]]).reshape(
        -1, 1
    )
    current_pairwise_distances = np.triu(
        np.linalg.norm(
            initial_positions[np.newaxis, :, :] - initial_positions[:, np.newaxis, :], axis=-1
        ),
        k=1,
    )

    target_pairwise_distances = np.copy(current_pairwise_distances)
    target_pairwise_distances[0, 1] = pairs_target_dists[0]
    target_pairwise_distances[2, 3] = pairs_target_dists[1]

    target_interactions = normalized_interaction(target_pairwise_distances, fmt="triu")
    target_interactions += target_interactions.T

    return SimpleNamespace(
        initial_positions=initial_positions,
        target_interactions=target_interactions,
        pairs_curr_dists=pairs_curr_dists,
        pairs_curr_weights=pairs_curr_weights,
        pairs_target_dists=pairs_target_dists,
        pairs_target_weights=pairs_target_weights,
        weight_diff_ratio=weight_diff_ratio,
        pairs_dist_diffs=pairs_dist_diffs,
        pairs_weight_diffs=pairs_weight_diffs,
    )


def test_full_priority_on_small_weight_difference(
    small_weight_difference_params: SimpleNamespace,
) -> None:
    params = small_weight_difference_params
    weight_relative_threshold = 0

    new_positions = update_positions(
        positions=params.initial_positions,
        target_interactions=params.target_interactions,
        weight_relative_threshold=weight_relative_threshold,
        regulation_cursor=weight_relative_threshold,
    )

    new_interactions = interaction_matrix_from_positions(new_positions)

    np.testing.assert_allclose(
        new_interactions[0, 1],
        params.pairs_target_weights[0],
        err_msg=f"Error with {weight_relative_threshold=}",
    )
    second_pair_expected_progress = np.abs(params.weight_diff_ratio * params.pairs_dist_diffs[0])
    new_distances = np.linalg.norm(
        new_positions[np.newaxis, :, :] - new_positions[:, np.newaxis, :], axis=-1
    )
    np.testing.assert_allclose(
        new_distances[2, 3],
        params.pairs_curr_dists[1] * (1 - second_pair_expected_progress)
        + params.pairs_target_dists[1] * second_pair_expected_progress,
        rtol=2e-3,
    )


def test_partial_priority_on_small_weight_difference(
    small_weight_difference_params: SimpleNamespace,
) -> None:
    params = small_weight_difference_params
    weight_relative_threshold = 0.5

    new_positions = update_positions(
        positions=params.initial_positions,
        target_interactions=params.target_interactions,
        weight_relative_threshold=weight_relative_threshold,
        regulation_cursor=weight_relative_threshold,
    )

    new_interactions = interaction_matrix_from_positions(new_positions)

    np.testing.assert_allclose(
        new_interactions[0, 1],
        weight_relative_threshold * params.pairs_curr_weights[0]
        + (1 - weight_relative_threshold) * params.pairs_target_weights[0],
        err_msg=f"Error with {weight_relative_threshold=}",
    )
    np.testing.assert_allclose(
        np.log10(np.abs(new_interactions[2, 3] - params.pairs_curr_weights[1]))
        / np.log10(np.abs(params.pairs_weight_diffs[1])),
        2,
        atol=0.6,
    )


def test_cancelled_priority_on_small_weight_difference(
    small_weight_difference_params: SimpleNamespace,
) -> None:
    params = small_weight_difference_params
    weight_relative_threshold = 1

    new_positions = update_positions(
        positions=params.initial_positions,
        target_interactions=params.target_interactions,
        weight_relative_threshold=weight_relative_threshold,
        regulation_cursor=weight_relative_threshold,
    )

    new_interactions = interaction_matrix_from_positions(new_positions)

    np.testing.assert_allclose(new_interactions[0, 1], params.pairs_curr_weights[0])
    np.testing.assert_allclose(
        new_interactions[2, 3],
        params.pairs_curr_weights[1],
        err_msg=f"Error with {weight_relative_threshold=}",
    )


@pytest.mark.parametrize(
    "blade_kwargs, margin_factor",
    [
        (
            {
                "steps_per_round": 1000,
                "compute_regulation_cursor": lambda _progress: 0.1,
                "compute_max_distance_to_walk": lambda progress, max_radial_dist: (
                    max_radial_dist * (1 - np.sin(np.pi / 2 * progress))
                ),
                "dimensions": (2, 2),
            },
            1.7,
        ),
        (
            {
                "steps_per_round": 1000,
                "compute_regulation_cursor": lambda _progress: 0.1,
                "compute_max_distance_to_walk": lambda _progress, _max_radial_dist: np.inf,
                "dimensions": (2, 2),
            },
            1,
        ),
        (
            {},
            1,
        ),
    ],
)
def test_force_based_embedding(
    blade_kwargs: dict[str, Any],
    margin_factor: float,
) -> None:
    min_dist = 1
    max_dist = 2

    factor_dist_0_1 = 1 / 1.1
    factor_dist_2_3 = 1.2

    qubo = np.array(
        [
            [0, normalized_interaction(min_dist * factor_dist_0_1), 0, 0],
            [0, 0, 0, 0],
            [0, 0, 0, normalized_interaction(min_dist * factor_dist_2_3)],
            [0, 0, 0, 0],
        ]
    )

    positions = _blade(
        matrix=qubo,
        max_min_dist_ratio=max_dist / min_dist,
        starting_positions=np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]]) * max_dist / 3,
        **blade_kwargs,
    )

    distances = distance_matrix_from_positions(positions)
    new_min_dist = np.min(distances[np.triu_indices_from(distances, k=1)])
    new_max_dist = new_min_dist * (max_dist / min_dist)
    new_max_diameter_dist = 2 * new_max_dist

    unconnected_pairs = [(0, 2), (0, 3), (1, 2), (1, 3)]
    unconnected_distances = np.array(
        [np.linalg.norm(positions[i] - positions[j]) for i, j in unconnected_pairs]
    )
    assert np.all(unconnected_distances > new_max_diameter_dist - margin_factor * new_min_dist)
    assert np.all(unconnected_distances < new_max_diameter_dist)

    np.testing.assert_allclose(np.linalg.norm(positions[0] - positions[1]), new_min_dist)
    expected_dist = new_min_dist * factor_dist_2_3 / factor_dist_0_1
    np.testing.assert_allclose(np.linalg.norm(positions[2] - positions[3]), expected_dist, rtol=0.1)


def test_high_dimension_increase_after_equilibrium() -> None:
    qubo = np.array(
        [
            [0.0, 0.7, 0.3, 0.5, 0.4, 0.9, 0.9, 0.7, 0.9, 0.8],
            [0.0, 0.0, 0.7, 0.4, 0.8, 0.4, 0.8, 1.0, 0.5, 0.8],
            [0.0, 0.0, 0.0, 0.7, 0.5, 0.8, 0.0, 0.8, 0.7, 1.0],
            [0.0, 0.0, 0.0, 0.0, 0.7, 0.0, 0.1, 0.9, 0.2, 0.6],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.7, 0.2, 0.4, 0.7, 0.4],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 0.9, 0.4, 0.8],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.4, 0.3],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.7, 0.6],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.6],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        ]
    )
    _blade(qubo, dimensions=(2, 2, 10), steps_per_round=100)


def test_initial_positions_with_fewer_dimensions_than_starting_dimensions() -> None:
    expected_distances = np.array(
        [
            [0, 1, np.sqrt(2), 1],
            [0, 0, 1, np.sqrt(2)],
            [0, 0, 0, 1],
            [0, 0, 0, 0],
        ]
    )

    expected_interactions = np.triu(normalized_interaction(expected_distances), k=1)

    starting_positions = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]])
    positions = _blade(
        expected_interactions,
        starting_positions=starting_positions,
        dimensions=(starting_positions.shape[1] + 2, 2),
    )

    output_distances = np.triu(
        scipy.spatial.distance.squareform(scipy.spatial.distance.pdist(positions)), k=1
    )

    np.testing.assert_allclose(output_distances, expected_distances, rtol=1e-4)


def test_important_edge_tiny_temperature_does_not_fly_away() -> None:
    positions = np.array([[-0.1], [0], [10], [15]])
    pairs_walks = [1e-15, 10]
    desired_equivalent_positions = np.array(
        [positions[0] + pairs_walks[0], [0], [10], positions[3] + pairs_walks[1]]
    )

    current_interactions = interaction_matrix_from_positions(positions)
    desired_interactions = interaction_matrix_from_positions(desired_equivalent_positions)
    interaction_differences = np.abs(desired_interactions - current_interactions)

    assert interaction_differences[0, 1] < 1e-3 * interaction_differences[2, 3]
    assert (
        interaction_differences[0, 1] / pairs_walks[0]
        > 1e3 * interaction_differences[2, 3] / pairs_walks[1]
    )

    target_interactions = np.copy(current_interactions)
    target_interactions[0, 1] = desired_interactions[0, 1]
    target_interactions[2, 3] = desired_interactions[2, 3]

    output_positions = update_positions(
        positions=positions,
        target_interactions=target_interactions + target_interactions.T,
        weight_relative_threshold=0.1,
        regulation_cursor=current_interactions[0, 1] * 2,
    )

    expected_interactions = np.copy(target_interactions)
    expected_interactions[0, 1] = current_interactions[0, 1]

    output_interactions = interaction_matrix_from_positions(output_positions)

    assert (
        np.abs(np.log10(output_interactions[2, 3] / target_interactions[2, 3]))
        - np.abs(np.log10(current_interactions[2, 3] / target_interactions[2, 3]))
        < -0.9
    )
    np.testing.assert_allclose(
        np.abs(
            np.abs(positions[0] - positions[1]) / np.abs(output_positions[0] - output_positions[1])
        ),
        1,
    )


def test_drawing() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    qubo = np.array([[0, normalized_interaction(1)], [0, 0]])
    qubo = qubo + qubo.T

    plt.close("all")
    assert len(plt.get_fignums()) == 0

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="FigureCanvasAgg is non-interactive, and thus cannot be shown",
            category=UserWarning,
        )
        update_positions(
            positions=np.array([[-10, 0], [10, 0]]),
            target_interactions=qubo,
            max_radius=1,
            max_distance_to_walk=(0, 0, 1),
            draw_step=True,
        )
    assert len(plt.get_fignums()) > 0
    plt.close("all")


@pytest.mark.parametrize("use_torch", [False, True], ids=["numpy", "torch"])
def test_simple_positions(use_torch: bool) -> None:
    qubo = np.array(
        [
            [0, 2],
            [0, 0],
        ]
    )
    matrix = torch.from_numpy(qubo) if use_torch else qubo
    positions = _blade(matrix, dimensions=(2, 2), steps_per_round=100)
    assert isinstance(positions, np.ndarray)
    distances = np.triu(
        np.linalg.norm(positions[np.newaxis, :, :] - positions[:, np.newaxis, :], axis=-1), k=1
    )

    expected_distances = np.array([[0, 2 ** (-1 / 6)], [0, 0]])
    np.testing.assert_allclose(distances, expected_distances)


@pytest.mark.parametrize(
    "device, expected_max_min_ratio",
    [(AnalogDevice(), 7.6), (DigitalAnalogDevice(), 12.5), (MockDevice(), None)],
)
def test_config_from_device(device: Device, expected_max_min_ratio: float | None) -> None:
    config = BladeConfig(device=device)
    assert config.max_min_dist_ratio == expected_max_min_ratio


@pytest.mark.parametrize(
    "dimensions, steps_per_round",
    [
        ((2, 2), 200),
        ((5, 4, 3, 2, 2, 2), 100),
    ],
)
def test_embed_3_nodes(dimensions: tuple[int, ...], steps_per_round: int) -> None:
    target_positions = np.array([[-1.5, 0.0], [-0.5, 0.0], [6.0, 0.0]], dtype=np.float64)
    target_interactions = interaction_matrix_from_positions(target_positions)
    np.fill_diagonal(target_interactions, 0)

    blade_pos = _blade(target_interactions, dimensions=dimensions, steps_per_round=steps_per_round)
    blade_interactions = interaction_matrix_from_positions(blade_pos)
    quality = np.linalg.norm(target_interactions - blade_interactions)
    np.testing.assert_allclose(quality, 0.0, atol=1e-2)


def test_raises_distance_ratio_exception_when_ratio_cannot_be_met() -> None:
    size = 20
    impossible_required_ratio = 1.01

    random_matrix = np.random.default_rng().random((size, size))
    random_symmetric = (random_matrix + random_matrix.T) / 2
    np.fill_diagonal(random_symmetric, 0)

    with pytest.raises(DistanceRatioException) as exc_info:
        _blade(
            random_symmetric,
            max_min_dist_ratio=impossible_required_ratio,
            ratio_rerun=0,
        )

    assert exc_info.value.positions is not None
    assert isinstance(exc_info.value.positions, np.ndarray)
    assert exc_info.value.positions.shape == (size, 2)


def test_embed_medium_dense_register() -> None:
    size = 17
    expected_ratio = 2.3

    seed = 0

    random_matrix = np.random.default_rng(seed).random((size, size))
    random_symmetric = (random_matrix + random_matrix.T) / 2
    np.fill_diagonal(random_symmetric, 0)

    positions = _blade(
        random_symmetric,
        max_min_dist_ratio=expected_ratio,
        ratio_rerun=0,
        rng=np.random.default_rng(seed),
    )

    distances = distance_matrix_from_positions(positions)

    ratio = np.max(np.linalg.norm(positions, axis=-1)) / np.min(
        distances[np.triu_indices_from(distances, k=1)]
    )

    assert ratio <= expected_ratio


def test_embed_large_dense_register_from_hexagonal_lattice() -> None:
    spacing = 1
    size = 127  # size to make it as dense as possible
    reg = TriangularLatticeLayout(size, spacing).hexagonal_register(size)
    positions = np.array(list(reg.qubits.values()))
    max_dist = np.max(np.linalg.norm(positions, axis=-1))

    expected_ratio = max_dist / spacing * (1 + 8e-2)

    seed = 0

    random_matrix = np.random.default_rng(seed).random((size, size))
    random_symmetric = (random_matrix + random_matrix.T) / 2
    np.fill_diagonal(random_symmetric, 0)

    positions = _blade(
        random_symmetric,
        max_min_dist_ratio=expected_ratio,
        rng=np.random.default_rng(seed),
    )

    distances = distance_matrix_from_positions(positions)

    ratio = np.max(np.linalg.norm(positions, axis=-1)) / np.min(
        distances[np.triu_indices_from(distances, k=1)]
    )

    assert ratio <= expected_ratio


@pytest.mark.parametrize(
    "starting_positions",
    [None, np.arange(6.0)[:, np.newaxis]],
    ids=["random-start", "augmented-start"],
)
def test_blade_reproducible_with_rng(starting_positions: np.ndarray | None) -> None:
    seed = 3959872287
    matrix = np.random.default_rng(seed).uniform(size=(6, 6))
    matrix += matrix.T
    np.fill_diagonal(matrix, 0)

    def embed() -> np.ndarray:
        return _blade(
            matrix,
            dimensions=(3, 2),
            starting_positions=starting_positions,
            steps_per_round=50,
            rng=np.random.default_rng(seed),
        )

    np.testing.assert_array_equal(embed(), embed(), strict=True)


def test_blade_embedder_with_rng_in_config_is_reproducible() -> None:
    matrix = np.random.default_rng(1433102859).uniform(size=(6, 6))
    matrix += matrix.T
    np.fill_diagonal(matrix, 0)
    # The embedder copies the config, so the generator does not advance between calls
    embedder = Blade(BladeConfig(steps_per_round=50, rng=np.random.default_rng(1433102859)))

    np.testing.assert_array_equal(
        embedder.embed(matrix).coords_array,
        embedder.embed(matrix).coords_array,
        strict=True,
    )


def test_blade_init() -> None:
    embedder = Blade()
    assert embedder.config == BladeConfig()


def test_invalid_blade_config() -> None:
    with pytest.raises(TypeError, match="got an unexpected keyword argument 'wrong_config_key'"):
        BladeConfig(wrong_config_key="value")  # type: ignore[call-arg]


@pytest.mark.parametrize("max_min_dist_ratio, atol", [(None, 1e-3), (10, 1e-1)])
def test_disconnected_nodes(max_min_dist_ratio: int | None, atol: float) -> None:
    matrix = np.array([[0, 1, 0], [0, 0, 0], [0, 0, 0]])
    positions = _blade(matrix, max_min_dist_ratio=max_min_dist_ratio)
    interactions = interaction_matrix_from_positions(positions)
    assert np.allclose(interactions, matrix, atol=atol)


def test_duplicate_starting_positions_are_detected_at_first_step() -> None:
    starting_positions = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 0.0]])
    matrix = np.ones((3, 3)) - np.eye(3)

    with pytest.raises(DuplicatePositionsError) as exc_info:
        _blade(matrix, dimensions=(2,), starting_positions=starting_positions, pca=False)

    assert exc_info.value.step == 0


@pytest.mark.parametrize("max_min_dist_ratio", [None, 10])
@pytest.mark.parametrize("faulty_step", [57, 199, 450])
def test_duplicate_positions_are_detected_at_next_step(
    monkeypatch: pytest.MonkeyPatch, max_min_dist_ratio: float | None, faulty_step: int
) -> None:
    original_update_positions = blade_module.update_positions

    def faulty_update_positions(**kwargs: Any) -> np.ndarray:
        positions = original_update_positions(**kwargs)
        if kwargs["step"] == faulty_step:
            positions[1] = positions[0]
        return positions

    monkeypatch.setattr(blade_module, "update_positions", faulty_update_positions)
    matrix = np.random.default_rng(0).uniform(size=(6, 6))

    with pytest.raises(DuplicatePositionsError) as exc_info:
        _blade(matrix + matrix.T, max_min_dist_ratio=max_min_dist_ratio)

    assert exc_info.value.step == faulty_step + 1


UPPER_TRIANGLE = np.array([[1.0, 2.0, 0.0], [0.0, -1.0, 3.0], [0.0, 0.0, 5.0]])
SYMMETRIC_TARGET = np.array([[0.0, 2.0, 0.0], [2.0, 0.0, 3.0], [0.0, 3.0, 0.0]])
# below the tolerance relative to the largest off-diagonal term (3)
TINY_LOWER = np.array([[0.0, 0.0, 0.0], [1e-7, 0.0, 0.0], [-1e-7, 2e-7, 0.0]])
NOT_SYMMETRIC = np.array([[0.0, 1.0], [2.0, 0.0]])


@pytest.mark.parametrize(
    "matrix",
    [
        UPPER_TRIANGLE,
        UPPER_TRIANGLE.T,
        UPPER_TRIANGLE + np.triu(UPPER_TRIANGLE, k=1).T,
        UPPER_TRIANGLE + TINY_LOWER,
        UPPER_TRIANGLE.T + TINY_LOWER.T,
        UPPER_TRIANGLE + np.triu(UPPER_TRIANGLE, k=1).T + TINY_LOWER,
    ],
    ids=["upper", "lower", "symmetric", "nearly-upper", "nearly-lower", "nearly-symmetric"],
)
def test_symmetric_interaction_matrix(matrix: np.ndarray) -> None:
    Blade().validate_input(matrix)
    np.testing.assert_array_equal(_symmetric_interaction_matrix(matrix), SYMMETRIC_TARGET)


@pytest.mark.parametrize(
    "matrix, factor",
    [
        (UPPER_TRIANGLE, 1),
        (UPPER_TRIANGLE.T, 1),
        (SYMMETRIC_TARGET, 2),
        (UPPER_TRIANGLE + TINY_LOWER, 1),
        (SYMMETRIC_TARGET + TINY_LOWER, 2),
    ],
    ids=["upper", "lower", "symmetric", "nearly-upper", "nearly-symmetric"],
)
def test_symmetric_interaction_matrix_counting_symmetric_terms_twice(
    matrix: np.ndarray, factor: int
) -> None:
    Blade(BladeConfig(count_symmetric_terms_twice=True)).validate_input(matrix)
    np.testing.assert_array_equal(
        _symmetric_interaction_matrix(matrix, count_symmetric_terms_twice=True),
        factor * SYMMETRIC_TARGET,
    )


def _blade_positions(matrix: np.ndarray, **kwargs: Any) -> np.ndarray:
    try:
        return _blade(matrix, steps_per_round=50, rng=np.random.default_rng(0), **kwargs)
    except DistanceRatioException as exception:
        return exception.positions


@pytest.mark.parametrize("max_min_dist_ratio", [None, 1.0])
def test_symmetric_terms_counted_twice_as_the_equivalent_triangular_matrix(
    max_min_dist_ratio: float | None,
) -> None:
    matrix = np.random.default_rng(0).uniform(size=(6, 6))
    symmetric = matrix + matrix.T

    np.testing.assert_array_equal(
        _blade_positions(
            symmetric, max_min_dist_ratio=max_min_dist_ratio, count_symmetric_terms_twice=True
        ),
        _blade_positions(2 * np.triu(symmetric), max_min_dist_ratio=max_min_dist_ratio),
    )
    np.testing.assert_array_equal(
        _blade_positions(symmetric, max_min_dist_ratio=max_min_dist_ratio),
        _blade_positions(np.triu(symmetric), max_min_dist_ratio=max_min_dist_ratio),
    )


def test_ratio_reruns_keep_the_target_counting_symmetric_terms_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    targets = []

    def recording_symmetric_interaction_matrix(*args: Any, **kwargs: Any) -> np.ndarray:
        targets.append(_symmetric_interaction_matrix(*args, **kwargs))
        return targets[-1]

    monkeypatch.setattr(
        blade_module, "_symmetric_interaction_matrix", recording_symmetric_interaction_matrix
    )
    matrix = np.random.default_rng(0).uniform(size=(6, 6))
    _blade_positions(matrix + matrix.T, max_min_dist_ratio=1.0, count_symmetric_terms_twice=True)

    assert len(targets) == 1 + blade_module.default_ratio_rerun
    for target in targets:
        np.testing.assert_array_equal(target, targets[0])


@pytest.mark.parametrize(
    "matrix",
    [
        NOT_SYMMETRIC,
        1e-12 * NOT_SYMMETRIC,
        NOT_SYMMETRIC + np.diag([1e9, 0.0]),
        np.ones(3),
        np.ones((2, 3)),
    ],
    ids=["not-symmetric-nor-triangular", "small-scale", "large-diagonal", "1d", "not-square"],
)
def test_symmetric_interaction_matrix_rejects_invalid_matrices(matrix: np.ndarray) -> None:
    with pytest.raises(ValueError, match="either symmetric or triangular"):
        Blade().validate_input(matrix)
    with pytest.raises(ValueError, match="either symmetric or triangular"):
        _symmetric_interaction_matrix(matrix)


@pytest.mark.parametrize(
    "matrix",
    [
        pytest.param([[1.0, 0.5], [0.0, 2.0]], id="upper"),
        pytest.param([[1.0, 0.0], [0.5, 2.0]], id="lower"),
    ],
)
def test_embed_rejects_a_triangular_matrix(matrix: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="Matrix must be symmetric"):
        Blade().embed(np.array(matrix))
