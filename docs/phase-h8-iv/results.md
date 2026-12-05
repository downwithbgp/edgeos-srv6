# H8-IV results — SRv6 LWT PMTUD correction

Date: 2026-12-05. Status: executed off-device; upstream submission-review gate
reached; nothing submitted.

## 1. H8-III verification closure

`/tmp/h8iii/mc6.out` completed with `MAKE_RC=0`. Its mtime
(2026-12-04T22:41:36Z) is after the final H8-III commit `fa32240`
(22:34:02Z); the full-log SHA-256 is
`bb13561ba373759842ae70e182fd9c5b82c21867f7979e95f991017cde7238ae`.
The sanitized summary is `manifests/h8-iv/evidence/h8iii-mc6-summary.log`.

The history-wide publication exemptions introduced in `0079ea7` and
`fa32240` were reviewed and narrowed. The broad `fc00::/7` network and the
blanket H8-III path prefixes are replaced by exact digest-scoped historical
tokens, accepted only in the two H8-III artefacts that contain them, plus a
checker-source-only `fc00::` prefix exemption. The publication audit is
`high=0`, exit 0. No history was rewritten and no genuine finding is
suppressed.

## 2. Evidence immutability

`scripts/h8/pmtud_lab.py` no longer writes to
`manifests/h8-ii/evidence/`. A default run creates a unique directory under
the system temporary directory; `--out DIR` selects an explicit directory and
`--run-id ID` names a unique run. `--dry-run` exercises the evidence writer
without Docker. A run that resolves inside the committed historical evidence
directory is refused. `test/h8-iv/test_pmtud_evidence.py` runs 4 tests and
proves the committed PMTUD logs remain byte-identical during new executions.
It is part of `make check`.

## 3. Independent Linux baseline

| Item | Value |
|---|---|
| Tree | net-next 7.4.0-rc5 |
| Commit | `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` |
| Local path | `/home/vadim/linux-devel/net-next` |
| Build | out of tree, `/home/vadim/linux-devel/build-net-next` |
| Config SHA-256 | `b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581` |
| Toolchain | gcc 13.3.0, ld 2.42, QEMU 8.2.2, iproute2 6.1.0 |

The kernel tree is separate from the EdgeOS repository and the frozen vendor
module. The upstream survey found no merged or pending correction for this
path; the H8-III dst_cache rejection is preserved.

## 4. Baseline reproduction

The namespace-only QEMU/KVM topology reproduces both conditions on net-next
7.4.0-rc5 (see `evidence/baseline-defect.log`):

- Condition A: 1200-byte control delivers; 1400-byte payload (1448 original,
  1512 encapsulated) is not delivered. The headend shows
  `Ip6FragFails=1`, `Icmp6OutPktTooBigs=1`, `Icmp6InPktTooBigs=0`; the sender
  receives no PTB.
- Condition B: 1200-byte control delivers; 1300-byte payload (1348 original,
  1412 encapsulated) is not delivered. The transit shows `Ip6FragFails=1`,
  `Icmp6OutPktTooBigs=1`; the headend shows `Icmp6InPktTooBigs=1`; the sender
  receives no PTB.

These counters match the H8-III traced mechanism.

## 5. Condition A — corrected

