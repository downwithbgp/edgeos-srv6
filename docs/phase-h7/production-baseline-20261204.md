# H7-P production baseline accepted 2026-12-04

Status: **ACCEPTED FOR THE H7-P CAMPAIGN — READ-ONLY CAPTURE, NO
CONFIGURATION CHANGE.** This record supersedes the old `92aaf640…`
baseline as the *current* baseline for new physical work. It does not
change any historical verdict: the old physical boundary 26/26 and Option
A 46/46 remain valid for the old baseline only.

The machine-readable record is
[`../../manifests/h7/baseline-20261204.json`](../../manifests/h7/baseline-20261204.json).

## 1. Acceptance basis

The 2026-12-04 assignment is the standing physical-development
authorization for this rolling baseline. It explicitly says that
legitimate production configuration changes between experiments are
expected and that renewed owner authorization is not required merely
because the historical checksum changed. Acceptance is therefore a
technical compatibility verdict, not a second approval gate.

## 2. Identity

| Item | Value |
|---|---|
| Model | EdgeRouter X (ER-e50) |
| Firmware | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT` (built 2025-09-24) |
| Debian | 9.13 |
| Boot id | `d21c8d75-6051-44a9-b1fa-8ec92f25c802` |
| Uptime at capture | ~8 h 14 min |
| Management | SSH and HTTP responsive; vendor routing untouched |

## 3. Configuration and the legacyless delta

`/config/config.boot` is
`de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc`
(52,097 bytes, committed 2026-12-04 04:47 UTC). The pre-change backup is
`/config/config.boot.pre-legacyless-20261204T044522Z` with the historical
hash `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.

The complete diff is one rule in `ipv6-name WANv6_LOCAL`:

- `rule 30`: accept TCP 80 and 443 to one WAN host address (address
  withheld from publication).

The rule is a WAN-local firewall exception for an application. It does
not mention `srv6`, `segment-routing`, `edgeos-frr`, the experimental
underlay or any routing stanza. It is unrelated to the SRv6 control plane.

## 4. Interfaces and addressing

- WAN `eth0` is up with the provider IPv4 and IPv6 addressing; default
  IPv4 and IPv6 routes are present.
- The LAN switch and VLAN interfaces are up as expected; `eth2`/`eth3`
  have no carrier.
- The experimental underlay `vxlan900` is up with `fd42:900::1/64` and the
  controller peer `fd42:900::2`; MTU 1430.
- The Route64 transit `vxlan41913` is up with its provider IPv6 address
  (withheld) and MTU 1450.
- Production interface order, names and MTUs match the historical
  baseline; no interface was added or removed.

## 5. Routing, BGP, VXLAN and SADR

- IPv4: default via `eth0`, eight connected subnets, expected.
- IPv6: default via `eth0` (RA), 110 routes in `table all`, only the
  default policy rules (`local`, `main`), no `seg6local`/proto-99 route.
- BGP: vendor AS 65000, two configured neighbors (one established, one
  active), vendor daemon on port 179 untouched; no experimental session.
- VXLAN: `vxlan900` and `vxlan41913` up; the FDB contains only
  permanent/self entries, no learned EVPN tenant state, and no
  `/run/edgeos-evpn` instance state.
- SADR/policy routing: no policy rule beyond `local`/`main` and no
  `table 41913` route. No SADR service state is present.

## 6. DNS, firewall, packages and resources

- DNS: two resolvers and a search domain are configured (addresses
  withheld); the resolver configuration is unchanged.
- Firewall: the production VYATTA/WAN/LAN/K8S/SERVER/USER/GUEST/IOT/HE
  chains are present; there is no `H7-FRR` chain and no experimental
  jump. The legacyless rule is the only delta.
- Packages: `edgeos-srv6` and `edgeos-srv6-kmod` 0.1.8 are in the `rc`
  state (config files only, not installed); `edgeos-vxlan` and
  `edgeos-vxlan-kmod` 0.3.0 are installed. There is no
  `/usr/lib/edgeos-frr` runtime prefix.
- Resources: 253,192 kB total memory, 120,408 kB available, no swap,
  121,651 kB free on the root filesystem, load 1.37/1.52/1.42. The
  campaign admission gate is 100,000 kB available, load ≤ 2.0 and
  20,000 kB temporary space.

## 7. Residual state

No `srv6_core` module, no `seg6local`/proto-99 route, no `H7-FRR` chain,
no FRR runtime and no experiment directory remain. One leftover file from
the previous physical campaign, `/tmp/h7opt-rx.py` (the host receiver
script), was removed under the shared mutation lock as experiment-owned
state. The production configuration hash was re-read and is unchanged.

## 8. Compatibility verdict

**PASS — compatible with safe execution.**

- The legacyless delta is a firewall exception, not an SRv6, routing or
  underlay change.
- The experimental underlay and the controller peer are present and up.
- The vendor BGP daemon and production routing are running and were not
  modified.
- No residual experimental state remains.
- Memory, disk and load satisfy the campaign admission gate.

There is no unexplained or consequential conflict to escalate. The
campaign proceeds under the assignment authorization; the shared mutation
lock and the per-checkpoint drift detection protect the new baseline.

## 9. Historical preservation

The old `92aaf640…` baseline, the physical boundary 26/26, the physical
Option A 46/46 and all off-device evidence remain recorded and unchanged.
The changed configuration is not reverted: it is a legitimate production
change by another actor and is outside this campaign's ownership.
