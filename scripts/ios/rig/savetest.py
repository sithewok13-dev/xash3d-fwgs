#!/usr/bin/env python3
"""Save robustness on the rig.

1. a save cut off mid-write (killwrite.so kills the process, as iOS does to
   an app in the background, after RIG_KILL_BYTES bytes of a .sav) must
   leave the old save whole and loadable;
2. a failed load (a truncated save, a missing one) must not poison the
   next load.

usage (as the rig user, under xvfb-run):
  savetest.py W OUT --shim /home/rig/killwrite.so [--game valve] [--map c1a1]
"""
import argparse, hashlib, os, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drive import Rig  # noqa: E402


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None


def loaded_ok(rig, name, mapname):
    out = rig.output_since("load " + name, 300)
    rig.pump(3)
    out += rig.output_since("status")
    bad = [s for s in out if "Error" in s or "corrupted" in s.lower() or "can't" in s.lower() or "not found" in s.lower()]
    ok = any(mapname in s for s in out if "map" in s.lower()) and not bad
    return ok, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("out")
    ap.add_argument("--shim", required=True)
    ap.add_argument("--game", default="valve")
    ap.add_argument("--map", default="c1a1")
    ap.add_argument("--map2", default="c1a1a")
    ap.add_argument("--kill-bytes", default="40000")
    a = ap.parse_args()
    save = os.path.join(a.root, a.game, "save")
    res = []

    # 1: a good save
    r = Rig(a.root, a.out, a.game, log_name="console-1.log")
    r.pump(8); r.wait_mark(180)
    r.send("map " + a.map); r.wait_mark(300); r.pump(3)
    r.send("save rigsafe"); r.wait_mark(); r.pump(2)
    r.quit()
    good = md5(os.path.join(save, "rigsafe.sav"))
    size = os.path.getsize(os.path.join(save, "rigsafe.sav"))
    res.append("good save: %d bytes" % size)

    # 2: a save of another level over it, killed mid-write
    os.environ["LD_PRELOAD"] = a.shim
    os.environ["RIG_KILL_BYTES"] = a.kill_bytes
    r = Rig(a.root, a.out, a.game, log_name="console-2.log")
    r.pump(8); r.wait_mark(180)
    r.send("map " + a.map2); r.wait_mark(300); r.pump(3)
    r.send("save rigsafe"); r.wait_mark(30); r.pump(3)
    rc = r.p.poll()
    if rc is None:
        r.quit()
    del os.environ["LD_PRELOAD"], os.environ["RIG_KILL_BYTES"]
    after = md5(os.path.join(save, "rigsafe.sav"))
    asize = os.path.getsize(os.path.join(save, "rigsafe.sav")) if after else -1
    res.append("killed mid-write: exit %s; save now %d bytes, %s" % (rc, asize, "UNCHANGED" if after == good else "CHANGED"))

    # 3: the save still loads; a broken and a missing save don't poison the next load
    for name, cut in (("rigbad", size // 3), ("rigbad2", 3000), ("rigbad3", 100), ("rigbad4", 0)):
        shutil.copy(os.path.join(save, "rigsafe.sav"), os.path.join(save, name + ".sav"))
        with open(os.path.join(save, name + ".sav"), "r+b") as f:
            f.truncate(cut)
    r = Rig(a.root, a.out, a.game, log_name="console-3.log")
    r.pump(8); r.wait_mark(180)
    ok, bad = loaded_ok(r, "rigsafe", a.map)
    res.append("old save loads after the kill: %s %s" % (ok, bad[:3]))
    r.send("map " + a.map2); r.wait_mark(300); r.pump(2)
    for name in ("rigbad", "rignothere", "rigbad2", "rigbad3", "rigbad4", "rigbad"):
        out = r.output_since("load " + name, 120); r.pump(2)
        if r.p.poll() is not None or not r.wait_mark(30):
            res.append("load %s: HUNG or exited" % name)
            break
        res.append("load %s: %s" % (name, [s[-90:] for s in out if "rror" in s or "orrupt" in s or "not" in s][:3]))
        ok, bad = loaded_ok(r, "rigsafe", a.map)
        res.append("  then the good save: %s %s" % (ok, bad[:3]))
    r.quit()
    with open(os.path.join(a.out, "savetest.txt"), "w") as f:
        f.write("\n".join(res) + "\n")
    print("\n".join(res))


if __name__ == "__main__":
    main()
