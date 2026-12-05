/* SPDX-License-Identifier: GPL-2.0 */
/* Minimal IPv6 TCP client/server for the SR-III harness. */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static void usage(const char *p)
{
	fprintf(stderr, "usage: %s server PORT [TIMEOUT]\n"
			"       %s client ADDR PORT PAYLOAD\n", p, p);
	exit(2);
}

static int make_socket(void)
{
	int fd = socket(AF_INET6, SOCK_STREAM, 0);

	if (fd < 0) {
		perror("socket");
		exit(1);
	}
	return fd;
}

static int server(int argc, char **argv)
{
	struct sockaddr_in6 addr = { .sin6_family = AF_INET6 };
	struct timeval tv;
	int fd, cfd, port, timeout = 5, n;
	char buf[512];

	if (argc != 3 && argc != 4)
		usage(argv[0]);
	port = atoi(argv[2]);
	if (argc == 4)
		timeout = atoi(argv[3]);
	fd = make_socket();
	setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &(int){ 1 }, sizeof(int));
	addr.sin6_port = htons((unsigned short)port);
	addr.sin6_addr = in6addr_any;
	if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
		perror("bind");
		return 1;
	}
	if (listen(fd, 1) < 0) {
		perror("listen");
		return 1;
	}
	tv.tv_sec = timeout;
	tv.tv_usec = 0;
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	cfd = accept(fd, NULL, NULL);
	if (cfd < 0) {
		printf("TIMEOUT port %d\n", port);
		return 1;
	}
	setsockopt(cfd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	setsockopt(cfd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
	n = read(cfd, buf, sizeof(buf) - 1);
	if (n < 0) {
		perror("read");
		return 1;
	}
	buf[n] = '\0';
	printf("RECEIVED %d bytes: %s\n", n, buf);
	write(cfd, "OK", 2);
	close(cfd);
	close(fd);
	return 0;
}

static int client(int argc, char **argv)
{
	struct sockaddr_in6 addr = { .sin6_family = AF_INET6 };
	int fd, port, n;
	char buf[16];

	if (argc != 5)
		usage(argv[0]);
	if (inet_pton(AF_INET6, argv[2], &addr.sin6_addr) != 1) {
		fprintf(stderr, "bad address\n");
		return 2;
	}
	port = atoi(argv[3]);
	addr.sin6_port = htons((unsigned short)port);
	fd = make_socket();
	{
		struct timeval tv = { .tv_sec = 4, .tv_usec = 0 };
		int syn = 1;

		setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
		setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
		setsockopt(fd, IPPROTO_TCP, TCP_SYNCNT, &syn, sizeof(syn));
	}
	if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
		perror("connect");
		return 1;
	}
	n = write(fd, argv[4], strlen(argv[4]));
	if (n < 0) {
		perror("write");
		return 1;
	}
	n = read(fd, buf, sizeof(buf) - 1);
	if (n < 0) {
		perror("read");
		return 1;
	}
	buf[n] = '\0';
	printf("TCP_REPLY %s\n", buf);
	close(fd);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc < 2)
		usage(argv[0]);
	if (!strcmp(argv[1], "server"))
		return server(argc, argv);
	if (!strcmp(argv[1], "client"))
		return client(argc, argv);
	usage(argv[0]);
	return 2;
}
