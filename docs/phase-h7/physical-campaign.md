# H7 physical qualification package

Status: **PREPARED — NOT EXECUTED.** Physical FRR activation requires one
campaign-level owner authorization. No vendor routing process was replaced,
no session with a production BGP peer was established, and no startup save or
reboot was performed.

This package is subordinate to
[`continuation.md`](continuation.md); it does not change any verdict.

## Scope

Bounded physical campaign on the isolated ER-X (frozen 0.1.8 package, kernel
artifact `25488f45…a32`, 19,452 bytes) with the qualified FRR 10.7.1 runtime
and an isolated BGP peer:

1. Native/FRR coexistence (H7-B subset) and ownership boundaries.
2. Dynamic locator reachability and SRv6 delivery (H7-C), including
   withdrawal/recovery.
3. Daemon restart and reconvergence (the off-device restart step remains an
   open FAIL).
4. Protection-before-reachability and stale-state behavior (H7-F subset).
5. Restoration to the exact production configuration and invariant comparison.

## Runtime and daemon set

- FRR 10.7.1 mipsel runtime (`/usr/lib/edgeos-frr/10.7.1`), the same build
  used in H7-A. Daemons: `mgmtd`, `zebra`, `staticd`, `bgpd` only.
- Private runtime prefix, config and run directories (never `/etc/frr` of the
  vendor).
- Resident memory budget: size the campaign to the ER-X RAM headroom measured
  in H5; the off-device runtime footprint is recorded in the campaign log
  before enabling FRR. Do not start FRR if headroom is below the approved
  envelope.
- Runtime socket/PID isolation under a dedicated run directory; no vendor
  daemon restart or replacement.

## Configuration ownership

- Vendor routing processes keep ownership of their tables and protocols.
- FRR owns only its own proto-196/186 routes and its own SIDs.
- The native reconciler owns proto 99; no foreign-route deletion.
- Protection (boundary/limiter) must exist before an FRR service SID becomes
  reachable; the H7-B finding requires an explicit foreign-SID allowlist or a
  separate FRR-domain boundary before exposure.

## Isolation

- Experimental BGP neighbor only; no production peers.
- Locator and service prefixes are documentation/experimental prefixes.
- No SID is exposed on a production interface or the public Internet.
- The stock-core SRH validator residual remains unwaived; malformed-packet
  work stays in disposable QEMU environments.

## Lifecycle and restoration

- Pre-campaign: exact package/binary identities, production config hash,
  package inventory, `/var/lib` backup, recovery access and observer
  baseline.
- During: every step logged; FRR runtime state captured before/after each
  step; abort leaves the vendor routing stack untouched.
- Post: disable/remove the FRR runtime, restore the production
  configuration, compare invariants, and verify no residual FRR state or
  hooks remain.

## Authorization boundary

One owner authorization covers the whole campaign (FRR activation, isolated
sessions, tests and restoration). It does not cover kernel replacement,
persistent production deployment, security waivers, startup saves or reboots
— those remain separate, explicit decisions.
