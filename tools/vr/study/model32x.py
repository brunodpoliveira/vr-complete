"""A study reader for the models of the 32X ROM of Virtua Racing Deluxe (docs/ROADMAP.md, M13). Not builder code yet.

Usage: model32x.py ROM                                  lists the known models
       model32x.py ROM OUT.png OFFSET... [palette=N]    draws the models at these ROM offsets (hexadecimal) in three views,
                                                        with palette N (0 to 6), or with a false colour for each entry

The format, as read on 2026-11-30:
- a model starts with the count of its points, two times (two 16-bit words, big endian)
- then the points: x, y, z as signed 16-bit numbers; a unit is about 1 mm; y is up
- then the faces, as records, to the end word 0C00:
    word 0: flags. The high byte is the link: 0 a new face with all its points, 2, 4 or 6 a face that starts from an
            edge of the face before (EDGE below). Bit 0: a triangle (one point less). Bit 5 (0x20): three more words
            follow the points.
    word 1: the colour. The high byte is a palette entry. The low byte is 0 for a quad and 1 for a triangle.
    then 4 or 3 point references (a new face), or 2 or 1 (a linked face): the point's number times 16
    then, with bit 5 of the flags: three words. They look like pairs of palette entries for a dither pattern.
- the link rule is the rule of the arcade polygon format (vrtools/arcade/polyrom.py), with point numbers in place of
  coordinates.

The palettes: seven tables of 256 colour words (bit 15 the priority, then 5 bits of blue, of green and of red) at the ROM
offsets PALETTES. In the first one the entries 2 to 32 are greys and 33 to 63 are the reds of the car body.

Known models (ROM offsets): 2BDAE2 the Formula, 2BEA72 the Stock car, 2BF70C the Prototype (the race cars, with their
wheels in the model). 2B5FF2, 2B7106, 2B911E, 2BA9EC, 2BC8F0: menu scenes (a car on a logo, a car on a turntable, a
trophy, a game pad). Not known: which palette each scene uses, and the models of the courses."""
import collections
import math
import struct
import sys

KNOWN = {0x2BDAE2: "Formula", 0x2BEA72: "Stock car", 0x2BF70C: "Prototype", 0x2B5FF2: "menu: car on a logo", 0x2B7106: "menu: car on a turntable",
         0x2B911E: "menu: second car on a logo", 0x2BA9EC: "menu: trophy", 0x2BC8F0: "menu: game pad"}
EDGE = {4: (3, 2), 2: (0, 3), 6: (2, 1)}   # the corners of the face before that a linked face starts from
PALETTES = (0x3A020, 0x3A238, 0x3A438, 0x3A638, 0x3A838, 0x3AA38, 0x3AC38)


def palette(d, base=PALETTES[0]):
    """The 256 colours of a palette table as (red, green, blue), 0 to 255."""
    out = []
    for word in struct.unpack_from(">256H", d, base):
        out.append(tuple(((word >> shift) & 31) * 255 // 31 for shift in (0, 5, 10)))
    return out


def parse(d, base):
    """The points, the records (flags, colour, point numbers, the three more words or ()), and the offset of the end word."""
    n = struct.unpack_from(">H", d, base)[0]
    pts = [struct.unpack_from(">3h", d, base + 4 + 6 * k) for k in range(n)]
    a = base + 4 + 6 * n
    records = []
    while True:
        flags, colour = struct.unpack_from(">2H", d, a)
        link = flags >> 8
        if link not in (0, 2, 4, 6):
            break
        count = (4 if link == 0 else 2) - (flags & 1)
        refs = struct.unpack_from(f">{count}H", d, a + 4)
        if any(r % 16 or r // 16 >= n for r in refs):
            break
        a += 4 + 2 * count
        extra = ()
        if flags & 0x20:
            extra = struct.unpack_from(">3H", d, a)
            a += 6
        records.append((flags, colour, tuple(r // 16 for r in refs), extra))
    return pts, records, a


def faces(records):
    """The faces as (corner point numbers, colour word, flags, the three more words)."""
    out, prev = [], None
    for flags, colour, refs, extra in records:
        link = flags >> 8
        if link == 0:
            face = list(refs)
        else:
            i, j = EDGE[link]
            m = len(prev)
            face = [prev[min(i, m - 1)], prev[min(j, m - 1)]] + list(refs)
        out.append((tuple(face), colour, flags, extra))
        prev = face
    return out


def draw(d, path, bases, colours=None):
    import numpy as np
    from PIL import Image, ImageDraw
    W, H = 420, 300
    sheet = Image.new("RGB", (W * 3, H * len(bases)), (40, 40, 48))
    for row, base in enumerate(bases):
        pts, records, _ = parse(d, base)
        P = np.array(pts, float)
        fs = faces(records)
        used = sorted({v for f in fs for v in f[0]})
        U = P[used]
        centre, size = (U.min(0) + U.max(0)) / 2, float((U.max(0) - U.min(0)).max())
        for col, (yaw, pitch) in enumerate(((0.6, -0.45), (math.pi / 2, -0.05), (0.0, -1.45))):
            cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)

            def view(p):
                x, y, z = p - centre
                x, z = x * cy + z * sy, -x * sy + z * cy
                y, z = y * cp - z * sp, y * sp + z * cp
                return x, y, z
            V = np.array([view(p) for p in P])
            scale = 0.8 * min(W, H) / size
            order = sorted(range(len(fs)), key=lambda k: -np.mean([V[v][2] for v in fs[k][0]]))
            im = Image.new("RGB", (W, H), (40, 40, 48))
            dr = ImageDraw.Draw(im)
            for k in order:
                face, colour, flags, extra = fs[k]
                if len(face) < 3:
                    continue
                poly = [(W / 2 + V[v][0] * scale, H / 2 - V[v][1] * scale) for v in face]
                a, b, c = [P[v] for v in face[:3]]
                n = np.cross(b - a, c - a)
                ln = np.linalg.norm(n)
                shade = 0.55 + 0.45 * abs((n / ln)[1] if ln else 0)
                if colours:                          # the palette's colour as it is: the models have their shades in the entries
                    rgb = colours[colour >> 8]
                else:                                # a colour of its own for each palette entry
                    hue = (colour >> 8) * 37 % 255
                    rgb = tuple(int(shade * v) for v in ((hue * 3) % 256, (hue * 5 + 80) % 256, (hue * 7 + 160) % 256))
                dr.polygon(poly, fill=rgb, outline=(0, 0, 0))
            dr.text((6, 4), f"{base:06X} {KNOWN.get(base, '')}: {len(used)} points, {len(fs)} faces", fill=(255, 255, 255))
            sheet.paste(im, (col * W, row * H))
    sheet.save(path)


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    if len(sys.argv) > 3:
        which = [a for a in sys.argv[3:] if a.startswith("palette=")]
        draw(data, sys.argv[2], [int(a, 16) for a in sys.argv[3:] if not a.startswith("palette=")],
             palette(data, PALETTES[int(which[0][8:])]) if which else None)
    else:
        for base, name in sorted(KNOWN.items()):
            pts, records, end = parse(data, base)
            colours = collections.Counter(r[1] >> 8 for r in records)
            print(f"{base:06X} {name}: {len(pts)} points, {len(records)} faces, {len(colours)} palette entries, ends at {end:06X}")
