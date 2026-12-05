"""Linked play, stage A0: the linked harness (tests/linked.py, vrtools/mame/ring.py, vrtools/mame/lua/link_cab.lua) on this tree's
PS2 Tracks set, and the RAM block the stage proposes for the link layer. Two to four headless MAME instances in a loopback ring,
frames counted from the link-up, outcomes asserted (never byte-exact RAM). Needs MAME, VR_ROMDIR and VR_PS2_DISC (skips without
them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil

import pytest

from tests import linked
from tests.linked import Cab, Drive, Raced
from vrtools.arcade.directory import FALLBACK
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")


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
def d(std):
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    return decode_directory(RomSet.from_zip(std / "vr.zip", verify=False))


def test_a_pair_on_the_no_link_set_races_the_arcades_linked_game(nolink, tmp_path, d):
    r = linked.same_race(linked.run_group(nolink, tmp_path, [Cab(entry=3), Cab(entry=3)], 60))
    assert (r.entry, r.direction, r.weather, r.car, r.laps) == (FALLBACK[d[3].template], 0, 0, 0, linked.ARCADE_LAPS)


def test_four_cabinets_share_one_select_and_one_race(nolink, tmp_path):
    runs = linked.run_group(nolink, tmp_path, [Cab(entry=4), Cab(entry=4), Cab(entry=5), Cab(entry=5)], 90)
    linked.same_race(runs)
    assert {r.frame_of("coin") - r.link_frame for r in runs} == {700}                        # frames count from the link-up
    assert [linked.frame_problems(r, rain=False) for r in runs] == [[], [], [], []]


@pytest.mark.parametrize("left", [None, 1, 2, 3])                       # every screen pressed; then one of the last three left to its countdown
def test_the_driver_answers_the_four_screens_on_one_cabinet(std, tmp_path, d, left):
    cab = Cab(entry=3, direction=1, weather=1, car=3, press=tuple(k != left for k in range(4)), link_id=ring.NO_LINK)
    (run,) = linked.run_group(std, tmp_path, [cab], 90)
    assert run.raced == Raced(3, d[3].template, 1, 1, 3, run.raced.laps)


def test_a_second_game_is_driven(std, tmp_path, d):
    """One cabinet, a one-lap race: Island REVERSE RAIN COUPE; then, coined from the attract's first load, a second game with the
    pick Mountain and every other screen left at its first choice: it races Mountain, NORMAL, DRY, the F-1. Each game's table
    writes are its own (none in either: the reasons below)."""
    cab = Cab(entry=3, direction=1, weather=1, car=3, link_id=ring.NO_LINK, again=Cab(entry=4))
    (run,) = linked.run_group(std, tmp_path, [cab], 300, drive=Drive(one_lap=True))
    assert run.raced == Raced(3, d[3].template, 1, 1, 3, run.raced.laps)
    assert run.second is not None and run.second.raced == Raced(4, d[4].template, 0, 0, 0, run.second.raced.laps)
    # each game its own ranking-table writes (link_cab.lua's T lines carry the game; tests/test_linked_rules.py pins the split): the
    # first race is a RAIN race, which records nothing (the weather's record gate), and the second is never finished in the session
    assert run.table_writes() == [] and run.second.table_writes() == []


BOOT_FRAMES = 10                    # the boot's work RAM clear: memtrace.lua's frames 0..9


def test_the_link_ram_block_is_free(nolink, tmp_path):
    """A write tap on the RAM block the stage plan proposes (link.layout.RAM_BLOCK) from the first frame (memtrace.lua): through
    the boot, the attract, a four-cabinet linked game (one lap, Island) to the attract after its race, and a one-cabinet RAIN game
    in a new car (Mountain, the PROTOTYPE): no write but the boot's clear of the work RAM (one instruction writing each halfword of
    the block once, in the first BOOT_FRAMES frames), no write after it to the run's end, and no nonzero byte at any of the moments
    sampled. This is the reading of "no write through the boot" (the session lead's ruling, A0): taken literally it cannot hold for
    any block of the work RAM, because the game's initialiser clears all of it at the boot (this block's 128 halfwords included,
    measured on every cabinet); that clear is no use of the block, so the test asserts its shape and nothing beyond it.

    It proves that the GAME never uses the block, so it runs on the --no-link build (the session lead's ruling, A1): from stage A1
    on the link layer owns the block on the standard build. The standard build's half: a NO LINK game never touches it but by the
    loader's three replaced tests (tests/test_link_one_cabinet.py::test_a_no_link_game_never_touches_the_layers_ram), and on a
    linked standard cabinet every writer of it is the layer's own code
    (tests/test_link_course_mame.py::test_only_the_layer_writes_its_frame_bytes)."""
    from vrtools.arcade.link.layout import RAM_BLOCK
    span = f"{RAM_BLOCK.start:x}-{RAM_BLOCK.start + RAM_BLOCK.size - 1:x}"

    def tapped(k):
        return {"VR_TRACE_LOG": str(tmp_path / f"trace{k}.txt"), "VR_TRACE_WRITE": span, "VR_TRACE_FINE": "1"}
    watch = ((RAM_BLOCK.start, RAM_BLOCK.size),)
    four = linked.run_group(nolink, tmp_path / "four", [Cab(entry=3, watch=watch, env=tapped(k)) for k in range(4)], 240,
                            drive=Drive(one_lap=True))
    (one,) = linked.run_group(nolink, tmp_path / "one", [Cab(entry=4, weather=1, car=2, link_id=ring.NO_LINK, watch=watch,
                                                          env=tapped("one"))], 150)
    linked.same_race(four)
    assert one.raced is not None and (one.raced.weather, one.raced.car) == (1, 2)
    for r in four:
        assert r.frame_of("end") > r.frame_of("green"), "the four-cabinet race did not end"
        assert r.frame_of("attract") > r.frame_of("end"), "no attract after the race"
    for k in (0, 1, 2, 3, "one"):
        writes = [line.split() for line in open(tmp_path / f"trace{k}.txt") if line.startswith("W ")]
        late = [w for w in writes if int(w[1]) >= BOOT_FRAMES]
        assert late == [], (k, "writes after the boot (W frame pc address count)", late[:5])
        assert len({w[2] for w in writes}) == 1, (k, "the boot's writes come from more than one instruction", writes[:5])
        assert sorted(int(w[3], 16) for w in writes) == list(range(RAM_BLOCK.start, RAM_BLOCK.start + RAM_BLOCK.size, 2)), \
            (k, "the boot's clear does not write each halfword once")
        assert all(w[4] == "1" for w in writes), (k, writes[:5])
    for r in four + [one]:
        for moment in ("settled", "load", "green") + (("end",) if r in four else ()):
            assert r.cell(moment, RAM_BLOCK.start, RAM_BLOCK.size) == 0, (r.wd, moment)

