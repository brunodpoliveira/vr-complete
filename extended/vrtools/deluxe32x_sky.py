"""vr-complete (docs/ROADMAP.md, M13; docs/STUDY-32X-SKY.md): the skies of Highland and Sand Park from the 32X ROM.

The 32X game draws its sky on plane B of the Mega Drive VDP: 128 by 32 cells (1024 by 256 pixels), 4-bit tiles in
16-colour palettes, with one horizontal scroll for the whole screen. The scroll is the camera heading >> 6 (USA 0x9040),
so the 1024 pixels are one full turn. The race start of the 68000 program (USA 0xD26E, Japan 0xD91C) loads, for the
course index c (word FFC8A0 = 4 c):

- the tiles: the job byte TILE_JOBS[c] (longwords at COURSE_JOBS) of the table at TILE_TABLE (8 bytes for each job: a
  68000 address in the bank window 0x900000, bank 1 = ROM 0x100000, and the RAM address FF1000). The data has the
  Kosinski format of Sega (`kosinski`). The program sends it to VRAM 0x0220 (tile 17 on);
- the name table: the job byte NAME_JOBS[c] (longwords at COURSE_JOBS + 24) of the table at NAME_TABLE (10 bytes for
  each job: the 68000 source address, the RAM address FF1000, the base 0x0011). The data has the Enigma format of Sega
  (`enigma`): 128 by 36 words, of which the first 28 rows go to VRAM 0xC000 (plane B);
- the palette: four lines of 16 colours at PALETTE + 0x80 c. Plane B uses lines 0 to 2. Colour 0 of a line is
  transparent: the background colour (CRAM 0, black) shows.

The data of Highland and Sand Park is the same in the Japan ROM and the USA ROM (only its place differs). Found
2026-12-08 with a trace of the USA ROM in PicoDrive (the VRAM at a race start) and the public disassembly."""
from __future__ import annotations

import struct

import numpy as np

COURSE_INDEX = {"BIG FOREST": 0, "BAY BRIDGE": 1, "ACROPOLIS": 2, "HIGHLAND": 3, "SAND PARK": 4}
TABLES = {"JAPAN": {"COURSE_JOBS": 0xDAAA, "TILE_TABLE": 0x1742, "NAME_TABLE": 0x16B8},
          "USA": {"COURSE_JOBS": 0xD3FC, "TILE_TABLE": 0x1610, "NAME_TABLE": 0x1586}}
PALETTE = 0x3B1DC                   # the same place in the two ROMs
BANK_WINDOW, BANK_ONE = 0x900000, 0x100000
FIRST_TILE = 0x11                   # VRAM 0x0220
WIDTH, ROWS = 1024, 28 * 8          # plane B as the race shows it (rows 224 to 255 are black)
# The placement in the arcade's band (2048 by 192, its horizon at band row 124, `convert.backdrop`): 2 band pixels for one
# 32X pixel across (both are one turn). Plane B row HORIZON goes to band row 124, and row LAND_TOP to band row 8, under the
# band's first tile row (one flat colour). Thus all the land of the two skies fits: the tall rock of Sand Park starts at
# plane row 1. The far land strip (rows 88 to 95) goes below the horizon. Down, this is 1.33 band rows for one 32X row: the
# mountains are about 39 % lower than on the 32X screen (2.2 rows keep its shape), as the project owner chose on 2026-12-08.
HORIZON = 88
LAND_TOP = 1
BAND_HORIZON, BAND_TOP_ROWS = 124, 8
V_SCALE = (BAND_HORIZON - BAND_TOP_ROWS) / (HORIZON - LAND_TOP)
# The picture beside the set (`tall_picture`) need not fit the band: the program draws it in place of the tiles, with the rows
# that it has above the band (`model1::sky_art::above`). It keeps the shape of the 32X pixel, 2.2 band rows for one 32X row
# (the project owner's choice of 2026-12-25, GitHub issue 9). Then plane row 0 is 194 rows above the horizon. The tiles stay at
# V_SCALE.
SHAPE_SCALE = 2.2
ROWS_ABOVE = 72                     # 9 tile rows above the band: 196 rows above the horizon
CENTRE = 160                        # the plane B column at the middle of the 32X screen when the camera faces the start
                                    # (the scroll is 0 on the grid of both courses)


