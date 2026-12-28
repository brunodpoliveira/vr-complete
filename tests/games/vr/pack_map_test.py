#!/usr/bin/env python3
"""The course packs' map (assets/games/vr/vr_pack_map.txt) against the builder's own constants
(docs/ROADMAP.md, M5): every place the storm's code in RAM can come back into the program, and the
storm's RAM range, must be in the map. Run it after each update of extended/.

    python3 tests/games/vr/pack_map_test.py
"""
import os, re, sys
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(root, "extended"))
from vrtools.arcade import gantry
from vrtools.arcade.weather import handling, layout

text = open(os.path.join(root, "assets", "games", "vr", "vr_pack_map.txt")).read()
entries = {int(m, 16) for m in re.findall(r"^entry ([0-9a-f]+)$", text, re.M)}
ram = {(int(a, 16), int(b, 16)) for a, b in re.findall(r"^ram ([0-9a-f]+) ([0-9a-f]+)$", text, re.M)}
wanted = {f"the end of the {s.name} site": s.back for s in handling.SITES}
wanted.update({name: getattr(handling, name) for name in
               ("SLIDE_GROWN", "SLIDE_DECAY", "BRAKE_LOCK", "WSPIN_SLIP", "WSPIN_GRIP", "STEER_ON", "ENGINE_ON")})
# (GitHub issue 12) the handlers of the wide START gates of the two 32X courses: the game reaches them through the spawn list
wanted.update({f"the wide START gate {k}": gantry.wide_start_addresses(k)[1] for k in range(2)})
missing = [f"{name} ({addr:06x})" for name, addr in wanted.items() if addr not in entries]
image = next(b for b in layout.blocks() if b.name == "storm RAM image")
start, size = [v for v in vars(image).values() if isinstance(v, int)][:2]
if (start, start + size) not in ram:
    missing.append(f"the storm's RAM image ({start:06x} to {start + size:06x})")
stubs = [e for e in entries if handling.STUB_AT <= e < handling.STUB_AT + 0x150]
if len(stubs) != len(handling.SITES):
    missing.append(f"{len(handling.SITES)} stub return points in {handling.STUB_AT:06x}+150 (the map has {len(stubs)})")
if missing:
    sys.exit("vr_pack_map.txt lacks: " + ", ".join(missing))
print(f"vr_pack_map.txt: {len(entries)} entries and {len(ram)} RAM range match the builder's constants")
