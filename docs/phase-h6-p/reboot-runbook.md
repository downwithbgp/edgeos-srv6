# H6-P reboot qualification runbook

Status: **NOT_TESTED.** Physical reboot and saved experimental startup
configuration remain unauthorized. This runbook is a separate gate.

## Preconditions

- Separate owner approval for a reboot window.
- Saved experimental `service srv6` configuration explicitly approved.
- Independent observer and wired recovery access present.
- Production configuration and invariants captured and compared.
- Exact packages, kernel candidate and execution HEAD recorded.
- Recovery tooling staged and tested; no pending package operation.

## Sequence

1. Save the experimental configuration only after approval; do not save a
   failed or partially applied configuration.
2. Capture pre-reboot invariants, configuration hash, package inventory,
   module/routing/firewall state and the observer baseline.
3. Reboot the router.
4. Verify vendor boot ordering: the configuration loader applies the saved
   subtree and runs the `end:` action and the commit post-hook. In 0.1.6 the
   `commit:expression` applies the working configuration before the commit
   succeeds, `end:` re-asserts the committed state, and the post-hook runs
   `reconcile-active`. On boot there is no configuration session; the loader
   must therefore enter through the active path. There is no installed boot
   unit; this path is vendor-dependent.
5. Verify the boundary chains and head jumps are re-asserted before any SID
   is reachable, the exact module loads, local SIDs and service-table routes
   return, and the `seg6_enabled` ownership/restore path is correct.
6. Re-run the functional End.DT6 and End.X/End.DT6 checks and the security
   negative controls.
7. Verify `/var/lib/edgeos-srv6` persistence and the post-hook state.
8. Remove the experimental startup configuration and all experiment-owned
   state; reboot again only if required by the approved plan.
9. Compare production invariants and confirm no residual package, module,
   chain, route or configuration.

## Failure handling

- If the boundary or forwarding is not restored, withdraw/remove the
  experiment and restore the private configuration.
- Do not force module removal or package operations.
- Preserve private evidence and report **NOT_TESTED/FAILED**, never PASS.
