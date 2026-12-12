"""Locate the desktop data folders in a checkout or a portable Windows build."""

import sys
from pathlib import Path


def desktop_data_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


DATA_ROOT = desktop_data_root()
