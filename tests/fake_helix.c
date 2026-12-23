// Stands in for helix-screen: draws a pattern on the "screen", takes 300 ms to end
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static volatile int q;
static void s(int n) { (void)n; q = 1; }
int main(void)
{
	char p[600], b[64];
	int fd;
	signal(SIGTERM, getenv("HELIX_STUBBORN") ? SIG_IGN : s);
	snprintf(p, sizeof p, "%s/dev/fb0", getenv("SLEIGH_ROOT"));
	fd = open(p, O_RDWR);
	memset(b, 'H', sizeof b);
	if (fd < 0 || pwrite(fd, b, sizeof b, 0) < 0) return 1;
	while (!q) usleep(20000);
	usleep(300000);
	return 0;
}
