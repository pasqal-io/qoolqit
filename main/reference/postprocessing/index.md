## postprocessing

Observables estimated from the measured bitstrings.

Functions:

- **`correlation_matrix_from_bitstrings`** –

  Estimate the correlations \\(\\langle n\_i n\_j \\rangle\\) from measured bitstrings.
- **`occupation_from_bitstrings`** –

  Estimate the Rydberg occupation of each qubit from measured bitstrings.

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
