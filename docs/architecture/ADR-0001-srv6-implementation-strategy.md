# ADR-0001 — SRv6 implementation strategy for EdgeOS 3.0.1 / MT7621

- Status: **Proposed — architecture decision gate**
- Date: 2026-11-30
- Phase: SR-I (source-level feasibility and kernel ABI qualification)
- Target: EdgeRouter X (ER-e50), EdgeOS 3.0.1 build 5862409, Linux `4.14.54-UBNT`,
  MIPS32_R2 little-endian
- Decision owner: project maintainer
- Supersedes: none

## 1. Context

The target firmware ships IPv6 as a loadable module and disables the SRv6 data plane:

- `CONFIG_IPV6=m`
- `CONFIG_IPV6_SEG6_LWTUNNEL=n`
- `CONFIG_IPV6_SEG6_HMAC=n`
- `CONFIG_LWTUNNEL=y`, `CONFIG_DST_CACHE=y`, `CONFIG_IPV6_MULTIPLE_TABLES=y`
- `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`, `CONFIG_MODULE_UNLOAD=y`
- `CONFIG_NET_L3_MASTER_DEV=n`, therefore no VRF
- `CONFIG_BPF_SYSCALL=n`

The SRv6 control-plane core (`seg6.c`) is linked into `ipv6.ko` even with the data plane
disabled. The generic-netlink `SEG6` family and per-netns tunnel-source state therefore
exist, while `seg6_iptunnel.c` and `seg6_local.c` do not.

The stock `ipv6.ko` was compared with a rebuild from the official GPL source and vendor
defconfig. `.text`, `.rodata`, `.data`, `.init.text`, `.modinfo`, `__ksymtab` and
`__ksymtab_strings` are identical; the whole-file hash differs only because of `.symtab`
record ordering. The stock vmlinux's exported-symbol name blob also matches the rebuild.
The ABI is therefore established with high confidence. Details:
`docs/research/vendor-source-provenance.md`, `stock-capability-report.md`,
`kernel-config-matrix.md`.

An out-of-tree build of the vendor `seg6_iptunnel.c` + `seg6_local.c` leaves exactly two
unresolved symbols: `seg6_validate_srh` and `ip6_route_input`. Both are non-exported
functions in `ipv6.ko`. Source-equivalent local copies plus renamed calls yield a module
with zero unresolved symbols and the exact vermagic. All 39 remaining imports are
exported by the stock `ipv6.ko` or stock vmlinux. Details:
`docs/research/symbol-dependency-matrix.md`.

The vendor SRv6 code is upstream 4.14.54 (2018-07-08), with no post-2018 fixes. The
security and standards gap is large: RFC 8754 validation/processing fixes, nine RFC 8986
behaviours only, no flavours/uSID, no VRF/End.DT46, no SRv6 netfilter hooks, HMAC
disabled. Details: `docs/research/srv6-security-and-standards-gap.md`.

## 2. Options

### Strategy A — independent GPL-compatible SRv6 module

Build `seg6_iptunnel.c` and `seg6_local.c` (patched/backported) as a separate module
against the stock kernel. Do not replace `ipv6.ko` or `vmlinux`. Register
`LWTUNNEL_ENCAP_SEG6` and `LWTUNNEL_ENCAP_SEG6_LOCAL`; reuse the stock `seg6.c` pernet
state and `SEG6` genl family.

### Strategy B — reconstructed vendor `ipv6.ko` with SRv6 enabled

Rebuild `ipv6.ko` from the GPL source with `CONFIG_IPV6_SEG6_LWTUNNEL=y` (and optionally
`CONFIG_IPV6_SEG6_HMAC=y`), backport the selected fixes, and replace the stock module at
the canonical path. No vmlinux replacement.

### Strategy C — rebuilt kernel image

Rebuild `vmlinux`/kernel image with SRv6, VRF/L3-master support, and modern features;
flash the target. This is the only option that can provide VRF/End.DT46 and a modern
SRv6 stack, but it changes the vendor kernel image and has the largest operational risk.

## 3. Evaluation

| Criterion | A | B | C |
|---|---|---|---|
| Link/ABI feasibility | **Proven at link level**: 0 unresolved after 2 shims | Feasible: in-tree code, no export issue | Feasible but requires full kernel build |
| Replaces vendor kernel? | No | No (replaces `ipv6.ko` only) | Yes |
| Replaces `ipv6.ko`? | No | Yes | Yes |
| Requires reflash/reboot? | No (module load) | Reboot or careful unload/reload of IPv6 | Yes |
| Blast radius | Small: one extra module | High: core IPv6 module | Highest |
| Reversible? | Yes: unload/remove module | Medium: keep stock module and divert | Low: recovery image |
| Data-plane security fixes | Can carry in module | Can carry | Can carry/update |
| Core `seg6.c` fixes | Cannot carry | Can carry | Can carry |
| VRF / End.DT46 | No | No | Yes, if kernel rebuilt with VRF |
| HMAC | No (unless separate work) | Can enable with fixes | Can enable |
| Netfilter hooks | Can backport into module? | Can backport | Can carry |
| Fits existing vxlan module workflow | Yes | Yes, but riskier | No |
| Operational risk on ER-X | Low/medium | High | Highest |

