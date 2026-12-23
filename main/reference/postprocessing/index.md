## postprocessing

Observables estimated from the measured bitstrings.

Functions:

- **`bootstrap_error`** –

  Estimate the shot-noise error of an observable computed from measured bitstrings.
- **`correlation_matrix_from_bitstrings`** –

  Estimate the correlations \\(\\langle n\_i n\_j \\rangle\\) from measured bitstrings.
- **`occupation_from_bitstrings`** –

  Estimate the Rydberg occupation of each qubit from measured bitstrings.

### bootstrap\_error

```
bootstrap_error(
    counts: Mapping[str, int],
    observable: Callable[
        [dict[str, int]], NDArray[float64] | float
    ],
    *,
    n_resamples: int = 100,
    seed: int | Generator | None = None,
    rng: Generator | int | None = None,
) -> NDArray[float64]
```

Estimate the shot-noise error of an observable computed from measured bitstrings.

Resamples the shots with replacement and returns the standard deviation of the observable over the resamplings. Only the shot noise is accounted for.

Parameters:

- **`counts`** (`Mapping[str, int]`) –

  measured bitstrings and their counts, e.g. `results.final_bitstrings`.
- **`observable`** (`Callable[[dict[str, int]], NDArray[float64] | float]`) –

  function of the counts, e.g. `occupation_from_bitstrings`.
- **`n_resamples`** (`int`, default: `100` ) –

  number of resamplings.
- **`seed`** (`int | Generator | None`, default: `None` ) –

  deprecated, use `rng` instead, which gives the same results.
- **`rng`** (`Generator | int | None`, default: `None` ) –

  random generator that draws the resamplings. When None, a new [`numpy.random.Generator`](<https://numpy.org/doc/stable/reference/random/generator.html#numpy.random.Generator>) is created using entropy from the operating system. Types other than `numpy.random.Generator`, like an integer seed, are passed to [`numpy.random.default_rng`](<https://numpy.org/doc/stable/reference/random/generator.html#numpy.random.default_rng>) to instantiate a `Generator`.

Returns:

- `NDArray[float64]` –

  One standard deviation of the observable, as an array with the shape of its output.

Raises:

- `ValueError` –

  If `counts` is empty or `n_resamples` is below 2.
- `TypeError` –

  If both `seed` and `rng` are set.

> [!NOTE]
>
> The returned error is itself uncertain, because it is estimated from a finite number of resamplings: its relative uncertainty is about `1 / sqrt(2 * n_resamples)`. The default of 100 gives 7%, enough for an error bar quoted with one or two significant digits. For a relative uncertainty `p`, use about `1 / (2 * p**2)` resamplings, e.g. 200 for 5% or 1250 for 2%; the run time grows linearly with `n_resamples`.

Examples:

Shot-noise error of the connected correlations, corrected for detection errors:

```
import numpy as np

from qoolqit.postprocessing import (
    bootstrap_error,
    correlation_matrix_from_bitstrings,
    occupation_from_bitstrings,
)


def connected_correlations(counts):
    occupation = occupation_from_bitstrings(counts, p_false_pos=0.01, p_false_neg=0.05)
    correlations = correlation_matrix_from_bitstrings(
        counts, p_false_pos=0.01, p_false_neg=0.05
    )
    return correlations - np.outer(occupation, occupation)


counts = results.final_bitstrings
value = connected_correlations(counts)
error = bootstrap_error(
    counts, connected_correlations, rng=np.random.default_rng(2531035777)
)
```

### correlation\_matrix\_from\_bitstrings

```
correlation_matrix_from_bitstrings(
    counts: Mapping[str, int],
    *,
    p_false_pos: float = 0.0,
    p_false_neg: float = 0.0,
) -> NDArray[float64]
```

Estimate the correlations \\(\\langle n\_i n\_j \\rangle\\) from measured bitstrings.

For \\(i \\neq j\\), corrects for detection errors, assumed independent between qubits, with

\\\[ \\langle n\_i n\_j \\rangle = \\frac{(1 - \\varepsilon)^2 p^{11}\_{ij} + \\varepsilon^2 p^{00}\_{ij} - \\varepsilon (1 - \\varepsilon) p^{01}\_{ij}}{(1 - \\varepsilon - \\varepsilon')^2}, \\\]

where \\(p^{11}\_{ij}\\), \\(p^{00}\_{ij}\\) and \\(p^{01}\_{ij}\\) are the fractions of bitstrings in which qubits \\(i\\) and \\(j\\) both read 1, both read 0, and read differently.

Parameters:

- **`counts`** (`Mapping[str, int]`) –

  measured bitstrings and their counts, e.g. `results.final_bitstrings`.
- **`p_false_pos`** (`float`, default: `0.0` ) –

  probability \\(\\varepsilon\\) of reading a ground-state qubit as 1.
- **`p_false_neg`** (`float`, default: `0.0` ) –

  probability \\(\\varepsilon'\\) of reading a Rydberg-state qubit as 0.

Returns:

- `NDArray[float64]` –

  The matrix of correlations, in the order of the bitstrings, not clipped to \[0, 1\].
- `NDArray[float64]` –

  Its diagonal is the occupation given by
- `NDArray[float64]` –

  [`occupation_from_bitstrings`](<https://pasqal-io.github.io/qoolqit/main/reference/postprocessing/index.md#qoolqit.postprocessing.occupation_from_bitstrings> "<code class=\"doc-symbol doc-symbol-heading doc-symbol-function\"></code>            <span class=\"doc doc-object-name doc-function-name\">occupation_from_bitstrings</span>").

Raises:

- `ValueError` –

  If the detection errors are not probabilities with a sum below 1, if `counts` is empty, or if the bitstrings differ in length or contain characters other than 0 and 1.

### occupation\_from\_bitstrings

```
occupation_from_bitstrings(
    counts: Mapping[str, int],
    *,
    p_false_pos: float = 0.0,
    p_false_neg: float = 0.0,
) -> NDArray[float64]
```

Estimate the Rydberg occupation of each qubit from measured bitstrings.

Corrects for detection errors by inverting \\(p\_i = \\varepsilon + (1 - \\varepsilon - \\varepsilon') \\langle n\_i \\rangle\\), where \\(p\_i\\) is the fraction of bitstrings in which qubit \\(i\\) reads 1.

Parameters:

- **`counts`** (`Mapping[str, int]`) –

  measured bitstrings and their counts, e.g. `results.final_bitstrings`.
- **`p_false_pos`** (`float`, default: `0.0` ) –

  probability \\(\\varepsilon\\) of reading a ground-state qubit as 1.
- **`p_false_neg`** (`float`, default: `0.0` ) –

  probability \\(\\varepsilon'\\) of reading a Rydberg-state qubit as 0.

Returns:

- `NDArray[float64]` –

  The occupation of each qubit, in the order of the bitstrings, not clipped to \[0, 1\].

Raises:

- `ValueError` –

  If the detection errors are not probabilities with a sum below 1, if `counts` is empty, or if the bitstrings differ in length or contain characters other than 0 and 1.
