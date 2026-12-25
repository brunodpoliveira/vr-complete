import numpy as np
import pytest

from vrtools.saturn.backdrop import SaturnPanorama

FILL = 0x3991                       # Big Forest's layer-3 fill code (palette 115)


def _flat(colour=0x2D6B):
    return SaturnPanorama(np.zeros((256, 1280), np.uint8), (colour,) + (0,) * 255)


def _noise(seed=1):
    rng = np.random.default_rng(seed)
    return SaturnPanorama(rng.integers(0, 256, (256, 1280), dtype=np.uint8), tuple(int(c) for c in rng.integers(0, 0x8000, 256)))


def test_a_flat_panorama_is_two_tiles():
    from vrtools.convert.backdrop import convert_panorama
    p, report = convert_panorama(_flat(), top_row=40.0, column_offset=0, fill_code=FILL)
    assert len(p.tiles) <= 3 and report["palettes"] >= 1 and report["mean_error"] < 1.0


def test_limits_hold_on_noise():
    from vrtools.convert.backdrop import CODE_LIMIT, MAX_TILES, TOP_CODE, convert_panorama
    p, report = convert_panorama(_noise(), top_row=40.0, column_offset=100, fill_code=FILL)
    assert p.map.shape == (24, 256)
    assert len(p.palettes) <= (CODE_LIMIT - TOP_CODE) // 128 and len(p.tiles) <= MAX_TILES
    assert all(TOP_CODE <= c < CODE_LIMIT for c in p.tiles)
    assert all((c >> 7) in p.palettes for c in p.tiles)                     # a tile's palette is its code >> 7
    assert all(int(c) in p.tiles for c in np.unique(p.map))
    assert sum(len(d) for _, d in p.uploads) == 32 * len(p.tiles)


def test_the_reserved_tiles():
    """Layer 3 fills above and below the band with tile 0x3000 and the host's fill code (Review Focus 1)."""
    from vrtools.convert.backdrop import TOP_CODE, convert_panorama, tile_pixels
    p, _ = convert_panorama(_noise(2), top_row=40.0, column_offset=0, fill_code=FILL)
    assert p.map[0, 0] == TOP_CODE and p.map[-1, 0] == FILL               # the game fills layer 3 from these two entries
    for code in (TOP_CODE, FILL):
        idx = tile_pixels(p.tiles[code])
        assert len(set(idx.tolist())) == 1 and idx[0] != 0, hex(code)


def test_real_panoramas_convert_within_budget(saturn_cue):
    from vrtools.arcade.backdrop import encode_panorama
    from vrtools.convert.backdrop import convert_panorama
    from vrtools.saturn.backdrop import BGS_OF_COURSE, decode_bgs
    from vrtools.saturn.iso import Iso2352
    iso = Iso2352(saturn_cue.with_name("Virtua Racing (Europe) (Track 01).bin"))
    for name, path in sorted(set((n, p) for n, p in BGS_OF_COURSE.items() if n != "SURFERS OVAL")):
        p, report = convert_panorama(decode_bgs(iso.read("VRSRCDIR/TRACKS00/" + path)), top_row=40.0, column_offset=0, fill_code=FILL)
        blob, _ = encode_panorama(p, 0x100000)
        print(name, report, len(blob))
        assert report["mean_error"] < 14 and len(blob) <= 100 * 1024, (name, report, len(blob))


