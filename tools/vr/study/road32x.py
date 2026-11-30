"""M13 step 6: a picture of the game's own road data of a 32X course: the road polygons by surface type, the timing lines,
the section centres, the driving lines and the start grid. Usage: road32x.py ROM NAME OUT.png"""
import struct, sys
from PIL import Image, ImageDraw
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "..", "..", "extended"))
from vrtools import deluxe32x as D
rom, name, out = sys.argv[1], sys.argv[2], sys.argv[3]
data = D.load(rom)
course = next(k for k, c in enumerate(D.COURSES) if c[0] == name)
ps = D.road_polygons(data, name)
xs = [c[0] for p in ps for c in p.corners]; zs = [c[2] for p in ps for c in p.corners]
x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
S = 1500 / max(x1 - x0, z1 - z0)
W, H = int((x1 - x0) * S) + 40, int((z1 - z0) * S) + 40
im = Image.new("RGB", (W, H), (20, 20, 30)); dr = ImageDraw.Draw(im)
pt = lambda x, z: (20 + (x - x0) * S, H - 20 - (z - z0) * S)       # +z up
COL = {1: (120, 120, 125), 4: (150, 150, 100), 13: (90, 130, 170), 2: (40, 110, 50), 3: (90, 80, 40), 8: (190, 160, 90)}
for layer in (0, 1):
    for p in ps:
        if p.layer != layer: continue
        col = COL.get(p.surface, (255, 0, 255))
        if p.flags & 6: col = tuple(min(255, int(v * 0.6) + 90 * (k == 2) + 60 * (k == 0)) for k, v in enumerate(col))
        if p.layer: col = (200, 120, 200)
        if p.timing: col = {1: (255, 255, 0), 2: (0, 255, 255), 3: (255, 60, 60)}[p.timing]
        dr.polygon([pt(c[0], c[2]) for c in p.corners], fill=col, outline=(0, 0, 0))
L = lambda o: struct.unpack_from(">L", data, o)[0]
rom = lambda a: (a & 0xFFFFFF) - 0x900000 + 0x100000 if (a & 0xFFFFFF) >= 0x900000 else (a & 0xFFFFFF) - 0x880000
p = [rom(L(0x19A04 + 20 * course + 4 * k)) for k in range(5)]
sections = max(q.section for q in ps) + 1
cen = [struct.unpack_from(">hh", data, p[0] + 4 * k) for k in range(sections)]
maps = list(data[p[1]:p[1] + sections])
main = [k for k in range(sections) if maps[k] == k]
for k, (x, z) in enumerate(cen):
    a = pt(x, z); main_one = maps[k] == k
    dr.ellipse([a[0] - 3, a[1] - 3, a[0] + 3, a[1] + 3], fill=(255, 255, 255) if main_one else (255, 120, 255))
    if k % 10 == 0 or not main_one: dr.text((a[0] + 5, a[1] - 5), str(k), fill=(255, 255, 255))
n = len(main) + 2
for line, col in ((0, (255, 140, 0)), (1, (0, 200, 255)), (2, (120, 255, 120))):
    rec = [struct.unpack_from(">hhh", data, p[4] + 6 * (line * n + k)) for k in range(n)]
    dr.line([pt(x, z) for x, z, _ in rec], fill=col, width=2)
grid = rom(L(rom(L(0x1402BA)) + 4 * course))
for k in range(16):
    x, h, z, head = struct.unpack_from(">hhhH", data, grid + 8 * k)
    a = pt(x, z); dr.rectangle([a[0] - 4, a[1] - 4, a[0] + 4, a[1] + 4], outline=(255, 0, 0) if k == 0 else (255, 255, 0), width=2)
im.save(out)
print(name, "sections", sections, "main sections", len(main), "first not main", [(k, maps[k]) for k in range(sections) if maps[k] != k][:12])
print("   start line polygons (timing 1):", [(round(sum(c[0] for c in q.corners) / len(q.corners)), round(sum(c[2] for c in q.corners) / len(q.corners)), q.section) for q in ps if q.timing == 1])
print("   split one:", sorted({q.section for q in ps if q.timing == 2}), "split two:", sorted({q.section for q in ps if q.timing == 3}))
print("   picture", im.size)
