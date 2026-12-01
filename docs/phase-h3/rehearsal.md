# H3 Malta rehearsal

Status: **PASS — off-device.** The exact H3 harness ran inside the disposable Malta
4.14.54 MIPS reference guest with the extracted EdgeOS 3.0.1 `ip` binary. No physical
router, production interface, route, namespace or module was touched.

## Inputs

| Item | Value |
|---|---|
| Malta kernel `vmlinux` | `1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d` |
| Malta `ipv6.ko` | `064011ff7f89e50bc2f84c51c8d8c432d57f59a204bca309490f8bf23e29dbf5` |
| Malta reference `srv6_core.ko` | `5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486` |
| EdgeOS `ip` | `a60e853dd0652bad0ed1557e90d89c904a196fac43993dcb4557a32e01142c15` |
| `udp6` | `2d4abfacc32cf3a5aa706fad5a0fe846a40493879a75f62bdafda73a3a1c6801` |
| `tcp6` | `12e220b82b9b2b0f3774529dfd57f23869684cfabf1649d22ec909f074b26ac4` |
| `srv6sniff` | `4011e136c4be7f6f72140a57f31f96977194c687a7dab17d7d4c62eebce2681b` |
| `rtnlprobe` | `13d560a58ff437e5aa95ccdc043d33416f49b6c8f9bda4153fdf4aa86378c816` |
| Test initramfs | `240fa7a8c73d7705a5976b6d29046acaecad4ad105f8cd0f3c21382e88a56f03` |

The vendor candidate `25488f45…` cannot load on the Malta kernel because its vermagic is
`4.14.54-UBNT`, not `4.14.54`. The rehearsal therefore uses the SR-IV-B Malta reference
build. The harness command sequence, namespaces, veth pairs, SID/table plan, capture points
and teardown are identical; only the module build, `ip` path and tools directory differ.

Command:

```
LOG=manifests/h3/evidence/malta-h3.log TIMEOUT=1200 scripts/h3/run-malta-h3.sh
```

The runner verifies the Malta kernel, `ipv6.ko`, module, EdgeOS `ip` and test-tool hashes,
builds the disposable initramfs, boots QEMU Malta with no external network, runs the main
harness and the `abort-drill.sh` wrapper, performs one normal removal and writes the
explicit evidence log. The runner's default log is `.work/h3/malta-h3.log`; the official
run used the explicit `LOG=` above.

## Result

```
H3_MAIN_RC=0
H3_OVERALL_RESULT pass=146 fail=0 skip=6
H3_COMPLETE
H3_TEARDOWN_RESULT PASS
H3_ABORT_DRILL PASS
H3_INIT_RMMOD PASS
```

| Checkpoint | Result |
|---|---|
| H3-A baseline namespace forwarding | **PASS** |
| H3-B single-segment forwarding | **PASS** |
| H3-C multi-segment End / End.X / TCP | **PASS** |
| H3-D service isolation and recovery | **PASS** |
| H3-E MTU and error handling | **PASS** |
| Normal teardown | **PASS** — namespaces, interfaces and `/var/run/netns` entries absent; refcount 0 |
| One normal removal | **PASS** — `/proc/modules` absence after `rmmod` |
| Abort drill | **PASS** — `abort-drill.sh` injects a failure at H3-B; `H3_B_RESULT FAIL`, `H3_ABORTED checkpoint=H3-B`, teardown PASS, module left loaded at refcount 0 |

The six SKIPs are the storage-statistics check in the reference guest, which does not
expose `df`. They are not forwarding skips. The physical run sets `H3_REQUIRE_STORAGE=1`.

## What the captures proved

- The exact shipped EdgeOS `ip` (`ss171113`) accepted the primary veth grammar
  (`H3_VETH_GRAMMAR=primary`). The SR-IV-B rejection was from the reference image's static
  iproute2 build, not the shipped binary.
- H3-B: the `h3s0` ingress capture is already encapsulated (the source and SRv6 ingress
  share one namespace); the SRH carries the exact inner source and destination. The
  terminal capture shows decapsulation with no SRH and the service UDP flow; the
  destination capture and receiver prove application delivery.
- H3-C: `dst` and `sl` transitions are visible from the first SID to the terminal SID;
  the End.X case removes the exact `h3mid` route to the terminal SID and proves the
  explicit `nh6` path; TCP is bidirectional.
- H3-D: empty table 400 does not fall back to the main-table `/64`; table 401 delivers;
  table 402 unreachable does not deliver; withdrawal stops delivery and reinstall restores
  it; the source-dependent `from ::3` route delivers only `::3`, with the inner source
  proven by the SRH capture.
- H3-E: the one-segment outer payload length is 1372; the 1280-byte service link produces
  an ICMPv6 Packet Too Big and no delivery; the table-402 unreachable path produces an
  ICMPv6 destination-unreachable and no delivery.
- No `BUG:`, `Oops`, `WARNING:`, KASAN, refcount, lockdep or use-after-free diagnostic
  appeared in the rehearsal.

Evidence: [`malta-h3.log`](../../manifests/h3/evidence/malta-h3.log) (SHA-256
`03763f6d2cbc2415033ca97ce447a369ca54c8afeb68281003ae9f80f557777a`) and the extracted
[`abort-drill.log`](../../manifests/h3/evidence/abort-drill.log) (SHA-256
`b3c0f7cf4348d03f1a9bb74087e418728f1df8beae8549626c77aa676e6d1708`).

## Limits

- Malta is not MT7621. QEMU TCG, the reference kernel build and the reference network stack
  do not prove hardware forwarding, switch-driver interaction, offload or MT7621 timing.
- The vendor candidate was not loaded. The exact candidate identity is recorded, but its
  physical load and forwarding remain **NOT TESTED**.
- There is no production observer, no production invariant comparison and no maintenance
  window in the rehearsal. Those are physical-run requirements.
- The rehearsal does not establish production security readiness, hardware acceleration,
  general SRv6 standards compliance or a security waiver.
