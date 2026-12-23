// Sound and music are events: the page has the samples and the synthesizer.
#include <stdio.h>
#include <string.h>
#include "doomtype.h"
#include "i_sound.h"
#include "sounds.h"
#include "w_wad.h"
#include "z_zone.h"
#include "sl.h"
#include <stdlib.h>
#define DG_ms sl_game_ms

int use_libsamplerate = 0;
float libsamplerate_scale = 1;
static uint32_t ends[32];
static int music_on;
static snddevice_t dev[] = { SNDDEVICE_SB };

static boolean s_init(boolean prefix) { (void)prefix; return true; }
static void s_nop(void) {}

static int s_lump(sfxinfo_t *s)
{
    char n[12];
    snprintf(n, sizeof n, "ds%s", s->link ? s->link->name : s->name);
    return W_CheckNumForName(n);           // -1: we do not ship this one
}

static void s_params(int ch, int vol, int sep)
{
    static uint8_t last[32][2];
    uint8_t m[4] = { 'U', ch, vol, sep };
    if (ch < 0 || ch > 31) return;
    // Small changes are not worth a message.
    if (abs(last[ch][0] - vol) < 6 && abs(last[ch][1] - sep) < 10) return;
    last[ch][0] = vol; last[ch][1] = sep;
    sl_net_event(m, sizeof m);
}

static int s_start(sfxinfo_t *s, int ch, int vol, int sep)
{
    uint8_t m[13] = { 'S', ch, vol, sep };
    const uint8_t *d;
    int rate, n;
    if (s->lumpnum < 0 || ch < 0 || ch > 31) return -1;
    d = W_CacheLumpNum(s->lumpnum, PU_CACHE);
    if (W_LumpLength(s->lumpnum) < 9) return -1;
    rate = d[2] | d[3] << 8; n = W_LumpLength(s->lumpnum) - 8;
    ends[ch] = DG_ms() + n * 1000 / (rate ? rate : 11025) + 50;
    memcpy(m + 4, lumpinfo[s->lumpnum].name, 8);
    sl_net_event(m, 12);
    return ch;
}

static void s_stop(int ch)
{
    uint8_t m[2] = { 'X', ch };
    if (ch < 0 || ch > 31) return;
    ends[ch] = 0;
    sl_net_event(m, 2);
}
static boolean s_playing(int ch) { return ch >= 0 && ch < 32 && (int32_t)(ends[ch] - DG_ms()) > 0; }

sound_module_t DG_sound_module = { dev, 1, s_init, s_nop, s_lump, s_nop, s_params, s_start, s_stop, s_playing, NULL };

static uint8_t volume = 100;
static boolean m_init(void) { return true; }
static void m_volume(int v) { uint8_t m[2] = { 'V', v }; volume = v; sl_net_volume(v); sl_net_event(m, 2); }
static void m_pause(void) { sl_net_event("Z\1", 2); }
static void m_resume(void) { sl_net_event("Z\0", 2); }
static void *m_register(void *d, int n) { (void)n; return d; }
static void m_unregister(void *h) { (void)h; }

char sl_song[9];                          // the song now, "" for none

static int is_lump(unsigned i, void *h)
{
    return lumpinfo[i].wad_file->mapped ? lumpinfo[i].wad_file->mapped + lumpinfo[i].position == (byte *)h : lumpinfo[i].cache == h;
}

static void m_play(void *h, boolean loop)
{
    (void)loop;
    uint8_t m[12] = { 'M', 1, volume, 0 };  // always again: the title would fall silent
    unsigned i;
    for (i = 0; i < numlumps; i++)
        if (lumpinfo[i].size && is_lump(i, h)) {
            memcpy(m + 4, lumpinfo[i].name, 8);
            memcpy(sl_song, lumpinfo[i].name, 8);
            music_on = 1;
            sl_net_music(m, 12);
            return;
        }
    fprintf(stderr, "music: song not found in the data file\n");
}
static void m_stop(void) { music_on = 0; sl_song[0] = 0; sl_net_music("N", 1); }
static boolean m_playing(void) { return music_on; }

music_module_t DG_music_module = { dev, 1, m_init, s_nop, m_volume, m_pause, m_resume,
    m_register, m_unregister, m_play, m_stop, m_playing, NULL };
