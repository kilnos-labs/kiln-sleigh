// Replaces the engine's i_video.c: the 320x200 8-bit picture is used as it is,
// no conversion and no scaling here.
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include "config.h"
#include "d_event.h"
#include "doomgeneric.h"
#include "i_video.h"
#include "v_video.h"
#include "tables.h"
#include "z_zone.h"
#include "sl.h"

byte *I_VideoBuffer = NULL;
boolean screensaver_mode = false, screenvisible;
float mouse_acceleration = 2.0;
int mouse_threshold = 10, usegamma = 0, usemouse = 1;
static byte rgb[768];
void I_GetEvent(void);
void I_InitInput(void);

void I_InitGraphics(void)
{
    I_VideoBuffer = Z_Malloc(SCREENWIDTH * SCREENHEIGHT, PU_STATIC, NULL);
    memset(I_VideoBuffer, 0, SCREENWIDTH * SCREENHEIGHT);
    screenvisible = true;
    I_InitInput();
}
void I_ShutdownGraphics(void) {}
void I_StartFrame(void) {}
void I_StartTic(void) { sl_tic(); I_GetEvent(); }
void I_UpdateNoBlit(void) {}
void I_FinishUpdate(void) { DG_DrawFrame(); }
void I_ReadScreen(byte *scr) { memcpy(scr, I_VideoBuffer, SCREENWIDTH * SCREENHEIGHT); }

void I_SetPalette(byte *p)
{
    byte n[768];
    for (int i = 0; i < 768; i++) n[i] = gammatable[usegamma][p[i]];
    if (!memcmp(n, rgb, 768)) return;
    memcpy(rgb, n, 768);
    sl_net_palette(rgb);
}

int I_GetPaletteIndex(int r, int g, int b)
{
    int i, best = 0, bd = INT_MAX;
    for (i = 0; i < 256; i++) {
        int x = r - rgb[i * 3], y = g - rgb[i * 3 + 1], z = b - rgb[i * 3 + 2];
        int d = x * x + y * y + z * z;
        if (d < bd) { bd = d; best = i; }
    }
    return best;
}
void I_BeginRead(void) {}
void I_EndRead(void) {}
void I_SetWindowTitle(char *t) { (void)t; }
void I_GraphicsCheckCommandLine(void) {}
void I_SetGrabMouseCallback(grabmouse_callback_t f) { (void)f; }
void I_EnableLoadingDisk(void) {}
void I_BindVideoVariables(void) {}
void I_DisplayFPSDots(boolean on) { (void)on; }
void I_CheckIsScreensaver(void) {}
