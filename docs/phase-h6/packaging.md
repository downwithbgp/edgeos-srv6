# H6 packaging

## Packages

| Package | Architecture | Contents |
|---|---|---|
| `edgeos-srv6-kmod` | `mipsel` | exact `srv6_core.ko` at `/lib/modules/4.14.54-UBNT/extra/` |
| `edgeos-srv6` | `all` | templates, `vyatta-srv6`, commit post-hook, docs |

`edgeos-srv6` declares
`Depends: edgeos-srv6-kmod (= ${binary:Version}), perl, iproute2,
vyatta-cfg-system`.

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

## Deterministic build

`scripts/h6/build-package.sh`:

- checks a clean tree and the exact module artifact;
- stages with normalized mtimes, sorted order and fixed permissions;
- uses `SOURCE_DATE_EPOCH` and deterministic `dpkg-deb --root-owner-group`;
- emits `manifests/h6/package.json` with package versions/architectures,
  hashes, sizes, module ABI/hash and the source commit.

`scripts/h6/validate-package.sh` extracts both packages into a temporary root
and exercises preinst/postinst/prerm/postrm with test-root overrides: hash/perm
checks, unsupported-platform refusal, no activation, upgrade preservation,
removal refusal while enabled and purge refusal with residue.

## Build and validate

```sh
scripts/h6/build-package.sh
scripts/h6/validate-package.sh
```

The package manifest is the public artifact record. Package installation and
persistent router configuration remain explicitly unauthorized.
