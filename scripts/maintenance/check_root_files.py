#!/usr/bin/env python3
"""Check for forbidden files in repo root."""

import sys
from pathlib import Path


def main():
    root = Path()
    forbidden_patterns = ["*.py", "*.cs", "*.mq5", "*.json", "*.log", "*.ex5", "*.html"]
    allowed = {
        "CLAUDE.md",
        "README.md",
        "requirements.txt",
        ".gitignore",
        ".env",
        ".env.example",
        "DEPLOYMENT_SUMMARY.md",
        "PROGRESS_SUMMARY.md",
        "PROJECT_STATUS.md",
        "pyproject.toml",
    }

    for f in root.iterdir():
        if not f.is_file():
            continue
        if f.name in allowed:
            continue
        # Check if matches forbidden pattern
        for pattern in forbidden_patterns:
            if f.match(pattern):
                sys.stderr.write(f"❌ Forbidden root file: {f.name}\n")
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
