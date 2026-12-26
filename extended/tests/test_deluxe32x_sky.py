"""vr-complete (docs/STUDY-32X-SKY.md): the reader of the 32X sky (`vrtools.deluxe32x_sky`).

The decoder tests use small made-up streams. The ROM tests need VR_32X_DIR: a folder with the Japan and the USA ROM of
Virtua Racing Deluxe ("Virtua Racing Deluxe (Japan).32x" and "Virtua Racing Deluxe (USA).32x"). Without it they skip."""
import os
from pathlib import Path

import numpy as np
import pytest

from vrtools import deluxe32x_sky as S

ROM_NAMES = {"JAPAN": "Virtua Racing Deluxe (Japan).32x", "USA": "Virtua Racing Deluxe (USA).32x"}
COURSES = ("HIGHLAND", "SAND PARK")


class _Bits:
    """A bit writer, the first bit in the high end of each byte (the order that `enigma` reads)."""

    def __init__(self):
        self.bits: list[int] = []

    def put(self, value: int, n: int) -> "_Bits":
        self.bits += [(value >> (n - 1 - k)) & 1 for k in range(n)]
        return self

    def bytes(self) -> bytes:
        b = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int("".join(map(str, b[k:k + 8])), 2) for k in range(0, len(b), 8))


def test_kosinski_literals_a_short_copy_and_the_end():
    # descriptor bits (low first): 1 1 (two literals), 0 0 1 0 (a short copy of 4), 0 1 (a long copy: the end mark)
    stream = bytes([0b10010011, 0x00, ord("A"), ord("B"), 0xFE, 0x00, 0x00, 0x00])
    assert S.kosinski(stream, 0) == b"ABABAB"


def test_kosinski_starts_at_the_offset():
    stream = b"\x55" * 3 + bytes([0b10010011, 0x00, ord("A"), ord("B"), 0xFE, 0x00, 0x00, 0x00])
    assert S.kosinski(stream, 3) == b"ABABAB"


def test_kosinski_with_no_end_mark_fails():
    with pytest.raises(ValueError, match="no end mark"):
        S.kosinski(bytes([0xFF, 0xFF]) + b"xyzw", 0, limit=3)


def test_enigma_runs_and_the_base():
    base = 0x11
    b = _Bits()
    b.put(0, 1).put(0, 1).put(2, 4)                        # 3 values of the counting value
    b.put(0, 1).put(1, 1).put(1, 4)                        # 2 values of the common value
    b.put(1, 1).put(0, 2).put(1, 4).put(0, 1).put(5, 11)   # 2 times one inline value, flag off
    b.put(1, 1).put(1, 2).put(1, 4).put(1, 1).put(7, 11)   # 2 inline values that go up, flag on (palette bit)
    b.put(1, 1).put(2, 2).put(1, 4).put(0, 1).put(9, 11)   # 2 inline values that go down
    b.put(1, 1).put(3, 2).put(0, 4).put(0, 1).put(3, 11)   # 1 value, each inline
    b.put(0, 1).put(0, 1).put(0, 4)                        # 1 more value of the counting value: it goes on from 3
    b.put(1, 1).put(3, 2).put(15, 4)                       # the end
    header = bytes([11, 0x08]) + (0x0010).to_bytes(2, "big") + (0x0000).to_bytes(2, "big")
    out = S.enigma(header + b.bytes(), 0, base)
    assert out == [0x21, 0x22, 0x23, 0x11, 0x11, 0x16, 0x16, 0x4018, 0x4019, 0x1A, 0x19, 0x14, 0x24]


def test_enigma_with_no_end_mark_fails():
    b = _Bits()
    for _ in range(4):
        b.put(0, 1).put(1, 1).put(15, 4)                   # common runs, no end
    with pytest.raises(ValueError, match="no end mark"):
        S.enigma(bytes([11, 0, 0, 0, 0, 0]) + b.bytes(), 0, 0, limit=40)


def test_undither_blends_a_checkerboard_and_keeps_flat_colour():
    step = 255 / 7
    a, c = np.array([round(3 * step)] * 3), np.array([round(4 * step)] * 3)
    img = np.zeros((16, 32, 3), np.uint8)
    img[:] = a
    img[:8][(np.indices((8, 32)).sum(0) % 2) == 1] = c      # a checkerboard of two colours one step apart in the top half
    out = S.undither(img).astype(int)
    assert (out[12:] == a).all()                           # the flat half stays
    middle = out[2:6, 4:28]
    assert middle.min() > a[0] and middle.max() < c[0]     # the checkerboard becomes one colour between the two
    assert middle.max() - middle.min() <= 2


def test_undither_keeps_an_edge_of_far_colours():
    img = np.zeros((8, 16, 3), np.uint8)
    img[:, ::2] = 255                                      # black and white stripes: more than one step apart
    assert (S.undither(img) == img).all()


def _band(sky: np.ndarray) -> np.ndarray:
    from vrtools.arcade.tencourse import backdrop_picture
    return backdrop_picture(S.saturn_shaped(sky, 2), 0, top_fade=0)


def test_the_horizon_row_goes_to_band_row_124():
    sky = np.zeros((S.ROWS, S.WIDTH, 3), np.uint8)
    sky[:S.HORIZON] = (0, 0, 255)
    sky[S.HORIZON:] = (0, 255, 0)
    band = _band(sky).astype(int)
    green = int(np.argmax(band[:, 100, 1] > 127))          # the first band row that is more green than blue
    assert abs(green - 124) <= 2


