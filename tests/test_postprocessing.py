from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from pulser import NoiseModel

from qoolqit import ConstantWaveform, Drive, MockDevice, QuantumProgram, Register
from qoolqit.execution import (
    BackendType,
    CorrelationMatrix,
    EmulationConfig,
    LocalEmulator,
    Occupation,
)
from qoolqit.postprocessing import (
    bootstrap_error,
    correlation_matrix_from_bitstrings,
    occupation_from_bitstrings,
)


def test_occupation_is_the_fraction_of_ones_without_detection_errors() -> None:
    counts = {"10": 3, "11": 1}
    np.testing.assert_allclose(occupation_from_bitstrings(counts), [1.0, 0.25])


def test_occupation_is_corrected_for_detection_errors() -> None:
    occupation = np.array([0.0, 1.0, 0.5])
    p_false_pos, p_false_neg = 0.02, 0.1
    # Probability of reading each qubit as 1, with the two detection errors.
    measured = p_false_pos * (1 - occupation) + (1 - p_false_neg) * occupation
    # 1000 shots where qubit i reads 1 in exactly the first 1000 * measured[i] of them.
    ones = np.rint(1000 * measured).astype(int)
    counts = Counter("".join("1" if shot < n else "0" for n in ones) for shot in range(1000))

    corrected = occupation_from_bitstrings(counts, p_false_pos=p_false_pos, p_false_neg=p_false_neg)

    np.testing.assert_allclose(corrected, occupation, atol=1e-12)


def test_occupation_matches_the_emulated_one_despite_detection_errors() -> None:
    p_false_pos, p_false_neg = 0.05, 0.3
    # Three atoms in a row at uneven distances, so that each ends at a different occupation.
    register = Register.from_coordinates([(0, 0), (1, 0), (2.2, 0)])
    drive = Drive(amplitude=ConstantWaveform(5, 0.7 * np.pi / 5))
    program = QuantumProgram(register, drive)
    program.compile_to(device=MockDevice())
    noise_model = NoiseModel(p_false_pos=p_false_pos, p_false_neg=p_false_neg)
    emulation_config: EmulationConfig = EmulationConfig(
        observables=(Occupation(),), noise_model=noise_model
    )
    emulator = LocalEmulator(
        backend_type=BackendType.QutipBackendV2, emulation_config=emulation_config, num_shots=20000
    )

    results = emulator.run(program).results()
    counts = results.final_bitstrings

    # The emulated occupation has no detection errors, the sampled bitstrings do.
    raw = occupation_from_bitstrings(counts)
    corrected = occupation_from_bitstrings(counts, p_false_pos=p_false_pos, p_false_neg=p_false_neg)
    expected = np.asarray(results.occupation[-1], dtype=float)
    assert np.all(np.abs(raw - expected) > 0.1)
    # The shot noise of the corrected value has a standard deviation of 0.005.
    np.testing.assert_allclose(corrected, expected, atol=0.03)


