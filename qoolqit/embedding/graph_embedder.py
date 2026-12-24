"""Embedders mapping data to a graph with coordinates."""

from __future__ import annotations

import numpy as np
from typing_extensions import override

from qoolqit.graphs import DataGraph

from .algorithms import SpringLayoutConfig, spring_layout_embedding
from .algorithms.blade.blade import _symmetric_interaction_matrix
from .base_embedder import BaseEmbedder, ConfigType


class GraphEmbedder(BaseEmbedder[DataGraph | np.ndarray, DataGraph, ConfigType]):
    """Base class of the embedders that return a graph with coordinates.

    The algorithm takes an N x N matrix and returns the node coordinates as an (N, 2)
    array. A graph input is passed to it as `to_matrix()`, so its edge weights are the
    interactions to embed.
    """

    @override
    def validate_output(self, result: object) -> None:
        """Checks that the algorithm returned a 2D numpy array of coordinates.

        Raises:
            TypeError: if `result` is not a numpy array.
            ValueError: if `result` is not 2D.
        """
        if not isinstance(result, np.ndarray):
            raise TypeError(
                "Expected the embedding algorithm to return a numpy array of coordinates, "
                f"got {type(result)} instead."
            )
        if result.ndim != 2:
            raise ValueError(
                "Expected the embedding algorithm to return one row of coordinates per node, "
                f"got an array of shape {result.shape}."
            )

    @override
    def embed(self, data: DataGraph | np.ndarray) -> DataGraph:
        """Return a graph with coordinates that embeds the data.

        Validates the input, runs the embedding algorithm on the matrix, and validates its
        output.

        Args:
            data: the graph or the matrix to embed.

        Returns:
            For a graph, a copy of it with the coordinates set. For a matrix,
            `DataGraph.from_matrix(data)` with the coordinates set: the off-diagonal
            entries are the edge weights, and the diagonal the node weights.
        """
        self.validate_input(data)
        matrix = data.to_matrix() if isinstance(data, DataGraph) else data
        coords = self.algorithm(matrix, **self.config.dict())
        self.validate_output(coords)
        if len(coords) != len(matrix):
            raise ValueError(
                "Expected the embedding algorithm to return one row of coordinates per node "
                f"({len(matrix)}), got an array of shape {coords.shape}."
            )
        if isinstance(data, DataGraph):
            graph: DataGraph = data.copy()
        else:
            # `from_matrix` requires an exactly symmetric matrix: mirror a triangular one
            # (`Blade` accepts it), and put back the diagonal that this helper drops.
            symmetric = _symmetric_interaction_matrix(data) + np.diag(np.diag(data))
            graph = DataGraph.from_matrix(symmetric)
        graph.coords = coords.tolist()
        return graph


class GraphToGraphEmbedder(GraphEmbedder[ConfigType]):
    """A family of embedders that map a graph to a graph.

    Focused on unit-disk graph embedding, where the goal is to find a set of coordinates
    for a graph that has no coordinates, such that the final unit-disk edges matches the
    set of edges in the original graph.

    A custom algorithm and configuration can be set at initialization.
    """

    @override
    def validate_input(self, data: object) -> None:
        if not isinstance(data, DataGraph):
            raise TypeError(
                f"Embedding data of type {type(data)} not supported by this embedder. "
                f"{self.__class__.__name__} requires data of type DataGraph."
            )


class SpringLayoutEmbedder(GraphToGraphEmbedder[SpringLayoutConfig]):
    """A graph to graph embedder using the spring layout algorithm."""

    def __init__(self, config: SpringLayoutConfig | None = None) -> None:
        """Inits SpringLayoutEmbedder."""
        super().__init__(spring_layout_embedding, config=config or SpringLayoutConfig())
