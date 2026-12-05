#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Publication-safety audit for every object reachable from any ref.

The scanner never prints matched text. It reports the rule, path/object, line
number and a masked digest so a reviewer can inspect privately. Exit status is
nonzero when a high-severity finding exists.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import subprocess
import sys

ALLOWED_EMAILS = {"vadim@vadimpetrov.com"}
ALLOWED_EMAIL_DOMAINS = {"users.noreply.github.com", "example.com", "example.org",
                         "example.net", "invalid", "localhost", "test.invalid"}
H8III_LAB_ADDRESS_DIGESTS = {"sha256:22d1f5c63345"}
# H8-V terminal logs wrap the documentation destination address
# 2001:db8:cafe::1 across lines; the fragments are not standalone addresses.
H8V_EVIDENCE_WRAP_DIGESTS = {"sha256:22d1f5c63345", "sha256:7bd5a05866f1",
                             "sha256:78f8fe47bd64"}
H8II_CILIUM_ROUTER_ID_DIGESTS = {"sha256:a9acb0705378", "sha256:0d0857de1bcd"}
ALLOWED_IPV4 = re.compile(
    r"^(?:0\.0\.0\.0|127\.|10\.0\.2\.|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.|"
    r"169\.254\.|22[4-9]\.|23[0-9]\.|24[0-9]\.|25[0-5]\.)")
ALLOWED_IPV6_NETS = tuple(ipaddress.ip_network(n) for n in (
    "2001:db8::/32",   # documentation
    "fe80::/10",       # link-local
    "ff00::/8",        # multicast
    "fec0::/10",       # deprecated site-local (QEMU-generated in evidence)
    "::/96",           # unspecified/loopback/IPv4-compatible reserved
))
# The SR-IV-B FRR locator test derives this 24-bit block from the documented
# 2001:db8:ffff::/48 locator; it is a lab artifact, not deployment addressing.
# H6 off-device examples and the H6-P2 harness use the isolated fd00::/8 and
# fd42:900::/64 lab ULAs as placeholders, not deployment addressing.
TEST_IPV6_NETS = tuple(ipaddress.ip_network(n) for n in (
    "2001:d00::/24",
    "fd00::/8",
    "fd42:900::/64",
    # H8 kind Docker bridge; lab-only addressing, never deployment.
    "fc00:f853:ccd:e793::/64",
))
TEST_IPV6_PREFIXES = ("manifests/sr-iv-b/", "docs/phase-sr-iv-b/",
                      "manifests/h7/", "docs/phase-h7/", "scripts/h7/",
                      "manifests/h8/", "docs/phase-h8/", "spec/h8/",
                      "manifests/h8-ii/", "docs/phase-h8-ii/",
                      "spec/h8-ii/", "scripts/h8/",
                      "scripts/ci/check-publication.py",
                      "spec/h6/", "docs/phase-h6/", "examples/h6/",
                      "src/h6/", "test/h6/", "scripts/h6/",
                      "scripts/h6p2/", "manifests/h6/")
# H8-III: the PMTUD regression test is a namespace-only reproducer adapted
# from the upstream sr6 selftest.  Its historical revision used exactly six
# RFC 4193 lab tokens.  They are accepted only in the two H8-III artefacts
# that contain them and nowhere else; the current revision uses documentation
# space.  Digests keep the checker's own source free of the literals it
# reports on.
H8III_HISTORICAL_LAB_ADDRESS_DIGESTS = frozenset({
    "sha256:2edf621f4c7e", "sha256:e971921fa315", "sha256:cb2a2b4daa42",
    "sha256:21094bf05ac6", "sha256:2871f0c9997b", "sha256:ce8091f9bbc0",
})
# The committed H8-III exemption revision named the RFC 4193 range as an
# ipaddress network; the scanner sees the "fc00::" prefix before the "/".
# Allowed only in the checker's own source, never in evidence.
H8III_CHECKER_RANGE_DIGESTS = frozenset({"sha256:ae58a01f45ef"})
# The pre-fix scanner source (blob 3e32a794...) documented tokenization with a
# literal address-like example in a comment.  The current source is reworded;
# skip the IPv6 rule only for that historical blob so the rest of history stays
# audited.
HISTORICAL_SCANNER_BLOB = "3e32a794f20299934c8e98e11ed8310c82fe70c4"
# A colon run inside an identifier (for example `EdgeOS::SRV6::Config` or
# `File::Path`) is not an address-like token.  Require a non-word boundary on
# both sides so model/function names do not produce false IPv6 findings.
IPV6_TOKEN = re.compile(r"(?<![0-9A-Za-z_])[0-9A-Fa-f:]{2,}(?![0-9A-Za-z_])")
QEMU_MAC_PREFIXES = ("52:54:00:",)  # QEMU default NIC range
# Official UISP documentation example addresses. They are documentation examples,
# not production addressing, and are accepted only in SR-IV-B records.
DOC_EXAMPLE_IPV4 = {"192.168.1.1", "192.168.1.10", "192.168.1.20"}
DOC_EXAMPLE_PREFIXES = ("spec/sr-iv-b/", "docs/phase-sr-iv-b/",
                        "scripts/ci/check-publication.py")

