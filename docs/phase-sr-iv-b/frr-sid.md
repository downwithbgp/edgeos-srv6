# SR-IV-B FRR SID programming and active forwarding

Status: **PASS.** A classic table-based End.DT6 SID was programmed end-to-end through
FRR 10.7.1 (vtysh/mgmtd -> zebra SID manager -> staticd -> ZAPI localsid -> kernel) in the
Malta 4.14.54 reference, anchored on the B2-qualified `sr0` dummy, and real traffic was
forwarded through the installed SID. No kernel VRF device and no VRF emulation were used.

## Runtime and configuration

The B1 FRR runtime (mgmtd, zebra, staticd, vtysh) was reused. The B2-qualified `sr0`
dummy was created before zebra started. The configuration was entered through the
integrated vtysh datastore:

```
segment-routing
 srv6
  locators
   locator srivb
    prefix 2001:db8:ffff::/48
  static-sids
   sid 2001:db8:ffff:10::/128 locator srivb behavior uDT6 vrf default
```

The locator is /48 (block 24, node 24, function 16 bits under the default uncompressed
model). The SID `2001:db8:ffff:10::` carries function 16 in the locator's function field.

## SID allocation and programming trace

Zebra's SID manager allocated the explicit function and notified the clients:

```
srv6_manager_get_sid_internal: getting SRv6 SID for ctx End.DT6 vrf_id 0 (default),
  sid_value=2001:db8:ffff:10::, locator_name=srivb
alloc_srv6_sid_func_explicit: allocated explicit SID function 16 from block 2001:d00::/24
get_srv6_sid_explicit: allocated explicit SRv6 SID function 16 for context End.DT6
srv6_manager_get_sid_internal: got new SRv6 SID for ctx End.DT6 vrf_id 0 (default):
  sid_value=2001:db8:ffff:10:: (func=16), notifying all clients
```

Staticd's SID view and the FRR RIB:

```
2001:db8:ffff:10::  End.DT6  VRF 'default'  static(0)  srivb  explicit
S>* 2001:db8:ffff:10::/128 [1/0] is directly connected, sr0,
    seg6local uDT6 table 254, weight 1
```

The kernel route installed by zebra is the netlink acknowledgment and carries the SID
action, table and anchor:

```
2001:db8:ffff:10::  encap seg6local action End.DT6 table main dev sr0
    proto 196 metric 20 pref medium
```

`ip -6 route get 2001:db8:ffff:10::` returns the same action, table `main` (254) and
`dev sr0`. The route type is `unicast`, not the loopback-promoted `unreachable`.

The staticd install path confirms the anchor selection: for End.DT6 it takes the default
VRF's table and loopback, then `zclient_send_localsid` replaces the loopback with the
hard-coded `sr0` interface (`DEFAULT_SRV6_IFNAME "sr0"`) because the Linux kernel does not
permit attaching SIDs to loopback. `sr0` is the B2-qualified dummy anchor. The test topology did not create a VRF device; the
installed SID uses the default VRF's main table (254), and no VRF semantics were emulated.

## Forwarding

A 128-byte UDP datagram was sent from a source namespace to `2001:db8:100::1`,
encapsulated to the FRR-installed SID `2001:db8:ffff:10::`. The SID route decapsulated it
and forwarded it through table `main` (a `2001:db8:100::1/128 dev out0` route) to the
destination namespace, which received it:

```
RECEIVED 128 bytes from 2001:db8:10::1 port 40651: frr-sid...
```

Withdrawal (`no sid 2001:db8:ffff:10::/128`) released the SID function and removed the
kernel route. The staticd logs a release-time `SRv6 SID ... not found` after the SID has
already been removed from its list; this is the benign release path, not an install
failure.

## Findings and limits

- **Flavor:** staticd's `uDT6` maps to `END_DT6_USID` and sends the NEXT_CSID flavor with
  the localsid. The 4.14 seg6local UAPI has no `SEG6_LOCAL_FLAVORS` attribute (the policy
  ends at `SEG6_LOCAL_OIF`), so the kernel ignores the flavor and installs the classic
  End.DT6 action. The FRR RIB displays `seg6local uDT6`; the kernel route has no flavor.
  This is a documented capability gap, and the installed behavior is exactly the classic
  table-based End.DT6 required here.
- **SID value constraint:** FRR's explicit-SID compose reconstructs the locator's 16-bit
  function field. A SID whose value sits in the argument bits (for example
  `2001:db8:ffff::10`, function 0) is not reproduced in the SID notification, so staticd's
  lookup misses and no SID is installed. A SID in the function field
  (`2001:db8:ffff:10::`, function 16) works. No local FRR patch was required for the
  classic End.DT6 goal; a patch would only be needed if a deployment must use
  argument-bit SIDs.
- No kernel `BUG:`, `Oops`, `WARNING:`, lockdep, refcount or use-after-free diagnostics
  were produced.

Evidence: [`manifests/sr-iv-b/evidence/frr-sid.log`](../../manifests/sr-iv-b/evidence/frr-sid.log).
Harness: [`scripts/sr-iv-b/run-malta-frr-sid.sh`](../../scripts/sr-iv-b/run-malta-frr-sid.sh),
[`test/sr-iv-b/frr-sid.sh`](../../test/sr-iv-b/frr-sid.sh),
[`test/sr-iv-b/frr-sid-init`](../../test/sr-iv-b/frr-sid-init). The B1 runtime root is
assembled by [`scripts/sr-iv-b/build-malta-frr-runtime.sh`](../../scripts/sr-iv-b/build-malta-frr-runtime.sh);
the B3 runner builds it if absent.

## Consequence

FRR management and SID programming are qualified for the legacy reference: the ordinary
static route (B1) and a table-based End.DT6 SID with the `sr0` anchor (B3) both work.
Active-forwarding eligibility remains separate from H2 insertion eligibility; B4 closes
the firewall gap tests.
