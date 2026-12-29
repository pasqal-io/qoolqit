# Programming with QoolQit

This page goes through the steps of a QoolQit computation in code, from the definition of a register and a drive to the execution of a compiled program.
It uses the dimensionless model described in [Programming a neutral-atom QPU](qoolqit_model.md).

The example followed through the page is a **sweep program**: an amplitude pulse combined with a detuning sweep, on a ring of eight atoms.

## Register

A register holds the positions of the qubits.
It is created from a list of coordinates, with the qubits labeled by the integers $0, 1, \dots$, or from a dictionary that maps labels to coordinates.

``` python exec="on" source="above" result="text" session="programming"
from qoolqit import Register

register = Register.from_coordinates([(0, 0), (1, 0), (0, 1)])
print(register.distances())  # distance of every pair of atoms
print(register.interactions())  # interaction of every pair of atoms
```

!!! tip "Use unit spacing"

    Place the closest pair of a register at distance $1$: its interaction, $J = 1$, is then the unit of energy.

Common geometries are available as class methods, with unit spacing by default:

``` python exec="on" source="above" html="true" session="programming"
chain = Register.line(5)
ring = Register.circle(8)
lattice = Register.triangular(rows=4, atoms_per_row=3)

ring.draw()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

The ring is the register of the sweep program.

!!! info "Go further"

    See [Registers](../fundamentals/quantum_program.md#registers) for all the ways to create a register.

## Waveforms and drive

A waveform is a function of the dimensionless time defined on an interval $[0, T]$, where $T$ is its duration.
Waveforms are concatenated with the operator `>>`, and a drive is built from an amplitude waveform, which must be non-negative, and from optional keyword arguments for the detuning and for the phase:

``` python exec="on" source="above" html="true" session="programming"
from qoolqit import ConstantWaveform, Drive, RampWaveform

ramp_up = RampWaveform(2.0, 0.0, 1.0)  # duration, initial value, final value
plateau = ConstantWaveform(6.0, 1.0)  # duration, value
ramp_down = RampWaveform(2.0, 1.0, 0.0)
amplitude = ramp_up >> plateau >> ramp_down

detuning = RampWaveform(10.0, -2.0, 2.0)

sweep = Drive(amplitude=amplitude, detuning=detuning)
sweep.draw()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

The amplitude rises linearly to one, stays constant and returns to zero, with a total duration of $10$.
The detuning is a single ramp of the same duration, from a negative to a positive value.
With unit spacing, this duration is ten times the inverse of the nearest-neighbor interaction.

A waveform can be multiplied by a number, which rescales its values.
When the detuning of a drive is omitted it is set to zero, and when the amplitude and the detuning have different durations, the shorter waveform is extended with zeros.

