# H7-P rolling production baseline 2026-12-04 (second legacyless delta)

Status: **ACCEPTED FOR THE H7-P CAMPAIGN — EXTERNAL CONFIGURATION
PRESERVED, READ-ONLY CAPTURE, NO REVERT.** This record supersedes
[`production-baseline-20261204.md`](production-baseline-20261204.md) as
the *current* baseline. The earlier record and every historical verdict
remain valid for their own scope.

Machine-readable record:
[`../../manifests/h7/baseline-20261204b.json`](../../manifests/h7/baseline-20261204b.json).

## 1. What changed

The accepted first baseline was
`de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc`
(52,097 bytes). At 2026-12-04 12:28 UTC the router committed a new
configuration:

`1076f39d99dcee4185a903ae684e845435a12794e743ad77715ed666f9f27a28`
(52,536 bytes).

The external actor created the backup
`/config/config.boot.pre-b2-20261204T122106Z`, whose hash is the previous
accepted baseline. The complete delta is a second legacyless transaction:

- `ipv6-name WANv6_LOCAL` rule 31: accept TCP 80/443 to one dedicated WAN
  gateway address (address withheld);
- a K8S firewall prefix-list rule 35: permit one K8S public VIP prefix
  (prefix withheld).

Neither entry mentions `srv6`, `segment-routing`, `edgeos-frr`, the
experimental underlay or a routing stanza.

## 2. Drift detection and handling

The change was detected by the Option C pre-flight, between physical
campaigns. The rotation was handled exactly as the assignment requires:

1. No experimental traffic or experiment-owned state was active; the
   router was already clean (no module, runtime, `sr0`, chain, SID or
   route).
2. The external configuration was preserved and **not reverted**.
3. The new configuration was re-read and accepted only after the
   compatibility check below.
4. The new baseline was recorded in a new manifest; the previous manifest
   and all historical evidence are unchanged.
5. Physical work resumes on the new baseline after the transient load
   settles.

The external actor did not hold the canonical mutation lock, but no
campaign was running at the time, so no cooperating actor was excluded.
The drift check is the backstop for non-cooperating actors; it detected
the change before the next mutation.

## 3. Compatibility verdict

**PASS — compatible with safe execution.**

| Check | Result |
|---|---|
| Firmware / kernel | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` / `4.14.54-UBNT`; unchanged |
| Boot id | `d21c8d75-6051-44a9-b1fa-8ec92f25c802`; no reboot |
| Experimental underlay | `vxlan900` up, `fd42:900::1/64`, peer `fd42:900::2` |
| Vendor BGP | vendor daemon on 179, untouched |
| SRv6 / FRR / `sr0` residual | none |
| `seg6local` / proto-99 routes | none |
| H7 chains | none |
| Memory | 103,480 kB available (gate 100,000 kB) |
| Load | 1-minute 3.44 transient, 5-minute 2.47, 15-minute 2.17; the 3.0 ceiling is a wait condition, not a configuration conflict |
| Disk | 121,840 kB free on `/root.dev` |

## 4. Historical evidence scope

The receive matrix 22/22 and the physical lifecycle 44/44 were executed on
the previous `de58ca99` baseline. Their delta to the current baseline is
firewall/K8S-only and does not touch the SRv6 receive path, the FRR
runtime, the underlay or routing, so those capabilities are not
re-executed merely because the configuration checksum changed. The
physical Option C campaign runs on the new `1076f39d` baseline and its
evidence records that hash.

The old `92aaf640` physical boundary 26/26 and Option A 46/46 remain
historical for the old baseline.
