// Frame packer. LZ4-like: token (4 bits literals, 4 bits match length - 4),
// length extension bytes (255 = more), literals, 16-bit offset. The window is
// the previous frame followed by this one, so an unchanged area is one match
// at offset 64000. The page decodes it in about 40 lines of JavaScript.
#include "sl.h"
#include <string.h>

#define HBITS 12
static uint8_t win[SL_PIXELS * 2 + 8];     // previous frame, this frame
static uint32_t table[1 << HBITS];         // positions counted since start
static uint32_t base = SL_PIXELS;          // position of win[0]

static inline uint32_t rd32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static inline uint32_t hash(uint32_t v) { return (v * 2654435761u) >> (32 - HBITS); }

static inline int mlen(const uint8_t *a, const uint8_t *b, const uint8_t *end)
{
    const uint8_t *s = b;
    while (b + 4 <= end && rd32(a) == rd32(b)) { a += 4; b += 4; }
    while (b < end && *a == *b) { a++; b++; }
    return b - s;
}

static uint8_t *emit(uint8_t *o, const uint8_t *lit, int nl, int off, int ml)
{
    int m = ml ? ml - 4 : 0, n;
    *o++ = (nl > 14 ? 15 : nl) << 4 | (m > 14 ? 15 : m);
    if (nl > 14) { for (n = nl - 15; n > 254; n -= 255) *o++ = 255; *o++ = n; }
    memcpy(o, lit, nl); o += nl;
    if (!ml) return o;
    *o++ = off & 255; *o++ = off >> 8;
    if (m > 14) { for (n = m - 15; n > 254; n -= 255) *o++ = 255; *o++ = n; }
    return o;
}

size_t sl_pack(const uint8_t *cur, uint8_t *out, int key)
{
    uint8_t *o = out, *w = win + SL_PIXELS;
    const uint8_t *p, *lit, *end = win + SL_PIXELS * 2;
    int miss = 0;

    memcpy(win, w, SL_PIXELS);
    memcpy(w, cur, SL_PIXELS);
    base += SL_PIXELS;
    if (key || base > 0xf0000000u) {       // a newcomer has no previous frame
        memset(win, 0, SL_PIXELS);
        memset(table, 0, sizeof table);
        if (base > 0xf0000000u) base = SL_PIXELS;
    }
    p = lit = w;
    while (p < end - 5) {
        uint32_t v = rd32(p), h = hash(v), at = table[h];
        const uint8_t *m = NULL;
        int l = 0, off = 0;
        table[h] = base + (uint32_t)(p - win);
        if (rd32(p - SL_PIXELS) == v) {    // same place, previous frame
            m = p - SL_PIXELS; l = mlen(m + 4, p + 4, end) + 4; off = SL_PIXELS;
        }
        if (l < 24 && at >= base) {
            const uint8_t *q = win + (at - base);
            if (p - q < 65536 && rd32(q) == v) {
                int k = mlen(q + 4, p + 4, end) + 4;
                if (k > l) { l = k; off = p - q; }
            }
        }
        if (l < 4) { p += 1 + (miss++ >> 5); continue; }
        while (p > lit && p - 1 - off >= win && p[-1] == p[-1 - off]) { p--; l++; }
        o = emit(o, lit, p - lit, off, l);
        p += l; lit = p; miss = 0;
        if (p < end - 5) table[hash(rd32(p - 2))] = base + (uint32_t)(p - 2 - win);
    }
    if (lit < end) o = emit(o, lit, end - lit, 0, 0);
    return o - out;
}
