from __future__ import annotations

import importlib
import inspect
import pkgutil
import random
import warnings
from collections.abc import Callable

import networkx as nx
import numpy as np
import pytest

import qoolqit
from qoolqit.embedding import (
    Blade,
    BladeConfig,
    InteractionEmbedder,
    InteractionEmbedderConfig,
    SpringLayoutConfig,
    SpringLayoutEmbedder,
    blade,
    interaction_embedding,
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


@pytest.mark.parametrize(
    "embedder, algorithm",
    [
        (Blade(BladeConfig(steps_per_round=10, rng=2718469135)), blade),
        (
            InteractionEmbedder(InteractionEmbedderConfig(maxiter=50, rng=2718469135)),
            interaction_embedding,
        ),
    ],
)
def test_embed_with_a_matrix_is_deprecated_and_gives_the_same_coords_as_its_replacements(
    embedder: Blade | InteractionEmbedder, algorithm: Callable
) -> None:
    matrix = np.array([[1.0, 0.5, 0.3], [0.5, 0.0, 2.0], [0.3, 2.0, 3.0]])
    with pytest.warns(DeprecationWarning, match="Passing a matrix to `embed`") as record:
        coords = embedder.embed(matrix).coords_array
    assert record[0].filename == __file__
    from_graph = embedder.embed(DataGraph.from_matrix(matrix)).coords_array
    np.testing.assert_array_equal(from_graph, coords, strict=True)
    from_algorithm = algorithm(matrix, **embedder.config.dict())
    np.testing.assert_array_equal(from_algorithm, coords, strict=True)


def test_interaction_embedding_seed_is_deprecated_and_gives_the_same_result_as_rng() -> None:
    target = DataGraph.from_coordinates([[0.0, 0.0], [1.0, 0.0], [0.3, 0.8]]).interaction_matrix()
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        config = InteractionEmbedderConfig(maxiter=50, seed=1443407942)
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = InteractionEmbedder(config).embed(DataGraph.from_matrix(target)).coords_array
    config = InteractionEmbedderConfig(maxiter=50, rng=1443407942)
    with_rng = InteractionEmbedder(config).embed(DataGraph.from_matrix(target)).coords_array
    np.testing.assert_array_equal(with_seed, with_rng, strict=True)


def test_bootstrap_error_seed_is_deprecated_and_gives_the_same_result_as_rng() -> None:
    counts = {"01": 30, "10": 20, "11": 5}
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = bootstrap_error(counts, occupation_from_bitstrings, seed=1443407942)
    with_rng = bootstrap_error(counts, occupation_from_bitstrings, rng=1443407942)
    np.testing.assert_array_equal(with_seed, with_rng, strict=True)


# networkx seeds a `random.Random` with the integer, which accepts negative integers.
@pytest.mark.parametrize("seed", [4018828468, -2065809644], ids=["positive", "negative"])
def test_random_er_seed_is_deprecated_and_passed_as_is_to_networkx(seed: int) -> None:
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = DataGraph.random_er(6, 0.5, seed=seed).to_matrix()
    legacy = nx.to_numpy_array(nx.erdos_renyi_graph(6, 0.5, seed))
    np.testing.assert_array_equal(with_seed, legacy, strict=True)


def test_spring_layout_seed_is_deprecated_and_passed_as_is_to_networkx() -> None:
    graph = DataGraph.random_er(6, 0.5, rng=1809858977)
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        config = SpringLayoutConfig(iterations=10, seed=3789045673)
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = SpringLayoutEmbedder(config).embed(graph).coords_array
    # The graph has no weights, so the embedding only wraps `nx.spring_layout`.
    positions = nx.spring_layout(
        graph, k=1, scale=None, iterations=10, threshold=1e-4, seed=3789045673
    )
    legacy = np.array(list(positions.values()))
    np.testing.assert_array_equal(with_seed, legacy, strict=True)


# Before `rng`, numpy already rejected negative seeds: networkx seeds a legacy
# `RandomState` with the integer, and the others call `np.random.default_rng`.
def test_interaction_embedding_negative_seed_is_still_rejected() -> None:
    target = DataGraph.from_coordinates([[0.0, 0.0], [1.0, 0.0], [0.3, 0.8]]).interaction_matrix()
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        config = InteractionEmbedderConfig(maxiter=50, seed=-2741566349)
    with (
        pytest.warns(DeprecationWarning, match="`seed` is deprecated"),
        pytest.raises(ValueError, match="non-negative"),
    ):
        InteractionEmbedder(config).embed(DataGraph.from_matrix(target))


def test_spring_layout_negative_seed_is_still_rejected() -> None:
    graph = DataGraph.random_er(6, 0.5, rng=1809858977)
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        config = SpringLayoutConfig(iterations=10, seed=-2741566349)
    with (
        pytest.warns(DeprecationWarning, match="`seed` is deprecated"),
        pytest.raises(ValueError, match="between 0 and"),
    ):
        SpringLayoutEmbedder(config).embed(graph)


def test_bootstrap_error_negative_seed_is_still_rejected() -> None:
    with (
        pytest.warns(DeprecationWarning, match="`seed` is deprecated"),
        pytest.raises(ValueError, match="non-negative"),
    ):
        bootstrap_error({"01": 30, "10": 20, "11": 5}, occupation_from_bitstrings, seed=-2741566349)


@pytest.mark.usefixtures("restore_global_random_states")
def test_random_er_without_seed_draws_from_python_global_random_state() -> None:
    random.seed(1274115523)
    matrix = DataGraph.random_er(6, 0.5).to_matrix()
    random.seed(1274115523)
    legacy = nx.to_numpy_array(nx.erdos_renyi_graph(6, 0.5))
    np.testing.assert_array_equal(matrix, legacy, strict=True)


@pytest.mark.usefixtures("restore_global_random_states")
def test_spring_layout_without_seed_draws_from_numpy_global_random_state() -> None:
    graph = DataGraph.random_er(6, 0.5, rng=1809858977)
    np.random.seed(3567890582)  # noqa: NPY002 (the global state under test)
    embedded = SpringLayoutEmbedder(SpringLayoutConfig(iterations=10)).embed(graph).coords_array
    np.random.seed(3567890582)  # noqa: NPY002 (the global state under test)
    # The graph has no weights, so the embedding only wraps `nx.spring_layout`.
    positions = nx.spring_layout(graph, k=1, scale=None, iterations=10, threshold=1e-4)
    legacy = np.array(list(positions.values()))
    np.testing.assert_array_equal(embedded, legacy, strict=True)


@pytest.mark.usefixtures("restore_global_random_states")
def test_spring_layout_config_accepts_an_explicit_seed_none() -> None:
    graph = DataGraph.random_er(6, 0.5, rng=1809858977)
    np.random.seed(2523840684)  # noqa: NPY002 (the global state under test)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no DeprecationWarning for seed=None
        config = SpringLayoutConfig(iterations=10, threshold=1e-4, seed=None)
        embedded = SpringLayoutEmbedder(config).embed(graph).coords_array
    np.random.seed(2523840684)  # noqa: NPY002 (the global state under test)
    positions = nx.spring_layout(graph, k=1, scale=None, iterations=10, threshold=1e-4)
    legacy = np.array(list(positions.values()))
    np.testing.assert_array_equal(embedded, legacy, strict=True)


def test_random_er_seed_and_rng_cannot_both_be_set() -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        DataGraph.random_er(6, 0.5, seed=3950963651, rng=770218663)


def test_interaction_embedding_config_seed_and_rng_cannot_both_be_set() -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        InteractionEmbedderConfig(seed=3950963651, rng=770218663)


def test_spring_layout_config_seed_and_rng_cannot_both_be_set() -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        SpringLayoutConfig(seed=3950963651, rng=770218663)


def test_bootstrap_error_seed_and_rng_cannot_both_be_set() -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        bootstrap_error(
            {"01": 30, "10": 20, "11": 5},
            occupation_from_bitstrings,
            seed=3950963651,
            rng=770218663,
        )


def test_seed_set_on_a_config_after_construction_is_used() -> None:
    target = DataGraph.from_coordinates([[0.0, 0.0], [1.0, 0.0], [0.3, 0.8]]).interaction_matrix()
    config = InteractionEmbedderConfig(maxiter=50)
    config.seed = 38709824
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = InteractionEmbedder(config).embed(DataGraph.from_matrix(target)).coords_array
    config = InteractionEmbedderConfig(maxiter=50, rng=38709824)
    with_rng = InteractionEmbedder(config).embed(DataGraph.from_matrix(target)).coords_array
    np.testing.assert_array_equal(with_seed, with_rng, strict=True)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: DataGraph.random_er(6, 0.5, seed=1697061322), id="random_er"),
        pytest.param(lambda: DataGraph.random_er(6, 0.5, 1697061322), id="random_er_positional"),
        pytest.param(lambda: DataGraph.random_er(6, 0.5, seed=0), id="random_er_zero"),
        pytest.param(
            lambda: bootstrap_error(
                {"01": 3, "10": 2}, occupation_from_bitstrings, seed=1697061322
            ),
            id="bootstrap_error",
        ),
        pytest.param(lambda: InteractionEmbedderConfig(seed=1697061322), id="interaction_config"),
        pytest.param(lambda: SpringLayoutConfig(seed=1697061322), id="spring_config"),
    ],
)
def test_seed_deprecation_warning_points_to_the_caller(call: Callable[[], object]) -> None:
    # Python only shows a DeprecationWarning by default when it points to `__main__`.
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated") as record:
        call()
    assert {warning.filename for warning in record} == {__file__}


