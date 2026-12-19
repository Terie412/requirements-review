"""Run from the repository root with python -m unittest discover -s tests -t ."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / ".deps")]
