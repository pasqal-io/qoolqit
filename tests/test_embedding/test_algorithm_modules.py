from __future__ import annotations

import inspect
from collections.abc import Callable
from types import ModuleType

import pytest

from qoolqit.embedding import (
    BladeConfig,
    InteractionEmbedderConfig,
    SpringLayoutConfig,
    algorithms,
    blade,
    interaction_embedding,
    spring_layout_embedding,
)
from qoolqit.embedding.base_embedder import EmbedderConfig


def test_algorithm_functions_do_not_replace_their_modules() -> None:
    for module in (
        algorithms.blade,
        algorithms.interaction_embedding,
        algorithms.spring_layout_embedding,
    ):
        assert isinstance(module, ModuleType)


@pytest.mark.parametrize(
    "algorithm, config",
    [
        (blade, BladeConfig()),
        (interaction_embedding, InteractionEmbedderConfig()),
        (spring_layout_embedding, SpringLayoutConfig()),
    ],
)
def test_algorithm_defaults_match_the_config(algorithm: Callable, config: EmbedderConfig) -> None:
    parameters = inspect.signature(algorithm).parameters
    for name, value in config.dict().items():
        assert parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        assert parameters[name].default == value
