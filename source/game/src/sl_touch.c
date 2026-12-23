// The printer's own touch screen: one finger, resistive. The big areas are for
// playing, the exit field in the corner is always visible.
//
//   x: 0      160                 480   640    800
//   0  +-------+-------------------+-----------+
//      | menu  |      walk         | EXIT(hold)|   0..80
//  80  +-------+                   +-----------+
//      | turn  |                   |   turn    |
//      | left  +-------------------+   right   |  80..400
//      |       |      throw        |           |
// 400  +-------+---------+---------+-----------+
//      |  next toy       |   open door         |  400..480
//      +-----------------+---------------------+
//
// While a menu is open: top = up, bottom = down, middle = OK, left = back,
// right = change to the right.
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <unistd.h>
#include "sl.h"

// From the engine's doomkeys.h, whose other names clash with linux/input.h.
enum { G_RIGHT = 0xae, G_LEFT = 0xac, G_UP = 0xad, G_DOWN = 0xaf, G_USE = 0xa2, G_FIRE = 0xa3, G_ESC = 27, G_ENTER = 13 };

#define EXIT_HOLD 1000
#define DEBOUNCE 70

static int fd = -1, rx, ry, down, was, px, py, zone = -1, key;
static double cal[6] = { 1, 0, 0, 0, 1, 0 };
static uint32_t up_at, exit_at;
static int exiting;

enum { Z_MENU, Z_WALK, Z_EXIT, Z_LEFT, Z_RIGHT, Z_FIRE, Z_NEXT, Z_USE };

int sl_touch_open(int f, const char *c)
{
    fd = f;
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    if (c && sscanf(c, "%lf %lf %lf %lf %lf %lf", cal, cal + 1, cal + 2, cal + 3, cal + 4, cal + 5) != 6) return -1;
    return 0;
}
int sl_touch_fd(void) { return fd; }

static int find(int x, int y)
{
    if (x >= 640 && y < 80) return Z_EXIT;
    if (x < 160 && y < 80) return Z_MENU;
    if (y >= 400) return x < 400 ? Z_NEXT : Z_USE;
    if (x < 160) return Z_LEFT;
    if (x >= 640) return Z_RIGHT;
    return y < 200 ? Z_WALK : Z_FIRE;
}

static int key_for(int z, int state)
{
    if (state & SL_ST_YESNO) return z == Z_LEFT || z == Z_MENU ? 'n' : 'y';
    if (state & SL_ST_MENU) switch (z) {
        case Z_MENU: return state & SL_ST_SUB ? 0x7f : G_ESC;      // one step back
        case Z_WALK: return G_UP;
        case Z_NEXT: case Z_USE: return G_DOWN;
        case Z_LEFT: return G_LEFT;
        case Z_RIGHT: return G_RIGHT;
        default: return G_ENTER;
    }
    switch (z) {
        case Z_MENU: return G_ESC;
        case Z_WALK: return G_UP;
        case Z_LEFT: return G_LEFT;
        case Z_RIGHT: return G_RIGHT;
        case Z_USE: return G_USE;
        case Z_FIRE: return state & SL_ST_LEVEL ? state & SL_ST_DEAD ? G_USE : G_FIRE : G_ENTER;
    }
    return 0;
}

int sl_touch_play;

static void let_go(void) { if (key) sl_key(0, key); key = 0; zone = -1; exiting = 0; }

// A finger on the screen, in 800x480 pixels. Also for tests.
void sl_touch(int pressed, int x, int y, int state)
{
    int z = pressed ? find(x, y) : -1;
    if (z == zone) return;
    let_go();
    zone = z;
    if (z < 0) return;
    if (z == Z_EXIT) { exit_at = sl_now_ms(); exiting = 1; return; }
    if (state & SL_ST_LOBBY) { if (y >= 400) sl_touch_play = 1; return; }
    if (z == Z_NEXT && !(state & SL_ST_MENU)) { sl_next_weapon(); return; }
    if ((key = key_for(z, state))) sl_key(1, key);
}

// How far the exit field is held, 0..100; 100 ends the program.
int sl_touch_exit(void)
{
    uint32_t d = exiting ? sl_now_ms() - exit_at : 0;
    return d >= EXIT_HOLD ? 100 : d * 100 / EXIT_HOLD;
}

// -> 1 when there was a finger
int sl_touch_poll(int state)
{
    struct input_event e[16];
    ssize_t n;
    int any = 0;
    if (fd < 0) return 0;
    while ((n = read(fd, e, sizeof e)) > 0)
        for (size_t i = 0; i < n / sizeof *e; i++) {
            if (e[i].type == EV_ABS && (e[i].code == ABS_X || e[i].code == ABS_MT_POSITION_X)) rx = e[i].value;
            else if (e[i].type == EV_ABS && (e[i].code == ABS_Y || e[i].code == ABS_MT_POSITION_Y)) ry = e[i].value;
            else if (e[i].type == EV_KEY && e[i].code == BTN_TOUCH) { down = e[i].value != 0; if (!down) up_at = sl_now_ms(); }
            else if (e[i].type == EV_SYN && e[i].code == SYN_REPORT && down) {
                double x = cal[0] * rx + cal[1] * ry + cal[2], y = cal[3] * rx + cal[4] * ry + cal[5];
                px = x < 0 ? 0 : x > 799 ? 799 : (int)x;
                py = y < 0 ? 0 : y > 479 ? 479 : (int)y;
                was = any = 1;
                sl_touch(1, px, py, state);
            }
        }
    if (n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR)) { let_go(); fd = -1; return 0; }
    if (was && !down && sl_now_ms() - up_at >= DEBOUNCE) { was = 0; sl_touch(0, 0, 0, state); }
    return any || down;
}

// The exit field, drawn into the picture just before it goes to the screen.
// save keeps what was there: 40 x 16 bytes.
void sl_touch_mark(uint8_t *pix, uint8_t *save, int put_back)
{
    static const uint8_t font[4][5] = { { 7, 4, 6, 4, 7 }, { 5, 5, 2, 5, 5 }, { 7, 2, 2, 2, 7 }, { 7, 2, 2, 2, 2 } };
    int x, y, k, held = sl_touch_exit();
    for (y = 0; y < 16; y++) {
        uint8_t *p = pix + (y + 1) * SL_W + SL_W - 41;
        for (x = 0; x < 40; x++) {
            if (put_back) { p[x] = save[y * 40 + x]; continue; }
            save[y * 40 + x] = p[x];
            p[x] = x == 0 || y == 0 || x == 39 || y == 15 ? 4 : x * 100 / 40 < held ? 176 : 0;
            k = (x - 5) / 8;
            if (x >= 5 && k < 4 && y >= 3 && y < 13 && (x - 5) % 8 < 6 && font[k][(y - 3) / 2] >> (2 - (x - 5) % 8 / 2) & 1) p[x] = 4;
        }
    }
}
