# Defining custom embedders

In this notebook, you will learn how to:

- understand how the embedding module is structured,
- define a custom embedder from a function/algorithm and a config dataclass.

The [available embedders](<https://pasqal-io.github.io/qoolqit/main/fundamentals/embedding/index.md>) page described some pre-defined embedders. The embedding module in QoolQit is designed to be flexible and extendable to various forms of embedding algorithms developed for the Rydberg analog model, with potentially different inputs and outputs, and different configuration parameters. It is structured in three levels:

## Level 1: Concretizing the interface

The `BaseEmbedder` is the abstract base class for all embedders, but it is defined on generic input and output data types. It enforces the interface for all embedders by defining the `info` and `config` properties, as well as the `embed` method. It also defines abstract `validate_input` and `validate_output` methods that must be overridden by subclasses.

## Level 2: Concretizing input/output data

The next level is to define the concrete data types involved in the mapping, thus defining a *family* of embedders. Both families defined in QoolQit build on `GraphEmbedder`, which returns a `DataGraph` with coordinates. Its algorithm takes the data as a matrix (a graph is converted with `to_matrix()`) and returns the coordinates as an (N, 2) array. `validate_output` checks that it is a numpy array.

- `GraphToGraphEmbedder` takes a `DataGraph` as input.
- `MatrixToGraphEmbedder` takes a `np.ndarray` as input.

In both cases, `validate_input` is overridden to check the input is of the correct type. In the case of the `MatrixToGraphEmbedder`, conditions on the input matrix are also checked such as if the array has the right dimensions and is symmetric. Still, at this level, no specific embedding algorithm is defined.

In the future, more families of embedders can be defined that may require different input and output data types.

## Level 3: Concretizing the algorithm and config

The final level is defining concrete embedders, such as the ones we have used in the [available embedders page](<https://pasqal-io.github.io/qoolqit/main/fundamentals/embedding/index.md>). Here the requirement is to define a concrete function that maps the input matrix to an (N, 2) array of coordinates, along with any parameters required, and a config dataclass inheriting from `EmbedderConfig` holding all the configuration parameters.

Let's exemplify the case of defining a custom embedder in the family of graph to graph embedders.

```
from dataclasses import dataclass

import numpy as np

from qoolqit.embedding import GraphToGraphEmbedder
from qoolqit.embedding.base_embedder import EmbedderConfig
from qoolqit.graphs import DataGraph


def my_embedding_function(matrix: np.ndarray, radius: float) -> np.ndarray:
    """Place the nodes evenly on a circle.

    This docstring should be clear on the embedding logic, because it will be
    directly accessed by the embedder.info property.

    Args:
        matrix: the matrix to embed, one row per node.
        radius: the radius of the circle.
    """
    angles = 2 * np.pi * np.arange(len(matrix)) / len(matrix)
    return radius * np.column_stack([np.cos(angles), np.sin(angles)])


@dataclass
class MyEmbedderConfig(EmbedderConfig):
    """Configuration holding the parameters of `my_embedding_function`."""

    radius: float = 1.0


embedder = GraphToGraphEmbedder(my_embedding_function, MyEmbedderConfig())
print(embedder)
```

```
GraphToGraphEmbedder:
| Algorithm: my_embedding_function
| Config: MyEmbedderConfig(radius=1.0)
```

It can now be used like any other embedder.

```
print(embedder.info)

embedder.config.radius = 2.0

graph = DataGraph.random_er(5, 0.5)

embedded_graph = embedder.embed(graph)
```

```
-- Embedding algorithm docstring:

Place the nodes evenly on a circle.

This docstring should be clear on the embedding logic, because it will be
directly accessed by the embedder.info property.

Args:
    matrix: the matrix to embed, one row per node.
    radius: the radius of the circle.
```

To share this embedder or potentially add it to the QoolQit codebase, we might want to create a concrete embedder wrapper that users can easily import.

```
class MyNewEmbedder(GraphToGraphEmbedder):
    """Embedder bundling `my_embedding_function` with its default configuration."""

    def __init__(self):
        """Initialize the embedder with its embedding function and default configuration."""
        super().__init__(my_embedding_function, MyEmbedderConfig())
```

## Automatic validation

To define a custom embedder, the extra arguments in the embedding function (besides the data) must match the fields in the configuration dataclass, otherwise an error will be raised.

```
@dataclass
class MyWrongConfig(EmbedderConfig):
    """Configuration whose parameters don't match the embedding function's signature."""

    some_other_param: float = 1.0


try:
    wrong_embedder = GraphToGraphEmbedder(my_embedding_function, MyWrongConfig())
except TypeError as error:
    print(error)
```

```
Config MyWrongConfig is not compatible with the algorithm my_embedding_function, as not all configuration fields correspond to keyword arguments in the algorithm function.

Config MyWrongConfig keys:
    - some_other_param

Algorithm signature parameters:
    - radius
    - matrix
```

Furthermore, because we are defining an embedder in the `GraphToGraphEmbedder`, the input must be an instance of a `DataGraph`:

```
embedder = GraphToGraphEmbedder(my_embedding_function, MyEmbedderConfig())

try:
    data = 1.0  # Not a DataGraph
    embedded_data = embedder.embed(data)
except TypeError as error:
    print(error)
```

```
Embedding data of type <class 'float'> not supported by this embedder. GraphToGraphEmbedder requires data of type DataGraph.
```

The embedding function must also return the coordinates as a numpy array:

```
def my_wrong_embedding_function(matrix: np.ndarray, radius: float) -> list:
    """Invalid embedding function: returns a list instead of a numpy array."""
    return my_embedding_function(matrix, radius).tolist()  # Not a numpy array


embedder = GraphToGraphEmbedder(my_wrong_embedding_function, MyEmbedderConfig())

try:
    graph = DataGraph.random_er(5, 0.5)
    embedded_graph = embedder.embed(graph)
except TypeError as error:
    print(error)
```

```
Expected the embedding algorithm to return a numpy array of coordinates, got <class 'list'> instead.
```
