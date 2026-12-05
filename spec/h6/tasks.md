# H6 — implementation and qualification tasks (firewall-fidelity revision)

Status: **OFF-DEVICE QUALIFIED — PHYSICAL INSTALLATION DEFERRED.** H5
remains PARTIAL — MEASURED AND SAFETY-LIMITED. H2–H4 remain PASS. No
physical installation, persistent router configuration, external SID
exposure, H5 saturation, H7 or release is authorized.

## 1. Spec and review

- [x] Write `spec/h6/requirements.md`.
- [x] Write `spec/h6/design.md`.
- [x] Write this task list.
- [x] Run an independent review of the H6 spec and resolve blocking findings.
- [x] Record the reviewed spec HEAD in `docs/phase-h6/qualification.md`.

## 2. Native configuration model

- [ ] Create `templates/service/srv6/` node hierarchy:
  - [ ] root `service/srv6/node.def` with `end` and
        `commit:expression`; **no mutating `delete:` hook**;
  - [ ] `disabled` off switch that skips locator/SID/trust validation and
        performs a clean withdrawal;
  - [ ] `underlay <if>` and optional `underlay-local <addr>`;
  - [ ] `remote-locator <prefix>` (multi);
  - [ ] optional `tunnel-source` with global ownership/conflict rules;
  - [ ] `locator <name>/prefix`;
  - [ ] `segment-list <name>/segment`;
  - [ ] `route <prefix>/segment-list|table|device`;
  - [ ] `local-sid <sid>/behavior|table|nh6|device` (End.X and End.DT6
        require explicit device; End.DT6 device is the anchor);
  - [ ] `service-table <id>/route <prefix>/device|via`;
  - [ ] `trust interface <name>` (`type: ifname`), `trust source <prefix>`;
  - [ ] `rate-limit pps|burst`.
- [ ] Implement the `my_cli_shell_api` adapter with working/active reads,
      fail-closed diagnostics and verified active-family names.
- [ ] Implement `EdgeOS::SRV6::Config` normalization and parameter
      derivation:
      - [ ] underlay-local from config or the underlay interface address;
      - [ ] peers from trust sources; ingress from underlay + trust
            interfaces;
      - [ ] service prefixes/interfaces from service-table routes;
      - [ ] service-link from each service interface's global /64.
- [ ] Implement `EdgeOS::SRV6::Validate` for R2, gated on `disabled`.
- [ ] Implement unsupported-feature refusal and argv/no-shell execution with
      hostile-leaf and invalid-ifname rejection.
- [ ] Add unit tests for valid, invalid and `disabled` models.

Acceptance: valid examples normalize; invalid examples fail before mutation;
unsupported features rejected; hostile leaf never reaches a shell.

## 3. Lifecycle, ownership and security

- [ ] Implement `EdgeOS::SRV6::State` (state/journal/snapshots/residue/
      digest/locks; `/var/lib/edgeos-srv6` persistence assumption).
- [ ] Implement `EdgeOS::SRV6::Runner` with real argv execution and a
      test-injectable runner.
- [ ] Implement `EdgeOS::SRV6::Firewall`:
  - [ ] `EDGEOS-SRV6-BOUNDARY` (mangle PREROUTING) in the exact measured H4
        order: SID accepts, locator drops, remote-locator drop, underlay
        returns, service-egress accepts including multicast/link-local/
        derived link, service return, ND, source containment; optional
        head rate limit;
  - [ ] `EDGEOS-SRV6-INNER` (filter FORWARD) in the exact H4 order:
        real-ingress service accepts, local/remote locator accepts,
        underlay drop;
  - [ ] head jumps (`-I PREROUTING 1`, `-I FORWARD 1`) verified first;
  - [ ] exact jump/rule snapshot and reverse-order removal;
  - [ ] marker prefix `edgeos-srv6-owned`;
  - [ ] record the H4 `h4u0` deviation and no LOCAL chain.
- [ ] Implement `EdgeOS::SRV6::Reconcile`:
  - [ ] validate → plan → locks → snapshot → boundary/jumps → module →
        forwarding → verify → state;
  - [ ] idempotent no-op;
  - [ ] change/withdraw ordering;
  - [ ] partial rollback (forwarding first, firewall snapshot in forward
        order);
  - [ ] interrupted-journal recovery and immutable residue refusal;
  - [ ] module reference draining and non-forced removal;
  - [ ] optional tunsrc snapshot/restore and conflict refusal;
  - [ ] end-hook failure records committed-but-not-applied.
- [ ] Implement the commit post-hook
      (`/config/scripts/commit/post-hooks.d/90-edgeos-srv6`) that re-asserts
      the head jump/rules after every commit; document vendor boot/config
      hook verification. If the `service srv6` subtree is absent after a
      committed deletion, treat it as a withdrawal and do not resurrect
      forwarding; without a committed deletion, report
      committed-but-not-applied with residue.
- [ ] Emit the service rules per `service-table route` pair (prefix ↔
      device), not as a cross-product; insert the optional rate limit at the
      head; reject interface-role collisions.
- [ ] Clarify `withdraw` as a post-delete cleanup command that refuses while
      the config is enabled.
