#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Fault injection: fail owned-chain creation, pass everything else through.
# Used to prove that forwarding never activates without the boundary.
case "$*" in
	*-N*EDGEOS-SRV6*) echo "injected protection failure" >&2; exit 1 ;;
esac
exec /sbin/ip6tables "$@"
