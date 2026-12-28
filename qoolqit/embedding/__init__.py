"""Collection of graph and matrix embedding algorithms."""

from __future__ import annotations

from .algorithms import BladeConfig, InteractionEmbedderConfig, SpringLayoutConfig
from .algorithms.blade import blade
from .algorithms.interaction_embedding import interaction_embedding
from .algorithms.spring_layout_embedding import spring_layout_embedding
from .graph_embedder import GraphEmbedder, GraphToGraphEmbedder, SpringLayoutEmbedder
from .matrix_embedder import Blade, InteractionEmbedder, MatrixToGraphEmbedder

__all__ = [
    "Blade",
    "BladeConfig",
    "GraphEmbedder",
    "GraphToGraphEmbedder",
    "InteractionEmbedder",
    "InteractionEmbedderConfig",
    "MatrixToGraphEmbedder",
    "SpringLayoutConfig",
    "SpringLayoutEmbedder",
    "blade",
    "interaction_embedding",
    "spring_layout_embedding",
]
