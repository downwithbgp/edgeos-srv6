# H7-P consolidated qualification report

Status: **CONSOLIDATED EXECUTED-EVIDENCE REPORT — NO NEW QUALIFICATION,
NO TAG, RELEASE OR MERGE.** This report records what the H7-P campaign
actually executed on the ER-X. It does not infer a verdict from task
completion, coordination records or a later document. Historical
evidence is preserved unchanged.

- Code/evidence commit: `b11546026bfb2510a4fe3097c9ea9b9a5761fc12`
- Published HEAD at report time: `1857e4a` on `sr-iv-b/h2-readiness`
- Campaign date: 2026-12-04 (UTC)
- Production baselines during the campaign: `de58ca99…` for the receive
  matrix and lifecycle phase, then `d5dc3a0b…` for the Option C phase
  and the final state. The change was external and accepted; the report
  does not claim one hash for the whole campaign.

## 1. Verdict summary

| # | Area | Verdict | Executed result |
|---|---|---|---|
| 1 | Physical resource-aware FRR startup | **PASS** | Lifecycle 44/44; sequential `mgmtd`/`zebra`/`bgpd`/`staticd` readiness, management checks, per-daemon metrics, aggregate peek RSS 32.7 MB, 100 MB pre-start gate, 70 MB running floor; teardown and restoration PASS. The earlier startup incident remains **UNDETERMINED**; this proves the guard/watchdog and admission budget, not the incident cause. |
| 2 | Physical SRv6 receive matrix | **PASS** | 22/22; classic `End.DT6` delivered in all four `(all, ingress seg6_enabled)` combinations, including `0/0`; the out-of-tree module is therefore not gated by `seg6_enabled`; no-SID and untrusted-source controls pass; exact sysctl restoration. |
| 3 | Physical Option C service SID allocation | **PASS** | Dynamic global-table SID `2001:db8:9001:a00:1::` allocated; classic `End.DT6 table 254` installed; boundary blocked the SID before registration and refreshed after allocation. Caveat: the local trusted-probe delivery through the registered SID failed (`rx_delta=0`); that forwarding failure is counted under area 5, not hidden here. |
| 4 | Dynamic global-table service advertisement | **PASS** | The router advertised the service route; the isolated peer received it with the SRv6 service SID (`Remote SID: 2001:db8:9001:a00:1::`, `sid structure=[40 24 16 0 0 0]`). The packet capture did not observe the UPDATE (`CAPTURE_Prefix-SID=absent`), so the peer's received RIB is the evidence; the capture is a recorded limitation. The peer marked the path invalid because the next hop was inaccessible, so advertisement succeeded but the route was unusable at the peer. |
| 5 | Actual TCP/UDP forwarding | **FAIL (executed)** | UDP `rx=0`, TCP `rx=0`; the peer did not install the dynamic `encap seg6` route because its next hop was inaccessible; the local trusted probe through the registered SID also failed (`rx_delta=0`). The data plane is **not qualified**. The failure is executed, not blocked before execution; the root cause is the isolated peer's inaccessible next hop plus the local SID probe failure. |
| 6 | Global-table destination containment | **PASS** | Unauthorized peer prefix rejected by the import filter with no kernel route; unauthorized inner destination rejected with no main-table fallback; aggregate limiter shaped the burst; boundary withdrawal refused while the SID was installed and succeeded after the SID was gone. |
| 7 | Withdrawal and restart recovery | **PARTIAL** | Withdrawal removed the peer encapsulation and non-delivery passed. After `bgpd` restart the BGP session re-established and the service SID was reallocated, but the peer encapsulation did not return and delivery remained `rx=0`. Restart recovery is **not qualified**. |
| 8 | Physical legacy transport | **NOT_TESTED** | No targeted physical legacy-transport execution was performed. The off-device Malta 4.14.54 result (49/49) is a separate reference and is not a physical qualification. |
| 9 | Production restoration | **PASS** | Final `/config/config.boot` remained `d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2`; no experiment forwarding, module or chains remained; vendor `bgpd` still listened on 179; management listeners restored. The receive/lifecycle phase was restored against its then-current `de58ca99…` baseline. |

Counts across the nine requested areas: **PASS 6, FAIL 1, PARTIAL 1,
BLOCKED 0, NOT_TESTED 1.** The separate execution counts are:
receive matrix 22/22 PASS; lifecycle 44/44 PASS; Option C 45/55
(PARTIAL); coexistence lab 11/11 PASS off-device; legacy transport
49/49 PASS off-device; modern RFC 9252 43/43 PASS off-device.

