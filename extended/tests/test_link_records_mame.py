"""Linked play, stage A1: the laps, the clock and the record of a settled linked race (design D3 goals 4, 6; D6.8; the stage plan
docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md sections 5-8). A linked race has the one-cabinet laps and clock grants;
GRANDPRIX keeps its twenty laps and records nothing; the race ends for all when the first crosses the line, and only the winner
records, under the raced course; the ranking id is the raced entry's on every cabinet; the battery RAM is v0.6.1's. Every run also
holds the frame limits on every cabinet (linked.frame_problems). Needs MAME, VR_ROMDIR, VR_PS2_DISC and VR_V061_PS2_SET (skips without
them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil

import pytest

from tests import linked
from tests.link_votes import Cab, cells, check_vote
from tests.linked import Drive
from vrtools.arcade import ranking
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")
END_BOUND = 4                    # frames on the race clock from the winner's goal to a loser's result (the stage plan, section 12)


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
def d(std):
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    return decode_directory(RomSet.from_zip(std / "vr.zip", verify=False))


def _ok(runs):
    assert [linked.frame_problems(r, rain=False) for r in runs] == [[]] * len(runs)
    return runs


LEVEL = 0x501110                 # the clock's level: the loader serves its variant's record of this level (the stage plan, section 12)
ONE_CABINET, LINKED = 0, 1       # the time record variants the loader's test chooses between (race.TIME_TABLES' order; a blob's alike)


def _record(rs, e, variant: int, level: int) -> tuple[int, ...]:
    """The time record the loader's own tables hold for entry `e` (a directory entry), `variant` and `level`, read from the built set:
    a converted entry's race blob, an original's template chain (race.py)."""
    from vrtools.arcade import race
    r = race.decode_race_blob(rs, e.race).times[(variant, level)] if e.race else race.time_record(rs, variant, e.template, level)
    return (r.initial, *r.extensions)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


@pytest.mark.parametrize("entry", [0, 3])                               # an original, a converted course
def test_a_linked_race_has_the_one_cabinet_laps_and_clock(std, nolink, tmp_path, entry, d):
    """The linked race has the one-cabinet laps and clock grants at the operator's DIFFICULTY of the group, as the arcade's linked
    game takes its level (the session lead's ruling, A1: the level is the arcade's linked one; the layer writes nothing for it).
    Laps: those of a one-cabinet game of the entry. The level cell: one value on every cabinet, the one the arcade's own linked game
    (the --no-link build, the same picks) has at its load. The time record at the green: word for word the loader's own table's
    record for the one-cabinet variant at that level (read from the built set), and not the linked variant's at that level (on both
    entries the two records differ: the stage plan, section 12), which proves that LAPS_GATE chose the one-cabinet variant."""
    from vrtools.arcade.romset import RomSet
    watch = ((LEVEL, 1),)
    (alone,) = _ok(linked.run_group(std, tmp_path / "one", [Cab(entry=entry, link_id=ring.NO_LINK)], 60))
    runs = _ok(linked.run_group(std, tmp_path / "two", [Cab(entry=entry, watch=watch), Cab(entry=entry, watch=watch)], 60))
    arcade = _ok(linked.run_group(nolink, tmp_path / "arcade", [linked.Cab(entry=entry, watch=watch)] * 2, 60))
    levels = {r.cell("load", LEVEL) for r in runs}
    assert len(levels) == 1, ("the group's cabinets load different levels", levels)
    level = levels.pop()
    assert {r.cell("load", LEVEL) for r in arcade} == {level}, "not the arcade's own linked game's level"
    rs = RomSet.from_zip(std / "vr.zip", verify=False)
    one, two = _record(rs, d[entry], ONE_CABINET, level), _record(rs, d[entry], LINKED, level)
    assert one != two, (entry, level, "the one-cabinet and linked records are equal: this entry proves nothing of the variant")
    for r in runs:
        assert r.raced.laps == alone.raced.laps, (r.wd.name, r.raced.laps, alone.raced.laps)
        assert r.time_record() == one, (r.wd.name, "the time record is not the one-cabinet variant's at the group's level")


def test_grandprix_keeps_twenty_laps_and_records_nothing(std, tmp_path):
    gp = {ring.RACE_MODE_CELL: 1}
    runs = _ok(linked.run_group(std, tmp_path, [Cab(entry=3, settings=gp), Cab(entry=3, settings=gp)], 300, drive=Drive(one_lap=True)))
    r = check_vote(runs)
    assert (r.entry, r.laps) == (3, linked.GRANDPRIX_LAPS) and [x.table_writes() for x in runs] == [[], []]


def test_the_winner_files_under_the_raced_course_not_its_own_pick(std, tmp_path):
    cabs = [Cab(entry=3), Cab(entry=4), Cab(entry=4)]                   # Mountain by majority; the cabinet that picked Island wins
    runs = _ok(linked.run_group(std, tmp_path, cabs, 300, drive=Drive(one_lap=True, winner=0)))
    table = ranking.NEW_TABLES[4 - 3]
    assert check_vote(runs).entry == 4
    assert runs[0].table_writes() and all(table <= a < table + ranking.TABLE_BYTES for a in runs[0].table_writes())
    assert runs[1].table_writes() == runs[2].table_writes() == []


def _modes_at(run, at):
    for line in open(run.wd / "link.txt"):
        p = line.split()
        if p and p[0] == "F" and int(p[1]) == at:
            return int(p[2], 16)
    raise AssertionError((run.wd, at))


def _record_flags(run):
    """The record flag's values (cars.records.RECORD_FLAG, set by the race end's record test) from the race's end on (race_end.lua's
    M lines: frame, mode, state, flag, record, handler)."""
    end = run.frame_of("end")
    return [int(p[5], 16) for p in (line.split() for line in open(run.wd / "end.txt")) if p and p[0] == "M" and int(p[1]) >= end]


def _race_clock(run) -> dict[int, int]:
    """{frame: the race clock} (0x50116c, 1/32 s counting down, the master's copied to every cabinet each frame: race.txt's P lines,
    column 11, logged from the boot under VR_RACE_LOG_FROM=0)."""
    return {int(p[1]): int(p[10]) for p in (line.split() for line in open(run.wd / "race.txt")) if len(p) > 10 and p[0] == "P"}


def _on_the_clock(run, f: int) -> tuple[int, int]:
    """(the race clock at frame f, the frames since that value's first frame in the run of frames that holds it at f)."""
    clock = _race_clock(run)
    v, k = clock[f], f
    while clock.get(k - 1) == v:
        k -= 1
    return v, f - k


def end_lags(won, lost) -> list[tuple[str, int, int, int]]:
    """(cabinet, its race clock at its result, the winner's at its goal, the result's frames after the goal on the race clock) for each
    loser: a loser's result frame x is put on the winner's frames as F_w(v) + (x - F_r(v)), v the clock at x and F_c(v) the first
    frame of v on cabinet c."""
    v, since = _on_the_clock(won, won.frame_of("end"))
    return [(r.wd.name, *(lambda u, s: (u, v, s - since))(*_on_the_clock(r, r.frame_of("end")))) for r in lost]


def test_the_race_ends_for_all_when_the_first_crosses_the_line(std, tmp_path):
    """The winner's goal (next mode 0x19) and each loser's result (0x15) within END_BOUND frames of it, counted on the race clock (the
    lead's ruling, stage A2 fix round 1: the master's clock, copied to every cabinet every frame, is the one count the cabinets share;
    the frames from each cabinet's link-up drift with the host's scheduling during the race), the clock the same value at the goal and
    at every result (partly so by construction: the clock stops at each cabinet's own end, so the lag is counted from that stop;
    a loser that ended before the goal or ran on after it still fails the bound); only the winner's record flag is set."""
    runs = _ok(linked.run_group(std, tmp_path, [Cab(entry=3), Cab(entry=3), Cab(entry=3)], 300, drive=Drive(one_lap=True, winner=0)))
    check_vote(runs)
    won, *lost = runs
    assert _modes_at(won, won.frame_of("end")) == 0x19
    for (name, at_end, at_goal, lag), r in zip(end_lags(won, lost), lost):
        assert _modes_at(r, r.frame_of("end")) == 0x15, r.wd.name
        assert at_end == at_goal, (name, "the race clock differs at the goal and the result", at_goal, at_end)
        assert 0 <= lag <= END_BOUND, (name, "the result's frames after the goal on the race clock", lag)
        assert set(_record_flags(r)) == {0}, r.wd.name
    assert 1 in _record_flags(won)


def test_the_ranking_id_is_the_raced_entrys_to_the_attract(std, tmp_path, d):
    """RANKING_INDEX reads ranking.ranking_ids(d)[entry] of the settled entry on every cabinet from "load" to the first attract
    page, whichever entry that cabinet picked."""
    runs = _ok(linked.run_group(std, tmp_path, [Cab(entry=3), Cab(entry=4), Cab(entry=4)], 300, drive=Drive(one_lap=True, winner=0)))
    entry = check_vote(runs).entry
    want = ranking.ranking_ids(d)[entry]
    for r in runs:
        for m in ("load", "green", "end"):
            assert r.cell(m, ranking.RANKING_INDEX) == want, (r.wd.name, m)
        timeline = cells(r, ranking.RANKING_INDEX)
        held = [v for f, v in timeline if f <= r.frame_of("load")][-1:] + [v for f, v in timeline
                                                                           if r.frame_of("load") < f < r.frame_of("attract")]
        assert held and all(v[0] == want for v in held), (r.wd.name, [v[0] for v in held])


def _boot(set_dir, wd, nvram: bytes | None, seconds=40):
    """One cabinet, LINK ID NO LINK, left in the attract for `seconds`, its battery RAM `nvram` (None: a fresh one); its battery RAM
    after the run."""
    (wd / "nvram" / "vr").mkdir(parents=True, exist_ok=True)
    if nvram is not None:
        (wd / "nvram" / "vr" / "nvram").write_bytes(nvram)
    linked.run_group(set_dir, wd, [linked.Cab(link_id=ring.NO_LINK)], seconds)
    return (wd / "nvram" / "vr" / "nvram").read_bytes()


MAGIC, MAGIC_BYTES = 0x40E6D0, 18          # the S-RAM magic the boot checks (ranking.py's docstring)


def _tables(nv: bytes) -> dict[str, bytes]:
    """What a battery RAM keeps of the rankings (each address as offset into the 64 KB file at 0x400000): every ranking table, the
    slot words, the S-RAM magic and the reverse blocks' tags."""
    def at(addr, n):
        return nv[addr - 0x400000:addr - 0x400000 + n]
    out = {f"table {t:#x}": at(t, ranking.TABLE_BYTES) for t in ranking.ORIG_TABLES + ranking.NEW_TABLES}
    out.update({f"short {t:#x}": at(t, ranking.SHORT_ENTRIES * 24) for t in ranking.REVERSE_TABLES + ranking.ORIG_REVERSE_TABLES})
    out.update({f"slot {t:#x}": at(t, 4) for t in ranking.ORIG_SLOTS})
    out["new slots"] = at(ranking.NEW_SLOTS, 4 * 10)
    out["magic"] = at(MAGIC, MAGIC_BYTES)
    out["tags"] = at(ranking.REVERSE_TAG, 4) + at(ranking.ORIG_TAG, 4)
    return out


def test_the_battery_ram_layout_and_tag_are_v061s(std, tmp_path):
    """A battery RAM saved by a linked game (two cabinets, a one-lap race the master wins, to the attract) boots in a copy of
    VR_V061_PS2_SET with every table kept; and one saved by v0.6.1 (a one-cabinet game with a record) boots on the standard build
    with every table kept."""
    from tests.reference_sets import reference_set
    from vrtools.cli import EXTRA_ZIPS
    v061 = tmp_path / "v061"
    v061.mkdir()
    for name in ("vr.zip", *EXTRA_ZIPS):
        shutil.copy(reference_set("VR_V061_PS2_SET") / name, v061 / name)
    runs = _ok(linked.run_group(std, tmp_path / "linked", [Cab(entry=3), Cab(entry=3)], 300, drive=Drive(one_lap=True, winner=0)))
    assert runs[0].table_writes(), "the linked game recorded nothing"
    saved = (runs[0].wd / "nvram" / "vr" / "nvram").read_bytes()
    assert _tables(_boot(v061, tmp_path / "in_v061", saved)) == _tables(saved)
    (one,) = linked.run_group(v061, tmp_path / "v061_game", [linked.Cab(entry=3, link_id=ring.NO_LINK)], 300, drive=Drive(one_lap=True))
    assert one.table_writes(), "the v0.6.1 game recorded nothing"
    theirs = (one.wd / "nvram" / "vr" / "nvram").read_bytes()
    assert _tables(_boot(std, tmp_path / "in_std", theirs)) == _tables(theirs)
