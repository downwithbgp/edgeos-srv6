# SR-IV evidence

| File | Content |
|---|---|
| `lifecycle-kasan.log` | Fresh KASAN lifecycle rerun against the frozen source; 18/18, negative 2/2, no dmesg issues |
| `lifecycle-debug.log` | Fresh debug lifecycle rerun (lockdep/RCU/kmemleak); 18/18, negative 2/2, kmemleak clean |
| `fault-injection-debug.log` | Unsuccessful allocation-failure injection attempt; no failure triggered, harness left route state and was not committed |

The firmware, configuration backup, production baseline and recovery material are **not**
in this directory. They are stored privately outside Git.
