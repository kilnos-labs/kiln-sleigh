// Switching the toolhead moves on and off. The page asks, the program that owns the
// printer decides and says how it stands. They are off at every start, for every new
// page and for every new player.
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sl.h"
#include "sl_motion.h"

enum { NA, OFF, HOMING, ON, FAIL };
#define SETTLE 5000                        // ms the page must have been the player

static int st = NA, pct = 255, level = 100, asked;
static char why[124];

static void tell(int one)                  // one: a page, or -1 for all
{
    uint8_t m[5 + sizeof why] = { 'W', st, pct, level, sl_ctl_fd() >= 0 };
    size_t n = strlen(why);
    memcpy(m + 5, why, n);
    if (one < 0) sl_net_event(m, 5 + n); else sl_net_to(one, m, 5 + n);
}
void sl_moves_tell(int client) { tell(client); }

static void apply(void) { mo_level(sl_ctl_fd() < 0 || st == ON ? level : 0); }

void sl_moves_start(void) { if (sl_ctl_fd() >= 0) level = 0; apply(); }

// A line from the owner of the printer, behind "S motion "
void sl_moves_line(const char *s)
{
    char *w = why;
    why[0] = 0; pct = 255;
    if (!strncmp(s, "off", 3)) st = OFF;
    else if (!strncmp(s, "homing", 6)) { st = HOMING; if (s[6] == ' ') pct = atoi(s + 7) < 0 ? 0 : atoi(s + 7) > 100 ? 100 : atoi(s + 7); }
    else if (!strncmp(s, "on", 2)) st = ON;
    else if (!strncmp(s, "fail", 4)) {
        st = FAIL;
        for (s += 4; *s == ' '; s++) {}
        for (; *s && w < why + sizeof why - 1; s++) *w++ = isprint((unsigned char)*s) ? *s : ' ';
        *w = 0;
        if (!why[0]) strcpy(why, "It did not work.");
    } else st = NA;
    if (st != HOMING && st != ON) { asked = 0; level = sl_ctl_fd() >= 0 ? 0 : level; }
    apply(); tell(-1);
}

// New player, player gone, end: whatever was agreed before is over.
void sl_moves_off(void)
{
    if (sl_ctl_fd() < 0) return;
    if (asked || st == ON || st == HOMING) sl_ctl_line("W motion 0\n");
    asked = 0; level = 0;
    apply(); tell(-1);
}

// From the page of the player. ms: how long it has been the player
void sl_moves_ask(int client, int want, int confirmed, uint32_t ms)
{
    if (sl_ctl_fd() < 0 || st == NA) return;
    want = want > 40 ? 100 : want > 0 ? 40 : 0;
    if (!want) { sl_moves_off(); return; }
    if (st == ON || asked) { level = want; apply(); tell(-1); return; }
    if (!confirmed) return;                // nothing moves without the question
    if (ms < SETTLE) { strcpy(why, "Please wait a few seconds and try again."); tell(client); why[0] = 0; return; }
    why[0] = 0; asked = 1; level = want;
    sl_ctl_line("W motion 1\n");
    apply(); tell(-1);
}
