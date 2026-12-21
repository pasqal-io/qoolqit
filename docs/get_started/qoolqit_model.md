# Programming a neutral-atom QPU

On this page, you will learn about:

- The QoolQit dimensionless model for Rydberg neutral-atom systems
- Drive strength and time regimes in the dynamics
- The meaning of compilation

## QoolQit dimensionless model

In Rydberg neutral-atom systems, atoms interact through a combination of **distance-dependent interactions** and **laser-driven controls**, as described by the following dimensionless Hamiltonian:

$$
\tilde{H}(\tilde{t}) =
\underbrace{\sum_{i<j} \tilde{J}_{ij}\,\hat{n}_i \hat{n}_j}_{\text{interactions}}
+
\underbrace{\sum_i \frac{\tilde{\Omega}(\tilde{t})}{2}
\left(
\cos(\phi) \hat{\sigma}^x_i + \sin(\phi)\hat{\sigma}^y_i
\right)}_{\text{global drive}}
-
\underbrace{\sum_i \left( \tilde{\delta}(\tilde{t}) + \epsilon_i\,\tilde{\Delta}(\tilde{t}) \right) \hat{n}_i}_{\text{detuning}}.
$$

Here, the $\hat{\sigma}^{x,y,z}_i$ are the Pauli operators of atom $i$ in the basis $\{|g\rangle, |r\rangle\}$, with the ground state $|g\rangle \equiv |0\rangle$ and the Rydberg state $|r\rangle \equiv |1\rangle$:

$$
\hat{\sigma}^x=\begin{pmatrix} 0 & 1 \\ 1 & 0\end{pmatrix},
\qquad
\hat{\sigma}^y=\begin{pmatrix} 0 & -i \\ i & 0\end{pmatrix},
\qquad
\hat{\sigma}^z=\begin{pmatrix} 1 & 0 \\ 0 & -1\end{pmatrix} = |g\rangle\langle g| - |r\rangle\langle r|,
$$

