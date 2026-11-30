// SPDX-License-Identifier: GPL-2.0
/*
 * Module entry/exit for the SRv6 feasibility probe.
 *
 * The in-tree seg6.c normally calls seg6_iptunnel_init() and
 * seg6_local_init() from seg6_init().  With CONFIG_IPV6_SEG6_LWTUNNEL=n
 * those calls are compiled out, so the out-of-tree module must make them
 * itself.  This is also the teardown shape the stock 4.14.54 seg6_exit()
 * lacks for seg6_local.
 */
#include <linux/module.h>
#include <net/seg6.h>

static int __init srv6_probe_init(void)
{
	int err;

	err = seg6_iptunnel_init();
	if (err)
		return err;

	err = seg6_local_init();
	if (err) {
		seg6_iptunnel_exit();
		return err;
	}

	return 0;
}

static void __exit srv6_probe_exit(void)
{
	seg6_local_exit();
	seg6_iptunnel_exit();
}

module_init(srv6_probe_init);
module_exit(srv6_probe_exit);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Off-device SRv6 data-plane feasibility probe");
