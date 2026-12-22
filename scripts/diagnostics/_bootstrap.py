"""Shared project imports for optional manual diagnostics."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'/'hancom_assistant'),str(ROOT/'scripts'),str(ROOT/'tests')]
os.chdir(ROOT)
