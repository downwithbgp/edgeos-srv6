# H6 limitations and non-claims

## Evidence scope

All H6 evidence is **implementation / off-device / emulated-configuration /
package-fixture**. The reconciler is exercised through a JSON configuration
source against a fake argv runtime and a temporary package root. No `sudo`,
`ip netns`, router access or physical installation is used.

## Non-claims

- No hardware forwarding, hardware offload or production throughput claim.
- No physical package installation, persistent router configuration or
  external SID exposure.
- No production security model, standards compliance or RFC 8200/8986
  conformance claim.
- No H5 saturation campaign, H7, merge, release or tag.
- No VRF, compressed SID, End.DT46, HMAC, FRR or dynamic SID allocation.
- No claim that the stock-core validator residual is waived.

## Residuals carried by name

- **SRH presence** is not expressible in the measured policy; an SRH-less
  packet to an authorized SID is accepted.
- **HBH subgates** were not re-run; no extension-header subgate claim is
  made.
- **Outer non-first-fragment** behavior was not qualified.
  `CONFIG_NF_DEFRAG_IPV6=m` reassembles before mangle, so a working
  fragment-drop claim is not made without a counter-backed test.
- The H4 test-only **`h4u0`** untrusted-interface drop has no H6 analogue.
- There is **no `LOCAL`/filter-INPUT chain**; local delivery to a router
  address is not part of the qualified profile.
- The H4 **rate limit** placement is reproduced, but the H6 rate limit is
  not hardware-qualified.

## Deferred verification

- The exact vendor API active-family method names are verified only by the
  minimum physical integration test in
  [`../../spec/h6/requirements.md`](../../spec/h6/requirements.md).
- The vendor boot hook that runs committed post-hooks is verified physically;
  no systemd assumption is made.
- The `/var/lib/edgeos-srv6/` state directory is assumed reboot-persistent.
- The package lifecycle is exercised in a temporary root, not by `dpkg` on an
  EdgeOS router.
- Firewall ownership, snapshot/rollback and module-reference handling are
  modeled; kernel forwarding and netfilter behavior on the ER-X are not
  claimed from the off-device runner.

## Safety boundary

H6 does not authorize a physical installation, a persistent router
configuration, an external SID exposure, a firmware change, a kernel change
or a production deployment.


## H6-P physical residuals

See [`../phase-h6-p/limitations.md`](../phase-h6-p/limitations.md): the
native package/CLI/forwarding path passed, but rate-limit enforcement failed
(`ipv6-route` is rejected as a match protocol), security negative controls and
extended lifecycle/upgrade/reboot qualification remain incomplete. No
production-readiness claim is made.
