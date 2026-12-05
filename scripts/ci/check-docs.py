#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check relative Markdown links in the maintained documentation set."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
TARGETS = [
    ROOT / "README.md",
    ROOT / "SECURITY.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "CHANGELOG.md",
    ROOT / "docs" / "README.md",
    ROOT / "docs" / "architecture" / "ADR-0006-single-device-deployment-strategy.md",
    *sorted((ROOT / "docs" / "phase-sr-iv").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-sr-iv-b").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h3").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h4").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h4-r3").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h6").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h6-p").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h6-p3").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h7").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h8").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h8-ii").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h8-iii").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h8-iv").glob("*.md")),
    *sorted((ROOT / "docs" / "phase-h8-v").glob("*.md")),
    *sorted((ROOT / "docs" / "release" / "0.2.0-experimental").glob("*.md")),
]
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_RE = re.compile(r"`[^`]*`")


def cleaned(text: str) -> str:
    return INLINE_RE.sub("", FENCE_RE.sub("", text))


def main() -> int:
    bad = 0
    checked = 0
    for source in TARGETS:
        if not source.is_file():
            print(f"FAIL: missing documentation file {source.relative_to(ROOT)}")
            bad += 1
            continue
        text = cleaned(source.read_text(encoding="utf-8", errors="replace"))
        for raw in LINK_RE.findall(text):
            target = raw.strip()
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            target = target.split(" ", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if target.startswith("/"):
                continue
            target = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not target:
                continue
            resolved = (source.parent / target).resolve()
            checked += 1
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                print(f"FAIL: {source.relative_to(ROOT)}: link escapes repository: {raw}")
                bad += 1
                continue
            if not resolved.exists():
                print(f"FAIL: {source.relative_to(ROOT)}: broken link: {raw}")
                bad += 1
    if bad:
        print(f"documentation check failed ({bad} issue(s), {checked} links checked)")
        return 1
    print(f"documentation check passed ({checked} relative links)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
