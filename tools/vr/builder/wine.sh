#!/bin/bash
# The Windows course builder made on Linux (docs/ROADMAP.md, M4): python.org's embeddable Windows
# Python and PyInstaller, run under Wine.
#   tools/vr/builder/wine.sh   ->  build/win/vrtools/vrtools-builder.exe (tools/win/package.sh puts the folder in the package)
# A folder, not one file: see package.sh (GitHub issue 6).
# Wine 11 or later: Wine 10's C runtime has no crealf, and numpy 2 stops there. Proton 11's Wine
# works: PATH="$HOME/.steam/steam/steamapps/common/Proton 11.0/files/bin:$PATH" tools/vr/builder/wine.sh
# It keeps its Python and its Wine prefix in build/wine-builder (VR_WINE_WORK: elsewhere). This is a
# test of the Windows build, not a release: a release's builder is made on Windows.
set -e
cd "$(dirname "$0")/../../.."
R=$PWD
W=${VR_WINE_WORK:-$R/build/wine-builder}
PYV=3.13.5
mkdir -p "$W" build/win
export WINEPREFIX="$W/prefix" WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=;winedbg.exe=d"   # (no crash window)
echo "$(wine --version)"
cd "$W"
[ -f py.zip ] || curl -fsSL --max-time 300 -o py.zip https://www.python.org/ftp/python/$PYV/python-$PYV-embed-amd64.zip
[ -f get-pip.py ] || curl -fsSL --max-time 120 -o get-pip.py https://bootstrap.pypa.io/get-pip.py
if [ ! -f py/python.exe ]; then
	mkdir -p py && (cd py && unzip -q -o ../py.zip)
	# the embeddable package ignores site-packages until its ._pth file says "import site"
	sed -i 's/^#import site/import site/' py/python*._pth
fi
[ -f py/Scripts/pip.exe ] || wine py/python.exe get-pip.py --no-warn-script-location
wine py/python.exe -m pip install --no-warn-script-location --disable-pip-version-check -q pyinstaller numpy
wine py/python.exe -c "import numpy, PyInstaller; print('Windows Python:', numpy.__version__, PyInstaller.__version__)" ||
	{ echo "The Windows Python cannot load numpy under this Wine (Wine 11 or later is needed)." >&2; exit 1; }
cd "$R"
rm -rf build/win/vrtools build/win/vrtools-builder.exe build/pyinstaller/win-dist   # (an old one-file builder too)
wine "$W/py/python.exe" -m PyInstaller --noconfirm --clean --onedir --console --name vrtools-builder \
	--distpath build/pyinstaller/win-dist --workpath build/pyinstaller/win-work --specpath build/pyinstaller/win \
	--paths extended --exclude-module tkinter --exclude-module pytest --exclude-module PIL \
	extended/vrtools/__main__.py
[ -f build/pyinstaller/win-dist/vrtools-builder/vrtools-builder.exe ] || { echo "PyInstaller made no vrtools-builder.exe" >&2; exit 1; }
mv build/pyinstaller/win-dist/vrtools-builder build/win/vrtools
ls -l build/win/vrtools/vrtools-builder.exe