!!! info "Go further"

    See [Waveforms](../fundamentals/quantum_program.md#waveforms) for all the waveform types, and [Drives](../fundamentals/quantum_program.md#drives) for combining waveforms into drives.

## Quantum program

A quantum program is created from a register and a drive:

``` python exec="on" source="above" session="programming"
from qoolqit import QuantumProgram

program = QuantumProgram(ring, sweep)
```

At this stage a program is a description of the Hamiltonian and contains no reference to a device.

## Devices and units

A device describes the hardware on which a program is meant to run.
It gives the constraints of the hardware in dimensionless units, and the conversion factors to physical units:

``` python exec="on" source="above" result="text" session="programming"
from qoolqit import AnalogDevice

device = AnalogDevice()
print(device.specs)  # constraints, in dimensionless units
print(device.converter)  # units of time (us), energy (rad/us) and distance (um)
```

The maximum amplitude of this device is smaller than one, and therefore a drive is always weaker than the interaction between two atoms at the minimum distance.

The units of a device can be changed by giving the physical value of a new unit of energy or of distance.
The three factors are updated together, and they can be reset to the default:

``` python exec="on" source="above" result="text" session="programming"
device.set_energy_unit(1.0)  # unit of energy: 1 rad/us
print(device.specs["max_amplitude"])  # maximum amplitude, in rad/us

device.set_distance_unit(6.0)  # unit of distance: 6 um
print(device.converter)

device.reset_converter()  # default units
```

!!! info "Go further"

    See [Devices and Compilation](../fundamentals/compilation/device_and_compilation.md) for the available devices, and the [Quick Run Guide](quick_run_guide.md#remote-execution) to retrieve the device of a QPU from a connection.

## Compilation

Compiling a program to a device converts its dimensionless parameters to the physical units of that device and produces a Pulser sequence.
The compiled sequence is stored in the program, and an error is raised when the program cannot be realized.

The conversion follows one of two profiles:

- The **default profile** uses the current conversion factors of the device, and the program must satisfy the constraints of the device as written. It is the appropriate choice when the physical values are fixed, for example to reproduce a given experiment.
- The **maximum-energy profile**, `profile="max_energy"`, selects the largest unit of energy that the device can realize, which gives the shortest duration. The program is rescaled until it reaches either the maximum amplitude of the device, with the atoms further apart than the minimum distance, or the minimum distance, with an amplitude below the maximum.

The sweep program has a peak amplitude of one, above the maximum amplitude of the analog device, so it is compiled with the maximum-energy profile.
The same program can be compiled to several devices:

``` python exec="on" source="above" html="true" session="programming"
from qoolqit import DigitalAnalogDevice

program.compile_to(DigitalAnalogDevice(), profile="max_energy")
program.compile_to(device, profile="max_energy")

program.draw(compiled=True)
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

The figure shows the sequence compiled to the analog device, in physical units.
The physical distances, amplitudes and durations differ from one device to the other, and the dimensionless Hamiltonian is the same.

Both profiles accept the argument `device_max_duration_ratio`, a number in $(0, 1]$, to use a given fraction of the time that the device makes available, as in adiabatic sweeps.
The positions, amplitudes and detunings chosen by the profile are kept, and only the duration is changed:

``` python exec="on" source="above" result="text" session="programming"
stretched = QuantumProgram(ring, sweep)
stretched.compile_to(device, profile="max_energy", device_max_duration_ratio=0.5)

print(program.compiled_sequence.get_duration())  # in ns
print(stretched.compiled_sequence.get_duration())
```

!!! info "Go further"

    See [Compiling a Quantum Program](../fundamentals/compilation/rationale.md) for how the two profiles work.

## Execution and results

A compiled program is executed by a backend.
The local emulator integrates the dynamics on the local machine.
The emulation is configured with the observables to compute and the times at which they are evaluated, given as fractions of the total duration:

``` python exec="on" source="above" session="programming"
import numpy as np

from qoolqit.execution import (
    BitStrings,
    CorrelationMatrix,
    EmulationConfig,
    LocalEmulator,
    Occupation,
)

fractions = np.linspace(0.0, 1.0, 101).tolist()  # fractions of the duration
config = EmulationConfig(
    observables=[
        Occupation(evaluation_times=fractions),
        CorrelationMatrix(evaluation_times=fractions),
        BitStrings(num_shots=1000),
    ]
)
emulator = LocalEmulator(emulation_config=config)
job = emulator.run(program)
results = job.results()
```

Running a program returns a job, which for the local emulator is already complete.
The values of an observable are accessed through its tag, and its evaluation times are returned as fractions of the duration:

``` python exec="on" source="above" html="true" session="programming"
import matplotlib.pyplot as plt

occupation = np.array(results.occupation)  # <n_i>, shape (101, 8)
correlations = np.array(results.correlation_matrix)  # <n_i n_j>, shape (101, 8, 8)
times = sweep.duration * np.array(results.get_result_times("occupation"))

fig, ax = plt.subplots(figsize=(6, 3))
ax.plot(times, occupation.mean(axis=1), label="mean occupation")
ax.plot(times, correlations[:, 0, 1], label="neighbors both excited")
ax.set_xlabel(r"$t$")
ax.legend()
fig.tight_layout()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

The atoms get excited during the sweep, and two neighbors are excited together less often than two independent atoms would be, an effect of their interaction.
The bitstrings are sampled from the final state, and are ordered as the qubits of the register:

``` python exec="on" source="above" result="text" session="programming"
counts = results.final_bitstrings  # Counter of bitstrings, 1000 shots
print(counts.most_common(4))
```

The most frequent bitstrings are the two alternating patterns, in which every other atom of the ring is excited.

!!! info "Go further"

    See [Execution](../fundamentals/execution/execution.md) for the available observables and the handling of jobs and results.

## Emulators, noise and QPUs

The local emulator can use three backends, selected by name with the argument `backend_type`:

| `backend_type` | Emulator |
|----------------|----------|
| `"qutip"` (default) | QuTiP-based emulator of Pulser, suited to small registers |
| `"emu_sv"` | State vector: exact, with a cost that grows exponentially with the number of atoms |
| `"emu_mps"` | Matrix product state: reaches larger registers, as long as the entanglement generated by the program is moderate |

The last two are installed with the optional dependencies, `pip install "qoolqit[extras]"`.

The same emulators are available as remote backends, and a QPU is used through the same interface: both need a connection.
An emulation can also include the noise of the hardware.

!!! info "Go further"

    See the [Quick Run Guide](quick_run_guide.md#remote-execution) for remote emulators and QPUs, and [Emulating device noise](../extended_usage/device_noise.md) for noisy emulations.

## Local detuning and problem embedding

The local detuning $\epsilon_i \Delta(t)$ of the Hamiltonian is a detuning whose strength varies from atom to atom.
It is defined with a detuning map modulator, which takes a waveform $\Delta(t) \leq 0$ and weights $\epsilon_i \in [0, 1]$ indexed by the qubits of the register:

``` python exec="on" source="above" session="programming"
from qoolqit import AnalogDeviceWithDMM
from qoolqit.drive import DetuningMapModulator

dmm = DetuningMapModulator(
    waveform=ConstantWaveform(10.0, -1.0), weights={0: 1.0, 1: 0.0, 2: 0.5}
)
local_drive = Drive(amplitude=ConstantWaveform(10.0, 0.5), dmm=dmm)
program_dmm = QuantumProgram(Register.line(3), local_drive)
program_dmm.compile_to(AnalogDeviceWithDMM(), profile="max_energy")
```

The target device must support local detuning, as the device of the snippet does.
Local detuning gives each atom its own energy offset, which is used for instance to encode the weights of the nodes of a graph.

Many problems are defined on a graph or on a matrix rather than on a set of positions.
An embedder assigns coordinates to the nodes of a problem so that the interactions between the atoms reproduce its structure.
The following snippet embeds a random graph with the spring-layout embedder, which suits problems defined by the connectivity of a graph:

``` python exec="on" source="above" html="true" session="programming"
from qoolqit.embedding import SpringLayoutConfig, SpringLayoutEmbedder
from qoolqit.graphs import DataGraph

graph = DataGraph.random_er(n=7, p=0.3, rng=3)  # edges only, no coordinates
embedded = SpringLayoutEmbedder(SpringLayoutConfig(rng=1)).embed(graph)
embedded.rescale_coords(spacing=1.0)  # closest pair at distance 1
register_graph = Register.from_graph(embedded)

register_graph.draw()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

!!! info "Go further"

    See the [Detuning Map Modulator](../fundamentals/quantum_program.md#detuning-map-modulator) for the local detuning, and [Embedding](../fundamentals/embedding.md) for the embedders of graphs and of matrices.

## Example: Rydberg Blockade Demonstration

The **blockade regime** occurs when interactions prevent nearby atoms from being simultaneously excited. In the dimensionless framework this is straightforward to set up:

- Place two qubits at unit distance $\Rightarrow \tilde{J} = 1$.
- Blockade condition: $\tilde{\Omega} \ll 1$ (drive is weak compared to interactions).

We will compare two programs:

| Case         | $\tilde{\Omega}$ | Regime                         | Expected behavior                                              |
| ------------ | ---------------- | ------------------------------ | -------------------------------------------------------------- |
| Blockade     | $0.3$            | $\tilde{\Omega} \ll \tilde{J}$ | Double excitation $\vert 11\rangle$ suppressed                 |
| Non-blockade | $2.0$            | $\tilde{\Omega} \gg \tilde{J}$ | Qubits behave more independently; $\vert 11\rangle$ accessible |

``` python exec="on" source="above" html="true" session="programming"
import numpy as np

from qoolqit import AnalogDevice, Drive, QuantumProgram, Register
from qoolqit.execution import BitStrings, EmulationConfig, LocalEmulator
from qoolqit.waveforms import ConstantWaveform

# Two qubits at unit distance => maximum interaction J = 1
register = Register.from_coordinates([(0, 0), (1, 0)])

duration = 10

# Blockade regime: Omega << J => double excitation is suppressed
drive_blockade = Drive(
    amplitude=ConstantWaveform(duration, 0.3),
)

# Non-blockade regime: Omega >> J => drive dominates, both atoms can be excited
drive_no_blockade = Drive(
    amplitude=ConstantWaveform(duration, 2.0),
)
```

Drawing the register with `blockade_radius` shows a disk of radius $\tilde{r}_b / 2$ around each atom, with $\tilde{r}_b = \tilde{\Omega}^{-1/6}$: the two disks overlap exactly when the atoms are blockaded.

``` python exec="on" source="above" html="true" session="programming"
import matplotlib.pyplot as plt

from qoolqit import Register

fig, axs = plt.subplots(1, 2, figsize=(8, 3))
for ax, omega in zip(axs, [0.3, 2.0], strict=True):
    register.draw(ax=ax, blockade_radius=omega ** (-1 / 6))
    ax.set_title(rf"$\tilde\Omega = {omega}$")
fig.tight_layout()
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

``` python exec="on" source="above" html="true" session="programming"
# Build and compile programs
program_blockade = QuantumProgram(register, drive_blockade)
program_no_blockade = QuantumProgram(register, drive_no_blockade)

device = AnalogDevice()
program_blockade.compile_to(device, profile="max_energy")
program_no_blockade.compile_to(device, profile="max_energy")
```

``` python exec="on" source="above" html="true" session="programming"
# Configure emulation: sample bitstrings at 81 evaluation times
eval_times = np.linspace(0.0, 1.0, 81)
bitstrings = BitStrings(evaluation_times=list(eval_times), num_shots=1000)
configuration = EmulationConfig(observables=[bitstrings])

emulator = LocalEmulator(emulation_config=configuration)

job_blockade = emulator.run(program_blockade)
result_blockade = job_blockade.results()

job_no_blockade = emulator.run(program_no_blockade)
result_no_blockade = job_no_blockade.results()
```

``` python exec="on" source="above" html="true" session="programming"
import matplotlib.pyplot as plt

for result, label, color in [
    (result_blockade, "Blockade", "navy"),
    (result_no_blockade, "No Blockade", "crimson"),
]:
    times = result.get_result_times(bitstrings)
    occupation = [
        result.get_result(bitstrings.tag, time=t)["11"] / bitstrings.num_shots for t in times
    ]
    plt.plot(times, occupation, label=label, color=color)

plt.xlabel(r"$t$", fontsize=20)
plt.ylabel(r"$P_{rr}$", fontsize=20)
plt.xticks(fontsize=16)
plt.yticks(fontsize=16)
plt.legend(fontsize=14)
from qoolqit.visualization import fig_to_html  # markdown-exec: hide

print(fig_to_html())  # markdown-exec: hide
```

### What to expect

- **Blockade case** ($\tilde{\Omega} = 0.3$): the strong interaction heavily penalizes the $|11\rangle$ state. You should observe a suppressed probability of both qubits being excited simultaneously.
- **Non-blockade case** ($\tilde{\Omega} = 2.0$): the drive dominates and interactions are comparatively weak, so the two qubits behave more independently and $|11\rangle$ becomes much more accessible.

!!! info "Go further"

    See [Solving a Basic QUBO Problem](../tutorials/solving_a_qubo.md) for another application example.