@pytest.mark.parametrize(
    "counts, message",
    [
        ({}, "counts cannot be empty"),
        ({"00": 0, "01": 0}, "counts cannot be empty"),
        ({"00": 1, "011": 2}, "same length"),
        ({"0a": 1}, "only contain 0 and 1"),
    ],
)
def test_occupation_rejects_invalid_counts(counts: dict[str, int], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        occupation_from_bitstrings(counts)


@pytest.mark.parametrize(
    "p_false_pos, p_false_neg",
    [(-0.1, 0.0), (0.0, 1.2), (0.5, 0.5), (0.7, 0.6)],
)
def test_occupation_rejects_invalid_detection_errors(
    p_false_pos: float, p_false_neg: float
) -> None:
    with pytest.raises(ValueError, match="p_false_pos and p_false_neg"):
        occupation_from_bitstrings({"01": 1}, p_false_pos=p_false_pos, p_false_neg=p_false_neg)


def test_correlation_matrix_is_the_fraction_of_shared_ones_without_detection_errors() -> None:
    counts = {"10": 3, "11": 1}
    np.testing.assert_allclose(
        correlation_matrix_from_bitstrings(counts), [[1.0, 0.25], [0.25, 0.25]]
    )


def test_correlation_matrix_is_corrected_for_detection_errors() -> None:
    p_false_pos, p_false_neg = 0.1, 0.2
    # Probabilities of the states 00, 01, 10 and 11 of two qubits.
    state = np.array([0.1, 0.2, 0.3, 0.4])
    # Probability of each outcome (row) for each state of one qubit (column).
    readout = np.array([[1 - p_false_pos, p_false_neg], [p_false_pos, 1 - p_false_neg]])
    measured = np.kron(readout, readout) @ state
    shots = np.rint(10000 * measured).astype(int).tolist()
    counts = dict(zip(["00", "01", "10", "11"], shots, strict=True))

    corrected = correlation_matrix_from_bitstrings(
        counts, p_false_pos=p_false_pos, p_false_neg=p_false_neg
    )

    # Occupations 0.3 + 0.4 and 0.2 + 0.4 on the diagonal, probability of 11 elsewhere.
    np.testing.assert_allclose(corrected, [[0.7, 0.4], [0.4, 0.6]], atol=1e-12)


def test_correlation_matrix_matches_the_emulated_one_despite_detection_errors() -> None:
    p_false_pos, p_false_neg = 0.05, 0.2
    # Three atoms in a row at uneven distances, so that each ends at a different occupation.
    register = Register.from_coordinates([(0, 0), (1, 0), (2.2, 0)])
    drive = Drive(amplitude=ConstantWaveform(5, 0.7 * np.pi / 5))
    program = QuantumProgram(register, drive)
    program.compile_to(device=MockDevice())
    noise_model = NoiseModel(p_false_pos=p_false_pos, p_false_neg=p_false_neg)
    emulation_config: EmulationConfig = EmulationConfig(
        observables=(CorrelationMatrix(),), noise_model=noise_model
    )
    emulator = LocalEmulator(
        backend_type=BackendType.QutipBackendV2, emulation_config=emulation_config, num_shots=20000
    )

    results = emulator.run(program).results()
    counts = results.final_bitstrings

    # The emulated correlations have no detection errors, the sampled bitstrings do.
    raw = correlation_matrix_from_bitstrings(counts)
    corrected = correlation_matrix_from_bitstrings(
        counts, p_false_pos=p_false_pos, p_false_neg=p_false_neg
    )
    expected = np.asarray(results.correlation_matrix[-1], dtype=float)
    assert not np.allclose(raw, expected, atol=0.03)
    # The shot noise of the corrected values has a standard deviation of at most 0.006.
    np.testing.assert_allclose(corrected, expected, atol=0.03)


def test_correlation_matrix_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="same length"):
        correlation_matrix_from_bitstrings({"00": 1, "011": 2})
    with pytest.raises(ValueError, match="p_false_pos and p_false_neg"):
        correlation_matrix_from_bitstrings({"01": 1}, p_false_pos=0.5, p_false_neg=0.5)


def test_bootstrap_error_matches_the_shot_noise_of_an_occupation() -> None:
    counts = {"1": 300, "0": 700}

    error = bootstrap_error(counts, occupation_from_bitstrings, n_resamples=2000, seed=0)

    # Standard deviation of the fraction of ones over 1000 shots.
    np.testing.assert_allclose(error, [np.sqrt(0.3 * 0.7 / 1000)], rtol=0.1)


def test_bootstrap_error_is_reproducible_with_a_seed() -> None:
    counts = {"10": 3, "11": 1, "00": 6}

    first = bootstrap_error(counts, occupation_from_bitstrings, seed=1)
    second = bootstrap_error(counts, occupation_from_bitstrings, seed=1)
    other = bootstrap_error(counts, occupation_from_bitstrings, seed=np.random.default_rng(2))

    np.testing.assert_array_equal(first, second)
    assert not np.array_equal(first, other)


def test_bootstrap_error_has_the_shape_of_the_observable() -> None:
    counts = {"100": 3, "110": 1, "001": 6}
    assert bootstrap_error(counts, correlation_matrix_from_bitstrings, seed=0).shape == (3, 3)
    scalar_error = bootstrap_error(counts, lambda c: float(len(c)), seed=0)
    assert isinstance(scalar_error, np.ndarray)
    assert scalar_error.shape == ()


def test_bootstrap_error_is_zero_when_all_the_shots_are_equal() -> None:
    np.testing.assert_array_equal(
        bootstrap_error({"101": 50}, occupation_from_bitstrings, seed=0), [0.0, 0.0, 0.0]
    )


def test_bootstrap_error_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="counts cannot be empty"):
        bootstrap_error({}, occupation_from_bitstrings)
    with pytest.raises(ValueError, match="n_resamples must be at least 2"):
        bootstrap_error({"01": 1}, occupation_from_bitstrings, n_resamples=1)
