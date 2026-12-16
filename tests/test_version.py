from __future__ import annotations

import tomllib
from pathlib import Path

from qoolqit import __version__ as init_version


def test_qoolqit_version() -> None:
    with Path("pyproject.toml").open("rb") as file:
        pyproject_version = tomllib.load(file)["project"]["version"]

    assert init_version == pyproject_version
