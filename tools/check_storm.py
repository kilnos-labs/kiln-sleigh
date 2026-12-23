#!/usr/bin/env python3
"""Checks what Klipper did with a storm (tools/storm.py): reads the float
trace of its motion queue (every trapezoid move, as bits) and the log.

usage: tools/check_storm.py TRACE LOG
"""
import struct
import sys

LO, HI, VMAX, AMAX, ZMIN = 50., 170., 200., 3000., 100.
f = lambda h: struct.unpack(">d", bytes.fromhex(h))[0]
moves, queues = [], []
for line in open(sys.argv[1]):
    p = line.split()
    if p[0] == "A":
        moves.append([p[1]] + [f(x) for x in p[2:]])
        if p[1] not in queues:
            queues.append(p[1])
# The storm: after the first arrival in the middle (110, 110)
main = [m for m in moves if m[0] == queues[0] or m[0] == moves[0][0]]


def ends(m):
    q, t, ta, tc, td, x, y, z, rx, ry, rz, v0, vc, a = m
    d = v0 * ta + a * ta * ta / 2 + vc * tc + vc * td - a * td * td / 2
    return x + rx * d, y + ry * d, z + rz * d


start = next(i for i, m in enumerate(main)
             if abs(ends(m)[0] - 110) < .01 and abs(ends(m)[1] - 110) < .01)
storm = main[start + 1:]
bad = []
box = [999., -999., 999., -999.]
vtop = atop = 0.
for m in storm:
    q, t, ta, tc, td, x, y, z, rx, ry, rz, v0, vc, a = m
    ex, ey, ez = ends(m)
    for px, py in ((x, y), (ex, ey)):
        box = [min(box[0], px), max(box[1], px), min(box[2], py),
               max(box[3], py)]
        if not (LO - .02 <= px <= HI + .02 and LO - .02 <= py <= HI + .02):
            bad.append(("outside", px, py))
    if rz or abs(ez - z) > 1e-9 or z < ZMIN:
        bad.append(("Z moved", z, ez))
    vtop, atop = max(vtop, vc), max(atop, a)
    if vc > VMAX + .01 or a > AMAX + .01:
        bad.append(("too fast", vc, a))
extruder = [m for m in moves if m[0] != moves[0][0]]
log = open(sys.argv[2], errors="replace").read()
lim = log.split("STORM END")[-1]
restored = all("%s: %s" % kv in lim for kv in (
    ("max_velocity", "555.000000"), ("max_accel", "17000.000000"),
    ("square_corner_velocity", "21.000000"),
    ("minimum_cruise_ratio", "0.600000")))
print("moves %d, X %.2f-%.2f Y %.2f-%.2f, top %.1f mm/s, %.0f mm/s2, "
      "extruder moves %d, limits restored: %s, errors in the log: %d" % (
          len(storm), *box, vtop, atop, len(extruder), restored,
          log.count("!! ")))
print("FAILED %s" % bad[:5] if bad or extruder or not restored
      or "!! " in log or len(storm) < 40 else "OK")
sys.exit(bool(bad or extruder or not restored or len(storm) < 40))
