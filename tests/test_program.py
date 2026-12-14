from __future__ import annotations

from collections.abc import Callable

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.patches import Circle
from pulser.sequence import Sequence as PulserSequence

from qoolqit import AnalogDevice, DigitalAnalogDevice, MockDevice
from qoolqit.devices import Device
from qoolqit.drive import DetuningMapModulator, Drive
from qoolqit.exceptions import CompilationError
from qoolqit.execution.compilation_functions import CompilerProfile
from qoolqit.graphs import DataGraph
from qoolqit.program import QuantumProgram
from qoolqit.register import Register
from qoolqit.waveforms import ConstantWaveform


def test_program_init() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    drive = Drive(amplitude=ConstantWaveform(1.0, 1.0), detuning=ConstantWaveform(1.005, 1.0))
    program = QuantumProgram(register=register, drive=drive)
    assert program.register == register
    assert program.drive == drive
    assert not program.is_compiled

    with pytest.raises(ValueError, match="Program has not been compiled"):
        _ = program.compiled_sequence


def test_program_draw_register_and_drive() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    drive = Drive(amplitude=ConstantWaveform(1.0, 1.0), detuning=ConstantWaveform(1.005, 1.0))
    program = QuantumProgram(register=register, drive=drive)

    fig = plt.figure()
    program.draw(fig=fig)
    register_fig, drive_fig = fig.subfigs
    assert len(register_fig.axes) == 1
    assert len(drive_fig.axes) == 2  # amplitude and detuning
    plt.close(fig)


# Pulser draws sequences up to 10 µs with times in ns, and longer ones in µs: on MockDevice a
# duration of 100 compiles to 288 ns and 10000 to 28.8 µs.
@pytest.mark.parametrize(("duration", "drawn_in_ns"), [(100.0, True), (10000.0, False)])
def test_program_draw_compiled_time_in_microseconds(duration: float, drawn_in_ns: bool) -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    drive = Drive(
        amplitude=ConstantWaveform(duration, 1.0), detuning=ConstantWaveform(duration, 0.5)
    )
    program = QuantumProgram(register=register, drive=drive)
    program.compile_to(MockDevice())
    us = 1000 if drawn_in_ns else 1  # one µs, in the units of the plotted data

    program.draw(compiled=True)
    fig = plt.gcf()
    fig.canvas.draw()
    (time_ax,) = [ax for ax in fig.axes if ax.get_xlabel()]
    assert time_ax.get_xlabel() == r"t ($\mu s$)"

    # every tick is labelled with its position in µs
    ticks = [
        (position, label.get_text())
        for position, label in zip(time_ax.get_xticks(), time_ax.get_xticklabels(), strict=True)
        if label.get_text()
    ]
    assert len(ticks) > 2
    for position, text in ticks:
        assert float(text.replace("\N{MINUS SIGN}", "-")) == pytest.approx(position / us)

    # the amplitude and detuning panels both read µs, e.g. under the cursor
    x_end = time_ax.get_xlim()[1]
    panels = [ax for ax in fig.axes if ax.get_xlim() == time_ax.get_xlim()]
    assert len(panels) == 2
    for panel in panels:
        assert float(panel.format_xdata(x_end)) == pytest.approx(x_end / us, rel=1e-2)
    # Pulser's frame around each channel is not a time axis: it is left as it was
    frames = [ax for ax in fig.axes if ax not in panels]
    assert frames
    for frame in frames:
        assert float(frame.format_xdata(1.0)) == pytest.approx(1.0, rel=1e-2)
    plt.close(fig)


def test_program_draw_blockade_radius() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    omega = 0.3
    drive = Drive(amplitude=ConstantWaveform(1.0, omega))
    program = QuantumProgram(register=register, drive=drive)

    fig = plt.figure()
    program.draw(fig=fig, draw_blockade_radius=True)
    (register_ax,) = fig.subfigs[0].axes
    circles = [p for p in register_ax.patches if isinstance(p, Circle)]
    assert len(circles) == register.n_qubits
    np.testing.assert_allclose([c.radius for c in circles], omega ** (-1 / 6) / 2)
    plt.close(fig)


def test_program_init_wrong_type() -> None:
    register = Register(qubits={"q0": (-0.5, 0.0), "q1": (0.5, 0.0)})
    drive = Drive(amplitude=ConstantWaveform(10.0, 1.0), detuning=ConstantWaveform(10.0, -1.0))

    with pytest.raises(TypeError, match="'register' must be a Register, not 'int'"):
        QuantumProgram(register=123, drive=drive)  # type: ignore [arg-type]

    with pytest.raises(TypeError, match="'drive' must be a Drive, not 'int'"):
        QuantumProgram(register=register, drive=123)  # type: ignore [arg-type]


