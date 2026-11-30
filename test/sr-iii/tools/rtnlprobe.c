/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Minimal raw rtnetlink probe for the SR-III-C Malta End.DT6 diagnosis.
 *
 * It sends RTM_NEWROUTE for an IPv6 /128 SEG6LOCAL End.DT6 route, prints the
 * kernel NLMSG_ERROR acknowledgment, then dumps the route and prints the
 * stored rtm_type and RTA_CACHEINFO.rta_error.  This distinguishes a
 * successful RTM_NEWROUTE request from the route semantics the kernel stored.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <linux/lwtunnel.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
/* The cross sysroot lacks linux/seg6_local.h; the values are stable UAPI. */
enum {
	SEG6_LOCAL_UNSPEC,
	SEG6_LOCAL_ACTION,
	SEG6_LOCAL_SRH,
	SEG6_LOCAL_TABLE,
	SEG6_LOCAL_NH4,
	SEG6_LOCAL_NH6,
	SEG6_LOCAL_IIF,
	SEG6_LOCAL_OIF,
};
#define SEG6_LOCAL_ACTION_END_DT6 7
#ifndef LWTUNNEL_ENCAP_SEG6_LOCAL
#define LWTUNNEL_ENCAP_SEG6_LOCAL 7
#endif
#include <net/if.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define BUF_SIZE 8192

static int addattr_l(struct nlmsghdr *n, size_t maxlen, int type,
		     const void *data, size_t alen)
{
	size_t len = RTA_LENGTH(alen);
	size_t newlen = NLMSG_ALIGN(n->nlmsg_len) + RTA_ALIGN(len);
	struct rtattr *rta;

	if (newlen > maxlen)
		return -1;
	rta = (struct rtattr *)((char *)n + NLMSG_ALIGN(n->nlmsg_len));
	rta->rta_type = type;
	rta->rta_len = len;
	if (alen)
		memcpy(RTA_DATA(rta), data, alen);
	n->nlmsg_len = newlen;
	return 0;
}

static int addattr32(struct nlmsghdr *n, size_t maxlen, int type, __u32 data)
{
	return addattr_l(n, maxlen, type, &data, sizeof(data));
}

static struct rtattr *addattr_nest(struct nlmsghdr *n, size_t maxlen, int type)
{
	struct rtattr *nest =
		(struct rtattr *)((char *)n + NLMSG_ALIGN(n->nlmsg_len));

	if (addattr_l(n, maxlen, type, NULL, 0) < 0)
		return NULL;
	return nest;
}

static void addattr_nest_end(struct nlmsghdr *n, struct rtattr *nest)
{
	nest->rta_len = (char *)n + n->nlmsg_len - (char *)nest;
}

static int parse_sid(const char *text, struct in6_addr *sid)
{
	if (inet_pton(AF_INET6, text, sid) != 1) {
		fprintf(stderr, "bad IPv6 address: %s\n", text);
		return -1;
	}
	return 0;
}

static void build_route_req(char *buf, int ifindex, __u32 table,
			    const struct in6_addr *sid, int command)
{
	struct nlmsghdr *nlh = (struct nlmsghdr *)buf;
	struct rtmsg *rtm;
	__u16 encap_type = LWTUNNEL_ENCAP_SEG6_LOCAL;
	struct rtattr *nest;

	memset(buf, 0, BUF_SIZE);
	nlh->nlmsg_len = NLMSG_LENGTH(sizeof(*rtm));
	nlh->nlmsg_type = command;
	nlh->nlmsg_flags = NLM_F_REQUEST | NLM_F_ACK | NLM_F_CREATE | NLM_F_EXCL;
	nlh->nlmsg_seq = 1;
	rtm = NLMSG_DATA(nlh);
	rtm->rtm_family = AF_INET6;
	rtm->rtm_dst_len = 128;
	rtm->rtm_table = RT_TABLE_UNSPEC;
	rtm->rtm_protocol = RTPROT_STATIC;
	rtm->rtm_scope = RT_SCOPE_UNIVERSE;
	rtm->rtm_type = RTN_UNICAST;

	addattr_l(nlh, BUF_SIZE, RTA_DST, sid, sizeof(*sid));
	addattr32(nlh, BUF_SIZE, RTA_TABLE, table);
	addattr32(nlh, BUF_SIZE, RTA_OIF, (__u32)ifindex);
	addattr_l(nlh, BUF_SIZE, RTA_ENCAP_TYPE, &encap_type,
		  sizeof(encap_type));
	nest = addattr_nest(nlh, BUF_SIZE, RTA_ENCAP);
	addattr32(nlh, BUF_SIZE, SEG6_LOCAL_ACTION,
		  SEG6_LOCAL_ACTION_END_DT6);
	addattr32(nlh, BUF_SIZE, SEG6_LOCAL_TABLE, table);
	addattr_nest_end(nlh, nest);
}

