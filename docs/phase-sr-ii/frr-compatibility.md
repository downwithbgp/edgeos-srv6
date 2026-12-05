# SR-II FRRouting 10.7.1 compatibility

Status: source-level analysis only. No FRR runtime was built or attached to the guest in
this phase. G9 is **BLOCKED**.

## 1. F1 — netlink compatibility

Source-level contract (FRR 10.7.1):

| FRR behaviour | Zebra action | Attribute | 4.14.54 kernel |
|---|---|---|---|
| `uN` | End | none | supported |
| `uA` | End.X | `NH6` + `OIF` | NH6 required; OIF is silently ignored because `END_X.attrs` is NH6 only |
| `uDT6` | End.DT6 | `SEG6_LOCAL_TABLE` | table-based action supported |
| `uDT4` | End.DT4 | `SEG6_LOCAL_VRFTABLE` | action not implemented; attribute absent |
| `uDT46` | End.DT46 | `SEG6_LOCAL_VRFTABLE` | action and attribute absent |
| flavours/uSID | newer actions | newer attributes | absent |

The **silently ignored End.X OIF** is a compatibility defect, not a pass. Zebra may
believe it installed an interface-specific End.X while the kernel uses only NH6.

## 2. F2 — SID lifecycle

Not executed. The legacy guest did not include FRR. The module's own lifecycle tests show
that SID routes pin the module and that route deletion releases it, but this is not FRR
allocation/withdrawal/reconciliation.

## 3. F3 — protocol interoperability

Not executed. No BGP SRv6 service signalling, no modern Linux peer, and no compressed-SID
packet comparison. No EVPN/SRv6 claim is made.

## 4. Why blocked

- The available FRR artefacts are MIPS userspace packages; they cannot run in the x86
  guest without a separate cross-build.
- No FRR x86 build and no connected legacy/modern fabric were established in this phase.
- `uDT46`/VRF cannot work without a kernel rebuild (Strategy C).

## 5. Required next-phase work

1. Build or obtain FRR 10.7.1 for the x86 reference guest.
2. Capture Zebra's netlink messages and compare them with the kernel's accepted attributes.
3. Exercise `uN`, `uA` (documenting the OIF drop), and `uDT6`.
4. Reject `uDT4`, `uDT46` and VRF claims explicitly.
5. Only after a connected legacy/modern peer exists, attempt BGP SRv6 signalling and
   compressed-SID semantics.
