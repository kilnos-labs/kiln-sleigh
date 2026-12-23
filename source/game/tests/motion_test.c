// Random storms of events for ten simulated minutes: the head must stay in the
// box, keep the limits, never have more than 300 ms planned, and come to rest.
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "../src/sl_motion.h"

static float x, y, maxv, maxa, maxx, far_;
static long moves, rests, lights, beeps;
static uint32_t end;
static int most, burst;

static void take(uint32_t now)
{
    mo_out_t o;
    int n = 0;
    while (mo_poll(now, &o)) {
        assert(++n < 8);
        if (o.kind == MO_MOVE) {
            float d = hypotf(o.move.x - x, o.move.y - y), t = o.move.ms / 1000.f, v = o.move.speed, a;
            assert(fabsf(o.move.x) <= MO_BOX && fabsf(o.move.y) <= MO_BOX);
            assert(o.move.ms >= MO_MIN && o.move.ms <= MO_AHEAD);
            assert(v > 0 && v <= MO_VMAX);
            a = v * v / (v * t - d);             // d = v t - v^2 / a
            assert(v * t > d && a <= MO_ACC * 1.001f);
            if (v > maxv) maxv = v;
            if (a > maxa) maxa = a;
            if (fabsf(o.move.x) > maxx) maxx = fabsf(o.move.x);
            if (d > far_) far_ = d;
            x = o.move.x; y = o.move.y; moves++;
            if ((int32_t)(end - now) < 0) end = now;
            end += o.move.ms;
            burst++;
        } else if (o.kind == MO_REST) { rests++; assert((int32_t)(end - now) <= 0); }
        else if (o.kind == MO_LIGHT) { lights++; assert(o.light >= -1 && o.light <= 100); }
        else if (o.kind == MO_BEEP) { beeps++; assert(o.beep); }
        assert(mo_planned(now) <= MO_AHEAD);
        if (mo_planned(now) > most) most = mo_planned(now);
    }
}

int main(void)
{
    for (int seed = 1; seed <= 20; seed++) {
        uint32_t now = seed * 0x0fffff00u, t0 = now, out = 0;      // the clock may wrap around
        srand(seed); x = y = 0; end = now;
        mo_init();
        mo_level(seed % 3 ? 100 : 40);
        mo_event(EV_WAKE, 0, 0, now);
        for (; now - t0 < 600000; now += 5 + rand() % 60) {
            int n = rand() % (seed % 2 ? 40 : 6);
            for (int i = 0; i < n; i++) {
                int ev = rand() % 13;      // EV_ALIVE only after being out
                if (ev == EV_REST && rand() % 200) ev = EV_FIRE;
                if ((ev == EV_WIN || ev == EV_DEAD) && rand() % 300) ev = EV_GLIDE;
                if (ev == EV_DEAD) out = now;     // comes back later, some way or other
                if (out && now - out > (uint32_t)(rand() % 9000)) { out = 0; if (rand() % 2) mo_event(EV_LEVEL, 0, 0, now); mo_event(EV_ALIVE, 0, 0, now); }
                mo_event(ev, rand() % 201 - (ev == EV_GLIDE ? 100 : 0), rand(), now);
                if (!(rand() % 50)) mo_event(EV_WAKE, 0, 0, now);
            }
            burst = 0;
            take(now);
            if ((now - t0) % 97 == 0) mo_level(rand() % 4 ? 100 : rand() % 101);
        }
        // rest, then nothing at all
        mo_level(100);
        mo_event(EV_REST, 0, 0, now);
        for (int i = 0; i < 100; i++) take(now += 20);
        long k = moves;
        for (int i = 0; i < 3000; i++) { mo_event(EV_FIRE, 2, 0, now); take(now += 20); }
        assert(k == moves);
        // no input for 30 s
        mo_event(EV_WAKE, 0, 0, now); mo_event(EV_FIRE, 2, 0, now);
        for (int i = 0; i < 1700; i++) take(now += 20);
        k = moves;
        for (int i = 0; i < 1000; i++) take(now += 20);
        assert(k == moves);
    }
    // the dance fills its time and ends in the middle; a death ends at the front
    uint32_t now = 1000; x = y = 0; end = now; mo_init(); mo_event(EV_WAKE, 0, 0, now); mo_event(EV_WIN, 0, 0, now);
    for (int i = 0; i < 2700; i++) take(now += 20);
    printf("after the dance: %.1f %.1f\n", x, y); assert(hypotf(x, y) < 3);
    mo_event(EV_WAKE, 0, 0, now); mo_event(EV_DEAD, 0, 0, now);
    for (int i = 0; i < 400; i++) take(now += 20);
    printf("after dying: %.1f %.1f\n", x, y); assert(y < -40);
    for (int rest = 0; rest < 2; rest++) {          // back while still playing, and after 40 s of nothing
        for (int i = 0; i < (rest ? 2000 : 10); i++) take(now += 20);
        long k = moves;
        mo_event(EV_ALIVE, 0, 0, now); mo_event(EV_WAKE, 0, 0, now);
        for (int i = 0; i < 100; i++) { mo_event(EV_GLIDE, 60, 0, now); take(now += 20); }
        printf("back: %ld moves in 2 s, at %.1f %.1f\n", moves - k, x, y);
        assert(moves - k > 3 && fabsf(x) > 10 && fabsf(y) < 3);
        mo_event(EV_DEAD, 0, 0, now);
        for (int i = 0; i < 300; i++) take(now += 20);
        assert(y < -40);
    }
    printf("ok: %ld moves, %ld rests, %ld lights, %ld beeps; top speed %.1f mm/s, acceleration %.0f mm/s2, farthest %.1f mm, longest move %.1f mm, most planned %d ms\n",
           moves, rests, lights, beeps, maxv, maxa, maxx, far_, most);
    return 0;
}
