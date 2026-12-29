# mem: memory-leak and memory-error hunt (team/mem)

All numbers below are from the Linux rig (scripts/ios/rig), Mesa llvmpipe
under Xvfb. RSS includes the software GL driver; GPU memory on the phone is
not visible here. Anything marked "by reading" was not run.

## Rig additions
- `memstat.patch` (rig only, applied by build.sh, never in the iOS build):
  console command `rig_mem [sites]`: every pool's exact bytes, real bytes
  and allocation count; C heap in use (ASan's allocator count under asan,
  mallinfo2 otherwise); with `sites`, per pool, bytes and count per
  allocation site.
- `memtour.py`: real level changes (`changelevel2 map landmark`, landmarks
  read from the BSPs at run time), forward along a chain and back, save/load
  and quicksave/quickload at each map, a death + reload once a lap.
  Writes memory.tsv, pools.tsv, heap.tsv (counts: textures, models,
  sounds, edicts), sites.tsv.
- build.sh: `tail -30 a b` fails with two files (now `tail -n 30`); needs
  `git submodule update --init --recursive` in the tree first, and
  `git config --global --add safe.directory '*'` to rebuild as root once
  the hlsdk clones are owned by rig.

## Findings
1. CRASH (fixed): gl2_shim GL_QUADS draws through
   glDrawRangeElementsBaseVertex passed start/end with basevertex already
   added (start = startindex, but the IBO's lowest index is startindex & ~3),
   so the lowest index lay below `start`: undefined behaviour; llvmpipe
   turns it into a wild read. ASan build, c1a1 (tracers from sparks):
   SIGSEGV within 20 s, 3 runs out of 3. After: 0 crashes, 2 laps c1a1+c1a1a
   with 30 s dwell. Plain build did not crash (luck of startindex % 4).
   On the phone (ANGLE) it may be harmless, but it is UB for any driver
   that trusts the range. Also `end` was exclusive (GL's is inclusive).
2. hlsdk (vgui, exit only): new-delete-type-mismatch in
   CVoiceStatus::FreeBitmaps (bitmap allocated as a 64-byte type in
   vgui_LoadTGANoInvertAlpha, deleted as a 48-byte base without a virtual
   destructor). Once, at exit. Not fixed yet.
