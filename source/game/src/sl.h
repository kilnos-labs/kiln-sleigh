// Sleigh the Demons: platform layer, shared declarations.
// Everything that is not the game engine lives in src/sl_*.c.
// GPL-2.0, see LICENSE.
#ifndef SL_H
#define SL_H
#include <stdint.h>
#include <stddef.h>

#define SL_W 320
#define SL_H_ 200
#define SL_PIXELS (SL_W * SL_H_)

// State bits sent with every frame, the page adapts its touch buttons.
#define SL_ST_MENU   1   // menu is open
#define SL_ST_YESNO  2   // a yes/no question is shown
#define SL_ST_LEVEL  4   // in a level
#define SL_ST_MAP    8   // map is shown
#define SL_ST_DEAD   16  // player is dead, "use" restarts
#define SL_ST_SUB    64  // a menu below the main menu: "back" goes one step
#define SL_ST_LOBBY  32  // QR code on the screen, never sent to a page

// sl_codec.c: packs a frame against the previous one.
size_t sl_pack(const uint8_t *cur, uint8_t *out, int key);
#define SL_PACK_MAX (SL_PIXELS + SL_PIXELS / 128 + 64)

// sl_net.c: HTTP and WebSocket server, single thread, non-blocking.
int  sl_net_init(const char *bind_ip, int port, const char *webdir);
void sl_net_poll(int timeout_ms);          // waits for sockets or the timeout
int  sl_net_active(void);                  // clients that want pictures now
int  sl_net_pictures(void);                // clients that show the picture themselves
int  sl_net_ready(void);                   // player can take another frame
void sl_net_frame(const uint8_t *pix);     // encode and send
void sl_net_state(int state);              // told once when it changes
void sl_net_screens(void);                 // pages that stand in for the screen
void sl_net_palette(const uint8_t *rgb768);
void sl_net_event(const void *msg, size_t len);   // sound events
void sl_net_music(const void *msg, size_t len);   // remembered for newcomers
void sl_net_volume(int v);                 // kept for pages that come later
void sl_net_shutdown(void);
extern char sl_song[9];

// sl_main.c
void sl_key(int down, uint8_t key);
void sl_release_all(void);
void sl_still_held(void);
int  sl_held(void);                        // any key down?
void sl_player_away(void);
void sl_player_back(void);
void sl_next_weapon(void);
void sl_mouse(int dx, int buttons);
uint32_t sl_now_ms(void);                  // wall clock, never paused
uint32_t sl_game_ms(void);                 // game clock, stands still while nobody watches
const uint8_t *sl_lump(const char *name, size_t *len);   // use at once, do not keep
const uint8_t *sl_whole(size_t *len);      // the whole data file
typedef struct {
    uint64_t drawn, frames, skipped, keyframes, bytes_raw, bytes_out;
    uint64_t shown, lines;                 // pictures put on the screen, lines changed
    double cpu_pack, cpu_screen, cpu_view, cpu_total;  // seconds
    double pack_max;
    uint32_t started;
} sl_stats_t;
extern sl_stats_t sl_stats;
extern int sl_screen_on;                   // printer mode: picture on the screen
double sl_cpu(void);

// sl_screen.c: the printer's 800x480 screen, or a file that stands in for it.
#define SL_SCREEN_W 800
#define SL_SCREEN_H 480
int  sl_screen_open(const char *path, int depth, int fit);
int  sl_screen_ok(void);
void sl_screen_redraw(void);
int  sl_screen_draw(const uint8_t *pix, const uint8_t *rgb768);
size_t sl_screen_read(uint32_t *since, uint8_t *out, size_t max);

// sl_touch.c: the printer's own touch screen.
int  sl_touch_open(int fd, const char *cal);
int  sl_touch_fd(void);
void sl_touch(int pressed, int x, int y, int state);
int  sl_touch_poll(int state);
int  sl_touch_exit(void);
void sl_touch_mark(uint8_t *pix, uint8_t *save, int put_back);

// sl_ctl.c: lines to and from the program that owns the printer.
int  sl_ctl_open(int fd);
int  sl_ctl_fd(void);
void sl_ctl_line(const char *s);
int  sl_ctl_poll(void);
extern int sl_allowed;

// sl_net.c, for the above
void sl_net_roles(void);
void sl_net_web(const char *dir);
int  sl_net_clients(void);
int  sl_net_sound(void);                   // pages with their sound on
void sl_tic(void);
int  sl_toy(void);
void sl_quit(void);                        // clean end, exit code 0

// sl_moves.c: may the toolhead move?
void sl_moves_start(void);
void sl_moves_tell(int client);
void sl_moves_line(const char *s);
void sl_moves_off(const char *reason);     // player takeover newpage away end
int  sl_moves_hold(void);
int  sl_moves_holding(void);
void sl_moves_resume(void);
void sl_moves_ask(int client, int want, int confirmed, uint32_t ms);
void sl_net_to(int client, const void *msg, size_t len);

// sl_qr.c, sl_addr.c, sl_lobby.c: the way in for the phone
int  sl_qr(const char *text, uint8_t *out);
int  sl_addr_set(const char *a);
int  sl_addr(char *out, size_t max);
void sl_lobby_draw(int port, int touch);
void sl_lobby_end(void);
extern int sl_touch_play;                  // someone chose the touch screen

// sl_config.c
void sl_config_load(void);
void sl_config_save(void);

// sl_snow.c: snowfall over the view while the player is outdoors.
void sl_snow_draw(uint8_t *screen, int x, int y, int w, int h);
#endif
