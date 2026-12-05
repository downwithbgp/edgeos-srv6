# Reference vs physical boundary observations

Status: **ANALYSIS ONLY — NO SECURITY PASS. STOCK-CORE RESIDUAL UNWAIVED.**

## 1. Method

The physical H4 G checkpoint ran the committed `sr6inject` from `h4j0` over the
namespace-confined macvlan, with the ER-X VXLAN destination MAC, the macvlan source and
the documentation SIDs. The R2 reference ran the same injector from the disposable
`h4lab` bridge with the broadcast destination MAC and the stand-in overlay source. Both
used the same `H4_BOUNDARY` allow rule for the authorized SID and the same `H4_INNER`
post-decap policy. The `srv6sniff` captures and the boundary counters are compared below.
Exact frames, MACs and private underlay addresses are preserved in the private physical
evidence on Jayne; this document records the field-level and disposition evidence.

## 2. Disposition matrix

| Case | Physical | R2 reference | Boundary rule / counter | Callback and service delivery | Classification |
|---|---|---|---|---|---|
| Raw SRH-bearing, authorized SID | **OBSERVED** delivered | **UNSUPPORTED** — boundary accepted, End.DT6 did not decap | `h4-allow-<SID>`; allow counter incremented in both | Physical End.DT6 callback decapsulated and the service receiver got the UDP marker; reference no delivery | Injector/harness path plus physical-kernel implementation difference; **not** a security PASS |
| Raw SRH-less, authorized SID | **OBSERVED** delivered | **UNSUPPORTED** — no decap | same allow rule/counter | Physical delivered; reference no delivery | Same; **not** a security PASS |
| Destination Options extension header | **OBSERVED** delivered | **NATIVE_REJECTION** — dropped after the boundary allow | allow counter incremented in both | Physical delivered; reference native rejection | Extension-header implementation/harness difference; **not** a security PASS |
| Hop-by-Hop extension header | **NOT_QUALIFIED** — dropped before the boundary allow | **NOT_QUALIFIED** — same | no allow-counter increment in either | No delivery in either | Not qualified; recorded limitation |

The two positive kernel-generated controls (H4-B/H4-C and the H4-G inner control) remain
the primary SRv6 evidence. The raw-injection and extension-header cases are
observations; they are not promoted to security PASS.

## 3. Exact packet fields

- Physical injector: `sr6inject -i h4j0u -D <ER-X VXLAN MAC> -d <ER-X SID1> -s
  <macvlan address> -r <ER-X SID1> -l 0 -t 2001:db8:4000::21 -u
  2001:db8:4000::11 -p <port> -M <marker>`; the SRH-bearing case adds the SRH segment,
  the SRH-less case omits it, the extension-header cases add `-x do` or `-x hbh`.
- Reference injector: `sr6inject -i br-h4 -D ff:ff:ff:ff:ff:ff -d <ER-X SID1> -s
  <stand-in overlay> ...` with the same SIDs/inner flow and the same extension toggles.
- The capture shows the outer destination SID, the SRH presence/absence, the segment
  list and the inner UDP marker; the boundary counters show the allow/inner/drop
  dispositions.
- The physical and reference differences in the Ethernet destination/interface and in
  the kernel build are the discriminating variables. The private evidence records the
  actual MACs and addresses.

## 4. Classification

- The physical deliveries are **expected implementation/injector-path differences** for
  this bounded lab, not evidence of a production security property. The reference
  `UNSUPPORTED`/`NATIVE_REJECTION` and the physical `OBSERVED` results are preserved as
  distinct classifications.
- The Hop-by-Hop case is `NOT_QUALIFIED` in both environments and is not a security
  result.
- The stock-core SRH validator residual remains **unwaived**. No observation is promoted
  without a discriminating test. A future owner-authorized run could add a same-injector
  cross-environment test; R3 does not perform a physical retry.
- The boundary allow rule and the source containment behaved as installed; the physical
  raw deliveries do not alter the boundary policy or the security classification.

## 5. Evidence

- R2 reference: [`../../manifests/h4/evidence/r2-qualify-full-1.log`](../../manifests/h4/evidence/r2-qualify-full-1.log)
  and the second R2 run.
- Physical: the private `g-outer.cap`, `g-srh.out`, `g-nosrh.out`, `g-do.out`,
  `g-hbh.out` and the R3 full-run logs on Jayne.
- The R3 publication-safe regression summary is
  [`../../manifests/h4-r3/regression.json`](../../manifests/h4-r3/regression.json).

## 6. Accounting for the 38 classified observations

Each final rehearsal records `148 PASS / 0 FAIL / 38 classified` (identical in both
runs). The machine-readable accounting is
[`../../manifests/h4-r3/classification.json`](../../manifests/h4-r3/classification.json).

| Category | Classifications | Count | Why |
|---|---|---|---|
| Resource/operational | `NOT_APPLICABLE` ×34 | 34 | The Malta initramfs does not expose the ER-X `rootfs`/`/tmp` floors: 2 at starting, 2 pre-mutation, 28 at runtime pre/post A–G, 2 post-teardown. The physical controller evaluates the storage floors on the target. |
| Resource warnings | none | 0 | No runtime warning threshold was crossed in either run; warnings would be recorded `WARN` and never abort. |
| Packet-behaviour limitations | 2 `UNSUPPORTED`, 1 `NATIVE_REJECTION`, 1 `NOT_QUALIFIED` | 4 | The two raw-injection cases, the Destination Options case and the Hop-by-Hop case in H4-G. |
| **Total** | | **38** | |

### Reconciliation with the physical report

The physical H4-G record has four classified observations: two raw-injection deliveries
(`OBSERVED`), one Destination Options delivery (`OBSERVED`) and one Hop-by-Hop
`NOT_QUALIFIED` case. The reference records the same four cases as 2 `UNSUPPORTED`
(no decap), 1 `NATIVE_REJECTION` (dropped after the boundary allow) and 1
`NOT_QUALIFIED` (dropped before the boundary allow).

| Case | Physical (recorded) | Reference (recorded) | Preserved outcome |
|---|---|---|---|
| Raw SRH-bearing, authorized SID | `OBSERVED` delivered | `UNSUPPORTED` | Distinct environment-specific results; not reconciled into a shared PASS |
| Raw SRH-less, authorized SID | `OBSERVED` delivered | `UNSUPPORTED` | Same |
| Destination Options | `OBSERVED` delivered | `NATIVE_REJECTION` | Same |
| Hop-by-Hop | `NOT_QUALIFIED` | `NOT_QUALIFIED` | Both not qualified; no delivery, no allow-counter increment |

The discriminating variables are the injector path (physical macvlan with the ER-X
destination MAC vs the reference bridge with the broadcast MAC) and the kernel build.
The physical deliveries show the physical kernel's End.DT6 decapsulating frames the
reference kernel does not; they do not establish a production security property, are
not promoted to a security PASS, and the stock-core validator residual remains
unwaived. No discriminating cross-environment test exists yet, and R3 performs no
physical retry to obtain one.
