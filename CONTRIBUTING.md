# Contributing

This is a research and qualification repository. Contributions are welcome when they
improve correctness, evidence quality or safety. It is not a deployment project.

## In scope

- Standalone module correctness, hardening and lifecycle behaviour.
- Reproducible build, QEMU/Malta, interop and fault-injection harnesses.
- Evidence, manifests, provenance, publication safety and documentation.
- FRR management-plane and SID-programming investigation, without modifying external
  repositories.

## Out of scope

- Production installation instructions, prebuilt packages, release tags or binary
  distribution.
- EdgeOS configuration automation, persistent module loading or FRR service deployment.
- Vendor firmware or `ipv6.ko` replacement (Strategy B) without a new accepted ADR.
- Symbol-address hacks, forced module loading, ABI bypass or security waivers.
- Production router addresses, credentials, configuration backups, packet captures or
  recovery material in any commit, issue, log or pull request.
- Changes to `edgeos-vxlan`, `edgeos-ipv6-sadr` or other project repositories.

## Before you start

Read [`README.md`](README.md), [`SECURITY.md`](SECURITY.md) and the architecture records
in [`docs/architecture/`](docs/architecture/). For a design change, open an issue first
and state which qualification layer the change affects.

## Checks

```sh
make check
python3 scripts/ci/check-publication.py
```

`make check` validates manifests, Python/shell syntax and the publication audit. It does
not build kernels or boot QEMU. Heavier steps require a prepared vendor kernel tree,
Docker and the QEMU images; see `README.md` and the phase scripts. Do not commit fetched
firmware, kernel trees, built modules, root filesystems or logs from a production device.

## Evidence rules

- Record the command, input hashes, environment and output needed to reproduce a claim.
- Preserve raw evidence byte-for-byte; do not rewrite a log to make a test pass.
- Mark unexercised paths `NOT TESTED`; do not infer a pass from a build or a configuration
  parser accepting a command.
- Distinguish generic x86-64, Malta MIPS, exact vendor ABI build and physical MT7621.
- Remove production identifiers from public evidence; keep detailed sensitive findings in
  private storage.
- A test assertion must be counter-backed or packet-observed; avoid vacuous assertions.

## Style

- New source files declare an SPDX identifier: `GPL-2.0` for kernel-derived or test/build
  code, `MIT` for research automation and prose. Per-file identifiers govern.
- C follows the kernel style already used in `src/sr6/`.
- Shell scripts use `set -euo pipefail`; POSIX sh fixtures stay BusyBox-compatible.
- Python targets the standard library only unless a dependency is already in use.
- Documentation uses the existing phase/ADR structure and links to evidence.

## Commits

- Conventional commit prefixes (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
- One logical unit per commit; keep generated evidence with the claim it supports.
- No force push to published branches, no release tags, no binary artifacts.

## Licensing

By contributing, you agree that kernel-derived code is provided under `GPL-2.0` and
research automation/prose under `MIT`, consistent with the file's SPDX identifier and
[`LICENSE`](LICENSE). Do not contribute code whose license is incompatible with the file
it modifies.

## Security reports

Do not open a public issue for a vulnerability. Follow [`SECURITY.md`](SECURITY.md).
