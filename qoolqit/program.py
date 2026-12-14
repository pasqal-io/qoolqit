"""QuantumProgram: a register and a drive, compilable to a Pulser sequence."""

from __future__ import annotations

from typing import Literal

import matplotlib.pyplot as plt
from matplotlib.figure import FigureBase
from pulser.sequence.sequence import Sequence as PulserSequence

from qoolqit.devices import Device
from qoolqit.drive import Drive
from qoolqit.exceptions import CompilationError
from qoolqit.execution.compilation_functions import CompilerProfile
from qoolqit.execution.sequence_compiler import SequenceCompiler
from qoolqit.register import Register

__all__ = ["QuantumProgram"]


class QuantumProgram:
    """A program representing a Sequence acting on a Register of qubits.

    Arguments:
        register: the register of qubits, defining their positions.
        drive: the drive acting on qubits, defining amplitude, detuning and phase.
    """

    def __init__(
        self,
        register: Register,
        drive: Drive,
    ) -> None:
        """Initialize the program from a register and a drive."""
        if not isinstance(register, Register):
            raise TypeError(f"'register' must be a Register, not {type(register).__name__!r}.")
        self._register = register

        if not isinstance(drive, Drive):
            raise TypeError(f"'drive' must be a Drive, not {type(drive).__name__!r}.")
        if drive.dmm is not None:
            dmm_weights = drive.dmm.weights
            for qid in dmm_weights:
                if qid not in register.qubits:
                    raise ValueError(
                        "In this QuantumProgram, the drive's detuning modulator map (DMM) "
                        f"and the register do not match: qubit {qid} appears in the DMM "
                        "but is not defined in the register."
                    )

        self._drive = drive
        self._compiled_sequence: PulserSequence | None = None

    @property
    def register(self) -> Register:
        """The register of qubits."""
        return self._register

    @property
    def drive(self) -> Drive:
        """The driving waveforms."""
        return self._drive

    @property
    def is_compiled(self) -> bool:
        """Check if the program has been compiled."""
        return self._compiled_sequence is not None

    @property
    def compiled_sequence(self) -> PulserSequence:
        """The Pulser sequence compiled to a specific device."""
        if not self._compiled_sequence:
            raise ValueError(
                "Program has not been compiled. Please call program.compile_to(device)."
            )
        return self._compiled_sequence

    def __repr__(self) -> str:
        """Return a summary of the register, drive and compilation status."""
        header = "Quantum Program:\n"
        register = f"| {self._register.__repr__()}\n"
        drive = f"| Drive(duration = {self._drive.duration:.3f})\n"
        if self.is_compiled:
            compiled = f"| Compiled: {self.is_compiled}\n"
            device = f"| Device: {self._device.__repr__()}"
        else:
            compiled = f"| Compiled: {self.is_compiled}"
            device = ""
        return header + register + drive + compiled + device

    def compile_to(
        self,
        device: Device,
        profile: Literal["default", "max_energy"] | CompilerProfile = CompilerProfile.DEFAULT,
        device_max_duration_ratio: float | None = None,
    ) -> None:
        """Compiles the quantum program for execution on a specific device.

        The compilation process translates a program to make it runnable on a specific device:

        - Dimensionalization: Rescale the drive amplitude and the register positions to
            physical units compatible with the device.
        - Translation: Translate the program to a lower-level representation (Pulser) that
            can be executed on the device.

        There are two compilation profiles:

        - "default": Compile the program as it is. The drive and the register positions
            must respect the hardware constraints of the device which can be inspected
            using `device.specs()`. `CompilerProfile.WORKING_POINT` is a deprecated
            alias for this profile.
        - "max_energy": Scale the program to utilize the device's
            maximum capabilities. The drive amplitude and the register positions are rescaled
            to achieve respectively the maximum amplitude and the minimum pairwise distance
            compatible with the input program and the device's constraints.

        The following option does NOT preserve the input program, but rather adapts the program
        to the device's constraints. Programs compiled this way are not portable across devices.

        - device_max_duration_ratio: Rescale the drive duration to a fraction of the
            device's maximum allowed duration. Useful in adiabatic protocols where one simply
            seeks to minimize the time derivative of the drive's amplitude.

        Args:
            device: The target device for compilation. Must be a QoolQit Device.
            profile: The compilation profile used to translate the program.
                Defaults to `"default"`.
            device_max_duration_ratio: The fraction of the device's maximum allowed duration
                to set the program duration to, or None to leave it unset. Must be a number
                in the range (0, 1]. Can only be set if the device has a maximum allowed
                duration.

        Raises:
            TypeError: If `device` is not a QoolQit Device.
            ValueError: If `device_max_duration_ratio` is set but the device has no maximum
                allowed duration, or if it is not in the range (0, 1].
            CompilationError: If the compilation fails due to device constraints.
        """
        if not isinstance(device, Device):
            raise TypeError(
                f"'device' must be a QoolQit Device, not {type(device).__name__!r}. "
                "To use a Pulser device, wrap it with Device(pulser_device=...)."
            )

        if device_max_duration_ratio is not None:
            if device._max_duration is None:
                raise ValueError(
                    "Cannot set `device_max_duration_ratio` because the target device "
                    "does not have a maximum allowed duration."
                )
            if not (0 < device_max_duration_ratio <= 1):
                raise ValueError(
                    "`device_max_duration_ratio` must be between 0 and 1, "
                    f"got {device_max_duration_ratio} instead."
                )

        if self.drive.dmm is not None and not device.has_dmm:
            raise CompilationError(
                f"The drive has a DMM, but the device {device.name!r} has no DMM channel "
                "(`device.has_dmm` is False). Remove the DMM from the drive or compile to a "
                "device with a DMM channel, such as `AnalogDeviceWithDMM`."
            )

        profile = CompilerProfile(profile)

        compiler = SequenceCompiler(
            self.register, self.drive, device, profile, device_max_duration_ratio
        )
        self._device = device
        self._compiled_sequence = compiler.compile_sequence()

    def draw(
        self,
        *,
        compiled: bool = False,
        draw_blockade_radius: bool = False,
        fig: FigureBase | None = None,
    ) -> None:
        """Draw the program (register and drive side by side), or its compiled sequence.

        Args:
            compiled: Whether to draw the compiled pulser sequence instead of the program,
                in physical units with time in µs.
            draw_blockade_radius: Whether to draw the blockade disks on the register, for
                the blockade radius at the maximum drive amplitude Ω, that is Ω^(-1/6).
                See [`Register.draw`][qoolqit.register.Register.draw]. Ignored when
                `compiled=True`.
            fig: The figure or subfigure to draw the register and drive into. If None, a
                new pyplot figure is created. Ignored when `compiled=True`.
        """
        if not compiled:
            if fig is None:
                fig = plt.figure(layout="constrained")
            subfigs = fig.subfigures(1, 2, squeeze=False)
            blockade_radius = (
                self.drive.amplitude.max() ** (-1 / 6) if draw_blockade_radius else None
            )
            self.register.draw(blockade_radius=blockade_radius, ax=subfigs[0, 0].subplots())
            self.drive.draw(fig=subfigs[0, 1])
        else:
            if not self.is_compiled:
                raise ValueError(
                    "Program has not been compiled. Please call program.compile_to(device)."
                )
            else:
                _, fig_seq, _, _ = self.compiled_sequence._plot(
                    draw_phase_area=False,
                    draw_interp_pts=True,
                    draw_phase_shifts=False,
                    draw_register=False,
                    draw_input=True,
                    draw_modulation=True,
                    draw_phase_curve=True,
                    draw_detuning_maps=False,
                    draw_qubit_amp=False,
                    draw_qubit_det=False,
                    phase_modulated=False,
                )
                # Pulser labels sequences up to 10 µs in ns: show µs, as the docs do.
                time_ax = next((ax for ax in fig_seq.axes if ax.get_xlabel() == "t (ns)"), None)
                if time_ax is not None:
                    time_ax.set_xlabel(r"t ($\mu s$)")
                    for ax in fig_seq.axes:
                        # Every panel shares the time range, so that the cursor reads µs in all
                        # of them; the frame Pulser puts around each channel does not.
                        if ax.get_xlim() == time_ax.get_xlim():
                            ax.xaxis.set_major_formatter(lambda x, _: f"{x / 1000:g}")
