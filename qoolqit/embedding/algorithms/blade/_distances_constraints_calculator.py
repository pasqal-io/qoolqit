from __future__ import annotations

import dataclasses

import numpy as np

from ._drawing import plot_differences
from ._helpers import distance_matrix_from_positions, normalized_interaction


def compute_best_scaling_for_qubo(
    target_interactions: np.ndarray,
    embedded_interactions: np.ndarray,
    filter_differences: bool = True,
    draw_differences: bool = False,
) -> float:
    """Computes the best scaling factor on the positions.

    The best scaling factor minimizes the distance between the target and
    the embedded interactions.
    """
    embedded_interactions_triu = embedded_interactions[
        np.triu_indices_from(embedded_interactions, k=1)
    ]
    target_interactions_triu = target_interactions[np.triu_indices_from(target_interactions, k=1)]

    differences = embedded_interactions_triu - target_interactions_triu

    percent = 100 - 2 / (len(target_interactions) - 1) * 10
    percentile = np.percentile(differences, percent)

    difference_ceiling = np.maximum(0.0, percentile)

    if filter_differences:
        weights = np.ones_like(differences)
        np.divide(
            difference_ceiling, differences, out=weights, where=differences > difference_ceiling
        )
    else:
        weights = np.ones_like(differences)

    if draw_differences:
        plot_differences(differences)

    best_scaling = (
        np.sum(weights * embedded_interactions_triu**2)
        / np.sum(weights * embedded_interactions_triu * target_interactions_triu)
    ) ** (1 / 6)

    best_scaling = np.clip(best_scaling, 0.1, 10)

    assert np.isfinite(best_scaling)
    assert best_scaling > 0

    return float(best_scaling)


def compute_best_scaling_for_pos(
    target_interactions: np.ndarray,
    positions: np.ndarray,
    draw_differences: bool = False,
    distance_matrix: np.ndarray | None = None,
) -> float:
    """Computes the best scaling factor on the positions.

    The best scaling factor minimizes the distance between the target
    interactions and the interactions defined by the input positions.
    If set, `distance_matrix` contains the pairwise distances of `positions`.
    """
    if distance_matrix is None:
        distance_matrix = distance_matrix_from_positions(positions)
    current_weights = normalized_interaction(distance_matrix)

    return compute_best_scaling_for_qubo(
        target_interactions=target_interactions,
        embedded_interactions=current_weights,
        draw_differences=draw_differences,
    )


@dataclasses.dataclass
class DistancesConstraintsCalculator:
    target_interactions: np.ndarray
    starting_min: float | None
    starting_ratio: float | None
    final_ratio: float | None = None
    current_min: float | None = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        if self.final_ratio is not None:
            assert self.starting_min is not None
            self.current_min = self.starting_min
        else:
            self.starting_ratio = None
            self.current_min = None

    def compute_scaling_min_max(
        self,
        positions: np.ndarray,
        step_cursor: float,
        draw_differences: bool = False,
        distance_matrix: np.ndarray | None = None,
    ) -> tuple[float, float | None, float | None]:
        """Computes the scaling and the new minimum and maximum distances.

        Computes the best scaling factor on the positions and the new
        minimum and maximum distances to enforce corresponding to the progress
        defined by `step_cursor`. Step_cursor is between 0 (start)
        and 1 (end). If set, `distance_matrix` contains the pairwise distances
        of `positions`.
        """
        assert 0 <= step_cursor <= 1

        if self.final_ratio is None:
            return 1, None, None

        assert self.starting_ratio is not None
        assert self.current_min is not None

        step_ratio = self.final_ratio + (1 - step_cursor) * (self.starting_ratio - self.final_ratio)

        scaling_factor = compute_best_scaling_for_pos(
            target_interactions=self.target_interactions,
            positions=positions,
            draw_differences=draw_differences,
            distance_matrix=distance_matrix,
        )

        scaled_min = self.current_min * scaling_factor
        self.current_min, current_max = scaled_min, scaled_min * step_ratio

        return scaling_factor, self.current_min, current_max
