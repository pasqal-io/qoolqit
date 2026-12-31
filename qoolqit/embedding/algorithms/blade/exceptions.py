"""Exceptions raised by the BLaDE embedding algorithm."""

from __future__ import annotations

import warnings

import numpy as np


class BladeError(Exception):
    """Base class for exceptions raised by the BLaDE algorithm."""


class DistanceRatioError(BladeError):
    """Raised when an optimization constraint could not be satisfied.

    The partial result is still accessible via the `positions` attribute,
    and may be used or plotted by the user.

    Attributes:
        positions: The positions computed by the algorithm despite the unmet constraint.
    """

    def __init__(
        self, *, required_ratio: float, output_ratio: float, positions: np.ndarray
    ) -> None:
        """Initialize the exception with the distance ratios and the computed positions."""
        super().__init__(
            f"The output distance ratio {output_ratio} of BLaDE is higher than the "
            f"required {required_ratio}. "
            "You may still access the positions via the `positions` attribute of this exception.",
        )
        self._positions = positions

    @property
    def positions(self) -> np.ndarray:
        """The positions computed by the algorithm despite the unmet constraint."""
        return self._positions


class DuplicatePositionsError(BladeError):
    """Raised when two nodes have identical positions (zero pairwise distance).

    Attributes:
        step: Index of the step whose input positions contain a duplicate, i.e. the
            duplicate was produced by the previous step (or by the initialization or
            the PCA for the first step of a round).
        min_distance: The minimum pairwise distance found.
    """

    def __init__(self, *, step: int, min_distance: float) -> None:
        """Initialize the exception with the step and the minimum pairwise distance."""
        super().__init__(
            f"BLaDE produced duplicate positions: minimum pairwise distance {min_distance!r} "
            f"in the input positions of step {step}."
        )
        self.step = step
        self.min_distance = min_distance


_RENAMED: dict[str, type[BladeError]] = {
    "BladeException": BladeError,
    "DistanceRatioException": DistanceRatioError,
}


# TODO(v2): remove the old names.
def __getattr__(name: str) -> type[BladeError]:
    if name in _RENAMED:
        new = _RENAMED[name]
        warnings.warn(
            f"{name} is deprecated and will be removed in v2. Use {new.__name__} instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return new
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
