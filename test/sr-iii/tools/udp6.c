/* SPDX-License-Identifier: GPL-2.0 */
/*
 * SR-III IPv6 UDP sender/receiver with optional traffic-class, hop-limit,
 * flow-label and MTU/PMTUD controls.  Static build; no libc dependencies
 * beyond the toolchain's libc.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#ifndef IPV6_FLOWINFO_SEND
#define IPV6_FLOWINFO_SEND 33
#endif
#ifndef IPV6_FLOWINFO
#define IPV6_FLOWINFO 11
#endif

static void usage(const char *prog)
{
	fprintf(stderr,
		"usage: %s send ADDR PORT PAYLOAD [BYTES]\n"
		"       %s recv PORT [TIMEOUT]\n"
		"env: UDP6_TCLASS UDP6_HOPLIMIT UDP6_FLOWLABEL UDP6_MTU UDP6_DF\n",
		prog, prog);
	exit(2);
}

static int env_int(const char *name, int def)
{
	const char *v = getenv(name);
	char *end;
	long n;

	if (!v || !*v)
		return def;
	n = strtol(v, &end, 0);
	if (*end)
		return def;
	return (int)n;
}

static int make_socket(void)
{
	int fd = socket(AF_INET6, SOCK_DGRAM, 0);
	if (fd < 0) {
		perror("socket");
		exit(1);
	}
	return fd;
}

static int do_send(int argc, char **argv)
{
	struct sockaddr_in6 dst = { .sin6_family = AF_INET6 };
	struct iovec iov;
	struct msghdr msg = { .msg_name = &dst, .msg_namelen = sizeof(dst) };
	int fd, port, bytes, tclass, hoplimit, flowlabel, mtu, df;
	char *end, *payload, *buf;
	ssize_t ret;

	if (argc != 5 && argc != 6)
		usage(argv[0]);
	if (inet_pton(AF_INET6, argv[2], &dst.sin6_addr) != 1) {
		fprintf(stderr, "bad IPv6 address: %s\n", argv[2]);
		return 2;
	}
	port = strtol(argv[3], &end, 10);
	if (*end || port < 1 || port > 65535) {
		fprintf(stderr, "bad port: %s\n", argv[3]);
		return 2;
	}
	payload = argv[4];
	bytes = argc == 6 ? atoi(argv[5]) : (int)strlen(payload);
	if (bytes < (int)strlen(payload))
		bytes = (int)strlen(payload);
	buf = malloc((size_t)bytes);
	if (!buf) {
		perror("malloc");
		return 1;
	}
	for (int i = 0; i < bytes; i++)
		buf[i] = payload[i % (strlen(payload) ? strlen(payload) : 1)];
	dst.sin6_port = htons((unsigned short)port);

	tclass = env_int("UDP6_TCLASS", -1);
	hoplimit = env_int("UDP6_HOPLIMIT", -1);
	flowlabel = env_int("UDP6_FLOWLABEL", -1);
	mtu = env_int("UDP6_MTU", -1);
	df = env_int("UDP6_DF", 0);

	fd = make_socket();
	{
		const char *src = getenv("UDP6_SRC");

		if (src && *src) {
			struct sockaddr_in6 bindaddr = { .sin6_family = AF_INET6 };

			if (inet_pton(AF_INET6, src, &bindaddr.sin6_addr) != 1) {
				fprintf(stderr, "bad UDP6_SRC: %s\n", src);
				close(fd);
				return 2;
			}
			if (bind(fd, (struct sockaddr *)&bindaddr, sizeof(bindaddr)) < 0) {
				perror("bind source");
				close(fd);
				return 1;
			}
		}
	}
	if (tclass >= 0)
		setsockopt(fd, IPPROTO_IPV6, IPV6_TCLASS, &tclass, sizeof(tclass));
	if (hoplimit >= 0)
		setsockopt(fd, IPPROTO_IPV6, IPV6_UNICAST_HOPS, &hoplimit,
			   sizeof(hoplimit));
	if (flowlabel >= 0)
		setsockopt(fd, IPPROTO_IPV6, IPV6_FLOWINFO_SEND, &(int){ 1 },
			   sizeof(int));
	if (mtu > 0) {
		setsockopt(fd, IPPROTO_IPV6, IPV6_MTU, &mtu, sizeof(mtu));
		if (df) {
			int mode = IPV6_PMTUDISC_DO;

			setsockopt(fd, IPPROTO_IPV6, IPV6_MTU_DISCOVER, &mode,
				   sizeof(mode));
		}
	}
	if (flowlabel >= 0) {
		char cbuf[CMSG_SPACE(sizeof(unsigned int))];
		struct cmsghdr *cm;

		memset(cbuf, 0, sizeof(cbuf));
		msg.msg_control = cbuf;
		msg.msg_controllen = sizeof(cbuf);
		cm = CMSG_FIRSTHDR(&msg);
		cm->cmsg_level = IPPROTO_IPV6;
		cm->cmsg_type = IPV6_FLOWINFO;
		cm->cmsg_len = CMSG_LEN(sizeof(unsigned int));
		*(unsigned int *)CMSG_DATA(cm) =
			htonl((unsigned int)flowlabel & 0xfffff);
	}
	iov.iov_base = buf;
	iov.iov_len = (size_t)bytes;
	msg.msg_iov = &iov;
	msg.msg_iovlen = 1;
	ret = sendmsg(fd, &msg, 0);
	if (ret < 0) {
		perror("sendmsg");
		close(fd);
		free(buf);
		return 1;
	}
	printf("SENT %zd bytes to %s port %d marker=%s\n", ret, argv[2], port,
	       payload);
	close(fd);
	free(buf);
	return 0;
}

static int do_recv(int argc, char **argv)
{
	struct sockaddr_in6 src;
	socklen_t slen = sizeof(src);
	struct timeval tv;
	int fd, port, timeout = 5, ret;
	char *end, buf[2048];

	if (argc != 3 && argc != 4)
		usage(argv[0]);
	port = strtol(argv[2], &end, 10);
	if (*end || port < 1 || port > 65535) {
		fprintf(stderr, "bad port: %s\n", argv[2]);
		return 2;
	}
	if (argc == 4) {
		timeout = atoi(argv[3]);
		if (timeout < 1)
			timeout = 1;
	}
	fd = make_socket();
	tv.tv_sec = timeout;
	tv.tv_usec = 0;
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	{
		struct sockaddr_in6 bindaddr = { .sin6_family = AF_INET6 };
		bindaddr.sin6_port = htons((unsigned short)port);
		bindaddr.sin6_addr = in6addr_any;
		if (bind(fd, (struct sockaddr *)&bindaddr, sizeof(bindaddr)) < 0) {
			perror("bind");
			close(fd);
			return 1;
		}
	}
	ret = recvfrom(fd, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&src,
		       &slen);
	if (ret < 0) {
		if (errno == EAGAIN || errno == EWOULDBLOCK)
			printf("TIMEOUT port %d\n", port);
		else
			perror("recvfrom");
		close(fd);
		return 1;
	}
	buf[ret] = '\0';
	printf("RECEIVED %d bytes from ", ret);
	{
		char peer[INET6_ADDRSTRLEN];

		inet_ntop(AF_INET6, &src.sin6_addr, peer, sizeof(peer));
		printf("%s port %d: %s\n", peer, ntohs(src.sin6_port), buf);
	}
	close(fd);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc < 2)
		usage(argv[0]);
	if (!strcmp(argv[1], "send"))
		return do_send(argc, argv);
	if (!strcmp(argv[1], "recv"))
		return do_recv(argc, argv);
	usage(argv[0]);
	return 2;
}
