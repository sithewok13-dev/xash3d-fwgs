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

## Findings (commit: what, before -> after)
1. e2b54fe gl2_shim quads via glDrawRangeElementsBaseVertex: start/end
   given with basevertex added (UB). llvmpipe SIGSEGV in c1a1 (tracers),
   ASan build 3/3 -> 0 (2 laps + 5-lap tour). Plain didn't crash by luck.
2. 9666cca R_ClearDecals leaked every decal mesh (r_temppool) at every new
   map and load: Render Zone +3360 allocs/+490 KB a lap -> flat.
3. 0f10634 texture size counted again at each re-upload: texturelist total
   +0.61 MB/lap, constant count -> flat (accounting only).
4. fac6cb6 + a later fix: hlsdk patch_hlsdk_vgui: FreeVGUI Bitmap had no
   destructor; voice HUD reloads its icons each VidInit (every level change
   and load): C heap +614 KB laps 2->5 (ASan heap profile diff). Also
   the new-delete-type-mismatch on m_pSpeakerLabelIcon.
5. 336968d saves written to x.sav.tmp and renamed over; ageing after.
   killwrite.so (SIGKILL after 3000 bytes of .sav): before, rigsafe.sav was
   cut to 3000 bytes; after, UNCHANGED and loads.
6. (next commit) DirectoryExtract trusted the count: a save cut at 3000
   bytes HUNG the load for ever (gdb: fileCount=1132756992). After: 1/3,
   3000, 100, 0-byte saves fail cleanly, good save loads after each.
7. cd9b02c by reading: IOS_Log autoreleased strings per console line with
   no draining pool; nil identifierForVendor crash.

## Open (by reading, iOS only, not fixed)
- launcher_menu.m: picker views/ivars never released (per picker shown,
  per GAMES tray cancel).
- ios_photos.m: a burst can queue ~30 full-frame bitmaps for PNG encoding
  (peak of hundreds of MB): cap work in flight.
- engine-thread ObjC entry points without @autoreleasepool:
  IOSTouch_ShowMessage, _ToggleCheat, _SetShowTaps, _KeepAwake, _MaxFps.
- Mesa+ASan RSS noise: RSS +7.6 MB laps 2->5 on a 3-map tour while pools,
  counts flat; heap profile pending after fix 4.
