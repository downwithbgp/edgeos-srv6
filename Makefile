# SPDX-License-Identifier: MIT
SHELL := /bin/bash

.PHONY: check research audit

check:
	@python3 -m py_compile scripts/research/*.py
	@for f in scripts/research/*.sh scripts/sr-ii/*.sh test/sr-ii/*.sh; do bash -n "$$f"; done
	@python3 -m py_compile scripts/sr-ii/*.py
	@python3 -m py_compile scripts/sr-iii/*.py
	@python3 -m py_compile scripts/ci/*.py
	@python3 -m py_compile scripts/h3/*.py
	@python3 -m py_compile scripts/h4/*.py
	@for f in scripts/sr-iii/*.sh test/sr-iii/*.sh test/sr-iii/init test/sr-iii-malta/init; do bash -n "$$f"; done
	@for f in scripts/sr-iv-b/*.sh test/sr-iv-b/*.sh test/sr-iv-b/*-init; do bash -n "$$f"; done
	@for f in scripts/h3/*.sh test/h3/*.sh test/h3/h3-init; do bash -n "$$f"; done
	@for f in test/h4/*.sh test/h4/h4-init test/h4/h4-ping6; do bash -n "$$f"; done
	@for f in test/h5/*.sh; do bash -n "$$f"; done
	@python3 -m py_compile scripts/h5/*.py
	@python3 -m py_compile scripts/h6p2/*.py
	@python3 -m py_compile scripts/h6p3/*.py
	@python3 -m py_compile scripts/h7/*.py
	@python3 -m py_compile scripts/h7/helpers/*.py
	@python3 -m py_compile scripts/h8/*.py
	@bash -n test/h8-iii/*.sh
	@python3 test/h8-iv/test_pmtud_evidence.py
	@for f in scripts/h7/*.sh scripts/h7/scenarios/*.sh scripts/h7/helpers/*.sh; do bash -n "$$f"; done
	@python3 scripts/research/check-manifests.py
	@python3 scripts/sr-ii/check-sr-ii-manifests.py
	@python3 scripts/sr-iii/check-sr-iii-manifests.py
	@python3 scripts/sr-iii/check-sr-iii-c-manifests.py
	@python3 scripts/ci/check-sr-iv-manifests.py
	@python3 scripts/ci/check-sr-iv-b-manifests.py
	@python3 scripts/ci/check-h3-manifests.py
	@python3 scripts/ci/check-h4-manifests.py
	@python3 scripts/ci/check-h7-manifests.py
	@python3 scripts/ci/check-h8-manifests.py
	@python3 scripts/ci/check-h8-ii-manifests.py
	@python3 scripts/ci/check-h8-iii-manifests.py
	@python3 scripts/ci/check-release-manifests.py
	@sh test/h4/test-h4-ping6.sh
	@python3 scripts/h4/test_physical_session.py
	@python3 scripts/h4/test_checkpoint_contract.py
	@python3 scripts/h4/test_staging_budget.py
	@python3 scripts/h4/test_physical_lifecycle.py
	@python3 scripts/h4/test_assertion_accounting.py
	@python3 scripts/h5/test_h5_contract.py
	@python3 test/h6/test_h6.py
	@python3 test/h6/test_package.py
	@python3 test/h7/test_frr_boundary.py
	@python3 test/h7/test_physical_lock.py
	@python3 scripts/h3/test-compare-invariants.py
	@python3 scripts/ci/check-publication.py
	@python3 scripts/ci/check-licenses.py
	@python3 scripts/ci/check-docs.py
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck -x scripts/research/*.sh research/probes/sr6-module/*.sh scripts/h7/*.sh scripts/h7/scenarios/*.sh scripts/h7/helpers/*.sh 2>/dev/null || true; \
	fi
	@git diff --check
	@git diff --cached --check

audit:
	@python3 scripts/ci/check-publication.py

research:
	@echo "Set SR_I_KERNEL_TREE and (optionally) SR_I_GPL_ARCHIVE, then run:"
	@echo "  scripts/research/run-all.sh"
