#!/usr/bin/env python3
"""Level-change memory tour for the iOS rig.

Walks a chain of maps with REAL level changes (changelevel2 <map> <landmark>,
what a trigger_changelevel does: the old level is kept in the save folder,
entities cross over at the landmark), forward to the end and back again, so
earlier levels are re-entered from their saved state as in the game. At each
map: save/load and quicksave/quickload; once a lap: a death and a reload.
Memory is sampled at the same points every lap:

  memory.tsv  lap, map, point, RSS MB, pools MB (memlist total), seconds
  pools.tsv   lap, map, point, pool name, bytes, real bytes, allocations
  heap.tsv    lap, map, point, C heap bytes, pool count, pool total bytes,
              textures, texture bytes, models, sounds, sound bytes, edicts
  sites.tsv   (with --sites) lap, point, pool, site, allocations, bytes

Landmarks are read from the maps themselves at run time (the entity lump of
each BSP), so nothing from the game data is kept in this script.

usage (as the rig user, under xvfb-run, from the rig's directory):
  memtour.py W OUT [--game valve] --maps a,b,c [--laps 25] [--dwell 3]
             [--sites] [--asan]
"""
import argparse, os, re, struct, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drive import Rig  # noqa: E402


def bsp_entities(path):
    with open(path, "rb") as f:
        data = f.read()
    ver = struct.unpack_from("<i", data, 0)[0]
    # v30 (Half-Life) and BSP2-like layouts both put the entity lump first;
    # some HL maps swap lumps 0 and 1 (the "blue shift" layout)
    off0, len0, off1, len1 = struct.unpack_from("<iiii", data, 4)
    for off, ln in ((off0, len0), (off1, len1)):
        txt = data[off:off + ln].decode("latin-1", "replace")
        if '"classname"' in txt:
            break
    ents = []
    for blk in re.findall(r"\{([^{}]*)\}", txt):
        ents.append(dict(re.findall(r'"([^"]*)"\s+"([^"]*)"', blk)))
    return ents


def landmark(root, game, a, b):
    """The landmark of a's trigger_changelevel to b, or None."""
    for d in (game, "valve"):
        p = os.path.join(root, d, "maps", a + ".bsp")
        if os.path.exists(p):
            break
    else:
        return None
    for e in bsp_entities(p):
        if e.get("classname") == "trigger_changelevel" and e.get("map", "").lower() == b.lower():
            return e.get("landmark")
    return None


