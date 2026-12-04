# H7 minimal SRv6 receive-enablement requirement

Status: **SOURCE-LEVEL MINIMUM ESTABLISHED; PHYSICAL MATRIX EXECUTED ON
THE H7-P BASELINE (22/22 PASS).** The physical result is decisive for the
qualified out-of-tree module: it executes the local `End.DT6` action with
`all=0` and the ingress interface at 0, i.e. the module is **not** gated by
`seg6_enabled`; the installed FRR-domain boundary is the exposure control.
The in-kernel SRH path still follows the `min(all, ingress)` rule in §1.
The previous physical boundary campaign (26/26) set both knobs to 1; that
observation is historical and is not retroactively changed.

## 1. The in-kernel receive path

The vendor 4.14.54 kernel processes an IPv6 Segment Routing header only when
the packet is addressed to a local SID. The receive path is
`net/ipv6/exthdrs.c:ipv6_rthdr_rcv()` → `ipv6_srh_rcv()`:

```c
accept_seg6 = net->ipv6.devconf_all->seg6_enabled;
if (accept_seg6 > idev->cnf.seg6_enabled)
        accept_seg6 = idev->cnf.seg6_enabled;
if (!accept_seg6) {
        kfree_skb(skb);
        return -1;
}
```

The effective decision is therefore:

`accept = min(all.seg6_enabled, ingress_interface.seg6_enabled)`

For the **in-kernel** SRH receive path, both values must be 1. Setting only
one of them is not sufficient. The `default` knob is the value copied to
newly created interfaces; it is not consulted for an existing interface's
receive decision.

The qualified dataplane is an out-of-tree `srv6_core` module. Its local SID
actions can execute without going through this in-kernel gate. The Malta
4.14.54 legacy transport run is direct evidence: the guest's `all`
`seg6_enabled` default is 0, only `eth0`/`eth1` were set to 1, and local
`End` and `End.X` SIDs still processed and forwarded the test packets (see
[`legacy-transport.md`](legacy-transport.md)). Therefore the `all` value is
a property of the in-kernel path, not a proven requirement of the qualified
module.

## 2. Which forwarding behaviours need the gate

| Behaviour | Path | Receive gate needed? |
|---|---|---|
| Route-driven LWT encapsulation (`encap seg6 mode encap`) | `net/ipv6/seg6_iptunnel.c:seg6_output()` / `seg6_input()` | **No** — the transmit-side LWT path does not consult `seg6_enabled` |
| Ordinary IPv6 transit carrying an SRH, destination not local | IPv6 forward path; the packet is not `PACKET_HOST`, so local SRH processing is not invoked | **No** for the transit decision; the SRH is carried transparently |
| Native local SID receive (`End`, `End.X`, `End.DT6`) | in-kernel: `ipv6_rthdr_rcv()` → `ipv6_srh_rcv()`; qualified module: local SID action path | **Yes for the in-kernel path** — both `all` and the ingress interface; the qualified module can execute with the ingress interface alone (§3) |
| Route-driven decapsulation into a local table (`End.DT6`) | local SID action after the SRH receive gate | **Yes** — the SID is local, so the gate applies before the action |

This reconciles the earlier H4 reference result with the physical H7 result:

- H4's 0/0 matrix exercised route-driven LWT encapsulation and the Malta
  **reference-build** dataplane; it did not model the exact vendor module's
  local-SID receive gate. The H4 result remains valid for its recorded
  scope (transmit-side LWT and reference-build behaviour).
- The exact physical artifact on the ER-X delivered a local `End.DT6` SID
  when both knobs were 1. The H7 physical boundary campaign set both to 1,
  delivered a trusted packet, and restored the prior values; that is the
  measured physical evidence for the 1/1 case. It does not prove that both
  are individually necessary for the module.
- The 0/0, 0/1 and 1/0 cases for the **in-kernel** path are established by
  the kernel code above. The physical module's 1/0 and 0/1 cases were not
  measured; the Malta module evidence suggests 1/0 may be sufficient. The
  receive matrix that would isolate this was blocked by the production
  baseline change (see
  [`production-baseline-change.md`](production-baseline-change.md)).

## 3. Minimum scope

There are two distinct statements:

