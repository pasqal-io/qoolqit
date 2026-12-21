"""Drive Hamiltonian (amplitude, detuning, phase) and its Detuning Map Modulator (DMM)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import FigureBase

from qoolqit.waveforms import CompositeWaveform, ConstantWaveform, DelayWaveform, Waveform

__all__ = ["DetuningMapModulator", "Drive"]


def _mod_2pi(x: float) -> float:
    """Reduce x modulo 2π to [0, 2π).

    Float rounding can make tiny negative values wrap to exactly 2π, so those are
    mapped to 0.

    Args:
        x: The value to reduce.
    """
    x = float(x) % math.tau
    return 0.0 if x >= math.tau else x


@dataclass(frozen=True)
class DetuningMapModulator:
    """A weighted detuning for the Detuning Map Modulator (DMM).

    Not every device has a DMM channel: compiling a drive with a DMM to a device without
    one raises a [`CompilationError`][qoolqit.exceptions.CompilationError], see
    [`Device.has_dmm`][qoolqit.devices.Device.has_dmm].

    Args:
        waveform: The waveform for this detuning. Must be negative for all times.
        weights: A dictionary associating detuning weights to qubits.
            Each weight must be in [0, 1], where 0 means that the waveform is ignored for
            this qubit and 1 means that the waveform is fully applied to this qubit.

    See https://docs.pasqal.com/pulser/tutorials/dmm/ for details on DMM.
    """

    waveform: Waveform
    weights: dict[Any, float]

    def __post_init__(self) -> None:
        """Check that the waveform is non-positive and the weights are in [0, 1]."""
        if self.waveform.max() > 0:
            raise ValueError("`waveform` must be negative for all times.")
        if any(weight < 0 or weight > 1 for weight in self.weights.values()):
            raise ValueError("`weights` must be a dictionary of values in [0, 1].")


class Drive:
    """The drive Hamiltonian acting over a duration."""

    def __init__(
        self,
        *,
        amplitude: Waveform,
        detuning: Waveform | None = None,
        dmm: DetuningMapModulator | None = None,
        phase: float = 0.0,
    ) -> None:
        """Initialize a Drive.

        The Drive specifies the control parameters for the time-dependent drive Hamiltonian
        in the Rydberg model
        (see https://docs.pasqal.com/qoolqit/get_started/qoolqit_model/ for details),

        H_drive(t) = Σᵢ [Ω(t)/2 (cos φ σˣᵢ + sin φ σʸᵢ)] - Σᵢ [δ(t) + εᵢ Δ(t)] nᵢ

        representing:
        - Amplitude Ω(t): Controls the Rabi frequency that drives qubits.
        - Detuning δ(t): Controls the energy offset of the Rydberg state.
        - dmm εᵢ, Δ(t): Detuning Map Modulator (DMM) for additional qubit-specific detunings.
        - Phase φ: Global phase applied to the amplitude term.

        Args:
            amplitude: Time-dependent amplitude waveform Ω(t) representing the Rabi frequency.
                Controls the strength of the coupling between ground and Rydberg states.
                Must be positive for all times.
            detuning: Time-dependent detuning waveform δ(t) representing the energy offset
                of the Rydberg state relative to resonance. If None, defaults to zero
                detuning (Delay waveform) for the duration of the amplitude.
            dmm: DetuningMapModulator instance for additional negative detuning waveform Δ(t) ≤ 0
                applied to individual qubits as specified by its `weights` attribute εᵢ.
                Compiling to a device without a DMM channel raises a
                [`CompilationError`][qoolqit.exceptions.CompilationError], see
                [`Device.has_dmm`][qoolqit.devices.Device.has_dmm].
            phase: Global phase φ applied to the amplitude term in the Hamiltonian.
                Defaults to 0.0 (no phase). Normalized to [0, 2π) and stored as a
                ConstantWaveform spanning the full duration of the drive.

        Raises:
            TypeError: If amplitude or detuning are not Waveform instances.
            ValueError: If the amplitude waveform has negative values, or if the phase
                is not finite.

        Note:
            - All arguments must be passed as keyword arguments.
            - If amplitude and detuning have different durations, the shorter one is
              automatically extended with a Delay to match the longer duration.
            - DetuningMapModulator waveform must be negative for all times
                (≤ 0) as it represents energy shifts below the resonance.

        Example:
            >>> from qoolqit import Drive
            >>> from qoolqit.waveforms import ConstantWaveform, RampWaveform
            >>>
            >>> # Simple constant drive
            >>> drive = Drive(amplitude=ConstantWaveform(10.0, 1.5))
            >>>
            >>> # Drive with time-varying amplitude and detuning
            >>> amp = RampWaveform(5.0, 0.0, 2.0)
            >>> det = ConstantWaveform(5.0, -1.0)
            >>> drive = Drive(amplitude=amp, detuning=det, phase=0.5)
        """
        for arg in [amplitude, detuning]:
            if arg is not None and not isinstance(arg, Waveform):
                raise TypeError("'amplitude' and 'detuning' must be of type Waveform.")

        if amplitude.min() < 0.0:
            raise ValueError("'amplitude' must be positive.")

        if not math.isfinite(phase):
            raise ValueError("'phase' must be finite.")

        self._amplitude = amplitude
        self._detuning = detuning if detuning is not None else DelayWaveform(amplitude.duration)

        self._amplitude_orig = self._amplitude
        self._detuning_orig = self._detuning

        # adjust amplitude and detuning waveforms to match the duration
        if self._amplitude.duration > self._detuning.duration:
            extra_duration = self._amplitude.duration - self._detuning.duration
            self._detuning = CompositeWaveform(self._detuning, DelayWaveform(extra_duration))
        elif self._detuning.duration > self._amplitude.duration:
            extra_duration = self._detuning.duration - self._amplitude.duration
            self._amplitude = CompositeWaveform(self._amplitude, DelayWaveform(extra_duration))

        self._duration = self._amplitude.duration
        if dmm is not None and not isinstance(dmm, DetuningMapModulator):
            raise TypeError("'dmm' must be of type DetuningMapModulator.")
        self._dmm = dmm
        self._phase = ConstantWaveform(self.duration, _mod_2pi(phase))

    @property
    def amplitude(self) -> Waveform:
        """The amplitude waveform in the drive."""
        return self._amplitude_orig

    @property
    def detuning(self) -> Waveform:
        """The detuning waveform in the drive."""
        return self._detuning_orig

    @property
    def dmm(self) -> DetuningMapModulator | None:
        """Detuning Map Modulator (DMM) applied to individual qubits."""
        return self._dmm

    @property
    def phase(self) -> ConstantWaveform:
        """The phase waveform in the drive."""
        return self._phase

    @property
    def duration(self) -> float:
        """The total duration of the drive."""
        return self._duration

    def __rshift__(self, other: Drive) -> Drive:
        """Concatenate two drives in time: `self` followed by `other`.

        Not supported for drives with a DMM or with different phases.
        """
        if not isinstance(other, Drive):
            return NotImplemented
        if self.dmm is not None or other.dmm is not None:
            raise NotImplementedError("Composing drives with a dmm is not supported.")
        if self.phase.value != other.phase.value:
            raise NotImplementedError("Composing drives with different phase not supported.")
        return Drive(
            amplitude=CompositeWaveform(self._amplitude, other._amplitude),
            detuning=CompositeWaveform(self._detuning, other._detuning),
            phase=self.phase.value,
        )

    def __repr__(self) -> str:
        """Return a multi-line summary of the drive waveforms."""
        if isinstance(self.amplitude, CompositeWaveform):
            amp_repr = "amplitude: \n" + self.amplitude._repr_content()
        else:
            amp_repr = (
                "amplitude: \n" + self.amplitude._repr_header() + self.amplitude._repr_content()
            )
        if isinstance(self.detuning, CompositeWaveform):
            det_repr = "detuning: \n" + self.detuning._repr_content()
        else:
            det_repr = "detuning: \n" + self.detuning._repr_header() + self.detuning._repr_content()

        text = amp_repr + "\n" + det_repr

        if self.phase.value != 0:
            phase_repr = "phase: \n" + self.phase._repr_header() + self.phase._repr_content()
            text += "\n" + phase_repr

        if self.dmm is not None:
            dmm_repr = "dmm: \n" + repr(self.dmm)
            text += "\n" + dmm_repr

        return text

    def draw(self, fig: FigureBase | None = None) -> None:
        """Draw the amplitude, detuning, phase and DMM of the Drive.

        The phase is drawn only if it is non-zero, and the DMM only if one is set.

        Args:
            fig: The figure or subfigure to draw into. If None, a new pyplot figure is
                created.
        """
        if fig is None:
            fig = plt.figure()

        # setup subplots
        nrows = 2
        if self.dmm is not None:
            nrows += 1
        has_phase = self.phase.value != 0
        if has_phase:
            nrows += 1

        axs = fig.subplots(nrows, 1, sharex=True)

        # samples
        times = np.linspace(0.0, self.duration, 250)
        amplitude = self.amplitude(times)
        detuning = self.detuning(times)

        # draw amplitude
        axs[0].set_ylabel("Amplitude")
        axs[0].plot(times, amplitude, color="darkgreen")
        axs[0].fill_between(times, amplitude, color="darkgreen", alpha=0.4)

        # draw detuning
        axs[1].set_axisbelow(True)
        axs[1].set_ylabel("Detuning")
        axs[1].plot(times, detuning, color="darkmagenta")
        axs[1].fill_between(times, detuning, color="darkmagenta", alpha=0.4)

        # draw phase if present
        if has_phase:
            phase = self.phase(times) / (2 * np.pi)
            axs[2].set_ylabel(r"Phase $/ \ 2\pi$")
            axs[2].plot(times, phase, color="darkorange")
            axs[2].fill_between(times, phase, color="darkorange", alpha=0.4)

        # draw DMM if present
        if self.dmm is not None:
            y_dmm = self.dmm.waveform(times)
            axs[-1].set_ylabel("DMM")
            axs[-1].plot(times, y_dmm, color="darkblue")
            axs[-1].fill_between(times, y_dmm, color="darkblue", alpha=0.4)

        axs[-1].set_xlabel("Time t")

        # add grids
        for ax in axs:
            ax.grid(True, color="lightgray", linestyle="--", linewidth=0.7)
