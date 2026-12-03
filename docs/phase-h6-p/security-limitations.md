# H6 security limitation register

Status: **SEPARATE SECURITY RECORD — NOT A WAIVER.** The stock-core SRH
validator residual remains unwaived. No public SID exposure or production
security readiness is claimed.

## Supported experimental security envelope

- Isolated laboratory underlay and locator; no ordinary production interfaces
  or public Internet exposure.
- Trusted experimental source/interface configured in the package; untrusted
  ingress/source and unauthorized SID/locator traffic are expected to be
  contained by the installed package boundary.
- Experimental service prefixes/tables only; production routing and firewall
  rules are not modified.
- Bounded offered packet rates; no saturation or malformed-packet testing on
  production interfaces.
- Malformed-packet and validator investigation only in disposable QEMU or
  isolated reference environments.

## Limitation register

| Item | Status | Evidence / limitation |
|---|---|---|
| Outer non-first fragments | **NOT_TESTED / not delivered** | The H6-P2 closure outer-fragment attempt was sent but not delivered; sender-fragmented inner datagrams were delivered and counted. No fragment-drop claim is made. |
| Hop-by-Hop extension headers | **NOT_TESTED as policy** | The closure HBH probe produced zero boundary/limiter counters; the packet was rejected before the package boundary. This is not proof of package-policy enforcement. |
| Native rejection versus package policy | **Discipline** | Kernel/tool rejection must not be counted as policy enforcement. The boundary/limiter counters and exact rule matches are the evidence; HBH and outer fragments are recorded as observations. |
| Locator containment | **PASS (measured)** | Unauthorized source/SID and remote-locator traffic hit the locator drop rules; h4u1 → h4u0 untrusted ingress hit the generic underlay rule. |
| Decoy service non-delivery | **H6-P3 (measured)** | The decoy namespace must not receive traffic addressed to the experimental service; see the H6-P3 result. |
| SRH-less authorized/unauthorized | **PASS (measured)** | Authorized SRH-less SID traffic was allowed and counted; an unauthorized SRH-less SID hit locator containment. SRH presence itself is not expressible in the measured policy. |
| Existing vendor INPUT policy | **Preserved** | Local non-SID delivery remains vendor INPUT; the closure probe left the SRv6 limiter unchanged. No additional INPUT chain is required for SID invocation. The H4 test-only h4u0 rule has no separate H6 analogue; the generic untrusted-ingress rule covered the h4u0 ingress. |
| Stock-core SRH validator residual | **UNWAIVED** | The stock validator residual remains. Supported containment (locator/SID boundary, no public exposure, experimental-only scope) reduces exposure but does not remove the residual. A separately qualified implementation change would be required; the frozen kernel is not modified and no waiver is granted. |
| Decoy/external SID exposure | **NOT_TESTED** | No SID was exposed externally or on an ordinary production interface. |

## Stock-core residual investigation

The supported containment path is the installed boundary plus locator/SID
scoping: unauthorized destinations and sources are dropped before a SID is
reachable, and SIDs are not exposed outside the isolated laboratory. That
containment does not turn the stock validator into a qualified implementation.
Removing the residual requires a separately qualified validator/implementation
change, which is outside this assignment; the frozen kernel is unchanged and
the residual remains unwaived.
