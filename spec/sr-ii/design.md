# Phase SR-II design — hardened module and isolated qualification

## 1. Evidence discipline

- **Observed:** direct build/run output on an artifact or disposable guest.
- **Derived:** follows from observed facts and a stated rule.
- **Inferred:** reasoned but not executed; record the missing test.
- **BLOCKED:** the environment or a prerequisite prevented execution.
- **NOT TESTED:** not attempted in this phase.

No source inference is reported as runtime qualification.

## 2. Workstreams

### W1 — Module hardening

Copy the vendor `seg6_iptunnel.c` / `seg6_local.c` into `src/sr6/`, retain GPL
attribution, and apply the mandatory backports with per-fix comments and a ledger. Keep
the `seg6_validate_srh` / `ip6_route_input` shims local and renamed. Registration is
transactional: iptunnel init, local init, rollback on partial failure; exit unregisters
in reverse order. Module owner is `THIS_MODULE`; no stock `ipv6.ko` modifications.

### W2 — Patch ledger and shim review

For each upstream commit record: commit, component, issue, applicability, dependencies,
disposition, regression test, residual risk. Review the shims against 4.14.54 and later
fixes; document any deliberate divergence (notably the 4.14.54 multipath-hash semantics).

### W3 — Legacy environment A

Build x86-64 Linux 4.14.54 with `IPV6=m`, `IPV6_SEG6_LWTUNNEL=n`, `LWTUNNEL=y`,
`DST_CACHE=y`, `MODVERSIONS=n`, `MODULE_SIG=n`, `MODULE_UNLOAD=y`, `NET_NS=y`, veth and
frame-pointer unwinding. This is a semantic reference, not MIPS qualification. Boot under
QEMU/KVM with a purpose-built initramfs. Include an instrumented variant only when the
build is reliable.

### W4 — Contemporary environment B

Use a maintained kernel with native SRv6 and an independent peer. Prefer an isolated
guest with a known config; do not infer interoperability from the host alone. Record
kernel version and seg6 configuration.

### W5 — Test harness

Build reproducible multi-namespace topologies with veth pairs. Use a static UDP6
sender/receiver and packet capture fixtures. Establish negative controls on stock IPv6
before loading the module. Tests are driven by explicit shell steps with PASS/FAIL and
captured logs; no single-ping acceptance.

### W6 — Gate report

Produce G1–G12 with PASS/FAIL/BLOCKED/NOT TESTED and raw evidence. ADR-0002 selects A, B
or Stop based on the gates, not on the module loading successfully.

## 3. Security posture

- Honour the patch ledger; do not omit fixes silently.
- Keep stock-core residual risks separate from module-introduced risks.
- Do not add netfilter hooks unless the backport is reviewed and tested; otherwise record
  the enforcement gap and compensating controls.
- No hardware, firmware or production-router action.

## 4. Reproducibility

- All builds use committed source/config or public artifacts with hashes.
- Work directories are outside the committed tree (`.work/`, ignored).
- Every test records kernel config, module hash, command line, seed/iterations and result.
- Machine-readable manifests are generated/checked in `make check`.