def kosinski(data: bytes, at: int, limit: int = 0x40000) -> bytes:
    """The LZSS decompressor of the 68000 program (USA 0x13B4): a 16-bit descriptor field (low byte first, bits from the
    low end, read again as soon as its 16 bits are used), 1 a literal byte, 01 a copy with a 13-bit back offset and a
    3-bit count (0: a count byte follows; 0 there is the end, 1 a no-op), 00 then 2 bits of count and an 8-bit offset."""
    out = bytearray()
    p = at
    field, left = data[p] | data[p + 1] << 8, 15
    p += 2

    def bit() -> int:
        nonlocal field, left, p
        b = field & 1
        field >>= 1
        left -= 1
        if left < 0:
            field, left = data[p] | data[p + 1] << 8, 15
            p += 2
        return b
    while len(out) < limit:
        if bit():
            out.append(data[p])
            p += 1
            continue
        if not bit():
            count = (bit() << 1 | bit()) + 2
            offset = (0xFF00 | data[p]) - 0x10000
            p += 1
        else:
            low, high = data[p], data[p + 1]
            p += 2
            offset = ((((0xFF00 | high) << 5) & 0xFF00) | low) - 0x10000
            count = (high & 7) + 2
            if not high & 7:
                extra = data[p]
                p += 1
                if extra == 0:
                    return bytes(out)
                if extra == 1:
                    continue
                count = extra + 1
        for _ in range(count):
            out.append(out[offset])
    raise ValueError(f"the Kosinski data at {at:#x} has no end mark")


def enigma(data: bytes, at: int, base: int, limit: int = 0x8000) -> list[int]:
    """The name table decompressor of the 68000 program (USA 0x1236): a header (the bit count of an inline value, the
    mask of its flag bits, the start of the counting value, the common value), then a bit stream of runs. `base` is added
    to the two values of the header and to each inline value."""
    width, flags = data[at], data[at + 1]
    counting = (struct.unpack_from(">H", data, at + 2)[0] + base) & 0xFFFF
    common = (struct.unpack_from(">H", data, at + 4)[0] + base) & 0xFFFF
    state = {"buffer": 0, "count": 0, "p": at + 6}

    def bits(n: int) -> int:
        while state["count"] < n:
            state["buffer"] = state["buffer"] << 8 | data[state["p"]]
            state["p"] += 1
            state["count"] += 8
        state["count"] -= n
        return (state["buffer"] >> state["count"]) & ((1 << n) - 1)

    def inline() -> int:
        value = 0
        for mask, shift in ((0x10, 15), (0x08, 14), (0x04, 13), (0x02, 12), (0x01, 11)):  # priority, palette, flips
            if flags & mask and bits(1):
                value |= 1 << shift
        return ((value | bits(width)) + base) & 0xFFFF
    out: list[int] = []
    while len(out) < limit:
        if not bits(1):
            fill, count = bits(1), bits(4) + 1
            if fill:
                out += [common] * count
            else:
                out += [(counting + k) & 0xFFFF for k in range(count)]
                counting = (counting + count) & 0xFFFF
            continue
        mode, count = bits(2), bits(4) + 1
        if mode == 3:
            if count == 16:
                return out
            out += [inline() for _ in range(count)]
        else:
            value, step = inline(), (0, 1, -1)[mode]
            out += [(value + step * k) & 0xFFFF for k in range(count)]
    raise ValueError(f"the Enigma data at {at:#x} has no end mark")


def _md_colour(word: int) -> tuple[int, int, int]:
    return tuple(int(round(((word >> s) & 7) * 255 / 7)) for s in (1, 5, 9))


