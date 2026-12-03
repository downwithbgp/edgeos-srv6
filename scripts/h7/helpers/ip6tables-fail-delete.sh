#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Fault injection: fail deletion/flush of owned chains, pass everything else.
# Used to prove that withdrawal removes forwarding before protection.
case "$*" in
	*-X*EDGEOS-SRV6*|*-D*EDGEOS-SRV6*|*-F*EDGEOS-SRV6*)
		echo "injected protection-removal failure" >&2; exit 1 ;;
esac
exec /sbin/ip6tables "$@"
