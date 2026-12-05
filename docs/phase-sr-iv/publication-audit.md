# SR-IV publication audit

Status: **PASS — publication approved as-is.** No history rewrite is required.

Audit performed at `86c0555`; re-run before the gate commit. Counts below are from that
rerun; the gate commit adds only the gate records. Scope: every object reachable from every local ref, every commit message,
and the tracked tree.

## 1. Method

- `python3 scripts/ci/check-publication.py` enumerates `git rev-list --objects --all`,
  reads every blob, and scans every commit body. It prints only rule names, paths, line
  numbers and masked digests; high-severity findings make it exit nonzero.
- Every non-documentation match was inspected in private storage outside Git. The detailed
  match inventory is not published.
- Manual checks covered deleted paths, tracked binaries, object sizes, branch/tag state,
  production tokens, licensing and upstream provenance.

## 2. Repository state at the final audit rerun

| Item | Value |
|---|---|
| Commits reachable from all refs | 27 |
| Branches | 5 (`main`, `sr-ii/...`, `sr-iii/...`, `sr-iii-b/...`, `sr-iii-c/...`) |
| Tags | 0 |
| Reachable objects | 600 (354 blobs, 219 trees) |
| Loose object store | 3.11 MiB |
| Largest blob | 671,723 bytes (`manifests/sr-iii/evidence/kernel-nf-build.log`) |
| Tracked binaries (`.ko`, `.o`, `.deb`, archives, images) | none |
| Deleted paths in history | none |

## 3. Findings and dispositions

| Category | Result | Disposition |
|---|---|---|
| Private keys, tokens, passwords, cloud credentials | **0** | none found |
| Non-documentation IPv4 addresses | **0** | only QEMU user-net `10.0.2.0/24`, TEST-NET `192.0.2.0/24`, loopback and reserved ranges appear |
| Non-documentation IPv6 addresses | **0** | only `2001:db8::/32`, link-local, deprecated site-local (QEMU-generated) and reserved ranges appear |
| Production addresses / topology | **0** | no production router address, BGP neighbor, VXLAN endpoint or policy table appears |
| Hardware serial numbers | **0** | one source-code identifier (`serial = socket`) is a false positive |
| Hardware MAC addresses | **0** | only QEMU default, locally administered or broadcast MACs appear |
| Third-party personal information | **0** | upstream Linux copyright contact addresses appear in copied headers and kernel logs; they are public copyright notices, not private data |
| Project-owner identity | accepted | Git author identity is the copyright holder publishing their own history |
| Machine identifiers | accepted | the non-unique build-host label `jayne` and build user token `vadim@jayne` appear in kernel/compiler evidence logs; no access path or production information |
| Official documentation example addresses | accepted (path-scoped) | Three UISP e50 recovery example addresses are accepted only in `spec/sr-iv-b/` and `docs/phase-sr-iv-b/`; they are documentation examples, not production addressing. The exact values are not repeated here. The publication checker's own allowlist path is also accepted. |
| Packet captures / raw production logs | **0** | no capture files are tracked |
| Configuration backups / recovery material | **0** | none tracked |

## 4. Licensing and redistribution

- Per-file SPDX inventory: 43 `GPL-2.0` files (41 SPDX identifiers plus the two copied Linux
  files with their original headers) and 16 `MIT` files. `LICENSES/` holds both full texts
  and `LICENSE` explains the split.
- No vendor firmware, vendor GPL archive, prebuilt module, FRR package or root filesystem is
  tracked. Fetch/build scripts retrieve public sources and verify hashes.
- Upstream provenance, hashes and external FRR component licences are recorded in
  [`provenance.md`](provenance.md).
- No file is relicensed by the repository-level summary.

## 5. Decision

Publication may proceed without rewriting SR-I through SR-III-C history. The published
branches are the audited local branches; the published-to-research commit mapping is
recorded in [`repository-status.md`](repository-status.md). No force push, release, tag or
binary distribution is used.

## 6. Re-run

```sh
python3 scripts/ci/check-publication.py
```

The check is part of `make check`. It is a point-in-time audit; CI re-runs it on every
change. A future finding must be resolved before merge, not suppressed.
