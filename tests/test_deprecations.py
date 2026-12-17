from __future__ import annotations

import importlib
import inspect
import pkgutil
from collections.abc import Callable
from typing import Any

import numpy as np
import pytest

import qoolqit
from qoolqit.embedding import (
    InteractionEmbedder,
    InteractionEmbedderConfig,
    SpringLayoutConfig,
    SpringLayoutEmbedder,
)
from qoolqit.graphs import DataGraph
from qoolqit.postprocessing import bootstrap_error, occupation_from_bitstrings
from qoolqit.waveforms import (
    BlackmanWaveform,
    ConstantWaveform,
    DelayWaveform,
    InterpolatedWaveform,
    PiecewiseLinearWaveform,
    RampWaveform,
)


@pytest.mark.parametrize(
    "deprecated_name, expected_type",
    [
        ("Blackman", BlackmanWaveform),
        ("Constant", ConstantWaveform),
        ("Delay", DelayWaveform),
        ("Interpolated", InterpolatedWaveform),
        ("PiecewiseLinear", PiecewiseLinearWaveform),
        ("Ramp", RampWaveform),
    ],
)
def test_waveforms_deprecation_warning(deprecated_name: str, expected_type: type) -> None:
    with pytest.warns(DeprecationWarning, match=f"{deprecated_name} is deprecated"):
        cls = getattr(qoolqit, deprecated_name)
        assert cls is expected_type


def _er_edges(**kwargs: Any) -> np.ndarray:
    return np.array(sorted(DataGraph.random_er(6, 0.5, **kwargs).edges))


def _interaction_coords(config: InteractionEmbedderConfig) -> np.ndarray:
    coords = [[0.0, 0.0], [1.0, 0.0], [0.3, 0.8]]
    target = DataGraph.from_coordinates(coords).interaction_matrix()
    return np.array(list(InteractionEmbedder(config).embed(target).coords.values()))


def _interaction(**kwargs: Any) -> np.ndarray:
    return _interaction_coords(InteractionEmbedderConfig(maxiter=50, **kwargs))


def _spring(**kwargs: Any) -> np.ndarray:
    graph = DataGraph.random_er(6, 0.5, rng=1809858977)
    embedder = SpringLayoutEmbedder(SpringLayoutConfig(iterations=10, **kwargs))
    return np.array(list(embedder.embed(graph).coords.values()))


def _bootstrap(**kwargs: Any) -> np.ndarray:
    return bootstrap_error({"01": 30, "10": 20, "11": 5}, occupation_from_bitstrings, **kwargs)


SEED_USERS = [_er_edges, _interaction, _spring, _bootstrap]


@pytest.mark.parametrize("compute", SEED_USERS)
def test_seed_is_deprecated_and_gives_the_same_result_as_rng(
    compute: Callable[..., np.ndarray],
) -> None:
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = compute(seed=692714424)
    np.testing.assert_array_equal(with_seed, compute(rng=692714424), strict=True)


@pytest.mark.parametrize("compute", SEED_USERS)
def test_seed_and_rng_cannot_both_be_set(compute: Callable[..., np.ndarray]) -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        compute(seed=692714424, rng=692714424)


def test_seed_set_on_a_config_after_construction_is_used() -> None:
    config = InteractionEmbedderConfig(maxiter=50)
    config.seed = 692714424
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = _interaction_coords(config)
    np.testing.assert_array_equal(with_seed, _interaction(rng=692714424), strict=True)


# The only callables of `qoolqit` with a `seed` parameter, deprecated in favor of `rng`.
# Remove the two configs in v2, along with the deprecated `seed` fields.
ALLOWED_SEED_USERS = {
    "qoolqit._rng._seed_to_rng",
    "qoolqit.embedding.algorithms.interaction_embedding.InteractionEmbedderConfig",
    "qoolqit.embedding.algorithms.spring_layout_embedding.SpringLayoutConfig",
}


def _seed_users() -> set[str]:
    """Qualified names of the functions, methods and classes of `qoolqit` taking `seed`."""
    found = set()
    for info in pkgutil.walk_packages(qoolqit.__path__, "qoolqit."):
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            if not callable(obj) or getattr(obj, "__module__", None) != module.__name__:
                continue
            members = [obj]
            if inspect.isclass(obj):
                # The class signature already covers `__init__`.
                members += [getattr(obj, name) for name in vars(obj) if name != "__init__"]
            for member in members:
                try:
                    parameters = inspect.signature(member).parameters
                except (TypeError, ValueError):  # not callable, or no signature
                    continue
                if "seed" in parameters:
                    found.add(f"{module.__name__}.{member.__qualname__}")
    return found


def test_no_new_seed_parameter() -> None:
    # New code takes `rng`, following SPEC 7: see `qoolqit._rng`.
    assert _seed_users() == ALLOWED_SEED_USERS
