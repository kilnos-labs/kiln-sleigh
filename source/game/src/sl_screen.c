// The printer's own screen: scales the 320x200 picture to an 800x480 target of
// 16 or 32 bits per pixel. The target is /dev/fb0, or a plain memory-mapped file
// (here, where the page /screen shows it).
//
// fill: 2.5 x 2.4, the whole screen. fit: 2.4 x 2.4, 768 wide with black bars.
// No multiplication or division per pixel: 2 pixels become 5, or 5 become 12.
// A line that did not change is not touched.
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <linux/fb.h>
#include "sl.h"

static uint8_t *fb;
static int fw, fh, bpp, pitch, fit;
static uint8_t old[SL_PIXELS];
static uint8_t old_rgb[768];
static int all_dirty = 1;
static uint32_t lut[256];
static uint32_t line[SL_SCREEN_W + 16];
static uint32_t stamp[SL_H_], now = 1;     // for the /screen page
static const uint8_t rows[5] = { 3, 2, 3, 2, 2 };   // 5 lines become 12

// path: /dev/fb0, fd:N for one that is open already, or a file name; for a file the size is 800x480 and depth 16 or 32
int sl_screen_open(const char *path, int depth, int fit_mode)
{
    struct fb_var_screeninfo v;
    struct fb_fix_screeninfo f;
    int given = !strncmp(path, "fd:", 3), dev = given || !strncmp(path, "/dev/", 5);
    int fd = given ? atoi(path + 3) : open(path, O_RDWR | O_CLOEXEC | (dev ? 0 : O_CREAT), 0600);
    if (fd < 0) { perror(path); return -1; }
    if (given && ioctl(fd, FBIOGET_VSCREENINFO, &v)) dev = 0;           // a plain file, for tests
    if (dev) {
        if (ioctl(fd, FBIOGET_VSCREENINFO, &v) || ioctl(fd, FBIOGET_FSCREENINFO, &f)) { perror(path); close(fd); return -1; }
        fw = v.xres; fh = v.yres; bpp = v.bits_per_pixel; pitch = f.line_length;
    } else {
        fw = SL_SCREEN_W; fh = SL_SCREEN_H; bpp = depth; pitch = fw * bpp / 8;
        if (ftruncate(fd, (off_t)pitch * fh)) { perror(path); close(fd); return -1; }
    }
    if (fw != SL_SCREEN_W || fh != SL_SCREEN_H || (bpp != 16 && bpp != 32)) {
        fprintf(stderr, "%s: %dx%d with %d bits is not supported\n", path, fw, fh, bpp);
        close(fd); return -1;
    }
    fb = mmap(NULL, (size_t)pitch * fh, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (fb == MAP_FAILED) { fb = NULL; return -1; }
    fit = fit_mode;
    memset(fb, 0, (size_t)pitch * fh);
    return 0;
}

int sl_screen_ok(void) { return fb != NULL; }
void sl_screen_redraw(void) { all_dirty = 1; }

#define EXPAND(T) do { \
    T *d = (T *)line; \
    if (fit) for (x = 0; x < SL_W; x += 5, s += 5, d += 12) { \
        T a = lut[s[0]], b = lut[s[1]], c = lut[s[2]], e = lut[s[3]], g = lut[s[4]]; \
        d[0] = d[1] = d[2] = a; d[3] = d[4] = b; d[5] = d[6] = d[7] = c; d[8] = d[9] = e; d[10] = d[11] = g; \
    } else for (x = 0; x < SL_W; x += 2, s += 2, d += 5) { \
        T a = lut[s[0]], b = lut[s[1]]; \
        d[0] = d[1] = d[2] = a; d[3] = d[4] = b; \
    } } while (0)

// -> number of picture lines that changed
int sl_screen_draw(const uint8_t *pix, const uint8_t *rgb)
{
    int i, x, y, k, n = 0;
    uint8_t *d = fb;
    size_t len = (fit ? 768 : 800) * (bpp / 8), left = fit ? 16 * (bpp / 8) : 0;
    if (!fb) return 0;
    if (memcmp(rgb, old_rgb, 768)) { memcpy(old_rgb, rgb, 768); all_dirty = 1; }
    if (all_dirty)
        for (i = 0; i < 256; i++, rgb += 3)
            lut[i] = bpp == 32 ? 0xff000000u | rgb[0] << 16 | rgb[1] << 8 | rgb[2]
                               : (uint32_t)((rgb[0] >> 3) << 11 | (rgb[1] >> 2) << 5 | rgb[2] >> 3);
    now++;
    for (y = 0; y < SL_H_; y++, pix += SL_W) {
        const uint8_t *s = pix;
        int r = rows[y % 5];
        if (!all_dirty && !memcmp(s, old + y * SL_W, SL_W)) { d += r * pitch; continue; }
        memcpy(old + y * SL_W, s, SL_W);
        if (bpp == 32) EXPAND(uint32_t); else EXPAND(uint16_t);
        // The line is made in cached memory, the screen only gets block writes.
        for (k = 0; k < r; k++, d += pitch) memcpy(d + left, line, len);
        stamp[y] = now;
        n++;
    }
    all_dirty = 0;
    return n;
}

// For the page /screen: the lines newer than *since, read back from the target,
// as 16-bit pixels: line number, count of screen lines, 800 pixels.
size_t sl_screen_read(uint32_t *since, uint8_t *out, size_t max)
{
    size_t n = 0;
    int y, x, top = 0;
    for (y = 0; fb && y < SL_H_; y++) {
        int r = rows[y % 5];
        if (stamp[y] > *since || !*since) {
            const uint8_t *p = fb + top * pitch;
            uint16_t *d;
            if (n + 4 + SL_SCREEN_W * 2 > max) break;
            out[n] = top; out[n + 1] = top >> 8; out[n + 2] = r; out[n + 3] = 0;
            d = (uint16_t *)(out + n + 4);
            if (bpp == 16) memcpy(d, p, SL_SCREEN_W * 2);
            else for (x = 0; x < SL_SCREEN_W; x++) {
                uint32_t v = ((const uint32_t *)p)[x];
                d[x] = (v >> 19 & 31) << 11 | (v >> 10 & 63) << 5 | (v >> 3 & 31);
            }
            n += 4 + SL_SCREEN_W * 2;
        }
        top += r;
    }
    *since = now;
    return n;
}
