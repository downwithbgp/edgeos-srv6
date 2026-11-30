# SR-IV evidence

| File | Content |
|---|---|
| `lifecycle-kasan.log` | Fresh KASAN lifecycle rerun against the frozen source; 18/18, negative 2/2, no dmesg issues |
| `lifecycle-debug.log` | Fresh debug lifecycle rerun (lockdep/RCU/kmemleak); 18/18, negative 2/2, kmemleak clean |
| `fault-injection-debug.log` | Unsuccessful allocation-failure injection attempt; no failure triggered. The log also contains a transient 17/18 lifecycle timeout and a failed unload caused by harness-left route state; the clean lifecycle evidence is in the separate lifecycle logs. |
| `candidate-abi.txt` | Modinfo/readelf/import count for the frozen `25488f45...` artifact |
| `frr-mgmtd.txt` | Sanitized FRR runtime manifest lines showing `mgmtd` is shipped |

The firmware, configuration backup, production baseline and recovery material are **not**
in this directory. They are stored privately outside Git.
