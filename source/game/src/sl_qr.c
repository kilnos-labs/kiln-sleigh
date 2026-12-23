// QR code maker after ISO/IEC 18004: bytes, versions 1 to 4, error level M.
#include <stdlib.h>
#include <string.h>
#include "sl.h"

static const struct { int data, blocks, ec; } ver[5] = { { 0, 0, 0 }, { 16, 1, 10 }, { 28, 1, 16 }, { 44, 1, 26 }, { 64, 2, 18 } };
static uint8_t m[33][33], fixed_[33][33];  // 1 dark; 1 not for data
static int n;

static uint8_t mul(uint8_t a, uint8_t b)   // in GF(256), x^8 + x^4 + x^3 + x^2 + 1
{
    int r = 0;
    for (; b; b >>= 1) { if (b & 1) r ^= a; a = a << 1 ^ (a & 128 ? 0x1d : 0); }
    return r;
}

static void checkbytes(const uint8_t *d, int len, uint8_t *out, int ec)
{
    uint8_t g[27] = { 1 }, root = 1;
    int i, j;
    for (i = 0; i < ec; i++, root = mul(root, 2))
        for (j = i + 1; j > 0; j--) g[j] = (j <= i ? g[j] : 0) ^ mul(g[j - 1], root);
    memset(out, 0, ec);
    for (i = 0; i < len; i++) {
        uint8_t f = d[i] ^ out[0];
        memmove(out, out + 1, ec - 1); out[ec - 1] = 0;
        for (j = 0; j < ec; j++) out[j] ^= mul(g[j + 1], f);
    }
}

static void put(int x, int y, int v) { m[y][x] = v; fixed_[y][x] = 1; }

static void square(int cx, int cy, int r)  // finder with its light rim, or alignment
{
    for (int y = -r; y <= r; y++) for (int x = -r; x <= r; x++) {
        int d = abs(x) > abs(y) ? abs(x) : abs(y);
        if (cx + x >= 0 && cx + x < n && cy + y >= 0 && cy + y < n) put(cx + x, cy + y, r == 4 ? d != 2 && d != 4 : d != 1);
    }
}

static int flip(int k, int x, int y)
{
    switch (k) {
    case 0: return (x + y) % 2 == 0;
    case 1: return y % 2 == 0;
    case 2: return x % 3 == 0;
    case 3: return (x + y) % 3 == 0;
    case 4: return (y / 2 + x / 3) % 2 == 0;
    case 5: return x * y % 2 + x * y % 3 == 0;
    case 6: return (x * y % 2 + x * y % 3) % 2 == 0;
    default: return ((x + y) % 2 + x * y % 3) % 2 == 0;
    }
}
static void mask(int k)
{
    for (int y = 0; y < n; y++) for (int x = 0; x < n; x++) if (!fixed_[y][x]) m[y][x] ^= flip(k, x, y);
}

static void format(int k)                  // level M is 00
{
    int i, r = k, f;
    for (i = 0; i < 10; i++) r = r << 1 ^ (r >> 9) * 0x537;
    f = (k << 10 | r) ^ 0x5412;
    for (i = 0; i < 15; i++) {
        int b = f >> i & 1;
        if (i < 6) put(8, i, b); else if (i < 8) put(8, i + 1, b); else if (i == 8) put(7, 8, b); else put(14 - i, 8, b);
        if (i < 8) put(n - 1 - i, 8, b); else put(8, n - 15 + i, b);
    }
    put(8, n - 8, 1);
}

static int penalty(void)
{
    int p = 0, dark = 0, x, y, d;
    for (d = 0; d < 2; d++) for (y = 0; y < n; y++) {
        int run = 0, last = -1, bits = 0;
        for (x = 0; x < n; x++) {
            int v = d ? m[x][y] : m[y][x];
            if (v == last) { if (++run == 5) p += 3; else if (run > 5) p++; } else { last = v; run = 1; }
            bits = (bits << 1 | v) & 0x7ff;
            if (x >= 10 && (bits == 0x05d || bits == 0x5d0)) p += 40;
        }
    }
    for (y = 0; y < n; y++) for (x = 0; x < n; x++) {
        dark += m[y][x];
        if (x && y && m[y][x] == m[y - 1][x] && m[y][x] == m[y][x - 1] && m[y][x] == m[y - 1][x - 1]) p += 3;
    }
    return p + abs(dark * 20 - n * n * 10) / (n * n) * 10;
}

// -> modules per side, 0 when the text is too long. out: one byte per module, 1 dark
int sl_qr(const char *text, uint8_t *out)
{
    uint8_t d[64] = { 0 }, all[100];
    int len = strlen(text), v, i, j, x, y, bit = 0, total, best = 0, low = 1 << 30, up = 1;
    for (v = 1; v < 5 && len + 2 > ver[v].data; v++) {}
    if (v == 5) return 0;
    n = 17 + 4 * v;
    memset(m, 0, sizeof m); memset(fixed_, 0, sizeof fixed_);
    // 0100, length, bytes, 0000, then filling
    d[0] = 0x40 | len >> 4; d[1] = len << 4;
    for (i = 0; i < len; i++) { d[i + 1] |= (uint8_t)text[i] >> 4; d[i + 2] = text[i] << 4; }
    for (i = len + 2, j = 0; i < ver[v].data; i++, j++) d[i] = j & 1 ? 0x11 : 0xec;
    // blocks take turns
    {
        int b = ver[v].blocks, dl = ver[v].data / b, ec = ver[v].ec;
        uint8_t e[2][26];
        for (i = 0; i < b; i++) checkbytes(d + i * dl, dl, e[i], ec);
        for (i = 0; i < dl * b; i++) all[i] = d[i % b * dl + i / b];
        for (i = 0; i < ec * b; i++) all[dl * b + i] = e[i % b][i / b];
        total = (dl + ec) * b * 8;
    }
    for (i = 8; i < n - 8; i++) { put(i, 6, i % 2 == 0); put(6, i, i % 2 == 0); }
    square(3, 3, 4); square(n - 4, 3, 4); square(3, n - 4, 4);
    if (v > 1) square(n - 7, n - 7, 2);
    format(0);                             // keeps the place free
    for (x = n - 1; x > 0; x -= 2, up = !up) {
        if (x == 6) x--;
        for (i = 0; i < n; i++) for (j = 0; j < 2; j++) {
            y = up ? n - 1 - i : i;
            if (fixed_[y][x - j]) continue;
            m[y][x - j] = bit < total ? all[bit / 8] >> (7 - bit % 8) & 1 : 0;
            bit++;
        }
    }
    for (i = 0; i < 8; i++) {
        mask(i); format(i);
        j = penalty();
        if (j < low) { low = j; best = i; }
        mask(i);
    }
    mask(best); format(best);
    for (y = 0; y < n; y++) memcpy(out + y * n, m[y], n);
    return n;
}
