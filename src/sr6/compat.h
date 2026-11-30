/* SPDX-License-Identifier: GPL-2.0 */
#ifndef SR6_COMPAT_H
#define SR6_COMPAT_H

#include <linux/types.h>
#include <linux/skbuff.h>
#include <linux/ipv6.h>
#include <linux/seg6.h>

#ifndef IPPROTO_ETHERNET
#define IPPROTO_ETHERNET 143
#endif

bool srv6_validate_srh(struct ipv6_sr_hdr *srh, int len, bool reduced);
void srv6_route_input(struct sk_buff *skb);

#endif
