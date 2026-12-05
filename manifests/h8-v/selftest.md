# H8-V selftest records

## Submission candidate: standalone Condition A test

### Test artefact

- `tools/testing/selftests/net/srv6_lwt_pmtu.sh` (commit `4935c1921`)
- Sources `lib.sh` for the standard namespace helpers.
- Test rootfs: Debian trixie disposable initramfs, iproute2-next 7.3.0.
- Environment: QEMU/KVM, 3 GiB, 2 vCPUs, `console=ttyS0`, no external
  network.
- Only the kernel image changes between runs; the same file and rootfs are
  used.

### Results

| Run | Kernel | PASS | FAIL | Exit |
|---|---|---|---|---|
| A. unmodified baseline | `02c5f0a67` (net-next 7.4.0-rc5) | 23 | 17 | 1 |
| B. Condition A only | `637d69b1e` | 40 | 0 | 0 |

Logs: `evidence/selftest-baseline-standalone.log`,
`evidence/selftest-a-only-standalone.log`.

The unmodified baseline fails every Condition A case: no PTB reaches the
sender for any full or reduced encapsulation variant, the fragmented
outer packet is not produced, and the minimum-MTU PTB is absent.  The
A-only kernel passes all 40 assertions, including the separate inner/outer
VRF cases.

### Coverage

- full encapsulation with one and three segments;
- reduced encapsulation with three segments and no-SRH single segment;
- VRF headend with both interfaces in one VRF, with separate inner/outer
  VRFs, and with the outer route in the main table;
- local output rejection with the inner MTU and local fitting delivery;
- IPv6 minimum-MTU fragmentation and the PTB above 1280;
- exact advertised MTU parsed from the captured ICMPv6 PTB;
- control and fitting delivery alongside the oversized drop.

The test synchronizes captures on tcpdump's startup line, waits for the
PTB to be written before stopping the capture, checks every setup command
through a `set -e`/`ERR` subshell, and uses `mktemp -d` for private
temporary state.

## Experimental combined Condition A/B test

The combined test (`tools/testing/selftests/net/srv6_lwt_pmtu.sh` plus
`srv6_lwt_pmtu_ptb.c` at commit `5e624fa5e`) is retained for the
experimental Condition B series.  It is **not** the submission test and
Condition B is not submitted.

| Run | Kernel | PASS | FAIL | SKIP | Exit |
|---|---|---|---|---|---|
| A. unmodified baseline | `02c5f0a6722b80ed50f0fb81a762d48654ac5d31` (net-next 7.4.0-rc5) | 44 | 24 | 1 | 1 |
| B. Condition A only | `e28bc681aad211544bffd7af779d189b3707b4b1` | 57 | 11 | 1 | 1 |
| C. complete experimental candidate | `5e624fa5e` (code `a4b9f11e3`) | 68 | 0 | 1 | 0 |

Logs: `evidence/selftest-baseline.log`, `evidence/selftest-aonly.log`,
`evidence/selftest-full.log`.

### A. Unmodified baseline

Both conditions fail as expected:

- Condition A: the oversized packet is dropped at the headend; the
  original sender receives no PTB (`FAIL: A full1 no PTB at the sender`).
- Condition B: the transit reports the outer packet to the headend, but
  the headend has no LWT error handler; the sender receives no PTB
  (`FAIL: B full1 no PTB at the sender`).
- The malformed/negative crafted PTBs are also not relayed (they would not
  be relayed on any kernel without the handler); the `valid` crafted PTB
  is not relayed and is recorded as FAIL, as expected.
- Fragmentation: the headend fragments the outer packet, but the
  destination does not decapsulate the fragmented SRv6 packet.  The test
  reports this as SKIP, not PASS; the baseline is preserved.

### B. Condition A only

Condition A passes for all variants:

- full encapsulation, one and three segments;
- reduced encapsulation, three segments and no-SRH single segment;
- VRF headend;
- local output rejection with the inner MTU and local fitting delivery;
- minimum-MTU PTB for an inner packet above 1280.

Condition B still fails (`FAIL: B full1 no PTB at the sender`,
`FAIL: B distinct src1 got no PTB`, `FAIL: negative valid PTB was not
relayed`, etc.).  Condition A does not hide Condition B.

### C. Complete experimental candidate

`SRV6_LWT_PMTU_RESULT fail=0` with 68 PASS, 0 FAIL, 1 SKIP.  The only SKIP
is the known fragmented-outer-packet decapsulation limitation described
above.  The complete run includes:

- Condition A exact MTUs: 1436 (1 segment), 1404 (3 segments), 1420
  (reduced 3 segments), 1460 (reduced no-SRH single segment), 1280
  (minimum MTU).
- Condition B exact MTUs: 1336 (main and VRF), 1320 (two-VRF, two
  segments).
- Two-VRF association: the same outer source and first SID, different
  segment lists, and a fresh topology per source.  The PTB is relayed to
  the matching VRF only.
- Ambiguity: identical policies in both VRFs; the error is not delivered
  into either VRF.
- Crafted negatives: short quote, truncated SRH, invalid SRH, wrong outer
  source, wrong outer destination, wrong SRH, MTU 1000 and 20 repeated
  valid PTBs.  Rejected errors preserve the route MTU; repeated errors
  are bounded one-for-one.
- Local output: oversized local packet is rejected with 1436; fitting
  local packet delivers.
- IPv4-in-IPv6 original packets, GSO/nonlinear skbs, HMAC TLVs and
  fragmented outer decapsulation are not covered by this test and are not
  reported as PASS.

The supplementary review identified open Condition B issues that this
combined test does not resolve: first-match/ambiguous routing-context
association, the encapsulation-length check after candidate selection,
generic IPv6-in-IPv6 interception (including conventional `ip6tnl` and
no-SRH reduced encapsulation), multiple overlapping VRFs/insertion-order
coverage, and the older test hygiene.  Those issues are recorded in
`experimental-condition-b.md`; Condition B is not part of the submission.

## Historical runs

- Linux v6.1 source built from the v6.1 snapshot, executed with the H8-IV
  topology: both conditions fail (`evidence/historical-v6.1.log`),
  matching the source-history conclusion.
- Linux v4.10 source contains the same unprotected input/output paths
  introduced by `6c8702c60b88`.  The v4.10 image built with the current
  toolchain stopped after decompression before the console came up; the
  attempt is recorded in `evidence/historical-v4.10-boot.log`.  No
  execution result is claimed for v4.10.
