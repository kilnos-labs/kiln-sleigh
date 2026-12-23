// HTTP and WebSocket server inside the game program. One thread, poll(),
// non-blocking sockets. One client plays, the others watch.
#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <unistd.h>
#include "sha1.h"
#include "sl.h"
#include "sl_motion.h"

#define MAXC 12
#define INMAX 4096
#define OUTMAX (512 * 1024)     // a client that lags more than this is dropped
#define INFLIGHT 3              // frames sent and not yet confirmed

typedef struct {
    int fd, ws, sound, let_go, fresh, pic, screen, visible, need_key, closing, inflight, ping;
    uint32_t since, last_key, last_rx, last_ping;
    uint8_t in[INMAX + 1];
    size_t nin;
    uint8_t *out;
    size_t nout, sent, cap;
    size_t limit;
    uint8_t id[8];              // random number of the page, 0: none
    const char *why;            // of the end, for the log
    uint32_t seen;              // screen page: what it has already
} client_t;

static client_t *cl[MAXC];
static int lfd = -1, player = -1;
static const char *web;
static uint8_t pal[769];
static uint8_t music[64];
static size_t nmusic;
static uint8_t packed[SL_PACK_MAX + 8];
static uint32_t build_id;
static int state = -1, stale;
static uint32_t player_since;
static uint8_t gone_id[8];     // page that had the moves on and may come back
#define STALE 8000              // ms without a key: someone else may take over
#define SILENT 15000            // ms without any sign of life: gone
sl_stats_t sl_stats;

static void drop(int i);
static void become(int i, int back);
static void tell_roles(void);
void sl_net_roles(void) { tell_roles(); }

static int put(int i, const void *p, size_t n)
{
    client_t *c = cl[i];
    if (c->nout + n > c->limit) { c->why = "too much waiting to be sent"; c->closing = 2; return -1; }
    if (c->nout + n > c->cap) {
        size_t cap = c->cap ? c->cap : 8192;
        uint8_t *q;
        while (cap < c->nout + n) cap *= 2;
        q = realloc(c->out, cap);
        if (!q) { c->closing = 2; return -1; }
        c->out = q; c->cap = cap;
    }
    memcpy(c->out + c->nout, p, n);
    c->nout += n;
    return 0;
}

static void flush(int i)
{
    client_t *c = cl[i];
    while (c->sent < c->nout) {
        ssize_t n = send(c->fd, c->out + c->sent, c->nout - c->sent, MSG_NOSIGNAL | MSG_DONTWAIT);
        if (n < 0) {
            if (errno == EINTR) continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) return;
            c->why = strerror(errno); c->closing = 2; return;
        }
        c->sent += n;
    }
    c->nout = c->sent = 0;
    if (c->cap > 256 * 1024) { free(c->out); c->out = NULL; c->cap = 0; }
    if (c->closing == 1) c->closing = 2;
}

static void ws_send(int i, int op, const void *p, size_t n)
{
    uint8_t h[4] = { 0x80 | op };
    int hn = 2;
    if (!cl[i] || cl[i]->closing) return;
    if (n < 126) h[1] = n;
    else { h[1] = 126; h[2] = n >> 8; h[3] = n; hn = 4; }
    if (!put(i, h, hn)) put(i, p, n);
}

static void ws_all(const void *p, size_t n)
{
    for (int i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && !cl[i]->screen) ws_send(i, 2, p, n);
}

// ---- HTTP -----------------------------------------------------------------

static void reply(int i, const char *st, const char *type, const char *cache, const void *p, size_t n)
{
    char h[512];
    int k = snprintf(h, sizeof h,
        "HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\nCache-Control: %s\r\n"
        "X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n", st, type, n, cache);
    cl[i]->limit = n + sizeof h;
    if (!put(i, h, k)) put(i, p, n);
    if (!cl[i]->closing) cl[i]->closing = 1;
}

static void not_found(int i) { reply(i, "404 Not Found", "text/plain", "no-store", "not here\n", 9); }