and $\hat{n}_i = \frac{1}{2}(1 - \hat{\sigma}^z_i) = |r\rangle\langle r|_i$ is the Rydberg occupation operator of atom $i$.
With this convention, the drive term of one atom is $\frac{\tilde{\Omega}}{2}\left(e^{i\phi}|r\rangle\langle g| + e^{-i\phi}|g\rangle\langle r|\right)$.
The drive couples $|g\rangle$ to $|r\rangle$ on all atoms, and its phase $\phi$ sets the axis in the $x$–$y$ plane of the Bloch sphere around which it rotates each atom.
The detuning has a global part $\tilde{\delta}$ and an optional local part $\epsilon_i\tilde{\Delta}$.
The local part has a time dependence $\tilde{\Delta}(\tilde{t}) \leq 0$ common to all atoms and a spatial pattern fixed by the weights $\epsilon_i \in [0, 1]$, so it can only lower the detuning.
It is set by the [Detuning Map Modulator](../fundamentals/quantum_program.md#detuning-map-modulator) (DMM), which needs a device with a DMM channel: not every device has one.

The evolution starts from $|0\rangle^{\otimes N}$, with all $N$ atoms in the ground state.
At the end, all atoms are measured in the computational basis, and each run returns a bitstring $x = x_0 x_1 \dots x_{N-1}$, with $x_i \in \{0, 1\}$ the outcome of the $i$-th atom of the register.

The following table summarizes the dimensionless parameters defining the Hamiltonian and their allowed ranges. Collectively, these parameters define a **quantum program**, which fully specifies the time-dependent Hamiltonian introduced above.

| Symbol | Description | Range |
|--------|-------------|-------|
| $\tilde{r}_{ij}$ | Distance between atom sites $i$ and $j$ | $\geq 1$ |
| $\tilde{J}_{ij}=1/\tilde{r}_{ij}^6$ | Distance-dependent coupling between atom sites $i$ and $j$. Sets how strongly excited atoms interact. | $[0,\,1]$ |
| $\tilde{\Omega}(\tilde{t})$ | Global time-dependent drive's amplitude. Sets how strongly the atoms are driven. | $\geq 0$ |
| $\tilde{\delta}(\tilde{t})$ | Global time-dependent drive's detuning | any real value |
| $\phi$ | Global drive's phase | $[0,\,2\pi)$ |
| $\tilde{\Delta}(\tilde{t})$ | Additional global time-dependent drive's detuning | $\leq 0$ |
| $\epsilon_i$ | Local detuning weight for atom $i$ to locally modulate $\tilde{\Delta}$ | $[0,\,1]$ |
| $\tilde{t}$ | Dimensionless time | $> 0$ |

### Ising form

With $\hat{n}_i = \frac{1}{2}(1 - \hat{\sigma}^z_i)$ and $\phi = 0$, the Hamiltonian takes the form of an Ising model in a transverse and a longitudinal field:

$$
\tilde{H} =
\sum_{i<j} \frac{\tilde{J}_{ij}}{4}\, \hat{\sigma}^z_i \hat{\sigma}^z_j
+ \frac{\tilde{\Omega}}{2} \sum_i \hat{\sigma}^x_i
+ \frac{1}{2} \sum_i \Big[ \tilde{\delta}_i - \frac{1}{2} \sum_{j \neq i} \tilde{J}_{ij} \Big] \hat{\sigma}^z_i + \text{const},
$$

where $\tilde{\delta}_i = \tilde{\delta} + \epsilon_i \tilde{\Delta}$ is the total detuning of atom $i$.
The interaction is antiferromagnetic, the drive amplitude acts as a transverse field, and the detuning acts as a longitudinal field.
The interactions reduce this longitudinal field by a site-dependent amount $\frac{1}{2}\sum_{j \neq i} \tilde{J}_{ij}$, so atoms at the edge of the register, which have fewer neighbors, have their field reduced less than atoms in the bulk, even when the detuning is uniform.
The [TFIM tutorial](../tutorials/Critical_state_TFIM.md) uses this mapping to prepare the critical state of a transverse-field Ising chain.

### Interaction reference

In QoolQit, the dimensionless Hamiltonian is obtained from the physical Hamiltonian (see [Derivation](#derivation-the-maximum-interaction-energy-reference)) by rescaling the interaction and the drive terms such that, equivalently:

- The minimum pairwise distance between atoms is $1$:

$$\tilde{r}_{ij}\geq 1$$

- The maximum interaction energy (since $\tilde{J}_{ij}=1/\tilde{r}_{ij}^{6}$) is 1:

$$\tilde{J}_{ij}\leq 1$$

!!! info "QoolQit Model"

    QoolQit introduces a **dimensionless model** where all quantities are expressed relative to an **interaction reference**, such that $\tilde{r}_{ij}\geq 1$ and $\tilde{J}_{ij}\leq 1$.

Such a reference makes the program definition hardware independent and provides several advantages:

- **Removal of hardware-specific constants:** By defining a new unit of energy, all device-dependent constants are factored out.
- **Dimensionless parameters:** Expressing drive and interaction strengths as dimensionless quantities makes it easier to explore different physical regimes.
- **Portability:** Programs can be transferred across different devices and hardware generations with minimal modifications, improving reproducibility and reducing platform-specific code.
- **Hardware-agnostic algorithm development:** Developers can design algorithms that focus on the underlying physics and computational logic rather than hardware-specific implementation details.

To help users understand how to define a program, we briefly describe below the expected physical regimes for particular choices of driving strength (amplitude) and program duration. We will see that their values relative to the program's maximum interaction strength are what matter. Thus QoolQit's choice of dimensionless units is natural: interactions are always of order unity, providing an intuitive reference scale for all other quantities.

### Drive regimes

Since the drive's amplitude $\tilde{\Omega}$ is expressed relative to the maximum interaction strength, strong and weak drive regimes are defined independently of the specific geometry:

| Regime       | Condition                                   | Intuition                                                          |
| ------------ | ------------------------------------------- | ------------------------------------------------------------------ |
| Strong drive | $\tilde{\Omega} \gg \tilde J_{\text{max}}$  | Controls dominate; interactions are a perturbation                 |
| Balanced     | $\tilde{\Omega} \sim \tilde J_{\text{max}}$ | Controls and interactions compete                                  |
| Weak drive   | $\tilde{\Omega} \ll \tilde J_{\text{max}}$  | Interactions dominate; blockade and correlation effects are strong |

The same comparison holds for each pair of atoms: a pair $(i, j)$ is blockaded when $\tilde{\Omega} \ll \tilde{J}_{ij}$, that is, when it is well inside the [blockade radius](atoms_as_qubits.md#blockaded-or-not-distance-against-drive) $\tilde{r}_b = \tilde{\Omega}^{-1/6}$.
In a generic register, different pairs can be in different regimes at the same time.

### Time regimes

In an interacting many-body system, time can be naturally measured relative to the timescale on which interactions generate correlations. Roughly speaking, a time $\tilde{t} \sim 1/\tilde J_{\text{max}}$ is enough for nearest-neighbor sites to begin developing correlations. More generally, $\tilde{t} \sim n/\tilde J_{\text{max}}$ can be interpreted as the timescale on which correlations may have propagated over a distance of order $n$ lattice spacings.

| Regime            | Condition                                | Intuition                                                                                   |
| ----------------- | ---------------------------------------- | ------------------------------------------------------------------------------------------- |
| Short time        | $\tilde{t} \ll 1/\tilde J_{\text{max}}$  | Evolution is too brief for interactions to significantly build up correlations              |
| Intermediate time | $\tilde{t} \sim 1/\tilde J_{\text{max}}$ | Interactions begin to visibly affect the dynamics; nearest-neighbor correlations can emerge |
| Long time         | $\tilde{t} \gg 1/\tilde J_{\text{max}}$  | Correlations and many-body interaction effects have had time to spread across the system    |

Similarly, a pair $(i, j)$ becomes correlated once $\tilde{t} \gtrsim 1/\tilde{J}_{ij}$ and the drive has had time to excite it, $\tilde{t} \gtrsim 1/\tilde{\Omega}$.
The closest pairs are correlated first, and distant atoms later, mostly through chains of close neighbors rather than through their weak direct interaction.

Next we will discuss the compilation, the crucial step to translate a QoolQit dimensionless program to a sequence of operations that can be realized on a real neutral-atom-based QPU.

## Compilation

A QoolQit program is expressed in dimensionless units, allowing users to define problems independently of any specific hardware platform.
In contrast, hardware specifications are given in physical units and can only realize a limited range of parameter values.
Thus, before executing it on real hardware, a program must be compiled. This happens in two steps:

- **Dimensionalization**: Converts dimensionless parameters into physical units of energy, distance, and time so that they are compatible with the capabilities of the target device, when possible.
- **Translation**: Compiles the program into a lower-level representation that can directly instruct the target hardware (e.g., a [Pulser sequence](https://docs.pasqal.com/pulser/)).

We refer to this overall two-step process as **compilation**.

!!! info "Compilation in QoolQit"

    Translating a program to physical units and a set of hardware executable instructions.

As anticipated, the choice of device sets the reference interaction energy.
Consequently, the conversion to physical units, such as distances and laser amplitudes, is determined during the compilation step for the target device.
The next section introduces the dimensionless model used in QoolQit, provides a brief derivation, and explains how the corresponding conversion factors to physical units are obtained.

### Derivation: the maximum interaction energy reference

This section describes how QoolQit's dimensionless formulation connects to real physical quantities, precisely defining the reference interaction energy.
In physical units, the Rydberg Hamiltonian reads:

$$
H(t) =
\underbrace{\sum_{i<j} \frac{C_6}{r_{ij}^{6}} \hat{n}_{i} \hat{n}_{j}}_{\text{interactions}}
+
\underbrace{\sum_i \frac{\Omega(t)}{2}\left(\cos(\phi)\,\hat{\sigma}_{i}^{x} + \sin(\phi)\,\hat{\sigma}_{i}^{y}\right)}_{\text{global drive}}
-
\underbrace{\sum_i \left(\delta(t) + \epsilon_i\Delta(t)\right)\hat{n}_{i}}_{\text{detuning}}.
$$

| Symbol                                | Description                                                                        | units                                     |
| ------------------------------------- | ---------------------------------------------------------------------------------- | ----------------------------------------- |
| $C_6(n)$                              | Interaction coefficient for Rydberg level $n$. Also depends on the atomic species. | $\mathrm{rad/\mu s}\times\mu\mathrm{m}^6$ |
| $r_{ij}$                              | Physical distance between atom sites $i$ and $j$.                                  | $\mu\mathrm{m}$                           |
| $\Omega(t)$, $\delta(t)$, $\Delta(t)$ | Physical drive parameters.                                                         | $\mathrm{rad/\mu s}$                      |
| $t$                                   | Physical time.                                                                     | $\mu\mathrm{s}$                           |

Every neutral-atom device is characterized by a minimum allowed atom separation $r_{\text{min}}^{d}$, determined by hardware constraints. This minimum spacing corresponds to the largest pairwise interaction the device can produce:

!!! info "Maximum interaction energy"

    $$
    J_{\text{max}}^{d} = \frac{C_6}{(r_{\text{min}}^{d})^{6}}.
    $$

    Both $r_{\text{min}}^{d}$ and $J_{\text{max}}^{d}$ are **device constants**. They are determined by the particular hardware on which the program is executed.

QoolQit takes this $J_{\text{max}}^{d}$ as the **reference energy scale** for adimensionalization, and the corresponding minimum spacing as the reference distance.

All Hamiltonian parameters, and the time, are expressed relative to this fixed scale:

$$
\tilde{r}_{ij} = \frac{r_{ij}}{r_{\text{min}}^{d}},
\qquad
\tilde{J}_{ij} = \frac{1}{\tilde{r}_{ij}^6} = \frac{C_6/r_{ij}^6}{J_{\text{max}}^{d}},
$$

$$
\tilde{\Omega} = \frac{\Omega}{J_{\text{max}}^{d}},
\qquad
\tilde{\delta} = \frac{\delta}{J_{\text{max}}^{d}},
\qquad
\tilde{\Delta} = \frac{\Delta}{J_{\text{max}}^{d}},
\qquad
\tilde{t} = J_{\text{max}}^{d}\, t.
$$

Most programs are built starting from the definition of a set of coordinates for the atoms (register), or equivalently an interaction matrix.
For this reason renormalization provides a natural constraint for program feasibility.
Since $J_{\text{max}}^{d}$ is the largest interaction the device can produce, every physically realizable register satisfies $\tilde r_{ij} \geq 1$ or equivalently $\tilde J_{ij} \leq 1$.
