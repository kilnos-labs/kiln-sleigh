// Sleigh the Demons: start-up, clock, input queue and the frame hook.
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "config.h"
#include "d_event.h"
#include "doomgeneric.h"
#include "doomkeys.h"
#include "doomstat.h"
#include "i_video.h"
#include "w_wad.h"
#include "z_zone.h"
#include <math.h>
#include "p_local.h"
#include "sl.h"
#include "sl_motion.h"

const uint8_t *sl_net_pal(void);
extern boolean messageToPrint_yn(void);
extern boolean M_InSubMenu(void);
static volatile sig_atomic_t stop;
static uint32_t frozen;                    // time spent with nobody watching
static uint32_t last_input;                // key or touch, wall clock
int sl_screen_on;
int sl_storm(const char *seed, long frames);
int sl_storming;
static int dev;                            // scripted run, see sl_dev.c
static uint32_t dev_ms;
int  sl_dev_open(const char *file);
void sl_dev_frame(void);

uint32_t sl_wall_ms(void);
double sl_cpu(void)
{
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
uint32_t sl_now_ms(void)
{
    if (dev) return dev_ms;                // tests run on their own clock
    return sl_wall_ms();
}
uint32_t sl_wall_ms(void)
{
    static time_t s0;
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    if (!s0) s0 = t.tv_sec - 1;
    return (uint32_t)(t.tv_sec - s0) * 1000u + t.tv_nsec / 1000000;
}
uint32_t sl_game_ms(void) { return dev ? dev_ms : sl_now_ms() - frozen; }
uint32_t DG_GetTicksMs(void) { return sl_game_ms(); }

const uint8_t *sl_lump(const char *name, size_t *len)
{
    int n = W_CheckNumForName((char *)name);
    if (n < 0) return NULL;
    *len = W_LumpLength(n);
    return W_CacheLumpNum(n, PU_CACHE);
}

const uint8_t *sl_whole(size_t *len)
{
    wad_file_t *w = lumpinfo[0].wad_file;
    if (!w->mapped) { *len = 4; return (const uint8_t *)"none"; }      // test builds
    *len = w->length;
    return w->mapped;
}

// ---- input ----------------------------------------------------------------

static uint16_t q[256];
static unsigned qr, qw;
static uint8_t held[256];
static int mdx, mbtn, mchg, mclick;
static uint32_t tic = 1, down_at[256];     // when the game got each press

static int away_menu;                      // the open menu is ours, not the player's

static void push(int down, uint8_t key) { if (qw - qr < 256) q[qw++ & 255] = down << 8 | key; }

void sl_key(int down, uint8_t key)
{
    static int enter = KEY_ENTER;
    // Between levels and in the ending the game waits for "use", people press OK.
    if (key == KEY_ENTER) {
        if (down && !held[enter]) enter = !menuactive && (gamestate == GS_INTERMISSION || gamestate == GS_FINALE) ? KEY_USE : KEY_ENTER;
        key = enter;
    }
    if (!down && !held[key]) return;
    away_menu = 0;                         // someone uses the menu
    last_input = sl_now_ms();
    held[key] = down;
    push(down, key);
}
void sl_still_held(void) { last_input = sl_now_ms(); }    // a finger that does not move

int sl_held(void)
{
    int i;
    for (i = 0; i < 256 && !held[i]; i++) {}
    return i < 256 || mbtn;
}
void sl_release_all(void)
{
    for (int i = 0; i < 256; i++) if (held[i]) { held[i] = 0; push(0, i); }
    if (mbtn) { mbtn = 0; mchg = 1; }
    mdx = 0;
}
// The player left or switched tabs: open the menu, which pauses the game.
void sl_player_away(void)
{
    if (gamestate == GS_LEVEL && !menuactive && !demoplayback) { push(1, KEY_ESCAPE); push(0, KEY_ESCAPE); away_menu = 1; }
}
// The same page again after a short gap: play goes on as if nothing happened.
void sl_player_back(void)
{
    if (away_menu && gamestate == GS_LEVEL && menuactive) { push(1, KEY_ESCAPE); push(0, KEY_ESCAPE); }
    away_menu = 0;
}
// Touch: one button walks through the weapons the player has.
void sl_next_weapon(void)
{
    static const uint8_t order[] = { wp_fist, wp_pistol, wp_shotgun, wp_chaingun, wp_missile, wp_plasma, wp_bfg };
    player_t *p = &players[consoleplayer];
    int i, k, at = 0;
    if (gamestate != GS_LEVEL || menuactive) return;
    for (i = 0; i < 7; i++) if (order[i] == p->readyweapon) at = i;
    if (p->readyweapon == wp_chainsaw) at = 0;
    for (k = 1; k < 7; k++) {
        i = (at + k) % 7;
        if (!p->weaponowned[order[i]]) continue;
        push(1, '1' + i); push(0, '1' + i);
        return;
    }
}
void sl_mouse(int dx, int b)
{
    mdx += dx; last_input = sl_now_ms();
    if (b & ~mbtn) mclick |= b;            // a short click must not get lost
    if (b != mbtn) { mbtn = b; mchg = 1; }
}

int sl_toy(void) { return players[consoleplayer].readyweapon; }
void sl_tic(void) { tic++; }               // the engine is about to ask for input

// The engine looks at the keys once per tic. Press and release in the same tic
// would cancel out, so a release waits until the press was there for one tic.
int DG_GetKey(int *pressed, unsigned char *key)
{
    static uint32_t mouse_at;
    if ((mdx || mchg || mclick) && mouse_at != tic) {
        event_t e = { ev_mouse, mbtn | mclick, mdx, 0, 0 };
        mouse_at = tic;
        mchg = mclick != 0 && !(mbtn & mclick);
        mdx = 0; mclick = 0;
        if (!menuactive) D_PostEvent(&e);
    }
    if (qr == qw) return 0;
    *pressed = q[qr & 255] >> 8; *key = q[qr & 255];
    if (*pressed) down_at[*key] = tic;
    else if (down_at[*key] == tic) return 0;
    qr++;
    return 1;
}

// ---- frames ---------------------------------------------------------------

void M_SaveDefaults(void);
static void die(void)
{
    M_SaveDefaults();
    sl_moves_off("end");
    sl_ctl_line("R\nL -\nB -\n");
    sl_net_shutdown();
    exit(0);
}
void sl_quit(void) { stop = 1; }




static int watched(void);

// Never two tunes at once. While a page has its sound on, the beeper only plays
// short cues. Without one (touch screen only, or the phone is silent) it plays the
// song of the game, again and again.
static void beeper_song(uint32_t now)
{
    static char on[9];
    static uint32_t again;
    int want = sl_song[0] && !sl_net_sound() && watched();
    char l[64], lump[12], name[32];
    int ms;
    size_t n;
    const char *p;
    if (on[0] && (!want || strcmp(on, sl_song))) { sl_ctl_line("B -\n"); on[0] = 0; }
    if (!want || (on[0] && (int32_t)(now - again) < 0)) return;
    for (p = (const char *)sl_lump("SONGS", &n); p && *p; p = strchr(p, '\n') + 1)
        if (sscanf(p, "%11s %31s %d", lump, name, &ms) == 3 && !strcmp(lump, sl_song)) {
            snprintf(l, sizeof l, "B %s\n", name);
            sl_ctl_line(l);
            again = now + ms + 1000;
            break;
        }
    strcpy(on, sl_song);
}

// What the printer should do: moves, light, beeps. The page gets the same.
static void director(void)
{
    static uint32_t beat, sample;
    static angle_t angle;
    static int resting = 1, out;
    uint32_t now = sl_now_ms();
    int playing = gamestate == GS_LEVEL && !menuactive && !paused && (sl_net_clients() || sl_touch_fd() >= 0);
    int finale = gamestate == GS_FINALE && !menuactive;
    mo_out_t o;
    char l[64];

    if (!playing && !finale && !resting) { resting = 1; mo_event(EV_REST, 0, 0, now); }
    if ((playing || finale) && resting) { resting = 0; mo_event(EV_WAKE, 0, 0, now); }
    // Out or back is read from the player, so it does not matter how he came back:
    // restart, loaded game, new game or next level.
    if (gamestate == GS_LEVEL && players[consoleplayer].mo) {
        int o2 = players[consoleplayer].playerstate != PST_LIVE;
        if (out && !o2) mo_event(EV_ALIVE, 0, 0, now);
        out = o2;
    }
    if (now - sample >= 100 && playing && players[consoleplayer].mo) {
        mobj_t *m = players[consoleplayer].mo;
        int turn = (int32_t)(m->angle - angle) / (int)(ANG90 / 160);       // 90 degrees = 160
        int side = (FixedMul(m->momx, finesine[m->angle >> ANGLETOFINESHIFT]) - FixedMul(m->momy, finecosine[m->angle >> ANGLETOFINESHIFT])) >> 11;
        int v = side - turn;
        sample = now; angle = m->angle;
        if (abs(turn) < 400) mo_event(EV_GLIDE, v > 100 ? 100 : v < -100 ? -100 : v, 0, now);
        if (now - last_input < 1000) mo_event(EV_WAKE, 0, 0, now);
        if (gamemap == 8) {
            thinker_t *t;
            int sum = 0, all = 0;
            for (t = thinkercap.next; t != &thinkercap; t = t->next) {
                mobj_t *b = (mobj_t *)t;
                if (t->function.acp1 != (actionf_p1)P_MobjThinker || b->type != MT_BRUISER) continue;
                all += mobjinfo[MT_BRUISER].spawnhealth; if (b->health > 0) sum += b->health;
            }
            if (all) mo_event(EV_BOSS, sum ? 1 + sum * 99 / all : 0, 0, now);
        }
    }
    for (int i = 0; i < 6 && mo_poll(now, &o); i++) {
        if (o.kind == MO_MOVE) {
            int x = lrintf(o.move.x * 10), y = lrintf(o.move.y * 10), v = lrintf(o.move.speed);
            uint8_t b[9] = { 'D', x, x >> 8, y, y >> 8, v, v >> 8, o.move.ms, o.move.ms >> 8 };
            snprintf(l, sizeof l, "M %.1f %.1f %d %d\n", (double)o.move.x, (double)o.move.y, v, o.move.ms);
            sl_net_event(b, sizeof b); sl_ctl_line(l);
        } else if (o.kind == MO_REST) { sl_net_event("d", 1); sl_ctl_line("R\n"); }
        else if (o.kind == MO_LIGHT) {
            uint8_t b[2] = { 'G', o.light < 0 ? 255 : o.light };
            if (o.light < 0) sl_ctl_line("L -\n"); else { snprintf(l, sizeof l, "L %d\n", o.light); sl_ctl_line(l); }
            sl_net_event(b, 2);
        } else if (o.kind == MO_BEEP && sl_net_sound()) {
            snprintf(l, sizeof l, "B %s\n", o.beep); sl_ctl_line(l);
            l[1] = 0; l[0] = 'Q'; snprintf(l + 1, sizeof l - 1, "%s", o.beep); sl_net_event(l, strlen(l));
        }
    }
    if (now - beat >= 1000) {
        beat = now;
        snprintf(l, sizeof l, "H %d %u\n", sl_net_clients(), (now - last_input) / 1000);
        sl_ctl_line(l);
    }
    sl_moves_holding();
    beeper_song(now);
    if (sl_ctl_poll()) stop = 1;
}

void sl_event(int ev, int a, int b)
{
    uint8_t m[3] = { 'E', ev, a > 255 ? 255 : a < 0 ? 0 : a };
    if (dev && !sl_storming) return;
    mo_event(ev, a, b, sl_now_ms());
    if (ev == EV_FIRE || ev == EV_HURT || ev == EV_PICKUP || ev == EV_DEAD || (ev == EV_EXPLODE && a < 600)) sl_net_event(m, 3);
}

// The screen of the printer stays alive for a minute after the last touch, even
// when no phone is connected.
static uint32_t last_page;                 // when a page was connected
static int had_page;
static int page_port = 8495;

// The QR code is on the screen from the start until a page connects, and again
// 20 s after the last one is gone. Not while someone plays with the touch screen.
static int lobby(void)
{
    uint32_t now = sl_now_ms();
    if (sl_net_clients()) { last_page = now; had_page = 1; sl_touch_play = 0; }
    if (sl_touch_play && now - last_input >= 60000) sl_touch_play = 0;
    return sl_screen_on && !sl_touch_play && (!had_page || now - last_page > 20000);
}

static int watched(void)
{
    if (lobby()) return 0;
    return sl_net_active() || (sl_touch_fd() >= 0 && sl_now_ms() - last_input < 60000);
}

static void idle_wait(void)
{
    uint32_t t = sl_now_ms(), drawn = t - 1000;
    while (!stop && !watched()) {
        int q = lobby(), held = sl_touch_exit() > 0;
        uint32_t now = sl_now_ms();
        if (q && now - drawn >= (held ? 80u : 330u)) {
            sl_lobby_draw(page_port, sl_touch_fd() >= 0);
            drawn = now;
        }
        if (q) sl_net_screens();
        sl_net_poll(held ? 40 : q ? 160 : 400);
        if (sl_touch_poll(q ? SL_ST_LOBBY : 0)) last_input = sl_now_ms();
        if (sl_touch_exit() >= 100) stop = 1;
        director();
    }
    sl_lobby_end();
    frozen += sl_now_ms() - t;
}

void DG_Init(void) {}

static int state(void)
{
    static int menu;
    int s = 0;
    if (menu && !menuactive) sl_config_save();     // the menu was closed
    menu = menuactive;
    if (menuactive) s |= SL_ST_MENU;
    if (messageToPrint_yn()) s |= SL_ST_YESNO;
    if (gamestate == GS_LEVEL) s |= SL_ST_LEVEL;
    if (automapactive) s |= SL_ST_MAP;
    if (gamestate == GS_LEVEL && players[0].playerstate == PST_DEAD) s |= SL_ST_DEAD;
    if (menuactive && M_InSubMenu()) s |= SL_ST_SUB;
    return s;
}

void DG_DrawFrame(void)
{
    static double last;
    double now, t;
    if (stop) die();
    if (dev) {
        if (sl_storming) { sl_touch_poll(state()); director(); sl_stats.lines += sl_screen_draw(I_VideoBuffer, sl_net_pal()); }
        sl_dev_frame(); dev_ms += 29; return;
    }
    sl_net_poll(0);
    if (sl_touch_poll(state())) last_input = sl_now_ms();
    if (sl_touch_exit() >= 100) stop = 1;
    if (!watched()) idle_wait();
    if (stop) die();
    director();
    sl_net_state(state());
    sl_stats.drawn++;
    if (sl_screen_on) {
        uint8_t save[40 * 16];
        int mark = sl_touch_fd() >= 0;
        t = sl_cpu();
        if (mark) sl_touch_mark(I_VideoBuffer, save, 0);
        sl_stats.lines += sl_screen_draw(I_VideoBuffer, sl_net_pal());
        if (mark) sl_touch_mark(I_VideoBuffer, save, 1);
        sl_stats.cpu_screen += sl_cpu() - t; sl_stats.shown++;
        sl_net_screens();
    }
    // When the player's connection is slow, wait for it: more frames would only
    // add delay. In printer mode nobody asks for pictures and nothing is encoded.
    if (sl_net_pictures()) {
        if (sl_net_ready()) sl_net_frame(I_VideoBuffer);
        else sl_stats.skipped++;
    }
    now = sl_cpu();
    if (last) sl_stats.cpu_total += now - last;
    last = now;
}

// The engine calls this in its waiting loops with 1 ms. Sleep to the next
// game tic instead (35 per second), the sockets are served meanwhile.
void DG_SleepMs(uint32_t ms)
{
    static uint32_t t0;
    uint32_t t = sl_game_ms(), next;
    (void)ms;
    if (stop) die();
    if (dev) { dev_ms++; return; }
    if (!t0) t0 = t;
    next = (((t - t0) * 35 / 1000 + 1) * 1000 + 34) / 35 + t0;
    if ((int32_t)(next - t) > 30) next = t + 5;
    sl_net_poll(next - t ? next - t : 1);
}
void DG_SetWindowTitle(const char *t) { (void)t; }

void G_ExitLevel(void);
static void on_signal(int s) { (void)s; stop = 1; }
static volatile sig_atomic_t test_sig;
static void on_test(int s) { test_sig = s; }

int main(int argc, char **argv)
{
    static char *av[64];
    const char *ip = "0.0.0.0", *web = "web", *screen = NULL, *cal = NULL, *home = NULL;
    int port = 8495, n = 0, i, depth = 16, fit = 0, touch = -1, ctl = -1;
    struct sigaction sa = { .sa_handler = on_signal };
    for (i = 0; i < argc && n < 60; i++) {
        if (!strcmp(argv[i], "-port") && i + 1 < argc) port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-bind") && i + 1 < argc) ip = argv[++i];
        else if (!strcmp(argv[i], "-web") && i + 1 < argc) web = argv[++i];
        else if (!strcmp(argv[i], "-screen") && i + 1 < argc) screen = argv[++i];
        else if (!strcmp(argv[i], "-storm") && i + 2 < argc) { dev = sl_storming = 1; dev_ms = 1000; if (sl_storm(argv[i + 1], atol(argv[i + 2]))) return 1; i += 2; }
        else if (!strcmp(argv[i], "-depth") && i + 1 < argc) depth = atoi(argv[++i]) == 32 ? 32 : 16;
        else if (!strcmp(argv[i], "-fit")) fit = 1;
        else if (!strcmp(argv[i], "-testsignals")) { signal(SIGUSR1, on_test); signal(SIGUSR2, on_test); }
        else if (!strcmp(argv[i], "-touch") && i + 1 < argc && !strncmp(argv[i + 1], "fd:", 3)) touch = atoi(argv[++i] + 3);
        else if (!strcmp(argv[i], "-touchcal") && i + 1 < argc) cal = argv[++i];
        else if (!strcmp(argv[i], "-ctl") && i + 1 < argc && !strncmp(argv[i + 1], "fd:", 3)) ctl = atoi(argv[++i] + 3);
        else if (!strcmp(argv[i], "-addr") && i + 1 < argc) { if (!sl_addr_set(argv[++i])) fprintf(stderr, "-addr: not an address for phones: %s\n", argv[i]); }
        else if (!strcmp(argv[i], "-home") && i + 1 < argc) home = argv[++i];
        else if (!strcmp(argv[i], "-script") && i + 1 < argc) { dev = 1; dev_ms = 1000; if (sl_dev_open(argv[++i])) return 1; }
        else av[n++] = argv[i];
    }
    #ifndef SL_HUNT                            // see tests/hunt.sh
    av[n++] = "-mmap";
#endif
    av[n++] = "-nogui";                    // no error window, stderr is enough
    sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);
    setvbuf(stdout, NULL, _IOLBF, 0);
    sl_stats.started = sl_now_ms();
    if (!dev && sl_net_init(ip, port, web)) { fprintf(stderr, "cannot listen on %s:%d\n", ip, port); return 1; }
    if (screen) { if (sl_screen_open(screen, depth, fit)) return 2; sl_screen_on = 1; }
    if (touch >= 0 && sl_touch_open(touch, cal)) { fprintf(stderr, "-touchcal needs six numbers\n"); return 1; }
    if (ctl >= 0 && sl_ctl_open(ctl)) { perror("-ctl"); return 1; }
    last_input = sl_now_ms(); page_port = port;
    mo_init(); sl_moves_start();
    // Settings and saved games are the only files we write, all in one folder.
    // The engine uses the working folder, so go there last.
    if (home) {
        static char wadpath[512], webpath[512];
        for (i = 1; i + 1 < n; i++) if (!strcmp(av[i], "-iwad") && realpath(av[i + 1], wadpath)) av[i + 1] = wadpath;
        if (realpath(web, webpath)) sl_net_web(webpath);
        if (chdir(home)) { perror(home); return 1; }
    }
    doomgeneric_Create(n, av);
    for (;;) {
        doomgeneric_Tick();
        if (!test_sig || gamestate != GS_LEVEL) continue;      // tests/music_test.mjs
        if (test_sig == SIGUSR1) G_ExitLevel(); else P_DamageMobj(players[0].mo, NULL, NULL, 10000);
        test_sig = 0;
    }
}
