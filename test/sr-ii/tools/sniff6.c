/* SPDX-License-Identifier: GPL-2.0 */
/* Minimal static AF_PACKET SRH observer for the SR-II harness. */
#include <arpa/inet.h>
#include <errno.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <linux/ipv6.h>
#include <linux/seg6.h>
#include <net/if.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	struct sockaddr_ll sll = { .sll_family = AF_PACKET,
				   .sll_protocol = htons(ETH_P_ALL) };
	struct timeval tv = { .tv_sec = 5 };
	unsigned char buf[4096];
	int fd, ifindex, ret;
	socklen_t slen = sizeof(sll);

	if (argc != 2) {
		fprintf(stderr, "usage: %s IFACE\n", argv[0]);
		return 2;
	}
	ifindex = if_nametoindex(argv[1]);
	if (!ifindex) {
		perror("if_nametoindex");
		return 1;
	}
	sll.sll_ifindex = ifindex;
	fd = socket(AF_PACKET, SOCK_RAW, htons(ETH_P_ALL));
	if (fd < 0) {
		perror("socket");
		return 1;
	}
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	if (bind(fd, (struct sockaddr *)&sll, sizeof(sll)) < 0) {
		perror("bind");
		close(fd);
		return 1;
	}

	ret = recvfrom(fd, buf, sizeof(buf), 0, (struct sockaddr *)&sll, &slen);
	if (ret < 0) {
		perror("recvfrom");
		close(fd);
		return 1;
	}

	if (ret < (int)sizeof(struct ethhdr)) {
		fprintf(stderr, "short frame\n");
		close(fd);
		return 1;
	}
	{
		struct ethhdr *eth = (struct ethhdr *)buf;
		struct ipv6hdr *ip6;
		int off = sizeof(*eth), hlen;

		if (eth->h_proto != htons(ETH_P_IPV6)) {
			printf("SNIFF non-IPv6 ethertype 0x%04x\n", ntohs(eth->h_proto));
			close(fd);
			return 1;
		}
		if (ret < off + (int)sizeof(*ip6)) {
			fprintf(stderr, "short IPv6 frame\n");
			close(fd);
			return 1;
		}
		ip6 = (struct ipv6hdr *)(buf + off);
		printf("SNIFF_IPV6 nexthdr=%u payload_len=%u\n",
		       ip6->nexthdr, ntohs(ip6->payload_len));
		hlen = 40;
		while (ip6->nexthdr == IPPROTO_ROUTING && ret >= off + hlen + (int)sizeof(struct ipv6_sr_hdr)) {
			struct ipv6_sr_hdr *srh = (struct ipv6_sr_hdr *)(buf + off + hlen);
			int i, n = srh->first_segment + 1;

			printf("SNIFF_SRH type=%u hdrlen=%u first=%u segments_left=%u nseg=%d\n",
			       srh->type, srh->hdrlen, srh->first_segment,
			       srh->segments_left, n);
			for (i = 0; i < n && i < 8; i++) {
				char a[INET6_ADDRSTRLEN];
				inet_ntop(AF_INET6, &srh->segments[i], a, sizeof(a));
				printf("SNIFF_SEG[%d]=%s\n", i, a);
			}
			close(fd);
			return 0;
		}
		printf("SNIFF no SRH (nexthdr=%u)\n", ip6->nexthdr);
	}
	close(fd);
	return 1;
}
