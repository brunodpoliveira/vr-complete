#!/bin/bash
# The course builder as one program with its own Python inside (docs/ROADMAP.md, M4), so the player
# installs nothing:
#   tools/vr/builder/package.sh [python]   ->  build/bin/vrtools/vrtools-builder (vrtools-builder.exe on Windows)
# python: an interpreter with PyInstaller and numpy (default: $VR_BUILDER_PYTHON, else python3), for
# example a virtual environment's: python3 -m venv venv && venv/bin/pip install pyinstaller numpy.
# PyInstaller makes a program for the system it runs on: run this on each system (or, for Windows,
# with a Windows Python under Wine). The game looks for the result beside its own program
# (course_packs::packed_builder in src/host/main.cpp); each platform's package.sh copies it there.
# A folder, not one file (GitHub issue 6): one file unpacks its Python (about 40 MB) at each start and then runs it in a
# second process, and on a phone the emulators of Windows programs (FEX, box64) stopped the builder at that step. The
# folder runs in one process, with nothing to unpack.
set -e
cd "$(dirname "$0")/../../.."
PY=${1:-${VR_BUILDER_PYTHON:-python3}}
OUT=${VR_BUILDER_OUT:-build/bin}
"$PY" -c 'import PyInstaller, numpy' 2>/dev/null ||
	{ echo "$PY has no PyInstaller or numpy: $PY -m pip install pyinstaller numpy" >&2; exit 1; }
# the Lua scripts and MAME runner are the tests' (the build's --smoke): not in the packed builder
rm -rf "$OUT/vrtools" "$OUT/vrtools-builder" "$OUT/vrtools-builder.exe" build/pyinstaller/dist   # (an old one-file builder too)
"$PY" -m PyInstaller --noconfirm --clean --onedir --console --name vrtools-builder \
	--distpath build/pyinstaller/dist --workpath build/pyinstaller/work --specpath build/pyinstaller \
	--paths extended --exclude-module tkinter --exclude-module pytest --exclude-module PIL \
	extended/vrtools/__main__.py
mkdir -p "$OUT" && mv build/pyinstaller/dist/vrtools-builder "$OUT/vrtools"
# the notices of the software inside it, for the package (each platform's package.sh copies the file with the builder)
"$PY" tools/vr/builder/licenses.py > "$OUT"/vrtools-builder-LICENSES.txt
ls -l "$OUT"/vrtools/vrtools-builder* "$OUT"/vrtools-builder-LICENSES.txt
