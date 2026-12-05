# H2 — Physical MT7621 temporary module qualification

Status: **PASS.** One temporary insertion and one normal removal of the exact qualified
standalone SRv6 module were performed on the production ER-X under the owner-confirmed
maintenance window, with the independent observer confirming production connectivity intact
throughout. No SRv6 route, SID, packet, sysctl, namespace, interface, FRR, BGP, firewall,
RPDB, VXLAN or SADR state was changed. The module was removed normally and no persistent
installation or autoload remains.

## Target and candidate

| Item | Value |
|---|---|
| Target | Ubiquiti EdgeRouter X (ER-e50) |
| Firmware | EdgeOS v3.0.1 build 5862409 (running image `v3.0.1.5862409.250924.1407`) |
| Kernel | 4.14.54-UBNT |
| Bootloader | U-Boot `e50_002_4c817` |
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`; 19,452 bytes; vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |

## Authorization and preconditions

The owner confirmed all six prerequisites: physical presence; independent wired recovery
access; local power access; the verified offline recovery package; acceptance of the
shared-kernel panic, deadlock and temporary Internet outage risk; and review of the
insertion-only security assessment. The maintenance window was open, an independent
connectivity observer was available, and no concurrent VXLAN/SADR/FRR production mutation
was in progress. The offline recovery package passed its SHA-256 verification; recovery was
not rehearsed and no rehearsal is claimed.

## Baseline

Fresh pre-insertion baseline captured read-only: raw snapshot SHA-256 `b8472909…aeb90`,
sysctl snapshot `b71e92c3…abb87`; `/config/config.boot` SHA-256 `92aaf640…74cd` (config
content `485dbda9…ae21`); RPDB 3 IPv4 / 7 IPv6 rules; 79 modules; `srv6_core` absent; no seg6
routes; IPv6 forwarding=1, `seg6_enabled=0`; resources pass (MemAvailable 127,504 kB,
rootfs 125.1 MB free, `/tmp` 123.4 MB, load 1.08).

## Execution

- The exact candidate was staged in RAM-backed `/tmp` at mode `0600`; the router-side
  SHA-256 matched `25488f…` and the size was 19,452 bytes.
- One normal `insmod` returned 0. `srv6_core` was `initstate=live` with **refcount 0**,
  coresize 11,387. The out-of-tree taint was present.
- No seg6 routes appeared; forwarding/`seg6_enabled` were unchanged (1/0); the config hash,
  RPDB, iptables/ip6tables rules, BGP peers/state (2 neighbors, 1 established), both VXLAN
  interfaces and the interface/address state were unchanged. No `/lib/modules` install, no
  `/etc/modules` or `/etc/modprobe.d` change.
- 300-second observation (02:28:51–02:34:09 UTC): refcount 0, no seg6 routes, BGP 2/1,
  MemAvailable 118–128 MB, load 1.1–1.9, no new kernel BUG/Oops/WARNING. The independent
  observer confirmed production connectivity intact throughout.
- One normal `rmmod` returned 0; `srv6_core` is absent. The post-removal baseline (SHA-256
  `fe7fb5e7…efa34`) matches the pre-insertion invariants: config hashes identical, RPDB
  identical, module set identical (79, no `srv6_core`), links/addresses identical, routes
  differ only by RA lifetime countdowns, firewall rules differ only by counters/timestamps,
  BGP 2/1 with only uptime/MsgRcv changes, both VXLAN interfaces present.
- The RAM-backed module was removed; `/tmp/srv6_core.ko` is absent; no `srv6` in
  `/lib/modules`, `/etc/modules` or `/etc/modprobe.d`; no seg6 routes. No persistence.

## Classification

**PASS.** A successful insertion alone was not sufficient; the normal removal and
post-experiment verification also passed.

## Limits and position

- The module's single dmesg taint line was evicted by the production firewall log rate; the
  taint is recorded from `/sys/module/srv6_core/taint` at insertion time, and the module was
  absent after removal.
- The pre-existing `/tmp` files from the other qualification work were not created by H2 and
  were not removed; only the H2 staging file was removed.
- The second BGP neighbor's pre-existing Active/Connect state and ordinary dynamic counters
  are unchanged; the observer confirmed production connectivity intact.
- The stock-core validator residual remains **unwaived**. This H2 authorization was limited
  to the insertion-only experiment; no production SRv6 deployment, no active forwarding and
  no security waiver is granted. Active-forwarding eligibility remains separate.
- No H3 work was performed.

Evidence: [`manifests/h2/h2.json`](../../manifests/h2/h2.json),
[`manifests/h2/evidence/h2.log`](../../manifests/h2/evidence/h2.log). Private full logs remain
outside the repository on Jayne.
