# SR-III-C evidence

Raw serial logs are committed unchanged. Status vocabulary: `PASS`, `FAIL`,
`BLOCKED`, `NOT TESTED`.

| Log | Purpose | SHA-256 |
|---|---|---|
| `qemu-isolation-kasan.log` | corrected five-node isolation suite, KASAN legacy kernel | `21d326532eb9fd527db41fb56c07b6418f7c2fd6d34f757615a59eaa94fff49f` |
| `qemu-g6-repro.log` | independent three-node route-recovery reproduction | `68a2489e038399db17734232bbbf9911a70ea8c72ec6d9dfba7d4181b8d8fd22` |
| `malta-rtnl-probe.log` | MIPS raw RTM_NEWROUTE ACK and stored route, `dev lo` vs `dev eth0` | `854c2bc157ffd2fb9988ae193c492e353ba4e9f97cdf83a52cae3742ba74fb7f` |
| `qemu-probe-x86.log` | x86-64 4.14.54 raw probe for the same route promotion | `2c5bc258f4a0e95ee62531778bc5ebb25461777f288fac9e8d1bae1bc8e03ca1` |
| `host-x86-64-rtnl-probe.log` | x86-64 6.8 native probe (no loopback promotion) | `06caa25774e45dc82e4bd69cfb0032c9aacedfe548e373f10c0a9d81f6e5509c` |
| `malta-forwarding.log` | Malta forwarding/interop driver, 11/11 PASS | `466681936e6341f59c47da80fb215517c868e49da05b4490aeab6676e4e37bcf` |
| `qemu-malta-forwarding.log` | raw Malta serial log for the 11-test run; capture summaries are in `malta-forwarding.log` | `788ff82aaa0905e3aae147548db6e8d625afb57bb6abba69ab71d2f013d6f567` |
| `netfilter-raw.log` | raw SRH-less/extension/untrusted boundary driver, 15 PASS / 4 FAIL / 1 SKIP | `5a3546ae328138dfad5b28f9167e8f450104d8a37904225e04b74a1f5198b109` |
| `qemu-netfilter-raw.log` | raw netfilter-kernel serial log for the boundary run | `43e7af956f4df446cb8c77edf249f8bcdbfe35ccf5b0907f1c4bad4b949b91e9` |
| `lifecycle-kasan.log` | expanded lifecycle under KASAN, 18/18 | `8e7913f34fada48a5d254cbffd9de71ad044d3453aeb8176a7ddb1335002cfe9` |
| `lifecycle-lockdep-kmemleak.log` | expanded lifecycle under lockdep/RCU-debug/kmemleak, 18/18, kmemleak clean | `b5d5a2b1cc003d72b3606eeb527e4f73968579b5f558be328922b82895488b3a` |
| `qemu-lifecycle-kasan.log` | raw serial log for the KASAN lifecycle run | `308870bfdd6ff23180827fde0057c131bda8c87306906688c9c98894895b4d60` |
| `qemu-lifecycle-debug.log` | raw serial log for the lockdep/kmemleak lifecycle run | `a04a03798d3293c846587aa9dbfc7c74464fca93f4de0bc327cf979c6ae11ee7` |
| `qemu-malta-frr-8.log` | FRR probe with static-sids in zebra.conf: zebra "No such command" | `b80ba3a64855d6393ceff586236a4f100d686a393666845c620daf4056ef294b` |
| `qemu-malta-frr-9.log` | FRR probe with static-sids in staticd.conf: empty SID table, closed BE-client loop | `285e95200318fd37f08b3f8df248120485c2c7b31248dc22166334a22035a7d1` |

Inputs: KASAN kernel `.work/sr-iii/linux-kasan/arch/x86/boot/bzImage`; hardened
module `.work/sr-iii-b/module-kasan/srv6_core.ko` (built from the committed
source, SHA-256 `433e003b3ea5a4a05e1a6de5febbb070edab0133684eab35d7655cd4b7c5b1e5`);
initramfs `e4df3289652e46e67069585efeb528067418590497025dd15ebee26678b6d8be`
(isolation) and `b447ad1c67f9f26c6fa5501c14a9ae2bbae82870a8b1ff035e6556fb1c09e2a9`
(g6).
