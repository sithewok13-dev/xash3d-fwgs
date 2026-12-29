#!/usr/bin/env python3
"""Growth between laps in a memtour.py output folder.

  memdiff.py OUT [--point lapend] [--from 2]

Prints, for each lap after --from, the change since lap --from of: RSS, C
heap, pool total, pool count, textures and their bytes, models, sounds,
edicts (heap.tsv / memory.tsv), and every pool (summed by name) and
allocation site (sites.tsv) that changed. Lap 1 is warm-up: compare 2 on.
"""
import argparse, collections, os, re


def mb(s):
    m = re.match(r"([\d.]+)\s*(\w+)", s or "")
    if not m:
        return 0.0
    v, u = float(m.group(1)), m.group(2).lower()
    return v / 1024 if u.startswith("k") else v * 1024 if u.startswith("g") else v if u.startswith("m") else v / 1048576


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--point", default="lapend")
    ap.add_argument("--from", dest="base", type=int, default=2)
    a = ap.parse_args()
    o = a.out

    rows = {}
    for ln in open(os.path.join(o, "memory.tsv")):
        f = ln.rstrip("\n").split("\t")
        if f[2] == a.point:
            rows.setdefault(int(f[0]), {}).update(rss=float(f[3]))
    for ln in open(os.path.join(o, "heap.tsv")):
        f = ln.rstrip("\n").split("\t")
        if f[2] == a.point and f[3] not in ("-", "None"):
            r = rows.setdefault(int(f[0]), {})
            r.update(heap=int(f[3]) / 1048576, pools=int(f[4]), ptot=int(f[5]) / 1048576,
                     tex=int(f[6]) if f[6].isdigit() else 0, texmb=mb(f[7]),
                     models=int(f[8]) if f[8].isdigit() else 0,
                     sounds=int(f[9]) if f[9].isdigit() else 0, sndmb=mb(f[10]),
                     edicts=int(f[11]) if f[11].isdigit() else 0)
    keys = ("rss", "heap", "ptot", "pools", "tex", "texmb", "models", "sounds", "sndmb", "edicts")
    print("lap  " + " ".join("%9s" % k for k in keys))
    for lap in sorted(rows):
        r = rows[lap]
        print("%3d  " % lap + " ".join("%9.2f" % r.get(k, 0) for k in keys))
    if a.base in rows:
        b = rows[a.base]
        for lap in sorted(rows):
            if lap > a.base:
                r = rows[lap]
                print("d%2d  " % lap + " ".join("%+9.2f" % (r.get(k, 0) - b.get(k, 0)) for k in keys))

    def load(fn, keyf, valf):
        d = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
        p = os.path.join(o, fn)
        if not os.path.exists(p):
            return d
        for ln in open(p):
            f = ln.rstrip("\n").split("\t")
            k, lap, v = keyf(f)
            if k is None:
                continue
            x = d[k][lap]
            x[0] += v[0]; x[1] += v[1]
        return d

    pools = load("pools.tsv", lambda f: (f[3] if f[2] == a.point else None, int(f[0]), (int(f[4]), int(f[6]))), None)
    sites = load("sites.tsv", lambda f: ((f[2], f[3]) if f[1] == a.point else None, int(f[0]), (int(f[5]), int(f[4]))), None)
    for title, d in (("pools (bytes, allocations) changed since lap %d" % a.base, pools),
                     ("sites (bytes, allocations) changed since lap %d" % a.base, sites)):
        print("\n" + title)
        for k, v in sorted(d.items(), key=lambda kv: str(kv[0])):
            laps = sorted(v)
            if a.base not in v:
                continue
            ch = [(l, v[l][0] - v[a.base][0], v[l][1] - v[a.base][1]) for l in laps if l > a.base]
            if any(c[1] or c[2] for c in ch):
                print("  %-60s %10d  " % (k, v[a.base][0]) + " ".join("L%d:%+d/%+d" % c for c in ch))


if __name__ == "__main__":
    main()
