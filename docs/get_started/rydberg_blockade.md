# Rydberg blockade

This page runs the simplest program that shows the Rydberg blockade: two atoms at unit distance, driven on resonance with a constant amplitude.
[Atoms as qubits](atoms_as_qubits.md#blockaded-or-not-distance-against-drive) explains the effect and has an interactive version of this experiment.

At unit distance the interaction is $J = 1$, so the amplitude $\Omega$ alone sets the regime.
The page compares two programs:

| Case        | $\Omega$ | Expected behavior                                       |
| ----------- | -------- | ------------------------------------------------------- |
| Blockade    | $0.3$    | The double excitation $\vert 11\rangle$ is suppressed   |
| No blockade | $2.0$    | The drive dominates and $\vert 11\rangle$ is populated  |

## The two programs

The two programs share the register and the duration, and differ in the amplitude of the drive.
Both are compiled to the analog device with the maximum-energy profile.

``` python exec="on" source="above" session="blockade"
from qoolqit import AnalogDevice, ConstantWaveform, Drive, QuantumProgram, Register

register = Register.from_coordinates([(0, 0), (1, 0)])  # unit distance: J = 1
duration = 15.0
amplitudes = {"Blockade": 0.3, "No blockade": 2.0}

programs = {}
for label, omega in amplitudes.items():
    drive = Drive(amplitude=ConstantWaveform(duration, omega))  # no detuning
    programs[label] = QuantumProgram(register, drive)
    programs[label].compile_to(AnalogDevice(), profile="max_energy")
```

Drawing the register with `blockade_radius` shows a disk of radius $r_b / 2$ around each atom, with $r_b = \Omega^{-1/6}$: the two disks overlap exactly when the atoms are blockaded.

``` python exec="on" source="above" html="true" session="blockade"
import matplotlib.pyplot as plt

fig, axs = plt.subplots(1, 2, figsize=(8, 3))
for ax, (label, omega) in zip(axs, amplitudes.items(), strict=True):
    register.draw(ax=ax, blockade_radius=omega ** (-1 / 6))
    ax.set_title(rf"{label}, $\Omega = {omega}$")
fig.tight_layout()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

## Emulation

The two programs run on the local emulator.
The occupations and the correlation matrix are computed along the evolution, and the bitstrings are sampled at half the duration:

``` python exec="on" source="above" session="blockade"
import numpy as np

from qoolqit.execution import (
    BitStrings,
    CorrelationMatrix,
    EmulationConfig,
    LocalEmulator,
    Occupation,
)

fractions = np.linspace(0.0, 1.0, 301).tolist()  # fractions of the duration
config = EmulationConfig(
    observables=[
        Occupation(evaluation_times=fractions),
        CorrelationMatrix(evaluation_times=fractions),
        BitStrings(evaluation_times=[0.5], num_shots=1000),
    ]
)
emulator = LocalEmulator(emulation_config=config)
results = {label: emulator.run(program).results() for label, program in programs.items()}
```

## Populations

The populations of the four states follow from the occupations $\langle \hat{n}_i \rangle$ and from the correlation $\langle \hat{n}_0 \hat{n}_1 \rangle$, which is the population $P_{11}$ of the doubly excited state:

``` python exec="on" source="above" html="true" session="blockade"
fig, axs = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True, layout="constrained")
for ax, (label, result) in zip(axs, results.items(), strict=True):
    times = duration * np.array(result.get_result_times("occupation"))
    occupation = np.array(result.occupation)  # <n_i>, shape (301, 2)
    p_11 = np.array(result.correlation_matrix)[:, 0, 1]  # <n_0 n_1>
    p_1 = occupation.sum(axis=1) - 2 * p_11  # P_01 + P_10
    p_00 = 1 - p_1 - p_11

    ax.plot(times, p_00, label=r"$P_{00}$")
    ax.plot(times, p_1, label=r"$P_{01} + P_{10}$")
    ax.plot(times, p_11, label=r"$P_{11}$")
    ax.set_title(rf"{label}, $\Omega = {amplitudes[label]}$")
    ax.set_xlabel(r"$t$")

ideal = np.sin(np.sqrt(2) * amplitudes["Blockade"] * times / 2) ** 2
axs[0].plot(times, ideal, "k--", label="ideal blockade")
fig.legend(handles=axs[0].get_lines(), loc="outside upper center", ncols=4)
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

For $\Omega = 0.3$ the doubly excited state remains almost empty, and the pair oscillates between $|00\rangle$ and $(|01\rangle + |10\rangle)/\sqrt{2}$ with the collective frequency $\sqrt{2}\,\Omega$.
The dashed line is the oscillation of an ideally blockaded pair, $\sin^2(\sqrt{2}\,\Omega\, t / 2)$: the small deviations from it are due to the finite ratio $\Omega / J = 0.3$.
For $\Omega = 2$ the drive overcomes the interaction and $|11\rangle$ is populated.

## Bitstrings

The bitstrings sampled at half the duration are what a measurement at that time would return:

``` python exec="on" source="above" result="text" session="blockade"
for label, result in results.items():
    print(label, dict(result.get_result("bitstrings", 0.5)))
```

In the blockade case the pair is then close to $(|01\rangle + |10\rangle)/\sqrt{2}$: almost all the shots are `01` or `10`, in equal parts, and `11` is rare.
Without blockade, `11` is among the most frequent outcomes.

!!! info "Go further"

    See [Solving a MWIS](../tutorials/Solving_a_MWIS.md), where blockaded pairs become the edges of a graph.