Commit `42c40bb4b276bf37a2c28fd4a02255d8b4e0a865` ("seg6: report the
effective inner MTU on LWT encapsulation failure"), patch
`0001-seg6-report-the-effective-inner-MTU-on-LWT-encapsula.patch`.

The shared `seg6_lwt_mtu_error()` helper is wired into both the LWT input and
output paths. It uses the exact encapsulation length (not a hardcoded 64),
reports `max(outer MTU - overhead, 1280)` against the original packet, and
allows the tunnel packet to be fragmented for an original packet at or below
1280 bytes (RFC 2473 section 7.1(b)).

Verified with the disposable VM (see `evidence/fixed-conda.log`): the 1400-byte
payload yields `Packet too big: mtu=1436`; `Ip6FragFails=0`,
`Icmp6OutPktTooBigs=1`; a subsequent 1388-byte payload delivers.
`checkpatch.pl --no-tree --strict`: 0 errors, 0 warnings.

## 6. Condition B — corrected

Commit `594c28b17a7295663446acff97a7fcf3a844f4fe` ("seg6: relay ICMPv6 Packet
Too Big for LWT encapsulation"), patch
`0002-seg6-relay-ICMPv6-Packet-Too-Big-for-LWT-encapsulati.patch`.

`icmpv6_notify()` invokes `seg6_lwt_err()` for a quoted IPv6-in-IPv6 packet.
The handler validates the outer and inner headers, the SRH when present, the
outer source in the L3 domain of the receiving interface, and the inner route
against an SRv6 LWT state whose first SID matches the quoted outer
destination. It searches the IPv6 FIB tables to recover the original routing
instance (table/VRF), updates the outer PMTU, and relays a PTB with the
effective inner MTU. Malformed or unmatched quotations are not relayed;
`-ENOENT` leaves the generic `ip6ip6_err()` path intact.

Verified in the main table and with the headend in VRF 10 / table 100 (see
`evidence/fixed-condb.log`): the sender receives `mtu=1336`; the rtr shows
`Ip6FragFails=0`, `Icmp6InPktTooBigs=1`, `Icmp6OutPktTooBigs=1`; the transit
shows the expected outer failure; a subsequent 1288-byte payload delivers.
`checkpatch.pl --no-tree --strict`: 0 errors, 0 warnings, 0 checks.

## 7. Upstream selftest

Commit `7c9f69f21ca9ad4c874442720cbe95ff784b9403` ("selftests: net: add SRv6
LWT PMTU regression tests"), patch
`0003-selftests-net-add-SRv6-LWT-PMTU-regression-tests.patch`. The test is
`tools/testing/selftests/net/srv6_lwt_pmtu.sh` and is listed in the net
selftests Makefile. It covers Condition A, Condition B and the downstream
PTB with the headend in VRF 10, with positive controls, exact MTU assertions
(1436/1336), subsequent fitting delivery and deterministic cleanup. It passes
on the corrected kernel (`SRV6_LWT_PMTU_RESULT fail=0`, see
`evidence/selftest.log`). The same topology in defect mode fails on the
baseline (`evidence/baseline-defect.log`). `checkpatch`: 0 errors, one
expected new-file MAINTAINERS warning.

## 8. Patch series and submission gate

The candidate series is in `/home/vadim/linux-devel/patches-v2/` and is
summarized in `manifests/h8-iv/patch-series.md`. Both seg6 commits carry
`Fixes: 6c8702c60b88 ("ipv6: sr: add support for SRH encapsulation and
injection with lwtunnels")`. Stable backport is assessed as a candidate after
upstream acceptance; no `Cc: stable` was added. No patch was submitted and no
maintainer or list was contacted.

## 9. Remaining risks and deferred validation

- GSO skbs and IPv4 original packets are not covered by the two corrections.
- Reduced/no-SRH encapsulation, variable SID-list lengths, the locally
  originated LWT output path, and negative/spoofed PTB inputs are not yet
  separately exercised by the selftest.
- Broad existing IPv6/SRv6/tunnel/VRF/PMTU selftest suites and debug-kernel
  instrumentation (KASAN/lockdep) have not been run; they remain at the
  submission gate.
- The patched contemporary kernel has not been re-run in the disposable
  two-site H8 environment. The 1436-byte deployment mitigation remains
  documented until that qualification completes.
- The all-table lookup runs only on ICMPv6 errors; its cost is bounded by the
  number of IPv6 tables.

## 10. Boundaries

No production Kubernetes change, no IPv4 fallback, no kernel deployment on
production systems, no ER-X mutation, no release/tag/merge, no security
waiver and no upstream submission. D2 `RECOVERY_REQUIRED` remains binding.
Historical PMTUD FAIL, the H8-II baseline and all published evidence are
preserved.
