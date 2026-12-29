# SPDX-License-Identifier: GPL-3.0-only
"""Lets the tests import this folder's modules, which are not an installed package. Everything here runs without
PyTorch, so in Sloth's own environment."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
