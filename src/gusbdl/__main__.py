"""This module runs the ``gus-bdl`` command-line interface with ``python -m gusbdl``."""

from __future__ import annotations  # For postponed evaluation of annotations

from gusbdl.cli import cli  # For the console script that python -m runs

if __name__ == "__main__":
    cli()