def test_seed_set_on_a_config_with_rng_is_rejected_when_embedding() -> None:
    config = SpringLayoutConfig(rng=1697061322)
    config.seed = 2178679261
    graph = DataGraph.random_er(6, 0.5, rng=4200345668)

    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        SpringLayoutEmbedder(config).embed(graph)


def test_bootstrap_error_seed_and_rng_are_checked_before_the_counts() -> None:
    with pytest.raises(TypeError, match="`seed` and `rng` cannot both be set"):
        bootstrap_error({}, occupation_from_bitstrings, seed=2178679261, rng=1697061322)


def test_bootstrap_error_generator_as_seed_is_deprecated_and_still_used() -> None:
    counts = {"01": 30, "10": 20, "11": 5}
    with pytest.warns(DeprecationWarning, match="`seed` is deprecated"):
        with_seed = bootstrap_error(
            counts, occupation_from_bitstrings, seed=np.random.default_rng(2178679261)
        )
    with_rng = bootstrap_error(counts, occupation_from_bitstrings, rng=2178679261)
    np.testing.assert_array_equal(with_seed, with_rng, strict=True)


# The only callables of `qoolqit` with a `seed` parameter, deprecated in favor of `rng`.
# Remove them in v2, along with `qoolqit._rng`.
ALLOWED_SEED_USERS = {
    "qoolqit._rng._check_seed",
    "qoolqit.embedding.algorithms.interaction_embedding.InteractionEmbedderConfig",
    "qoolqit.embedding.algorithms.spring_layout_embedding.SpringLayoutConfig",
    "qoolqit.graphs.data_graph.DataGraph.random_er",
    "qoolqit.postprocessing.bootstrap_error",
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
                    name = getattr(member, "__qualname__", repr(member))
                    found.add(f"{module.__name__}.{name}")
    return found


def test_no_new_seed_parameter() -> None:
    # New code takes `rng`, following SPEC 7: see `qoolqit._rng`.
    assert _seed_users() == ALLOWED_SEED_USERS
