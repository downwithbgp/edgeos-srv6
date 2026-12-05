# H6 packaging

## Packages

| Package | Architecture | Contents |
|---|---|---|
| `edgeos-srv6-kmod` | `mipsel` | exact `srv6_core.ko` at `/lib/modules/4.14.54-UBNT/extra/` |
| `edgeos-srv6` | `all` | templates, `vyatta-srv6`, commit post-hook, docs |

`edgeos-srv6` declares
`Depends: edgeos-srv6-kmod (= ${binary:Version}), perl, iproute2,
vyatta-cfg-system`.

The current userspace revision is **0.1.8** (H6-P2). The preserved physical
0.1.0 artifacts and manifest remain the rollback baseline; 0.1.1 through 0.1.7
were intermediate corrected-userspace builds. 0.1.6 was installed physically
and its commit-expression lifecycle was rejected: the post-hook read the
active configuration during the commit and withdrew the applied state. 0.1.7
restored the non-mutating commit expression and the `end:` apply, but the
active API returned a two-segment segment list as one space-separated quoted
token and the reconciler rejected it; 0.1.8 parses both vendor layouts. All
revisions contain the exact same kernel module artifact and hash; only the
userspace reconciler, templates and post-hook change. 0.1.2 additionally
fixes limit-chain teardown ordering, prefix host-bit canonicalization and
table-route health readback.

The module is an external build input: the builder verifies its exact size
19,452 bytes and SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
before staging.

## Lifecycle

`edgeos-srv6-kmod`:

- `preinst`: firmware, board and kernel identity only; refuses unsupported
  targets.
- `postinst`: verifies the unpacked module size/SHA-256/`modinfo`/`vermagic`;
  on mismatch removes/quarantines the file, does not run `depmod` and exits
  nonzero; otherwise runs `depmod -a` and does **not** load the module.
- `prerm`: on `remove`/`deconfigure`, refuses while `srv6_core` is loaded;
  never refuses or discards on `upgrade`.
- `postrm`: on `remove`/`purge`, removes the module file and preserves
  recovery state; on `upgrade`/`abort-*`, does nothing.

`edgeos-srv6`:

- `preinst`: firmware, board, kernel and configuration-API checks.
- `postinst`: installs files and the post-hook only; does not activate
  routes/SIDs or load the module.
- `prerm`: on `remove`/`deconfigure`, withdraws owned state and refuses only
  while the saved configuration is enabled or owned state remains; on
  `upgrade`, does not refuse or discard state.
- `postrm`: on `upgrade`/`abort-*`, does nothing; on `remove`, preserves
  `/var/lib/edgeos-srv6`; on `purge`, removes it only after a verified clean
  withdrawal.

No installation activates routes or SIDs. No `MODULE_ALIAS`/autoload path is
installed; the module is loaded only by the reconciler with `insmod`.

## Upgrade and rollback

- Build each revision with `EDGEOS_SRV6_VERSION=<version>`. The builder writes
  a per-revision manifest (`manifests/h6/package-<version>.json`) and the
  current-build `manifests/h6/package.json`.
- `dpkg -i` upgrade preserves `/var/lib/edgeos-srv6` and the active
  configuration. The 0.1.8 `commit:expression` validates only; the `end:`
  action applies the working config (a runtime failure fails `end` and rolls
  the owned state back); the post-hook runs `reconcile-working` in a session
  and `reconcile-active` outside one; an old plan
  version/digest causes a fresh apply that removes legacy marked rules
  (including the unsupported 0.1.0 `ipv6-route`/`hashlimit` rule) and installs
  the shared limiter.
- Supported rollback: withdraw owned state with the newer reconciler, install
  the preserved 0.1.0 pair with `dpkg -i --force-downgrade`, then reconcile
  the active configuration with the 0.1.0 helper. Configuration is not stored
  in the package.
- The config package pins `edgeos-srv6-kmod` to the identical version. Install
  the kmod first or pass both packages to one `dpkg` invocation; a mismatched
  dependency is rejected.
- Removal requires withdrawal before package removal. `postrm remove`
  preserves `/var/lib/edgeos-srv6`; `purge` refuses while owned state remains,
  then removes the state directory and leaves no templates, post-hook or
  binary.

## Deterministic build

`scripts/h6/build-package.sh`:

- checks a clean tree and the exact module artifact;
- stages with normalized mtimes, sorted order and fixed permissions;
- writes the requested `Version:` and the matching kmod dependency into the
  staged controls;
- uses `SOURCE_DATE_EPOCH` and deterministic gzip
  (`dpkg-deb --root-owner-group -Zgzip -z9`), required by EdgeOS dpkg;
- emits the per-revision manifest with package versions/architectures, hashes,
  sizes, module ABI/hash and the source commit.

`scripts/h6/validate-package.sh` extracts both packages into a temporary root
and exercises preinst/postinst/prerm/postrm with test-root overrides: hash/perm
checks, unsupported-platform refusal, no activation, upgrade preservation,
removal refusal while enabled and purge refusal with residue.

## Build and validate

```sh
EDGEOS_SRV6_VERSION=0.1.8 scripts/h6/build-package.sh
scripts/h6/validate-package.sh dist/h6
```

Build into an otherwise empty directory when validating a specific revision,
because the validator selects the first matching package name in the
directory. The package manifest is the public artifact record. Physical
installation and persistent router configuration remain explicitly
authorized only within the campaign that requests them.
