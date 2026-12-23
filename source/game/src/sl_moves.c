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

#define GRACE 10000                        // ms in which the same page may come back

static int st = NA, pct = 255, level = 100, asked, hold;
static uint32_t hold_at;
static char why[124];

static void tell(int one)                  // one: a page, or -1 for all
{
    uint8_t m[5 + sizeof why] = { 'W', st, pct, level, sl_ctl_fd() >= 0 };
    size_t n = strlen(why);
    memcpy(m + 5, why, n);
    if (one < 0) sl_net_event(m, 5 + n); else sl_net_to(one, m, 5 + n);
}
void sl_moves_tell(int client) { tell(client); }

static void apply(void) { mo_level(!hold && (sl_ctl_fd() < 0 || st == ON) ? level : 0); }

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
    if (st != ON && st != HOMING) hold = 0;
    if (st != HOMING && st != ON) { asked = 0; level = sl_ctl_fd() >= 0 ? 0 : level; }
    apply(); tell(-1);
}

// New player, player gone, end: whatever was agreed before is over.
void sl_moves_off(const char *reason)
{
    char l[40];
    if (sl_ctl_fd() < 0) return;
    if (asked || st == ON || st == HOMING) { snprintf(l, sizeof l, "W motion 0 %s\n", reason); sl_ctl_line(l); }
    asked = hold = 0; level = 0;
    apply(); tell(-1);
}

// The player's page is gone. A phone often loses its connection for a second: the head
// stops now, and the same page may go on without a new question.
// -> 1 when that is so
int sl_moves_hold(void)
{
    if (hold) return 1;                    // hidden first, then the connection: one gap
    if (sl_ctl_fd() < 0 || !level || (st != ON && st != HOMING && !asked)) { sl_moves_off("away"); return 0; }
    hold = 1; hold_at = sl_now_ms();
    sl_ctl_line("W hold\n");
    apply();
    return 1;
}
int sl_moves_holding(void)
{
    if (hold && sl_now_ms() - hold_at > GRACE) sl_moves_off("away");
    return hold;
}
void sl_moves_resume(void)
{
    if (!hold) return;
    hold = 0;
    sl_ctl_line("W resume\n");
    apply(); tell(-1);
}

// From the page of the player. ms: how long it has been the player
void sl_moves_ask(int client, int want, int confirmed, uint32_t ms)
{
    if (sl_ctl_fd() < 0 || st == NA) return;
    want = want > 40 ? 100 : want > 0 ? 40 : 0;
    if (!want) { sl_moves_off("player"); return; }
    if (st == ON || st == HOMING || asked) { level = want; apply(); tell(-1); return; }
    if (!confirmed) return;                // nothing moves without the question
    if (ms < SETTLE) { strcpy(why, "Please wait a few seconds and try again."); tell(client); why[0] = 0; return; }
    why[0] = 0; asked = 1; level = want;
    sl_ctl_line("W motion 1\n");
    apply(); tell(-1);
}
