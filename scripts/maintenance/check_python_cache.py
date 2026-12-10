#!/usr/bin/env python3
"""Check for Python cache artifacts (__pycache__, .pyc, .pyo)."""

import sys
from pathlib import Path

FORBIDDEN_DIRS = {"__pycache__"}
FORBIDDEN_SUFFIXES = {".pyc", ".pyo"}


def main():
    root = Path()
    found = []
    for f in root.rglob("*"):
        if f.is_dir() and f.name in FORBIDDEN_DIRS:
            found.append(f.as_posix() + "/")
        elif f.is_file() and f.suffix.lower() in FORBIDDEN_SUFFIXES:
            found.append(f.as_posix())
    if found:
        sys.stderr.write("❌ Python cache found:\n")
        for f in found:
            sys.stderr.write(f"  {f}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
