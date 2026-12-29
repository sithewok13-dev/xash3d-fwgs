#!/usr/bin/env python3
"""Split LeakSanitizer's exit report into leaks that repeat per load and
one-off leftovers, by comparing a short run with a long one.

  lsansplit.py SHORT_OUT LONG_OUT [--laps-short 2 --laps-long 20]

Each OUT is a memtour.py folder (asan.* log, maps.txt). Leaks are matched
across runs by the low 12 bits of their first frames (unchanged by address
randomisation), so game-library frames match even though the libraries are
unloaded at exit and LSan can't name them; names come from maps.txt and
addr2line where the short run has it. A leak whose object count grows with
the laps repeats; one whose count stays put is a leftover.
"""
import argparse, bisect, collections, glob, os, re, subprocess


def leaks(out):
    f = [p for p in glob.glob(os.path.join(out, "asan.*")) if "LeakSanitizer" in open(p, errors="replace").read()]
    if not f:
        return {}
    t = open(f[0], errors="replace").read()
    t = t[t.index("LeakSanitizer"):]
    d = collections.defaultdict(lambda: [0, 0, None])
    for m in re.finditer(r"(Direct|Indirect) leak of (\d+) byte\(s\) in (\d+) object\(s\) allocated from:\n((?:\s+#\d+.*\n)+)", t):
        frames = re.findall(r"#\d+ 0x([0-9a-f]+)( in [^\n]*)?", m.group(4))
        addrs = [int(a, 16) for a, _ in frames][1:6]  # skip the allocator itself
        key = (m.group(1)[0],) + tuple(a & 0xfff for a in addrs)
        x = d[key]
        x[0] += int(m.group(2)); x[1] += int(m.group(3))
        x[2] = x[2] or (addrs, [n for _, n in frames][1:6])
    return d


def symbolizer(out):
    p = os.path.join(out, "maps.txt")
    if not os.path.exists(p):
        return lambda a: "0x%x" % a
    rows = []
    for ln in open(p):
        f = ln.split()
        if len(f) >= 6 and "x" in f[1]:
            lo, hi = (int(x, 16) for x in f[0].split("-"))
            rows.append((lo, hi, int(f[2], 16), f[5]))
    rows.sort()
    starts = [r[0] for r in rows]
    base = {}
    for lo, hi, off, path in rows:
        base.setdefault(path, lo - off)

    def sym(a):
        i = bisect.bisect_right(starts, a) - 1
        if i < 0 or a >= rows[i][1]:
            return "0x%x" % a
        path = rows[i][3]
        rel = a - base[path]
        try:
            s = subprocess.run(["addr2line", "-f", "-C", "-e", path, "0x%x" % (rel - 1)],
                               capture_output=True, text=True, timeout=20).stdout.split("\n")
            return "%s %s" % (s[0], os.path.basename(s[1]) if len(s) > 1 else "")
        except Exception:
            return "%s+0x%x" % (os.path.basename(path), rel)
    return sym


ap = argparse.ArgumentParser()
ap.add_argument("short"); ap.add_argument("long")
ap.add_argument("--laps-short", type=int, default=2)
ap.add_argument("--laps-long", type=int, default=20)
a = ap.parse_args()
S, L = leaks(a.short), leaks(a.long)
sym = symbolizer(a.short)
print("short: %d bytes in %d objects; long: %d bytes in %d objects" % (
    sum(v[0] for v in S.values()), sum(v[1] for v in S.values()), sum(v[0] for v in L.values()), sum(v[1] for v in L.values())))
rep, once = [], []
for k in set(S) | set(L):
    s, l = S.get(k, [0, 0, None]), L.get(k, [0, 0, None])
    (rep if l[1] > s[1] else once).append((l[0] - s[0], s, l, k))
for title, lst in (("REPEATS (more objects in the long run)", rep), ("ONE-OFF (same or fewer)", once)):
    print("\n" + title)
    for diff, s, l, k in sorted(lst, key=lambda x: -max(x[2][0], x[1][0]))[:25]:
        info = s[2] or l[2]
        names = [n.strip()[3:] if n else "" for n in info[1]]
        where = " | ".join((names[i] or (sym(info[0][i]) if s[2] else "0x%x" % info[0][i]))[:70] for i in range(min(3, len(info[0]))))
        print("  %s short %7d B %5d obj  long %8d B %5d obj  %s" % (k[0], s[0], s[1], l[0], l[1], where))
