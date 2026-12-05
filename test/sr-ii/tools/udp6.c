/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Minimal static IPv6 UDP sender/receiver for the SR-II QEMU harness.
 * No dependency on iproute2 or a dynamic C library.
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

static void usage(const char *prog)
{
	fprintf(stderr, "usage: %s send ADDR PORT PAYLOAD\n"
			"       %s recv PORT [TIMEOUT_SECONDS]\n", prog, prog);
	exit(2);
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
	int fd, port, ret;
	char *end;

	if (argc != 5)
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
	dst.sin6_port = htons((unsigned short)port);

	fd = make_socket();
	ret = sendto(fd, argv[4], strlen(argv[4]), 0,
		     (struct sockaddr *)&dst, sizeof(dst));
	if (ret < 0) {
		perror("sendto");
		close(fd);
		return 1;
	}
	printf("SENT %d bytes to %s port %d: %s\n", ret, argv[2], port, argv[4]);
	close(fd);
	return 0;
}

static int do_recv(int argc, char **argv)
{
	struct sockaddr_in6 src;
	socklen_t slen = sizeof(src);
	struct timeval tv;
	int fd, port, timeout = 5, ret;
	char *end, buf[512];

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

	ret = recvfrom(fd, buf, sizeof(buf) - 1, 0,
		       (struct sockaddr *)&src, &slen);
	if (ret < 0) {
		if (errno == EAGAIN || errno == EWOULDBLOCK)
			printf("TIMEOUT port %d\n", port);
		else
			perror("recvfrom");
		close(fd);
		return 1;
	}
	buf[ret] = '\0';
	{
		char peer[INET6_ADDRSTRLEN];
		inet_ntop(AF_INET6, &src.sin6_addr, peer, sizeof(peer));
		printf("RECEIVED %d bytes from %s port %d: %s\n",
		       ret, peer, ntohs(src.sin6_port), buf);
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