## 2. Area detail

### 2.1 Physical resource-aware FRR startup — PASS

Evidence: `manifests/h7/evidence/h7p-physical-lifecycle.log`
(`H7LIFECYCLE_PHYSICAL_RESULT pass=44 fail=0`).

Executed on the ER-X: the qualified module was loaded before the daemon
set; the guard started; `mgmtd`, `zebra`, `bgpd` and `staticd` were
started sequentially with readiness checks; management listeners were
checked after startup; the configuration was replayed; an isolated BGP
peer was established; resources were measured at pre-staging,
post-staging, post-start, post-config-replay, post-BGP, steady state,
post-watchdog and post-teardown. The aggregate daemon RSS was 32,704 kB
(32.7 MB). The pre-start gate was 100,000 kB (recommended 62,704 kB);
the running floor was 70,000 kB; post-start `MemAvailable` was 97,376 kB.
The watchdog stopped the experiment daemons without SSH, removed the
runtime link and unloaded the module; teardown returned memory, removed
all experiment state, restored the then-current production configuration
and preserved vendor BGP and management listeners.

The prior FRR startup incident remains **UNDETERMINED**. This campaign
does not claim a root cause; it proves the resource-aware lifecycle and
watchdog behavior only.

### 2.2 Physical SRv6 receive matrix — PASS

Evidence: `manifests/h7/evidence/h9-seg6-receive-matrix.log`
(`H7RECV_RESULT pass=22 fail=0`).

