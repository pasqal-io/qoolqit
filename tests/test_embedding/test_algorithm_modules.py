from __future__ import annotations

from types import ModuleType

from qoolqit.embedding import algorithms


def test_algorithm_functions_do_not_replace_their_modules() -> None:
    for module in (
        algorithms.blade,
        algorithms.interaction_embedding,
        algorithms.spring_layout_embedding,
    ):
        assert isinstance(module, ModuleType)
