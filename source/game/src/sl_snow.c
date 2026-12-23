// Falling snow, drawn over the finished view. Fixed point, no floats: about
// a hundred pixels per frame.
#include "sl.h"

#define N 110
typedef struct { int x, y, vx, vy; } flake_t;   // 1/256 of the area, 16 bits
static flake_t f[N];
static uint32_t seed = 12345;
static int shift, ready;

static int rnd(int n) { seed = seed * 1103515245u + 12345u; return (seed >> 16) % n; }

// The flakes move sideways when the player turns.
void sl_snow_turn(uint32_t angle)
{
    static uint32_t last;
    int32_t d = (int32_t)(angle - last);
    last = angle;
    if (d > 0x20000000 || d < -0x20000000) d = 0;
    shift += d >> 14;                      // 90 degrees = one screen
}

void sl_snow_draw(uint8_t *s, int x0, int y0, int w, int h)
{
    static uint32_t last;
    uint32_t t = sl_game_ms();
    int i, dt = t - last;
    last = t;
    if (dt > 100 || dt < 0) dt = 28;
    if (!ready) {
        ready = 1;
        for (i = 0; i < N; i++) {
            f[i].x = rnd(65536); f[i].y = rnd(65536);
            f[i].vy = 9 + rnd(16); f[i].vx = rnd(9) - 4;
        }
    }
    for (i = 0; i < N; i++) {
        int near = f[i].vy > 19, x, y;
        uint8_t *p;
        f[i].y += f[i].vy * dt;
        f[i].x += f[i].vx * dt + (near ? shift : shift * 3 / 4);
        if (f[i].y >= 65536) { f[i].y -= 65536; f[i].x += rnd(20000); f[i].vx = rnd(9) - 4; }
        f[i].x &= 65535;
        x = f[i].x * w >> 16; y = f[i].y * h >> 16;
        p = s + (y0 + y) * SL_W + x0 + x;
        *p = near ? 4 : 82;                // white, light grey
        if (near && x + 1 < w && y + 1 < h) { p[1] = 4; p[SL_W] = 82; p[SL_W + 1] = 84; }
    }
    shift = 0;
}