static void send_file(int i, const char *name)
{
    static const struct { const char *ext, *type; } t[] = {
        { ".html", "text/html; charset=utf-8" }, { ".js", "text/javascript; charset=utf-8" },
        { ".css", "text/css; charset=utf-8" }, { ".png", "image/png" }, { ".svg", "image/svg+xml" },
        { ".txt", "text/plain; charset=utf-8" }, { ".md", "text/plain; charset=utf-8" },
        { ".json", "application/json" }, { ".mp4", "video/mp4" } };
    char path[512];
    const char *type = NULL, *s;
    FILE *f;
    long n;
    char *buf;
    for (s = name; *s; s++) if (!isalnum((uint8_t)*s) && *s != '.' && *s != '-' && *s != '_') { not_found(i); return; }
    for (size_t k = 0; k < sizeof t / sizeof *t; k++) {
        size_t a = strlen(name), b = strlen(t[k].ext);
        if (a > b && !strcmp(name + a - b, t[k].ext)) type = t[k].type;
    }
    snprintf(path, sizeof path, "%s/%s", web, name);
    if (!type || name[0] == '.' || !(f = fopen(path, "rb"))) { not_found(i); return; }
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f);
    buf = malloc(n + 1);
    if (buf && fread(buf, 1, n, f) == (size_t)n) reply(i, "200 OK", type, "no-cache", buf, n);
    else not_found(i);
    free(buf); fclose(f);
}

static void send_stats(int i)
{
    char b[1200];
    struct rusage ru;
    long rss = 0, anon = 0;
    char line[128];
    FILE *f = fopen("/proc/self/status", "r");
    int n;
    double fr = sl_stats.frames ? sl_stats.frames : 1, dr = sl_stats.drawn ? sl_stats.drawn : 1, sh = sl_stats.shown ? sl_stats.shown : 1;
    if (f) {
        while (fgets(line, sizeof line, f)) {
            sscanf(line, "VmRSS: %ld", &rss);
            sscanf(line, "RssAnon: %ld", &anon);
        }
        fclose(f);
    }
    getrusage(RUSAGE_SELF, &ru);
    n = snprintf(b, sizeof b,
        "{\"drawn\":%llu,\"cpu_ms_per_drawn\":%.4f,\"screen_frames\":%llu,\"cpu_ms_screen\":%.4f,\"screen_lines_avg\":%.0f,\"cpu_ms_stand_in_page\":%.4f,"
        "\"frames\":%llu,\"skipped\":%llu,\"keyframes\":%llu,\"avg_frame_bytes\":%.0f,"
        "\"cpu_ms_pack\":%.4f,\"pack_ms_max\":%.4f,"
        "\"process_cpu_s\":%.3f,\"uptime_s\":%.1f,\"rss_kb\":%ld,\"rss_private_kb\":%ld,\"active\":%d,\"toy\":%d}\n",
        (unsigned long long)sl_stats.drawn, sl_stats.cpu_total * 1e3 / dr, (unsigned long long)sl_stats.shown, sl_stats.cpu_screen * 1e3 / sh, sl_stats.lines / sh, sl_stats.cpu_view * 1e3 / dr,
        (unsigned long long)sl_stats.frames, (unsigned long long)sl_stats.skipped,
        (unsigned long long)sl_stats.keyframes, sl_stats.bytes_out / fr,
        sl_stats.cpu_pack * 1e3 / fr, sl_stats.pack_max * 1e3,
        ru.ru_utime.tv_sec + ru.ru_utime.tv_usec / 1e6 + ru.ru_stime.tv_sec + ru.ru_stime.tv_usec / 1e6,
        (sl_now_ms() - sl_stats.started) / 1e3, rss, anon, sl_net_active(), sl_toy());
    reply(i, "200 OK", "application/json", "no-store", b, n);
}

static const char *header(const char *req, const char *name, char *out, size_t max)
{
    const char *p = req;
    size_t n = strlen(name);
    while ((p = strstr(p, "\r\n"))) {
        p += 2;
        if (!strncasecmp(p, name, n) && p[n] == ':') {
            size_t k = 0;
            p += n + 1;
            while (*p == ' ') p++;
            while (*p && *p != '\r' && k + 1 < max) out[k++] = *p++;
            out[k] = 0;
            return out;
        }
    }
    return NULL;
}

