"""Linked play, stage A0: the link layer's layout (vrtools/arcade/link/layout.py) and the room measure (design D9). The check's
refusals on synthetic blocks over a synthetic, erased set (no ROM); the room on the standard build (VR_ROMDIR, VR_PS2_DISC: skips
without them, FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import os
from types import SimpleNamespace

import pytest

from vrtools.arcade import link
from vrtools.arcade.cars import layout as cars_layout
from vrtools.arcade.link import layout
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
from vrtools.arcade.weather import layout as weather_layout
from vrtools.arcade.weather.layout import Block

DISC = os.environ.get("VR_PS2_DISC")


def _erased():
    """A set whose program and boot ROMs are erased whole (no directory, no annex)."""
    return SimpleNamespace(program=bytes([0xFF]) * 0x100000, boot=bytes([0xFF]) * 0x40000)


def _spot(rs, memory: str, size: int = 0x40) -> int:
    """An address of `memory` where `size` bytes meet no declared block of `rs` (a synthetic block's place)."""
    taken = layout.declared(rs)[memory]
    base, length = {"program": (V60_PROGRAM, 0x100000), "boot": (V60_BOOT, 0x40000)}[memory]
    for a in range(base + length // 2, base + length - size, 0x100):
        if all(not (a < e and s < a + size) for _, s, e in taken):
            return a
    raise AssertionError(f"no free spot in the {memory}")


def test_the_check_takes_free_blocks_and_refuses_each_conflict(monkeypatch):
    rs = _erased()
    p, b = _spot(rs, "program"), _spot(rs, "boot")
    ok = (Block("code", "program", p, 0x40, "link"), Block("stub", "boot", b, 0x20, "link"), layout.RAM_BLOCK)
    layout.check(rs, bl=ok)                                                              # free, erased, apart: taken
    weather_block = weather_layout.block("screen code")
    cars_block = cars_layout.block("cars program")
    name, lo, hi = weather_layout._reserved()[0]
    refused = {
        "outside its space": (Block("x", "program", 0x2FFFF0, 0x40, "link"),),
        "an unknown space": (Block("x", "bank3", p, 0x40, "link"),),
        "two overlapping": (Block("a", "program", p, 0x40, "link"), Block("b", "program", p + 0x20, 0x40, "link")),
        "over the weather's": (Block("x", "program", weather_block.start + 8, 0x10, "link"),),
        "over the cars'": (Block("x", "program", cars_block.start + 8, 0x10, "link"),),
        "over the cars' RAM": (Block("x", "ram", cars_layout.CARS_RAM, 0x10, "link"),),
        f"over main's {name}": (Block("x", "program", lo, 0x10, "link"),),
    }
    for why, bl in refused.items():
        with pytest.raises(PatchError):
            layout.check(rs, bl=bl)
            pytest.fail(f"taken: {why}")
    monkeypatch.setattr(weather_layout, "annex_span", lambda rs: (p - 0x10, p + 0x10))
    with pytest.raises(PatchError, match="annex"):
        layout.check(rs, bl=ok[:1])
    monkeypatch.undo()
    dirty = SimpleNamespace(program=rs.program[:p - V60_PROGRAM + 5] + b"\x00" + rs.program[p - V60_PROGRAM + 6:], boot=rs.boot)
    with pytest.raises(PatchError, match="not erased"):
        layout.check(dirty, bl=ok[:1])


def test_the_layer_is_the_ps2_sets_only():
    """A0 asserted here that its layer wrote nothing (tables() empty, install_link returning its set); stage A1 ends that (its
    blocks and sites: tests/test_link_build.py, tests/test_link_sets_build.py). What still holds: the layer's version, and no layer for
    the first set until Task B."""
    rs = _erased()
    assert link.LAYER_VERSION == 1 and layout.tables()
    with pytest.raises(link.LinkError):
        link.install_link(rs, pack="saturn")


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


def test_the_room_is_erased_and_outside_every_declared_block(std, record_property):
    from vrtools.arcade.romset import RomSet
    rs = RomSet.from_zip(std / "vr.zip", verify=False)
    rooms = layout.room(rs)
    record_property("room", {m: [(hex(a), n) for a, n in runs] for m, runs in rooms.items()})
    assert rooms["program"] and rooms["boot"], rooms
    blocks = [(weather_layout.ROM_OF[b.space], b.start, b.start + b.size) for b in weather_layout.blocks()]
    blocks += [cars_layout._span(b) for b in cars_layout.tables() if b.space != "polygon ram"]
    blocks += [("program", lo, hi) for _, lo, hi in weather_layout._reserved()]
    span = weather_layout.annex_span(rs)
    blocks += [("program", *span)] if span else []
    for memory, runs in rooms.items():
        region, base = (rs.program, V60_PROGRAM) if memory == "program" else (rs.boot, V60_BOOT)
        for a, n in runs:
            assert n >= layout.ROOM_MIN and region[a - base:a - base + n] == bytes([0xFF]) * n, (memory, hex(a), n)
            assert [(m, hex(s), hex(e)) for m, s, e in blocks if m == memory and s < a + n and a < e] == [], (memory, hex(a), n)
