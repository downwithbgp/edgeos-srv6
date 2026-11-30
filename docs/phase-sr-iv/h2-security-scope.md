# SR-IV H2 insertion-only security scope

Status: analysis complete. **No security waiver.** This record distinguishes temporary
module insertion from active SRv6 service deployment and assesses the stock-core residual
only for the limited insertion experiment.

## What insertion alone does

The module init calls `seg6_iptunnel_init()` and `seg6_local_init()`. Each registers one
lwtunnel encapsulation operation:

- `lwtunnel_encap_add_ops(&seg6_iptun_ops, LWTUNNEL_ENCAP_SEG6)`;
- `lwtunnel_encap_add_ops(&seg6_local_ops, LWTUNNEL_ENCAP_SEG6_LOCAL)`.

No `genl_register_family`, `register_pernet_subsys`, route creation, sysctl write,
netdevice registration or `MODULE_ALIAS`/autoload hook is present in the module. The
lifecycle suite independently verifies that insertion creates no routes and changes no
forwarding sysctls.

## Insertion-only impact matrix

| Question | Insertion-only answer | Evidence |
|---|---|---|
| Changes existing packet-processing paths? | **No** without configured SRv6 routes. The lwtunnel ops are registered but unreferenced. | `test/sr-iii/lifecycle.sh`, fresh KASAN/debug logs |
| Creates routes? | **No.** Zero routes are created at load. | lifecycle “insertion side effects” PASS |
| Changes interface sysctls? | **No.** Forwarding/accept_ra policy is unchanged. | lifecycle “insertion side effects” PASS |
| Registers additional userspace-accessible interfaces? | **No netdevice.** It adds two lwtunnel encap types that `NET_ADMIN` userspace can reference when installing routes. | module init source; rtnetlink control plane |
| Makes previously unreachable code externally reachable? | **No packet path** without a route. It makes the seg6/seg6local route encap types resolvable to privileged userspace. | module init source; no routes at load |
| Introduces automatic module loading or persistence? | **No.** The module is staged in RAM and loaded explicitly; it is not installed under `/lib/modules` and has no autoload alias. | candidate manifest; staging step |
| Changes stock IPv6 behavior without configured SRv6 routes? | **No observed change.** The stock `ipv6.ko` remains in place; no route or sysctl changes. | lifecycle insertion-side-effects check |

## Stock-core validator residual

The residual applies when SRv6 packets are processed: the stock 4.14.54 core retains its
post-release validation gaps, and the local module does not replace `ipv6.ko`. In an
insertion-only experiment there are no SRv6 routes, no SIDs and no SRv6 traffic, so the
validator path is **not exercised**. That is a scope limitation, not a waiver:

- the module still executes kernel code in the shared kernel at init/exit;
- a panic or deadlock could affect all production traffic;
- namespace isolation does not protect against shared-kernel faults;
- the residual remains **unwaived** for active SRv6 service.

## Security conclusion

Insertion-only is a bounded, lower-risk experiment than active SRv6 service. It is not a
production security approval. H2 still requires:

- the exact candidate hash and ABI identity;
- a verified recovery package and an independent local recovery path;
- a maintenance window and explicit H2 authorization;
- measurable abort criteria and normal unload only;
- acceptance that a shared-kernel fault may require physical recovery.

No HMAC, VRF, compressed-SID, FRR or active-service claim is made by this assessment.