// Names that belong to the home network. A page from the internet can point its own
// name at this address and would then count as "our own page", so other names are out.
static int home_name(const char *host)
{
    static const char *const ends[] = { ".local", ".lan", ".home", ".home.arpa", ".fritz.box" };
    char h[160];
    struct in_addr a;
    size_t n;
    snprintf(h, sizeof h, "%s", host);
    h[strcspn(h, ":")] = 0;
    n = strlen(h);
    if (n && h[n - 1] == '.') h[--n] = 0;
    if (!n) return 0;
    if (inet_pton(AF_INET, h, &a) == 1 || (h[0] != '[' && !strchr(h, '.'))) return 1;
    for (size_t i = 0; i < sizeof ends / sizeof *ends; i++) {
        size_t e = strlen(ends[i]);
        if (n > e && !strcasecmp(h + n - e, ends[i])) return 1;
    }
    return 0;
}

static void ws_open(int i, const char *req, int screen)
{
    static const char b64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char key[80], host[160], origin[200], acc[32], h[256];
    sha1_context_t s;
    sha1_digest_t d;
    uint8_t t[21] = { 0 };
    int k, n = 0;
    const char *o;
    if (!header(req, "Sec-WebSocket-Key", key, sizeof key)) { not_found(i); return; }
    if (!header(req, "Host", host, sizeof host) || !home_name(host)) {
        reply(i, "403 Forbidden", "text/plain", "no-store", "unknown host name\n", 18); return;
    }
    // Only our own page may connect, not any web page the user has open.
    if (header(req, "Origin", origin, sizeof origin)) {
        o = strstr(origin, "://");
        if (!o || strcasecmp(o + 3, host)) {
            reply(i, "403 Forbidden", "text/plain", "no-store", "wrong origin\n", 13); return;
        }
    }
    SHA1_Init(&s);
    SHA1_Update(&s, (byte *)key, strlen(key));
    SHA1_Update(&s, (byte *)"258EAFA5-E914-47DA-95CA-C5AB0DC85B11", 36);
    SHA1_Final(d, &s);
    memcpy(t, d, 20);
    for (k = 0; k < 21; k += 3) {
        uint32_t v = t[k] << 16 | t[k + 1] << 8 | t[k + 2];
        acc[n++] = b64[v >> 18]; acc[n++] = b64[v >> 12 & 63];
        acc[n++] = b64[v >> 6 & 63]; acc[n++] = b64[v & 63];
    }
    acc[27] = '='; acc[28] = 0;
    n = snprintf(h, sizeof h, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
        "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", acc);
    put(i, h, n);
    cl[i]->ws = 1; cl[i]->visible = 1; cl[i]->need_key = 1;
    if (screen) {                          // a page that stands in for the screen
        cl[i]->screen = 1; cl[i]->limit = 4 * 1024 * 1024;
        return;
    }
    // While a page may come back, wait for the number of this one.
    if (player < 0 && sl_moves_holding()) cl[i]->fresh = 1;
    else if (player < 0) become(i, 0);
    cl[i]->last_key = sl_now_ms();
    ws_send(i, 2, pal, sizeof pal);
    tell_roles();                          // first: it carries the number for addresses
    if (nmusic) ws_send(i, 2, music, nmusic);
    sl_moves_tell(i);
}

static void http(int i)
{
    client_t *c = cl[i];
    char path[200];
    const uint8_t *p;
    size_t n;
    uint32_t asked = 0;
    if (sscanf((char *)c->in, "GET %199s", path) != 1) {
        reply(i, "405 Method Not Allowed", "text/plain", "no-store", "GET only\n", 9); return;
    }
    n = strcspn(path, "?");
    if (path[n]) { path[n] = 0; asked = strtoul(path + n + 1, NULL, 10); }
    if (!strcmp(path, "/ws")) { ws_open(i, (char *)c->in, 0); return; }
    if (!strcmp(path, "/ws-screen")) { ws_open(i, (char *)c->in, 1); return; }
    if (!strcmp(path, "/screen")) { send_file(i, "screen.html"); return; }
    if (!strcmp(path, "/")) { send_file(i, "index.html"); return; }
    if (!strcmp(path, "/about")) { send_file(i, "about.html"); return; }
    if (!strcmp(path, "/stats")) { send_stats(i); return; }
    // Sounds and songs come straight out of the game data.
    if (!strncmp(path, "/lump/", 6) && strlen(path + 6) <= 8 &&
        (!strncasecmp(path + 6, "DS", 2) || !strncasecmp(path + 6, "D_", 2)) && (p = sl_lump(path + 6, &n))) {
        reply(i, "200 OK", "application/octet-stream", asked && asked == build_id ? "max-age=604800, immutable" : "no-store", p, n); return;
    }
    send_file(i, path + 1);
}

