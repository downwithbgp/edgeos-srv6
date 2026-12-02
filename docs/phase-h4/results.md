# H4 results and gate status

Status: **PHYSICAL EXECUTED — H4 DECISION FAIL.** The H4-A mandatory bidirectional
underlay ICMPv6 assertion was not satisfied because the EdgeOS `ping6` rejected the
harness `-W` option; H4-B through H4-G passed with bidirectional SRv6 traffic on the
physical MT7621 hardware; teardown and production invariants passed. `MemAvailable` also
fell below the H3 96 MB starting floor. No H5, merge, tag, release, persistent installation
or production deployment.

## 1. Evidence preservation

H2/H3 evidence is preserved and verified: the H3 manifest checker passes, the 20 physical
packet hashes match `SHA256SUMS`, the five checkpoints sum to 132 plus 19
teardown/invariant checks = 151 with 0 fail/0 skip, the taint is `0x1001` (`P|O`,
pre-existing H2 taint with the module's own `O` sysfs taint), and execution HEAD
`032f4899…` → evidence HEAD `e4dc4b8…` is recorded in `manifests/h3/physical.json`. H3 was
not repeated.

## 2. Discovery, design and off-device rehearsal

Read-only discovery selected the existing isolated lab VXLAN as the least invasive
transport that exercises genuine external ER-X ingress/egress. The two-endpoint,
two-service-network topology, overlapping service prefixes, main-table decoy, dedicated SID
locators, boundary rules and authorization runbook are in
[`topology.md`](topology.md), [`security-boundary.md`](security-boundary.md) and
[`runbook.md`](runbook.md). The H4-R1 transport reassessment is in
[`transport-reassessment.md`](transport-reassessment.md).

The off-device rehearsal established a PASS package: two clean R2 macvlan/VXLAN full runs
at **131 pass / 0 fail / 4 classified observations** each, plus 12 repeated H4-F
checkpoints at 184/0 (180 H4-F records plus 4 teardown records). The earlier 98/0/4 runs
and the classified 90/2/4 negative-receiver flake remain preserved as history. The exact
vendor artifact was rejected by the Malta loader with `relocation overflow`; the
H3-qualified Malta reference module carried the off-device evidence and was never forced.
The physical run used the exact candidate. Details:
[`rehearsal.md`](rehearsal.md) and [`root-cause.md`](root-cause.md).

## 3. Physical execution

### 3.1 Execution identity

| Item | Value |
|---|---|
| Execution HEAD | `d95587805bb66e4237f650fd93df0473aae15bbd` (branch `sr-iv-b/h2-readiness`) |
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes, unchanged, vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Harness | `test/h4/h4-legacy.sh` SHA-256 `f46d16cc46e2114ae5e9df3ae19298d9337aeb62d2232b7c0e132d902fa430b1` |
| Transport | existing isolated lab VXLAN (VNI 900) used unmodified; namespace-confined `macvlan private` `h4j0u`; no VXLAN configuration change |
| Authorization | owner confirmed physical presence, local power access, independent wired recovery access, maintenance window and independent production observer; the committed authorization package and `manifests/h4/mutations.json` were authoritative |
| Module | one ordinary `insmod` (rc 0), one normal `rmmod` (rc 0), never forced; refcount 0 at removal; persistent taint `4097` before and after |

The SR-IV-B portable recovery package was verified with `sha256sum -c SHA256SUMS` before
the run; recovery was not rehearsed. The exact candidate and the staged harness hashes
matched on the ER-X before the single insertion.

### 3.2 Checkpoint results

| Checkpoint | Result | Physical evidence |
|---|---|---|
| H4-A | **FAIL** — 16 pass / 1 fail | The ER-X→Jayne underlay ICMPv6 check invoked `ping6 -c 3 -W 3`; the EdgeOS `ping6` rejected `-W` as `Invalid command`, so no packets were sent. The reverse ICMPv6 direction and the other 16 H4-A checks passed. |
| H4-B | **PASS** 7/0 | ER-X→Jayne UDP/TCP delivery, outer SRH to the Jayne End.DT6, inner UDP capture, allow-counter increment |
| H4-C | **PASS** 7/0 | Jayne→ER-X UDP/TCP delivery, outer SRH to the ER-X End.DT6, inner UDP capture, allow-counter increment |
| H4-D | **PASS** 5/0 | multi-segment End.X/End.DT6, DA/SL transitions and delivery |
| H4-E | **PASS** 27/0 | selected SID/table, overlapping-prefix service isolation, main-table decoy, empty-table blackhole, reverse direction |
| H4-F | **PASS** 15/0 | withdrawal/recovery, ICMPv6 Packet Too Big, PMTUD-sized delivery, ICMPv6 unreachable |
| H4-G | **PASS** 30/0 + 4 observations | kernel-generated inner control, post-decap inner counter, untrusted/spoofed/locator/documentation negatives, sender fragments, inner policy; four classified observations |
| Teardown | **PASS** 25/25 | exact routes/SIDs removed, SIDs not invocable, forwarding state removed, settings restored under the boundary, macvlan removed, parent promiscuity 0, saved boundary set verified and removed, no exposure, production invariants unchanged, namespaces removed |
| **Total** | **132 pass / 1 fail / 4 observations** | one normal insertion/removal; no automatic retry |

The four H4-G observations are the same classes as the rehearsal: two raw-injection
deliveries (`OBSERVED`), one Destination Options delivery (`OBSERVED`) and one Hop-by-Hop
`NOT_QUALIFIED` case. None is counted as a security PASS.

### 3.3 Packet and firewall evidence

The physical harness recorded the outer SRH and decapsulated inner packets for both
directions: H4-B captured the outer SRH to the Jayne End.DT6 and the inner UDP/TCP at the
Jayne service; H4-C captured the outer SRH to the ER-X End.DT6 and the inner UDP/TCP at the
ER-X service. H4-D captured the DA/SL transition through the ER-X End.X to the terminal
End.DT6. H4-E verified table 100/101 and 200/201 selection, the main-table decoy, the
empty-table blackhole without decoy fallback, and the reverse service separation. H4-F
captured the Packet Too Big and destination-unreachable ICMPv6 messages at the service
sender. H4-G verified the boundary counters for the trusted, untrusted, spoofed-source,
unauthorized-locator, documentation-prefix, fragmented and inner-policy cases. The raw
captures contain the private underlay addressing and are preserved on Jayne under
`/home/vadim/edgeos-srv6-private/h4/`; they are not committed.

### 3.4 Resources, diagnostics and production connectivity

- `MemAvailable` minimum **74,072 kB** (final 82,248 kB), below the H3 **96 MB** starting
  floor; rootfs free minimum 127,220 kB; `/tmp` free minimum 94,636 kB; load maximum 2.97.
  The floor breach is recorded; no OOM, allocation failure or kernel diagnostic occurred.
  The physical adapter recorded the resource samples but did not gate the checkpoint
  sequence on the floor.
- The independent observer recorded **161/161** samples with the router and internet
  reachable (0 DOWN intervals).
- No `BUG`, `Oops`, `WARNING`, KASAN, refcount, lockdep or use-after-free diagnostic was
  observed; the persistent taint remained `4097`.
- The ER-X pre/post invariant captures compare **INVARIANTS PASS**; the Jayne
  initial-namespace invariants and the 25 teardown checks passed; `vxlan900c` promiscuity
  returned to 0; no `h4*` namespaces, links, routes or chains remained; the `/tmp/h4`
  staging was removed.

## 4. Gate status

| Gate | Status |
|---|---|
| H4_SPEC | PASS |
| H4_DISCOVERY | PASS |
| H4_TRANSPORT | **PASS** — owner single-peer confirmation; existing VXLAN unmodified; macvlan attach used |
| H4_HARNESS | PASS |
| H4_REHEARSAL | PASS — two R2 runs + 12×H4-F |
| H4_SECURITY | **PASS** — bounded experiment; four observations classified; stock-core residual unwaived |
| H4_RUNBOOK | **PASS** — executed; one insmod/rmmod; teardown PASS |
| H4_OWNER_GATE | **PASS** — owner authorized the bounded run; all physical prerequisites confirmed |
| H4_PHYSICAL | **FAIL** — 132/1/4; H4-A mandatory invocation unsatisfied; memory starting floor breached |
| H4_DECISION | **FAIL** — decision gate reached; no H5, merge, tag, release or production deployment |

## 5. Decision and limitations

**H4 is not PASS.** The H4-A mandatory bidirectional underlay ICMPv6 assertion is
unsatisfied because the EdgeOS `ping6` rejected the harness `-W` option, and
`MemAvailable` fell below the 96 MB starting floor. The H4-B through H4-G results
demonstrate bidirectional SRv6 interoperability on the physical MT7621 hardware, but the
H4 PASS criteria require every mandatory assertion. No automatic retry was attempted.

- The exact execution HEAD is `d95587805bb66e4237f650fd93df0473aae15bbd`; the evidence HEAD
  is the commit that adds this record (draft PR #1).
- The stock-core SRH validator residual remains **unwaived**; no security waiver is
  granted.
- The lab VXLAN is a single-peer trusted segment and is not authenticated.
- The macvlan attach raised the parent promiscuity to 1 while present and it returned to 0;
  no initial-namespace forwarding, `accept_ra`, default-route or `H4_HOSTFWD` change was
  made.
- Recovery was not rehearsed. The four H4-G observations are not security PASS results.
- The memory start-floor breach is a process finding: the adapter did not gate the
  checkpoint sequence on the floor even though the monitor recorded the samples.
- Not production readiness; no H5, merge, tag, release, persistent installation or
  production deployment.

## 6. Next steps

No automatic retry. A corrected H4-A invocation — a `ping6` form supported by the EdgeOS
userland — would require a new owner-authorized maintenance window; this record does not
authorize one. Do not proceed to H5.
