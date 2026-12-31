"""BLaDE: embed a target interaction matrix via force-based evolution across dimensions."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import InitVar, dataclass
from typing import Final

import networkx as nx
import numpy as np
import numpy.typing as npt
import scipy

from qoolqit.devices.device import Device
from qoolqit.embedding.algorithms.blade._force import Force
from qoolqit.embedding.algorithms.blade.exceptions import (
    DistanceRatioError,
    DuplicatePositionsError,
)
from qoolqit.embedding.base_embedder import EmbedderConfig

from .._matrices import nearly_equal
from ._dimension_shrinker import DimensionShrinker
from ._dist_constraints_forces import (
    compute_max_dist_constraint_forces,
    compute_min_dist_constraint_forces,
)
from ._distances_constraints_calculator import DistancesConstraintsCalculator
from ._drawing import draw_graph_including_actual_weights, draw_update_positions_step
from ._helpers import (
    distance_matrix_from_positions,
    normalized_best_dist,
    normalized_interaction,
    symmetric_matrix_from_pairs,
    upper_triangle_indices,
)
from ._interactions_forces import compute_interaction_forces

logger = logging.getLogger(__name__)


def _compute_limited_constraint_forces(*, force: Force, max_distance_to_walk: float) -> np.ndarray:
    resulting_forces = force.get_resulting_forces(force.get_temperature())
    norms = np.linalg.norm(resulting_forces, axis=-1)

    temperatures = np.zeros_like(norms)
    np.divide(max_distance_to_walk, norms, out=temperatures, where=(norms != 0))
    limited_resulting_forces = resulting_forces * np.minimum(1, temperatures[:, np.newaxis])

    assert np.all(np.isfinite(limited_resulting_forces))

    return limited_resulting_forces


def check_no_duplicate_positions(distance_matrix: np.ndarray, step: int) -> None:
    """Raise `DuplicatePositionsError` if two positions coincide.

    Equivalent to `np.unique(positions, axis=0).shape == positions.shape`, but
    computed from the pairwise distances: two positions coincide if and only if
    an off-diagonal distance is zero.
    """
    n = len(distance_matrix)
    if n < 2:
        return

    # strided view of the off-diagonal terms (no copy): after the first diagonal term,
    # the flattened matrix is made of n - 1 blocks of n off-diagonal terms each followed
    # by a diagonal term
    off_diagonal = distance_matrix.reshape(-1)[1:].reshape(n - 1, n + 1)[:, :n]
    min_distance = np.min(off_diagonal)
    if not min_distance > 0:
        raise DuplicatePositionsError(step=step, min_distance=float(min_distance))


def update_positions(
    *,
    positions: np.ndarray,
    target_interactions: np.ndarray,
    weight_relative_threshold: float = 0.0,
    min_dist: float | None = None,
    max_radius: float | None = None,
    max_distance_to_walk: float | tuple[float, float, float] = np.inf,
    regulation_cursor: float = 0.0,
    draw_step: bool = False,
    step: int | None = None,
    draw_weighted_graph: bool = False,
    distance_matrix: np.ndarray | None = None,
    target_distances: np.ndarray | None = None,
) -> np.ndarray:
    """Compute vector moves to adjust node positions toward target interactions.

    positions: Starting positions of the nodes.
    target_interactions: Desired interactions.
    weight_relative_threshold: It is used to compute a weight difference
        threshold defining which weights differences are significant and should
        be considered. For this purpose, it is multiplied by the higher weight difference.
        It is also used to reduce the precision when targeting
        the objective weights.
    min_dist: If set, defined the minimum distance that should be met, and
        creates forces to enforce the constraint.
    max_radius: If set, defined the maximum radius that should be met, and
        creates forces to enforce the constraint.
    max_distance_to_walk: It set, limits the distance that nodes can walk
        when the forces are applied. It impacts the priorities
        of the forces because they only consider the slope of the differences
        in weights that can be targeting with this ceiling.
    regulation_cursor: A cursor between 0 (no regulation) and 1 (full
        regulation) to uniformize the ability of the forces to achieve their
        interaction targets.
    draw_step: Whether to draw the nodes and the forces.
    step: Step number.
    distance_matrix: If set, the pairwise distances of `positions` (as computed by
        `distance_matrix_from_positions`), to avoid computing them again.
    target_distances: If set, the distances matching `target_interactions` (as
        computed by `normalized_best_dist`), to avoid computing them again.
    """
    if draw_step:
        print(f"{weight_relative_threshold=}")
        print(f"{regulation_cursor=}")

    assert np.array_equal(target_interactions, target_interactions.T)
    n = len(target_interactions)

    positions = np.array(positions, dtype=float)
    nb_positions, _space_dimension = positions.shape

    if isinstance(max_distance_to_walk, tuple):
        max_distance_to_walk, min_constr_max_distance_to_walk, max_constr_max_distance_to_walk = (
            max_distance_to_walk
        )
    else:
        min_constr_max_distance_to_walk = np.inf
        max_constr_max_distance_to_walk = np.inf

    assert nb_positions == n

    if distance_matrix is None:
        distance_matrix = distance_matrix_from_positions(positions)

    modulated_target_interactions, interaction_force = compute_interaction_forces(
        distance_matrix=distance_matrix,
        positions=positions,
        target_weights=target_interactions,
        weight_relative_threshold=weight_relative_threshold,
        max_distance_to_walk=max_distance_to_walk,
        target_distances=target_distances,
    )

    regulated_interaction_force = interaction_force.regulated(regulation_cursor=regulation_cursor)

    if draw_step:
        min_temperature = np.min(interaction_force.maximum_temperatures)
        temp_ratio_before = (
            None
            if min_temperature == np.inf
            else np.max(interaction_force.maximum_temperatures) / min_temperature
        )
        print(f"temperature ratio before regulation: {temp_ratio_before}")
        regulated_min_temperature = np.min(regulated_interaction_force.maximum_temperatures)
        temp_ratio_after = (
            None
            if regulated_min_temperature == np.inf
            else np.max(regulated_interaction_force.maximum_temperatures)
            / regulated_min_temperature
        )
        print(f"temperature ratio after regulation: {temp_ratio_after}")

    interaction_resulting_forces = regulated_interaction_force.get_resulting_forces(
        regulated_interaction_force.get_temperature()
    )

    limited_min_constr_resulting_forces = np.zeros_like(positions)
    if min_dist is not None:
        min_constr_force = compute_min_dist_constraint_forces(
            min_dist=min_dist,
            positions=positions,
            distance_matrix=distance_matrix,
        )
        limited_min_constr_resulting_forces = _compute_limited_constraint_forces(
            force=min_constr_force, max_distance_to_walk=min_constr_max_distance_to_walk
        )

    limited_max_constr_resulting_forces = np.zeros_like(positions)
    if max_radius is not None:
        max_constr_force = compute_max_dist_constraint_forces(
            positions=positions,
            max_radius=max_radius,
        )
        limited_max_constr_resulting_forces = _compute_limited_constraint_forces(
            force=max_constr_force, max_distance_to_walk=max_constr_max_distance_to_walk
        )

    resulting_forces_vectors = (
        interaction_resulting_forces
        + limited_min_constr_resulting_forces
        + limited_max_constr_resulting_forces
    )

    assert np.all(np.isfinite(interaction_resulting_forces))

    if draw_step:
        draw_update_positions_step(
            positions,
            interaction_resulting_forces=interaction_resulting_forces,
            min_constr_resulting_forces=limited_min_constr_resulting_forces,
            max_constr_resulting_forces=limited_max_constr_resulting_forces,
            resulting_forces_vectors=resulting_forces_vectors,
            target_interactions=target_interactions,
            current_interactions=normalized_interaction(distance_matrix, fmt="triu"),
            min_dist=min_dist,
            max_radius=max_radius,
            max_dist_to_walk=max_distance_to_walk,
            step=step,
            modulated_target_interactions=(
                symmetric_matrix_from_pairs(
                    modulated_target_interactions, upper_triangle_indices(n), n
                )
                if max_distance_to_walk != np.inf
                else None
            ),
        )

    positions += resulting_forces_vectors

    assert np.all(np.isfinite(positions))

    if draw_step:
        print(f"Current number of dimensions is {positions.shape[-1]}")
        distances = distance_matrix[np.triu_indices_from(distance_matrix, k=1)]
        print(
            f"{min_dist=}, {max_radius=}, "
            f"current min dist = {np.min(distances)}, "
            f"current max dist = {np.max(distances)}"
        )
        target_interactions_graph = nx.from_numpy_array(target_interactions)
        draw_graph_including_actual_weights(
            target_interactions_graph=target_interactions_graph,
            positions=positions,
            draw_weighted_graph=draw_weighted_graph,
        )

    return positions


def evolve_with_forces_through_dim_change(
    *,
    target_interactions: np.ndarray,
    target_distances: np.ndarray,
    draw_steps: bool | list[int] = False,
    starting_dimensions: int,
    final_dimensions: int,
    positions: np.ndarray,
    start_step: int,
    stop_step: int,
    starting_min: float | None = None,
    start_ratio: float | None = None,
    final_ratio: float | None = None,
    compute_weight_relative_threshold_by_step: Callable[[int], float],
    compute_max_distance_to_walk_by_step: Callable[
        [int, float], float | tuple[float, float, float]
    ],
    compute_regulation_cursor_by_step: Callable[[int], float],
    draw_weighted_graph: bool = False,
    draw_differences: bool = False,
) -> tuple[np.ndarray, float | None]:
    """Run the force-based evolution from `start_step` to `stop_step`.

    Dimensions beyond `final_dimensions` are shrunk to zero along the way.

    Returns:
        The positions in `final_dimensions` dimensions, and the minimum distance
        enforced at the last step (None if `final_ratio` is None).
    """
    nb_steps = stop_step - start_step

    dim_shrinker = DimensionShrinker(
        dimensions_to_remove=starting_dimensions - final_dimensions,
        steps=nb_steps,
    )
    dist_constr_calc = DistancesConstraintsCalculator(
        target_interactions=target_interactions,
        starting_min=starting_min,
        starting_ratio=start_ratio,
        final_ratio=final_ratio,
    )

    for step in range(start_step, stop_step):
        draw_step = draw_steps is True or (isinstance(draw_steps, list) and step in draw_steps)

        if draw_step:
            print(f"{step=}")

        distance_matrix = distance_matrix_from_positions(positions)
        check_no_duplicate_positions(distance_matrix, step)

        scaling, min_dist, max_radius = dist_constr_calc.compute_scaling_min_max(
            positions=positions,
            step_cursor=(step - start_step) / (nb_steps - 1),
            draw_differences=draw_step and draw_differences,
            distance_matrix=distance_matrix,
        )
        positions = scaling * positions
        assert np.all(np.isfinite(positions))
        if max_radius is not None:
            distance_matrix = distance_matrix_from_positions(positions)
            check_no_duplicate_positions(distance_matrix, step)

        if draw_step:
            distances = scipy.spatial.distance.pdist(positions)
            print(
                f"After {scaling=}, max/min is "
                f"{np.max(distances) / np.min(distances)} with target {max_radius}/{min_dist}"
            )

        positions = update_positions(
            positions=positions,
            target_interactions=target_interactions,
            weight_relative_threshold=compute_weight_relative_threshold_by_step(step),
            min_dist=min_dist,
            max_radius=max_radius,
            max_distance_to_walk=compute_max_distance_to_walk_by_step(
                step, max_radius if max_radius is not None else np.max(distance_matrix)
            ),
            regulation_cursor=compute_regulation_cursor_by_step(step),
            draw_step=draw_step,
            step=step,
            draw_weighted_graph=draw_step and draw_weighted_graph,
            distance_matrix=distance_matrix,
            target_distances=target_distances,
        )
        assert np.all(np.isfinite(positions))

        positions = dim_shrinker.applied_step(positions)
        assert np.all(np.isfinite(positions))

    check_no_duplicate_positions(distance_matrix_from_positions(positions), stop_step)

    removed_position_dims = positions[:, final_dimensions:]
    assert np.all(np.isclose(removed_position_dims, 0, atol=1e-5)), (
        f"Shrunk dimensions {removed_position_dims=} should only contain zeros"
    )

    return positions[:, :final_dimensions], min_dist


def generate_random_positions(
    target_interactions: np.ndarray, dimension: int, *, rng: np.random.Generator
) -> np.ndarray:
    """Draw uniform random positions in [-1, 1], one row per node."""
    return rng.uniform(-1, 1, size=(len(target_interactions), dimension))


def augment_dimensions_with_random_values(
    positions: np.ndarray, *, new_dimensions: int, rng: np.random.Generator
) -> np.ndarray:
    """Append `new_dimensions` columns of uniform random noise to the positions.

    The noise range is scaled to the typical spacing between points.
    """
    quantiles = np.quantile(positions, q=0.75, axis=0) - np.quantile(positions, q=0.5, axis=0)
    volume_per_point = np.prod(quantiles) / positions.shape[0]
    edge = volume_per_point ** (1 / positions.shape[1])
    positions_noise = rng.uniform(
        low=-edge / 2,
        high=edge / 2,
        size=(len(positions), new_dimensions),
    )
    return np.concatenate((positions, positions_noise), axis=1)


def principal_components(positions: np.ndarray) -> np.ndarray:
    """Express the centered positions in the basis of their principal axes.

    The axes are sorted by decreasing variance and oriented so that their largest
    coordinate in absolute value is positive.
    """
    if min(*positions.shape) < 1:
        raise ValueError(f"PCA impossible: positions.shape={positions.shape}")

    centered_positions = positions - np.mean(positions, axis=0)
    _, _, axes = np.linalg.svd(centered_positions, full_matrices=False)
    # choose deterministic sign convention
    largest_coordinates = axes[range(len(axes)), np.argmax(np.abs(axes), axis=1)]
    axes *= np.sign(largest_coordinates)[:, np.newaxis]

    return centered_positions @ axes.T


def evolve_with_dimension_transition(
    *,
    dimensions: tuple[int, ...],
    starting_min: float | None,
    pca: bool,
    start_step: int,
    stop_step: int,
    compute_weight_relative_threshold_by_step: Callable[[int], float],
    compute_max_distance_to_walk_by_step: Callable[
        [int, float], float | tuple[float, float, float]
    ],
    compute_regulation_cursor_by_step: Callable[[int], float],
    target_interactions: np.ndarray,
    target_distances: np.ndarray,
    positions: np.ndarray,
    final_ratio: float | None,
    dim_idx: int,
    start_ratio: float | None,
    draw_steps: bool | list[int],
    rng: np.random.Generator,
    draw_weighted_graph: bool = False,
    draw_differences: bool = False,
) -> tuple[np.ndarray, float | None]:
    """Evolve the positions from `dimensions[dim_idx]` to `dimensions[dim_idx + 1]` dimensions.

    Added dimensions are filled with small random values. Removed dimensions are
    shrunk to zero during the evolution; if `pca` is set, positions are first
    rotated onto their principal axes so the removed ones have the least variance.

    Returns:
        The new positions, and the minimum distance enforced at the last step
        (None if `final_ratio` is None).
    """
    starting_dimensions = dimensions[dim_idx]
    final_dimensions = dimensions[dim_idx + 1]

    if final_dimensions < starting_dimensions and pca:
        positions = principal_components(positions)

        if positions.shape[1] < starting_dimensions:
            pad = starting_dimensions - positions.shape[1]
            positions = np.pad(positions, ((0, 0), (0, pad)), mode="constant")

    elif final_dimensions > starting_dimensions:
        positions = augment_dimensions_with_random_values(
            positions, new_dimensions=final_dimensions - starting_dimensions, rng=rng
        )
        starting_dimensions = final_dimensions

    positions, starting_min = evolve_with_forces_through_dim_change(
        target_interactions=target_interactions,
        target_distances=target_distances,
        draw_steps=draw_steps,
        starting_dimensions=starting_dimensions,
        final_dimensions=final_dimensions,
        positions=positions,
        start_step=start_step,
        stop_step=stop_step,
        starting_min=starting_min,
        start_ratio=start_ratio,
        final_ratio=final_ratio,
        compute_weight_relative_threshold_by_step=compute_weight_relative_threshold_by_step,
        compute_max_distance_to_walk_by_step=compute_max_distance_to_walk_by_step,
        compute_regulation_cursor_by_step=compute_regulation_cursor_by_step,
        draw_weighted_graph=draw_weighted_graph,
        draw_differences=draw_differences,
    )

    return positions, starting_min


def _symmetric_interaction_matrix(
    matrix: np.ndarray, count_symmetric_terms_twice: bool = False
) -> npt.NDArray[np.float64]:
    """Return the symmetric interaction matrix with a null diagonal.

    The input must be symmetric or triangular, up to `nearly_equal`. Only one triangle
    is used, mirrored: the upper one for a symmetric or upper triangular input, the
    lower one for a lower triangular input. The diagonal (linear QUBO terms) is dropped.
    If `count_symmetric_terms_twice` is set, the off-diagonal terms of a symmetric input
    are doubled (QUBO convention x^T Q x).
    """
    float_matrix = np.array(matrix, dtype=np.float64)
    if float_matrix.ndim != 2 or float_matrix.shape[0] != float_matrix.shape[1]:
        raise ValueError(
            "The input matrix shall be a 2-dimension square matrix either symmetric or triangular"
        )

    if nearly_equal(float_matrix, float_matrix.T):
        upper = np.triu(float_matrix, k=1) * (2 if count_symmetric_terms_twice else 1)
    elif nearly_equal(float_matrix, np.triu(float_matrix)):
        upper = np.triu(float_matrix, k=1)
    elif nearly_equal(float_matrix, np.tril(float_matrix)):
        upper = np.triu(float_matrix.T, k=1)
    else:
        raise ValueError(
            "The input matrix shall be a 2-dimension square matrix either symmetric or triangular"
        )

    return upper + upper.T


def _compute_min_pairwise_distance(positions: np.ndarray) -> float:
    distance_matrix = distance_matrix_from_positions(positions)
    upper_diagonal_mask = np.triu(np.ones(distance_matrix.shape), k=1).astype(np.bool_)
    return np.min(distance_matrix[upper_diagonal_mask])


def default_compute_max_distance_to_walk(progress: float, max_radial_dist: float) -> float:
    """Default function with rapid then slow decrease to zero of the walking distance."""
    return float(2 * max_radial_dist * (1 - np.sin(np.pi / 2 * progress)))


def default_compute_ratio_step_factors(progress: float) -> float:
    """Default function to decrease the ratio slightly too low and then increase."""
    return float(np.interp(progress, xp=[0, 3 / 5, 1], fp=[2, 0.94, 0.98]))


default_dimensions: Final[tuple[int, ...]] = (5, 4, 3, 2, 2, 2)
default_pca: Final[bool] = True
default_steps_per_round: Final[int] = 200


def default_compute_weight_relative_threshold(_progress: float) -> float:
    """Default function for a low constant weight relative threshold."""
    return 0.1


def default_compute_regulation_cursor(_progress: float) -> float:
    """Default function for a low constant regulation cursor."""
    return 0.1


default_ratio_rerun: Final[int] = 2


def _blade(  # noqa: C901
    matrix: npt.ArrayLike,
    *,
    max_min_dist_ratio: float | None = None,
    dimensions: tuple[int, ...] = default_dimensions,
    starting_positions: np.ndarray | None = None,
    pca: bool = default_pca,
    steps_per_round: int = default_steps_per_round,
    compute_weight_relative_threshold: Callable[
        [float], float
    ] = default_compute_weight_relative_threshold,
    compute_max_distance_to_walk: Callable[
        [float, float], float | tuple[float, float, float]
    ] = default_compute_max_distance_to_walk,
    compute_regulation_cursor: Callable[[float], float] = default_compute_regulation_cursor,
    compute_ratio_step_factors: Callable[[float], float] = default_compute_ratio_step_factors,
    ratio_rerun: int = default_ratio_rerun,
    count_symmetric_terms_twice: bool = False,
    rng: np.random.Generator | int | None = None,
    draw_steps: bool | list[int] = False,
    draw_weighted_graph: bool = False,
    draw_differences: bool = False,
) -> np.ndarray:
    """Embed an interaction matrix or QUBO with the BLaDE algorithm.

    Note:
        This function is private and not part of the public API.
        It is documented here for internal reference only.

    BLaDE stands for Balanced Latently Dimensional Embedder.
    It compute positions for nodes so that their interactions
    approach the desired values. The interactions assume that the
    interaction coefficient of the device is set to 1.
    Its typical target is on interaction matrices or QUBOs, but it can also be used
    for MIS with limitations if the adjacency matrix is converted into a QUBO.
    The general principle is based on the Fruchterman-Reingold algorithm.

    Args:
        matrix: An objective interaction matrix or QUBO between the nodes. It must
            be either symmetrical or triangular.
        max_min_dist_ratio: If present, set the maximum ratio between
            the maximum radial distance and the minimum pairwise distances.
        dimensions: List of numbers of dimensions to explore one
            after the other. A list with one value is equivalent to a list containing
            twice the same value. For a 2D embedding, the last value should be 2.
            Increasing the number of intermediate dimensions can help to escape
            from local minima.
        starting_positions: If provided, initial positions to start from. Otherwise,
            random positions will be generated. The number of dimensions of the
            starting positions must be lower than or equal to the first dimension
            to explore. If it is lower, it is added dimensions filled with
            random values.
        pca: Whether to apply Principal Component Analysis to prioritize dimensions
            to keep when transitioning from a space to a space with fewer dimensions.
            It is disabled by default because it can raise an error when there are
            too many dimensions compared to the number of nodes.
        steps_per_round: Number of elementary steps to perform for each dimension
            transition, where at each step move vectors are computed and applied
            on the nodes.
        compute_weight_relative_threshold: Function that is called at each step.
            It takes a float number between 0 and 1 that represents the progress
            on the steps. It must return a float number between 0 and 1 that gives
            a threshold determining which weights are significant (see
            `update_positions` to learn more).
        compute_max_distance_to_walk: Function that is called at each step.
            It takes a float number between 0 and 1 that represents the progress
            on the steps, and takes another argument that is set to the current
            largest pairwise distance when `max_min_dist_ratio` is not enabled,
            otherwise, it is set to the maximum radial distance for the current
            step. It must return a float number that limits the distances
            nodes can move at one step  (see `update_positions` to learn more).
        compute_regulation_cursor: Function that is called at each step.
            It takes a float number between 0 and 1 that represents the progress
            on the steps. It must return a float number between 0 (no regulation)
            and 1 (full regulation) that uniformizes the ability for the forces
            to achieve their objectives at each step by changing priorities.
        ratio_rerun: When the distance ratio constraint is not met, it defines
            the maximum number of times the algorithm applies additional
            computation steps putting the priority on the constraint.
        compute_ratio_step_factors: Function that is called at the boundaries of
            the rounds. It defines the target ratio the enforce during the
            evolution. It acts as a multiplying factor on the target ratio.
        count_symmetric_terms_twice: Whether the off-diagonal terms of a symmetric
            `matrix` are counted twice, i.e. the target interaction of the pair (i, j)
            is `matrix[i, j] + matrix[j, i]` as in the QUBO convention x^T Q x. By
            default, they are counted once: a symmetric `matrix` is the interaction
            matrix itself. It has no effect on a triangular `matrix`.
        rng: Random generator that draws the starting positions and the values of
            added dimensions. When None, a new
            [`numpy.random.Generator`][numpy.random.Generator] is created using
            entropy from the operating system. Types other than
            `numpy.random.Generator`, like an integer seed, are passed to
            [`numpy.random.default_rng`][numpy.random.default_rng] to instantiate
            a `Generator`.
        draw_steps: If it is a boolean, it defines whether to globally enable
            drawing and traces for nodes and forces (for all steps). If it is a
            list of integers, it defines a subset of steps to enable such drawing.
            Requires installing the seaborn library.
        draw_weighted_graph: For each step with drawing enabled, defines whether
            to draw a weighted graph representing interactions.
        draw_differences: For each step with drawing enabled, defines whether
            to draw the differences between current and target interactions.

    Raises:
        DistanceRatioError: If `max_min_dist_ratio` is set and the algorithm
            cannot satisfy the distance ratio constraint after exhausting all
            reruns (as defined by `ratio_rerun`). The partial result is still
            accessible via the `positions` attribute of the exception. Import it
            from `qoolqit.embedding.algorithms.blade`.
    """
    if len(dimensions) == 1:
        dimensions = (dimensions[0], dimensions[0])

    assert len(dimensions) >= 2
    matrix = np.asarray(matrix)
    assert not np.all(matrix == 0)

    matrix = _symmetric_interaction_matrix(
        matrix, count_symmetric_terms_twice=count_symmetric_terms_twice
    )
    target_distances = normalized_best_dist(matrix)

    rng = np.random.default_rng(rng)

    if starting_positions is None:
        positions = generate_random_positions(
            target_interactions=matrix, dimension=dimensions[0], rng=rng
        )
    elif starting_positions.shape[1] <= dimensions[0]:
        positions = augment_dimensions_with_random_values(
            starting_positions, new_dimensions=dimensions[0] - starting_positions.shape[1], rng=rng
        )
    else:
        raise ValueError(
            f"The number of dimensions in the starting positions "
            f"{starting_positions.shape[1]} is greater than the starting "
            f"number of dimensions {dimensions[0]}."
        )

    total_steps = steps_per_round * (len(dimensions) - 1)

    def step_to_progress(step: int) -> float:
        return step / (total_steps - 1)

    steps_ratios: list[float | None] = []

    if max_min_dist_ratio is not None:
        steps_ratios = [
            max_min_dist_ratio * compute_ratio_step_factors(progress)
            for progress in np.linspace(0, 1, len(dimensions))
        ]
        starting_min = _compute_min_pairwise_distance(positions)
    else:
        steps_ratios = [None] * len(dimensions)
        starting_min = None

    assert len(dimensions) == len(steps_ratios)

    def compute_weight_relative_threshold_by_step(step: int) -> float:
        progress = step_to_progress(step)
        weight_relative_threshold = compute_weight_relative_threshold(progress)
        if not (0 < weight_relative_threshold <= 1):
            raise ValueError(
                f"Invalid weight relative threshold {weight_relative_threshold} at {progress=}"
            )
        return weight_relative_threshold

    def compute_max_distance_to_walk_by_step(
        step: int, max_radial_dist: float
    ) -> float | tuple[float, float, float]:
        return compute_max_distance_to_walk(step_to_progress(step), max_radial_dist)

    def compute_regulation_cursor_by_step(step: int) -> float:
        return compute_regulation_cursor(step_to_progress(step))

    for dim_idx, start_ratio, final_ratio in zip(
        range(len(dimensions) - 1), steps_ratios[:-1], steps_ratios[1:], strict=True
    ):
        positions, starting_min = evolve_with_dimension_transition(
            target_interactions=matrix,
            target_distances=target_distances,
            dimensions=dimensions,
            starting_min=starting_min,
            pca=pca,
            start_step=dim_idx * steps_per_round,
            stop_step=(dim_idx + 1) * steps_per_round,
            compute_weight_relative_threshold_by_step=compute_weight_relative_threshold_by_step,
            compute_max_distance_to_walk_by_step=compute_max_distance_to_walk_by_step,
            compute_regulation_cursor_by_step=compute_regulation_cursor_by_step,
            positions=positions,
            final_ratio=final_ratio,
            dim_idx=dim_idx,
            start_ratio=start_ratio,
            draw_steps=draw_steps,
            rng=rng,
            draw_weighted_graph=draw_weighted_graph,
            draw_differences=draw_differences,
        )

    if max_min_dist_ratio is not None:
        max_radial_dist = max(np.linalg.norm(positions, axis=-1))
        min_atom_dist = _compute_min_pairwise_distance(positions)
        output_ratio = max_radial_dist / min_atom_dist

        if output_ratio > max_min_dist_ratio:
            if ratio_rerun > 0:
                return _blade(
                    matrix=matrix,
                    max_min_dist_ratio=max_min_dist_ratio,
                    dimensions=(dimensions[-1],) * 3,
                    starting_positions=positions,
                    steps_per_round=steps_per_round,
                    compute_max_distance_to_walk=lambda _progress, _max_radial_dist: 0,
                    compute_ratio_step_factors=lambda progress: np.interp(
                        progress, xp=[0, 1 / 2, 1], fp=[0.8, 0.9, 0.98]
                    ),
                    ratio_rerun=ratio_rerun - 1,
                    # `matrix` is already the symmetric interaction matrix
                    count_symmetric_terms_twice=False,
                    rng=rng,
                )

            raise DistanceRatioError(
                required_ratio=max_min_dist_ratio, output_ratio=output_ratio, positions=positions
            )

    return positions


@dataclass
class BladeConfig(EmbedderConfig):
    """Configuration parameters to embed with BLaDE."""

    max_min_dist_ratio: float | None = None
    """If present, sets the maximum radial-to-pairwise distance ratio.

    Bounds the ratio between the maximum radial distance and the minimum
    pairwise distances.
    """

    dimensions: tuple[int, ...] = default_dimensions
    """List of numbers of dimensions to explore one after the other.

    A list with one value is equivalent to a list containing twice the same
    value. For a 2D embedding, the last value should be 2. Increasing the
    number of intermediate dimensions can help to escape from local minima.
    """

    starting_positions: np.ndarray | None = None
    """If provided, initial positions to start from.

    Otherwise, random positions will be generated. The number of dimensions
    of the starting positions must be lower than or equal to the first
    dimension to explore. If it is lower, it is added dimensions filled with
    random values.
    """

    pca: bool = default_pca
    """Whether to apply Principal Component Analysis to prioritize dimensions to keep.

    Applies when transitioning from a space to a space with fewer dimensions.
    It is disabled by default because it can raise an error when there are
    too many dimensions compared to the number of nodes.
    """

    steps_per_round: int = default_steps_per_round
    """Number of elementary steps to perform for each dimension transition.

    At each step, move vectors are computed and applied on the nodes.
    """

    compute_weight_relative_threshold: Callable[[float], float] = (
        default_compute_weight_relative_threshold
    )
    """Function that is called at each step.

    It takes a float number between 0 and 1 that represents the progress
    on the steps. It must return a float number between 0 and 1 that gives
    a threshold determining which weights are significant (see
    `update_positions` to learn more).
    """

    compute_max_distance_to_walk: Callable[[float, float], float | tuple[float, float, float]] = (
        default_compute_max_distance_to_walk
    )
    """Function that is called at each step.

    It takes a float number between 0 and 1 that represents the progress
    on the steps, and takes another argument that is set to the current
    largest pairwise distance when `max_min_dist_ratio` is not enabled,
    otherwise, it is set to the maximum radial distance for the current
    step. It must return a float number that limits the distances
    nodes can move at one step (see `update_positions` to learn more).
    """

    compute_regulation_cursor: Callable[[float], float] = default_compute_regulation_cursor
    """Function that is called at each step.

    It takes a float number between 0 and 1 that represents the progress
    on the steps. It must return a float number between 0 (no regulation)
    and 1 (full regulation) that uniformizes the ability for the forces
    to achieve their objectives at each step by changing priorities.
    """

    compute_ratio_step_factors: Callable[[float], float] = default_compute_ratio_step_factors
    """Function that is called at the boundaries of the rounds.

    It defines the target ratio to enforce during the evolution. It acts
    as a multiplying factor on the target ratio.
    """

    ratio_rerun: int = default_ratio_rerun
    """Maximum number of retries when the distance ratio constraint is not met.

    Defines how many additional computation steps the algorithm performs,
    putting priority on satisfying the constraint.
    """

    count_symmetric_terms_twice: bool = False
    """Whether the off-diagonal terms of a symmetric input matrix are counted twice.

    If set, the target interaction of the pair (i, j) is `matrix[i, j] + matrix[j, i]`,
    as in the QUBO convention x^T Q x. By default, they are counted once: a symmetric
    input matrix is the interaction matrix itself. It has no effect on a triangular
    input matrix.
    """

    device: InitVar[Device | None] = None
    """The QoolQit device used to compute the maximum distance ratio.

    Determines the maximum ratio between the maximum radial distance and
    the minimum pairwise distance between atoms.
    """

    rng: np.random.Generator | int | None = None
    """Random generator that draws the starting positions and the values of added dimensions.

    When None, a new [`numpy.random.Generator`][numpy.random.Generator] is created using
    entropy from the operating system. Types other than `numpy.random.Generator`, like an
    integer seed, are passed to [`numpy.random.default_rng`][numpy.random.default_rng] to
    instantiate a `Generator`.
    The embedder passes a copy of the config, so a `Generator` does not advance:
    embedding twice with the same config gives the same result.
    """

    def __post_init__(self, device: Device | None) -> None:
        """Post initialization of the `BladeConfig` dataclass.

        Set the `max_min_dist_ratio` argument of the `blade_embedding` algorithm
        based on the specification of the selected device.

        Args:
            device (Device): the QoolQit device to use to set the maximum ratio between the maximum
                radial distance and the minimum pairwise distance between atoms.
        """
        if device:
            if self.max_min_dist_ratio:
                logger.warning(
                    "`max_min_dist_ratio` and `device` attributes should not be set simultaneously."
                )
            min_distance = device._min_distance
            max_radial_distance = device._max_radial_distance
            if max_radial_distance and min_distance:
                self.max_min_dist_ratio = max_radial_distance / min_distance
