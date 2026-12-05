"""Linked play, stage A0: the linked harness's own rules, on synthetic input (tests/linked.py): no MAME, no disc, no ROM; runs in the
public CI. The load's excuse (`linked.LINKED_LOAD_PASSES`), the second game's own table writes, a cabinet coined by a raw wheel."""
from pathlib import Path

from tests import linked
from tests.linked import Cab, Drive
from vrtools.mame import ring


def test_the_load_excuse_has_its_edges():
    """The repeated picture after the course load (linked.LINKED_LOAD_PASSES, the session lead's ruling, A0; no MAME): on a linked
    cabinet one stale pass among the first two passes after the load's long pass, before the green, is excused; two are not, the
    third pass is not, one at the green is not. A one-cabinet run keeps the one-cabinet rule: the first pass only."""
    load, passes, green = 1417, (1419, 1421, 1423), 1676

    def stale(link_id, frames, at_green=green):
        run = linked.CabRun(Path("synthetic"), link_id, None if link_id == ring.NO_LINK else 240, None, None, 0, [], list(frames),
                            {"load": load - 2, "green": at_green}, {}, [], None, after_load=passes)
        return run.stale
    assert stale(ring.MASTER, [1419]) == []
    assert stale(ring.SLAVE, [1421]) == []
    assert stale(ring.SLAVE, [1419, 1421]) in ([1421], [1419])
    assert len(stale(ring.SLAVE, [1419, 1421])) == 1
    assert stale(ring.MASTER, [1423]) == [1423]
    assert stale(ring.MASTER, [1421], at_green=1421) == [1421]
    assert stale(ring.SLAVE, [1419, 1500]) == [1500]
    assert stale(ring.NO_LINK, [1419]) == []
    assert stale(ring.NO_LINK, [1421]) == [1421]


def test_each_game_has_its_own_table_writes(tmp_path):
    """link_cab.lua's T lines carry the game's number: a session with a second game (`Cab.again`) gives each CabRun the writes of
    its own game only."""
    (tmp_path / "link.txt").write_text("E 700 1 coin\nE 1200 1 load\nT 1300 1 fc4000 40ea00 1 ffff\nT 1301 1 fc4000 40ea02 1 ffff\n"
                                       "E 5000 2 coin\nE 5500 2 load\nT 5600 2 fc4000 40ec40 1 ffff\n")
    run = linked._parse(tmp_path, ring.NO_LINK, 0)
    assert run.table_writes() == [0x40EA00, 0x40EA02]
    assert run.second is not None and run.second.table_writes() == [0x40EC40]


def test_a_raw_wheel_coins_and_only_a_cabinet_with_neither_stays_out(tmp_path):
    """`Cab(wheel=...)` with no entry coins (a cabinet of the arcade's own set picks by the raw wheel); `Cab()` never coins."""
    lines = {(0, 0): tmp_path / "line.csv"}
    env = linked._env(Cab(wheel=175), 0, tmp_path, lines, Drive(), False)
    assert env["VR_LINK_COIN"] == "700" and env["VR_LINK_WHEEL"] == "175" and "VR_LINK_ENTRY" not in env
    env = linked._env(Cab(entry=3), 0, tmp_path, lines, Drive(), False)
    assert env["VR_LINK_COIN"] == "700" and env["VR_LINK_ENTRY"] == "3"
    assert "VR_LINK_COIN" not in linked._env(Cab(), 0, tmp_path, lines, Drive(), False)


def test_each_cabinet_drives_its_own_line():
    """Stage A1 (the session lead's ruling on finding A1-F1): with Drive.lines None, cabinet k's autopilot drives the (k mod n)-th
    of the n distinct road lines the loaded entry has (a line table repeats lines in its eight slots: the slot of each distinct line's
    first occurrence, in table order), so that the players do not all sit on one line; an explicit Drive.lines is taken as given."""
    from types import SimpleNamespace as P
    three = [[P(x=float(s), z=0.0)] for s in (0, 1, 1, 2, 2, 2, 2, 1)]       # three distinct lines in slots 0, 1, 3
    one = [[P(x=5.0, z=0.0)] for _ in range(8)]
    assert [linked.cabinet_line(k, three) for k in range(4)] == [0, 1, 3, 0]
    assert [linked.cabinet_line(k, one) for k in range(4)] == [0, 0, 0, 0]
