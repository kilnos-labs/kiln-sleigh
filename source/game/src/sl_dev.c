// Test runs without a browser: -script FILE plays commands at given frames on a
// clock of its own, as fast as the machine can, and measures the CPU time.
//   <frame> shot NAME.ppm | key CODE FRAMES | goto X Y ANGLE | look THINGTYPE DIST
//   <frame> give | god | bench | exit (end the level) | quit
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include "doomstat.h"
#include "doomkeys.h"
#include "i_video.h"
#include "p_local.h"
#include "g_game.h"
#include "p_saveg.h"
#include "tables.h"
#include "sl.h"

const uint8_t *sl_net_pal(void);
static struct { int frame; char cmd[12], a[200]; int b, c, done; } s[256];
static int n, frame, nrel, bench;
static struct { int frame, key; } rel[64];
static uint8_t out[SL_PACK_MAX];
static double t_all, t_pack, t_mark;
static long frames, bytes, big;

int sl_dev_open(const char *file)
{
    char l[300];
    FILE *f = fopen(file, "r");
    if (!f) return -1;
    while (n < 256 && fgets(l, sizeof l, f))
        if (sscanf(l, "%d %11s %199s %d %d", &s[n].frame, s[n].cmd, s[n].a, &s[n].b, &s[n].c) >= 2) n++;
    fclose(f);
    return 0;
}

static void shot(const char *p)
{
    FILE *f = fopen(p, "wb");
    if (!f) return;
    fprintf(f, "P6 320 200 255\n");
    for (int i = 0; i < SL_PIXELS; i++) fwrite(sl_net_pal() + 3 * I_VideoBuffer[i], 1, 3, f);
    fclose(f);
}

static void place(fixed_t x, fixed_t y, angle_t a)
{
    mobj_t *m = players[0].mo;
    P_TeleportMove(m, x, y);
    m->z = m->floorz; m->angle = a; m->momx = m->momy = 0;
    players[0].viewz = m->z + VIEWHEIGHT;
}

static void look(int type, int dist)
{
    thinker_t *t;
    for (t = thinkercap.next; t != &thinkercap; t = t->next) {
        mobj_t *m = (mobj_t *)t;
        if (t->function.acp1 != (actionf_p1)P_MobjThinker || (int)m->type != type || (m->flags & MF_CORPSE)) continue;
        for (int k = 0; k < 16; k++) {              // a free place in front of it
            angle_t a = m->angle + k * (ANG45 / 2);
            fixed_t x = m->x + dist * finecosine[a >> ANGLETOFINESHIFT], y = m->y + dist * finesine[a >> ANGLETOFINESHIFT];
            place(x, y, a + ANG180);
            if (players[0].mo->x == x && P_CheckSight(players[0].mo, m)) return;
        }
    }
}

// ---- storm: random play with a seed, to find crashes -----------------------

static uint32_t sr;
static long left;
extern int sl_storming, sl_screen_on;
static int r(int k) { sr ^= sr << 13; sr ^= sr >> 17; sr ^= sr << 5; return (int)(sr % (uint32_t)k); }

int sl_storm(const char *seed, long n_)
{
    signal(SIGALRM, (void (*)(int))abort);
    sr = strtoul(seed, NULL, 10) * 2654435761u | 1; left = n_;
    return 0;
}

static void anywhere(void)
{
    thinker_t *t;
    int k = 0, want;
    for (t = thinkercap.next; t != &thinkercap; t = t->next) if (t->function.acp1 == (actionf_p1)P_MobjThinker) k++;
    if (!k) return;
    want = r(k);
    for (t = thinkercap.next; t != &thinkercap; t = t->next) {
        mobj_t *m = (mobj_t *)t;
        if (t->function.acp1 != (actionf_p1)P_MobjThinker || want--) continue;
        for (int i = 0; i < 12; i++) {
            fixed_t x = m->x + ((r(400) - 200) << 16), y = m->y + ((r(400) - 200) << 16);
            if (!P_CheckPosition(players[0].mo, x, y) || tmceilingz - tmfloorz < players[0].mo->height) continue;
            place(x, y, sr);
            return;
        }
        return;
    }
}

