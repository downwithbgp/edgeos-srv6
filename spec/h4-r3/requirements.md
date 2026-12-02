# H4-R3 requirements

Status: **OFF-DEVICE REMEDIATION IN PROGRESS. NO PHYSICAL EXECUTION AUTHORIZED.**

## 1. Context

H4-R3 starts from the immutable physical execution HEAD
`585d064a20c2ff3f2acb39eede6b73742cdc79ae`. The physical H4 record remains **FAIL**:
H4-A failed one mandatory bidirectional ICMPv6 assertion because the physical harness
invoked `ping6 -c 3 -W 3` through the root shell's Vyatta alias, which rejected `-W` before
transmitting. H4-B through H4-G and teardown passed within their recorded scopes and are
not downgraded. The execution also continued past the H4-A failure, and `MemAvailable`
fell below the 96 MB starting floor.

This phase authorizes **off-device remediation and read-only investigation only**. No
physical mutation, second physical execution, kernel implementation change, transport
redesign, candidate substitution, security waiver, persistent installation, merge, release,
tag or H5 execution is authorized.

## 2. Requirements

### R1 — Freeze architecture and candidate

- Retain the macvlan/VXLAN architecture and the exact candidate
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes).
- No kernel implementation change, transport redesign or additional hardware acquisition.
- Preserve H2, H3, H4-R1, H4-R2 and the physical H4 evidence unchanged.

### R2 — EdgeOS userspace compatibility

- Establish the actual shipped `ping6` implementation and supported options. The result
  must distinguish the binary (`/bin/ping6 -> ping`, iputils-s20161105) from the root
  shell's Vyatta alias (`_vyatta_op_run ping6`) that rejected `-W`.
- Implement a bounded ICMPv6 invocation that bypasses the alias, preserves explicit
  interface/source selection and destination identity, and uses the qualified external
  timeout mechanism where required.
- Verify successful invocation, bounded process lifetime, actual Echo Request
  transmission, Echo Reply reception, correct exit status, and the distinction between
  invocation failure, timeout and packet-delivery failure.
- Rehearse with the exact shipped EdgeOS userspace binary or an equivalent faithful
  execution environment.
- Audit every physical-adapter command against the target utilities; do not assume
  contemporary Linux options.
- Correct the echoed-token and CRLF parsing defects and add regression tests.

### R3 — Mandatory checkpoint enforcement

- A mandatory checkpoint failure must prevent the next checkpoint from starting.
- Individual assertion failures must propagate to the checkpoint result.
- A failed checkpoint must prevent subsequent experimental forwarding activity.
- Collector failures and missing output must not be interpreted as success.
- Classified non-mandatory observations remain distinct from mandatory failures.
- Fail-closed teardown must still execute; retained protective boundaries must not be
  removed by generic cleanup.
- Inject a mandatory H4-A failure off-device and prove H4-B through H4-G are not executed.
- Repeat the applicable abort, preserve and failure-path drills.

### R4 — Physical memory investigation

- Analyze the existing physical evidence only; no new physical measurement may be invented.
- Establish, where the evidence permits: pre-staging baseline, pre-insertion,
  post-insertion, post-topology-setup, per-checkpoint minimum, post-process-termination,
  post-teardown and post-module-removal memory.
- Classify uncollected measurements as unavailable rather than reconstructing them.
- Reconcile the 96 MB starting floor with the committed H4 resource policy and determine
  whether the starting requirement, a runtime requirement, or both were violated.
- Attribute consumption to userspace, capture, tmpfs, namespaces/interfaces, routing and
  neighbor tables, slab, socket buffers and reclaimable page cache where the evidence
  permits.
- Do not claim a memory leak without evidence; do not drop caches, terminate unrelated
  workloads or change production settings.

### R5 — Qualification overhead

- Reduce unnecessary experimental resource consumption where the evidence justifies it:
  sequential collectors where appropriate, bounded capture sizes, streaming evidence to
  Jayne, prompt process termination, no duplicate staging, explicit process/resource
  ownership.
- Do not reduce mandatory coverage, packet-evidence quality or boundary enforcement.
- Do not modify the kernel module. Document measured improvements in the disposable
  reference environment.

### R6 — Resource policy

- Define separate explicit gates for starting conditions, pre-mutation readiness, runtime
  warning, runtime abort and post-teardown recovery.
- Use the existing approved thresholds (MemAvailable 96 MB, rootfs 100 MB, `/tmp` 64 MB,
  load < 6) unless a technically justified change is proposed for separate owner approval.
- Do not retrospectively redefine the failed run as compliant.
- Implement active enforcement: the next checkpoint cannot start when a gate is violated.
- Test violations through controlled injection in the disposable environment. Do not
  exhaust memory on the physical ER-X.

### R7 — Boundary observations

- Investigate the reference/physical differences for the two raw-injection cases,
  Destination Options and Hop-by-Hop.
- Record the exact transmitted packet, expected behavior, boundary rule and counter, actual
  disposition, callback execution where established, service delivery, reference behavior,
  physical behavior and security classification.
- Determine whether differences are implementation, injector, harness or genuine
  security-relevant discrepancies.
- Do not promote an observation to a security PASS without discriminating evidence. The
  stock-core validator residual remains unwaived.

### R8 — Full off-device regression

- Run the complete corrected H4 rehearsal twice from clean environments with all mandatory
  assertions passing.
- Revalidate EdgeOS command compatibility, checkpoint enforcement, resource-gate
  enforcement, receiver synchronization, exact firewall ownership, namespace-confined
  Jayne transport, production-policy preservation and the fail-closed teardown drills.
- Preserve the original physical failure and previous rehearsal evidence.
- Perform an independent review of the physical execution controller, resource
  requirements, evidence classification and cleanup; resolve blocking findings.

### R9 — Physical requalification package

- Determine whether the original contract permits a narrowly scoped supplemental physical
  test. If not, prepare one corrected full H4 execution.
- Do not splice unrelated results into a manufactured full PASS.
- Prefer a complete clean physical run demonstrating all mandatory checkpoints, resource
  gates and teardown requirements within one authorized execution.
- Produce a concise updated owner authorization package containing the exact execution
  commit, candidate identity, changes relative to the previous run, approved mutation
  manifest, starting/runtime resource requirements, abort behavior, remaining security
  limitations and required owner confirmations.
- No physical retry is authorized by this phase.

## 3. Repository and decision gate

- Commit logically separated corrections and evidence; update manifests, runbook and the
  authorization package.
- Preserve the original physical H4 FAIL verdict and immutable execution evidence.
- Run `make check`, the publication audit and applicable CI; push without force to draft
  PR #1.
- Report the corrected ping6 invocation/compatibility evidence, checkpoint-enforcement root
  cause, memory timeline/attribution, enforced thresholds, reference/physical boundary
  observations, regression results, independent-review findings, final HEAD and the revised
  authorization package.
- Stop at the renewed H4 owner authorization gate.
