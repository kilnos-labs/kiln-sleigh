// What the printer's screen shows while nobody is connected: a QR code with the
// address of the game page. The game stands still meanwhile.
#include <stdio.h>
#include <string.h>
#include "config.h"
#include "i_swap.h"
#include "v_video.h"
#include "i_video.h"
#include "w_wad.h"
#include "z_zone.h"
#include "sl.h"

void M_WriteText(int x, int y, char *s);
int  M_StringWidth(char *s);
#define BOX 152                            // white square, 8,6
#define BX 8
#define BY 6

static uint8_t kept[SL_PIXELS];            // the game's own picture
static int shown;
static char addr[16];
static uint32_t checked;
static int fresh;

static void middle(int x, int y, char *s) { M_WriteText(x - M_StringWidth(s) / 2, y, s); }

// Draws and puts it on the screen. port: of the page. touch: there is a touch screen
void sl_lobby_draw(int port, int touch)
{
    static uint8_t code[33 * 33], back[SL_PIXELS];
    static int n, ready;
    uint8_t save[40 * 16];
    char now[16] = "", url[48];
    const uint8_t *pal = W_CacheLumpName("PLAYPAL", PU_CACHE);
    int x, y, k;

    if (!shown) { memcpy(kept, I_VideoBuffer, SL_PIXELS); shown = 1; ready = 0; fresh = 1; }
    if (fresh || sl_now_ms() - checked > 3000) {
        checked = sl_now_ms(); fresh = 0;
        if (!sl_addr(now, sizeof now)) now[0] = 0;
        if (strcmp(now, addr)) { strcpy(addr, now); ready = 0; }
    }
    if (!ready) {
        ready = 1;
        V_DrawPatch(0, 0, W_CacheLumpName("QRBACK", PU_CACHE));
        for (y = BY; y < BY + BOX; y++) memset(I_VideoBuffer + y * SL_W + BX, 4, BOX);
        if (addr[0]) {
            snprintf(url, sizeof url, "http://%s:%d/", addr, port);
            n = sl_qr(url, code);
            k = n ? BOX / (n + 8) : 0;     // four light modules all around
            for (y = 0; y < n * k; y++) for (x = 0; x < n * k; x++)
                if (code[y / k * n + x / k]) I_VideoBuffer[(BY + (BOX - n * k) / 2 + y) * SL_W + BX + (BOX - n * k) / 2 + x] = 0;
            middle(BX + BOX / 2, BY + BOX + 2, url);
        } else {
            middle(BX + BOX / 2, BY + 50, "NO NETWORK");
            middle(BX + BOX / 2, BY + 70, "Connect the printer");
            middle(BX + BOX / 2, BY + 82, "to Wi-Fi or a cable.");
            middle(BX + BOX / 2, BY + 102, "The code comes then.");
        }
        if (touch) {
            patch_t *p = W_CacheLumpName("QRTOUCH", PU_CACHE);
            V_DrawPatch((SL_W - SHORT(p->width)) / 2, 199 - SHORT(p->height), p);
        }
        memcpy(back, I_VideoBuffer, SL_PIXELS);
    }
    // snow everywhere but on the code
    memcpy(I_VideoBuffer, back, SL_PIXELS);
    sl_snow_draw(I_VideoBuffer, BX + BOX + 1, 0, SL_W - BX - BOX - 1, 168);
    if (touch) sl_touch_mark(I_VideoBuffer, save, 0);
    sl_screen_draw(I_VideoBuffer, pal);
}

void sl_lobby_end(void)
{
    if (!shown) return;
    memcpy(I_VideoBuffer, kept, SL_PIXELS);
    shown = 0;
}
