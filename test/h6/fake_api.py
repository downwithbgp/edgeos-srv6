#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Fake ``my_cli_shell_api`` for the H6 off-device qualification.

The fake reads a nested EdgeOS-style configuration object from
``H6_FAKE_API_WORKING`` or ``H6_FAKE_API_ACTIVE`` and implements the working
and active API families.  It is a test fixture only; it is never installed on
the router.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

WORKING = os.environ.get("H6_FAKE_API_WORKING", "")
ACTIVE = os.environ.get("H6_FAKE_API_ACTIVE", "")
FAIL = os.environ.get("H6_FAKE_API_FAIL", "")

_MISSING = object()
ACTIVE_VERBS = {"existsActive", "returnActiveValue", "returnActiveValues",
                "listActiveNodes"}


def load(path: str, label: str):
    if not path:
        print(f"fake my_cli_shell_api: {label} source is unset",
              file=sys.stderr)
        return None
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"fake my_cli_shell_api: cannot read {label} source: {exc}",
              file=sys.stderr)
        return None


def walk(tree, path: list[str]):
    node = tree
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return _MISSING
        node = node[key]
    return node


def main(argv: list[str]) -> int:
    if FAIL:
        print("fake my_cli_shell_api failure", file=sys.stderr)
        return 2
    if not argv:
        print("fake my_cli_shell_api: missing command", file=sys.stderr)
        return 2
    verb, *path = argv
    active = verb in ACTIVE_VERBS
    tree = load(ACTIVE if active else WORKING,
                "active" if active else "working")
    if tree is None:
        return 2
    node = walk(tree, path)
    if verb in ("exists", "existsActive"):
        return 0 if node is not _MISSING else 1
    if verb in ("returnValue", "returnActiveValue"):
        if node is _MISSING:
            return 1
        if not isinstance(node, (str, int)):
            print("fake my_cli_shell_api: returnValue is not a leaf",
                  file=sys.stderr)
            return 2
        print(node)
        return 0
    if verb in ("returnValues", "returnActiveValues"):
        if node is _MISSING:
            return 1
        values = node if isinstance(node, list) else [node]
        for value in values:
            if isinstance(value, (dict, list)):
                print("fake my_cli_shell_api: returnValues is not a leaf",
                      file=sys.stderr)
                return 2
        # The vendor quotes returned leaf values.  The working API was
        # observed one value per line; the active API emits the values on one
        # line as space-separated single-quoted tokens.
        if active:
            print(" ".join(f"'{value}'" for value in values))
        else:
            for value in values:
                print(f"'{value}'")
        return 0
    if verb in ("listNodes", "listActiveNodes"):
        if node is _MISSING:
            return 1
        if not isinstance(node, dict):
            print("fake my_cli_shell_api: listNodes is not a node",
                  file=sys.stderr)
            return 2
        # The vendor API emits space-separated single-quoted tag names.
        print(" ".join(f"'{key}'" for key in sorted(node)))
        return 0
    print(f"fake my_cli_shell_api: unsupported command {verb}",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
