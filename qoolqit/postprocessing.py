"""Observables estimated from the measured bitstrings."""

from __future__ import annotations

from collections.abc import Callable, Mapping

import numpy as np
import numpy.typing as npt

from qoolqit._rng import _check_seed


def occupation_from_bitstrings(
    counts: Mapping[str, int],
    *,
    p_false_pos: float = 0.0,
    p_false_neg: float = 0.0,
) -> npt.NDArray[np.float64]:
    r"""Estimate the Rydberg occupation of each qubit from measured bitstrings.

    Corrects for detection errors by inverting
    $p_i = \varepsilon + (1 - \varepsilon - \varepsilon') \langle n_i \rangle$,
    where $p_i$ is the fraction of bitstrings in which qubit $i$ reads 1.

    Args:
        counts: measured bitstrings and their counts, e.g. `results.final_bitstrings`.
        p_false_pos: probability $\varepsilon$ of reading a ground-state qubit as 1.
        p_false_neg: probability $\varepsilon'$ of reading a Rydberg-state qubit as 0.

    Returns:
        The occupation of each qubit, in the order of the bitstrings, not clipped to [0, 1].

    Raises:
        ValueError: If the detection errors are not probabilities with a sum below 1, if
            `counts` is empty, or if the bitstrings differ in length or contain characters
            other than 0 and 1.
    """
    if min(p_false_pos, p_false_neg) < 0 or p_false_pos + p_false_neg >= 1:
        raise ValueError(
            "p_false_pos and p_false_neg must be probabilities with a sum below 1, "
            f"got {p_false_pos} and {p_false_neg}"
        )
    if sum(counts.values()) == 0:
        raise ValueError("counts cannot be empty")
    if len({len(bitstring) for bitstring in counts}) > 1:
        raise ValueError("all bitstrings must have the same length")
    if not set().union(*counts) <= {"0", "1"}:
        raise ValueError("bitstrings must only contain 0 and 1")

    ones = np.array([list(bitstring) for bitstring in counts], dtype=float)
    measured_occupation = np.average(ones, axis=0, weights=list(counts.values()))
    corrected_occupation: npt.NDArray[np.float64] = (measured_occupation - p_false_pos) / (
        1 - p_false_pos - p_false_neg
    )
    return corrected_occupation


def correlation_matrix_from_bitstrings(
    counts: Mapping[str, int],
    *,
    p_false_pos: float = 0.0,
    p_false_neg: float = 0.0,
) -> npt.NDArray[np.float64]:
    r"""Estimate the correlations $\langle n_i n_j \rangle$ from measured bitstrings.

    For $i \neq j$, corrects for detection errors, assumed independent between qubits, with

    $$
    \langle n_i n_j \rangle = \frac{(1 - \varepsilon)^2 p^{11}_{ij} + \varepsilon^2 p^{00}_{ij}
    - \varepsilon (1 - \varepsilon) p^{01}_{ij}}{(1 - \varepsilon - \varepsilon')^2},
    $$

    where $p^{11}_{ij}$, $p^{00}_{ij}$ and $p^{01}_{ij}$ are the fractions of bitstrings in
    which qubits $i$ and $j$ both read 1, both read 0, and read differently.

    Args:
        counts: measured bitstrings and their counts, e.g. `results.final_bitstrings`.
        p_false_pos: probability $\varepsilon$ of reading a ground-state qubit as 1.
        p_false_neg: probability $\varepsilon'$ of reading a Rydberg-state qubit as 0.

    Returns:
        The matrix of correlations, in the order of the bitstrings, not clipped to [0, 1].
        Its diagonal is the occupation given by
        [`occupation_from_bitstrings`][qoolqit.postprocessing.occupation_from_bitstrings].

    Raises:
        ValueError: If the detection errors are not probabilities with a sum below 1, if
            `counts` is empty, or if the bitstrings differ in length or contain characters
            other than 0 and 1.
    """
    # Also validates the inputs.
    corrected_occupation = occupation_from_bitstrings(
        counts, p_false_pos=p_false_pos, p_false_neg=p_false_neg
    )

    ones = np.array([list(bitstring) for bitstring in counts], dtype=float)
    weights = np.array(list(counts.values()))[:, None] / sum(counts.values())
    both_one = (weights * ones).T @ ones
    both_zero = (weights * (1 - ones)).T @ (1 - ones)
    different = 1 - both_one - both_zero
    corrected_correlation: npt.NDArray[np.float64] = (
        (1 - p_false_pos) ** 2 * both_one
        + p_false_pos**2 * both_zero
        - p_false_pos * (1 - p_false_pos) * different
    ) / (1 - p_false_pos - p_false_neg) ** 2
    np.fill_diagonal(corrected_correlation, corrected_occupation)
    return corrected_correlation


