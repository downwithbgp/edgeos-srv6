# H3 physical execution results

Status: **PASS — isolated physical experiment.** The exact H2-qualified module was inserted
once into the production ER-X, H3-A to H3-E passed with actual packet forwarding, the
experiment was torn down and the module was removed normally. Production invariants were
preserved. This is **not** production readiness: the stock-core validator residual remains
unwaived, hardware offload/performance/security were not qualified, and H4 was not started.

## Execution identity

| Item | Value |
|---|---|
| Execution HEAD | `032f4899f96ccf628d3ca32b9dcf65f0c542219f` |
| Branch | `sr-iv-b/h2-readiness` |
| Target | ER-e50, EdgeOS v3.0.1 build 5862409, image `v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT` |
| iproute2 | `ss171113` |
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`; 19,452 bytes; vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Harness | `test/h3/h3-forwarding.sh` SHA-256 `416b2738…` |
| Runner | `scripts/h3/run-physical.sh` SHA-256 `c185b2c9…` |
| Invariant capture | `scripts/h3/capture-invariants.sh` SHA-256 `d518f9b0…` |
| Maintenance window | 2026-12-01 05:40–06:40 America/Indiana/Indianapolis (10:40–11:40 UTC) |
| Observer | Automated Jayne probes every 2 s to the router management address and a public target; owner present |

The SR-IV-B portable recovery package was verified with `sha256sum -c SHA256SUMS`; recovery
was not rehearsed. The exact candidate was verified on the router before insertion.

## Runtime dependency note

The EdgeOS userland does not provide `timeout` and its BusyBox build lacks the applet. The
harness's per-command bounds therefore use the **static Malta BusyBox `timeout` applet**
staged under `/tmp/h3/bin` (SHA-256 `738509f9…`). This is a userspace tool only: no
additional kernel module was loaded, and no module dependency was introduced. The SRv6
module was the only inserted module.

## P0 and P1

- P0 was read-only: exact target/candidate, recovery package, owner window/observer, no
  concurrent qualification activity, resources, names and existing SRv6 state checked.
- `MemAvailable` 123,712 kB; rootfs free 127,452 kB; `/tmp` free 126,412 kB; load 1.65.
- `veth` already loaded; `srv6_core` absent; no seg6/seg6local routes; no `h3*` namespaces or
  interfaces; taint 4097 (persistent H2 taint, recorded separately).
- Two consecutive production captures (25 files each) compared **INVARIANTS PASS**.
- P1: one ordinary `insmod` returned 0; `srv6_core` 11,387 bytes, refcount 0, sysfs taint
  `O`; no routes, sysctl, configuration or invariant change; P1 comparison **PASS**.

## Checkpoints

| Checkpoint | Result | Physical evidence |
|---|---|---|
| H3-A baseline namespace forwarding | **PASS** 9/0 | native IPv6 connectivity, ND and ordinary service forwarding |
| H3-B single-segment End.DT6 | **PASS** 23/0 | outer SRH, inner source/destination, decapsulation and UDP delivery |
| H3-C multi-segment End/End.X/TCP | **PASS** 38/0 | DA/SL transitions, explicit `nh6`, TCP reply |
| H3-D service isolation and recovery | **PASS** 43/0 | empty table 400, table 401/402, withdrawal/reinstall, source-dependent routing |
| H3-E MTU and ICMPv6 errors | **PASS** 19/0 | outer plen 1372, Packet Too Big, destination unreachable |
| Teardown | **PASS** | namespaces/interfaces absent, refs 0, initial-namespace invariants PASS |
| One normal removal | **PASS** | `rmmod` returned 0; `/proc/modules` and `/sys/module/srv6_core` absent |
| Overall harness | **PASS** | `H3_OVERALL_RESULT pass=151 fail=0 skip=0` |

Every checkpoint's production invariant snapshot compared **INVARIANTS PASS** against P0.
The independent observer recorded **zero DOWN intervals**. No `BUG:`, `Oops`, `WARNING:`,
KASAN, refcount, lockdep or use-after-free diagnostic was observed. The persistent kernel
taint is 4097 before and after; the module's own taint was recorded as `O` at insertion.

## Packet evidence

The selected decoded captures are committed under
[`manifests/h3/evidence/physical-packets/`](../../manifests/h3/evidence/physical-packets/) with
a `SHA256SUMS` file and a README. They include:

- `b-mid.cap` — outer SRH, DA `2001:db8:ffff::10`, SL 0, inner source/destination preserved;
- `b-term1.cap` and `b-dst.cap` — decapsulated service packet and actual delivery;
- `c-end-mid0.cap` / `c-end-mid1.cap` — DA advances from `2001:db8:ffff::1` to
  `2001:db8:ffff::10`, SL 1 → 0;
- `c-endx-mid0.cap` / `c-endx-mid1.cap` — same transition through the explicit End.X path;
- `d-401-term1.cap`, `d-empty-mid1.cap`, `d-empty-term1.cap` — service-table delivery/no
  fallback;
- `e-overhead-mid.cap`, `e-ptb-src.cap`, `e-unreach-src.cap` — plen 1372, Packet Too Big
  and destination-unreachable evidence.

## Production preservation and cleanup

- BGP stayed at 2 neighbors / 1 established; both VXLAN interfaces remained present.
- Configuration hash `92aaf640…` unchanged; no production route, RPDB, firewall, BGP or
  VXLAN change; no SRv6 enablement in the initial namespace.
- No experimental namespaces, interfaces, SIDs or SRv6 routes remained; `/tmp/h3` staging
  was removed; no `/lib/modules`, `/etc/modules` or `/etc/modprobe.d` persistence.
- Private production captures, observer/dmesg logs and harness logs are preserved under
  `/home/vadim/edgeos-srv6-private/h3/` on Jayne and are not committed.

Evidence: [`physical.json`](../../manifests/h3/physical.json) (SHA-256
`3b7d5f220cc751b11a7986b9ba1f88e0225fc5d1bde7742912e7457f9a6eef21`),
[`physical-h3.log`](../../manifests/h3/evidence/physical-h3.log) (SHA-256
`784ddc952ec66af24cdf12d50414f26ddf7b1721ab4c13b4c6303217fae3df9d`),
[`physical-observer.log`](../../manifests/h3/evidence/physical-observer.log) (SHA-256
`5ab5d62869ec1e7b81f8990008d4ec15493465ce21d5b81b60707ff3df4ab46d`),
[`physical-environment.txt`](../../manifests/h3/evidence/physical-environment.txt) (SHA-256
`5d7fa88c2b0b100a09858c1b75e6a1d8f42b71e91ebe71531dd1e21229de680f`) and
[`physical-packets/SHA256SUMS`](../../manifests/h3/evidence/physical-packets/SHA256SUMS)
(SHA-256 `a56e5db7a9192478992650a1bfcb29ffd08bb730141185468c9f21a736d821e7`).

## Decision

**H3 PASS for the isolated, temporary experiment.** Actual physical forwarding, the
discriminating isolation tests, normal removal and preservation of production invariants
were all demonstrated. The decision gate is reached and the work stops there.

Not established: production readiness, hardware acceleration/offload, performance,
general SRv6 standards compliance, FRR activation, production firewall enforcement,
recovery rehearsal or a security waiver. The stock-core validator residual remains
unwaived. H4, external interoperability, performance testing and production deployment were
not started.
