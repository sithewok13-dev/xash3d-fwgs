#!/bin/bash
# The Linux test rig for the iOS port: the engine with the phone's renderer
# (gles3compat), the games' code as CI builds it for iOS (the cheat ammo
# patch included), the owner's game data, run as an ordinary user under Xvfb.
#
#   bash scripts/ios/rig/build.sh [asan|plain] [RIGDIR]
#
# asan (default): AddressSanitizer + LeakSanitizer, for leaks and memory
# errors. plain: optimised, no sanitizer, for long sessions (memory in use
# is then what the phone would see, give or take the GL driver).
#
# GAME DATA is the owner's own copy, a private release of their private repo
# sithewok13-dev/jk-files (halflife-all.zip). It is unpacked into RIGDIR,
# outside every repository. Never commit it, upload it, put it in a CI log or
# artifact, or publish screenshots or text taken from it.
set -euo pipefail
KIND=${1:-asan}
RIG=${2:-/home/rig}
SRC=$(cd "$(dirname "$0")/../../.." && pwd)
W=$RIG/w-$KIND
B=$RIG/build-$KIND
mkdir -p "$RIG"

apt-get install -y -q libsdl2-dev libegl-dev libgles-dev libfreetype-dev libfontconfig-dev xvfb >/dev/null
id rig >/dev/null 2>&1 || useradd -m rig

# the data, once per container
if [ ! -d "$RIG/data/valve/maps" ]; then
	if [ ! -f "$RIG/halflife-all.zip" ]; then
		ID=$(gh api "repos/sithewok13-dev/jk-files/releases/tags/halflife-data" --jq '.assets[] | select(.name=="halflife-all.zip") | .id')
		gh api -H "Accept: application/octet-stream" "repos/sithewok13-dev/jk-files/releases/assets/$ID" > "$RIG/halflife-all.zip"
	fi
	mkdir -p "$RIG/data"
	unzip -q -o "$RIG/halflife-all.zip" -d "$RIG/data"
fi

# the engine: a copy of this tree with the rig's stdin and memstat patches (the iOS build
# never has it), so console commands can come in through stdin
rm -rf "$B/src"; mkdir -p "$B"
git -C "$SRC" worktree prune
cp -a "$SRC" "$B/src"
( cd "$B/src" && git apply scripts/ios/rig/stdin.patch scripts/ios/rig/memstat.patch )
T=asan; [ "$KIND" = plain ] && T=fast
( cd "$B/src" && ./waf configure -8 -T "$T" --enable-gles3compat -o "$B/out" >"$B/configure.log" 2>&1 \
	&& ./waf build install -o "$B/out" --destdir="$W" -j"$(nproc)" >"$B/build.log" 2>&1 ) \
	|| { tail -n 30 "$B/configure.log" "$B/build.log"; exit 1; }

# the games' code: the branches CI builds, with the iOS patches
. "$SRC/scripts/ios/patch_hlsdk.sh"
for pair in master:valve opfor:gearbox bshift:bshift; do
	br=${pair%%:*}; dir=${pair##*:}; hs="$B/hlsdk-$br"
	[ -d "$hs" ] || git clone -q --depth 1 --recursive --shallow-submodules -b "$br" https://github.com/FWGS/hlsdk-portable "$hs"
	git -C "$hs" checkout -q -- . ; patch_hlsdk_ammo "$hs"; patch_hlsdk_vgui "$hs"
	( cd "$hs" && ./waf configure -8 -T "$T" -o build >/dev/null && ./waf build -o build -j"$(nproc)" >"$hs.log" 2>&1 ) || { tail -n 30 "$hs.log"; exit 1; }
	mkdir -p "$W/$dir/dlls" "$W/$dir/cl_dlls"
	cp "$hs"/build/dlls/*_amd64.so "$W/$dir/dlls/"; cp "$hs"/build/cl_dll/client_amd64.so "$W/$dir/cl_dlls/"
done

# the data beside them (hard links: one copy on disk for both builds)
for g in "$RIG"/data/*/; do cp -al -n "$g" "$W/" 2>/dev/null || cp -a -n "$g" "$W/"; done
chown -R rig:rig "$RIG"
echo "rig ready: $W"