### 3.1 Why A is selected (provisionally)

1. **It is link-feasible with a small, explicit gap.** The two missing symbols are pure
   or near-pure functions; local copies are small and reviewable. There is no symbol
   address hack, forced load or ABI bypass.
2. **It does not touch the vendor IPv6 module or kernel image.** The target keeps its
   stock IPv6 stack, and the change can be removed by unloading/removing the module.
3. **It reuses the stock control plane.** The `SEG6` genl family, per-netns `tun_src`,
   and `seg6_data` remain in `ipv6.ko`; the module only adds the missing data-plane
   operations. `ip sr tunsrc` works without a second control plane.
4. **It can carry the data-plane fixes.** Because the module owns copies of
   `seg6_iptunnel.c` and `seg6_local.c`, the RFC 8754 and data-plane security backports
   can be applied without rebuilding the vendor module.
5. **Module ownership is structurally sound.** `lwtunnel_encap_ops.owner = THIS_MODULE`
   and `lwtunnel_build_state()`/`lwtstate_free()` reference-count the module. Routes pin
   the module; unload while routes exist should fail.
6. **It matches the project's proven packaging model.** The `edgeos-vxlan` work already
   builds, packages and validates out-of-tree modules for this exact vermagic.

### 3.2 Why B is not selected now

B is technically feasible and would allow fixing the `seg6.c` core as well as the data
plane. It is the **fallback** if A's runtime gates fail. It is not selected now because:

- It replaces the core IPv6 module, which is loaded early and on which the whole network
  stack depends. A bad `ipv6.ko` is a router-wide outage, not a feature failure.
- It requires a reboot or a careful unload/reload of IPv6; both are operationally
  heavier than loading an extra module.
- The 4.14.54 `seg6.c` teardown is incomplete (`seg6_exit()` does not call
  `seg6_local_exit()`, and the 2024 register/unregister fixes are absent). Enabling SRv6
  in `ipv6.ko` therefore requires a mandatory teardown backport set.
- It still cannot provide VRF/End.DT46; it does not solve the modern-FRR gap.
- Its blast radius is not justified while A is link-feasible.

### 3.3 Why C is rejected for this phase

C is the only path to VRF/End.DT46 and a modern SRv6 stack, but it requires rebuilding
and flashing the vendor kernel image. The phase constraints prohibit firmware
installation and kernel replacement on hardware. C remains a future option only if the
project decides that VRF-aware SRv6 is a hard requirement.

## 4. Decision

**Select Strategy A for the next qualification phase.** The selection is *provisional*
and conditional on the gates in §5. It is not a production-readiness claim.

**Fallback:** if a §5 gate fails and the failure is caused by the module boundary rather
than by a fixable bug, select Strategy B with the mandatory `seg6.c` teardown/backport
set. If the requirement expands to VRF/End.DT46, C is the only viable path; A and B are
then insufficient by construction.

## 5. Conditions and gates

### 5.1 Engineering conditions

1. **No symbol hacks.** The two non-exported functions are carried as local, reviewed,
   source-equivalent shims, renamed (`srv6_validate_srh`, `srv6_route_input`) to avoid
   duplicate kernel symbols. No `kallsyms_lookup_name`, no address patching, no forced
   load, no ABI bypass.
2. **GPL-compatible module.** The module is GPL-2.0, uses only GPL-compatible exports,
   and carries the upstream copyright notices.
3. **Mandatory data-plane backports.** At minimum, carry in the module's data-plane
   copies: `bb986a50421a`, `0cb7498f234e`, `fbbc5bc2ab8c`,
   `ae68d93354e5`, `df8386d13ea2`, `7632fedb266d`, `5447f9708d9e`,
   `c0b98ac1cc10`, `a75d99f46bf2`, `8ae3f4067ba4`, `f967455fb2a5`,
   `44930446dde4`, `5838f10563d5`, plus an explicit decision on the dst-cache/ref
   fixes (`c3812651b522`, `92191dd10730`, `c71a192976de`, `c64a0727f9b1`,
   `f9c52a6ba978`). `bb986a50421a` and `0cb7498f234e` also affect the stock core;
   carrying them in the module does not fix the stock `setsockopt(IPV6_RTHDR)` path.
