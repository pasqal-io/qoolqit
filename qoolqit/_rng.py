"""Deprecation of the `seed` parameters in favor of `rng`, following SPEC 7.

See https://scientific-python.org/specs/spec-0007/.

Until v2, the functions and configs keep `seed` with its old behavior, and add `rng`.
v2 removes `seed`, and with it this module.
"""

from __future__ import annotations

import warnings

import numpy as np


def _check_seed(
    seed: np.random.Generator | int | None,
    rng: np.random.Generator | int | None,
    *,
    stacklevel: int,
) -> None:
    """Warn that `seed` is deprecated if it is set.

    Raises:
        TypeError: if both `seed` and `rng` are set.
    """
    if seed is None:
        return
    if rng is not None:
        raise TypeError("`seed` and `rng` cannot both be set: pass `rng` only.")
    warnings.warn(
        "`seed` is deprecated and will be removed in v2. Use `rng` instead, which can give"
        " different results for the same integer: see the docstring.",
        DeprecationWarning,
        stacklevel=stacklevel + 1,
    )
