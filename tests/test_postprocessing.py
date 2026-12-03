from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from pulser import NoiseModel

from qoolqit import ConstantWaveform, Drive, MockDevice, QuantumProgram, Register
from qoolqit.execution import BackendType, EmulationConfig, LocalEmulator, Occupation
from qoolqit.postprocessing import occupation_from_bitstrings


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
