#!/usr/bin/env python3
"""Compare two built course packs, member for member: same-pack.py REFERENCE_FOLDER NEW_FOLDER

Each folder holds the builder's vr.zip, model1io.zip and m1comm.zip. The dates in a zip change with each
build, so the test is the sha256 of each member. Exit code 0: the packs are identical.

Use it as the gate for a builder change that must not move a pack (docs/ROADMAP.md, M6b). The reference is a
pack built on the same computer before the change: the TGP data of a pack can differ between computers, so
the pins of extended/tests/test_pack1_identity.py (made on the upstream author's computer) are not a
reference for each computer."""
import hashlib
import sys
import zipfile
from pathlib import Path

ZIPS = ("vr.zip", "model1io.zip", "m1comm.zip")


def members(folder: Path) -> dict[tuple[str, str], str]:
    out = {}
    for name in ZIPS:
        if (folder / name).is_file():
            with zipfile.ZipFile(folder / name) as z:
                out.update({(name, m): hashlib.sha256(z.read(m)).hexdigest() for m in z.namelist()})
    return out


def differences(reference: Path, new: Path) -> list[str]:
    a, b = members(reference), members(new)
    found = [f"missing {z}/{m}" for z, m in sorted(set(a) - set(b))]
    found += [f"new {z}/{m}" for z, m in sorted(set(b) - set(a))]
    found += [f"moved {z}/{m}" for z, m in sorted(set(a) & set(b)) if a[z, m] != b[z, m]]
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 2
    reference, new = Path(argv[1]), Path(argv[2])
    if not members(reference):
        print(f"{reference}: no pack found", file=sys.stderr)
        return 2
    found = differences(reference, new)
    print("\n".join(found) if found else f"identical: {len(members(new))} members")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
