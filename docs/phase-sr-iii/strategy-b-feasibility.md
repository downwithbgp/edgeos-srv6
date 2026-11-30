# Strategy B feasibility assessment (off-device)

Status: assessment only. No Strategy B deployment, module replacement or boot change was
performed.

## 1. What “Strategy B” would require

Strategy B would rebuild the vendor `ipv6.ko` from the EdgeOS 3.0.1 GPL tree with the
core fixes that Strategy A cannot reach. The minimum candidate change set is:

1. `net/ipv6/seg6.c`: early SRH length check, RFC 8754 reduced/non-reduced validation,
   `first_segment` bounds and `SEG6_ATTR_DST` length handling.
2. `net/ipv6/seg6_local.c`/`seg6_iptunnel.c`: the same data-plane backports already
   carried by the module, applied in-tree.
3. The SRv6 netfilter hook series (`7a3f5b0de364` and follow-ups) plus the required
   `NF_HOOK`/continuation integration in the core path.
4. Optional HMAC if `CONFIG_IPV6_SEG6_HMAC=y` is ever enabled; none of the current
   vendor config enables it.
5. Optional End.DT4/DT46/VRF only if Strategy C is separately authorized; not part of
   the minimum Strategy B scope.

## 2. ABI and build impact

- The vendor tree is already reproducible and the stock `ipv6.ko` is section-identical
  to a GPL rebuild (SR-I evidence).
- Rebuilding the core does not require new exported symbols for the module path, but it
  does change the `ipv6.ko` binary and its layout. Any out-of-tree SRv6 module must be
  rebuilt against the same tree and vermagic.
- The target uses `MODVERSIONS=n`; the stock vermagic must be preserved
  (`4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`). No symbol-address or force-load
  workaround is acceptable.
- The core replacement must be packaged and rolled back as a kernel module change, not
  as a firmware/bootloader change. That is outside SR-III’s authorization.
- The vendor image’s module signature policy is disabled; no signing change is required
  in this tree, but the deployment process is not assessed.

## 3. Risks

- Replacing `ipv6.ko` is a much larger blast radius than the standalone module: every
  IPv6 path shares the rebuilt binary.
- A core rebuild must reproduce the vendor compiler/ABI and pass the same lifecycle,
  forwarding, netfilter and stock-regression suites.
- The netfilter backport is not a single commit; missing follow-up fixes would create a
  false sense of security.
- The 4.14.54 core lacks newer SRv6 features; backporting hooks must not import
  incompatible VRF/uSID/DT46 semantics.

## 4. Conclusion

Strategy B is technically feasible off-device, but it is not a drop-in fallback and it
does not automatically resolve every stock-core or netfilter defect. It requires a
separate build, ABI, deployment and rollback qualification. No Strategy B artifact was
deployed or substituted for a physical-router module in this phase.
