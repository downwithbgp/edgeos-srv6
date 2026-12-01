#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H3 physical harness runner.
#
# Run on the EdgeOS router with the staged /tmp/h3 tree and root privileges,
# after the one module insertion and P1 checks.  It sets the reviewed
# environment, captures production invariants after every checkpoint, and
# executes the same harness that was rehearsed on Malta.  It does not insert
# or remove the module; the runbook performs those single operations.
set -u

export PATH=/tmp/h3/bin:/usr/sbin:/usr/bin:/sbin:/bin
H3_IP=${H3_IP:-/sbin/ip}
H3_TOOLS=${H3_TOOLS:-/tmp/h3/bin}
H3_LOG_DIR=${H3_LOG_DIR:-/tmp/h3/logs}
H3_MODULE=${H3_MODULE:-srv6_core}
H3_REQUIRE_STORAGE=${H3_REQUIRE_STORAGE:-1}
H3_MAX_SECONDS=${H3_MAX_SECONDS:-900}
# shellcheck disable=SC2016  # expanded by the harness's sh -c
H3_CHECKPOINT_HOOK=${H3_CHECKPOINT_HOOK:-'/tmp/h3/bin/capture-invariants.sh "checkpoint-${H3_CHECKPOINT}"'}
export H3_IP H3_TOOLS H3_LOG_DIR H3_MODULE H3_REQUIRE_STORAGE H3_MAX_SECONDS
export H3_CHECKPOINT_HOOK

exec sh /tmp/h3/h3-forwarding.sh
