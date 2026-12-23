// The player's settings: a small text file in the -home folder. The engine's own
// code for this is compiled out in doomgeneric.
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "sl.h"

#define FILE_ "sleigh.cfg"
extern int sfxVolume, musicVolume, mouseSensitivity, showMessages, screenblocks, detailLevel, usegamma;
static const struct { const char *name; int *at, lo, hi; } v[] = {
    { "music_volume", &musicVolume, 0, 15 }, { "sfx_volume", &sfxVolume, 0, 15 },
    { "mouse_sensitivity", &mouseSensitivity, 0, 9 }, { "show_messages", &showMessages, 0, 1 },
    { "screenblocks", &screenblocks, 3, 11 }, { "detaillevel", &detailLevel, 0, 1 }, { "usegamma", &usegamma, 0, 4 } };
#define N (int)(sizeof v / sizeof *v)
static int was[N];

void sl_config_load(void)
{
    char l[100], name[40];
    int x, i;
    FILE *f = fopen(FILE_, "r");
    while (f && fgets(l, sizeof l, f))
        if (sscanf(l, "%39s %d", name, &x) == 2)
            for (i = 0; i < N; i++) if (!strcmp(name, v[i].name) && x >= v[i].lo && x <= v[i].hi) *v[i].at = x;
    if (f) fclose(f);
    for (i = 0; i < N; i++) was[i] = *v[i].at;
}

// Writes only when something changed, and never half a file.
void sl_config_save(void)
{
    int i, same = 1, ok = 1;
    FILE *f;
    for (i = 0; i < N; i++) if (was[i] != *v[i].at) same = 0;
    if (same || !(f = fopen(FILE_ ".new", "w"))) return;
    for (i = 0; i < N; i++) if (fprintf(f, "%s %d\n", v[i].name, *v[i].at) < 0) ok = 0;
    if (fflush(f) || fsync(fileno(f))) ok = 0;
    if (fclose(f)) ok = 0;
    if (!ok || rename(FILE_ ".new", FILE_)) { remove(FILE_ ".new"); return; }
    for (i = 0; i < N; i++) was[i] = *v[i].at;
}
