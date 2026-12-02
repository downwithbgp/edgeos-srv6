# EdgeOS ping6 compatibility

Status: **CORRECTED AND VERIFIED OFF-DEVICE.**

## 1. Established implementation

The physical ER-X root shell is `/bin/bash`. `type -a ping6` reports:

```
ping6 is aliased to `_vyatta_op_run ping6'
ping6 is /bin/ping6
```

`/bin/ping6` is a symlink to `/bin/ping`, `ping utility, iputils-s20161105`. The root
shell's alias parses the command as a Vyatta op-mode request and prints `Invalid command`
for the harness's `ping6 -c 3 -W 3 <destination>` before any packet is transmitted. The
absolute binary supports `-c`, `-W`, `-w` and `-I` and transmits normally:

```
/bin/ping6 -c 1 -W 3 ::1   -> 1 packets transmitted, 1 received
```

The H4-A failure was therefore an **invocation-path** failure, not an underlay failure.
The reverse H4-A direction and H4-B through H4-G demonstrated the underlay.

## 2. Corrected invocation and wrapper

`test/h4/h4-ping6` implements:

```
h4-ping6 IFACE DEST [COUNT] [BOUND]
```

- It invokes the absolute `H4_PING6` (default `/bin/ping6`), never the shell alias.
- It uses explicit `-I IFACE`, `-c COUNT`, `-W BOUND` and the destination.
- It bounds the whole process with the qualified external timeout. The EdgeOS BusyBox
  lacks `timeout`, so the static Malta BusyBox applet is staged as
  `$TOOLS/timeout`; the wrapper detects the BusyBox `-t` and coreutils forms using the
  same H3-qualified `sh -c 'exit 0'` probe (the BusyBox has no `true` applet either).
- It classifies `DELIVERED`, `NO_REPLY`, `PARTIAL`, `INVOCATION_FAILURE`, `TIMEOUT` and
  `COLLECTOR_FAILURE` with distinct exit statuses (0, 1, 1, 2, 3, 4).
- It prints the raw ping output and a stable `H4_PING6 <CLASS> ...` line; missing output
  is never treated as success.

`test/h4/h4-legacy.sh` exposes `ping6 IFACE DEST [COUNT] [BOUND]`; the driver's H4-A
check uses it, and the physical controller exposes the same command on the ER-X.

## 3. Exact-userspace staging

The H4 runtime stages the exact EdgeOS `/bin/ping` and `/bin/ping6` plus `libcap`,
`libidn`, `libnettle`, `libhogweed` and `libgmp`. The Malta `h4-init` reports
`H4_PING_VERSION ping utility, iputils-s20161105`; the physical controller verifies
`/bin/ping6 -V` and the staged runtime before insertion. The initramfs regression uses the
same iputils implementation, not the former BusyBox `ping6`.

## 4. Target-utility audit

| Utility | Target | Finding / correction |
|---|---|---|
| `ping6` | `/bin/ping6`, iputils-s20161105 | Alias `_vyatta_op_run ping6` rejects `-W`; absolute binary used |
| `timeout` | absent from EdgeOS BusyBox; static Malta BusyBox | Staged `$TOOLS/timeout`; `-t` detection |
| `true` | absent from Malta BusyBox | Detection uses `sh -c 'exit 0'` |
| `df` / `cut` | EdgeOS BusyBox applets | Staged exact EdgeOS BusyBox; Malta initramfs has no meaningful target storage and reports it `NOT_APPLICABLE` |
| `ip` | `/sbin/ip`, iproute2-ss171113 | Vendor binary retained |
| `ip6tables` | absent from vendor PATH | EdgeOS `xtables-multi` 1.4.21 staged |
| `ip6tables-save` / restore | `xtables-multi` symlinks | Staged |
| `sh` / `bash` | EdgeOS `/bin/sh` -> bash | Wrapper and harness are POSIX; the alias is bypassed |
| `sudo` | passwordless for `ubnt` | Persistent root shell via `sudo -n -i` |
| `insmod` / `rmmod` | EdgeOS kernel tools | One ordinary insertion/removal; never forced |
| `ps` / `awk` / `grep` / `sha256sum` / `tar` | EdgeOS userland | Audited; absolute or PATH-stable |

## 5. Verification

- `test/h4/test-h4-ping6.sh`: seven synthetic cases pass (delivered, no reply, partial,
  invocation failure, unreachable, timeout, missing binary).
- `scripts/h4/test_physical_session.py`: 14 parser/resource tests pass.
- The first and second clean full regressions record
  `H4_PING6 DELIVERED <id> transmitted=3 received=3`.
- The exact binary is exercised in the Malta system guest; the physical ER-X binary was
  inspected read-only at the exact shipped path.