- [ ] Implement `vyatta-srv6` `validate-working`, `reconcile-working`,
      `reassert`, `reconcile-active`, `withdraw`, `status`, `version`, under
      the `vyattacfg`/config lock.
- [ ] Add failure-injection and jump/rule-ownership tests.

Acceptance: repeated apply no-op; withdrawal removes only owned state; a
forced failure restores the previous state; interrupted operations recover;
the head boundary is re-asserted after commit/boot; module never
force-removed.

## 4. Packaging

- [ ] Create `debian/` source packaging:
  - [ ] `edgeos-srv6-kmod` (`mipsel`, exact module, ABI metadata);
  - [ ] `edgeos-srv6` (`all`) with
        `Depends: edgeos-srv6-kmod (= ${binary:Version})`.
- [ ] Kmod `preinst`: firmware/board/kernel only.
- [ ] Kmod `postinst`: verify unpacked hash/size/`modinfo`/`vermagic`;
      quarantine/remove on mismatch without `depmod`; otherwise `depmod -a`
      and do not load.
- [ ] Config `preinst`: firmware/board/kernel/config-system.
- [ ] Config `postinst`: install files/post-hook; no activation/load.
- [ ] `prerm`:
  - [ ] `remove`/`deconfigure`: withdraw and refuse only while the config is
        enabled or owned state remains;
  - [ ] `upgrade`: no refusal/discard.
- [ ] `postrm`: preserve recovery on remove; on `remove`/`purge` remove the
      module file, and on `upgrade`/`abort-*` do nothing; purge only after a
      verified clean withdrawal.
- [ ] Implement `scripts/h6/build-package.sh`:
      clean-tree/exact-artifact checks, normalized mtimes/order/perms,
      `SOURCE_DATE_EPOCH`, `dpkg-buildpackage` or deterministic `dpkg-deb`,
      `manifests/h6/package.json` with hashes/ABI/version/commit.
- [ ] Implement `scripts/h6/validate-package.sh`:
      hash/perm checks, temp-root install/upgrade/remove, unsupported
      refusal, no activation, no autoload path.
- [ ] Add package lifecycle tests.

Acceptance: reproducible build; unsupported refused; install no activation;
removal refuses while enabled; upgrade preserves state; recovery preserved.

## 5. Operations, examples and documentation

- [x] Create `templates/op/show/srv6/` and `show srv6`
      status/routes/sids/segment-lists/firewall/module/config.
- [x] Add `--json` status and health/exit codes.
- [x] Add `examples/h6/` valid and invalid configurations.
- [x] Write `docs/phase-h6/architecture.md`, `configuration.md`, `security.md`,
      `packaging.md`, `operations.md`, `limitations.md`,
      `qualification.md`.
- [x] Register `docs/phase-h6/` in `scripts/ci/check-docs.py` and the
      publication audit; link from `docs/README.md` and `CHANGELOG.md`.
- [x] Add `manifests/h6/qualification.json` and the package manifest.
- [x] Carry residuals by name: SRH presence, SRH-less packet to authorized
      SID, HBH subgates, unqualified outer non-first-fragment, H4 `h4u0`
      deviation, no LOCAL chain.

Acceptance: read-only show commands; docs registered and sanitized.

## 6. Off-device qualification

- [x] Fake `my_cli_shell_api` (working/active/multi/tag, fail-closed
      diagnostics).
- [x] Fake argv runner with simulated route/SID/table/chain/module state.
- [x] Golden command graph against H4-qualified End/End.X/End.DT6 forms
      (including End.DT6 anchor).
- [x] Simulated forwarding model, labeled a model.
- [x] Tests:
  - [x] validation/invalid/`disabled`;
  - [x] idempotency;
  - [x] golden graph + SID forwarding model;
  - [x] change/withdrawal;
  - [x] firewall ownership/head jump/snapshot/unrelated preservation;
  - [x] partial rollback;
  - [x] interrupted recovery/immutable residue;
  - [x] module refs/non-forced removal;
  - [x] package install/upgrade/remove/refusal;
  - [x] hostile leaf;
  - [x] unrelated route/table/config preservation;
  - [x] docs registration/publication.
- [x] Add a counter-backed fragment test or label the fragment policy
      unverified.
- [x] Wire `python3 scripts/h6/test_h6.py` (or equivalent) into `make check`.
- [x] Record counts/evidence labels in `manifests/h6/qualification.json`.

Acceptance: unprivileged; no `sudo`/`ip netns`/router access; evidence labels
implementation/off-device/emulated-configuration/package-fixture.

## 7. Publication and decision gate

- [ ] Run `make check`, H6 suite, publication audit and applicable CI.
- [ ] Review full diff and package manifest.
- [ ] Commit logically separated changes; push without force to draft PR #1.
- [ ] Report exact HEAD, configuration model, package architecture, executed
      regression evidence, unresolved security requirements and the minimum
      necessary physical integration test.
- [ ] Stop before persistent physical installation or production activation.

## 8. Explicit non-tasks

- No H5 saturation campaign.
- No physical package installation or persistent router configuration.
- No new kernel candidate activation or external production SID exposure.
- No VRF, compressed SID, End.DT46, HMAC, FRR or dynamic SID allocation.
- No hardware/production-security/standards-compliance claim.
- No H7, merge, release or tag.
