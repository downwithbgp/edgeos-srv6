/* SPDX-License-Identifier: GPL-2.0 */
/*
 * SR-III packet observer.  Captures one AF_PACKET frame at a time and prints
 * parseable outer IPv6/SRH, inner IPv6, transport and payload fields.
 *
 * This is deliberately independent of tcpdump: the QEMU initramfs is minimal
 * and the output is consumed by shell assertions.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <linux/ipv6.h>
/* Minimal UAPI SRH definition; the cross sysroot used for the MIPS build
 * does not ship linux/seg6.h.  Layout matches include/uapi/linux/seg6.h. */
struct ipv6_sr_hdr {
	unsigned char nexthdr;
	unsigned char hdrlen;
	unsigned char type;
	unsigned char segments_left;
	unsigned char first_segment;
	unsigned char flags;
	unsigned short tag;
	struct in6_addr segments[0];
};
#include <net/if.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static int count = 1;
static int timeout = 5;
static const char *marker;
static const char *want_iface;

static void print_addr(const char *tag, const struct in6_addr *a)
{
	char buf[INET6_ADDRSTRLEN];

	inet_ntop(AF_INET6, a, buf, sizeof(buf));
	printf("%s=%s", tag, buf);
}

static int has_marker(const unsigned char *p, int len)
{
	int mlen;

	if (!marker)
		return 1;
	mlen = (int)strlen(marker);
	for (int i = 0; i + mlen <= len; i++)
		if (!memcmp(p + i, marker, mlen))
			return 1;
	return 0;
}

static void parse_transport(const unsigned char *p, int len, const char *prefix,
			    int proto)
{
	if (proto == IPPROTO_UDP && len >= 8) {
		const unsigned char *u = p;
		printf(" %sUDP sport=%u dport=%u len=%u csum=0x%02x%02x",
		       prefix, (u[0] << 8) | u[1], (u[2] << 8) | u[3],
		       (u[4] << 8) | u[5], u[6], u[7]);
	} else if (proto == IPPROTO_TCP && len >= 20) {
		const unsigned char *t = p;
		printf(" %sTCP sport=%u dport=%u seq=%u ack=%u",
		       prefix, (t[0] << 8) | t[1], (t[2] << 8) | t[3],
		       (t[4] << 24) | (t[5] << 16) | (t[6] << 8) | t[7],
		       (t[8] << 24) | (t[9] << 16) | (t[10] << 8) | t[11]);
	} else if (proto == IPPROTO_ICMPV6 && len >= 4) {
		printf(" %sICMPV6 type=%u code=%u", prefix, p[0], p[1]);
	} else {
		printf(" %stransport_proto=%d payload_len=%d", prefix, proto, len);
	}
}

static void parse_ipv6(const unsigned char *p, int len, const char *prefix,
		       int allow_srh)
{
	const struct ipv6hdr *ip6;
	int off = (int)sizeof(*ip6);
	int plen;
	unsigned int tc, flow;

	if (len < off)
		return;
	ip6 = (const struct ipv6hdr *)p;
	plen = ntohs(ip6->payload_len);
	{
		u_int32_t first;

		memcpy(&first, p, sizeof(first));
		tc = (ntohl(first) >> 20) & 0xff;
		flow = ntohl(first) & 0xfffff;
	}
	printf("%sIPV6 ", prefix);
	print_addr("src", &ip6->saddr);
	printf(" ");
	print_addr("dst", &ip6->daddr);
	printf(" nexthdr=%u hlim=%u tc=%u flow=0x%05x plen=%d",
	       ip6->nexthdr, ip6->hop_limit, tc, flow, plen);

	if (allow_srh && ip6->nexthdr == IPPROTO_ROUTING && len >= off + (int)sizeof(struct ipv6_sr_hdr)) {
		const struct ipv6_sr_hdr *srh = (const struct ipv6_sr_hdr *)(p + off);
		int hdrlen = (srh->hdrlen + 1) << 3;
		int n = srh->first_segment + 1;
		int segs_off = off + (int)sizeof(*srh);
		int inner_off = off + hdrlen;

		if (n > 8)
			n = 8;
		printf(" SRH type=%u hdrlen=%u first=%u sl=%u tag=%u nseg=%d",
		       srh->type, srh->hdrlen, srh->first_segment,
		       srh->segments_left, ntohs(srh->tag), n);
		for (int i = 0; i < n; i++) {
			const struct in6_addr *s;

			if (segs_off + (int)sizeof(*s) > len)
				break;
			s = (const struct in6_addr *)(p + segs_off + i * (int)sizeof(*s));
			printf(" ");
			print_addr("seg", s);
		}
		if (srh->nexthdr == IPPROTO_IPV6 && inner_off < len) {
			printf("\n");
			parse_ipv6(p + inner_off, len - inner_off, "INNER_", 0);
		} else if (inner_off < len) {
			printf("\n");
			parse_transport(p + inner_off, len - inner_off, "INNER_",
					srh->nexthdr);
		}
	} else if (ip6->nexthdr == IPPROTO_IPV6 && len > off) {
		printf("\n");
		parse_ipv6(p + off, len - off, "INNER_", 0);
	} else if (ip6->nexthdr == IPPROTO_UDP ||
		   ip6->nexthdr == IPPROTO_TCP ||
		   ip6->nexthdr == IPPROTO_ICMPV6) {
		printf("\n");
		parse_transport(p + off, len - off, "INNER_", ip6->nexthdr);
	}
}

