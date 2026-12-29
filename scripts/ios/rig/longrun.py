#!/usr/bin/env python3
"""Long session on the rig: one map, one process, sped up (sys_timescale),
the player in god mode firing and turning all the time (decals, tracers,
sounds, monsters fighting back), memory sampled every --every seconds:
memory.tsv / pools.tsv / heap.tsv as memtour.py writes them, the "lap" column
being the minute.

usage (as the rig user, under xvfb-run):
  longrun.py W OUT [--game valve] [--map c2a2] [--minutes 60] [--timescale 4]
"""
import argparse, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from memtour import MemRig  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("out")
    ap.add_argument("--game", default="valve")
    ap.add_argument("--map", default="c2a2")
    ap.add_argument("--minutes", type=float, default=60, help="wall-clock minutes")
    ap.add_argument("--every", type=float, default=60)
    ap.add_argument("--timescale", default="4")
    ap.add_argument("--profile", type=int, default=0, help="ASan heap profile every N samples (asan build)")
    a = ap.parse_args()

    r = MemRig(a.root, a.out, a.game)
    r.pump(8); r.wait_mark(180)
    r.sample(0, "-", "menu")
    r.go("map " + a.map)
    r.send("god"); r.send("impulse 101"); r.send("sys_timescale " + a.timescale)
    r.pump(2); r.send("weapon_9mmAR")
    r.send("cl_yawspeed 60"); r.send("+left"); r.send("+attack")
    r.pump(10)
    end = time.time() + a.minutes * 60
    n = 0
    while time.time() < end and r.p.poll() is None:
        n += 1
        r.pump(a.every)
        r.send("impulse 101")  # ammo, and new weapons now and then
        # pick a gun by name (slotN only opens the HUD menu); keep firing
        r.send(("weapon_9mmAR", "weapon_shotgun", "weapon_9mmhandgun", "weapon_357")[n % 4])
        r.send("+attack")
        r.sample(n, a.map, "min", sites=(n % 10 == 0))
        if a.profile and n % a.profile == 0:
            r.profile("min%03d" % n)
    r.send("-attack"); r.send("-left")
    rc = r.quit()
    r.event("exit code %s" % rc)


if __name__ == "__main__":
    main()