// ---- WebSocket input ------------------------------------------------------

// Number for this program and its data: pages use it in the address of sounds and
// songs, so a kept copy never survives an update.
static uint32_t mix(uint32_t h, const uint8_t *p, size_t n) { while (n--) h = (h ^ *p++) * 16777619u; return h; }
static uint32_t mix_file(uint32_t h, const char *path)
{
    static uint8_t b[8192];
    size_t n;
    FILE *f = fopen(path, "rb");
    while (f && (n = fread(b, 1, sizeof b, f)) > 0) h = mix(h, b, n);
    if (f) fclose(f);
    return h;
}
static void make_id(void)
{
    static const char *const page[] = { "index.html", "style.css", "app.js", "audio.js", "toolhead.js" };
    size_t i;
    const uint8_t *p = sl_whole(&i);
    uint32_t h = mix(2166136261u, p, i);
    char path[512];
    h = mix_file(h, "/proc/self/exe");
    for (i = 0; i < sizeof page / sizeof *page; i++) { snprintf(path, sizeof path, "%s/%s", web, page[i]); h = mix_file(h, path); }
    build_id = h | 1;
}

static void tell_roles(void)
{
    int i, n = 0;
    if (!build_id) make_id();
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && !cl[i]->screen) n++;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && !cl[i]->screen) {
        uint8_t m[13] = { 'R', i == player, player >= 0, n, build_id, build_id >> 8, build_id >> 16, build_id >> 24,
                         (sl_screen_ok() != 0) | (sl_screen_on != 0) << 1, state,
                         player < 0 || stale, sl_allowed | (sl_ctl_fd() >= 0) << 3, 0 };
        ws_send(i, 2, m, sizeof m);
    }
}

// Page i is the player now. back: it is the one that had the moves on
static void become(int i, int back)
{
    player = i; stale = 0; player_since = sl_now_ms();
    cl[i]->last_key = sl_now_ms();
    if (back) { sl_player_back(); sl_moves_resume(); } else sl_moves_off("newpage");
}

static void set_player(int i)
{
    if (i == player) return;
    sl_release_all();
    player = i; stale = 0; player_since = sl_now_ms();
    sl_moves_off("takeover");
    cl[i]->last_key = sl_now_ms();
    tell_roles();
}

// The number of a page came, or it is clear that there is none.
static void known(int i, const uint8_t *id)
{
    static const uint8_t none[8];
    client_t *c = cl[i];
    int same = id && memcmp(id, none, 8) && sl_moves_holding() && !memcmp(id, gone_id, 8);
    if (id) memcpy(c->id, id, 8);
    // The same page while its old connection still looks alive: take that one's place.
    if (id && player >= 0 && player != i && memcmp(id, none, 8) && !memcmp(id, cl[player]->id, 8)) {
        int o = player;
        sl_release_all();
        player = i; c->last_key = sl_now_ms(); c->fresh = 0;
        cl[o]->why = "replaced by the same page"; cl[o]->closing = 2;
        tell_roles();
        return;
    }
    if (!c->fresh) return;
    c->fresh = 0;
    if (player >= 0) return;
    become(i, same);
    tell_roles();
}

