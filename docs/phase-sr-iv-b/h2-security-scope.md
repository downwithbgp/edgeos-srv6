# SR-IV-B H2 insertion-only security scope

Status: **PASS for the insertion-only model.** No production security waiver is granted.

## Experimental confirmation

The lifecycle insertion-side-effect test was extended and rerun on the debug kernel against
the frozen source:

| Check | Result |
|---|---|
| Module insertion created no routes | PASS |
| Module insertion changed no forwarding sysctls | PASS |
| Module insertion created no RPDB rules | PASS |
| Module insertion created no interfaces | PASS |
| Module insertion changed no `/etc` files | PASS |
| Module unloaded, refcount zero, kmemleak clean | PASS |
| Lifecycle suite | **21/21 PASS** |

Evidence: [`lifecycle-insertion.log`](../../manifests/sr-iv-b/evidence/lifecycle-insertion.log).
The test does not configure routes, SRv6 traffic, FRR or persistence.

## Registration inventory

The module init calls `seg6_iptunnel_init()` and `seg6_local_init()`. Each performs exactly
one `lwtunnel_encap_add_ops()` registration for `LWTUNNEL_ENCAP_SEG6` and
`LWTUNNEL_ENCAP_SEG6_LOCAL`. There is no `genl_register_family`, `register_pernet_subsys`,
netdevice registration, sysctl write, configuration write, `MODULE_ALIAS` or autoload hook.

## Exposure analysis

| Vector | Insertion-only effect | Assessment |
|---|---|---|
| Global LWT handler registration | Two global lwtunnel encap operations become resolvable. | No packet path until a route references them. |
| Privileged rtnetlink route construction | A user with `CAP_NET_ADMIN` can construct seg6/seg6local routes. | Deliberate control-plane capability; requires privileges and an explicit route. |
| Network namespaces / scoped capabilities | Route state is per-netns; the lwtunnel ops are global kernel code. | Namespace-scoped route construction; shared-kernel faults are not isolated. |
| Existing IPv6 packet-processing paths | No change without a configured route; the insertion test confirms no route/sysctl/interface change. | No new packet path at insertion. |
| Automatic module loading | No `MODULE_ALIAS`; the module is staged in RAM and loaded explicitly. | No autoload; not installed under `/lib/modules` in the H2 runbook. |
| Previously unreachable forwarding callbacks | The seg6/seg6local build/input/output callbacks become reachable only through a privileged route. | No route = no callback invocation. |

## Vendor residual versus new exposure

The stock 4.14.54 `seg6` core retains its post-release validator and extension-header gaps.
Insertion does not change or replace that core, and the validator path is not exercised
without SRv6 routes or traffic. The *new* exposure introduced by insertion is the privileged
ability to construct seg6/seg6local routes; that is the purpose of the eventual experiment,
not a property exercised by insertion alone. The vendor residual remains **unwaived** for
active SRv6 service.

## Recommendation for temporary insertion only

Temporary insertion is acceptable only under the bounded H2 runbook:

- one exact candidate (`25488f45...`), one insertion, one normal removal;
- no routes, no SRv6 traffic, no FRR, no persistent state, no autoload;
- an independent observer of production connectivity;
- recovery readiness and an independent local recovery path confirmed;
- explicit H2 authorization and a maintenance window;
- logs preserved privately before cleaning the router;
- no forced removal, no ABI bypass and no security waiver.

This is not a production security approval and does not authorize active SRv6 service.

## Limitations

- The experimental evidence is from a generic x86-64 QEMU debug kernel, not physical MT7621.
- The test does not exercise a non-init network namespace with `CAP_NET_ADMIN`; the exposure
  analysis for that case is static.
- Namespace isolation does not protect against shared-kernel faults.
