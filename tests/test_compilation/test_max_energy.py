"""Test the MAX_ENERGY compilation profile."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import ArrayLike
from pulser.sampler import sample
from pulser.sequence import Sequence as PulserSequence

from qoolqit import (
    AnalogDevice,
    Device,
    DigitalAnalogDevice,
    Drive,
    MockDevice,
    QuantumProgram,
    Register,
)
from qoolqit.exceptions import CompilationError
from qoolqit.execution.compilation_functions import CompilerProfile
from qoolqit.waveforms import ConstantWaveform, InterpolatedWaveform


class TestMaxEnergyCompilerProfile:
    profile = CompilerProfile.MAX_ENERGY

    @pytest.fixture(autouse=True)
    def program_factory(
        self,
        random_waveform_factory: Callable,
        random_linear_register_factory: Callable,
    ) -> Callable[[Device, int | np.random.Generator], QuantumProgram]:
        def _generate_program(
            device: Device,
            seed: int | np.random.Generator | None = None,
        ) -> QuantumProgram:
            rng = np.random.default_rng(seed)

            # set program bounds to generate a valid program
            specs = device.specs
            min_distance = specs["min_distance"] or 1.0
            max_amp = specs["max_amplitude"] or 0.226
            max_abs_det = specs["max_abs_detuning"] or 2.26
            max_duration = specs["max_duration"] or 330

            register = random_linear_register_factory(min_distance, seed=rng)
            amplitude = random_waveform_factory(0.0, max_amp, max_duration, seed=rng)
            detuning = random_waveform_factory(-max_abs_det, max_abs_det, max_duration, seed=rng)
            drive = Drive(amplitude=amplitude, detuning=detuning)
            program = QuantumProgram(register, drive)
            return program

        return _generate_program

    @pytest.mark.parametrize("device", [AnalogDevice(), DigitalAnalogDevice(), MockDevice()])
    def test_program_compilation(self, program_factory: Callable, device: Device) -> None:

        program = program_factory(device)
        assert not program.is_compiled

        with pytest.raises(ValueError, match="Program has not been compiled"):
            _ = program.compiled_sequence

        program.compile_to(device, profile=self.profile)
        assert program.is_compiled
        compiled_sequence = program.compiled_sequence
        assert isinstance(compiled_sequence, PulserSequence)

    def test_catch_compilation_error_max_abs_detuning(self) -> None:
        register = Register({"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
        amp_max_value = 0.5
        amplitude = ConstantWaveform(50, value=amp_max_value)
        detuning = ConstantWaveform(50, value=20.26)
        drive = Drive(amplitude=amplitude, detuning=detuning)
        program = QuantumProgram(register, drive)
        device = AnalogDevice()

        # maximum absolute detuning allowed for this program
        ENERGY = device._target_amp_adim / amp_max_value
        if device.specs["max_abs_detuning"]:
            max_abs_det_allowed = device.specs["max_abs_detuning"] / ENERGY
            with pytest.raises(
                CompilationError,
                match=(
                    f"To compile this program on the selected device `{device.name}`, "
                    f"set the maximum absolute detuning below {max_abs_det_allowed}"
                ),
            ):
                program.compile_to(AnalogDevice(), profile=self.profile)

    def test_catch_compilation_error_max_duration(self) -> None:
        register = Register({"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
        duration = 300
        amplitude = ConstantWaveform(duration, value=0.5)
        drive = Drive(amplitude=amplitude)
        program = QuantumProgram(register, drive)
        device = AnalogDevice()

        # maximum absolute detuning allowed for this program
        ENERGY = device._target_amp_adim / amplitude.max()
        if device.specs["max_duration"]:
            max_duration_allowed = device.specs["max_duration"] * ENERGY
            msg = (
                f"To compile this program on the selected device `{device.name}`, "
                f"set the drive's duration below {max_duration_allowed}"
            )
            with pytest.raises(CompilationError, match=msg):
                program.compile_to(AnalogDevice(), profile=self.profile)

    def test_catch_compilation_error_max_radial_distance(self) -> None:
        register = Register({"q0": (0.0, 0.0), "q1": (9.0, 0.0)})
        drive = Drive(amplitude=ConstantWaveform(13.0, 0.5))
        program = QuantumProgram(register, drive)
        device = AnalogDevice()

        # maximum radial distance allowed for this program
        ENERGY = device._target_amp_adim / drive.amplitude.max()
        if device.specs["max_radial_distance"]:
            max_radial_distance_allowed = device.specs["max_radial_distance"] * ENERGY ** (1 / 6)
            msg = (
                f"To compile this program on the selected device `{device.name}`, "
                f"the maximum radial distance must be below {max_radial_distance_allowed}"
            )
            with pytest.raises(CompilationError, match=msg):
                program.compile_to(AnalogDevice(), profile=self.profile)

    @pytest.mark.parametrize(
        "register",
        [
            Register.circle(8, spacing=1.1),
            Register.circle(32, spacing=1.3),
            Register.triangular(rows=8, atoms_per_row=8, spacing=1.5),
        ],
    )
    def test_compile_min_distance_round_off(self, register: Register) -> None:
        device = AnalogDevice()
        max_amplitude = device.specs["max_amplitude"]
        assert max_amplitude is not None
        # below max_amplitude / min_distance**6 the register is scaled to the minimum distance
        amplitude = 0.9 * max_amplitude / register.min_distance() ** 6
        program = QuantumProgram(register, Drive(amplitude=ConstantWaveform(25.0, amplitude)))
        program.compile_to(device=device, profile=self.profile)

    def test_compile_max_radial_distance_round_off(self) -> None:
        # rescaled radial limit 7.6 * 1.25 = 9.5 is computed as 9.499999999999998
        register = Register({"a": (0.0, 0.0), "b": (1.25, 0.0), "c": (9.5, 0.0)})
        # 0.05 < max_amplitude / 1.25**6: the register is scaled to the minimum distance
        program = QuantumProgram(register, Drive(amplitude=ConstantWaveform(25.0, 0.05)))
        program.compile_to(device=AnalogDevice(), profile=self.profile)

    @pytest.mark.parametrize("device", [AnalogDevice(), DigitalAnalogDevice(), MockDevice()])
    @pytest.mark.parametrize(
        "values",
        [
            [0.0, 0.5, 1.0, 0.5, 0.0],
            np.sin(np.linspace(0, 2 * np.pi, 10)) ** 2,
            [0.7504049424354939, 0.1, 0.1, 0.0],
        ],
    )
    def test_compilation_InterpolatedWaveform(self, device: Device, values: ArrayLike) -> None:
        register = Register.from_coordinates([[0, 0], [0, 1]])
        amp_wave = InterpolatedWaveform(duration=60.0, values=values)
        drive = Drive(amplitude=amp_wave)
        program = QuantumProgram(register=register, drive=drive)
        program.compile_to(device=device, profile=self.profile)

        # check this program is compiled to ~ device max amplitude
        if device._max_amp is not None:
            # extract sequence max amplitude
            seq_sample = sample(program.compiled_sequence)
            seq_max_amp = max(seq_sample.channel_samples["rydberg"].amp)

            # atol loosened because pulser 1.9 changed InterpolatedWaveform's sampling,
            # so the discretized peak no longer matches the analytical max as tightly.
            np.testing.assert_allclose(seq_max_amp, device._max_amp, atol=1e-5)
            assert seq_max_amp < device._max_amp
