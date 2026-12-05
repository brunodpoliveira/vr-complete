"""Linked play, stage A1: the course voted and raced on linked cabinets of the standard build (design D3 goals 1, 3, 4; D6.1-D6.3,
D6.5, D6.6; the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md). Two to four headless MAME instances in a
loopback ring (tests/linked.py), frames counted from the link-up, outcomes asserted. Every run also holds the design's frame limits on
every cabinet running a build of this tree (linked.frame_problems). Needs MAME, VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS
under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import dataclasses
import os
import shutil
from pathlib import Path

import pytest

from tests import linked
from tests.link_votes import Cab, byte, check_vote, leader, node, region
from vrtools.arcade.directory import FALLBACK
from vrtools.arcade.link import frame, layout, signature, vote
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")
ARCADE_WHEEL = 175                       # the arcade's own set: the raw wheel value that votes Bay Bridge (Island's template), the stage
                                         # plan's run `arc_ours_first` / `arc_theirs_first` (its own vote byte read 0)
TAPPED = ((0xC8, 0x100), (0x11E, 0x144))                 # FREE less the two bytes sharing a bus word with a game field (+0x100, +0x11d)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc, required_romset_zip
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    required_romset_zip()


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


@pytest.fixture(scope="module")
def other(std, tmp_path_factory):
    """`std` copied with another checksum in its signature: the same version built to different files."""
    from vrtools.arcade.romset import RomSet
    from vrtools.cli import EXTRA_ZIPS
    out = tmp_path_factory.mktemp("other")
    rs = RomSet.from_zip(std / "vr.zip", verify=False)
    sig = signature.read(rs)
    signature.write(rs, dataclasses.replace(sig, checksum=sig.checksum ^ 1)).to_zip(out / "vr.zip", source=std / "vr.zip")
    for name in EXTRA_ZIPS:
        shutil.copy(std / name, out / name)
    return out


@pytest.fixture(scope="module")
def sets(nolink):
    from tests.reference_sets import required_romset_zip
    return {"nolink": nolink, "arcade": required_romset_zip().parent}


@pytest.fixture(scope="module")
def d(std):
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    return decode_directory(RomSet.from_zip(std / "vr.zip", verify=False))


def _ours(runs, cabs=None, arcade=None):
    """The runs of cabinets running a build of this tree (not the arcade's own set)."""
    return [r for k, r in enumerate(runs) if arcade is None or cabs[k].rom_dir != arcade]


def _frames_ok(runs, cabs=None, arcade=None):
    assert [linked.frame_problems(r, rain=False) for r in _ours(runs, cabs, arcade)] == [[]] * len(_ours(runs, cabs, arcade))


def group(set_dir, tmp_path, cabs, seconds, **kw):
    runs = linked.run_group(set_dir, tmp_path, cabs, seconds, **kw)
    _frames_ok(runs)
    return runs


def pair(their_set, theirs, first):
    """Our Cab(entry=3) and theirs (the --no-link build's Cab(entry=3), or the arcade's own set's raw wheel), the one `first` names
    coining at 700, the other at 900."""
    them = Cab(entry=3, rom_dir=their_set) if theirs == "nolink" else Cab(wheel=ARCADE_WHEEL, rom_dir=their_set)
    ours = Cab(entry=3)
    a, b = (700, 900) if first == "ours" else (900, 700)
    return [dataclasses.replace(ours, coin=a), dataclasses.replace(them, coin=b)]


@pytest.mark.parametrize("entry", [0, 3, 4, 5])                         # an original and the three converted courses
def test_two_who_agree_race_their_entry(std, tmp_path, entry, d):
    r = check_vote(group(std, tmp_path, [Cab(entry=entry), Cab(entry=entry)], 60))
    assert (r.entry, r.template) == (entry, d[entry].template)


def test_two_who_disagree_race_one_of_their_two(std, tmp_path):
    assert check_vote(group(std, tmp_path, [Cab(entry=3), Cab(entry=4)], 60)).entry in (3, 4)


def test_a_slave_that_coins_first_leads_and_every_cabinet_races_its_result(std, tmp_path):     # Review Focus 2
    runs = group(std, tmp_path, [Cab(entry=5, coin=900), Cab(entry=3, coin=700)], 60)
    assert leader(runs) == 2 and check_vote(runs).entry in (3, 5)


@pytest.mark.parametrize("picks", [(3, 4, 5), (3, 3, 4, 4), (0, 3, 4, 5), (3, 4, 4, 5)])     # Review Focus 5: three-way; 2-2, four-way, a majority
def test_ties_at_three_and_four_cabinets(std, tmp_path, picks):
    assert check_vote(group(std, tmp_path, [Cab(entry=e) for e in picks], 60)).entry in vote.leaders(picks)


def test_two_builds_that_differ_fall_back_together(std, other, tmp_path, d):                   # Review Focus 3
    r = linked.same_race(group(std, tmp_path, [Cab(entry=3), Cab(entry=3, rom_dir=other)], 60))
    assert (r.entry, r.direction, r.weather, r.car, r.laps) == (FALLBACK[d[3].template], 0, 0, 0, linked.ARCADE_LAPS)


def d_of(folder):
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    return decode_directory(RomSet.from_zip(Path(folder) / "vr.zip", verify=False))


@pytest.mark.parametrize("theirs", ["nolink", "arcade"])                # the tree's --no-link build (Cab(entry=3)); the arcade's own set (Cab(wheel=175))
@pytest.mark.parametrize("first", ["ours", "theirs"])                   # which of the two coins first (700 against 900) and leads
def test_a_group_that_is_not_all_ours_races_the_arcades_game(std, sets, tmp_path, theirs, first, d):
    cabs = pair(sets[theirs], theirs, first)
    ours, them = runs = linked.run_group(std, tmp_path, cabs, 60)       # both vote Island's template
    _frames_ok(runs, cabs, sets["arcade"])
    assert (ours.raced.template, ours.raced.laps) == (them.raced.template, them.raced.laps) == (d[3].template, linked.ARCADE_LAPS)
    assert (ours.raced.entry, ours.raced.direction, ours.raced.weather, ours.raced.car) == (FALLBACK[d[3].template], 0, 0, 0)


def test_the_result_is_published_before_any_cabinet_applies_it(std, tmp_path):
    """On every cabinet, at the first frame its sub-state reads 5 (the moment "settled"), the leader's slot holds R_SETTLED."""
    runs = group(std, tmp_path, [Cab(entry=3), Cab(entry=4), Cab(entry=5), Cab(entry=3, coin=760)], 60)
    lead = leader(runs)
    for r in runs:
        assert byte(region(r, f"s{lead}", r.frame_of("settled")), frame.R_SETTLED) == 1, (r.wd.name, lead)
    check_vote(runs)


def _timeline(run):
    from tests.link_votes import cells
    return cells(run)


def _held(timeline, lo, hi):
    """The cells' values held at some frame end of [lo, hi): the one entering lo and every change inside."""
    before = [v for f, v in timeline if f <= lo]
    return ([before[-1]] if before else []) + [v for f, v in timeline if lo < f < hi]


def _first_attract_mode(run) -> int:
    """The frame end by which the first logic pass that starts in the attract has run: the first pass (frames.txt) after the first
    frame end, past the race's end, whose mode byte is below 0x10 (the race's end modes are over; the layer's per-frame routine runs
    at a pass's start), plus one (frames.txt names a pass by the frame its logic begins in; its writes are seen at the next frame
    end)."""
    from vrtools.mame.framerate import parse_frame_log
    end = run.frame_of("end")
    for line in open(run.wd / "link.txt"):
        p = line.split()
        if p and p[0] == "F" and int(p[1]) > end and int(p[3], 16) < 0x10:
            changed = int(p[1])
            return next(f.frame for f in parse_frame_log(run.wd / "frames.txt") if f.frame > changed) + 1
    raise AssertionError((run.wd.name, "no attract after the race"))


def _loads(run) -> list[int]:
    """The frames of every course load of the run: the frames in which one of the loader's three tests read LAPS_GATE (memtrace.lua's
    read tap on the gates' word, `GATE_TAP`; their instruction addresses are layout.sites()'s "laps gate" sites)."""
    from vrtools.arcade.link.layout import sites
    tests = {s.address for s in sites() if s.kind == "laps gate"}
    return sorted({int(p[1]) for p in (line.split() for line in open(run.wd / "trace.txt")) if p and p[0] == "R" and int(p[2], 16) in tests})


GATE_TAP = {"VR_TRACE_LOG": "trace.txt", "VR_TRACE_READ": f"{layout.GATE:x}-{layout.GATE + 1:x}", "VR_TRACE_FINE": "1"}


def test_the_gates_are_lifted_for_the_settled_race_only(std, other, tmp_path):
    """GATE and LAPS_GATE nonzero from the link-up (fix round 1: they go up at the boot's linked branch, before the network check, not
    at the layer's first linked logic frame), in the attract and the select; 0 from "settled" to the end of the race's end modes;
    nonzero in the attract after; and nonzero throughout a race of a group that is not all ours. At every course load of the session
    (the attract's included: the frames in which a read tap on the gates' word saw one of the loader's three tests), the gates as they
    stood at that frame's end (link_watch.lua's change log; the tap does not log the value read) are nonzero but for the settled race's
    own load, where both are 0; and they stood the same at the end of the frame before, so that frame-end value is the one the loader
    read (no gate changed within the load's frame)."""
    runs = group(std, tmp_path / "ours", [Cab(entry=3, env=GATE_TAP), Cab(entry=3, env=GATE_TAP)], 240, drive=linked.Drive(one_lap=True))
    for r in runs:
        t = _timeline(r)
        before = _held(t, r.link_frame, r.frame_of("settled"))
        back = _first_attract_mode(r)                                   # the attract's first frame (its mode byte below 0x10)
        during = _held(t, r.frame_of("settled"), back)
        after = _held(t, back, 10 ** 9)
        assert before and all(v[0] and v[1] for v in before), (r.wd.name, "from the link-up, the attract and the select", before[:3])
        assert during and all(v[0] == 0 and v[1] == 0 for v in during), (r.wd.name, "the settled race", during[:3])
        assert after and all(v[0] and v[1] for v in after), (r.wd.name, "the attract after", after[:3])
        loads = _loads(r)
        assert loads and any(r.frame_of("settled") <= f < back for f in loads), (r.wd.name, "no load of the settled race seen", loads)
        for f in loads:
            v = _held(t, f, f + 1)[-1]
            assert _held(t, f - 1, f)[-1][:2] == v[:2], (r.wd.name, "a gate changed within the frame of the load at", f)
            settled_race = r.frame_of("settled") <= f < back
            assert (v[0] == 0 and v[1] == 0) if settled_race else (v[0] and v[1]), (r.wd.name, "a course load at", f, v[:2].hex())
    mixed = linked.run_group(std, tmp_path / "mixed", [Cab(entry=3, env=GATE_TAP), Cab(entry=3, rom_dir=other, env=GATE_TAP)], 60)
    _frames_ok(mixed)
    for r in mixed:
        t = _timeline(r)
        held = _held(t, r.link_frame, 10 ** 9)
        assert held and all(v[0] and v[1] for v in held), (r.wd.name, "a group not all ours")
        loads = _loads(r)
        assert loads and all(_held(t, f, f + 1)[-1][1] and _held(t, f - 1, f)[-1][1] for f in loads), \
            (r.wd.name, "LAPS_GATE 0 at the end of a course load's frame or of the frame before", loads)


def _rom(folder):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(Path(folder) / "vr.zip", verify=False)


def test_the_result_screen_highlights_the_settled_entry(std, tmp_path, record_property):
    """Two cabinets whose cursors stood outside each other's window (Big Forest's window is entries 0-2, Beltway's 3-5): on each, the
    window holds the settled entry, slot select.slot_of(entry, PS2.menu)'s palettes are that entry's picture record's `chosen` set and
    the other two slots' their `grey` sets, word for word, and the line's cells spell result.line_text (A2: the course's name, the
    direction and the weather raced; A3: and the car, in the game's 8 x 16 font, one column a letter: the stage plan
    2026-12-02-linked-stage-A3-car.md, section 11); every pass of mode 0x10 after the select's first under 18.9 ms and none stale; a snapshot of each cabinet
    kept (recorded) for the lead to look at."""
    import struct
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.dirscreen import tile_address
    from vrtools.arcade.link import result
    from vrtools.arcade.pack import PS2
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    from vrtools.arcade.select import REC, SLOT_PAL, first_of, slot_of
    from vrtools.mame.framerate import DEADLINE_MS, parse_frame_log
    from vrtools.mame.runner import parse_stale_log
    runs = group(std, tmp_path, [Cab(entry=0, screen=True), Cab(entry=5, screen=True)], 60)
    entry = check_vote(runs).entry
    rs, lay, d = _rom(std), directory_layout(), d_of(std)

    def mem(at, n):                                                     # as the select screen sees it: bank 0 mapped
        if V60_PROGRAM <= at < V60_PROGRAM + len(rs.program):
            return rs.program[at - V60_PROGRAM:at - V60_PROGRAM + n]
        if at >= V60_BOOT:
            return rs.boot[at - V60_BOOT:at - V60_BOOT + n]
        assert 0x100000 <= at < 0x200000, hex(at)
        return rs.data[at - 0x100000:at - 0x100000 + n]

    def word(at):
        return struct.unpack("<I", mem(at, 4))[0]

    def halfwords(at, n):
        return struct.unpack(f"<{n}H", mem(at, 2 * n))
    first = first_of(entry, PS2.menu)
    snaps = []
    for r in runs:
        pal, tile = (r.wd / "screen_pal.bin").read_bytes(), (r.wd / "screen_tile.bin").read_bytes()
        for k in range(3):
            e = first + k
            rec = word(lay["pictures"] + 4 * e)
            want = halfwords(word(rec + (REC["chosen"] if k == slot_of(entry, PS2.menu) else REC["grey"])), 48)
            assert struct.unpack_from("<48H", pal, SLOT_PAL[k] - 0x900000) == want, (r.wd.name, "slot", k, "entry", e)

        def cell(row, col):
            return struct.unpack_from("<H", tile, tile_address(0, row, col) - 0x700000)[0]
        # A3 (the stage plan 2026-12-02-linked-stage-A3-car.md, section 11): the line in the game's 8 x 16 font (hudname.PRINTER),
        # white (result.LINE_COLOUR): each letter's top cell ((colour << 7) - 0x40 + 2 x the letter) | the printers' or-word (logged
        # with the dump, link_watch.lua's S line), the cell below it + 1 (tests/test_cars_screen_mame.py's `_hud_text`), one column a
        # letter, the first column LINE_CENTRE - len // 2
        orv = next(int(p[2], 16) for p in (line.split() for line in open(r.wd / "link_watch.txt")) if p and p[0] == "S") & 0xFFFF
        raced = r.raced                                                # the line names the direction, the weather and the car raced
        name = result.line_text(d[entry].name, raced.direction, raced.weather, raced.car)
        col = result.LINE_CENTRE - len(name) // 2
        for j, ch in enumerate(name):
            v = (((result.LINE_COLOUR << 7) - 0x40 + 2 * ord(ch)) | orv) & 0xFFFF
            got = [cell(result.LINE_ROW + y, col + j) for y in range(2)]
            assert got == [v, v + 1], (r.wd.name, name, j, ch, [hex(g) for g in got])
        modes = {}
        for line in open(r.wd / "link.txt"):
            p = line.split()
            if p and p[0] == "F":
                modes[int(p[1])] = p[3]
        passes = [f for f in parse_frame_log(r.wd / "frames.txt") if modes.get(f.frame) == "10" and f.frame > r.link_frame]
        stale = set(parse_stale_log(r.wd / "stale_list.txt"))
        late = [(f.frame, f.busy_us) for f in passes[1:] if f.busy_us >= DEADLINE_MS * 1000 or f.frame in stale]
        record_property(f"{r.wd.name}_select_worst_us", max(f.busy_us for f in passes[1:]))
        assert late == [], (r.wd.name, "passes of the select over the deadline or stale", late[:5])
        png = sorted((r.wd / "snap").rglob("*.png"))
        assert png, (r.wd.name, "no snapshot")
        snaps.append(str(png[0]))
    record_property("snapshots", snaps)


def _whole_game(std, tmp_path_factory):
    """Four cabinets (Island by majority), a whole game to the attract after a one-lap race, a write tap (memtrace.lua, exact
    addresses) on each own frame's FREE bytes (less the two that share a bus word with a game field) and on the layer's RAM block;
    shared by the two tests below (linked.cached)."""
    from vrtools.arcade.link.layout import RAM_BLOCK
    def make():
        spans = ",".join(f"{frame.OWN + lo:x}-{frame.OWN + hi - 1:x}" for lo, hi in TAPPED)
        spans += f",{RAM_BLOCK.start:x}-{RAM_BLOCK.start + RAM_BLOCK.size - 1:x}"
        env = {"VR_TRACE_LOG": "trace.txt", "VR_TRACE_WRITE": spans, "VR_TRACE_FINE": "1"}
        return linked.run_group(std, tmp_path_factory.mktemp("whole_game"), [Cab(entry=e, env=env) for e in (3, 4, 5, 3)], 240,
                                drive=linked.Drive(one_lap=True))
    return linked.cached(("whole game", str(std)), make)


def test_only_the_layer_writes_its_frame_bytes(std, tmp_path_factory):
    """Four cabinets, a whole game to the attract after the race, a write tap on each own frame's FREE bytes (memtrace.lua, exact
    addresses; less the two bytes that share a bus word with a game field): every writer after the link-up is an instruction inside
    a block of layout.tables(). And every writer of the layer's RAM block after the boot's clear (on a linked standard cabinet) is
    the layer's own code too (tests/test_linked_harness.py::test_the_link_ram_block_is_free proves the game itself never uses it)."""
    from vrtools.arcade.link.layout import RAM_BLOCK, tables
    blocks = [(b.start, b.start + b.size) for b in tables() if b.space != "ram"]
    in_ram = range(RAM_BLOCK.start, RAM_BLOCK.start + RAM_BLOCK.size)
    for r in _whole_game(std, tmp_path_factory):
        assert r.frame_of("attract") > r.frame_of("end")
        writes = [line.split() for line in open(r.wd / "trace.txt") if line.startswith("W ")]
        late = [(int(w[2], 16), int(w[3], 16)) for w in writes if int(w[1]) > r.link_frame]
        for what, mine in (("FREE", [pc for pc, a in late if a not in in_ram]), ("the RAM block", [pc for pc, a in late if a in in_ram])):
            assert mine, (r.wd.name, f"the layer wrote nothing in {what}")
            outside = sorted({pc for pc in mine if not any(lo <= pc < hi for lo, hi in blocks)})
            assert outside == [], (r.wd.name, f"writers of {what} outside the layer's blocks", [hex(p) for p in outside])


def test_four_cabinets_hold_the_frame_through_a_whole_game(std, tmp_path_factory):
    """The design's frame limits (linked.frame_problems) on every cabinet of test_only_the_layer_writes_its_frame_bytes's run, its
    four autopilots on four distinct road lines (linked.Drive's default, the session lead's ruling on finding A1-F1: players on one
    line collide; the stage plan's results for A1-F1, whose deliberate reproduction is Task A4's)."""
    runs = _whole_game(std, tmp_path_factory)
    _frames_ok(runs)


def _marked() -> list[int]:
    """The harness's marker bytes: every FREE byte of the own frame (frame.FREE), at frame.OWN + its offset."""
    return [frame.OWN + o for lo, hi in frame.FREE for o in range(lo, hi)]


def _game_accesses(run, marked: set[int]) -> list[tuple[str, int, int]]:
    """(kind r/w, pc, byte) of each access of an instruction of the game to a byte of `marked` from the cabinet's link-up on (before
    it the network check's RAM test owns the share: it writes and reads back every byte of it) (byte_taps.lua's A lines: the bus
    word's offset and mask give the bytes; the harness's own Lua accesses are not logged), in order."""
    out = []
    for p in (line.split() for line in open(run.wd / "byte_taps.txt")):
        if len(p) == 7 and p[0] == "A" and int(p[1]) > run.link_frame:
            offset, mask = int(p[4], 16), int(p[5], 16)
            out += [(p[2], int(p[3], 16), offset + i) for i in range(4) if mask >> (8 * i) & 0xFF and offset + i in marked]
    return out


def test_markers_change_nothing(nolink, tmp_path):
    """The --no-link set (the game without the layer): a pair, a whole linked game (the select, a one-lap race, the result, the
    attract after it) with every marker byte (`_marked`: each own frame's FREE bytes) held at a marker from boot frame 400
    (poke_window.lua) and read and write taps on those bytes (byte_taps.lua): no instruction of the game reads or writes one of them
    from the link-up to the run's end (before it the network check's RAM test writes and reads back the whole share; the markers go in
    after it) (the harness's own accesses, poke_window.lua's markers and link_cab.lua's logging, left out), and
    the markers stand in the own frame to the end. So the game neither reads nor writes the harness's marker bytes: a marker changes
    nothing.

    Withdrawn (stage A2, fix round 1, the lead's ruling): the comparison of every F line and own-frame byte of this pair against a
    twin pair without markers, frame for frame from the link-up. Two runs do not repeat frame for frame: the ring counter (the share
    header's byte 6, the master's count of logic frames) is locked to the link-up, the attract countdown's phase is not (it starts when
    the ring lets the attract start: 84, 85 or 86 at the coin on the same frame from the link-up), and the frame on which each cabinet
    sees the other's data moves with the host's scheduling during the run; no placement of the coin makes both fields repeat."""
    from vrtools.mame.runner import LUA_DIR
    marked = _marked()
    marks = ",".join(f"{a:x}={(0x5A ^ (a - frame.OWN)) & 0xFF}:400-1000000" for a in marked)
    spans = ",".join(f"{lo:x}-{hi:x}" for lo, hi in _spans(marked))
    env = {"VR_POKE_WINDOW": marks, "VR_BYTE_TAPS": spans, "VR_BYTE_TAPS_LOG": "byte_taps.txt"}
    cabs = [linked.Cab(entry=3, env=env, extra_lua=(LUA_DIR / "poke_window.lua", LUA_DIR / "byte_taps.lua")) for _ in range(2)]
    runs = group(nolink, tmp_path, cabs, 300, drive=linked.Drive(one_lap=True, winner=0))
    for r in runs:
        assert _game_accesses(r, set(marked)) == [], (r.wd.name, "the game's accesses to marker bytes (kind, pc, byte)",
                                                      [(k, hex(pc), hex(a)) for k, pc, a in _game_accesses(r, set(marked))[:8]])
        assert r.frame_of("attract") > r.frame_of("end") > r.frame_of("green"), (r.wd.name, "not a whole game")
        last = region(r, "own", r.frame_of("attract"))
        assert all(byte(last, a - frame.OWN) == (0x5A ^ (a - frame.OWN)) & 0xFF for a in marked), (r.wd.name, "a marker not held")
        assert open(r.wd / "byte_taps.txt").read().count("END ") > 100, (r.wd.name, "the taps' log is short")


def _spans(addresses) -> list[tuple[int, int]]:
    """Runs of consecutive addresses as (first, last)."""
    out = []
    for a in sorted(addresses):
        if out and out[-1][1] == a - 1:
            out[-1] = (out[-1][0], a)
        else:
            out.append((a, a))
    return out