def bootstrap_error(
    counts: Mapping[str, int],
    observable: Callable[[dict[str, int]], npt.NDArray[np.float64] | float],
    *,
    n_resamples: int = 100,
    seed: int | np.random.Generator | None = None,
    rng: np.random.Generator | int | None = None,
) -> npt.NDArray[np.float64]:
    """Estimate the shot-noise error of an observable computed from measured bitstrings.

    Resamples the shots with replacement and returns the standard deviation of the
    observable over the resamplings. Only the shot noise is accounted for.

    Args:
        counts: measured bitstrings and their counts, e.g. `results.final_bitstrings`.
        observable: function of the counts, e.g. `occupation_from_bitstrings`.
        n_resamples: number of resamplings.
        seed: deprecated, use `rng` instead, which gives the same results.
        rng: random generator that draws the resamplings. When None, a new
            [`numpy.random.Generator`][numpy.random.Generator] is created using
            entropy from the operating system. Types other than
            `numpy.random.Generator`, like an integer seed, are passed to
            [`numpy.random.default_rng`][numpy.random.default_rng] to instantiate a
            `Generator`.

    Returns:
        One standard deviation of the observable, as an array with the shape of its output.

    Raises:
        ValueError: If `counts` is empty or `n_resamples` is below 2.
        TypeError: If both `seed` and `rng` are set.

    Note:
        The returned error is itself uncertain, because it is estimated from a finite number
        of resamplings: its relative uncertainty is about `1 / sqrt(2 * n_resamples)`. The
        default of 100 gives 7%, enough for an error bar quoted with one or two significant
        digits. For a relative uncertainty `p`, use about `1 / (2 * p**2)` resamplings, e.g.
        200 for 5% or 1250 for 2%; the run time grows linearly with `n_resamples`.

    Examples:
        Shot-noise error of the connected correlations, corrected for detection errors:
        ```python
        import numpy as np

        from qoolqit.postprocessing import (
            bootstrap_error,
            correlation_matrix_from_bitstrings,
            occupation_from_bitstrings,
        )


        def connected_correlations(counts):
            occupation = occupation_from_bitstrings(counts, p_false_pos=0.01, p_false_neg=0.05)
            correlations = correlation_matrix_from_bitstrings(
                counts, p_false_pos=0.01, p_false_neg=0.05
            )
            return correlations - np.outer(occupation, occupation)


        counts = results.final_bitstrings
        value = connected_correlations(counts)
        error = bootstrap_error(
            counts, connected_correlations, rng=np.random.default_rng(2531035777)
        )
        ```
    """
    _check_seed(seed, rng, stacklevel=2)
    shots = sum(counts.values())
    if shots == 0:
        raise ValueError("counts cannot be empty")
    if n_resamples < 2:
        raise ValueError("n_resamples must be at least 2")

    probabilities = np.array(list(counts.values())) / shots
    rng = np.random.default_rng(seed if rng is None else rng)
    resampled_observables = []
    for _ in range(n_resamples):
        draw = rng.multinomial(shots, probabilities)
        resampled_counts = {b: n for b, n in zip(counts, draw.tolist(), strict=True) if n}
        resampled_observables.append(observable(resampled_counts))
    error = np.std(np.array(resampled_observables), axis=0, ddof=1)
    # np.std returns a scalar, not an array, when the observable is a float.
    return np.asarray(error, dtype=np.float64)
