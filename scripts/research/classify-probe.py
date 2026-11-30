#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Classify out-of-tree module imports against the vendor export inventory."""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path


def read_symvers(path: Path) -> dict[str, tuple[str, str]]:
    exports: dict[str, tuple[str, str]] = {}
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) >= 4:
            exports[fields[1]] = (fields[2], fields[3])
    return exports


def read_names(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {line.strip() for line in path.read_text().splitlines() if line.strip()}


def read_nm_undefined(path: Path) -> list[str]:
    symbols: set[str] = set()
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("U "):
            symbol = stripped.split()[-1]
            if symbol != "__this_module":
                symbols.add(symbol)
    return sorted(symbols)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symvers", required=True, type=Path)
    parser.add_argument("--stock-exports", required=True, type=Path)
    parser.add_argument("--vmlinux-exports", type=Path)
    parser.add_argument("--nm-output", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    symvers = read_symvers(args.symvers)
    stock = read_names(args.stock_exports)
    vmlinux = read_names(args.vmlinux_exports) if args.vmlinux_exports else set()
    imports = read_nm_undefined(args.nm_output)

    rows = []
    counts: Counter[tuple[str, str, str]] = Counter()
    for symbol in imports:
        if symbol not in symvers:
            provider = export_type = "not exported"
            status = "unavailable"
        else:
            provider, export_type = symvers[symbol]
            if provider == "net/ipv6/ipv6":
                status = "confirmed" if symbol in stock else "missing from stock ipv6.ko"
            elif provider == "vmlinux":
                if not vmlinux:
                    status = "unchecked (no vmlinux export list)"
                else:
                    status = "confirmed" if symbol in vmlinux else "missing from stock vmlinux"
            else:
                status = "unchecked (unknown provider)"
        rows.append((symbol, provider, export_type, status))
        counts[(provider, export_type, status.split(" ")[0])] += 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "provider", "export_type", "stock_status"])
        writer.writerows(rows)

    print(f"imports: {len(rows)}")
    for key, count in sorted(counts.items()):
        print(f"  {key[0]:16} {key[1]:24} {key[2]:10} {count}")
    missing = [row for row in rows if row[3].startswith("missing") or row[3] == "unavailable"]
    if missing:
        print("unresolved or unconfirmed imports:", file=sys.stderr)
        for row in missing:
            print(f"  {row[0]} ({row[1]}, {row[2]}, {row[3]})", file=sys.stderr)
        return 1
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