RULES = [
    ("private-key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"), "high"),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "high"),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "high"),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "high"),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "medium"),
    ("secret-assignment", re.compile(
        r"(?i)\b(?:password|passwd|secret|api[_-]?key|auth[_-]?token)\b\s*[:=]\s*"
        r"[\"']?([^\s\"']{8,})"), "high"),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "medium"),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "high"),
    ("mac", re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b"), "medium"),
    ("serial", re.compile(r"(?i)\b(?:serial(?:\s*(?:number|no\.?))?|s/n)\s*[:=]\s*[A-Z0-9-]{6,}"), "medium"),
]

SKIP_SECRET_PATHS: set[str] = set()


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def reachable_objects() -> dict[str, str]:
    """blob sha -> representative path (or '<commit-message>' for commit bodies)."""
    out: dict[str, str] = {}
    raw = git("rev-list", "--objects", "--all")
    for line in raw.decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        out.setdefault(sha, path or "<tree>")
    return out


def commit_texts() -> list[tuple[str, str]]:
    raw = git("log", "--all", "--format=%H%x00%B%x00")
    parts = raw.decode("utf-8", "replace").split("\x00")
    return [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2) if parts[i]]


def mask(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()[:12]


def check_text(rule: re.Pattern[str], text: str, path: str) -> list[dict]:
    findings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in rule.finditer(line):
            findings.append({"path": path, "line": lineno, "match": m.group(0)})
    return findings


def classify(rule: str, match: str, path: str = "") -> bool:
    """True when the match is allowed."""
    if rule == "email":
        local, _, domain = match.partition("@")
        return match in ALLOWED_EMAILS or domain in ALLOWED_EMAIL_DOMAINS
    if rule == "ipv4":
        try:
            addr = ipaddress.ip_address(match)
        except ValueError:
            return True
        if str(addr) in DOC_EXAMPLE_IPV4 and path.startswith(DOC_EXAMPLE_PREFIXES):
            return True
        if path.startswith(("manifests/h7/", "docs/phase-h7/",
                            "scripts/h7/",
                            "scripts/ci/check-publication.py")) and str(addr) in {
                "10.0.0.1", "10.0.0.2", "10.0.0.3"}:
            # H7 lab BGP router identifiers; not deployment addressing.
            return True
        if path.startswith(("manifests/h8/", "docs/phase-h8/",
                            "spec/h8/", "manifests/h8-ii/",
                            "docs/phase-h8-ii/", "spec/h8-ii/",
                            "scripts/h8/",
                            "scripts/ci/check-publication.py")) and str(addr) in {
                "10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4",
                "10.0.0.5"}:
            # H8 lab BGP router identifiers; not deployment addressing.
            return True
        if (path in ("manifests/h8-ii/evidence/h8ii-twosite.log",
                     "scripts/ci/check-publication.py")
                and mask(str(addr)) in H8II_CILIUM_ROUTER_ID_DIGESTS):
            # Cilium derives its BGP router identifier from the disposable
            # kind node's management address.  A BGP router identifier is a
            # 32-bit protocol field rendered in IPv4 notation, so it is not
            # data-plane IPv4 usage (the H8-II data plane is IPv6-only and
            # management_plane_ipv4_used is recorded as true).
            return True
        return bool(ALLOWED_IPV4.match(match))
    if rule == "mac":
        lowered = match.lower()
        first = int(lowered.split(":")[0], 16)
        # Broadcast, QEMU default and locally administered (random/QEMU) MACs are
        # lab identifiers, not production hardware addresses.
        return (lowered == "ff:ff:ff:ff:ff:ff"
                or lowered.startswith(QEMU_MAC_PREFIXES)
                or bool(first & 0x02))
    if rule == "serial":
        # Medium-severity serial matches are reported for manual review; they do not fail CI.
        return False
    if rule == "secret-assignment":
        # Placeholders, variables and redacted values are not credentials.
        value = re.split(r"[:=]", match, maxsplit=1)[-1].strip()
        return bool(re.match(r"(?i)^(?:\$|<|\{\{|x{4,}|changeme|redacted|placeholder|example)", value))
    return False


def ipv6_findings(text: str, path: str,
                  related_texts: tuple[str, ...] = ()) -> list[dict]:
    findings = []
    lines = text.split("\n")
    doc_addresses: list[str] = []
    for doc_match in re.finditer(r"2001:db8:[0-9A-Fa-f:]+",
                                 text + "\n" + "\n".join(related_texts)):
        try:
            doc_addresses.append(
                str(ipaddress.ip_address(doc_match.group(0))))
        except ValueError:
            continue
    for lineno, line in enumerate(lines, 1):
        prev = lines[lineno - 2] if lineno >= 2 else ""
        # Shell variable concatenation makes the greedy token regex include
        # the variable's trailing hex character in a short address-like run.
        # Mask the expansion in shell files; the remaining ::1 is reserved.
        if path.endswith(".sh"):
            line = re.sub(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", "VAR", line)
            prev = re.sub(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", "VAR", prev)
        wrapped_tail = re.search(r"[0-9A-Fa-f:]+:$", prev.rstrip())
        for match in IPV6_TOKEN.finditer(line):
            token = match.group(0)
            if token.count(":") < 2:
                continue
            # Serial consoles wrap long commands with a leading '<'; a token
            # immediately after it is a fragment of the wrapped address, not a
            # standalone address.
            if path.startswith(("manifests/sr-iv-b/evidence/",
                                "manifests/h7/evidence/")) and \
                    match.start() > 0 and line[match.start() - 1] == "<":
                continue
            try:
                addr = ipaddress.ip_address(token)
            except ValueError:
                continue
            if not isinstance(addr, ipaddress.IPv6Address):
                continue
            if path.startswith("manifests/h4/evidence/") and any(
                    full.endswith(token) for full in doc_addresses):
                # H4 PASS details truncate to the last 200 characters.  Accept
                # only a textual tail of a documentation address that appears
                # in full elsewhere in the same log.
                continue
            if (path.startswith(("test/h8-iii/",
                                 "manifests/h8-iii/evidence/"))
                    and mask(token) in H8III_HISTORICAL_LAB_ADDRESS_DIGESTS):
                # Historical revision of the namespace-only reproducer,
                # adapted from the upstream selftest.  Exact values only, in
                # the two artefacts that contain them.
                continue
            if (path in ("scripts/ci/check-publication.py",
                         "docs/phase-h8-iv/results.md")
                    and mask(token) in H8III_CHECKER_RANGE_DIGESTS):
                # The committed exemption revision names the lab range as an
                # ipaddress network.  Scoped to the checker source itself; the
                # H8-IV narrative records that historical sanitization wording.
                continue
            if path.startswith("manifests/h8-v/evidence/") and \
                    mask(token) in H8V_EVIDENCE_WRAP_DIGESTS:
                # Terminal line-wrap fragments of the documentation
                # destination address 2001:db8:cafe::1, not standalone
                # addresses.
                continue
            if (path.startswith(("test/h8-iii/",
                                 "manifests/h8-iii/evidence/"))
                    or path == "scripts/ci/check-publication.py") and \
                    mask(token) in H8III_LAB_ADDRESS_DIGESTS:
                # Lab destination address in the namespace-only reproducer,
                # adapted from the upstream selftest.  Scoped to these two
                # artefacts; the same token elsewhere is still reported.
                continue
            if any(addr in net for net in ALLOWED_IPV6_NETS):
                continue
            if path.startswith(TEST_IPV6_PREFIXES) and \
                    any(addr in net for net in TEST_IPV6_NETS):
                continue
            mapped = addr.ipv4_mapped
            if mapped and (mapped.is_loopback or bool(ALLOWED_IPV4.match(str(mapped)))):
                continue
            # Terminal evidence can wrap an address across lines. Rejoin the
            # trailing hex/colon run of the previous line and re-check.
            if wrapped_tail and match.start() == 0:
                try:
                    joined = ipaddress.ip_address(wrapped_tail.group(0) + token)
                except ValueError:
                    joined = None
                if joined is not None and any(joined in net for net in ALLOWED_IPV6_NETS):
                    continue
            findings.append({
                "rule": "ipv6",
                "severity": "high",
                "path": path,
                "line": lineno,
                "digest": mask(token),
            })
    return findings


def scan() -> dict:
    objects = reachable_objects()
    blobs: dict[str, bytes] = {}
    texts: dict[str, str] = {}
    for sha, path in objects.items():
        try:
            kind = git("cat-file", "-t", sha).decode().strip()
        except subprocess.CalledProcessError:
            continue
        if kind != "blob":
            continue
        data = git("cat-file", "blob", sha)
        blobs[sha] = data
        texts[sha] = data.decode("utf-8", "replace")
    # H4 PASS details truncate serial text to its last 200 characters, so a
    # derived summary (.json) can carry the tail of a documentation address
    # whose full form appears only in the sibling .log of the same run.
    h4_log_texts: dict[str, str] = {}
    for sha, path in objects.items():
        if path and path.startswith("manifests/h4/evidence/") and \
                path.endswith(".log") and sha in texts:
            h4_log_texts[path] = h4_log_texts.get(path, "") + "\n" + texts[sha]
    findings: list[dict] = []
    for sha, path in objects.items():
        if sha not in texts:
            continue
        text = texts[sha]
        for rule_name, rule, severity in RULES:
            for hit in check_text(rule, text, path or sha):
                if classify(rule_name, hit["match"], hit["path"]):
                    continue
                findings.append({
                    "rule": rule_name,
                    "severity": severity,
                    "path": hit["path"],
                    "line": hit["line"],
                    "digest": mask(hit["match"]),
                })
        related: tuple[str, ...] = ()
        if path and path.startswith("manifests/h4/evidence/") and \
                path.endswith(".json"):
            sibling = path[:-5] + ".log"
            if sibling in h4_log_texts:
                related = (h4_log_texts[sibling],)
        if sha != HISTORICAL_SCANNER_BLOB:
            findings.extend(ipv6_findings(text, path or sha, related))
    for commit, body in commit_texts():
        for rule_name, rule, severity in RULES:
            for hit in check_text(rule, body, f"commit:{commit[:12]}"):
                if classify(rule_name, hit["match"], hit["path"]):
                    continue
                findings.append({
                    "rule": rule_name,
                    "severity": severity,
                    "path": hit["path"],
                    "line": hit["line"],
                    "digest": mask(hit["match"]),
                })
    dedup = {(f["rule"], f["path"], f["line"], f["digest"]): f for f in findings}
    findings = sorted(dedup.values(), key=lambda f: (f["severity"] != "high", f["path"], f["line"]))
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "objects": len(objects),
        "blobs": len(blobs),
        "findings": findings,
        "counts": by_rule,
        "high": sum(1 for f in findings if f["severity"] == "high"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out", help="write full masked findings here")
    args = ap.parse_args()
    result = scan()
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
    print(f"objects={result['objects']} blobs={result['blobs']} "
          f"high={result['high']} total={len(result['findings'])}")
    for rule, count in sorted(result["counts"].items()):
        print(f"  {rule}: {count}")
    if result["findings"]:
        print("masked findings:")
        for f in result["findings"][:80]:
            print(f"  [{f['severity']}] {f['rule']} {f['path']}:{f['line']} {f['digest']}")
        if len(result["findings"]) > 80:
            print(f"  ... {len(result['findings']) - 80} more (use --json-out)")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