// How full the fixed tables of the drawing code got, and what was played.
static int most[5], seen_kill, seen_dead, seen_map[10], seen_skill[5], seen_toy[NUMWEAPONS], seen_state[4], seen_auto, seen_menu;
static void look_at(void)
{
    extern int sl_limit(int which);
    static int alive = 1, kills;
    for (int i = 0; i < 5; i++) { int v = sl_limit(i); if (v > most[i]) most[i] = v; }
    seen_state[gamestate & 3]++; seen_auto += automapactive != 0; seen_menu += menuactive != 0;
    if (gamestate != GS_LEVEL) return;
    seen_map[gamemap % 10]++; seen_skill[gameskill]++; seen_toy[players[0].readyweapon]++;
    if (players[0].killcount > kills) seen_kill += players[0].killcount - kills;
    kills = players[0].killcount;
    if (alive && players[0].playerstate == PST_DEAD) seen_dead++;
    alive = players[0].playerstate != PST_DEAD;
}

static void storm(void)
{
    static const uint8_t keys[] = { 0xad, 0xad, 0xad, 0xaf, 0xac, 0xae, 0xa0, 0xa1, 0xa2, 0xa2, 0xa3, 0xa3, 0xa3, 0xb6, '1', '2', '3', '4', '5', '6', '7', 9, '-', '=', KEY_F5, KEY_F11 };
    static const uint8_t menu[] = { 27, 27, 13, 13, 13, 0xad, 0xaf, 0xaf, 0xac, 0xae, 'y', 'n', KEY_BACKSPACE, KEY_F2, KEY_F3, KEY_F6, KEY_F9, KEY_F1, KEY_F7, KEY_F10 };
    static int god;
    static long done;
    int k, level = gamestate == GS_LEVEL && players[0].mo;
    done++;
    if (!(done & 15)) alarm(15);           // a frame that never ends is a finding too
    if (!(done % 20000)) { fprintf(stderr, "storm frame %ld map %d state %d\n", done, gamemap, gamestate); }
    if (left-- <= 0) { printf("STORM ok, %ld frames, clock %.2f h, most: visplanes %d drawsegs %d sprites %d openings %d spechits %d; %d melted, %d deaths, levels %d %d %d, skills %d %d %d %d %d, toys %d %d %d %d %d %d %d, between %d, ending %d, title %d, map %d, menu %d\n",
        done, sl_now_ms() / 3.6e6, most[0], most[1], most[2], most[3], most[4], seen_kill, seen_dead, seen_map[1], seen_map[2], seen_map[8],
        seen_skill[0], seen_skill[1], seen_skill[2], seen_skill[3], seen_skill[4], seen_toy[0], seen_toy[1], seen_toy[2], seen_toy[3], seen_toy[4], seen_toy[5], seen_toy[wp_chainsaw],
        seen_state[1], seen_state[2], seen_state[3], seen_auto, seen_menu); exit(0); }
    look_at();
    sl_pack(I_VideoBuffer, out, !r(500));
    if (menuactive ? !r(3) : !r(6)) {
        k = menuactive ? menu[r(sizeof menu)] : keys[r(sizeof keys)];
        sl_key(r(3) != 0, k);
    }
    if (!menuactive && !r(400)) { k = menu[r(sizeof menu)]; sl_key(1, k); sl_key(0, k); }
    if (menuactive && !r(60)) { sl_release_all(); sl_key(1, 27); sl_key(0, 27); }
    if (!r(8)) sl_mouse(r(400) - 200, r(2));
    if (!r(200)) sl_next_weapon();
    if (!r(30)) sl_touch(r(3) != 0, r(800), r(480) + (r(4) ? 80 : 0) > 479 ? 479 : r(480), r(32));
    if (!r(900)) sl_release_all();
    if (!r(3000)) { sl_release_all(); sl_player_away(); }
    if (!r(2000)) { sl_screen_on = r(2); sl_screen_redraw(); }
    if (!r(4000)) G_DeferedInitNew(r(5), 1, (int[]){ 1, 2, 8 }[r(3)]);
    if (level && !r(6000)) G_ExitLevel();
    if (gamestate == GS_LEVEL && usergame && !r(2500)) { G_SaveGame(r(6), "storm"); }
    if (!r(3000)) G_LoadGame(P_SaveGameFile(r(6)));
    if (!level || menuactive) return;
    if (!r(150)) anywhere();
    if (!r(60)) players[0].mo->angle += (angle_t)r(8) << 29;
    if (!r(700)) players[0].mo->angle = (angle_t)r(8) << 29;   // exactly along the walls
    if (!r(500)) for (k = 0; k < NUMAMMO; k++) players[0].ammo[k] = players[0].maxammo[k];
    if (!r(500)) for (k = 0; k < NUMWEAPONS; k++) if (k != wp_bfg && k != wp_supershotgun) players[0].weaponowned[k] = true;
    if (!r(1500)) { for (k = 0; k < NUMCARDS; k++) players[0].cards[k] = true; }
    if (!r(1200)) { god = !god; if (god) players[0].cheats |= CF_GODMODE; else players[0].cheats &= ~CF_GODMODE; }
    if (!r(5000) && players[0].playerstate == PST_LIVE) P_DamageMobj(players[0].mo, NULL, NULL, 10000);
    if (players[0].playerstate == PST_LIVE && players[0].health < 40 && r(3)) players[0].health = players[0].mo->health = 100;
    if (!r(1500)) {                         // everything that can wake up does
        thinker_t *t;
        for (t = thinkercap.next; t != &thinkercap; t = t->next) {
            mobj_t *m = (mobj_t *)t;
            if (t->function.acp1 == (actionf_p1)P_MobjThinker && m->flags & MF_COUNTKILL && m->health > 0 && !r(3)) P_DamageMobj(m, players[0].mo, players[0].mo, r(300));
        }
    }
}

