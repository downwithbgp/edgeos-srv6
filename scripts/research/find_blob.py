#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Locate a byte blob in a larger binary and print its offset."""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} BLOB HAYSTACK", file=sys.stderr)
        return 2
    blob = Path(sys.argv[1]).read_bytes()
    haystack = Path(sys.argv[2]).read_bytes()
    offset = haystack.find(blob)
    print(f"offset={offset} blob_len={len(blob)} hay_len={len(haystack)}")
    return 0 if offset >= 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
