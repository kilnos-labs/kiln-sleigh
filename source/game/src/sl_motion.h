// Motion director: turns game events into moves of a printer's toolhead, light
// levels and beeper cues. Knows nothing about the game engine or the printer.
#ifndef SL_MOTION_H
#define SL_MOTION_H
#include <stdint.h>

enum { EV_FIRE, EV_HURT, EV_EXPLODE, EV_PICKUP, EV_KILL, EV_DOOR, EV_BOSS,
       EV_LEVEL, EV_WIN, EV_DEAD, EV_GLIDE, EV_REST, EV_WAKE,
       EV_ALIVE };          // the player is back, by whatever way

// Coordinates are millimetres from the middle of the bed.
#define MO_BOX   60         // half the side of the allowed square
#define MO_VMAX  200        // mm/s
#define MO_ACC   3000       // mm/s2
#define MO_AHEAD 300        // ms of planned motion at most
#define MO_MIN   100        // ms, shortest move: at most 10 moves per second

typedef struct {
    float x, y;             // where to go, from the last target, starting and ending at rest
    float speed;            // mm/s, the highest speed of this move
    int ms;                 // how long it takes with MO_ACC
} mo_move_t;

enum { MO_NONE, MO_MOVE, MO_REST, MO_LIGHT, MO_BEEP };
typedef struct { int kind; mo_move_t move; int light; const char *beep; } mo_out_t;

void mo_init(void);
void mo_level(int percent);                 // 0 off, 40 gentle, 100 full
void mo_event(int ev, int a, int b, uint32_t now);
int  mo_poll(uint32_t now, mo_out_t *out);  // call until it returns MO_NONE
int  mo_planned(uint32_t now);              // ms of motion not yet finished
#endif
