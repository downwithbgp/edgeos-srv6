// SPDX-License-Identifier: GPL-2.0
/*
 * Standalone hardened SRv6 module for EdgeOS 3.0.1 / 4.14.54-UBNT.
 *
 * The vendor ipv6.ko exposes the SRv6 control plane (seg6.c) but not the
 * data plane.  seg6_iptunnel.c and seg6_local.c can be built as a separate
 * module, except for two functions that are global in ipv6.ko but not
 * exported:
 *
 *   - seg6_validate_srh()  (net/ipv6/seg6.c)
 *   - ip6_route_input()    (net/ipv6/route.c)
 *
 * This file carries source-equivalent local copies, renamed so that the
 * module does not define symbols with the same names as the kernel.  It is
 * research evidence, not a production module.  The copied bodies are from
 * Linux v4.14.54 as shipped in the vendor GPL source.
 */
#include <linux/types.h>
#include <linux/skbuff.h>
#include <linux/net.h>
#include <linux/icmpv6.h>
#include <net/ipv6.h>
#include <net/ip6_route.h>
#include <net/flow.h>
#include <net/flow_dissector.h>
#include <net/dst_metadata.h>
#include <net/ip_tunnels.h>
#include <net/addrconf.h>
#include <net/seg6.h>
#include <linux/seg6.h>

#include "compat.h"

bool srv6_validate_srh(struct ipv6_sr_hdr *srh, int len, bool reduced)
{
	unsigned int tlv_offset;
	int max_last_entry;
	int trailing;

	/* Backport a75d99f46bf2: reject before touching fixed fields. */
	if (len < sizeof(*srh))
		return false;

	if (srh->type != IPV6_SRCRT_TYPE_4)
		return false;

	if (((srh->hdrlen + 1) << 3) != len)
		return false;

	/* Backport 0cb7498f234e + bb986a50421a (RFC 8754 S09/S10/S11). */
	if (!reduced && srh->segments_left > srh->first_segment) {
		return false;
	} else {
		max_last_entry = (srh->hdrlen / 2) - 1;

		if (srh->first_segment > max_last_entry)
			return false;

		if (srh->segments_left > srh->first_segment + 1)
			return false;
	}

	tlv_offset = sizeof(*srh) + ((srh->first_segment + 1) << 4);

	trailing = len - tlv_offset;
	if (trailing < 0)
		return false;

	while (trailing) {
		struct sr6_tlv *tlv;
		unsigned int tlv_len;

		if (trailing < sizeof(*tlv))
			return false;

		tlv = (struct sr6_tlv *)((unsigned char *)srh + tlv_offset);
		tlv_len = sizeof(*tlv) + tlv->len;

		trailing -= tlv_len;
		if (trailing < 0)
			return false;

		tlv_offset += tlv_len;
	}

	return true;
}

static void srv6_multipath_l3_keys(const struct sk_buff *skb,
				   struct flow_keys *keys)
{
	const struct ipv6hdr *outer_iph = ipv6_hdr(skb);
	const struct ipv6hdr *key_iph = outer_iph;
	const struct ipv6hdr *inner_iph;
	const struct icmp6hdr *icmph;
	struct ipv6hdr _inner_iph;
	struct icmp6hdr _icmph;

	if (likely(outer_iph->nexthdr != IPPROTO_ICMPV6))
		goto out;

	icmph = skb_header_pointer(skb, skb_transport_offset(skb),
				   sizeof(_icmph), &_icmph);
	if (!icmph)
		goto out;

	if (icmph->icmp6_type != ICMPV6_DEST_UNREACH &&
	    icmph->icmp6_type != ICMPV6_PKT_TOOBIG &&
	    icmph->icmp6_type != ICMPV6_TIME_EXCEED &&
	    icmph->icmp6_type != ICMPV6_PARAMPROB)
		goto out;

	inner_iph = skb_header_pointer(skb,
				       skb_transport_offset(skb) + sizeof(*icmph),
				       sizeof(_inner_iph), &_inner_iph);
	if (!inner_iph)
		goto out;

	key_iph = inner_iph;
out:
	memset(keys, 0, sizeof(*keys));
	keys->control.addr_type = FLOW_DISSECTOR_KEY_IPV6_ADDRS;
	keys->addrs.v6addrs.src = key_iph->saddr;
	keys->addrs.v6addrs.dst = key_iph->daddr;
	keys->tags.flow_label = ip6_flowlabel(key_iph);
	keys->basic.ip_proto = key_iph->nexthdr;
}

/*
 * Direct copy of the 4.14.54 rt6_multipath_hash() helper.  This kernel
 * version has no multipath hash policy selection and no >> 1; newer kernels
 * add those.  Do not import newer semantics into this shim.
 */
static u32 srv6_rt6_multipath_hash(const struct flowi6 *fl6,
				   const struct sk_buff *skb)
{
	struct flow_keys hash_keys;

	if (skb) {
		srv6_multipath_l3_keys(skb, &hash_keys);
		return flow_hash_from_keys(&hash_keys);
	}

	return get_hash_from_flowi6(fl6);
}

void srv6_route_input(struct sk_buff *skb)
{
	const struct ipv6hdr *iph = ipv6_hdr(skb);
	struct net *net = dev_net(skb->dev);
	int flags = RT6_LOOKUP_F_HAS_SADDR;
	struct ip_tunnel_info *tun_info;
	struct flowi6 fl6 = {
		.flowi6_iif = skb->dev->ifindex,
		.daddr = iph->daddr,
		.saddr = iph->saddr,
		.flowlabel = ip6_flowinfo(iph),
		.flowi6_mark = skb->mark,
		.flowi6_proto = iph->nexthdr,
	};

	tun_info = skb_tunnel_info(skb);
	if (tun_info && !(tun_info->mode & IP_TUNNEL_INFO_TX))
		fl6.flowi6_tun_key.tun_id = tun_info->key.tun_id;
	if (unlikely(fl6.flowi6_proto == IPPROTO_ICMPV6))
		fl6.mp_hash = srv6_rt6_multipath_hash(&fl6, skb);
	skb_dst_drop(skb);
	skb_dst_set(skb, ip6_route_input_lookup(net, skb->dev, &fl6, flags));
}