static void message(int i, const uint8_t *m, size_t n)
{
    client_t *c = cl[i];
    if (!n || (c->screen && m[0] != 'a' && m[0] != 'v')) return;
    if (m[0] == 'i') { if (n >= 9) known(i, m + 1); return; }
    if (c->fresh) known(i, NULL);
    switch (m[0]) {
    case 'k':                                   // key: down, code
        if (n < 3) break;
        if (player < 0) set_player(i);
        if (i == player) { sl_key(m[1] != 0, m[2]); c->last_key = sl_now_ms(); if (stale) { stale = 0; tell_roles(); } }
        break;
    case 'h':                                   // keys or fingers are still down over there
        if (i != player || !sl_held()) break;
        c->last_key = sl_now_ms(); sl_still_held();
        if (stale) { stale = 0; tell_roles(); }
        break;
    case 'r': if (i == player) sl_release_all(); break;
    case 'b': if (i == player) { sl_release_all(); sl_player_away(); } break;
    case 'm': if (n >= 4 && i == player) c->last_key = sl_now_ms(), sl_mouse((int16_t)(m[1] | m[2] << 8), m[3]); break;
    case 'w': if (i == player) sl_next_weapon(); break;
    case 'a': if (c->inflight) c->inflight--; break;
    case 'v':
        if (n < 2) break;
        if (m[1] && !c->visible) c->need_key = 1;
        c->visible = m[1]; c->inflight = 0;
        if (i != player) break;
        // The phone shows something else for a moment: the same rule as for a gap in
        // the connection, 10 s.
        if (!m[1]) { sl_release_all(); sl_player_away(); sl_moves_hold(); }
        else if (sl_moves_holding()) { sl_player_back(); sl_moves_resume(); }
        break;
    case 'p':                                   // this page shows the picture itself
        if (n < 2) break;
        c->pic = m[1]; c->need_key = 1; c->inflight = 0;
        break;
    case 'o':                                   // picture on the printer's screen: on, off
        if (n < 2 || i != player || !sl_screen_ok()) break;
        sl_screen_on = m[1]; sl_screen_redraw();
        tell_roles();
        break;
    case 't': if (player < 0 || stale || !cl[player]->visible) set_player(i); break;
    case 'd':                                   // toolhead: 0, 40, 100; 1: the question was answered
        if (n >= 3 && i == player) sl_moves_ask(i, m[1], m[2] == 1, sl_now_ms() - player_since);
        break;
    case 's': c->sound = n > 1 && m[1]; break;  // sound is on over there
    case 'x': if (i == player && sl_ctl_fd() >= 0) sl_quit(); break;   // end the game on the printer
    }
}

static void ws_input(int i)
{
    client_t *c = cl[i];
    size_t at = 0;
    while (c->nin - at >= 2) {
        uint8_t *p = c->in + at;
        size_t len = p[1] & 127, h = 2, k;
        int op = p[0] & 15;
        if (!(p[1] & 128) || !(p[0] & 128) || len == 127) { c->why = "bad message"; c->closing = 2; return; }
        if (len == 126) {
            if (c->nin - at < 4) break;
            len = p[2] << 8 | p[3]; h = 4;
        }
        if (len > INMAX - 16) { c->why = "message too long"; c->closing = 2; return; }
        if (c->nin - at < h + 4 + len) break;
        for (k = 0; k < len; k++) p[h + 4 + k] ^= p[h + (k & 3)];
        if (op == 8) {
            static char t[60];
            snprintf(t, sizeof t, "the browser closed it, code %d", len >= 2 ? p[h + 4] << 8 | p[h + 5] : 0);
            c->why = t; c->closing = 2; return;
        }
        if (op == 9) ws_send(i, 10, p + h + 4, len > 125 ? 125 : len);
        if (op == 1 || op == 2) message(i, p + h + 4, len);
        if (c->closing) return;
        at += h + 4 + len;
    }
    memmove(c->in, c->in + at, c->nin - at);
    c->nin -= at;
}

static void input(int i)
{
    client_t *c = cl[i];
    ssize_t n = recv(c->fd, c->in + c->nin, INMAX - c->nin, MSG_DONTWAIT);
    if (n == 0) { c->why = "the other side hung up"; c->closing = 2; return; }
    if (n < 0) { if (errno != EAGAIN && errno != EINTR) { c->why = strerror(errno); c->closing = 2; } return; }
    c->last_rx = sl_now_ms();
    if (c->let_go) { c->let_go = 0; if (c->ws) ws_send(i, 2, "Y", 1); }   // back again: press what is still held
    c->nin += n; c->in[c->nin] = 0;
    if (c->ws) ws_input(i);
    else if (!c->closing && strstr((char *)c->in, "\r\n\r\n")) { http(i); c->nin = 0; }
    else if (c->nin >= INMAX) c->closing = 2;
}

