# Programming a neutral-atom QPU

On this page, you will learn about:

- The Rydberg analog model, the dimensionless Hamiltonian that a QoolQit program specifies
- How the dimensionless values of a program relate to physical units, and why a program can be rescaled
- How to read the physical regime of a program from its parameters
- Where QoolQit sits in the Pasqal software stack, and how the library is organized

This page follows Section 2 of the QoolQit paper, [arXiv:2612.26233](https://arxiv.org/abs/2612.26233).

## The Rydberg analog model

Each atom encodes a qubit in two electronic states, the ground state $|g\rangle \equiv |0\rangle$ and a Rydberg state $|r\rangle \equiv |1\rangle$.
A QoolQit program specifies the time-dependent Hamiltonian

$$
H(t) =
\underbrace{\sum_{i<j} J_{ij}\,\hat{n}_i \hat{n}_j}_{\text{interactions}}
+
\underbrace{\frac{\Omega(t)}{2} \sum_i
\left(
\cos\phi\; \hat{\sigma}^x_i + \sin\phi\; \hat{\sigma}^y_i
\right)}_{\text{global drive}}
-
\underbrace{\sum_i \left[ \delta(t) + \epsilon_i\,\Delta(t) \right] \hat{n}_i}_{\text{detuning}},
$$

which generates the evolution of a register of $N$ atoms from the initial state $|0\rangle^{\otimes N}$.
All quantities in the Hamiltonian are dimensionless: throughout the documentation, the symbols $r$, $J$, $\Omega$, $\delta$, $\Delta$ and $t$ denote dimensionless quantities.

Here, the $\hat{\sigma}^{x,y,z}_i$ are the Pauli operators of atom $i$ in the basis $\{|g\rangle, |r\rangle\}$:

$$
\hat{\sigma}^x=\begin{pmatrix} 0 & 1 \\ 1 & 0\end{pmatrix},
\qquad
\hat{\sigma}^y=\begin{pmatrix} 0 & -i \\ i & 0\end{pmatrix},
\qquad
\hat{\sigma}^z=\begin{pmatrix} 1 & 0 \\ 0 & -1\end{pmatrix} = |g\rangle\langle g| - |r\rangle\langle r|,
$$

and $\hat{n}_i = \frac{1}{2}(1 - \hat{\sigma}^z_i) = |r\rangle\langle r|_i$ is the Rydberg occupation of atom $i$.
With this convention, the drive term of one atom is $\frac{\Omega}{2}\left(e^{i\phi}|r\rangle\langle g| + e^{-i\phi}|g\rangle\langle r|\right)$.

The three terms of the Hamiltonian are:

- **Interactions**, between atoms that are both in the Rydberg state, with $J_{ij} = r_{ij}^{-6}$ depending on their distance $r_{ij}$.
- **Global drive**, a laser field that couples $|g\rangle$ to $|r\rangle$ on all atoms with amplitude $\Omega$ and phase $\phi$. The phase sets the axis in the $x$–$y$ plane of the Bloch sphere around which the drive rotates each atom.
- **Detuning** from the transition, with a global part $\delta$ and an optional local part $\epsilon_i \Delta$. The local part has a time dependence $\Delta(t) \leq 0$ common to all atoms and a spatial pattern fixed by the weights $\epsilon_i \in [0, 1]$, so it can only lower the detuning. It is set by the [Detuning Map Modulator](../fundamentals/quantum_program.md#detuning-map-modulator) (DMM), which needs a device with a DMM channel: not every device has one.

At the end of the evolution, all atoms are measured in the computational basis, and each run returns a bitstring $x = x_0 x_1 \dots x_{N-1}$, with $x_i \in \{0, 1\}$, corresponding to the basis state $|x_0 x_1 \dots x_{N-1}\rangle$.

The following table summarizes the parameters of the Hamiltonian and their allowed ranges. Together, they define a **quantum program**.

| Symbol | Description | Range |
|--------|-------------|-------|
| $r_{ij}$ | Distance between atoms $i$ and $j$ | $\geq 1$ |
| $J_{ij} = r_{ij}^{-6}$ | Interaction between atoms $i$ and $j$ | $(0,\,1]$ |
| $\Omega(t)$ | Amplitude of the global drive | $\geq 0$ |
| $\delta(t)$ | Global detuning | any real value |
| $\phi$ | Phase of the global drive | $[0,\,2\pi)$ |
| $\Delta(t)$ | Time dependence of the local detuning | $\leq 0$ |
| $\epsilon_i$ | Weight of the local detuning on atom $i$ | $[0,\,1]$ |
| $t$ | Time | $\geq 0$ |

The ranges of $r_{ij}$ and $J_{ij}$ hold with the default units, introduced in [Relation to physical units](#relation-to-physical-units).

### Ising form

With $\hat{n}_i = \frac{1}{2}(1 - \hat{\sigma}^z_i)$ and $\phi = 0$, the Hamiltonian takes the form of an Ising model in a transverse and a longitudinal field:

$$
H =
\sum_{i<j} \frac{J_{ij}}{4}\, \hat{\sigma}^z_i \hat{\sigma}^z_j
+ \frac{\Omega}{2} \sum_i \hat{\sigma}^x_i
+ \frac{1}{2} \sum_i \Big[ \delta_i - \frac{1}{2} \sum_{j \neq i} J_{ij} \Big] \hat{\sigma}^z_i + \text{const},
$$

where $\delta_i = \delta + \epsilon_i \Delta$ is the total detuning of atom $i$.
The interaction is antiferromagnetic, the drive amplitude acts as a transverse field, and the detuning acts as a longitudinal field.
The interactions reduce this longitudinal field by a site-dependent amount $\frac{1}{2}\sum_{j \neq i} J_{ij}$, so that atoms at the edge of the register, which have fewer neighbors, feel a larger field than atoms in the bulk, even when the detuning is uniform.
The [TFIM tutorial](../tutorials/Critical_state_TFIM.md) uses this mapping to prepare the critical state of a transverse-field Ising chain.

### Relation to physical units

A physical value is the product of a dimensionless quantity and a unit.
Three units enter the model, for distance, energy and time:

| Unit | Physical value | Expressed in |
|------|----------------|--------------|
| Distance $r_0$ | Two atoms at the distance $r_{ij}$ of the program are placed at the physical distance $r_0\, r_{ij}$ | $\mu\mathrm{m}$ |
| Energy $E_0$ | The drive has the physical amplitude $E_0\, \Omega$ and the physical detunings $E_0\, \delta$ and $E_0\, \Delta$ | $\mathrm{rad}/\mu\mathrm{s}$ |
| Time $t_0$ | The time $t$ corresponds to the physical time $t_0\, t$ | $\mu\mathrm{s}$ |

With $\hbar = 1$, the atoms then evolve under the Hamiltonian

$$
\sum_{i<j} \frac{C_6}{(r_0\, r_{ij})^{6}}\, \hat{n}_i \hat{n}_j
+ \frac{E_0\, \Omega(t)}{2} \sum_i \left( \cos\phi\; \hat{\sigma}^x_i + \sin\phi\; \hat{\sigma}^y_i \right)
- E_0 \sum_i \left[ \delta(t) + \epsilon_i\, \Delta(t) \right] \hat{n}_i,
$$

where $C_6$ is the van der Waals coefficient of the Rydberg level in use.
This Hamiltonian is equal to $E_0\, H(t)$, and the Schrödinger equation keeps its form, $i\, \partial_t |\psi\rangle = H |\psi\rangle$, provided that

$$
E_0\, r_0^{6} = C_6, \qquad E_0\, t_0 = 1.
$$

The three units are therefore fixed by the choice of one of them.

Every device has a minimum distance $r_{\min}$ at which two atoms can be placed, and therefore a maximum interaction strength

$$
J_{\max} = \frac{C_6}{r_{\min}^{6}}.
$$

!!! info "Default units"

    By default, QoolQit sets $r_0 = r_{\min}$, which gives $E_0 = J_{\max}$: the unit of energy is the interaction between two atoms at the minimum distance.
    With this choice, every register that the device can realize satisfies $r_{ij} \geq 1$, hence $J_{ij} \leq 1$.

The constants $C_6$ and $r_{\min}$ are properties of the device and enter only at compilation: a program does not depend on them, and the same program can be compiled to different devices.
Together with $J_{\max}$ and the three units, they are the only symbols of this page that carry physical dimensions.
### Rescaling

The evolution generated by $H(t)$ is unchanged by the transformation

$$
H \to \alpha H, \qquad t \to t/\alpha,
$$

with $\alpha > 0$, which multiplies all energies by $\alpha$, divides all distances by $\alpha^{1/6}$ and divides the duration by $\alpha$.
A program therefore defines a family of equivalent physical implementations.

By default, the compiler translates the program as written, with the conversion factors of the device.
Optionally, it uses this freedom to select the implementation with the **largest energy scale** allowed by the device, and hence the **shortest duration**.
The two choices are the compilation profiles described in [Compiling a Quantum Program](../fundamentals/compilation/rationale.md).

### Regimes

In dimensionless units, the physical regime of a program can be read directly from its parameters.
The behavior of a pair of atoms $(i, j)$ is set by the ratios $\Omega / J_{ij}$ and $t\, J_{ij}$.
For a pair at unit distance, $J_{ij} = 1$ and the two ratios reduce to $\Omega$ and $t$ themselves.

The first ratio compares the drive with the interaction of the pair:

| Condition | Regime | Behavior |
|-----------|--------|----------|
| $\Omega / J_{ij} \ll 1$ | Blockade | The interaction shifts the doubly excited state $\vert rr\rangle$ out of resonance with the drive, so that the two atoms cannot be excited at the same time |
| $\Omega / J_{ij} \sim 1$ | Competition | The drive and the interaction compete |
| $\Omega / J_{ij} \gg 1$ | Drive dominates | The interaction acts as a perturbation |

The Rydberg blockade applies to pairs closer than the [blockade radius](atoms_as_qubits.md#blockaded-or-not-distance-against-drive) $r_b = \Omega^{-1/6}$, at which $J = \Omega$.
In a register with several distances, different pairs are in different regimes at the same time.

The second ratio compares the duration with the interaction time of the pair:

| Condition | Behavior |
|-----------|----------|
| $t\, J_{ij} \ll 1$ | The interaction has no time to correlate the two atoms |
| $t\, J_{ij} \gtrsim 1$ | The two atoms become correlated |

The closest pairs are correlated first.
Distant atoms are correlated later, mostly through chains of close neighbors rather than through their weak direct interaction, so that correlations spread at a finite velocity.

## QoolQit in the software stack

The software that Pasqal provides for its processors is organized in four layers, which follow the steps from a problem to its solution on a quantum processor.
The figure below shows a simplified view of them from the perspective of QoolQit, and the [Pasqal documentation](https://docs.pasqal.com/) gives a comprehensive overview.
Each layer is addressed to users with a different knowledge of quantum computing.

![Software stack of Pasqal](../extras/assets/software_stack.svg)

The light-teal panels are the four layers, with QoolQit highlighted, and the expected users of each layer are listed on the right.
Arrows follow a problem from the use case to its execution, on an emulator or a QPU.

1. **Real-world solutions** contains the use cases, in domains such as logistics, finance, energy, telecommunications, chemistry and materials science. Its users are domain experts, interested in the impact of a solution rather than in the method that produces it, and need no knowledge of quantum computing.
2. **Quantum applications** solves the technical problems derived from the use cases, such as combinatorial optimization, the quantum simulation of materials and machine learning, with hybrid quantum-classical algorithms. Its users are mathematical modelers, who employ its libraries, such as [qubo-solver](https://github.com/pasqal-io/qubo-solver) for optimization, without a detailed knowledge of the quantum part.
3. **Quantum SDKs** are libraries to design and run quantum algorithms on neutral-atom hardware, on which the applications of the second layer are built. Its users belong to two groups: *quantum-active researchers*, for instance in optimization, machine learning or materials science, who have a partial knowledge of quantum computing and look for quantum algorithms that improve the solution of their problems, and *quantum experts*, with a background in quantum computing or quantum physics, who develop new quantum algorithms and software components.
4. **Execution** is about the integration, benchmarking and scaling of the algorithms. Programs are run by submitting jobs through Pasqal Cloud or third-party cloud providers, which dispatch them to the QPUs or to the emulators: pulser-simulation, emu-sv and emu-mps. Every program runs on this layer, but its direct users are execution and infrastructure experts, who work on hybrid workflows, emulation resources and cloud access.

QoolQit belongs to the third layer and is designed for both groups of its users.
A QoolQit program is written in the dimensionless units of [the Rydberg analog model](#the-rydberg-analog-model), close to the formulation of the problem, and abstracts the hardware away: the compiler sets its physical values for the chosen device and converts it to a Pulser sequence.

[Pulser](https://docs.pasqal.com/pulser/) has a lower level of abstraction and gives direct access to the hardware: a Pulser program is a register of atomic positions and a sequence of pulses acting on them, written in physical units for a given device, and it is the representation that is sent to the emulators and to the QPUs.
This level gives full control of the hardware and suits the quantum experts, but a program has to be adapted to match the hardware constraints of each device.
Other SDKs for analog neutral-atom processors work at the same level, among which Bloqade, developed by QuEra, and the analog Hamiltonian simulation (AHS) module of Amazon Braket.

## Architecture

The figure below shows the main classes of the library and the flow of a computation, panel by panel.
To install QoolQit, see the [Quick Run Guide](quick_run_guide.md#installation).

![Structure of the library, from the problem to the results](../extras/assets/library_architecture.svg)

White boxes are classes or Python types, gray arrows combine objects, labels ending in `()` name a method and the others an argument, and dashed elements are optional.

**(a) Problem and program.** The problem is described in dimensionless units.
The register contains the two-dimensional coordinates of the qubits, specified explicitly or obtained by [embedding](../fundamentals/embedding.md) a graph or an interaction matrix, and gives access to the pairwise distances and interactions.
The drive contains the amplitude, the detuning, the phase and, optionally, the local detuning.
The time-dependent controls are written as waveforms, scalar functions of time defined over a finite duration, which can be concatenated and rescaled.

**(b) Compilation.** The quantum program combines a register and a drive: it is the object that is compiled and executed.
Compilation is the step at which the hardware is taken into account.
The device contains the specification of a hardware model: its constraints, expressed in dimensionless units, and the conversion factors $r_0$, $E_0$ and $t_0$.
Compiling converts the program to the physical units of the device, checks it against the constraints, and stores the resulting sequence in the program.

**(c) Execution.** The backends execute a compiled program.
Three are available, with a common interface: a local emulator, a remote emulator and a QPU.
The last two need a remote connection, which also provides the remote devices.
A backend returns a job, which reports the status of the execution.

**(d) Postprocessing.** The results are retrieved from the job, with the sampled bitstrings and the values of the requested observables.
The module [`qoolqit.postprocessing`](../reference/postprocessing.md) turns the counts of the output bitstrings into observables.

Continue with [Programming with QoolQit](programming_with_qoolqit.md), which goes through these steps in code.
