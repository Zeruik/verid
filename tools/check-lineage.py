"""Compatibility entry. Copy verid/lineage_reader.py alone for standalone use."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "verid" / "lineage_reader.py"), run_name="__main__")
