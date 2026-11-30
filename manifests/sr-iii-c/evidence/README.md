# SR-III-C evidence

Raw serial logs are committed unchanged. Status vocabulary: `PASS`, `FAIL`,
`BLOCKED`, `NOT TESTED`.

| Log | Purpose | SHA-256 |
|---|---|---|
| `qemu-isolation-kasan.log` | corrected five-node isolation suite, KASAN legacy kernel | `21d326532eb9fd527db41fb56c07b6418f7c2fd6d34f757615a59eaa94fff49f` |
| `qemu-g6-repro.log` | independent three-node route-recovery reproduction | `68a2489e038399db17734232bbbf9911a70ea8c72ec6d9dfba7d4181b8d8fd22` |

Inputs: KASAN kernel `.work/sr-iii/linux-kasan/arch/x86/boot/bzImage`; hardened
module `.work/sr-iii-b/module-kasan/srv6_core.ko` (built from the committed
source, SHA-256 `433e003b3ea5a4a05e1a6de5febbb070edab0133684eab35d7655cd4b7c5b1e5`);
initramfs `e4df3289652e46e67069585efeb528067418590497025dd15ebee26678b6d8be`
(isolation) and `b447ad1c67f9f26c6fa5501c14a9ae2bbae82870a8b1ff035e6556fb1c09e2a9`
(g6).
