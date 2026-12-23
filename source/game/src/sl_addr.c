// The address of this printer in the home network, for the QR code.
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <netinet/in.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include "sl.h"

static char given[16];
static int told;                           // the owner of the printer knows better

static int usable(uint32_t a)              // host order
{
    if (a >> 24 == 0 || a >> 24 == 127 || a >> 28 >= 14) return 0;
    if (a >> 16 == 0xa9fe) return 0;       // 169.254: no DHCP
    return a >> 22 != (100u << 24 | 64u << 16) >> 22;              // 100.64.0.0/10: tailscale
}
static int virtual_(const char *n)
{
    static const char *const v[] = { "lo", "docker", "br-", "veth", "tailscale", "tun", "tap", "wg", "zt", "virbr", "cni", "podman" };
    for (size_t i = 0; i < sizeof v / sizeof *v; i++) if (!strncmp(n, v[i], strlen(v[i]))) return 1;
    return 0;
}

// "-" for no network. -> 0 when it is no address a phone could use
int sl_addr_set(const char *a)
{
    struct in_addr in;
    if (!strcmp(a, "-")) { told = 1; given[0] = 0; return 1; }
    if (inet_pton(AF_INET, a, &in) != 1 || !usable(ntohl(in.s_addr))) return 0;
    told = 1;
    inet_ntop(AF_INET, &in, given, sizeof given);
    return 1;
}

// -> 1 and the address, or 0
int sl_addr(char *out, size_t max)
{
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(9) }, me = { 0 };
    socklen_t l = sizeof me;
    struct ifaddrs *all, *i;
    uint32_t route = 0, found = 0;
    int fd;
    if (max < 16) return 0;
    if (told) { memcpy(out, given, 16); return given[0] != 0; }
    // Connecting a datagram socket sends nothing, it only asks for the route.
    inet_pton(AF_INET, "192.0.2.1", &to.sin_addr);
    fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd >= 0) {
        if (!connect(fd, (struct sockaddr *)&to, sizeof to) && !getsockname(fd, (struct sockaddr *)&me, &l)) route = me.sin_addr.s_addr;
        close(fd);
    }
    if (!route || getifaddrs(&all)) return 0;
    for (i = all; i; i = i->ifa_next) {
        uint32_t a;
        if (!i->ifa_addr || i->ifa_addr->sa_family != AF_INET || !(i->ifa_flags & IFF_UP) || virtual_(i->ifa_name)) continue;
        a = ((struct sockaddr_in *)i->ifa_addr)->sin_addr.s_addr;
        if (!usable(ntohl(a))) continue;
        if (a == route) { found = a; break; }
        if (!found) found = a;             // the default route goes through a tunnel
    }
    freeifaddrs(all);
    return found && inet_ntop(AF_INET, &found, out, max) != NULL;
}
