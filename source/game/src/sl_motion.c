// See sl_motion.h. At any time there is one base position (it follows turning and
// strafing) and at most one pattern (kick, shake, dance...) on top of it. A new
// event replaces a pattern of the same or lower rank and is dropped otherwise, so
// nothing can pile up. Every move starts and ends at rest.
#include <math.h>
#include <stddef.h>
#include "sl_motion.h"

#define CHUNK 200                           // ms, longest single move

typedef struct { int8_t x, y; int16_t ms; } step_t;   // offset in mm, wished time

static const step_t kick_big[] = { { 0, -20, 130 }, { 0, -13, 180 }, { 0, -5, 180 }, { 0, 0, 160 } };
static const step_t kick_small[] = { { 0, -6, 100 }, { 0, 0, 120 } };
static const step_t shake[] = { { 7, 2, 100 }, { -7, -2, 100 }, { 6, -2, 100 }, { -5, 2, 100 }, { 3, 0, 100 }, { 0, 0, 100 } };
static const step_t rumble[] = { { 6, 0, 100 }, { 0, 6, 100 }, { -6, 0, 100 }, { 0, -6, 100 }, { 4, 0, 100 }, { 0, 4, 100 }, { -3, 0, 100 }, { 0, 0, 100 } };
static const step_t hop[] = { { 0, 7, 110 }, { 0, 0, 130 } };
static const step_t nudge[] = { { 5, 0, 120 }, { 0, 0, 140 } };
static const step_t tick[] = { { 0, 3, 100 }, { 0, 0, 100 } };
// The ending song, "We Wish You a Merry Christmas": 184 beats a minute, three in a
// bar. A bow for its two bars of introduction, then eight bars of waltz, eight bars
// with the star, eight of waltz. That is played twice, without the bow.
#define BEAT 326
#define WALTZ(d) { d * 24, 6, BEAT }, { d * 14, -4, BEAT }, { d * 8, 2, BEAT }
#define WALTZ8 WALTZ(-1), WALTZ(1), WALTZ(-1), WALTZ(1), WALTZ(-1), WALTZ(1), WALTZ(-1), { 14, 14, BEAT }, { 0, 0, BEAT }, { 0, 0, BEAT }
#define AFTER_BOW 2
static const step_t dance[] = {
    { 0, -14, 3 * BEAT }, { 0, 0, 3 * BEAT },
    WALTZ8,
    { 0, 38, 3 * BEAT }, { 22, -31, 3 * BEAT }, { -36, 12, 3 * BEAT }, { 36, 12, 3 * BEAT }, { -22, -31, 3 * BEAT }, { 0, 38, 3 * BEAT },
    { 0, 38, BEAT }, { 0, 0, 2 * BEAT }, { 0, 0, 3 * BEAT },
    WALTZ8,
};
static const step_t sink[] = { { 0, -10, 600 }, { 0, -20, 600 }, { 0, -30, 700 }, { 0, -40, 800 }, { 0, -50, 900 } };

typedef struct { const step_t *s; int n, rank; } pat_t;
#define P(a, r) { a, sizeof a / sizeof *a, r }
static const pat_t pats[] = { P(kick_big, 3), P(kick_small, 2), P(shake, 5), P(rumble, 4), P(hop, 1), P(nudge, 1), P(tick, 0), P(dance, 7), P(sink, 8) };
enum { KICK, KICKS, SHAKE, RUMBLE, HOP, NUDGE, TICK, DANCE, SINK, NPAT };

static struct {
    float x, y;                             // last target sent
    float gx, gy, tx;                       // base position, target of the glide
    int pat, step, left, scale, repeat;
    int level, resting, said_rest;
    int boss;                               // 0: none, else 1..100 share of health left
    int side, stay;
    uint32_t busy, last_input, last_boss, glide_at;
    int light, light_to, light_sent;
    uint32_t light_at, beep_at;
    const char *beep;
} m;

void mo_init(void)
{
    m.x = m.y = m.gx = m.gy = m.tx = 0;
    m.pat = -1; m.step = m.left = m.repeat = m.boss = m.stay = 0;
    m.level = 100; m.resting = 1; m.said_rest = 1; m.side = 1;
    m.busy = m.last_input = m.last_boss = m.glide_at = m.light_at = 0;
    m.light = m.light_to = m.light_sent = -1;
    m.beep = NULL;
}

