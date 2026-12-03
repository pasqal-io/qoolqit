## postprocessing

Observables estimated from the measured bitstrings.

Functions:

- **`occupation_from_bitstrings`** –

  Estimate the Rydberg occupation of each qubit from measured bitstrings.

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