class MemRig(Rig):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        out = self.out
        self.pools = open(os.path.join(out, "pools.tsv"), "a")
        self.heap = open(os.path.join(out, "heap.tsv"), "a")
        self.sitef = open(os.path.join(out, "sites.tsv"), "a")

    def counts(self):
        r = {}
        for cmd, pats in (("texturelist", (("tex", r"(\d+) total textures"), ("texbytes", r"([\d.]+ \w+) total memory used"))),
                          ("modellist", (("models", r"(\d+) total models"),)),
                          ("soundlist", (("sounds", r"(\d+) total sounds"), ("sndbytes", r"([\d.]+ \w+) total memory"))),
                          ("edict_usage", (("edicts", r"(\d+) edicts is used"),))):
            out = self.output_since(cmd)
            for key, pat in pats:
                v = "-"
                for s in out:
                    m = re.search(pat, s, re.I)
                    if m:
                        v = next(g for g in m.groups() if g)
                r[key] = v
        return r

    def sample(self, lap, level, point, sites=False):
        t = time.time() - self.t0
        out = self.output_since("rig_mem sites" if sites else "rig_mem")
        heap = npools = ptot = "-"
        ptot_mb = -1
        for s in out:
            # the console puts a colour code and a time stamp in front
            i = s.find("RIG")
            f = s[i:].split("\t") if i >= 0 else [""]
            if f[0] == "RIGPOOL" and len(f) >= 6:
                self.pools.write("%d\t%s\t%s\t%s\t%s\t%s\t%s\n" % (lap, level, point, f[1], f[2], f[3], f[4]))
            elif f[0] == "RIGSITE" and len(f) >= 5:
                self.sitef.write("%d\t%s\t%s\t%s\t%s\t%s\n" % (lap, point, f[1], f[2], f[3], f[4]))
            elif f[0] == "RIGMEM":
                kv = dict(x.split("=", 1) for x in f[1:] if "=" in x)
                heap, npools, ptot = kv.get("heap"), kv.get("pools"), kv.get("pooltotal")
                ptot_mb = int(ptot) / 1048576.0
        c = self.counts()
        self.heap.write("%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
            lap, level, point, heap, npools, ptot, c["tex"], c["texbytes"], c["models"], c["sounds"], c["sndbytes"], c["edicts"]))
        self.mem.write("%d\t%s\t%s\t%.1f\t%.2f\t%.0f\n" % (lap, level, point, self.rss_mb(), ptot_mb, t))
        for fh in (self.mem, self.pools, self.heap, self.sitef):
            fh.flush()

    def profile(self, name):
        """ASan's live heap by allocation stack (asan build only). ASan
        prints it to its log (ASAN_OPTIONS log_path): copy the newest one."""
        self.output_since("rig_mem profile", 600)
        p = os.path.join(self.out, "asan.%d" % self.p.pid)
        try:
            txt = open(p, errors="replace").read()
        except OSError:
            return
        i = txt.rfind("Live Heap Allocations")
        if i >= 0:
            j = txt.find("=====", i)
            with open(os.path.join(self.out, "profile-%s.txt" % name), "w") as f:
                f.write(txt[i:j if j > 0 else len(txt)])

    def go(self, cmd, timeout=300):
        self.send(cmd)
        ok = self.wait_mark(timeout)
        # the level change itself happens on a later frame: let it finish
        self.pump(2)
        ok = ok and self.wait_mark(timeout)
        return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("out")
    ap.add_argument("--game", default="valve")
    ap.add_argument("--maps", required=True)
    ap.add_argument("--laps", type=int, default=25)
    ap.add_argument("--dwell", type=float, default=3)
    ap.add_argument("--sites", action="store_true", help="dump allocation sites at each lap end")
    ap.add_argument("--nodeath", action="store_true")
    ap.add_argument("--profile", action="store_true", help="ASan heap profile at each lap end (asan build)")
    ap.add_argument("--cmd", action="append", default=[])
    a = ap.parse_args()
    maps = a.maps.split(",")

    # the trip: forward then back, each step with its landmark
    steps = []
    trip = maps + maps[-2::-1]
    for x, y in zip(trip, trip[1:]):
        lm = landmark(a.root, a.game, x, y) or landmark(a.root, a.game, y, x)
        steps.append((y, lm))
    rig = MemRig(a.root, a.out, a.game)
    rig.event("trip: " + " ".join("%s(%s)" % (m, "landmark" if l else "plain") for m, l in steps))
    rig.pump(8)
    rig.wait_mark(180)
    for c in a.cmd:
        rig.send(c)
    rig.sample(0, "-", "menu")
    rig.go("map " + maps[0])
    rig.send("god"); rig.send("notarget"); rig.pump(a.dwell)
    rig.sample(0, maps[0], "start")
    for lap in range(1, a.laps + 1):
        for i, (m, lm) in enumerate(steps):
            if not rig.go(("changelevel2 %s %s" % (m, lm)) if lm else ("changelevel " + m)):
                rig.event("lap %d: change to %s failed" % (lap, m))
                rig.quit(); return
            rig.pump(a.dwell)
            pt = "%02d" % i
            rig.sample(lap, m, pt + "arrive")
            rig.go("save rig"); rig.go("load rig"); rig.pump(1)
            rig.go("save quick"); rig.go("load quick"); rig.pump(1)
            if i == len(steps) // 2 and not a.nodeath:
                # die, then reload the last save, as a player would
                # (kill bypasses god mode; god and notarget are toggles, set
                # once at the start: saves and level changes keep them)
                rig.go("kill"); rig.pump(3)
                rig.go("load quick"); rig.pump(1)
            rig.sample(lap, m, pt + "saved")
        rig.sample(lap, "-", "lapend", sites=a.sites)
        if a.profile:
            rig.profile("lap%02d" % lap)
    # the libraries' addresses, to symbolize LeakSanitizer's report when the
    # game libraries are already unloaded at exit (see lsansplit.py)
    try:
        open(os.path.join(a.out, "maps.txt"), "w").write(open("/proc/%d/maps" % rig.p.pid).read())
    except OSError:
        pass
    rc = rig.quit()
    rig.event("exit code %s" % rc)


if __name__ == "__main__":
    main()
