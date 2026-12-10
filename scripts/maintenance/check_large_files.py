#!/usr/bin/env python3
"""Check for files larger than 10MB (excluding .git and data/tick)."""

import sys
from pathlib import Path

SIZE_LIMIT = 10 * 1024 * 1024  # 10MB
EXCLUDED_DIRS = {".git", "data/tick", "node_modules"}


def main():
    root = Path()
    large = []
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        rel = f.as_posix()
        if any(rel.startswith(d) or f"/{d}/" in rel for d in EXCLUDED_DIRS):
            continue
        try:
            if f.stat().st_size > SIZE_LIMIT:
                large.append(rel)
        except OSError:
            continue
    if large:
        sys.stderr.write("❌ Large files found:\n")
        for f in large:
            sys.stderr.write(f"  {f}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
