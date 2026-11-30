#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate SPDX identifiers, license texts and the mixed-license inventory."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE_SUFFIXES = {".c", ".h", ".sh", ".py"}
SOURCE_NAMES = {"Makefile"}
ALLOWED = {"GPL-2.0", "MIT"}
# Copied upstream kernel files keep their original GPL header instead of an
# added SPDX line; they are still GPL-2.0.
ORIGINAL_HEADER_FILES = {
    "src/sr6/seg6_iptunnel.c",
    "src/sr6/seg6_local.c",
}
SPDX_RE = re.compile(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+)")


def main() -> int:
    bad = 0
    counts: dict[str, int] = {}
    files = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
    for rel in files:
        path = Path(rel)
        if path.suffix not in SOURCE_SUFFIXES and path.name not in SOURCE_NAMES:
            continue
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        match = SPDX_RE.search(text)
        if match:
            ident = match.group(1)
            counts[ident] = counts.get(ident, 0) + 1
            if ident not in ALLOWED:
                print(f"FAIL: {rel}: unsupported SPDX identifier {ident!r}")
                bad += 1
            continue
        if rel in ORIGINAL_HEADER_FILES:
            if "GNU General Public License" not in text and "GPL" not in text:
                print(f"FAIL: {rel}: original GPL header not found")
                bad += 1
            counts["GPL-2.0 (original header)"] = counts.get("GPL-2.0 (original header)", 0) + 1
            continue
        print(f"FAIL: {rel}: missing SPDX-License-Identifier")
        bad += 1

    for name, marker in (("GPL-2.0.txt", "GNU GENERAL PUBLIC LICENSE"),
                         ("MIT.txt", "MIT License")):
        path = ROOT / "LICENSES" / name
        if not path.is_file():
            print(f"FAIL: missing LICENSES/{name}")
            bad += 1
        elif marker not in path.read_text(encoding="utf-8", errors="replace"):
            print(f"FAIL: LICENSES/{name}: expected text not found")
            bad += 1

    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8", errors="replace") \
        if (ROOT / "LICENSE").is_file() else ""
    for token in ("GPL-2.0", "MIT"):
        if token not in license_text:
            print(f"FAIL: LICENSE does not mention {token}")
            bad += 1

    if bad:
        print(f"license check failed ({bad} issue(s))")
        return 1
    summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    print(f"license check passed: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
