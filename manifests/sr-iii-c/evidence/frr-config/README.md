# FRR 10.7.1 Malta probe provenance

`init` is the Malta guest probe: it loads the IPv6/module stack, starts zebra
and staticd with file logging, then queries the locator, SID table and kernel
routes. `zebra.conf` (locator only) and `staticd.conf` (uDT6/uN/uA static SIDs)
are the staticd-side configuration used for `qemu-malta-frr-9.log`.

`qemu-malta-frr-8.log` is the zebra-side placement: the same `static-sids`
block was added to `zebra.conf`. The exact rejected lines are in that log
(`EC 100663304 No such command`); the file was not preserved separately.
