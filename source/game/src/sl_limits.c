// For the tests: how many entries of the engine's fixed tables the last picture used.
#include "doomdef.h"
#include "r_local.h"
#include "p_local.h"

extern visplane_t visplanes[], *lastvisplane;

int sl_limit(int which)
{
    switch (which) {
    case 0: return lastvisplane ? (int)(lastvisplane - visplanes) : 0;
    case 1: return ds_p ? (int)(ds_p - drawsegs) : 0;
    case 2: return vissprite_p ? (int)(vissprite_p - vissprites) : 0;
    case 3: return lastopening ? (int)(lastopening - openings) : 0;
    default: return numspechit;
    }
}
