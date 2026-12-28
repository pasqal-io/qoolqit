"""Collection of graph and matrix embedding algorithms."""

from __future__ import annotations

from .algorithms import BladeConfig, InteractionEmbedderConfig, SpringLayoutConfig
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
]
