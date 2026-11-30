"""M7 experiment: a PS2 car as the player's car in a course pack.

Usage (PYTHONPATH=extended, VR_PS2_DISC=the disc .cue): car_experiment.py CAR_INDEX MODEL_NAME BASE_PACK_ZIP OUT_FOLDER [ENTRIES]
Reads DATA/CAR/DIVCARnn.PAC (or CARnn.PAC) from the PS2 disc, turns the model MODEL_NAME (for example lodb04.bin) into an arcade
polygon object with its colours, and points the near entries of the player's model record (2E0BC0) at it."""
import dataclasses, os, struct, sys, zipfile
from pathlib import Path
import numpy as np
from vrtools.arcade import colours as C, polyrom as P
from vrtools.arcade.patch import Allocator, poly_free_runs, write_colour_entries, write_polygons, write_program_blob
from vrtools.arcade.romset import EXTENSION_FILES, REQUIRED_FILES, RomSet
from vrtools.convert.geometry import WorldQuad, assign_colours
from vrtools.ps2 import course as ps2course, model, pac, picture
from vrtools.ps2.disc import Ps2Disc

car, name, base, out = int(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
entries_to_set = [int(x) for x in (sys.argv[5] if len(sys.argv) > 5 else "0,1").split(",")]
disc = Ps2Disc(os.environ["VR_PS2_DISC"])                      # the PS2 disc image (.cue)
files = {}
for arc in (f"CAR{car:02d}", f"DIVCAR{car:02d}"):
    files.update(pac.read_pac(disc.read(f"DATA/CAR/{arc}.PAC")))
data = files[name]
meshes = model.meshes(data)
tex = model.texture_names(data)
print(f"{name}: {len(meshes)} lists, textures {tex}")
quads = []
for m in meshes:
    tname = tex[0] if tex else None
    atlas = None
    if tname and tname in files:
        raw = files[tname]
        for width, bpp in ((64, 8), (32, 8), (32, 4), (16, 4)):
            try:
                atlas = picture.decode(raw, width, bpp); break
            except Exception:
                continue
    tri = m.positions.reshape(-1, 3, 3)
    if atlas is not None:
        rgb = ps2course.swatch_colours(m, atlas, shade=True)
    else:
        rgb = np.clip(m.colours[:, :3].reshape(-1, 3, 3).mean(axis=1) * 2, 0, 255).astype(np.uint8)
    for t, c in zip(tri, rgb):
        a, b, cc = [(float(p[0]), float(-p[1]), float(-p[2])) for p in t]          # PS2: y down, z to the rear
        quads.append(WorldQuad((a, b, cc, cc), tuple(int(v) for v in c)))
print(f"{len(quads)} triangles; colours {len({q.rgb for q in quads})}; atlas {None if atlas is None else atlas.pixels.shape}")
pts = np.array([p for q in quads for p in q.p]); print("box", pts.min(0).round(2), pts.max(0).round(2))

z = zipfile.ZipFile(base); names = {i.filename for i in z.infolist()}
rs = RomSet.from_files({n: z.read(n) for n in (*REQUIRED_FILES, *EXTENSION_FILES) if n in names})
rs = dataclasses.replace(rs)
pal = C.palette_from_rom(rs, 0)
table = C.colour_table(rs)
run = C.free_runs(table, min_entries=600)[0]
tex_start = run[0] + 16
coloured, words = assign_colours(quads, pal, tex_start=tex_start)
blob, layout = P.encode_object(coloured, tex_start=tex_start, no_cull=True, max_records=4000)
write_colour_entries(rs, words)
alloc = Allocator(poly_free_runs(rs))
word = write_polygons(rs, blob, alloc.alloc(len(blob), align=4, unit="bytes"))
print(f"object: word {word:#x}, {layout.record_count} records, {len(blob)} bytes, {len(words)} colour entries from {tex_start:#x}")
prog = bytearray(rs.program)
for e in entries_to_set:
    struct.pack_into("<4I", prog, 0x2E0BC0 - 0x200000 + 16 * e, word, tex_start, layout.record_count, 0)
object.__setattr__(rs, "program", bytes(prog))
out.mkdir(parents=True, exist_ok=True)
rs.to_zip(out / "vr.zip", source=base)
print("written", out / "vr.zip")