static void drop(int i)
{
    int ws = cl[i]->ws;
    if (i == player) {
        fprintf(stderr, "player's page closed: %s\n", cl[i]->why ? cl[i]->why : "end");
        memcpy(gone_id, cl[i]->id, 8);
        player = -1;
        sl_release_all(); sl_player_away(); sl_moves_hold();
    }
    close(cl[i]->fd); free(cl[i]->out); free(cl[i]); cl[i] = NULL;
    if (ws) tell_roles();
}

static void accept_all(void)
{
    int fd, i, one = 1;
    while ((fd = accept4(lfd, NULL, NULL, SOCK_NONBLOCK | SOCK_CLOEXEC)) >= 0) {
        for (i = 0; i < MAXC && cl[i]; i++) {}
        if (i == MAXC || !(cl[i] = calloc(1, sizeof **cl))) { close(fd); continue; }
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        cl[i]->fd = fd; cl[i]->limit = OUTMAX; cl[i]->since = cl[i]->last_rx = cl[i]->last_ping = sl_now_ms();
    }
}

void sl_net_poll(int timeout)
{
    struct pollfd p[MAXC + 3];
    int map[MAXC + 1], i, n = 1, nc;
    uint32_t now;
    p[0].fd = lfd; p[0].events = POLLIN; map[0] = -1;
    for (i = 0; i < MAXC; i++) if (cl[i]) {
        if (cl[i]->nout && cl[i]->closing != 2) flush(i);
        if (cl[i]->closing == 2) { drop(i); continue; }
        p[n].fd = cl[i]->fd; p[n].events = POLLIN | (cl[i]->nout ? POLLOUT : 0); map[n++] = i;
    }
    nc = n;
    if (sl_touch_fd() >= 0) { p[n].fd = sl_touch_fd(); p[n++].events = POLLIN; }
    if (sl_ctl_fd() >= 0) { p[n].fd = sl_ctl_fd(); p[n++].events = POLLIN; }
    if (poll(p, n, timeout) < 0) return;
    n = nc;
    now = sl_now_ms();
    // A phone that lost its Wi-Fi with a finger down must not walk on for long.
    if (player >= 0 && !cl[player]->let_go && sl_held() && now - cl[player]->last_rx > 2500) { cl[player]->let_go = 1; sl_release_all(); }
    if (player >= 0 && !stale && now - cl[player]->last_key > STALE) { stale = 1; tell_roles(); }
    if (p[0].revents) accept_all();
    for (int k = 1; k < n; k++) {
        i = map[k];
        if (!cl[i]) continue;
        if (p[k].revents & (POLLIN | POLLHUP | POLLERR)) input(i);
        if (cl[i]->nout && cl[i]->closing != 2) flush(i);
        if (!cl[i]->ws && now - cl[i]->since > 20000) cl[i]->closing = 2;
        if (cl[i]->fresh && now - cl[i]->since > 1500) known(i, NULL);
        if (cl[i]->ws && now - cl[i]->last_ping > (i == player && sl_held() ? 700u : 5000u)) {          // a phone that is gone says nothing
            if (now - cl[i]->last_rx > SILENT) { cl[i]->why = "no answer for 15 s"; cl[i]->closing = 2; }
            else { cl[i]->last_ping = now; ws_send(i, 9, "", 0); }
        }
        if (cl[i]->closing == 2) drop(i);
    }
}

int sl_net_active(void)
{
    int i, n = 0;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && cl[i]->visible) n++;
    return n;
}

int sl_net_sound(void)
{
    int i, n = 0;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && cl[i]->visible && cl[i]->sound) n++;
    return n;
}

int sl_net_clients(void)
{
    int i, n = 0;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && !cl[i]->screen) n++;
    return n;
}

int sl_net_pictures(void)
{
    int i, n = 0;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && cl[i]->pic && cl[i]->visible) n++;
    return n;
}

int sl_net_ready(void)
{
    int i, any = 0;
    if (player >= 0 && cl[player] && cl[player]->visible && cl[player]->pic)
        return cl[player]->inflight < INFLIGHT;
    for (i = 0; i < MAXC; i++) if (cl[i] && cl[i]->ws && cl[i]->pic && cl[i]->visible) {
        any = 1;
        if (cl[i]->inflight < INFLIGHT) return 1;
    }
    return !any;
}