void mo_level(int p) { m.level = p < 0 ? 0 : p > 100 ? 100 : p; }
int mo_planned(uint32_t now) { int d = (int32_t)(m.busy - now); return d > 0 ? d : 0; }

static void play(int p, int scale)
{
    if (m.pat >= 0 && pats[p].rank < pats[m.pat].rank) return;   // something bigger is going on
    m.pat = p; m.step = m.left = 0; m.scale = scale > 100 ? 100 : scale; m.repeat = 0;
}

static void light(int v) { m.light = v; }

void mo_event(int ev, int a, int b, uint32_t now)
{
    (void)b;
    if (ev == EV_REST) {                    // menu, pause, nobody there
        m.resting = 1; m.pat = -1; m.boss = 0; m.light_to = -1; m.light = -1; m.beep = NULL;
        return;
    }
    if (ev == EV_WAKE) {
        if (m.resting && m.said_rest) { m.busy = m.light_at = m.last_boss = now; }
        if (m.resting) { m.light_to = 60; m.light = 60; m.stay = 0; m.gx = m.x; m.gy = m.y; }
        m.resting = 0; m.last_input = now;
        return;
    }
    if (ev == EV_ALIVE) {                   // nothing of the "out" state may stay
        m.stay = 0; m.boss = 0; m.gy = 0; m.tx = 0;
        if (m.pat == SINK) { m.pat = -1; m.step = m.left = 0; }
        m.gx = m.level ? m.x * 100 / m.level : 0;       // goes on from where the head is
        m.last_input = now;
        if (!m.resting) { m.light_to = 60; light(100); }
        return;
    }
    if (m.resting) return;
    switch (ev) {
    case EV_GLIDE:                          // a: -100..100, turning and strafing
        if (a) m.last_input = now;
        m.tx += a * .16f;
        if (m.tx > 42) m.tx = 42;
        if (m.tx < -42) m.tx = -42;
        break;
    case EV_FIRE:                           // a: number of the toy
        m.last_input = now;
        if (a == 2 || a == 4) { play(KICK, a == 4 ? 100 : 85); light(100); }
        else { play(KICKS, a == 3 || a == 5 ? 70 : 100); light(80); }
        break;
    case EV_HURT: play(SHAKE, 35 + a * 2); light(15); m.beep = "hurt"; break;
    case EV_EXPLODE: if (a < 1200) { play(RUMBLE, 100 - a / 15); light(100); } break;
    case EV_PICKUP: play(HOP, 100); m.beep = "pickup"; break;
    case EV_KILL: play(TICK, 100); light(90); break;
    case EV_DOOR: play(NUDGE, 80); break;
    case EV_BOSS: m.boss = a; break;
    case EV_LEVEL: m.boss = 0; m.beep = "level"; if (!m.stay) { m.light_to = 60; light(100); } break;
    case EV_WIN: m.boss = 0; m.tx = m.gx = 0; m.gy = 0; play(DANCE, 100); m.repeat = 1; m.light_to = 100; m.last_input = now; break;
    case EV_DEAD: m.boss = 0; m.tx = 0; play(SINK, 100); m.stay = 1; m.beep = "dead"; m.light_to = 20; break;
    }
}

static float box(float v) { return v > MO_BOX ? MO_BOX : v < -MO_BOX ? -MO_BOX : v; }

