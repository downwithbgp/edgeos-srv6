// SPDX-License-Identifier: GPL-2.0
/*
 * Task-targeted fault injection helper for the SR-IV-B allocation-failure
 * qualification. Uses the Linux 4.14 /proc/<pid>/fail-nth interface so the
 * Nth should_fail() call in this task fails, independently of global
 * failslab probability/times settings.
 *
 * Modes:
 *   --socket                 positive control (socketpair)
 *   --finit-module PATH N    set fail-nth N, then finit_module(PATH)
 *   --route N                set fail-nth N, then add a seg6local End.DT6 route
 */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/lwtunnel.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <net/if.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <unistd.h>

#ifndef SYS_finit_module
#define SYS_finit_module 313
#endif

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

#define BUF_SIZE 8192
#define ROUTE_TABLE 4242u

static int fail_fd = -1;

static int open_fail_nth(void)
{
	char path[128];

	snprintf(path, sizeof(path), "/proc/self/task/%ld/fail-nth",
		 (long)syscall(SYS_gettid));
	fail_fd = open(path, O_RDWR);
	if (fail_fd < 0) {
		fprintf(stderr, "open %s: %s\n", path, strerror(errno));
		return -1;
	}
	return 0;
}

static int arm_fail_nth(int n)
{
	char buf[32];
	int len = snprintf(buf, sizeof(buf), "%d", n);

	if (write(fail_fd, buf, len) != len)
		return -1;
	return 0;
}

static int read_fail_nth(void)
{
	char buf[32] = {0};

	if (pread(fail_fd, buf, sizeof(buf) - 1, 0) <= 0)
		return -1;
	return atoi(buf);
}

static int reset_fail_nth(void)
{
	return arm_fail_nth(0);
}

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

static void build_route_req(char *buf, int ifindex, __u32 table,
			    const struct in6_addr *sid)
{
	struct nlmsghdr *nlh = (struct nlmsghdr *)buf;
	struct rtmsg *rtm;
	__u16 encap_type = LWTUNNEL_ENCAP_SEG6_LOCAL;
	struct rtattr *nest;

	memset(buf, 0, BUF_SIZE);
	nlh->nlmsg_len = NLMSG_LENGTH(sizeof(*rtm));
	nlh->nlmsg_type = RTM_NEWROUTE;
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

static int mode_socket(void)
{
	int injected = 0;

	for (int n = 1; n <= 64; n++) {
		int fds[2] = {-1, -1};
		int res, err, status;

		if (arm_fail_nth(n) < 0) {
			perror("arm fail-nth");
			return 1;
		}
		res = socketpair(AF_LOCAL, SOCK_STREAM, 0, fds);
		err = errno;
		status = read_fail_nth();
		printf("SOCKET n=%d res=%d errno=%d injected=%c\n", n, res, err,
		       status == 0 ? 'Y' : 'N');
		if (res == 0) {
			close(fds[0]);
			close(fds[1]);
		}
		reset_fail_nth();
		if (status == 0)
			injected = 1;
		else
			break;
	}
	return injected ? 0 : 1;
}

static int mode_finit(const char *path, int n)
{
	int fd, res, err, status;

	fd = open(path, O_RDONLY);
	if (fd < 0) {
		perror("open module");
		return 2;
	}
	if (arm_fail_nth(n) < 0) {
		perror("arm fail-nth");
		close(fd);
		return 2;
	}
	res = syscall(SYS_finit_module, fd, "", 0);
	err = errno;
	status = read_fail_nth();
	reset_fail_nth();
	close(fd);
	printf("FINIT n=%d res=%d errno=%d injected=%c\n", n, res, err,
	       status == 0 ? 'Y' : 'N');
	return (status == 0 && res != 0) ? 0 : (status == 0 ? 3 : 1);
}

static int route_ack(int fd, char *buf, int len)
{
	struct sockaddr_nl sa = { .nl_family = AF_NETLINK };
	char rbuf[BUF_SIZE];
	struct nlmsghdr *nlh;
	ssize_t ret;
	int err = -1;

	if (sendto(fd, buf, len, 0, (struct sockaddr *)&sa, sizeof(sa)) < 0)
		return -errno;
	ret = recv(fd, rbuf, sizeof(rbuf), 0);
	if (ret < 0)
		return -errno;
	for (nlh = (struct nlmsghdr *)rbuf; NLMSG_OK(nlh, (unsigned int)ret);
	     nlh = NLMSG_NEXT(nlh, ret)) {
		if (nlh->nlmsg_type == NLMSG_ERROR) {
			struct nlmsgerr *e = NLMSG_DATA(nlh);

			err = e->error;
			break;
		}
	}
	return err;
}

static int mode_route(int n, const char *prefix, const char *iface)
{
	char buf[BUF_SIZE];
	struct in6_addr sid;
	struct nlmsghdr *nlh = (struct nlmsghdr *)buf;
	int fd, ifindex, ack, err, status;

	if (inet_pton(AF_INET6, prefix, &sid) != 1) {
		fprintf(stderr, "bad SID: %s\n", prefix);
		return 2;
	}
	ifindex = (int)if_nametoindex(iface);
	if (!ifindex) {
		perror("if_nametoindex");
		return 2;
	}
	fd = socket(AF_NETLINK, SOCK_RAW, NETLINK_ROUTE);
	if (fd < 0) {
		perror("netlink socket");
		return 2;
	}
	build_route_req(buf, ifindex, ROUTE_TABLE, &sid);
	if (arm_fail_nth(n) < 0) {
		perror("arm fail-nth");
		close(fd);
		return 2;
	}
	ack = route_ack(fd, buf, nlh->nlmsg_len);
	err = errno;
	status = read_fail_nth();
	reset_fail_nth();
	close(fd);
	const char *injected = (n == 0) ? "not-armed" : (status == 0 ? "yes" : "no");

	printf("ROUTE n=%d ack=%d errno=%d injected=%s prefix=%s iface=%s\n",
	       n, ack, err, injected, prefix, iface);
	return (status == 0 && ack != 0) ? 0 : (status == 0 ? 3 : 1);
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr,
			"usage: %s --socket | --finit-module PATH N | --route N\n",
			argv[0]);
		return 2;
	}
	if (open_fail_nth() < 0)
		return 2;
	if (!strcmp(argv[1], "--socket") && argc == 2)
		return mode_socket();
	if (!strcmp(argv[1], "--finit-module") && argc == 4)
		return mode_finit(argv[2], atoi(argv[3]));
	if (!strcmp(argv[1], "--route") && (argc == 3 || argc == 4 || argc == 5))
		return mode_route(atoi(argv[2]),
				  argc >= 4 ? argv[3] : "2001:db8:ad00::1",
				  argc >= 5 ? argv[4] : "lo");
	fprintf(stderr, "bad arguments\n");
	return 2;
}
