#!/usr/bin/env bash
# Build MAME 0.289's Model 1 driver with this project's high-resolution 3D patch (tools/mame-hires/), into
# build/mame-hires (git-ignored). The result is build/mame-hires/model1, a MAME that runs the Model 1 games only.
# Idempotent: clones once, puts the driver's files back to the pinned tag, applies the patch, rebuilds what changed.
# macOS with Homebrew, as tools/build-mame.sh. MAME_HIRES_DIR names another folder for MAME's source.
set -euo pipefail
TAG="mame0289"                      # the patch is made against this tag
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PATCH="$ROOT/tools/mame-hires/model1-hires-$TAG.patch"
DIR="${MAME_HIRES_DIR:-$ROOT/build/mame-hires}"
command -v brew >/dev/null || { echo "Homebrew required"; exit 1; }
for dep in sdl3 pkgconf; do
  brew list --formula "$dep" >/dev/null 2>&1 || { echo "missing: brew install $dep"; exit 1; }
done
if [ ! -d "$DIR/.git" ]; then
  mkdir -p "$(dirname "$DIR")"
  git clone --depth 1 --branch "$TAG" https://github.com/mamedev/mame.git "$DIR"
fi
cd "$DIR"
git fetch --depth 1 origin "refs/tags/$TAG:refs/tags/$TAG" 2>/dev/null || true
git checkout -q -f "$TAG"
git apply --check "$PATCH"
git apply "$PATCH"
make -j"$(sysctl -n hw.ncpu)" SUBTARGET=model1 SOURCES=src/mame/sega/model1.cpp TOOLS=0 REGENIE=1 NOWERROR=1
ls -la "$DIR/model1"
