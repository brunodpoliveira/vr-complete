"""Linked play, stage A2: the screens' sites at build level (no MAME; the stage plan docs/superpowers/plans/
2026-12-02-linked-stage-A2-direction-weather.md sections 2-4, 9, 11). Every changed instruction keeps its form and length: olock's LINK ID
test reads SCREENS_SHUT, the storm's switch reads GATE, the joiner's countdown takes one cabinet's course time as an immediate, the
leader's two countdown decrements call `hold`; every site and every instruction the layer relies on without changing it (the chain to
CAR SELECT, the game's draws the result screen calls, the tally `hold` calls) is refused when it is not what was measured; a link site
may lie inside another layer's code block, never over another layer's site. Needs VR_ROMDIR and VR_PS2_DISC (skips without them;
FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import dataclasses
import os
import re

import pytest

from vrtools.arcade.link import layout

DISC = os.environ.get("VR_PS2_DISC")


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


def _rs(folder):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(folder / "vr.zip", verify=False)


def _at(rs, address: int, n: int) -> bytes:
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    region, base = (rs.boot, V60_BOOT) if address >= V60_BOOT else (rs.program, V60_PROGRAM)
    return region[address - base:address - base + n]


def _poke(rs, address: int, value: int):
    """`rs` with the byte at `address` xor `value`."""
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    name, base = ("boot", V60_BOOT) if address >= V60_BOOT else ("program", V60_PROGRAM)
    region = bytearray(getattr(rs, name))
    region[address - base] ^= value
    return dataclasses.replace(rs, **{name: bytes(region)})


def _install(rs):
    from vrtools.arcade.link import install_link
    return install_link(rs, pack="ps2")


SCREEN_SITES = [s for s in layout.sites() if s.kind in ("shut", "storm", "join", "hold")]


def test_the_screens_open_on_the_course_direction_weather_and_car():
    """A3: CAR SELECT is the last linked screen (A2's three, then the car: the stage plan 2026-12-02-linked-stage-A3-car.md)."""
    from vrtools.arcade.link import screens
    assert screens.SCREENS == ("course", "direction", "weather", "car")


def test_the_stage_has_its_five_sites():
    assert sorted((s.kind, s.address) for s in SCREEN_SITES) == [
        ("hold", 0xFE3DC0), ("hold", 0xFE3DFF), ("join", 0xFE3D63), ("shut", 0x28F5D0), ("storm", 0xFFF14E)]


def test_every_changed_instruction_keeps_its_form_and_length(std, nolink):
    """olock's test and the storm's switch: `cmp.b #0, abs` with SCREENS_SHUT, GATE for LINK ID; the joiner's countdown: the same
    `movz.hw src, 50113C` with the immediate the NO LINK path writes (0xfe3d44's `mov.w #n, 50113C`, read from the set); the leader's
    two decrements: a `jsr` to `hold` (6 bytes, as `dec.h 5011AC[PC]`)."""
    from vrtools.arcade.dirscreen import LINKED, TIMER
    from vrtools.arcade.link import screens
    from vrtools.arcade.v60asm import asm
    a, b = _rs(nolink), _rs(std)
    course = screens.course_time(a)
    assert _at(a, screens.NO_LINK_TIMER, 12) == asm("mov.w imm,abs", course, TIMER)
    want = {"shut": asm("cmp.b imm,abs", 0, layout.SCREENS_SHUT), "storm": asm("cmp.b imm,abs", 0, layout.GATE),
            "join": asm("movz.hw imm,abs", course, TIMER)}
    hold = screens.hold_address(b)
    for s in SCREEN_SITES:
        new = want.get(s.kind, asm("jsr abs", hold) if s.kind == "hold" else None)
        assert len(new) == s.length, (s.name, len(new), s.length)
        assert _at(a, s.address, s.length) == s.old and _at(b, s.address, s.length) == new, s.name
        if s.kind in ("shut", "storm"):
            assert s.old == asm("cmp.b imm,abs", 0, LINKED) and new[:4] == s.old[:4], s.name     # the operand alone differs


@pytest.mark.parametrize("site", SCREEN_SITES, ids=[s.name for s in SCREEN_SITES])
def test_a_changed_site_is_refused(nolink, site):
    from vrtools.arcade.link import LinkError
    with pytest.raises(LinkError, match=re.escape(site.name)):
        _install(_poke(_rs(nolink), site.address + site.length - 1, 0xFF))


def _checks():
    from vrtools.arcade.link import screens
    return screens.CHECKS


@pytest.mark.parametrize("k", range(9))
def test_an_instruction_the_layer_relies_on_is_refused_when_changed(nolink, k):
    """screens.CHECKS: the NO LINK course time's write, the course select's draw (FC2B7E's calls and its tail's first instruction),
    the call of WAITING FOR CHALLENGERS, the tally `hold` calls and its call in state 1, the transmission labels' draw, the
    transmission's latch and state 1's countdown test (the dec.w and bge settle.py's `frame` reads P_DONE's pass from): each changed
    is refused by name."""
    from vrtools.arcade.link import LinkError
    checks = _checks()
    assert len(checks) == 9
    c = checks[k]
    with pytest.raises(LinkError, match=re.escape(c.name)):
        _install(_poke(_rs(nolink), c.address + len(c.bytes) - 1, 0xFF))


def test_the_chain_to_car_select_is_refused_when_changed(nolink):
    """The weather lock's handler write must name carsel (the cars screen block's start), once inside wxsel: the redirect in `frame`
    compares the handler with it."""
    from vrtools.arcade.link import LinkError, screens
    rs = _rs(nolink)
    at = screens.chain(rs)
    assert at is not None
    with pytest.raises(LinkError, match="the weather lock's handler"):
        _install(_poke(rs, at + 3, 0x01))                       # inside the immediate (carsel's low byte)


def test_a_link_site_may_lie_inside_another_layers_code_but_not_over_its_site():
    from vrtools.arcade.patch import PatchError
    from vrtools.arcade.weather import layout as wl
    from vrtools.arcade.weather.layout import Block
    stub = next(b for b in wl.blocks() if b.name == "storm stub")
    layout.check_table(layout.tables() + (Block("site: x", "boot site", stub.start + 2, 4, "link"),))   # inside: allowed
    with pytest.raises(PatchError, match="overlaps the weather's 'storm stub'"):
        layout.check_table(layout.tables() + (Block("x", "boot", stub.start + 2, 4, "link"),))          # a block of code: refused
    site = next(b for b in wl.blocks() if b.space == "boot site")
    with pytest.raises(PatchError, match="overlaps the weather's"):
        layout.check_table(layout.tables() + (Block("site: y", "boot site", site.start, 1, "link"),))   # over its site: refused


# ---- the screens' first passes split on a linked cabinet (the lead's ruling B; screens.SPLIT) -----------------------------------

def test_the_split_runs_the_screens_own_instructions(std):
    """On std: `frame` hands COURSE DIRECTION's first pass on an original (the handler wxdir, DIR_SHOWN 0xff, an entry below
    ORIGINALS) to dopen and COURSE WEATHER's opening pass (wxsel's last hold pass) to wopen. dopen is osel's frame-end wait as the set
    holds it, then dirdraw's clears as the set holds them; wopen is wxsel's own bytes from after its hold pass's cursor call to its
    drawing test (the hold's countdown, the open, the frame-end wait), then wxdraw's clears; each hands the next pass to ddraw / wdraw,
    which give the handler back (wxdir, wxsel), wait for the frame's end with the screen's own wait (osel's; wxsel's) and enter
    dirdraw / wxdraw right after their clears with their own pushm (fix round 1, the lead's ruling (a): no frame end falls inside the
    drawing, the extra frame is the checker alone; the hold pass's cursor call is made by neither, screens.py says why); nothing of the screens' own code is changed (their bytes on std are the --no-link set's, which
    test_every_changed_instruction... and the one-cabinet tests cover)."""
    from vrtools.arcade.dirscreen import HANDLER
    from vrtools.arcade.link import code_layout, screens
    from vrtools.arcade.v60asm import asm
    rs = _rs(std)
    o = screens.opens(rs)
    code, shown, addr = code_layout(rs)
    assert tuple(screens.SPLIT) == ("dopen", "ddraw", "wopen", "wdraw")
    for name in screens.SPLIT:
        assert _at(rs, addr[name], len(shown[name])) == shown[name], name
    handler = lambda target: asm("mov.w imm,disp[reg]", target, HANDLER, "r25")
    assert shown["dopen"] == o.d_wait + o.push + o.clear + o.pop + handler(addr["ddraw"]) + asm("rsr")
    assert shown["ddraw"] == handler(o.wxdir) + o.d_wait + o.push + asm("jmp abs", o.d_resume)
    assert shown["wopen"] == o.w_rest + o.push + o.clear + o.pop + handler(addr["wdraw"]) + asm("rsr")
    assert shown["wdraw"] == handler(o.wxsel) + o.w_wait + o.push + asm("jmp abs", o.w_resume)    # no cursor call (screens.py)
    from vrtools.arcade.cars.screen import weather_code
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.origpic import FIRST_WAIT
    wait = asm("mov.w imm,reg", FIRST_WAIT, "r10") + asm("sub.w imm,reg", 1, "r10")
    assert o.d_wait[:len(wait)] == o.w_wait[:len(wait)] == wait and len(o.d_wait) == len(o.w_wait) == len(wait) + 2
    assert o.cursor == asm("jsr abs", directory_layout()["dircursor"]) and o.w_hold.endswith(o.cursor + o.w_rest)
    assert o.w_rest.endswith(o.w_wait) and _at(rs, o.w_hold_at, len(o.w_hold)) == o.w_hold
    assert weather_code()["wxsel"] < o.w_hold_at
    assert _at(rs, o.d_resume - len(o.clear), len(o.clear)) == o.clear and _at(rs, o.w_resume - len(o.clear), len(o.clear)) == o.clear
    frame = code["frame"]
    for target in (addr["dopen"], addr["wopen"]):
        assert frame.count(asm("mov.w imm,disp[reg]", target, HANDLER, "r1")) == 1, hex(target)
    assert o.originals in frame


def _split_points(rs):
    """One byte inside each instruction the split relies on: osel's wait, dirdraw's clears, wxdraw's clears, wxsel's hold-and-open,
    wxdir's test of an original, wxsel's frame-end wait (fix round 1: wdraw copies it) and its hold pass's cursor call (wopen copies
    what follows it)."""
    from vrtools.arcade.link import screens
    o = screens.opens(rs)
    return {"osel's wait": o.d_wait_at + 2, "dirdraw's clears": o.d_resume - 1, "wxdraw's clears": o.w_resume - 1,
            "wxsel's hold": o.w_hold_at + len(o.w_hold) // 2, "wxdir": o.wxdir + 3,
            "wxsel's wait": o.w_hold_at + len(o.w_hold) - len(o.w_wait) + 2,
            "wxsel's cursor call": o.w_hold_at + len(o.w_hold) - len(o.w_rest) - 1}


@pytest.mark.parametrize("what", ["osel's wait", "dirdraw's clears", "wxdraw's clears", "wxsel's hold", "wxdir", "wxsel's wait",
                                  "wxsel's cursor call"])
def test_the_split_is_refused_when_what_it_copies_is_changed(nolink, what):
    """Each instruction the split copies or re-enters, changed in the --no-link set: install_link refuses (LinkError naming the
    split), never copies it."""
    from vrtools.arcade.link import LinkError
    rs = _rs(nolink)
    with pytest.raises(LinkError, match="the split of the screens' first passes"):
        _install(_poke(rs, _split_points(rs)[what], 0x10))
