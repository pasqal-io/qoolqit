"""Embedders fitting the interactions of a graph, or of a matrix (deprecated)."""

from __future__ import annotations

import numpy as np
from typing_extensions import override

from qoolqit.graphs import DataGraph

from .algorithms._matrices import nearly_equal
from .algorithms.blade import BladeConfig, blade
from .algorithms.blade._core import _symmetric_interaction_matrix
from .algorithms.interaction_embedding import InteractionEmbedderConfig, interaction_embedding
from .base_embedder import ConfigType
from .graph_embedder import GraphEmbedder


class MatrixToGraphEmbedder(GraphEmbedder[ConfigType]):
    """A family of embedders that map a graph, or a matrix (deprecated), to a graph.

    A custom algorithm and configuration can be set at initialization.
    """

    @override
    def validate_input(self, data: object) -> None:
        """Checks that the data is a graph or a symmetric 2D numpy array.

        Raises:
            TypeError: if `data` is neither a graph nor a numpy array.
            ValueError: if `data` is an array that is not 2D or not symmetric.
        """
        if isinstance(data, DataGraph):
            return
        if not isinstance(data, np.ndarray):
            raise TypeError(
                f"Data of type {type(data)} not supported. {self.__class__.__name__} "
                "requires data of type DataGraph."
            )
        if data.ndim != 2:
            raise ValueError("Data must be a 2D matrix.")
        if not nearly_equal(data, data.T):
            raise ValueError("Data must be a symmetric matrix.")


class InteractionEmbedder(MatrixToGraphEmbedder[InteractionEmbedderConfig]):
    """An embedder using the interaction embedding algorithm.

    For the complete list of arguments, see the configuration,
    [`InteractionEmbedderConfig`][qoolqit.embedding.InteractionEmbedderConfig], or the
    signature of the algorithm,
    [`interaction_embedding`][qoolqit.embedding.interaction_embedding].

    Starting positions are random unless `x0` is set in the config. For reproducible
    results, set `rng` to a seeded generator:

    ```python
    import numpy as np
    from qoolqit.embedding import InteractionEmbedder, InteractionEmbedderConfig
    from qoolqit.graphs import DataGraph

    graph = DataGraph([(0, 1), (0, 2), (1, 2)])
    graph.edge_weights = {(0, 1): 1.0, (0, 2): 0.5, (1, 2): 0.2}
    embedder = InteractionEmbedder(
        InteractionEmbedderConfig(rng=np.random.default_rng(3256389021))
    )
    embedded_graph = embedder.embed(graph)
    ```

    The graph can also be defined from a symmetric matrix:

    ```python
    import numpy as np
    from qoolqit.embedding import InteractionEmbedder, InteractionEmbedderConfig
    from qoolqit.graphs import DataGraph

    matrix = np.array([[0.0, 1.0, 0.5], [1.0, 0.0, 0.2], [0.5, 0.2, 0.0]])
    graph = DataGraph.from_matrix(matrix)
    embedder = InteractionEmbedder(
        InteractionEmbedderConfig(rng=np.random.default_rng(3256389021))
    )
    embedded_graph = embedder.embed(graph)
    ```

    Note:
        To work with matrices and get the coordinates directly, use the algorithm
        instead: [`interaction_embedding`][qoolqit.embedding.interaction_embedding].
    """

    def __init__(self, config: InteractionEmbedderConfig | None = None) -> None:
        """Inits InteractionEmbedder.

        Args:
            config: configuration for the interaction embedding. Defaults are used if None.
        """
        super().__init__(interaction_embedding, config=config or InteractionEmbedderConfig())


class Blade(MatrixToGraphEmbedder[BladeConfig]):
    """An embedder using the BLaDE algorithm.

    For the complete list of arguments, see the configuration,
    [`BladeConfig`][qoolqit.embedding.BladeConfig], or the signature of the algorithm,
    [`blade`][qoolqit.embedding.blade].

    Starting positions are random unless `starting_positions` is set in the config, and
    so are the values of added dimensions. For reproducible results, set `rng` to a
    seeded generator:

    ```python
    import numpy as np
    from qoolqit.embedding import Blade, BladeConfig
    from qoolqit.graphs import DataGraph

    graph = DataGraph([(0, 1), (0, 2), (1, 2)])
    graph.edge_weights = {(0, 1): 1.0, (0, 2): 0.5, (1, 2): 0.2}
    embedder = Blade(BladeConfig(rng=np.random.default_rng(946191669)))
    embedded_graph = embedder.embed(graph)
    ```

    The graph can also be defined from a symmetric matrix:

    ```python
    import numpy as np
    from qoolqit.embedding import Blade, BladeConfig
    from qoolqit.graphs import DataGraph

    matrix = np.array([[0.0, 1.0, 0.5], [1.0, 0.0, 0.2], [0.5, 0.2, 0.0]])
    graph = DataGraph.from_matrix(matrix)
    embedder = Blade(BladeConfig(rng=np.random.default_rng(946191669)))
    embedded_graph = embedder.embed(graph)
    ```

    Note:
        To work with matrices and get the coordinates directly, use the algorithm
        instead: [`blade`][qoolqit.embedding.blade].
    """

    def __init__(self, config: BladeConfig | None = None) -> None:
        """Inits Blade.

        Args:
            config (BladeConfig): configuration object for the BLaDE algorithm.
        """
        super().__init__(blade, config=config or BladeConfig())

    @override
    def validate_input(self, data: object) -> None:
        """Checks that the data is a graph, or a symmetric or triangular 2D numpy array.

        Raises:
            TypeError: if `data` is neither a graph nor a numpy array.
            ValueError: if `data` is an array that is not square 2D, or neither symmetric
                nor triangular.
        """
        if isinstance(data, DataGraph):
            return
        if not isinstance(data, np.ndarray):
            raise TypeError(
                f"Data of type {type(data)} not supported. {self.__class__.__name__} "
                "requires data of type DataGraph."
            )
        _symmetric_interaction_matrix(data)
