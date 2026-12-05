# 0.2.0 experimental supported-capability matrix

Status: **EXPERIMENTAL — EVIDENCE-SCOPED.** This matrix separates the
independently usable native static product from the optional FRR
integration. A capability marked PASS is qualified only in the stated
scope and on the stated evidence; it is not a production claim.

## 1. Target identity

| Item | Value |
|---|---|
| Hardware | Ubiquiti EdgeRouter X (ER-e50), MediaTek MT7621 |
| Firmware | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT`, MIPS32r2, name-based module ABI |
| Module | `srv6_core.ko`, 19,452 bytes, SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` |
| Vermagic | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Native package candidate | `edgeos-srv6-kmod` 0.2.0 (`mipsel`) + `edgeos-srv6` 0.2.0 (`all`) |
| Shared FRR runtime (optional) | `edgeos-frr-runtime` `10.7.1+edgeos3.0.1.e50-1`, FRR 10.7.1 |

No other hardware, firmware, kernel, module build or FRR distribution is
claimed.

## 2. Native static product

| Capability | Verdict | Evidence / scope |
|---|---|---|
| Native `service srv6` configuration and commit lifecycle | **PASS** | H6-P2/H6-P3; native apply, idempotent commit, disable/re-enable/delete |
| `End` behavior | **PASS** | H6-P2 physical; H4/H6 Malta reference |
| `End.X` (`nh6`) behavior | **PASS** | H6-P2 physical; exact SID/route ownership |
| Classic `End.DT6` with explicit table and device | **PASS** | H6-P2/H6-P3 physical; table 100/101 isolation |
| Static encapsulation route + segment list | **PASS** | H6-P2/P3; one- and two-segment lists |
| Multi-segment forwarding and bidirectional TCP | **PASS** | H6-P3 physical |
| Decoy/non-authorized service non-delivery | **PASS** | H6-P3 physical |
| Service-table isolation | **PASS** | H6-P3 physical |
| Aggregate rate limiter | **PASS** | H6-P3 physical; 60 offered, 44 allowed, 16 dropped |
| Operational `show srv6` / `vyatta-srv6` status | **PASS** | H6-P2/P3; seven read-only commands |
| Transactional apply/rollback and residue detection | **PASS** | H6-P2/H6-P3 off-device and physical |
| Exact module artifact verification | **PASS** | Package preinst/postinst and reconciler |
| Boundary/trust/limiter exposure control | **PASS for the restricted model** | H6-P3; SRH-presence negation not expressible |
| Reboot persistence / automatic load | **NOT_TESTED** | No startup save, no systemd unit, no autoload |
| Stock-core security residual | **UNWAIVED** | No production security claim |

## 3. Optional FRR integration

| Capability | Verdict | Evidence / scope |
|---|---|---|
| FRR 10.7.1 management/static SID compatibility | **PASS** | H7-A: mgmtd/zebra/staticd/vtysh, classic table-based End.DT6, forwarding, withdrawal |
| Native/FRR ownership boundary | **PASS physical, old baseline** | 26/26 boundary; proto-99/proto-196 separation; foreign deletion refused |
| Dynamic locator reachability (BGP-learned) | **PASS physical, old baseline** | H7-C: learn, deliver, withdraw, restore, bgpd restart |
| FRR-managed classic endpoint behaviors | **PASS** | End, End.X, classic End.DT6; no End.DT46/VRF |
| Shared H7/EVPN runtime, separate pathspaces | **PASS off-device** | Coexistence 11/11; ownership/lifecycle 26/26; one runtime, `h7` + `evpn0`; RSS 76,372 kB combined |
| Physical simultaneous H7+EVPN activation | **NOT_TESTED** | Resource/ownership gate remains |
| Dynamic global-table service — SID allocation | **PASS physical** | Dynamic `End.DT6 table 254` SID allocated and installed |
| Dynamic global-table service — advertisement | **PASS physical** | Peer received `Remote SID`; capture limitation recorded |
| Dynamic global-table service — containment | **PASS physical** | Import filter, inner containment, limiter, withdrawal refusal |
| Dynamic global-table service — TCP/UDP forwarding | **FAIL physical** | UDP/TCP `rx=0`; peer encapsulation not installed |
| Dynamic global-table service — restart recovery | **FAIL physical** | Session and SID return; peer encapsulation/delivery do not |
| Modern RFC 9252 VPNv6 | **PASS off-device only** | 43/43 two-PE reference; physical per-VRF SID blocked |
| Per-VRF/VPNv6 service termination on ER-X | **BLOCKED** | Kernel has no `NET_VRF`/End.DT46/VRF-table action |
| Legacy transport | **PASS off-device only** | 49/49 Malta 4.14.54; physical targeted execution NOT_TESTED |
| Performance / throughput | **NO CLAIM** | H5 PARTIAL, low-rate safety-limited |

## 4. Behavior and security notes

- The out-of-tree module is not gated by `seg6_enabled`: the physical
  receive matrix delivered classic `End.DT6` with both knobs at 0. The
  owned boundary is the exposure control and must be installed before a
  SID/route becomes reachable.
- The restricted firewall model is effective for destination-locator
  prefix, ingress interface and inner forwarding policy. SRH-presence
  negation is not expressible with the stock matcher; SRH-less End.DT6
  is accepted; Hop-by-Hop forms are dropped before the SID.
- The global-table service is a single service namespace. It is not
  VPNv6, not VRF/tenant isolation and not a qualified forwarding path.
- No security waiver exists for the stock vendor kernel or the module.

## 5. Evidence map

| Evidence | Result |
|---|---|
| `manifests/h7/evidence/h7p-physical-lifecycle.log` | 44/44 physical |
| `manifests/h7/evidence/h9-seg6-receive-matrix.log` | 22/22 physical |
| `manifests/h7/evidence/h7p-physical-option-c.log` | 45/55 physical partial |
| `manifests/h7/evidence/h7p-coexistence-lab.log` | 11/11 off-device |
| `manifests/h7/evidence/h9-modern-rfc9252.log` | 43/43 off-device |
| `manifests/h7/evidence/h9-legacy-transport.log` | 49/49 off-device |
| `manifests/h6/package.json` | 0.1.8 native package identity |
| `docs/phase-h6-p3/results.md` | Native static physical closure |

The consolidated H7-P verdicts are in
[`../../phase-h7/qualification-report-h7p.md`](../../phase-h7/qualification-report-h7p.md).