// One move, starting and ending at rest, never longer than fits in the plan.
static int go(float x, float y, int ms, uint32_t now, mo_out_t *o)
{
    float dx, dy, d, t, v, a = MO_ACC * .98f, most;
    x = box(x); y = box(y);
    dx = x - m.x; dy = y - m.y; d = sqrtf(dx * dx + dy * dy);
    if (d < .5f) return 0;
    if (ms < MO_MIN) ms = MO_MIN;
    if (ms > CHUNK) ms = CHUNK;
    t = ms / 1000.f;
    // Farther than possible in this time: go only a part of the way.
    most = MO_VMAX * .98f * (t - MO_VMAX * .98f / a);
    if (t < 2 * MO_VMAX * .98f / a) most = a * t * t / 4;
    if (d > most) { dx *= most / d; dy *= most / d; d = most; }
    v = a * a * t * t - 4 * a * d;
    v = (a * t - sqrtf(v > 0 ? v : 0)) / 2;
    m.x += dx; m.y += dy;
    if ((int32_t)(m.busy - now) < 0) m.busy = now;
    m.busy += ms;
    o->kind = MO_MOVE; o->move.x = m.x; o->move.y = m.y; o->move.speed = v; o->move.ms = ms;
    m.said_rest = 0;
    return 1;
}

int mo_poll(uint32_t now, mo_out_t *o)
{
    int planned;
    float k = m.level / 100.f, want;
    o->kind = MO_NONE;

    if (m.resting && m.said_rest) m.busy = now;            // also right after the start
    planned = mo_planned(now);
    if (m.beep) {                           // one cue at a time
        const char *b = m.beep;
        m.beep = NULL;
        if (now - m.beep_at > 500 || b[0] == 'd') { m.beep_at = now; o->kind = MO_BEEP; o->beep = b; return o->kind; }
    }
    if (m.light != m.light_sent && (m.resting || (int32_t)(now - m.light_at) >= 0)) {
        o->kind = MO_LIGHT; o->light = m.light_sent = m.light; m.light_at = now + 100;
        return o->kind;
    }
    if (m.light != m.light_to && (int32_t)(now - m.light_at) >= 0) {       // back in steps
        int d = m.light_to - m.light;
        m.light += d > 15 ? 15 : d < -15 ? -15 : d;
    }
    if (!m.resting && m.pat < 0 && now - m.last_input > 30000) {
        m.resting = 1; m.light_to = m.light = -1;
    }
    if (m.resting || !m.level) {
        if (!m.said_rest && !planned) { m.said_rest = 1; o->kind = MO_REST; m.pat = -1; }
        return o->kind;
    }
    if (planned > MO_AHEAD - CHUNK) return MO_NONE;                        // enough for now

    // the base follows the player and drifts back to the middle
    if (now - m.glide_at > 100) { m.glide_at = now; m.tx *= .93f; if (fabsf(m.tx) < 1) m.tx = 0; }

    // boss level: walking up and down, faster when the boss gets weaker
    if (m.boss && m.pat < 0 && !m.stay) {
        int half = 350 + m.boss * 9;                                       // ms from side to side
        if (now - m.last_boss > (uint32_t)half) { m.last_boss = now; m.side = -m.side; }
        want = m.side * 34;
    } else want = m.tx;

    if (m.pat >= 0) {
        const pat_t *p = &pats[m.pat];
        const step_t *st = &p->s[m.step];
        float q = m.scale / 100.f * k, x = m.gx * k + st->x * q, y = m.gy * k + st->y * q;
        int ms;
        if (!m.left) m.left = st->ms;
        ms = m.left > CHUNK ? (m.left < CHUNK + MO_MIN ? m.left / 2 : CHUNK) : m.left;
        // long steps are cut, each part gets its share of the way
        if (!go(m.x + (x - m.x) * ms / m.left, m.y + (y - m.y) * ms / m.left, ms, now, o)) {
            if ((int32_t)(m.busy - now) < 0) m.busy = now;
            m.busy += ms;                   // a held note
        }
        m.left -= ms;
        if (m.left <= 0) {
            m.left = 0;
            if (++m.step >= p->n) {
                m.step = m.pat == DANCE ? AFTER_BOW : 0;
                if (m.repeat) m.repeat--;
                else { if (m.pat == SINK) m.gy = -50; m.pat = -1; }
            }
        }
        return o->kind;
    }
    if (m.stay) return MO_NONE;
    if (m.gy != 0) m.gy = 0;
    if (fabsf(want - m.gx) > 1.5f || fabsf(m.gx * k - m.x) > 1 || fabsf(m.y) > 1) {
        m.gx = want;
        go(m.gx * k, 0, 200, now, o);
    }
    return o->kind;
}
