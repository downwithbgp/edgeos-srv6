/* SPDX-License-Identifier: GPL-2.0 */
/*
 * SR-III-C raw IPv6/SRv6 packet injector for the restricted-boundary tests.
 *
 * Builds Ethernet + outer IPv6 (+ optional Hop-by-Hop/Destination Options
 * extension headers) + optional SRH + inner IPv6/UDP.  The UDP checksum is
 * computed so the inner packet is accepted by the guest stack.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

struct ip6hdr {
	uint32_t vtf;
	uint16_t plen;
	uint8_t nexthdr;
	uint8_t hlim;
	struct in6_addr saddr;
	struct in6_addr daddr;
} __attribute__((packed));

struct srh {
	uint8_t nexthdr;
	uint8_t hdrlen;
	uint8_t type;
	uint8_t segments_left;
	uint8_t first_segment;
	uint8_t flags;
	uint16_t tag;
	struct in6_addr segments[0];
} __attribute__((packed));

struct extopt {
	uint8_t nexthdr;
	uint8_t hdrlen;
	uint8_t pad[6];
} __attribute__((packed));

static unsigned char frame[4096];
static int frame_len;

static void die(const char *msg)
{
	perror(msg);
	exit(1);
}

static void set_mac(unsigned char *dst, const char *text)
{
	unsigned int b[6];

	if (sscanf(text, "%x:%x:%x:%x:%x:%x", &b[0], &b[1], &b[2],
		   &b[3], &b[4], &b[5]) != 6) {
		fprintf(stderr, "bad MAC: %s\n", text);
		exit(2);
	}
	for (int i = 0; i < 6; i++)
		dst[i] = (unsigned char)b[i];
}

static int iface_mac(int fd, const char *ifname, unsigned char *mac)
{
	struct ifreq ifr;

	memset(&ifr, 0, sizeof(ifr));
	strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
	if (ioctl(fd, SIOCGIFHWADDR, &ifr) < 0)
		return -1;
	memcpy(mac, ifr.ifr_hwaddr.sa_data, 6);
	return 0;
}

static unsigned long sum_bytes(const unsigned char *p, int len,
			       unsigned long sum)
{
	for (int i = 0; i < len; i += 2) {
		unsigned int word = p[i] << 8;

		if (i + 1 < len)
			word |= p[i + 1];
		sum += word;
	}
	return sum;
}

static unsigned short fold_sum(unsigned long sum)
{
	while (sum >> 16)
		sum = (sum & 0xffff) + (sum >> 16);
	return (unsigned short)~sum;
}

static void parse_segments(const char *text, struct in6_addr *segs, int *n)
{
	char *copy = strdup(text);
	char *tok;
	int i = 0;

	if (!copy)
		die("strdup");
	for (tok = strtok(copy, ","); tok && i < 8; tok = strtok(NULL, ",")) {
		if (inet_pton(AF_INET6, tok, &segs[i]) != 1) {
			fprintf(stderr, "bad segment: %s\n", tok);
			exit(2);
		}
		i++;
	}
	*n = i;
	free(copy);
}

int main(int argc, char **argv)
{
	const char *ifname = NULL, *dmac_text = "ff:ff:ff:ff:ff:ff";
	const char *outer_src = "2001:db8:10::1", *outer_dst = NULL;
	const char *inner_src = "2001:db8:10::1", *inner_dst = "2001:db8:100::1";
	const char *marker = "sr6inject", *seglist = NULL, *extlist = "";
	int outer_hlim = 64, inner_hlim = 64, sl = 0, port = 5600;
	int nsegs = 0, nexts = 0, use_srh = 0, i, off;
	struct in6_addr segs[8], osrc, odst, isrc, idst;
	int exts[4];
	unsigned char smac[6], dmac[6];
	struct sockaddr_ll sll;
	struct ip6hdr *oip, *iip;
	struct srh *srh;
	struct extopt *ext;
	unsigned char *udp;
	int udp_len;
	unsigned long sum;
	int fd, ifindex;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-i") && i + 1 < argc)
			ifname = argv[++i];
		else if (!strcmp(argv[i], "-D") && i + 1 < argc)
			dmac_text = argv[++i];
		else if (!strcmp(argv[i], "-s") && i + 1 < argc)
			outer_src = argv[++i];
		else if (!strcmp(argv[i], "-d") && i + 1 < argc)
			outer_dst = argv[++i];
		else if (!strcmp(argv[i], "-t") && i + 1 < argc)
			inner_src = argv[++i];
		else if (!strcmp(argv[i], "-u") && i + 1 < argc)
			inner_dst = argv[++i];
		else if (!strcmp(argv[i], "-p") && i + 1 < argc)
			port = atoi(argv[++i]);
		else if (!strcmp(argv[i], "-M") && i + 1 < argc)
			marker = argv[++i];
		else if (!strcmp(argv[i], "-r") && i + 1 < argc) {
			seglist = argv[++i];
			use_srh = 1;
		} else if (!strcmp(argv[i], "-l") && i + 1 < argc)
			sl = atoi(argv[++i]);
		else if (!strcmp(argv[i], "-x") && i + 1 < argc)
			extlist = argv[++i];
		else if (!strcmp(argv[i], "-H") && i + 1 < argc)
			outer_hlim = atoi(argv[++i]);
		else {
			fprintf(stderr,
				"usage: %s -i IFACE -d OUTER_DST [-D DMAC] "
				"[-s OUTER_SRC] [-r SEG[,SEG..] [-l SL]] "
				"[-x hbh,do] [-t INNER_SRC] [-u INNER_DST] "
				"[-p PORT] [-M MARKER]\n", argv[0]);
			return 2;
		}
	}
	if (!ifname || !outer_dst) {
		fprintf(stderr, "iface and outer destination required\n");
		return 2;
	}
	if (inet_pton(AF_INET6, outer_src, &osrc) != 1 ||
	    inet_pton(AF_INET6, outer_dst, &odst) != 1 ||
	    inet_pton(AF_INET6, inner_src, &isrc) != 1 ||
	    inet_pton(AF_INET6, inner_dst, &idst) != 1) {
		fprintf(stderr, "bad IPv6 address\n");
		return 2;
	}
	if (seglist)
		parse_segments(seglist, segs, &nsegs);
	/* Extension headers are inserted before the SRH (or before the inner
	 * IPv6 header when no SRH is present).
	 */
	{
		char *copy = strdup(extlist), *tok;

		if (!copy)
			die("strdup");
		for (tok = strtok(copy, ","); tok && nexts < 4;
		     tok = strtok(NULL, ",")) {
			if (!strcmp(tok, "hbh"))
				exts[nexts++] = 0;
			else if (!strcmp(tok, "do"))
				exts[nexts++] = 60;
			else {
				fprintf(stderr, "bad extension: %s\n", tok);
				return 2;
			}
		}
		free(copy);
	}

	fd = socket(AF_INET6, SOCK_DGRAM, 0);
	if (fd < 0)
		die("socket");
	if (iface_mac(fd, ifname, smac) < 0)
		die("iface mac");
	close(fd);
	set_mac(dmac, dmac_text);
	ifindex = if_nametoindex(ifname);
	if (!ifindex) {
		fprintf(stderr, "bad iface: %s\n", ifname);
		return 2;
	}

	udp_len = 8 + (int)strlen(marker);
	off = ETH_HLEN;
	oip = (struct ip6hdr *)(frame + off);
	off += sizeof(*oip);
	for (i = 0; i < nexts; i++) {
		ext = (struct extopt *)(frame + off);
		ext->nexthdr = (i + 1 < nexts) ? exts[i + 1] :
			       (use_srh ? 43 : 41);
		ext->hdrlen = 0;
		memset(ext->pad, 0x01, sizeof(ext->pad)); /* Pad1 NOPs */
		off += sizeof(*ext);
	}
	if (use_srh) {
		int srh_len = (int)sizeof(*srh) + nsegs * 16;

		srh = (struct srh *)(frame + off);
		srh->nexthdr = 41;
		srh->hdrlen = (uint8_t)(srh_len / 8 - 1);
		srh->type = 4;
		srh->segments_left = (uint8_t)sl;
		srh->first_segment = (uint8_t)(nsegs ? nsegs - 1 : 0);
		srh->flags = 0;
		srh->tag = 0;
		for (i = 0; i < nsegs; i++)
			srh->segments[i] = segs[i];
		off += srh_len;
	}
	iip = (struct ip6hdr *)(frame + off);
	off += sizeof(*iip);
	udp = frame + off;
	off += udp_len;
	frame_len = off;
	if (frame_len > (int)sizeof(frame)) {
		fprintf(stderr, "frame too large\n");
		return 2;
	}

	/* Ethernet */
	memset(frame, 0, ETH_HLEN);
	memcpy(frame, dmac, 6);
	memcpy(frame + 6, smac, 6);
	frame[12] = 0x86;
	frame[13] = 0xdd;

	/* Outer IPv6 */
	memset(oip, 0, sizeof(*oip));
	oip->vtf = htonl(0x60000000);
	oip->plen = htons((uint16_t)(frame_len - ETH_HLEN - sizeof(*oip)));
	oip->nexthdr = nexts ? ext[0].nexthdr : (use_srh ? 43 : 41);
	if (nexts)
		oip->nexthdr = (uint8_t)exts[0];
	oip->hlim = (uint8_t)outer_hlim;
	oip->saddr = osrc;
	oip->daddr = odst;
	if (nexts) {
		/* first extension header's nexthdr was set above */
		int eoff = ETH_HLEN + (int)sizeof(*oip);
		for (i = 0; i < nexts; i++) {
			struct extopt *e = (struct extopt *)(frame + eoff);

			e->nexthdr = (i + 1 < nexts) ? exts[i + 1] :
				     (use_srh ? 43 : 41);
			eoff += sizeof(*e);
		}
	}

	/* Inner IPv6 */
	memset(iip, 0, sizeof(*iip));
	iip->vtf = htonl(0x60000000);
	iip->plen = htons((uint16_t)udp_len);
	iip->nexthdr = 17;
	iip->hlim = (uint8_t)inner_hlim;
	iip->saddr = isrc;
	iip->daddr = idst;

	/* UDP */
	memset(udp, 0, udp_len);
	udp[0] = 0x9c; udp[1] = 0x40;      /* 40000 */
	udp[2] = (unsigned char)(port >> 8);
	udp[3] = (unsigned char)(port & 0xff);
	udp[4] = (unsigned char)(udp_len >> 8);
	udp[5] = (unsigned char)(udp_len & 0xff);
	memcpy(udp + 8, marker, strlen(marker));
	/* pseudo-header */
	{
		unsigned char pseudo[40];
		uint32_t ulen = htonl((uint32_t)udp_len);

		memset(pseudo, 0, sizeof(pseudo));
		memcpy(pseudo, &isrc, 16);
		memcpy(pseudo + 16, &idst, 16);
		memcpy(pseudo + 32, &ulen, 4);
		pseudo[39] = 17;
		sum = sum_bytes(pseudo, 40, 0);
		sum = sum_bytes(udp, udp_len, sum);
		{
			unsigned short c = fold_sum(sum);

			if (c == 0)
				c = 0xffff;
			udp[6] = (unsigned char)(c >> 8);
			udp[7] = (unsigned char)(c & 0xff);
		}
	}

	fd = socket(AF_PACKET, SOCK_RAW, htons(ETH_P_ALL));
	if (fd < 0)
		die("packet socket");
	memset(&sll, 0, sizeof(sll));
	sll.sll_family = AF_PACKET;
	sll.sll_ifindex = ifindex;
	sll.sll_halen = 6;
	memcpy(sll.sll_addr, dmac, 6);
	if (sendto(fd, frame, frame_len, 0, (struct sockaddr *)&sll,
		   sizeof(sll)) < 0)
		die("sendto");
	close(fd);
	printf("INJECTED iface=%s len=%d outer_dst=%s srh=%d exts=%d sl=%d "
	       "inner_dst=%s marker=%s\n",
	       ifname, frame_len, outer_dst, use_srh, nexts, sl, inner_dst,
	       marker);
	return 0;
}
