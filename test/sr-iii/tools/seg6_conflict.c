/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Test-only lwtunnel registration conflict helper.
 *
 * Loading this module with type=seg6 or type=seg6local reserves the chosen
 * lwtunnel encapsulation type.  A subsequent srv6_core load must fail
 * cleanly; for the seg6local conflict, srv6_core must roll back a successful
 * SEG6 registration.
 */
#include <linux/module.h>
#include <linux/lwtunnel.h>
#include <net/lwtunnel.h>

static unsigned int type = LWTUNNEL_ENCAP_SEG6_LOCAL;
module_param(type, uint, 0444);
MODULE_PARM_DESC(type, "lwtunnel type to reserve (5=SEG6, 7=SEG6_LOCAL)");

static const struct lwtunnel_encap_ops conflict_ops = {
	.owner = THIS_MODULE,
};

static int __init conflict_init(void)
{
	return lwtunnel_encap_add_ops(&conflict_ops, type);
}

static void __exit conflict_exit(void)
{
	lwtunnel_encap_del_ops(&conflict_ops, type);
}

module_init(conflict_init);
module_exit(conflict_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("SR-III lwtunnel conflict fixture");
