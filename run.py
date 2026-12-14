#!/usr/bin/env python3
"""Runner script for patient_stay CLI."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from patient_stay.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