def test_all_the_land_fits_under_the_top_tile_row():
    """Plane row LAND_TOP (the tall rock of Sand Park starts at row 1) goes to band row 8, just under the band's first
    tile row (one flat colour): no land goes into it."""
    sky = np.zeros((S.ROWS, S.WIDTH, 3), np.uint8)
    sky[:S.LAND_TOP] = (0, 0, 255)
    sky[S.LAND_TOP:] = (255, 0, 0)
    band = _band(sky).astype(int)
    assert (band[:8, 100, 0] < 128).all()                  # the flat first tile row is the sky
    assert abs(int(np.argmax(band[:, 100, 0] > 127)) - 8) <= 1


def test_the_centre_column_goes_to_the_screen_middle_at_the_start():
    """32X column CENTRE is Saturn column 160 of the Saturn-shaped panorama (`tencourse.column_offset_for`)."""
    sky = np.zeros((S.ROWS, S.WIDTH, 3), np.uint8)
    sky[:, S.CENTRE - 2:S.CENTRE + 2] = 255
    rgb = S.saturn_shaped(sky, 1)
    assert rgb.shape == (256, 1280, 3)
    assert abs(int(np.argmax(rgb[150, :, 0])) - 160) <= 3


def _roms() -> dict[str, bytes]:
    d = os.environ.get("VR_32X_DIR")
    paths = {v: Path(d) / n for v, n in ROM_NAMES.items()} if d else {}
    if not paths or not all(p.is_file() for p in paths.values()):
        pytest.skip("set VR_32X_DIR to a folder with the Japan and the USA ROM of Virtua Racing Deluxe")
    return {v: p.read_bytes() for v, p in paths.items()}


@pytest.fixture(scope="module")
def roms():
    return _roms()


@pytest.mark.parametrize("name", COURSES)
def test_the_rom_sky(roms, name):
    japan, usa = (S.plane(roms[v], v, name) for v in ("JAPAN", "USA"))
    assert japan.shape == (S.ROWS, S.WIDTH, 3)
    assert (japan == usa).all()                            # the same pixels in the two ROMs
    colours = len(np.unique(japan.reshape(-1, 3), axis=0))
    assert 16 <= colours <= 48                              # 29 on Highland, 27 on Sand Park (study, section 4)
    top = japan[:S.LAND_TOP].reshape(-1, 3).astype(int)
    assert (top[:, 2] > top[:, 0]).all()                    # above LAND_TOP: only sky (blue, and clouds on Highland)


@pytest.mark.parametrize("name", COURSES)
def test_the_rom_data_ends_before_the_next_job(roms, name):
    """The tile data of the course decodes to whole tiles, and its name table to 128 by 36 words."""
    import struct
    for version, data in roms.items():
        t = S.TABLES[version]
        jobs = struct.unpack_from(">12I", data, t["COURSE_JOBS"])
        course = S.COURSE_INDEX[name]
        source = struct.unpack_from(">I", data, t["TILE_TABLE"] + 8 * ((jobs[course] & 0xFF) - 1))[0]
        tiles = S.kosinski(data, S.BANK_ONE + source - S.BANK_WINDOW)
        assert len(tiles) % 32 == 0 and 400 <= len(tiles) // 32 <= 600
        source, _, base = struct.unpack_from(">IIH", data, t["NAME_TABLE"] + 10 * ((jobs[6 + course] & 0xFF) - 1))
        assert len(S.enigma(data, S.BANK_ONE + source - S.BANK_WINDOW, base)) == 128 * 36


def test_the_tall_picture_keeps_the_shape_and_the_place():
    """The picture beside the set (GitHub issue 9): the horizon at band row 124, the columns of the band picture, and one 32X
    pixel 2 columns wide and SHAPE_SCALE rows high."""
    sky = np.zeros((S.ROWS, S.WIDTH, 3), np.uint8)
    sky[:, :, 2] = 255
    sky[40:S.HORIZON, 300:340] = 255                       # a white tower, 40 wide and 48 high, on the horizon
    sky[S.HORIZON:] = (0, 255, 0)
    tall = S.tall_picture(sky, 77).astype(int)
    assert tall.shape == (S.ROWS_ABOVE + 192, 2048, 3)
    green = int(np.argmax((tall[:, 5, 1] > 127) & (tall[:, 5, 2] < 128)))
    assert abs(green - S.ROWS_ABOVE - 124) <= 1
    from vrtools.arcade.tencourse import backdrop_picture
    band = backdrop_picture(S.saturn_shaped(sky, 2), 77, top_fade=0).astype(int)
    white = lambda row: np.flatnonzero(row[:, 0] > 127)
    a, b = white(tall[S.ROWS_ABOVE + 110]), white(band[110])
    assert len(a) == 80 and abs(int(a[0]) - int(b[0])) <= 1 and abs(int(a[-1]) - int(b[-1])) <= 1
    column = tall[:S.ROWS_ABOVE + 124, int(a[40]), 0]
    assert abs(int((column > 127).sum()) - 48 * S.SHAPE_SCALE) <= 2


def test_the_tall_picture_has_a_flat_top_row_and_all_the_sky():
    sky = np.random.default_rng(3).integers(0, 255, (S.ROWS, S.WIDTH, 3)).astype(np.uint8)
    tall = S.tall_picture(sky, 0)
    assert (tall[0] == tall[0, 0]).all()
    assert (S.ROWS_ABOVE + 124) / S.SHAPE_SCALE >= S.HORIZON       # plane row 0 is in the picture
