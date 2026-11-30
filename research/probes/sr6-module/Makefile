# SPDX-License-Identifier: GPL-2.0
#
# The build script copies the vendor seg6_iptunnel.c and seg6_local.c into
# this directory, applies the renamed-shim calls, and builds:
#
#   make -C "$KERNEL_TREE" M="$PWD" ARCH=mips \
#        CROSS_COMPILE=mipsel-linux-gnu- modules
#
obj-m += srv6_probe.o
srv6_probe-y := seg6_iptunnel.o seg6_local.o compat.o init.o
