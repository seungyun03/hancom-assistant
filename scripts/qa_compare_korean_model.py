"""Evaluate the same independent cases with the downloaded Korean model, without changing app defaults."""
import _bootstrap
import app_core
app_core.MODEL='exaone3.5:7.8b'
from qa_broad_completion_probe import main
if __name__=='__main__':main()