static int parse_frame(const unsigned char *buf, int len, const char *iface)
{
	const struct ethhdr *eth = (const struct ethhdr *)buf;
	int off = (int)sizeof(*eth);

	printf("FRAME iface=%s len=%d", iface, len);
	if (len < off) {
		printf(" TRUNCATED\n");
		return 0;
	}
	printf(" eth_proto=0x%04x\n", ntohs(eth->h_proto));
	if (eth->h_proto != htons(ETH_P_IPV6))
		return has_marker(buf, len);
	if (len < off + (int)sizeof(struct ipv6hdr))
		return 0;
	if (!has_marker(buf + off, len - off))
		return 0;
	parse_ipv6(buf + off, len - off, "OUTER_", 1);
	printf("\n");
	return 1;
}

int main(int argc, char **argv)
{
	struct sockaddr_ll sll = { .sll_family = AF_PACKET,
				   .sll_protocol = htons(ETH_P_ALL) };
	struct timeval tv;
	unsigned char buf[65536];
	int fd, ifindex, ret, matched = 0;

	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-i") && i + 1 < argc)
			want_iface = argv[++i];
		else if (!strcmp(argv[i], "-m") && i + 1 < argc)
			marker = argv[++i];
		else if (!strcmp(argv[i], "-t") && i + 1 < argc)
			timeout = atoi(argv[++i]);
		else if (!strcmp(argv[i], "-c") && i + 1 < argc)
			count = atoi(argv[++i]);
		else {
			fprintf(stderr, "usage: %s -i IFACE [-m MARKER] [-t SEC] [-c N]\n",
				argv[0]);
			return 2;
		}
	}
	if (!want_iface) {
		fprintf(stderr, "iface required\n");
		return 2;
	}
	ifindex = if_nametoindex(want_iface);
	if (!ifindex) {
		perror("if_nametoindex");
		return 2;
	}
	sll.sll_ifindex = ifindex;
	fd = socket(AF_PACKET, SOCK_RAW, htons(ETH_P_ALL));
	if (fd < 0) {
		perror("socket");
		return 2;
	}
	tv.tv_sec = timeout;
	tv.tv_usec = 0;
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	if (bind(fd, (struct sockaddr *)&sll, sizeof(sll)) < 0) {
		perror("bind");
		close(fd);
		return 2;
	}
	while (matched < count) {
		socklen_t slen = sizeof(sll);

		ret = recvfrom(fd, buf, sizeof(buf), 0,
			       (struct sockaddr *)&sll, &slen);
		if (ret < 0) {
			if (errno == EAGAIN || errno == EWOULDBLOCK)
				break;
			perror("recvfrom");
			close(fd);
			return 2;
		}
		if (parse_frame(buf, ret, want_iface))
			matched++;
	}
	close(fd);
	printf("SNIFF_RESULT matched=%d wanted=%d\n", matched, count);
	return matched == count ? 0 : 1;
}
