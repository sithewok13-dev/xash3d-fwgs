#!/usr/bin/env python3
"""Diff two ASan heap profiles (memtour.py --profile): the allocation
stacks whose live bytes grew from A to B, biggest first.

  profdiff.py profile-lap02.txt profile-lap05.txt [--frames 8] [--top 30]
"""
import argparse, collections, re


def load(path, frames):
    d = collections.defaultdict(lambda: [0, 0])
    cur = None
    for ln in open(path, errors="replace"):
        m = re.search(r"(\d+) byte\(s\) \([\d.]+%\) in (\d+) allocation", ln)
        if m:
            cur = [int(m.group(1)), int(m.group(2)), []]
            continue
        m = re.search(r"#(\d+) 0x[0-9a-f]+ in (.*)", ln)
        if m and cur is not None:
            if len(cur[2]) < frames:
                fr = re.sub(r"\(.*?\+0x[0-9a-f]+\)", "", m.group(2)).strip()
                cur[2].append(fr)
            if len(cur[2]) == frames or int(m.group(1)) >= frames - 1:
                pass
            continue
        if cur is not None and cur[2] and not ln.strip():
            k = "\n    ".join(cur[2])
            d[k][0] += cur[0]; d[k][1] += cur[1]
            cur = None
    if cur is not None and cur[2]:
        k = "\n    ".join(cur[2]); d[k][0] += cur[0]; d[k][1] += cur[1]
    return d


ap = argparse.ArgumentParser()
ap.add_argument("a"); ap.add_argument("b")
ap.add_argument("--frames", type=int, default=8)
ap.add_argument("--top", type=int, default=30)
x = ap.parse_args()
A, B = load(x.a, x.frames), load(x.b, x.frames)
ch = sorted(((B[k][0] - A.get(k, [0, 0])[0], B[k][1] - A.get(k, [0, 0])[1], k) for k in B), reverse=True)
print("total A %d B %d" % (sum(v[0] for v in A.values()), sum(v[0] for v in B.values())))
for db, dn, k in ch[:x.top]:
    if db <= 0:
        break
    print("%+10d bytes %+6d allocs\n    %s\n" % (db, dn, k))
