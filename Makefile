# SPDX-License-Identifier: MIT
SHELL := /bin/bash

.PHONY: check research

check:
	@python3 -m py_compile scripts/research/*.py
	@for f in scripts/research/*.sh scripts/sr-ii/*.sh test/sr-ii/*.sh; do bash -n "$$f"; done
	@python3 -m py_compile scripts/sr-ii/*.py
	@python3 -m py_compile scripts/sr-iii/*.py
	@for f in scripts/sr-iii/*.sh test/sr-iii/*.sh test/sr-iii/init test/sr-iii-malta/init; do bash -n "$$f"; done
	@python3 scripts/research/check-manifests.py
	@python3 scripts/sr-ii/check-sr-ii-manifests.py
	@python3 scripts/sr-iii/check-sr-iii-manifests.py
	@python3 scripts/sr-iii/check-sr-iii-c-manifests.py
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck -x scripts/research/*.sh research/probes/sr6-module/*.sh 2>/dev/null || true; \
	fi
	@git diff --check
	@git diff --cached --check

research:
	@echo "Set SR_I_KERNEL_TREE and (optionally) SR_I_GPL_ARCHIVE, then run:"
	@echo "  scripts/research/run-all.sh"
