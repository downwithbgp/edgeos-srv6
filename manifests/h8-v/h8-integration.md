# H8 integration status

> The candidate kernel boot and namespace PMTUD results below refer to the
> experimental full A+B series (`5e624fa5e`).  The A-only submission candidate
> has not been booted in this environment.  The two-site run remains
> NOT_EXECUTED.

## Result

- Candidate kernel booted: **yes** (Linux 7.4.0-rc5-g5e624fa5ecdf).
- H8 namespace PMTUD conditions: covered by the final selftest and
  **PASS** on the candidate (Conditions A/B, VRF, two-VRF association).
- H8 two-site Cilium/FRR application environment: **NOT_EXECUTED**.

## What was executed

A disposable QEMU VM was booted with the candidate kernel, a Docker-
capable Debian/Ubuntu userland, the host `evpn-frr-lab:10.7.1` and
`h8-app:1` images, and the H8 PMTUD lab script.  The Docker daemon started
correctly:

```
Server Version: 29.1.3
Storage Driver: overlay2
Cgroup Driver: cgroupfs
Cgroup Version: 2
Loaded image: evpn-frr-lab:10.7.1
Loaded image: h8-app:1
```

The first privileged container creation then failed in `runc`:

```
OCI runtime create failed: runc create failed: unable to start container
process: error during container init: unable to setup user: unsafe procfs
detected: openat2 fsmount:fscontext:proc/self/setgroups: no such file or
directory
```

This is a container-runtime/initramfs limitation (procfs/user-namespace
setup); the candidate kernel itself booted and its SRv6 paths were
qualified by the selftest.  No Cilium or FRR application run was
performed on the candidate kernel.

## What was not executed

- The two-site kind/Cilium BGP service fabric on the candidate kernel.
- FRR PMTUD transmission through the real Cilium data path on the
  candidate kernel.
- TCP/UDP application recovery, underlay MTU-change handling, red/blue
  service isolation and global-table fallback checks on the candidate
  kernel.

These are recorded as NOT_EXECUTED, not PASS.  The historical 1436-byte
mitigation is unchanged and no earlier failed test is reclassified.
