#!/usr/bin/env python3
"""Check for compiled binaries (.ex5, .dll, .exe) that should not be committed."""

import sys
from pathlib import Path

FORBIDDEN = {".ex5", ".dll", ".exe"}
EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "bridges/mt5/connector/bin",
    "bridges/mt5/connector/obj",
}


def main():
    root = Path()
    found = []
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        rel = f.as_posix()
        if any(rel.startswith(d) or f"/{d}/" in rel for d in EXCLUDED_DIRS):
            continue
        if f.suffix.lower() in FORBIDDEN:
            found.append(rel)
    if found:
        sys.stderr.write("❌ Compiled binaries found:\n")
        for f in found:
            sys.stderr.write(f"  {f}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
