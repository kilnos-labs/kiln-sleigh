#!/usr/bin/env python3
"""Writes a G-code storm for the move macros: what a broken or hostile game
could send, mixed with everything that could shift coordinates or limits.

usage: tools/storm.py SEED LINES > storm.gcode
"""
import random
import sys

rng = random.Random(int(sys.argv[1]))
n = int(sys.argv[2])
ODD = ["nan", "inf", "-inf", "1e30", "-1e30", "abc", "", "0", "-0.0", "60",
       "-60", "1e-9", "9999", "-9999", "60.0001"]


def num(lo, hi):
    return rng.choice(ODD) if rng.random() < .12 else \
        "%.2f" % rng.uniform(lo, hi)


print("BED_MESH_PROFILE LOAD=default")
print("SET_VELOCITY_LIMIT VELOCITY=555 ACCEL=17000 SQUARE_CORNER_VELOCITY=21"
      " MINIMUM_CRUISE_RATIO=0.6")
print("SET_GCODE_OFFSET X=0.4 Y=-0.3 Z=0.15 MOVE=0")
print("_SLEIGH_MOVE X=10 Y=10 S=100")        # not switched on: nothing
print("_SLEIGH_MOVES ENABLE=1 CONFIRM=1")
print("M118 STORM BEGIN")
for i in range(n):
    r = rng.random()
    if r < .85:
        line = "_SLEIGH_MOVE"
        for k, lo, hi in (("X", -90, 90), ("Y", -90, 90), ("S", 5, 400)):
            if rng.random() < .95:
                line += " %s=%s" % (k, num(lo, hi))
        print(line)
    elif r < .88:
        print("M220 S%d" % rng.randint(10, 300))
    elif r < .91:
        print("G92 X%.1f Y%.1f" % (rng.uniform(-500, 500),
                                   rng.uniform(-500, 500)))
    elif r < .93:
        print("SET_GCODE_OFFSET X=%.1f Y=%.1f MOVE=0" % (
            rng.uniform(-50, 50), rng.uniform(-50, 50)))
    elif r < .95:
        print(rng.choice(["G91", "G90", "M82", "M83"]))
    elif r < .97:
        print("_SLEIGH_LIGHT WHITE=%s" % num(-1, 2))
    elif r < .99:
        print("_SLEIGH_KEEP")
    else:
        print("_SLEIGH_MOVES ENABLE=1 CONFIRM=1")
print("M118 STORM END")
print("SET_GCODE_OFFSET X=0 Y=0 MOVE=0")
print("M220 S100")
print("_SLEIGH_END")
print("SET_VELOCITY_LIMIT")
print("_SLEIGH_MOVE X=30 Y=30 S=100")        # off again: nothing
print("GET_POSITION")
print("G4 P1")