@pytest.mark.parametrize(
    "device",
    [DigitalAnalogDevice(), MockDevice()],
)
def test_compiler_dmm(
    device: Device,
    dmm_program: Callable[[], QuantumProgram],
) -> None:
    program = dmm_program()
    if device.has_dmm:
        program.compile_to(device, profile=CompilerProfile.MAX_ENERGY)
        assert program.is_compiled
        assert isinstance(program.compiled_sequence, PulserSequence)
    else:
        with pytest.raises(CompilationError):
            program.compile_to(device, profile=CompilerProfile.MAX_ENERGY)


def test_compiled_sequence_with_small_delays() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})

    drive = Drive(amplitude=ConstantWaveform(1.0, 1.0), detuning=ConstantWaveform(1.0, 1.0))
    drive_small_delay = Drive(
        amplitude=ConstantWaveform(1.0, 1.0), detuning=ConstantWaveform(1.005, 1.0)
    )

    program = QuantumProgram(register=register, drive=drive)
    program.compile_to(device=AnalogDevice(), profile=CompilerProfile.MAX_ENERGY)
    program_small_delay = QuantumProgram(register=register, drive=drive_small_delay)
    program_small_delay.compile_to(device=AnalogDevice(), profile=CompilerProfile.MAX_ENERGY)

    # delays < 1 ns are not added to the pulser sequence
    pulser_duration = program.compiled_sequence.get_duration()
    pulser_duration_small_delay = program_small_delay.compiled_sequence.get_duration()
    assert pulser_duration == pulser_duration_small_delay


@pytest.mark.parametrize("ratio", [0.33, 0.5, 1.0])
def test_compile_to_max_duration_ratio(ratio: float) -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    drive = Drive(amplitude=ConstantWaveform(2.0, 1.0))
    program = QuantumProgram(register=register, drive=drive)
    device = AnalogDevice()
    assert device._max_duration == 6.0  # µs

    expected_max_duration = round(ratio * 6000)  # ns, as Pulser counts it

    program.compile_to(
        device=device, profile=CompilerProfile.MAX_ENERGY, device_max_duration_ratio=ratio
    )
    assert program.is_compiled
    assert program.compiled_sequence.get_duration() == expected_max_duration


@pytest.mark.parametrize("duration", [2.0, 33.33, 1000.0])
def test_compile_to_max_duration(duration: float) -> None:
    reg = Register.from_graph(DataGraph.line(2))
    amp = ConstantWaveform(duration=duration, value=0.2)
    drive = Drive(amplitude=amp)
    program = QuantumProgram(reg, drive)
    program.compile_to(
        AnalogDevice(), profile=CompilerProfile.DEFAULT, device_max_duration_ratio=1.0
    )

    assert program.is_compiled
    assert program.compiled_sequence.get_duration() == 6000


def test_max_duration_ratio_error() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.0, 0.0)})
    drive = Drive(amplitude=ConstantWaveform(2.0, 1.0))
    program = QuantumProgram(register=register, drive=drive)

    with pytest.raises(ValueError, match="`device_max_duration_ratio` must be between 0 and 1,"):
        program.compile_to(
            device=AnalogDevice(),
            profile=CompilerProfile.MAX_ENERGY,
            device_max_duration_ratio=-0.1,
        )

    with pytest.raises(ValueError, match="Cannot set `device_max_duration_ratio`"):
        program.compile_to(device=MockDevice(), device_max_duration_ratio=0.5)


def test_program_with_dmm_init() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.3, 0.0)})

    valid_weights = {"q0": 0.1, "q1": 0.2}

    dmm = DetuningMapModulator(waveform=ConstantWaveform(4.0, -1.0), weights=valid_weights)
    drive = Drive(
        amplitude=ConstantWaveform(5.0, 1.0), detuning=ConstantWaveform(5.0, 1.0), dmm=dmm
    )
    program = QuantumProgram(register=register, drive=drive)
    assert program.register == register
    assert program.drive == drive


def test_program_with_dmm_invalid_qubit_id() -> None:
    register = Register(qubits={"q0": (0.0, 0.0), "q1": (1.3, 0.0)})

    invalid_weights = {"q0": 0.1, "q1": 0.2, "wrong_qubit_id": 0.3}

    dmm = DetuningMapModulator(waveform=ConstantWaveform(4.0, -1.0), weights=invalid_weights)
    drive = Drive(
        amplitude=ConstantWaveform(5.0, 1.0), detuning=ConstantWaveform(5.0, 1.0), dmm=dmm
    )
    with pytest.raises(
        ValueError,
        match="qubit wrong_qubit_id appears in the DMM but is not defined in the register",
    ):
        QuantumProgram(register=register, drive=drive)