The exact qualified module (19,452 bytes, SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`)
was loaded and a classic `End.DT6 table 300` SID was installed. Delivery
was measured for all four combinations of `net.ipv6.conf.all.seg6_enabled`
and the ingress `seg6_enabled`: `0/0`, `0/1`, `1/0` and `1/1`; every
combination delivered (`rx_delta=1`). The physical out-of-tree module
therefore executes classic `End.DT6` even with both knobs at 0 and is
not gated by `seg6_enabled`. The control (no SID) delivered nothing; the
untrusted source was contained by the installed boundary. The exact
sysctl values were restored, no experiment state remained, and the
production configuration hash was unchanged at the time.

This is a measured module behavior and security-relevant finding, not a
claim that the stock receive path is safe. The boundary remains the
exposure control.

### 2.3 Physical Option C service SID allocation — PASS

Evidence: `manifests/h7/evidence/h7p-physical-option-c.log` (the
allocation/installation checks, within the overall 45/55 result).

FRR allocated the dynamic global-table `End.DT6` SID
`2001:db8:9001:a00:1::`; the kernel route was
`2001:db8:9001:a00:1:: encap seg6local action End.DT6 table 254 dev sr0
proto 186 metric 20 pref medium`. The boundary blocked the allocated SID
before registration and refreshed to accept the owned SID. The SID was
withdrawn before protection removal and the boundary withdrew after the
SID was gone.

The local trusted probe through the registered SID failed
(`rx_delta=0`). That is an actual forwarding failure and is reported
under area 5; it does not invalidate the allocation/installation result.

### 2.4 Dynamic global-table service advertisement — PASS

Evidence: the same Option C log, `=== DYNAMIC PEER ENCAPSULATION ===`
and `=== BGP UPDATE CAPTURE ===`.

The router's RIB showed the local service route with `Local SID:
2001:db8:9001:a00:1::` advertised to the peer. The isolated peer's BGP
detail showed the prefix `2001:db8:c100::/64` with
`Remote SID: 2001:db8:9001:a00:1::` and `sid structure=[40 24 16 0 0 0]`.
The peer marked the path `invalid` with `(inaccessible)` next hop, which
is why no encapsulation was installed. The packet capture did not
contain the UPDATE (`CAPTURE_Prefix-SID=absent`, `CAPTURE_SRv6=absent`,
`CAPTURE_L3_Service=absent`, `CAPTURE_End.DT6=absent`); the peer's
received attribute is the advertisement evidence, and the capture is
recorded as a limitation. No type-5/L3-service claim beyond the observed
SRv6 service SID is made.

### 2.5 Actual TCP/UDP forwarding — FAIL

Evidence: the same Option C log, `=== UDP AND TCP DELIVERY ===`.

The peer did not install the dynamic SRv6 encapsulation:
`FAIL: peer installs the dynamic SRv6 encapsulation` and
`FAIL: peer route is not a manually installed encapsulation`. The
subsequent bounded UDP and TCP probes returned `rx=0`. The local trusted
probe through the registered SID also returned `rx_delta=0`. The data
plane is **not qualified**; the physical 45/55 result must not be read
as service forwarding.

The immediate cause is the isolated peer's inaccessible next hop (the
peer's route was `invalid`), plus the local SID-probe failure. The
campaign did not substitute a manually installed remote encapsulation.

### 2.6 Global-table destination containment — PASS

Evidence: the same Option C log, `=== SECURITY MATRIX ===`.

The unauthorized peer prefix was rejected by the import filter
(`% Network not in table`) and had no kernel route. An unauthorized
inner destination was rejected with no main-table fallback
(`rx_delta=0`). The aggregate limiter shaped the burst. Boundary
withdrawal was refused while the SID was still installed
(`{"ok": false, "error": "SIDs still installed"}`) and succeeded after
the SID was gone. These checks were executed on the ER-X.

### 2.7 Withdrawal and restart recovery — PARTIAL

Evidence: the same Option C log, `=== SERVICE WITHDRAWAL AND
RESTORATION ===` and `=== bgpd RESTART AND RECONVERGENCE ===`.

Withdrawal removed the peer encapsulation and non-delivery passed.
Restoration did **not** reinstall the peer encapsulation and delivery did
not recover. After `bgpd` restart the BGP session re-established and the
service SID was reallocated (`2001:db8:9001:a00:1::`), but the peer
encapsulation did not return and delivery remained `rx=0`. Only the
withdrawal half of this area passed; restart recovery failed.

### 2.8 Physical legacy transport — NOT_TESTED

No targeted physical legacy-transport run was executed. The off-device
Malta 4.14.54 result (`manifests/h7/evidence/h9-legacy-transport.log`,
`H7LEGACY_RESULT pass=49 fail=0`) covers transparent IPv6 transit, full
length `End`, `End.X`, dynamic locator participation and VPNv6 transport
through a legacy node. It is an off-device reference, not a physical
ER-X result, and is not used to claim physical qualification. The
NOT_TESTED verdict here is specific to the H7-P campaign. The older
`h9-seg6-receive-matrix.log` note about End/End.X in a physical
legacy-transport campaign refers to earlier H4/H6 evidence; it is not
an H7-P physical legacy-transport execution.

### 2.9 Production restoration — PASS

Evidence: the receive-matrix and lifecycle logs (then-current
`de58ca99…`) and the Option C log (current `d5dc3a0b…`).

At the end of the Option C phase the production configuration was
unchanged at `d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2`;
no experiment forwarding, module or chains remained; vendor `bgpd` was
still listening on 179; management listeners were restored. The
receive/lifecycle phase restored the then-current `de58ca99…` baseline
and verified exact sysctl restoration. The production baseline changed
externally during the campaign; the report preserves that history and
does not revert it.

## 3. What this report does not claim

- It does not claim dynamic global-table service forwarding, TCP/UDP
  service delivery, or restart recovery.
- It does not claim physical legacy transport.
- It does not claim per-VRF/VPN service on the ER-X, VRF support,
  `End.DT46`, or an RFC 9252 physical service SID.
- It does not infer any verdict from the H7-P task ledger or from
  cross-project coordination messages.
- It does not waive the stock-core security residual, qualify reboot
  persistence, or claim production readiness.
- It does not repeat previously qualified matrices; the counts above
  are the historical execution.

## 4. Evidence index

| Evidence | Result |
|---|---|
| `manifests/h7/evidence/h7p-physical-lifecycle.log` | 44/44 PASS |
| `manifests/h7/evidence/h9-seg6-receive-matrix.log` | 22/22 PASS |
| `manifests/h7/evidence/h7p-physical-option-c.log` | 45/55 PARTIAL |
| `manifests/h7/evidence/h7p-coexistence-lab.log` | 11/11 PASS off-device |
| `manifests/h7/evidence/h9-legacy-transport.log` | 49/49 PASS off-device |
| `manifests/h7/evidence/h9-modern-rfc9252.log` | 43/43 PASS off-device |
| `manifests/h7/evidence/h9-option-c-global-table.log` | 17/17 PASS off-device |

Code/evidence commit: `b11546026bfb2510a4fe3097c9ea9b9a5761fc12`.