def plane(data: bytes, version: str, name: str) -> np.ndarray:
    """The sky of course `name` as the race shows it: uint8 (224, 1024, 3), plane B with its palette (colour 0 black)."""
    t = TABLES[version]
    course = COURSE_INDEX[name]
    jobs = struct.unpack_from(">12I", data, t["COURSE_JOBS"])
    tile_job, name_job = jobs[course] & 0xFF, jobs[6 + course] & 0xFF
    source = struct.unpack_from(">I", data, t["TILE_TABLE"] + 8 * (tile_job - 1))[0]
    tiles = np.frombuffer(kosinski(data, BANK_ONE + source - BANK_WINDOW), dtype=np.uint8)
    source, _, base = struct.unpack_from(">IIH", data, t["NAME_TABLE"] + 10 * (name_job - 1))
    names = enigma(data, BANK_ONE + source - BANK_WINDOW, base)
    colours = np.array([_md_colour(w) for w in struct.unpack_from(">64H", data, PALETTE + 0x80 * course)], dtype=np.uint8)
    # the tiles as 8 x 8 pixel numbers (two pixels a byte, the left one in the high half)
    pixels = np.stack([tiles >> 4, tiles & 15], axis=1).reshape(-1, 8, 8)
    out = np.zeros((ROWS, WIDTH, 3), dtype=np.uint8)
    for cy in range(ROWS // 8):
        for cx in range(WIDTH // 8):
            e = names[cy * 128 + cx]
            tile = pixels[(e & 0x7FF) - FIRST_TILE]
            if e & 0x800:
                tile = tile[:, ::-1]
            if e & 0x1000:
                tile = tile[::-1]
            index = np.where(tile > 0, ((e >> 13) & 3) * 16 + tile, 0)
            out[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = colours[index]
    return out


def undither(img: np.ndarray) -> np.ndarray:
    """The dither blend of the 32X renderer VirtuaRacingDeluxeEnhanced (its skyblend_shader): a pixel of a dither (its two
    neighbours across, or down, are one colour, one 3-bit step from it) is blended with its neighbours one step from it
    (weights 4, 2 and 1, in linear light). Other pixels stay. The picture wraps across."""
    lv = np.round(img.astype(float) * 7 / 255).astype(int)

    def at(a, dy, dx):
        a = np.roll(a, -dx, axis=1)
        if dy > 0:
            return np.concatenate([a[dy:], np.repeat(a[-1:], dy, 0)])
        if dy < 0:
            return np.concatenate([np.repeat(a[:1], -dy, 0), a[:dy]])
        return a

    def near(a, b):
        return (np.abs(a - b) <= 1).all(-1)

    def same(a, b):
        return (a == b).all(-1)
    left, right, up, down = at(lv, 0, -1), at(lv, 0, 1), at(lv, -1, 0), at(lv, 1, 0)
    dither = ((same(left, right) & ~same(left, lv) & near(left, lv)) | (same(up, down) & ~same(up, lv) & near(up, lv)))
    c = img.astype(float) / 255
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    total, acc = np.zeros(lv.shape[:2]), np.zeros(linear.shape)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            weight = (2 - abs(dx)) * (2 - abs(dy))
            use = (np.ones(lv.shape[:2], bool) if dx == dy == 0
                   else near(at(lv, dy, dx), lv) & (dither | at(dither, dy, dx)))
            acc += weight * use[..., None] * at(linear, dy, dx)
            total += weight * use
    c = np.clip(acc / total[..., None], 0, 1)
    return np.round(255 * np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)).astype(np.uint8)


def saturn_shaped(sky: np.ndarray, k: int = 2) -> np.ndarray:
    """The sky as a Saturn-shaped panorama for the band of the arcade (`convert.backdrop.picture` and `convert_panorama`
    read rows 15 to 146 with 1.6 across and 1.46 down): (256 k, 1280 k, 3) floats 0..31, by blends. Saturn column 160 is
    the middle of the screen when the camera faces the start (`tencourse.column_offset_for`), so the 32X column CENTRE
    goes there."""
    from vrtools.arcade.tencourse import BACKDROP_TOP_ROW, BACKDROP_V_SCALE
    from vrtools.convert.backdrop import SCALE
    h, w, _ = sky.shape
    xs = CENTRE + ((np.arange(1280 * k) + 0.5) / k - 160) * (SCALE / 2.0)     # 1.25 Saturn pixels for one 32X pixel
    band_rows = ((np.arange(256 * k) + 0.5) / k - BACKDROP_TOP_ROW) * BACKDROP_V_SCALE
    ys = HORIZON + (band_rows - BAND_HORIZON) / V_SCALE
    ys = np.clip(ys - 0.5, 0, h - 1)
    xs = xs - 0.5
    y0 = np.floor(ys).astype(int)
    y1 = np.minimum(y0 + 1, h - 1)
    fy = (ys - y0)[:, None, None]
    x0 = np.floor(xs).astype(int)
    fx = (xs - x0)[None, :, None]
    f = sky.astype(float) * 31 / 255
    top = f[y0][:, x0 % w] * (1 - fx) + f[y0][:, (x0 + 1) % w] * fx
    bottom = f[y1][:, x0 % w] * (1 - fx) + f[y1][:, (x0 + 1) % w] * fx
    return top * (1 - fy) + bottom * fy


def tall_picture(sky: np.ndarray, column_offset: int) -> np.ndarray:
    """The sky as the picture that the program draws in place of the tiles: uint8 (ROWS_ABOVE + 192, 2048, 3), its horizon at
    band row 124 (picture row ROWS_ABOVE + 124), SHAPE_SCALE rows for one 32X row. The columns are those of the band
    (`tencourse.backdrop_picture` of `saturn_shaped`), so the picture and the tiles turn together. The top row has one flat
    colour, rounded to five bits as the fill above the band, and the picture fades in under it over 8 rows."""
    from vrtools.convert.backdrop import ARCADE_WIDTH, BAND_ROWS, SCALE
    h, w, _ = sky.shape
    xs = CENTRE + ((np.arange(ARCADE_WIDTH) - column_offset + 0.5) / SCALE - 160) * (SCALE / 2.0) - 0.5
    rows = np.arange(ROWS_ABOVE + BAND_ROWS * 8)
    ys = np.clip(HORIZON + (rows + 0.5 - ROWS_ABOVE - BAND_HORIZON) / SHAPE_SCALE - 0.5, 0, h - 1)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    y1, fy, fx = np.minimum(y0 + 1, h - 1), (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    f = sky.astype(float)
    across = f[:, x0 % w] * (1 - fx) + f[:, (x0 + 1) % w] * fx
    out = across[y0] * (1 - fy) + across[y1] * fy
    top = np.round(f[0].mean(0) * 31 / 255) * 255 / 31
    t = np.clip(rows / 8.0, 0.0, 1.0)[:, None, None]
    return np.clip(np.round(top + (out - top) * t), 0, 255).astype(np.uint8)


def saturn_panorama(rgb: np.ndarray):
    """`saturn_shaped` at k = 1 as a SaturnPanorama of 256 colours (for the tiles of `convert_panorama`)."""
    from vrtools.convert.backdrop import _kmeans, _nearest
    from vrtools.saturn.backdrop import SaturnPanorama
    px = rgb.reshape(-1, 3)
    centres, _ = _kmeans(px[::7], 256, iters=6)
    labels = _nearest(px, centres)
    pal = [int(min(31, round(c[0]))) | int(min(31, round(c[1]))) << 5 | int(min(31, round(c[2]))) << 10 for c in centres]
    pal += [0] * (256 - len(pal))
    return SaturnPanorama(labels.reshape(rgb.shape[:2]).astype(np.uint8), tuple(pal))