void sl_dev_frame(void)
{
    if (sl_storming) { storm(); return; }
    int i;
    double t = sl_cpu();
    if (bench) {
        size_t k;
        double p;
        t_all += t - t_mark;
        p = sl_cpu(); k = sl_pack(I_VideoBuffer, out, 0); p = sl_cpu() - p;
        t_pack += p; frames++; bytes += k; if ((long)k > big) big = k;
    }
    for (i = 0; i < nrel; i++) if (rel[i].frame == frame) sl_key(0, rel[i].key);
    for (i = 0; i < n; i++) {
        if (s[i].frame != frame || s[i].done) continue;
        s[i].done = 1;
        if (!strcmp(s[i].cmd, "shot")) shot(s[i].a);
        else if (!strcmp(s[i].cmd, "key")) { sl_key(1, atoi(s[i].a)); if (nrel < 64) { rel[nrel].frame = frame + s[i].b; rel[nrel++].key = atoi(s[i].a); } }
        else if (!strcmp(s[i].cmd, "goto")) place(atoi(s[i].a) << 16, s[i].b << 16, (angle_t)(s[i].c / 45.0 * ANG45));
        else if (!strcmp(s[i].cmd, "look")) look(atoi(s[i].a), s[i].b);
        else if (!strcmp(s[i].cmd, "god")) players[0].cheats ^= CF_GODMODE;
        else if (!strcmp(s[i].cmd, "health")) players[0].health = players[0].mo->health = atoi(s[i].a);
        else if (!strcmp(s[i].cmd, "give")) {
            for (int k = 0; k < NUMWEAPONS; k++) players[0].weaponowned[k] = k != wp_supershotgun && k != wp_bfg;
            for (int k = 0; k < NUMAMMO; k++) players[0].ammo[k] = players[0].maxammo[k];
        } else if (!strcmp(s[i].cmd, "bench")) bench = 1;
        else if (!strcmp(s[i].cmd, "exit")) G_ExitLevel();
        else if (!strcmp(s[i].cmd, "quit")) {
            if (frames) printf("BENCH frames %ld, game+render %.4f ms, pack %.4f ms, average %ld bytes, largest %ld bytes\n",
                frames, t_all * 1e3 / frames, t_pack * 1e3 / frames, bytes / frames, big);
            exit(0);
        }
    }
    frame++;
    t_mark = sl_cpu();
}
