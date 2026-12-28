"""Utility functions for graph coordinates and edges."""

from __future__ import annotations

import random
from collections.abc import Iterable
from itertools import product
from math import dist, hypot

import numpy as np

RELATIVE_TOLERANCE = 1e-7
"""Tolerance of `nearly_equal`, relative to the largest off-diagonal term."""


def nearly_equal(matrix: np.ndarray, other: np.ndarray) -> bool:
    """Whether two matrices are equal up to a tolerance relative to `matrix`.

    The tolerance is `RELATIVE_TOLERANCE` times the largest absolute off-diagonal term
    of `matrix`, so that the result does not depend on the scale of the matrix nor on
    its diagonal. Matrices of different shapes are not equal.
    """
    if matrix.shape != other.shape:
        return False
    off_diagonal = np.eye(*matrix.shape) == 0
    scale = np.max(np.abs(matrix[off_diagonal]), initial=0.0)
    return bool(np.allclose(matrix, other, rtol=0.0, atol=RELATIVE_TOLERANCE * scale))


def all_node_pairs(nodes: Iterable) -> set:
    """Return all pairs of nodes (u, v) where u < v.

    Arguments:
        nodes: set of node indices.
    """
    return set(filter(lambda x: x[0] < x[1], product(nodes, nodes)))


def distances(coords: dict, edge_list: Iterable) -> dict:
    """Return a dictionary of edge distances.

    Arguments:
        coords: dictionary of node coordinates.
        edge_list: edge list to compute the distances for.
    """
    return {edge: dist(coords[edge[0]], coords[edge[1]]) for edge in edge_list}


def radial_distances(coords: dict) -> dict:
    """Return a dictionary of node distances from the origin.

    Arguments:
        coords: dictionary of node coordinates.
    """
    return {key: hypot(*node) for key, node in coords.items()}


def scale_coords(coords: dict, scaling: float) -> dict:
    """Scale the coordinates by a given value.

    Arguments:
        coords: dictionary of node coordinates.
        scaling: value to scale by.
    """
    return {i: (c[0] * scaling, c[1] * scaling) for i, c in coords.items()}


def space_coords(coords: dict, spacing: float) -> dict:
    """Spaces the coordinates so the minimum distance is equal to a set spacing.

    Arguments:
        coords: dictionary of node coordinates.
        spacing: value to set as minimum distance.
    """
    pairs = all_node_pairs(list(coords.keys()))
    min_dist = min(distances(coords, pairs).values())
    scale_factor = spacing / min_dist
    return scale_coords(coords, scale_factor)


def random_coords(n: int, L: float = 1.0, *, rng: np.random.Generator | int | None = None) -> list:
    """Generate a random set of node coordinates on a square of side L.

    Arguments:
        n: number of coordinate pairs to generate.
        L: side of the square.
        rng: Random generator that draws the coordinates. When None, a new
            [`numpy.random.Generator`][numpy.random.Generator] is created using entropy
            from the operating system.
            Types other than `numpy.random.Generator`, like an integer seed, are passed
            to [`numpy.random.default_rng`][numpy.random.default_rng] to instantiate
            a `Generator`.
    """
    rng = np.random.default_rng(rng)
    x_coords = rng.uniform(low=-L / 2, high=L / 2, size=(n,)).tolist()
    y_coords = rng.uniform(low=-L / 2, high=L / 2, size=(n,)).tolist()
    return [(x, y) for x, y in zip(x_coords, y_coords, strict=True)]


def random_edge_list(nodes: Iterable, k: int) -> list:
    """Generates a random set of k edges linking items from a set of nodes."""
    all_edges = all_node_pairs(nodes)
    return random.sample(tuple(all_edges), k=k)
