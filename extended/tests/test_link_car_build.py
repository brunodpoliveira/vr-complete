"""Linked play, stage A3: the car's sites at build level (no MAME; the stage plan docs/superpowers/plans/
2026-12-02-linked-stage-A3-car.md sections 1, 2, 11). CAR SELECT is the last of the linked screens; the cars' two `_f1_only` tests (hook
A, hook B) read GATE for LINK ID, each the same instruction (form and length) with another operand; every other byte of the cars'
code, hooks A's and B's index-0 instructions among them, is the --no-link set's byte for byte; the chain to CAR SELECT (the weather
lock's handler write) is checked where it stands; a changed site is refused by name; the result screen's line names the car. Needs VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1)."""
import dataclasses
import os
import re

import pytest

from vrtools.arcade.link import layout

DISC = os.environ.get("VR_PS2_DISC")
CAR_SITES = [s for s in layout.sites() if s.kind == "car gate"]
CHAIN = [s for s in layout.sites() if s.kind == "car chain"]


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


def _program(rs, address: int, n: int) -> bytes:
    from vrtools.arcade.romset import V60_PROGRAM
    return rs.program[address - V60_PROGRAM:address - V60_PROGRAM + n]


def test_car_select_is_the_last_linked_screen():
    from tests import linked
    from vrtools.arcade.link import screens
    assert screens.SCREENS == linked.SCREENS and screens.SCREENS[-1] == "car"


def test_the_stage_has_its_sites_in_the_cars_hooks_and_the_chain(nolink):
    """One site in hook A, one in hook B (cars/install.py's `_f1_only`), each in the cars' program block; the chain's site is the
    instruction screens.chain finds inside wxsel, `mov.w #carsel, A[R25]` with carsel the cars screen block's start, and the
    --no-link set holds it there."""
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.arcade.dirscreen import HANDLER
    from vrtools.arcade.link import screens
    from vrtools.arcade.v60asm import asm
    assert [(s.kind, s.address, s.space) for s in CAR_SITES] == [("car gate", a, "program site") for a in layout.CAR_GATES]
    block = cars_layout.block("cars program")
    assert all(block.start <= s.address and s.address + s.length <= block.start + block.size for s in CAR_SITES)
    rs = _rs(nolink)
    (c,) = CHAIN
    assert c.address == layout.CAR_CHAIN == screens.chain(rs) and c.old == asm("mov.w imm,disp[reg]", screens.carsel(), HANDLER, "r25")
    assert _program(rs, c.address, c.length) == c.old


def _hooks(rs) -> tuple[int, int]:
    """Hook A's and hook B's addresses, read from the `jsr` the cars install writes at their boot sites (cars layout's "the list
    submit call", "the load's submit call")."""
    import struct
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.arcade.romset import V60_BOOT
    out = []
    for name in ("the list submit call", "the load's submit call"):
        b = next(x for x in cars_layout.tables() if x.name == name and x.space == "boot site")
        raw = rs.boot[b.start - V60_BOOT:b.start - V60_BOOT + 6]
        assert raw[:2] == b"\xe8\xf3", (name, raw.hex())                        # jsr abs
        out.append(struct.unpack_from("<I", raw, 2)[0])
    return tuple(out)


def test_the_two_f1_only_tests_keep_form_and_length_with_gate(std, nolink):
    """Each site: on --no-link `cmp.b #0, LINK ID` (dirscreen.LINKED), on std `cmp.b #0, GATE`: the same length, the same first four
    bytes (the opcode, the immediate's form and value, the operand's form), the address alone differs; each lies in its hook's
    `_f1_only` (after `cmp.b #4, index` and its branch, before its branch and `cmp.b #0, the operator's course`), hook A's site after
    hook A's start and before hook B's, hook B's after hook B's start."""
    from vrtools.arcade.cars import layout as cars_layout
    from vrtools.arcade.cars.install import CARS, OPERATOR_COURSE
    from vrtools.arcade.dirscreen import LINKED
    from vrtools.arcade.v60asm import asm
    a, b = _rs(nolink), _rs(std)
    old, new = asm("cmp.b imm,abs", 0, LINKED), asm("cmp.b imm,abs", 0, layout.GATE)
    index_test, course_test = asm("cmp.b imm,abs", CARS - 1, cars_layout.CAR_BYTE), asm("cmp.b imm,abs", 0, OPERATOR_COURSE)
    hook_a, hook_b = _hooks(b)
    assert _hooks(a) == (hook_a, hook_b) and hook_a < CAR_SITES[0].address < hook_b < CAR_SITES[1].address
    for s in CAR_SITES:
        assert s.old == old and len(new) == s.length and new[:4] == old[:4], s.name
        assert _program(a, s.address, s.length) == old and _program(b, s.address, s.length) == new, s.name
        before = [k for k in (2, 3) if _program(b, s.address - k - len(index_test), len(index_test)) == index_test]
        after = [k for k in (2, 3) if _program(b, s.address + s.length + k, len(course_test)) == course_test]
        assert len(before) == 1 and len(after) == 1, (s.name, "not inside _f1_only", before, after)


