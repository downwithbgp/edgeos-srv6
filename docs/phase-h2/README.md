# H2 records

H2 was the physical temporary module qualification on the production ER-X. It was
authorized for one temporary insertion and one normal removal only, under the owner-confirmed
recovery readiness and maintenance window. It did not install SRv6 routes or SIDs, send
experimental SRv6 traffic, change sysctls, create namespaces or interfaces, activate or
configure FRR, change BGP, firewall or RPDB state, change VXLAN/SADR state, or persist the
module.

| Document | Status | Purpose |
|---|---|---|
| [`results.md`](results.md) | **PASS** | H2 execution, post-removal verification and classification |
| [`../spec/h2/requirements.md`](../../spec/h2/requirements.md) | accepted | H2 authorization, conditions and hard constraints |
| [`../manifests/h2/h2.json`](../../manifests/h2/h2.json) | PASS | Machine-readable H2 manifest |
| [`../manifests/h2/evidence/h2.log`](../../manifests/h2/evidence/h2.log) | PASS | Publication-safe H2 evidence log |

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>. The full private baseline,
insertion, observation, removal and post-removal logs remain outside the repository on
Jayne.
