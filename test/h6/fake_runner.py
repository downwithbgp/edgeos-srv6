#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Fake command runtime for the H6 off-device qualification.

The real ``vyatta-srv6`` reconciler executes argv-form commands.  This runner
receives those argv arrays through EDGEOS_SRV6_RUN, records them, and keeps a
small JSON model of chains, routes, tunnel source and module state.  It is a
test fixture only; it is never installed on the router.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_api

STATE = Path(os.environ["H6_FAKE_STATE"])
LOG = Path(os.environ["H6_FAKE_LOG"])
PROC = Path(os.environ.get("H6_FAKE_PROC_MODULES",
                           os.environ.get("EDGEOS_SRV6_PROC_MODULES",
                                          "/tmp/h6-proc-modules")))
FAIL_MATCH = os.environ.get("H6_FAIL_MATCH", "")
args = sys.argv[1:]
joined = " ".join(args)


def load() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(data: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


def log(rc: int, extra: str = "") -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": args, "rc": rc, "extra": extra},
                            sort_keys=True) + "\n")


def write_proc(state: dict) -> None:
    if state.get("module"):
        PROC.write_text(
            f"srv6_core 11387 {state.get('module_refs', 0)} - Live "
            "0x00000000 (O)\n")
    else:
        PROC.write_text("")


def main() -> int:
    if FAIL_MATCH and FAIL_MATCH in joined:
        log(1, "injected failure")
        return 1
    state = load()
    state.setdefault("chains", {})
    state.setdefault("routes", {})
    state.setdefault("ifaddrs", {})
    state.setdefault("tunsrc", "::")
    state.setdefault("module", False)
    state.setdefault("module_refs", 0)
    base = os.path.basename(args[0]) if args else ""
    rc = 0
    if base == "ip6tables":
        rc = ip6tables(state, args[1:])
    elif base == "ip":
        rc = ip(state, args[1:])
    elif base == "insmod":
        state["module"] = True
        state["module_refs"] = 0
        write_proc(state)
    elif base == "rmmod":
        if state.get("module_refs", 0) != 0:
            rc = 1
        else:
            state["module"] = False
            write_proc(state)
    elif base == "modinfo":
        print("vermagic: 4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT")
    elif base == "my_cli_shell_api":
        rc = fake_api.main(args[1:])
        log(rc)
        return rc
    else:
        rc = 0
    save(state)
    write_proc(state)
    log(rc)
    return rc


def chain_key(table: str, chain: str) -> str:
    return f"{table}:{chain}"


def parse_table(args: list[str]) -> tuple[str, list[str]]:
    table = "filter"
    out = []
    i = 0
    while i < len(args):
        if args[i] == "-t" and i + 1 < len(args):
            table = args[i + 1]
            i += 2
            continue
        out.append(args[i])
        i += 1
    return table, out


def ip6tables(state: dict, raw: list[str]) -> int:
    table, args = parse_table(raw)
    action = None
    index = None
    for i, token in enumerate(args):
        if token in ("-N", "-A", "-I", "-D", "-F", "-X", "-S"):
            action = token
            index = i
            break
    if action is None or index is None or index + 1 >= len(args):
        return 2
    chain = args[index + 1]
    key = chain_key(table, chain)
    spec = args[index + 2:]
    if action == "-N":
        if key in state["chains"]:
            return 1
        state["chains"][key] = []
        return 0
    if action == "-S":
        if key not in state["chains"]:
            return 1
        print(f"-N {chain}")
        for rule in state["chains"][key]:
            print(f"-A {chain} {rule}")
        return 0
    if key not in state["chains"]:
        # Built-in chains exist implicitly.
        if chain in ("PREROUTING", "FORWARD", "INPUT", "OUTPUT",
                     "POSTROUTING"):
            state["chains"][key] = []
        else:
            return 1
    chain_rules = state["chains"][key]
    if action == "-F":
        chain_rules.clear()
        return 0
    if action == "-X":
        if chain_rules:
            return 1
        for other_key, rules in state["chains"].items():
            if other_key == key:
                continue
            for rule in rules:
                if re.search(rf"(?:^|\s)-j\s+{re.escape(chain)}(?:\s|$)",
                             rule):
                    return 1
        if key in state["chains"]:
            del state["chains"][key]
            return 0
        return 1
    text = " ".join(spec)
    if action == "-A":
        chain_rules.append(text)
        return 0
    if action == "-I":
        pos = 1
        if spec and spec[0].isdigit():
            pos = int(spec[0])
            spec = spec[1:]
        text = " ".join(spec)
        pos = max(1, min(pos, len(chain_rules) + 1))
        chain_rules.insert(pos - 1, text)
        return 0
    if action == "-D":
        if spec and spec[0].isdigit():
            pos = int(spec[0]) - 1
            if 0 <= pos < len(chain_rules):
                del chain_rules[pos]
                return 0
            return 1
        if text in chain_rules:
            chain_rules.remove(text)
            return 0
        return 1
    return 2


def ip(state: dict, args: list[str]) -> int:
    if not args:
        return 2
    if args[0] == "-6" and len(args) >= 2 and args[1] == "sr":
        if len(args) >= 3 and args[2] == "tunsrc":
            if len(args) >= 4 and args[3] == "set":
                if len(args) < 5:
                    return 2
                state["tunsrc"] = args[4]
                return 0
            if len(args) >= 4 and args[3] == "show":
                print(state.get("tunsrc", "::"))
                return 0
        return 2
    if args[0] == "-6" and len(args) >= 2 and args[1] == "-o":
        # ip -6 -o addr show dev <if> scope global
        if "show" in args and "dev" in args:
            dev = args[args.index("dev") + 1]
            addrs = state.get("ifaddrs", {}).get(dev, [])
            if not addrs:
                return 1
            for addr in addrs:
                print(f"inet6 {addr} scope global {dev}")
            return 0
        return 2
    if args[0] == "-6" and len(args) >= 2 and args[1] == "route":
        if len(args) < 3:
            return 2
        op = args[2]
        rest = args[3:]
        if op in ("replace", "del", "add"):
            if not rest:
                return 2
            prefix = rest[0]
            table = "main"
            # `table N` in an seg6local action is the service table, not the
            # route table; the SID route is in main.
            if "seg6local" not in rest and "table" in rest:
                table = rest[rest.index("table") + 1]
            key = f"{prefix}|{table}"
            if op == "del":
                if key not in state["routes"]:
                    return 1
                del state["routes"][key]
                return 0
            state["routes"][key] = " ".join(args)
            return 0
        if op == "show":
            table = "main"
            prefix = None
            i = 0
            while i < len(rest):
                if rest[i] == "table" and i + 1 < len(rest):
                    table = rest[i + 1]
                    i += 2
                    continue
                if rest[i] in ("proto", "metric", "dev") and i + 1 < len(rest):
                    i += 2
                    continue
                if not rest[i].startswith("-"):
                    prefix = rest[i]
                i += 1
            wanted = [
                key for key in state["routes"]
                if key.endswith(f"|{table}")
                and (prefix is None or key.startswith(f"{prefix}|"))
            ]
            if wanted:
                for key in wanted:
                    prefix = key.split("|", 1)[0]
                    print(f"{prefix} {state['routes'][key]}")
                return 0
            return 1
        if op == "get":
            return 0
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
