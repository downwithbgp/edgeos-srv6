# H4 off-device rehearsal

Status: **BLOCKED.** The harness, topology, EdgeOS runtime, boundary rules, setup, teardown
and normal module removal are implemented and exercised. The external-ingress End.DT6/inner
dataplane and the authorized-SID positive controls do not pass. No physical execution is
authorized; the H4 authorization gate is not requested.

## 1. Exact vendor artifact on Malta

The exact candidate is SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.

A separate Malta kernel was built from the H3 reference configuration with
`CONFIG_LOCALVERSION="-UBNT"` and `CONFIG_LOCALVERSION_AUTO=n`, giving the matching
vermagic. The exact artifact was then loaded with one ordinary `insmod`:

```
PROBE_KREL 4.14.54-UBNT
srv6_core: loading out-of-tree module taints kernel.
module srv6_core: relocation overflow
PROBE_SRV6_RC=1
insmod: can't insert '/lib/modules/srv6_core.ko': invalid module format
```

The loader rejected the artifact with `relocation overflow`. Loading was **not** forced.
The rehearsal therefore uses the previously qualified H3 Malta reference build, exactly as
H3 documented: kernel `1148b496…`, `ipv6.ko` `064011ff…`, module `5f934840…`. The physical
run, if ever authorized, must use the exact candidate. Evidence:
[`../../manifests/h4/evidence/exact-artifact-probe.log`](../../manifests/h4/evidence/exact-artifact-probe.log).

## 2. Harness

The H4 harness reuses the H3 Malta guest and the SR-III-C connected orchestration:
QEMU Malta 4.14.54 with the H3 reference module, the exact EdgeOS `ip` and `ip6tables`
runtime, and a host native 6.8 endpoint with namespaces. The host initial namespace
provides the two experimental locator routes and the `h4j0` veth; the tap terminates in the
host initial namespace, modelling Jayne's hairpin.

Executed components:

- `test/h4/h4-legacy.sh`: namespaces, veths, SID anchor `h4a0`, service addresses on the
  service veths, main-table decoy, `End.DT6`/`End.X`, `tunsrc`, `seg6_enabled`, boundary
  chains, setup/cleanup/debug/helpers.
- `test/h4/h4-init`: Malta init, EdgeOS runtime extraction, IPv6/netfilter/SRv6 modules,
  serial shell.
- `scripts/h4/run-rehearsal.py`: runtime/initramfs build, host namespaces, `H4_HOSTFWD`
  chain, QEMU serial control, H4-A..H4-G, counters, teardown and normal removal.
- `--only` and `--skip-inner` debug modes.

## 3. Executed results

| Run | Result | Evidence |
|---|---|---|
| Full rehearsal | **37 pass / 27 fail** | [`evidence/rehearsal.log`](../../manifests/h4/evidence/rehearsal.log) |

Working:

- H4-A underlay: host↔guest ICMPv6, neighbor discovery, MTU 1430, locator routes.
- Boundary negatives: locator-prefix, spoofed-source, documentation-locator and untrusted
  SID drops; locator/doc counters increment.
- Host/guest setup, exact EdgeOS `ip`/`ip6tables`, module load, normal `rmmod` and teardown.

Blocked:

- H4-B/C/D/E/F/G positive dataplane: the authorized SID allow counter increments, but the
  decapsulated inner packet does not reach the service receiver; outer SRH evidence,
  multi-segment DA/SL, service delivery, PTB/PMTUD, ICMPv6 errors and the trusted
  SRH-bearing/SRH-less injection positives are consequently missing.
- The untrusted-drop counter is 0 even though the untrusted receiver times out; the
  untrusted packet is not reaching the intended counter rule.
- The inner-drop counter is 0; the inner policy positive is not exercised.

## 4. Assessment

The same Malta reference module passes the isolated H3 four-namespace forwarding tests.
The H4 block is therefore in the external-ingress harness/topology adaptation, not a
candidate change. The harness has been aligned with the H3-qualified patterns (`tunsrc`,
dedicated `h4a0` anchor, `seg6_enabled` on every experimental device, inner-chain `-i` =
anchor, service addresses on the service veths, host `H4_HOSTFWD` chain) without clearing
the block. Further off-device harness work is required.

This is not a PASS, not a physical qualification, not production readiness and not a
security waiver. The stock-core residual remains unwaived.

## 5. Required before the authorization gate

1. Resolve the external-ingress `End.DT6`/inner delivery in the Malta harness.
2. Re-run H4-A..H4-G to PASS, including the authorized-SID positives and the inner policy.
3. Re-run the abort drill and normal removal.
4. Re-review the harness and evidence.
5. Only then request owner authorization and the maintenance window.