def _drawn(p):
    """The band as the arcade draws it: (rows * 8, 2048, 3), 0..31."""
    from vrtools.convert.backdrop import tile_pixels
    out = np.zeros((p.map.shape[0] * 8, p.map.shape[1] * 8, 3))
    for r in range(p.map.shape[0]):
        for c in range(p.map.shape[1]):
            code = int(p.map[r, c])
            idx = tile_pixels(p.tiles[code]).reshape(8, 8)
            pal = np.array([[w & 31, (w >> 5) & 31, (w >> 10) & 31] for w in p.palettes[code >> 7]], float)
            out[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = pal[idx]
    return out


def test_the_bands_top_runs_into_the_flat_sky_above_it():
    """Phase 25 (Pascal: "an incorrect top filling sky color: diablo, pacific coast, surfers road"): the 48 pixels over
    the band are one flat colour (layer 3's fill, tile 0x3000), the mean of the band's top row; where clouds reach the
    top of the Saturn's picture (99 % of Diablo Canyon's top row is off its mean) the band started on a hard line under
    it. The band's first tile row is that fill itself and the picture fades in below it over TOP_FADE pixels."""
    from vrtools.convert.backdrop import TOP_CODE, TOP_FADE, convert_panorama
    px = np.zeros((256, 1280), np.uint8)
    px[:, 640:] = 1                                                           # half the turn dark blue sky, half white cloud
    sat = SaturnPanorama(px, (0x5000, 0x7FFF) + (0,) * 254)
    p, _ = convert_panorama(sat, top_row=40.0, column_offset=0, fill_code=FILL)
    d = _drawn(p)
    fill = d[0, 0]
    assert (p.map[0] == TOP_CODE).all()                                       # the first tile row is the fill
    assert np.abs(d[8] - fill).sum(1).max() < 4                               # no line under it (of 93)
    step = np.abs(d[1:8 + TOP_FADE] - d[:7 + TOP_FADE]).sum(2).max()
    assert step < 12, step                                                    # and none on the way down
    below = d[8 + TOP_FADE + 8]
    assert np.abs(below[100] - below[1500]).sum() > 40                        # under the fade: the picture as it was


# ---- vr-complete (report 20): the band as one picture, beside the tiles ----------------------------------------------------

def _smooth(k=1):
    """A smooth Saturn-shaped panorama, (256 k, 1280 k, 3) floats 0..31."""
    y, x = (np.mgrid[0:256 * k, 0:1280 * k] + 0.5) / k - 0.5                     # each pixel's centre in Saturn pixels
    return np.stack([15 + 15 * np.sin(x * 2 * np.pi / 160), 15 + 15 * np.cos(y / 20), 15 + 10 * np.sin(x * 2 * np.pi / 320 + y / 50)], -1)   # (round the turn: no seam)


def test_the_picture_is_the_tiles_target():
    """The picture's samples are the ones the tiles approximate: `_resample`, the top fade, the top colour in five bits."""
    from vrtools.convert.backdrop import _resample, _top_fade, picture, saturn_rgb
    rgb = saturn_rgb(_noise(3))
    target = _resample(rgb, 15.0, 300, 24, 1.46)
    target = _top_fade(target, np.round(np.clip(target[0].mean(0), 0, 31)))
    pic = picture(rgb, 15.0, 300, v_scale=1.46)
    assert pic.shape == (192, 2048, 3) and pic.dtype == np.uint8
    assert (pic == np.clip(np.round(target * 255 / 31), 0, 255)).all()
    assert len({tuple(c) for c in pic[:8].reshape(-1, 3)}) == 1                 # the first tile row: the fill's one colour


def test_a_larger_source_gives_the_same_picture():
    """A source k times as large (the PS2 sky's, `ps2course.panorama_rgb`) lies at the same place in the band."""
    from vrtools.convert.backdrop import picture
    one, two = picture(_smooth(1), 15.0, 77, v_scale=1.46), picture(_smooth(2), 15.0, 77, v_scale=1.46)
    assert np.abs(one.astype(int) - two).max() <= 2


def test_the_png_holds_the_picture():
    import struct
    import zlib
    from vrtools.convert.backdrop import png
    img = np.random.default_rng(4).integers(0, 256, (5, 7, 3), dtype=np.uint8)
    data = png(img)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    w, h, depth, kind = struct.unpack(">IIBB", data[16:26])
    assert (w, h, depth, kind) == (7, 5, 8, 2)
    raw = np.frombuffer(zlib.decompress(data[data.index(b"IDAT") + 4:data.index(b"IEND") - 8]), np.uint8).reshape(5, 1 + 21)
    assert (raw[:, 0] == 1).all()                                                 # the Sub filter on each row
    rows = raw[:, 1:].astype(int)
    for x in range(3, 21):
        rows[:, x] = (rows[:, x] + rows[:, x - 3]) & 0xFF
    assert (rows.reshape(5, 7, 3) == img).all()


def test_write_backdrops(tmp_path):
    """One picture for each tile map, named by its SHA-1; a course with no picture (an older stage file) has none."""
    from types import SimpleNamespace
    from vrtools.arcade.tencourse import BACKDROP_FOLDER, write_backdrops
    pic = np.zeros((192, 2048, 3), np.uint8)
    (tmp_path / BACKDROP_FOLDER).mkdir()
    (tmp_path / BACKDROP_FOLDER / "old.png").write_bytes(b"x")
    converted = [SimpleNamespace(backdrop_picture=pic, report={"backdrop": {"map_sha1": "aa"}}),
                 SimpleNamespace(backdrop_picture=pic, report={"backdrop": {"map_sha1": "aa"}}),
                 SimpleNamespace(backdrop_picture=pic, report={"backdrop": {"map_sha1": "bb"}}),
                 SimpleNamespace(report={"backdrop": {"map_sha1": "cc"}}),
                 SimpleNamespace(backdrop_picture=pic, report={})]
    assert write_backdrops(tmp_path, converted) == 2
    assert sorted(p.name for p in (tmp_path / BACKDROP_FOLDER).iterdir()) == ["aa.png", "bb.png"]


def test_the_ps2_sky_resize():
    """`ps2course.panorama_rgb`: each output pixel a mean of source pixels; the shape the band picture reads."""
    from types import SimpleNamespace
    from vrtools.convert.ps2course import _axis, panorama_rgb
    for src, dst, wrap in ((512, 2560, True), (256, 208, False), (64, 304, False), (256, 1280, True)):
        assert np.allclose(_axis(src, dst, wrap).sum(1), 1)
    flat = SimpleNamespace(rgb=lambda: np.full((256, 256, 3), 80, np.uint8))
    rgb = panorama_rgb(SimpleNamespace(skies={"sky0a": flat, "sky0b": flat}))
    assert rgb.shape == (512, 2560, 3) and np.allclose(rgb, 10.0)


def test_a_tile_has_the_byte_order_of_the_tile_chip():
    """vr-complete (GitHub issue 9): the tile chip draws the high byte of each halfword first, and the ROM holds the low byte
    first, as the panels of the game do (`panel.char_bytes`). Without the swap, each background had vertical spikes."""
    from vrtools.arcade.panel import char_bytes
    from vrtools.convert.backdrop import tile_bytes, tile_pixels
    ix = np.arange(64) % 16
    assert tile_bytes(ix)[:4] == bytes([0x23, 0x01, 0x67, 0x45])
    assert tile_bytes(ix) == bytes(char_bytes(ix.reshape(8, 8).tolist()))
    assert (tile_pixels(tile_bytes(ix)) == ix).all()
