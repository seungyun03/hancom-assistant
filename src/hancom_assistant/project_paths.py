"""Stable paths independent of cwd and executable location."""
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'requirements.txt').is_file())
