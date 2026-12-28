"""Direct launcher for the extracted offline edition."""
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    raise SystemExit("Verid requires Python 3.11+.")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verid.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