void sl_net_frame(const uint8_t *pix)
{
    static uint32_t last_key;
    uint32_t now = sl_now_ms();
    size_t n;
    int i, key = 0;
    double t;
    // Someone new, or a viewer that fell behind and has caught up.
    for (i = 0; i < MAXC; i++)
        if (cl[i] && cl[i]->ws && cl[i]->pic && cl[i]->visible && cl[i]->need_key && cl[i]->inflight == 0 &&
            (i == player || now - last_key > 1000)) key = 1;
    t = sl_cpu();
    packed[0] = 'F'; packed[1] = key; packed[2] = packed[3] = 0;
    n = sl_pack(pix, packed + 4, key) + 4;
    t = sl_cpu() - t;
    sl_stats.cpu_pack += t;
    if (t > sl_stats.pack_max) sl_stats.pack_max = t;
    sl_stats.frames++; sl_stats.keyframes += key; sl_stats.bytes_out += n;
    if (key) last_key = now;
    for (i = 0; i < MAXC; i++) {
        client_t *c = cl[i];
        if (!c || !c->ws || !c->pic) continue;
        if (!c->visible) { c->need_key = 1; continue; }
        if (c->need_key && !key) continue;
        if (i != player && c->inflight >= INFLIGHT * 3) { c->need_key = 1; continue; }
        c->need_key = 0;
        ws_send(i, 2, packed, n);
        c->inflight++;
        if (c->closing != 2) flush(i);
    }
}

void sl_net_state(int st)
{
    uint8_t m[2] = { 'T', st };
    if (st == state) return;
    state = st;
    ws_all(m, 2);
}

// Prototype only: shows the screen buffer in a browser window. The printer has
// the real screen, so this cost is counted apart from everything else.
void sl_net_screens(void)
{
    static uint8_t *buf;
    static const size_t max = 4 + SL_H_ * (4 + SL_SCREEN_W * 2);
    double t = sl_cpu();
    for (int i = 0; i < MAXC; i++) {
        client_t *c = cl[i];
        size_t n;
        uint8_t h[10] = { 0x82, 127 };
        if (!c || !c->ws || !c->screen || !c->visible || c->inflight >= 2 || c->nout) continue;
        if (!buf && !(buf = malloc(max))) return;
        buf[0] = 'L';
        n = 4 + sl_screen_read(&c->seen, buf + 4, max - 4);      // 4: keeps the pixels aligned
        if (n < 5) continue;
        for (int k = 0; k < 4; k++) h[9 - k] = n >> (8 * k);
        if (!put(i, h, 10)) put(i, buf, n);
        c->inflight++;
        flush(i);
    }
    sl_stats.cpu_view += sl_cpu() - t;
}

void sl_net_palette(const uint8_t *rgb)
{
    pal[0] = 'P';
    memcpy(pal + 1, rgb, 768);
    ws_all(pal, sizeof pal);
}

void sl_net_web(const char *d) { web = d; }
const uint8_t *sl_net_pal(void) { return pal + 1; }
void sl_net_event(const void *m, size_t n) { ws_all(m, n); }

void sl_net_to(int i, const void *m, size_t n) { if (i >= 0 && i < MAXC && cl[i] && cl[i]->ws && !cl[i]->screen) ws_send(i, 2, m, n); }
void sl_net_volume(int v) { if (nmusic >= 3) music[2] = v; }

void sl_net_music(const void *m, size_t n)
{
    if (n > sizeof music) return;
    memcpy(music, m, n); nmusic = n;
    ws_all(m, n);
}

int sl_net_init(const char *ip, int port, const char *webdir)
{
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(port) };
    int one = 1;
    web = webdir;
    if (inet_pton(AF_INET, ip, &a.sin_addr) != 1) return -1;
    lfd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (lfd < 0) return -1;
    setsockopt(lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(lfd, (struct sockaddr *)&a, sizeof a) || listen(lfd, 8)) { perror("bind"); return -1; }
    return 0;
}

void sl_net_shutdown(void)
{
    for (int i = 0; i < MAXC; i++) if (cl[i]) { close(cl[i]->fd); cl[i]->fd = -1; }
    if (lfd >= 0) close(lfd);
}
