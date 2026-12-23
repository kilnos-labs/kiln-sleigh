// Line protocol to the program that owns the printer, see docs/interfaces.md.
// The game only says what it would like; limits are enforced over there.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include "sl.h"

static int fd = -1, gone;
static char in[256];
static size_t nin;
int sl_allowed;                            // bits: 2 beep, 4 light

int sl_ctl_open(int f)
{
    fd = f;
    return fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
}
int sl_ctl_fd(void) { return fd; }

// Whole lines only, and never wait: when the other side is slow, the line is lost.
void sl_ctl_line(const char *s)
{
    size_t n = strlen(s);
    ssize_t k;
    static char rest[64];
    static size_t nrest;
    if (fd < 0) return;
    if (nrest) {
        k = write(fd, rest, nrest);
        if (k > 0) { memmove(rest, rest + k, nrest - k); nrest -= k; }
        if (k < 0 && errno != EAGAIN && errno != EINTR) gone = 1;
        if (nrest) return;
    }
    k = write(fd, s, n);
    if (k > 0 && (size_t)k < n && n - k <= sizeof rest) { nrest = n - k; memcpy(rest, s + k, nrest); }
    if (k < 0 && errno != EAGAIN && errno != EINTR) gone = 1;
}

// -> 1: quit
int sl_ctl_poll(void)
{
    ssize_t n;
    char *e;
    if (fd < 0) return 0;
    while ((n = read(fd, in + nin, sizeof in - 1 - nin)) > 0) {
        nin += n; in[nin] = 0;
        while ((e = strchr(in, '\n'))) {
            char what[12];
            int v, b = 0;
            *e = 0;
            if (!strcmp(in, "Q")) return 1;
            if (!strncmp(in, "A ", 2)) sl_addr_set(in + 2);
            if (!strncmp(in, "S motion ", 9)) sl_moves_line(in + 9);
            if (sscanf(in, "C %11s %d", what, &v) == 2) {
                b = !strcmp(what, "beep") ? 2 : !strcmp(what, "light") ? 4 : 0;
                sl_allowed = v ? sl_allowed | b : sl_allowed & ~b;
                sl_net_roles();
            }
            nin -= e + 1 - in;
            memmove(in, e + 1, nin + 1);
        }
        if (nin >= sizeof in - 1) nin = 0;
    }
    // The owner is gone, so are we. A crash over there shows as an error, not as an end.
    return gone || n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR);
}
