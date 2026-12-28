"""Embedding algorithms and their configurations."""

from __future__ import annotations

from .blade import BladeConfig
from .interaction_embedding import InteractionEmbedderConfig
from .spring_layout_embedding import SpringLayoutConfig

# Re-export the configs only: each function would replace the module of the same name.
__all__ = ["BladeConfig", "InteractionEmbedderConfig", "SpringLayoutConfig"]
