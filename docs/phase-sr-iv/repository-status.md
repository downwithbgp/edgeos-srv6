# SR-IV repository status

Status: **PASS — audited baseline published.**

## Official remote

| Item | Value |
|---|---|
| URL | `https://github.com/downwithbgp/edgeos-srv6` |
| Owner | `downwithbgp` (verified via the authenticated GitHub API and `gh auth status`) |
| Visibility | public |
| Default branch | `main` |
| Pre-publication refs | none (empty repository, created 2026-11-30T21:50:51Z) |
| Incompatible remote history | none |
| Force push used | no |
| Tags | 0 |
| Releases / packages | 0 |

The publication audit (`publication-audit.md`) passed before the first push. No history
was rewritten: every published commit is the same object as the local research commit.

## Published branches

| Branch | Published commit | Phase / role |
|---|---|---|
| `main` | `074e63bb876fd76dcecfbd586b012b2c82888a28` | SR-I accepted baseline |
| `sr-ii/hardened-standalone-module` | `a06f2a385590c11c42a2da83fb4727002e4b16c7` | SR-II hardened module |
| `sr-iii/gate-closure` | `978464ab0034f4994c247a858ce7e419096ddfc5` | SR-III gate closure |
| `sr-iii-b/gate-closure-execution` | `5eb1367b28a3397251ed8604a3f1c625aaaa4627` | SR-III-B exact build and candidates |
| `sr-iii-c/root-cause-and-qualification` | `16dcc1b74729ff6fb3859cadbf44e1286af06b78` | SR-III-C root causes plus SR-IV repository establishment |

The publication record commit that follows this table advances
`sr-iii-c/root-cause-and-qualification` by one fast-forward commit; the branch table records
the initial published head.

## Published-to-research mapping

Because no history was rewritten, the mapping is the identity on commit hashes. Phase
baselines remain directly reachable:

| Research milestone | Commit |
|---|---|
| SR-I baseline | `074e63bb876fd76dcecfbd586b012b2c82888a28` |
| SR-II final | `a06f2a385590c11c42a2da83fb4727002e4b16c7` |
| SR-III final | `978464ab0034f4994c247a858ce7e419096ddfc5` |
| SR-III-B final | `5eb1367b28a3397251ed8604a3f1c625aaaa4627` |
| SR-III-C baseline | `9ed597c780fdd3c58e13b0e260b1ec0f99fc4bb5` |
| SR-IV publication audit (A1) | `4ce799cae966d640f6d84a56775dd5d4c14c0056` |
| SR-IV repository structure (A2) | `d45e00b3c430541291ca3705c68fcb544f9ad247` |
| SR-IV CI (A4) | `16dcc1b74729ff6fb3859cadbf44e1286af06b78` |

## Verification after publication

- `git ls-remote origin` reported exactly the five branch heads above and no tags.
- `gh api repos/downwithbgp/edgeos-srv6/branches` matched the same five heads.
- `gh api .../tags` returned 0; `gh api .../releases` returned 0.
- The remote default branch remained `main`.

## Policy

- No force push, history rewrite, release, tag, package or binary distribution.
- Future phase work continues on a development branch and is published by fast-forward.
- Production data, private recovery material and credentials are never published.