4. **Core-risk register.** The remaining `seg6.c` issues are recorded as residual risk for
   A, not silently claimed as fixed. This includes the `setsockopt(IPV6_RTHDR)` path to
   `seg6_validate_srh()` (`bb986a50421a`, `0cb7498f234e`), which is not gated by
   `CAP_NET_RAW` in 4.14.54, `2d959c75c27f` (`SEG6_ATTR_DST`, `CAP_NET_ADMIN`), and the
   2024 init/exit set. **If the threat model includes local unprivileged users, this
   residual is not acceptable and Strategy B is required** (B can patch the core).
   Otherwise the acceptance must be explicit in the qualification record.
5. **Netfilter decision.** Either backport `7a3f5b0de364` and its follow-ups, or document
   a compensating firewall design that does not rely on SRv6 netfilter hooks. This is a
   release blocker for any deployment that expects firewall enforcement of SRv6 traffic.
6. **FRR scope.** The first qualification targets table-based `uDT6` (`End.DT6` +
   `SEG6_LOCAL_TABLE`) only. `uDT46`, `uDT4`, VRF and uSID are explicitly out of scope
   until Strategy C.
7. **No VRF claim.** Do not advertise VRF-aware SRv6 or modern FRR VRF support.

### 5.2 Runtime gates (next phase)

1. Build an isolated x86_64 Linux 4.14.54 test kernel with the same relevant config
   (`IPV6=m`, `LWTUNNEL=y`, `DST_CACHE=y`, `IPV6_SEG6_LWTUNNEL=n`, `MODVERSIONS=n`,
   `MODULE_SIG=n`, `MODULE_UNLOAD=y`) and run the module in QEMU/KVM. If a compatible
   MIPS machine model is available, repeat there.
2. Load/unload with no routes: no warnings, no leaks, clean exit.
3. Load with routes: module refcount prevents unload; after route deletion, unload
   succeeds.
4. Route lifecycle: add/delete/replace `encap seg6` routes; `encap seg6local` SIDs for
   End, End.X, End.T, End.DX2, End.DX6, End.DX4, End.DT6, End.B6, End.B6.Encaps.
5. Netns isolation: create/delete netns with SRv6 routes; per-netns `tun_src`; no
   cross-namespace leakage; teardown under traffic.
6. RCU/refcount: stress packet processing while deleting routes; no use-after-free,
   no RCU stall.
7. Malformed input: short SRH, reduced SRH in netlink, `segments_left > first_segment`,
   bad TLVs, `segments_left == 0`, short nexthop attributes, cloned skb writes.
8. FRR 10.7.1: attempt table-based `uDT6`; record the exact failure or success for
   `uDT46`/VRF; do not claim VRF support.
9. If any gate fails, record it and fall back to B (with the teardown set) or stop.

### 5.3 Hardware gate (not this phase)

Only after the isolated gates pass and explicit authorization is given: install on the
ER-X, verify boot, module load, forwarding, rollback and unload. This ADR does not
authorize hardware work.

## 6. Consequences

**Positive**

- The vendor kernel and `ipv6.ko` remain untouched; failure is contained to an optional
  module.
- The project can ship data-plane SRv6 as a package, consistent with the existing vxlan
  module model.
- Data-plane security fixes can be backported without waiting for a vendor kernel.
- Rollback is a module unload/removal, not a firmware reflash.

**Negative**

- The module carries shims for two non-exported functions; these must be maintained and
  tested against the vendor source.
- The stock `seg6.c` core retains known issues; A cannot fix them.
- No VRF/End.DT46; modern FRR VRF deployments remain unsupported.
- No netfilter hooks unless explicitly backported.
- The module must be rebuilt if the target kernel/config changes; there is no
  `MODVERSIONS` safety net.

**Neutral**

- The module exports `seg6_do_srh_encap`/`seg6_do_srh_inline` (GPL) as the in-tree code
  does; no other stock module consumes them.
- The `SEG6` genl family remains the control plane; the module does not duplicate it.

## 7. Follow-up

1. Implement the hardened Strategy-A module and its tests (next phase).
2. Execute the isolated runtime gates.
3. Re-evaluate B only if a gate fails.
4. If VRF/End.DT46 becomes a requirement, open a separate Strategy-C feasibility phase;
   do not pretend A/B can satisfy it.
5. Keep the security gap report current as upstream fixes are backported.

## 8. References

- `docs/research/vendor-source-provenance.md`
- `docs/research/stock-capability-report.md`
- `docs/research/kernel-config-matrix.md`
- `docs/research/symbol-dependency-matrix.md`
- `docs/research/srv6-security-and-standards-gap.md`
- `manifests/target.json`, `manifests/artifacts.json`
- RFC 8754 (IPv6 Segment Routing Header)
- RFC 8986 (Segment Routing over IPv6 Network Programming)
