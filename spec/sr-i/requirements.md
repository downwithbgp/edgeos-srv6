# Phase SR-I requirements — source-level feasibility and kernel ABI qualification

Status: research phase, architecture decision gate only. No production-router work.

## 1. Objective

Establish whether native, standards-based SRv6 can be added to EdgeOS 3.0.1 on the
MediaTek MT7621 (EdgeRouter X / ER-e50) **without replacing the vendor kernel image or
the vendor IPv6 module**, and record the evidence needed for an implementation-strategy
decision.

## 2. Target identity

| Item | Observed value |
|---|---|
| Platform | Ubiquiti EdgeRouter X (ER-e50), MediaTek MT7621 |
| Architecture | MIPS little-endian, MIPS32_R2 |
| Firmware | EdgeOS 3.0.1 build 5862409 (`v3.0.1.5862409.250924.1407`) |
| Kernel release | `4.14.54-UBNT` |
| Kernel build | 2025-09-24 14:13:28 UTC (module image 14:14:41 UTC) |
| Compiler | GCC 6.3.0 20170516 (Debian 6.3.0-18) |
| iproute2 | `ss171113` |
| Stock `ipv6.ko` SHA-256 | `0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9` |

## 3. Questions the phase must answer

1. Which vendor source revision, patch set and configuration correspond to the observed
   target, and how strongly is that correspondence evidenced?
2. What is the effective configuration of `IPV6`, `LWTUNNEL`, `IPV6_SEG6_LWTUNNEL`,
   `IPV6_SEG6_HMAC`, `NET_VRF`, `DST_CACHE`, `MODVERSIONS`, `MODULE_SIG`,
   `MODULE_UNLOAD` and related dependencies?
3. Do the vendor LWT/IPv6 implementations differ from upstream Linux v4.14.54 in ways
   that affect SRv6?
4. What is the stock exported-symbol inventory, and what is the complete dependency
   inventory of `seg6_iptunnel.c` and `seg6_local.c`?
5. Is Strategy A (independent GPL-compatible SRv6 module) actually linkable and
   operationally defensible against this ABI, or must the project fall back to
   Strategy B (reconstructed vendor `ipv6.ko` with SRv6 enabled) or Strategy C
   (rebuilt kernel image)?
6. What are the module ownership, reference-counting, route-lifecycle, RCU,
   namespace, initialization and teardown risks?
7. Which post-v4.14.54 SRv6 security/correctness fixes and RFC 8754 / RFC 8986
   features are missing, and which are reachable on this target?
8. What does modern FRR (10.7.1) require, especially for legacy table-based
   `End.DT6` versus VRF-aware `End.DT46` / `SEG6_LOCAL_VRFTABLE`?

## 4. Deliverables

- `docs/research/stock-capability-report.md`
- `docs/research/vendor-source-provenance.md`
- `docs/research/kernel-config-matrix.md`
- `docs/research/symbol-dependency-matrix.md`
- `docs/research/srv6-security-and-standards-gap.md`
- `docs/architecture/ADR-0001-srv6-implementation-strategy.md`
- Machine-readable target/artifact manifests under `manifests/`
- Reproducible off-device research scripts under `scripts/research/` and probes under
  `research/probes/`
- Proposed isolated qualification plan for the next phase

## 5. Hard constraints

- All engineering is off-device on Jayne.
- No additional production-router access; no production configuration changes.
- No kernel module loading, unloading or replacement on physical hardware.
- No firmware installation.
- No kernel symbol-address hacks, forced module loading or ABI-check bypasses.
- No changes to the existing `edgeos-vxlan` or `edgeos-ipv6-sadr` repositories.
- No implementation claim without reproducible evidence; no publication, release or
  remote repository creation.
- Stop at the architecture decision gate.

## 6. Acceptance criteria

1. Every factual claim is labelled **Observed**, **Derived**, **Inferred** or **Unknown**
   and points to a command, file hash or source location.
2. Stock `ipv6.ko` is compared byte-for-byte (section level) with a rebuild from the
   reconstructed source and configuration, or the failure to match is explained.
3. The exported-symbol inventory is reconstructed and checked against the stock kernel
   and stock `ipv6.ko`.
4. The two strategies are evaluated against concrete link results, lifecycle analysis
   and security gaps; the ADR states a decision and its conditions.
5. Research scripts can reproduce the evidence from public artifacts without touching a
   production router.
6. The phase does not install, load or modify anything on target hardware.