static int send_and_ack(int fd, char *buf, int len)
{
	struct sockaddr_nl sa = { .nl_family = AF_NETLINK };
	char rbuf[BUF_SIZE];
	struct nlmsghdr *nlh;
	ssize_t ret;

	if (sendto(fd, buf, len, 0, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
		perror("sendto");
		return -1;
	}
	ret = recv(fd, rbuf, sizeof(rbuf), 0);
	if (ret < 0) {
		perror("recv ack");
		return -1;
	}
	for (nlh = (struct nlmsghdr *)rbuf; NLMSG_OK(nlh, (unsigned int)ret);
	     nlh = NLMSG_NEXT(nlh, ret)) {
		if (nlh->nlmsg_type == NLMSG_ERROR) {
			struct nlmsgerr *err = NLMSG_DATA(nlh);

			printf("ACK nlmsg_type=NLMSG_ERROR error=%d\n", err->error);
			return 0;
		}
	}
	printf("ACK missing NLMSG_ERROR\n");
	return -1;
}

static void dump_route(int fd, __u32 table, const struct in6_addr *sid)
{
	char buf[BUF_SIZE];
	char rbuf[BUF_SIZE];
	struct nlmsghdr *nlh = (struct nlmsghdr *)buf;
	struct rtmsg *rtm;
	struct sockaddr_nl sa = { .nl_family = AF_NETLINK };
	ssize_t ret;

	memset(buf, 0, sizeof(buf));
	nlh->nlmsg_len = NLMSG_LENGTH(sizeof(*rtm));
	nlh->nlmsg_type = RTM_GETROUTE;
	nlh->nlmsg_flags = NLM_F_REQUEST | NLM_F_DUMP;
	nlh->nlmsg_seq = 2;
	rtm = NLMSG_DATA(nlh);
	rtm->rtm_family = AF_INET6;
	rtm->rtm_table = RT_TABLE_UNSPEC;

	if (sendto(fd, buf, nlh->nlmsg_len, 0, (struct sockaddr *)&sa,
		   sizeof(sa)) < 0) {
		perror("send dump");
		return;
	}
	for (;;) {
		int len;

		ret = recv(fd, rbuf, sizeof(rbuf), 0);
		if (ret < 0)
			break;
		len = (int)ret;
		for (nlh = (struct nlmsghdr *)rbuf; NLMSG_OK(nlh, len);
		     nlh = NLMSG_NEXT(nlh, len)) {
			struct rtattr *rta;
			int attrlen;
			__u32 t;
			__u32 err = 0;
			int have_dst = 0, match = 0;
			__u32 encap_type = 0;
			struct rtattr *encap = NULL;

			if (nlh->nlmsg_type == NLMSG_DONE)
				return;
			if (nlh->nlmsg_type != RTM_NEWROUTE)
				continue;
			rtm = NLMSG_DATA(nlh);
			t = rtm->rtm_table;
			attrlen = nlh->nlmsg_len - NLMSG_LENGTH(sizeof(*rtm));
			rta = (struct rtattr *)((char *)rtm + NLMSG_ALIGN(
				sizeof(*rtm)));
			for (; RTA_OK(rta, attrlen); rta = RTA_NEXT(rta, attrlen)) {
				switch (rta->rta_type) {
				case RTA_DST:
					have_dst = 1;
					match = !memcmp(RTA_DATA(rta), sid,
							sizeof(*sid));
					break;
				case RTA_TABLE:
					t = *(__u32 *)RTA_DATA(rta);
					break;
				case RTA_ENCAP_TYPE:
					encap_type = *(__u16 *)RTA_DATA(rta);
					break;
				case RTA_ENCAP:
					encap = RTA_DATA(rta);
					break;
				case RTA_CACHEINFO: {
					struct rta_cacheinfo *ci = RTA_DATA(rta);

					err = ci->rta_error;
					break;
				}
				}
			}
			if (t != table || !have_dst || !match)
				continue;
			printf("DUMP table=%u dst_len=%u type=%u encap_type=%u "
			       "cacheinfo_error=%u encap=%s\n",
			       t, rtm->rtm_dst_len, rtm->rtm_type, encap_type,
			       err, encap ? "present" : "absent");
			if (encap) {
				int elen = ((struct rtattr *)encap)->rta_len -
					   RTA_LENGTH(0);
				struct rtattr *ea = (struct rtattr *)
					((char *)encap + RTA_LENGTH(0));

				for (; RTA_OK(ea, elen); ea = RTA_NEXT(ea, elen)) {
					if (ea->rta_type == SEG6_LOCAL_ACTION)
						printf("  action=%u\n",
						       *(__u32 *)RTA_DATA(ea));
					if (ea->rta_type == SEG6_LOCAL_TABLE)
						printf("  table=%u\n",
						       *(__u32 *)RTA_DATA(ea));
				}
			}
		}
	}
}

int main(int argc, char **argv)
{
	struct in6_addr sid;
	int fd, ifindex;
	__u32 table;
	char buf[BUF_SIZE];
	struct sockaddr_nl sa = { .nl_family = AF_NETLINK };

	if (argc != 5 || strcmp(argv[1], "add")) {
		fprintf(stderr, "usage: %s add IFACE TABLE SID\n", argv[0]);
		return 2;
	}
	ifindex = if_nametoindex(argv[2]);
	if (!ifindex) {
		fprintf(stderr, "bad interface: %s\n", argv[2]);
		return 2;
	}
	table = (__u32)strtoul(argv[3], NULL, 0);
	if (parse_sid(argv[4], &sid) < 0)
		return 2;

	fd = socket(AF_NETLINK, SOCK_RAW, NETLINK_ROUTE);
	if (fd < 0) {
		perror("socket");
		return 1;
	}
	if (bind(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
		perror("bind");
		return 1;
	}
	build_route_req(buf, ifindex, table, &sid, RTM_NEWROUTE);
	if (send_and_ack(fd, buf, ((struct nlmsghdr *)buf)->nlmsg_len) < 0)
		return 1;
	dump_route(fd, table, &sid);
	close(fd);
	return 0;
}
