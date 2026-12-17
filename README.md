<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/extras/assets/logo/qoolqit_logo_white.svg" width="60%">
    <source media="(prefers-color-scheme: light)" srcset="./docs/extras/assets/logo/qoolqit_logo_darkgreen.svg" width="60%">
    <img alt="QoolQit logo" src="https://raw.githubusercontent.com/pasqal-io/qoolqit/main/docs/extras/assets/logo/qoolqit_logo_darkgreen.svg" width="60%">
  </picture>
</div>

<p align="center">
  <strong>QoolQit</strong> is a Python library for algorithm development in the Rydberg Analog Model.
</p>

**For more detailed information, [check out the documentation](https://pasqal-io.github.io/qoolqit/latest/)**.

## Install from PyPI
QoolQit can be installed from PyPI with your favorite pyproject-compatible Python manager.
On `pip`, for example:

```sh
pip install qoolqit
```

Some features need optional dependencies, such as the `emu-sv` and `emu-mps` emulators, or support for PyTorch and PyTorch Geometric. To install them all:

```sh
pip install "qoolqit[extras]"
```

## Install from source
If you wish to install directly from the source, for example, if you are developing code for QoolQit, you can:

1) Clone the [QoolQit GitHub repository](https://github.com/pasqal-io/qoolqit)

   ```sh
   git clone https://github.com/pasqal-io/qoolqit.git
   ```

2) Set up an environment for developing. From your `qoolqit` folder, again install with your favorite environment/package managers.
   On `venv`/`pip`, for example:

   ```sh
   python -m venv .venv
   source .venv/bin/activate
   pip install -e . --group dev  # requires pip 25.1+
   ```

   With [uv](https://docs.astral.sh/uv/), which installs the `dev` group by default:

   ```sh
   uv sync
   source .venv/bin/activate
   ```

## Citing QoolQit

If you use QoolQit in your work, please cite the [QoolQit paper](https://arxiv.org/abs/2612.26233):

```bibtex
@misc{santini2026qoolqit,
  title={QoolQit: a Python library for algorithm development in the Rydberg analog model},
  author={Alessandro Santini and Stefano Grava and Francesco Ferrulli and Vittorio Vitale},
  year={2026},
  eprint={2612.26233},
  archivePrefix={arXiv},
  primaryClass={quant-ph},
  url={https://arxiv.org/abs/2612.26233},
}
```

Please also cite the QoolQit version you used, to recognize its contributors' efforts. Each release has its own DOI on [Zenodo](https://doi.org/10.5281/zenodo.24505634): the link opens the latest one, select yours under "Versions" and export its BibTeX.

## Getting in touch

- [Pasqal Community Portal](https://community.pasqal.com/) (forums, chat, tutorials, examples, code library).
- [GitHub Repository](https://github.com/pasqal-io/qoolqit/) (source code, issue tracker).
- [Professional Support](https://www.pasqal.com/contact-us/) (if you need tech support, custom licenses, a variant of this library optimized for your workload, your own QPU, remote access to a QPU, ...)
