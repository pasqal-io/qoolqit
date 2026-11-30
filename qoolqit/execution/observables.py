"""Observables estimated from the measured bitstrings."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray


def occupation_from_bitstrings(
    counts: Mapping[str, int],
    p_false_pos: float = 0.0,
    p_false_neg: float = 0.0,
) -> NDArray[np.float64]:
    r"""Estimate the Rydberg occupation of each qubit from measured bitstrings.

    A QPU returns bitstrings only. This function gives the quantity that the
    [`Occupation`][qoolqit.execution.Occupation] observable returns on an emulator,
    $\langle n_i \rangle$ for each qubit $i$, and can correct it for the detection errors.

    With detection errors, qubit $i$ is read as 1 with probability

    $$
    p_i = \varepsilon + (1 - \varepsilon - \varepsilon') \langle n_i \rangle,
    $$

    where $\varepsilon$ is `p_false_pos` and $\varepsilon'$ is `p_false_neg`. The function
    inverts this relation, with $p_i$ the fraction of the bitstrings where qubit $i$ reads 1.
    Since $p_i$ carries shot noise, a corrected occupation can fall slightly below 0 or
    above 1.

    Args:
        counts: mapping of measured bitstrings to their counts, such as the
            `final_bitstrings` of the results of a job. Character `i` of a bitstring
            is the outcome for qubit `i`, with 1 for the Rydberg state.
        p_false_pos: probability of reading a qubit in the ground state as 1.
        p_false_neg: probability of reading a qubit in the Rydberg state as 0.

    Returns:
        The occupation of each qubit, in the order of the bitstrings.

    Raises:
        ValueError: if `counts` holds no shots, if its bitstrings have different lengths
            or characters other than 0 and 1, or if the two probabilities are not in
            [0, 1] with a sum below 1.

    Examples:
        The two probabilities are part of the noise model of a device:
        ```python
        from qoolqit.execution import occupation_from_bitstrings

        counts = {"10": 3, "11": 1}  # results.final_bitstrings
        occupation_from_bitstrings(counts)  # array([1.  , 0.25])
        occupation_from_bitstrings(counts, p_false_pos=0.01, p_false_neg=0.05)
        ```
    """
    if min(p_false_pos, p_false_neg) < 0 or p_false_pos + p_false_neg >= 1:
        raise ValueError(
            "p_false_pos and p_false_neg must be probabilities with a sum below 1, "
            f"got {p_false_pos} and {p_false_neg}"
        )
    shots = sum(counts.values())
    if shots == 0:
        raise ValueError("counts cannot be empty")
    if len({len(bitstring) for bitstring in counts}) > 1:
        raise ValueError("all bitstrings must have the same length")
    if not set().union(*counts) <= {"0", "1"}:
        raise ValueError("bitstrings must only contain 0 and 1")

    ones = np.array([[bit == "1" for bit in bitstring] for bitstring in counts], dtype=float)
    measured = np.array(list(counts.values())) @ ones / shots
    corrected: NDArray[np.float64] = (measured - p_false_pos) / (1 - p_false_pos - p_false_neg)
    return corrected
