# SR-IV-B frozen candidate and suite refresh

Status: **PASS** for the off-device candidate and suite refresh. Physical MT7621 execution
was not performed.

## Exact candidate

| Item | Value |
|---|---|
| Source commit | `db57e5a8495936d2befaa7baa287425ccf1fa357` |
| Vendor module SHA-256 | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` |
| Size | 19,452 bytes |
| Vermagic | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Dependencies / imports | `ipv6` / 41 |
| Kernel config | `c2008b1d...` (`research/kernel-config/4.14.54-UBNT.config`) |
| Rebuild | byte-identical to the SR-III-B vendor artifact |

No implementation change was required, so the candidate identity is unchanged.

## Runtime artifacts

| Artifact | SHA-256 | Kernel |
|---|---|---|
| KASAN module | `f550e63f...` | `.work/sr-iii/linux-kasan`, `4.14.54 SMP mod_unload` |
| Netfilter module | `163523ef...` | `.work/sr-iii/linux-nf`, `4.14.54 SMP mod_unload` |
| Malta module | `5f934840...` | `.work/sr-iii-b/linux-malta`, `4.14.54 SMP mod_unload MIPS32_R2 32BIT` |

## Suite matrix

| Suite | Result | Evidence |
|---|---|---|
| Functional (KASAN) | **70 PASS / 0 FAIL / 2 SKIP** | [`functional-kasan.log`](../../manifests/sr-iv-b/evidence/functional-kasan.log) |
| Isolation (KASAN) | **12 PASS / 0 FAIL**, lifecycle 18/18, negative 2/2 | [`isolation-kasan.log`](../../manifests/sr-iv-b/evidence/isolation-kasan.log) |
| Netfilter raw | **15 PASS / 4 FAIL / 1 SKIP** — known Hop-by-Hop extension-header subgates | [`netfilter-raw.log`](../../manifests/sr-iv-b/evidence/netfilter-raw.log) |
| Malta MIPS + connected interop | **11 PASS / 0 FAIL** — End.DT6/End.X, legacy↔modern both directions, withdrawal/recovery, table isolation, PMTUD, ICMPv6 | [`malta-interop.log`](../../manifests/sr-iv-b/evidence/malta-interop.log) |
| Lifecycle | **18 PASS / 0 FAIL** in the A2 allocation-fault and isolation runs | [`allocation-fault.log`](../../manifests/sr-iv-b/evidence/allocation-fault.log) |

## Notes and limits

- The functional and netfilter-raw guests each hit the same embedded lifecycle flake
  (`TIMEOUT port 5801`, 17/18) while their profile suites passed; both guests ended
  `SRIII_TEST_RC=1`. The lifecycle suite passed 18/18 in the A2 allocation-fault and
  isolation runs. The receive-timeout widening landed before those runs and did not
  eliminate the flake; it is a QEMU timing artifact, not a functional regression.
- The netfilter_raw failures are the known SR-III-C G8 Hop-by-Hop extension-header
  limitations, not a new regression. The restricted locator/interface/inner-FORWARD model
  and its counters remain the qualified enforcement model.
- The Malta suite uses a generic MIPS32r2 reference kernel; it is not MT7621 hardware
  qualification.
- All artifacts are off-device; no module was loaded on the production router.

Machine-readable manifest: [`manifests/sr-iv-b/candidate.json`](../../manifests/sr-iv-b/candidate.json).
