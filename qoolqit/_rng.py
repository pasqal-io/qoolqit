"""Transition of the `seed` parameters to `rng`, following SPEC 7.

See https://scientific-python.org/specs/spec-0007/.
"""

from __future__ import annotations

import functools
import warnings
from collections.abc import Callable
from typing import Any, ParamSpec, TypeVar

import numpy as np

P = ParamSpec("P")
R = TypeVar("R")


def _seed_to_rng(
    seed: np.random.Generator | int | None,
    rng: np.random.Generator | int | None,
    *,
    stacklevel: int,
) -> np.random.Generator | int | None:
    """Return `rng`, or the deprecated `seed` if it is set, with a `DeprecationWarning`.

    Raises:
        TypeError: if both `seed` and `rng` are set.
    """
    if seed is None:
        return rng
    if rng is not None:
        raise TypeError("`seed` and `rng` cannot both be set: pass `rng` only.")
    warnings.warn(
        "`seed` is deprecated and will be removed in v2. Use `rng` instead.",
        DeprecationWarning,
        stacklevel=stacklevel + 1,
    )
    return seed


def _transition_to_rng(fun: Callable[P, R]) -> Callable[P, R]:
    """Accept the deprecated keyword `seed` in a function whose parameter is now `rng`.

    A `seed` that is not None is passed as `rng`, with a `DeprecationWarning`. The
    position of `rng` is the former position of `seed`, so positional calls keep working
    without a warning.

    The point of the decorator is to remove `seed` from the function's own signature:
    the function only declares and uses `rng`, and the decorator handles `seed` before
    the call. Removing `seed` from the functions in v2 then means removing the decorator,
    with no change to the functions themselves. The configs' `seed` fields, and the
    `seed` exception in `BaseEmbedder`, are removed separately. Type checkers see the
    function's signature, without `seed`, through `ParamSpec`. `BaseEmbedder` checks
    that every config field is a parameter of the algorithm, so it skips `seed`.

    This is a simplified version of SPEC 7's `_transition_to_rng`. It keeps the
    `DeprecationWarning` for the old keyword and the `TypeError` when both are passed.
    It drops:

    - The `FutureWarning`s that announce a change of results, for positional use and
      when `np.random.seed` was used. All the functions normalize `rng` with
      `np.random.default_rng`, so `None` no longer draws from a global random state.
      This changes the results of `DataGraph.random_er` and the spring layout, which
      used to pass `seed` as is to networkx: for an integer, and for `None` after
      `np.random.seed` or `random.seed`. The release notes announce it instead.
    - The `end_version` phases, in which `rng` is first added without warnings until all
      supported versions have it. Here the warning starts at once, with v2 as the end.
    - The normalization of `rng`, which the functions do themselves.

    Unlike SPEC 7, an explicit `seed=None` is ignored rather than treated as the old
    keyword, since `config.dict()` always passes `seed=None` to the algorithm.
    """

    @functools.wraps(fun)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        seed: Any = kwargs.pop("seed", None)
        if seed is not None:
            rng: Any = kwargs.get("rng")
            kwargs["rng"] = _seed_to_rng(seed, rng, stacklevel=2)
        return fun(*args, **kwargs)

    return wrapper