- **In-kernel SRH receive:** both `all=1` and the ingress interface `=1` are
  required by the `min()` rule above. No other interface needs to be
  enabled; `all=1` does not enable an interface whose per-interface value is
  0.
- **Qualified out-of-tree module:** the Malta evidence shows local `End` and
  `End.X` execute with only the ingress interface at 1 and `all` at its
  default 0. The exact physical module's minimum was not isolated: the H7
  physical boundary campaign set both to 1 as a conservative pair and
  delivered, but it did not test the 1/0 or 0/1 cases. The physical receive
  matrix that would isolate this was blocked by the production baseline
  change (see [`production-baseline-change.md`](production-baseline-change.md)).

The smallest defensible scope for the qualified module is therefore the
ingress interface write; do not add `all=1` unless the exact physical module
is shown to require it. The already-executed physical campaign used both as
a conservative pair, and that is not retroactively changed. The read-only
posture after the baseline change is `all=0`, `default=0`,
`vxlan900=0`, and no interface at 1; no receive exposure is currently
active.

## 3a. H7-P physical measurement (2026-12-04)

The matrix was executed on the accepted rolling baseline with the exact
qualified module (SHA-256 `25488f45…a32`, 19,452 bytes), the installed
FRR-domain boundary, one trusted source, one untrusted source, a no-SID
control, and exact sysctl restoration. Evidence:
[`../../manifests/h7/evidence/h9-seg6-receive-matrix.log`](../../manifests/h7/evidence/h9-seg6-receive-matrix.log).

| Case | `all` | ingress | Delivered |
|---|---|---|---|
| A | 0 | 0 | yes |
| B | 0 | 1 | yes |
| C | 1 | 0 | yes |
| D | 1 | 1 | yes |
| E (restored) | 0 | 0 | yes |

Controls: no delivery before the SID was installed; no delivery from the
untrusted source; production config hash unchanged; no module/route/chain
residual; `all`, `default` and ingress restored to 0/0/0.

**Finding.** The qualified out-of-tree module runs the local `End.DT6`
action without either `seg6_enabled` knob. The in-kernel `min()` rule is a
property of the vendor kernel path, not of the module. Therefore:

- `seg6_enabled` must not be treated as an off switch for the module's
  local SIDs; the protection boundary must be installed before the SID and
  removed only after it is withdrawn.
- The minimum for the module's classic `End.DT6` is **no sysctl write**.
  The conservative 1/1 pair used by the old boundary campaign remains a
  valid conservative posture but is not a requirement.
- The exact physical in-kernel path (without the module) was not isolated;
  the source-level `min()` rule and the historical 1/1 observation remain
  the evidence for that path.

## 4. Ordering and protection

The correct order is:

1. Install the experimental FRR-domain boundary (or native boundary) and
   verify it before any receive processing exists.
2. Load the qualified module.
3. Enable `all` and the ingress interface.
4. Install the local SID and forwarding state.
5. On teardown, remove the SID/forwarding first, then the boundary, then
   restore the exact sysctl values and unload the module.

The earlier physical boundary harness enabled the sysctls before installing
the boundary. The recorded 26/26 result is not retroactively changed, but
the ordering is a finding: for future runs, the boundary must precede the
sysctl enable. The receive matrix harness in
[`../../scripts/h7/seg6_receive_matrix.py`](../../scripts/h7/seg6_receive_matrix.py)
implements the corrected order and exact restoration; its physical execution
was blocked by the baseline change.

## 5. Security envelope

- Only the underlay interface is explicitly enabled; the global `all` value
  is a cap, not a per-interface enable.
- No unrelated production interface is enabled or reconfigured.
- The stock-core validator residual remains **unwaived**. This record does
  not claim that the vendor kernel's SRv6 receive path is free of other
  defects; it only states the minimum configuration needed for the
  qualified local-SID behavior.
- Reboot persistence of the sysctl values is not qualified. The H7 harness
  restores the captured values; it does not install a permanent sysctl
  configuration.

## 6. Exact restoration

The receive matrix captures `all`, `default` and the ingress interface
values before mutation and writes them back after teardown. The physical
boundary campaign captured and restored `all` and the underlay; it left
`default` unchanged. Any future physical run must capture all three and
verify the bytes after teardown.
