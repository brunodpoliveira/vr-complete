"""The notices of the software inside the packed course builder (tools/vr/builder/package.sh): Python itself, numpy with
the libraries in its wheel, and the start program of PyInstaller. Run it with the Python that packs the builder:
    python tools/vr/builder/licenses.py > vrtools-builder-LICENSES.txt
The notices of the builder's own code are in LICENSES.txt of the package (tools/release/licenses.sh)."""
import importlib.metadata as metadata
import os
import sys

LINE = "=" * 78


def section(title: str, text: str) -> None:
    sys.stdout.write(f"\n\n{LINE}\n{title}\n{LINE}\n\n{text.rstrip()}\n")


def python_license() -> str:
    version = f"python{sys.version_info[0]}.{sys.version_info[1]}"
    places = [os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(sys.base_prefix, "LICENSE"),
              os.path.join(sys.base_prefix, "lib", version, "LICENSE.txt"), f"/usr/share/doc/{version}/copyright"]
    for place in places:
        if os.path.isfile(place):
            with open(place, encoding="utf-8", errors="replace") as f:
                return f.read()
    return "Python is under the Python Software Foundation License Version 2: https://docs.python.org/3/license.html"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stdout.write("Third-party software in the course builder (vrtools-builder), and its licences.")
    section(f"Python {sys.version.split()[0]} (Python Software Foundation License)", python_license())
    numpy = metadata.distribution("numpy")
    for item in sorted(numpy.files or [], key=str):
        name = str(item).replace("\\", "/")
        last = name.rsplit("/", 1)[-1].upper()
        if ".dist-info/" in name and (last.startswith("LICENSE") or last.startswith("COPYING")):
            part = name.split(".dist-info/", 1)[1].removeprefix("licenses/")
            section(f"numpy {numpy.version}: {part}", item.read_text() if hasattr(item, "read_text") else "")
    pyinstaller = metadata.distribution("pyinstaller")
    section(f"PyInstaller {pyinstaller.version}: the start program of the builder",
            "The start program (bootloader) of PyInstaller is under the GNU General Public License version 2 or later, with an\n"
            "exception that lets a packed program have a license of its own. The other parts of PyInstaller are not in the\n"
            "packed builder. https://pyinstaller.org/en/stable/license.html")


main()
