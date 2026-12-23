// Stands in for the game: checks what it was given, sends a heartbeat, and
// does what $SLEIGH_ROOT/mode says: play, silent, crash, exit, deaf
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
int main(int c, char **v)
{
	char p[600], m[32] = "", b[300];
	int i, fd, n = 0;
	const char *r = getenv("SLEIGH_ROOT");
	snprintf(p, sizeof p, "%s/mode", r);
	if ((fd = open(p, O_RDONLY)) >= 0) { if (read(fd, m, 31) < 0) {} close(fd); }
	snprintf(p, sizeof p, "%s/args", r);
	FILE *f = fopen(p, "w");
	for (i = 0; i < c; i++) fprintf(f, "%s\n", v[i]);
	fprintf(f, "nice=%d home=%s\n", nice(0), getenv("HOME"));
	for (i = 0; i < 256; i++) if (fcntl(i, F_GETFD) >= 0 && i != fileno(f)) fprintf(f, "fd=%d\n", i);
	fclose(f);
	if (*m == 'c') abort();
	if (*m == 'd') { signal(SIGTERM, SIG_IGN); }
	memset(b, 'G', 64);
	if (pwrite(3, b, 64, 0) != 64) return 9;
	printf("hello log\n"); fflush(stdout);
	for (i = 0; ; i++) {
		struct pollfd q = { 5, POLLIN, 0 };
		if (*m != 's') { n = snprintf(b, sizeof b, "H 1 0\nM %d 0 100\n", i % 50); if (send(5, b, n, MSG_NOSIGNAL) < 0 && errno != EAGAIN) return 8; }
		if (*m == 'e' && i == 3) return 0;
		if (poll(&q, 1, 200) > 0) {
			n = recv(5, b, sizeof b, 0);
			if (n <= 0) return 0;
			snprintf(p, sizeof p, "%s/got", r);
			fd = open(p, O_WRONLY | O_CREAT | O_APPEND, 0644);
			if (write(fd, b, n) < 0) {}
			close(fd);
		}
	}
}
