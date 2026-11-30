# SR-III manifests

`gates.json` is the authoritative gate state. `artifacts.json` records the exact SR-III
kernel/module/initramfs and raw evidence hashes. `traceability.csv` maps requirements to
tests/evidence and status. `backports.csv` is the SR-III security ledger extract.

Gate statuses use only `PASS`, `FAIL`, `BLOCKED`, `NOT TESTED`. Sub-gates preserve the
distinction between the tested x86-64 scope and the unqualified Malta/MT7621,
interoperability and netfilter scopes.

The SR-II manifests under `manifests/sr-ii/` remain unchanged and are part of the
baseline evidence.