def test_every_other_byte_of_the_cars_code_is_the_no_link_sets(std, nolink):
    """The cars' program and screen blocks on std are the --no-link set's but the two sites' operand bytes that GATE changes: so hooks A's and B's
    index-0 instructions (`cmp.b #0, index; bne; jmp submit` and `pushm; cmp.b #0, index; be`, then the cell copy) are nolink's byte
    for byte, and so is CAR SELECT."""
    from vrtools.arcade.cars import layout as cars_layout
    a, b = _rs(nolink), _rs(std)
    from vrtools.arcade.v60asm import asm
    new = asm("cmp.b imm,abs", 0, layout.GATE)
    operands = {s.address + k for s in CAR_SITES for k in range(4, s.length) if s.old[k] != new[k]}   # (the top byte is 0 in both)
    for name in ("cars program", "cars screen"):
        blk = cars_layout.block(name)
        x, y = _program(a, blk.start, blk.size), _program(b, blk.start, blk.size)
        differ = {blk.start + i for i in range(blk.size) if x[i] != y[i]}
        assert differ <= operands, (name, sorted(hex(i) for i in differ - operands)[:8])
        assert name != "cars program" or differ == operands, (name, "the sites' operands unchanged")
    hook_a, hook_b = _hooks(b)
    assert _program(a, hook_a, 16) == _program(b, hook_a, 16) and _program(a, hook_b, 16) == _program(b, hook_b, 16)


@pytest.mark.parametrize("site", CAR_SITES + CHAIN, ids=[s.name for s in CAR_SITES + CHAIN])
def test_a_changed_car_site_is_refused(nolink, site):
    from vrtools.arcade.link import LinkError, install_link
    from vrtools.arcade.romset import V60_PROGRAM
    rs = _rs(nolink)
    program = bytearray(rs.program)
    program[site.address + site.length - 1 - V60_PROGRAM] ^= 0xFF
    with pytest.raises(LinkError, match=re.escape(site.name)):
        install_link(dataclasses.replace(rs, program=bytes(program)), pack="ps2")


def test_the_line_names_the_car_and_fits(nolink):
    """result.line_text: `<COURSE>   <NORMAL|REVERSE>   <DRY|RAIN>   <CAR>`, the car as cars.screen.NAMES spells it; the longest line
    of the set (every entry, both ways, both weathers, five cars) fits the line's buffer and, one cell a letter in the game's 8 x 16 font
    (the stage plan, section 7), the screen's 64 columns; the table "line words" holds the five names after the weather's two words."""
    from vrtools.arcade.cars.screen import NAMES
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.link import result
    d = decode_directory(_rs(nolink))
    assert result.line_text("ISLAND", 1, 1, 3) == "ISLAND   REVERSE   " + result.weather_words()[1] + "   COUPE"
    longest = max((result.line_text(e.name, k, w, c) for e in d for k in (0, 1) for w in (0, 1) for c in range(len(NAMES))), key=len)
    assert len(longest) + 1 <= layout.LINE_BYTES and len(longest) <= 2 * result.LINE_CENTRE, longest
    assert result.words().endswith(b"".join(n.encode() + b"\0" for n in NAMES))


def test_a_block_over_the_chain_is_refused(nolink):
    """Fix round 1 (the review's Minor 6): the chain to CAR SELECT is checked, never written, so it is not a block of layout.tables()
    (what the layer writes); `layout.check` still refuses a block or site of the layer laid over it (check_table's overlap rule over
    the CHECKED_ONLY sites as well), as it refuses one over any other site of the layer."""
    from vrtools.arcade.link.layout import Block
    from vrtools.arcade.patch import PatchError
    (chain,) = CHAIN
    rs = _rs(nolink)
    layout.check(rs)
    for k in range(chain.length):
        over = Block("site: over the chain", chain.space, chain.address + k, 1, "link")
        with pytest.raises(PatchError, match=r"CAR SELECT's chain.* overlap$"):
            layout.check(rs, bl=layout.tables() + (over,))
