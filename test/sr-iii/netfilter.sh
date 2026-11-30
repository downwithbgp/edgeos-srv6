#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III netfilter boundary suite.  This profile was not qualified in SR-III;
# the script records that fact rather than claiming traversal/enforcement.
set -u
. /test/lib.sh
NAME=netfilter
skip "SRv6 netfilter traversal/enforcement was not executed in SR-III"
result "$NAME"
