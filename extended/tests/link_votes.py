"""Linked play, stage A1: what a linked group voted, read back from each cabinet's logs (tests/linked.py's runs): the leader, the picks
each cabinet sent as the leader's slots held them, the leader's draws, and `check_vote`, the vote's rule (vrtools/arcade/link/vote.py)
held against what every cabinet raced.

The frame bytes come from link_cab.lua's B lines (a change log of each own frame and slots 1..4, linked.REGION); a cabinet's node id
from its F lines' header (share byte 2). `Cab` is tests/linked.py's with what these readings need: the ranking id and the layer's RAM
cells watched at each moment (Cab.watch), and link_watch.lua logging the layer's cells at every change (LINK_WATCH, in the cabinet's own
work directory)."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from tests import linked
from vrtools.arcade.link import frame, layout, vote
from vrtools.arcade.ranking import RANKING_INDEX

LINK_WATCH = "link_watch.txt"
CELLS = ((layout.GATE, 6), (RANKING_INDEX, 1))     # GATE, LAPS_GATE, TICK, ACTIVE, APPLIED, PHASE; the ranking id
WATCH = ((RANKING_INDEX, 1), (layout.GATE, 6))     # the ranking id; the cells


def Cab(**kw) -> linked.Cab:
    """tests/linked.py's Cab, watching the ranking id and the layer's cells (`WATCH`) and logging the cells (link_watch.lua); a
    `screen=True` keyword also dumps the result screen (link_watch.lua's VR_LW_SCREEN)."""
    from vrtools.mame.runner import LUA_DIR
    screen = kw.pop("screen", False)
    env = {"VR_LW_LOG": LINK_WATCH, "VR_LW_CELLS": ",".join(f"{a:x}:{n}" for a, n in CELLS), **({"VR_LW_SCREEN": "1"} if screen else {}),
           **dict(kw.pop("env", {}))}
    return linked.Cab(**{"watch": WATCH + tuple(kw.pop("watch", ())), "env": env,
                         "extra_lua": (LUA_DIR / "link_watch.lua",) + tuple(kw.pop("extra_lua", ())), **kw})


def node(run) -> int:
    """The cabinet's node id (share byte 2) after its link-up."""
    for line in open(Path(run.wd) / "link.txt"):
        p = line.split()
        if p and p[0] == "F" and run.link_frame is not None and int(p[1]) > run.link_frame:
            return int(p[7][4:6], 16)
    raise AssertionError((run.wd, "never linked"))


def region(run, name: str, at: int) -> bytes:
    """The bytes linked.REGION of region `name` ("own", "s1".."s4") of `run` as they stood at the frame end `at`."""
    last = None
    for line in open(Path(run.wd) / "link.txt"):
        p = line.split()
        if len(p) == 4 and p[0] == "B" and p[2] == name:
            if int(p[1]) > at:
                break
            last = p[3]
    assert last is not None, (run.wd, name, at, "no B line")
    return bytes.fromhex(last)


def byte(raw: bytes, offset: int, size: int = 1) -> int:
    return int.from_bytes(raw[offset - linked.REGION[0]:offset - linked.REGION[0] + size], "little")


def _mine(runs):
    return [r for r in runs if r.link_id != linked.ring.NO_LINK]


def leader(runs) -> int:
    """The node id every member's G_LEADER names at "settled"."""
    ids = {byte(region(r, "own", r.frame_of("settled")), frame.G_LEADER) for r in _mine(runs)}
    assert len(ids) == 1 and 0 not in ids, ("the members name different leaders (or none)", ids)
    return ids.pop()


def _leader_run(runs):
    lead = leader(runs)
    found = [r for r in _mine(runs) if node(r) == lead]
    assert len(found) == 1, ("no cabinet of the group is the leader", lead)
    return found[0]


def sent(runs) -> list[dict[str, int]]:
    """Per cabinet: its P_ picks by vote.FIELDS name, as the leader's slots held them at "settled"."""
    lead = _leader_run(runs)
    at = lead.frame_of("settled")
    offs = dict(zip(vote.FIELDS, (frame.P_ENTRY, frame.P_DIRECTION, frame.P_WEATHER, frame.P_CAR)))
    out = []
    for r in _mine(runs):
        raw = region(lead, f"s{node(r)}", at)
        out.append({f: byte(raw, o) for f, o in offs.items()})
    return out


def draws(runs) -> dict[str, int]:
    """Field -> the leader's r."""
    lead = _leader_run(runs)
    raw = region(lead, "own", lead.frame_of("settled"))
    return {f: byte(raw, frame.R_DRAWS + k) for k, f in enumerate(vote.FIELDS)}


def _directory(runs):
    """The directory of the set the linked cabinets of `runs` ran (each run's own ROM folder, tests/linked.py's CabRun.rom_dir; one
    set for all of them: one folder, or folders holding the same vr.zip, as `vrtools link`'s prepared copies do, stage A5)."""
    from vrtools.arcade.directory import decode_directory
    from vrtools.arcade.romset import RomSet
    folders = sorted({Path(r.rom_dir) for r in _mine(runs)})
    assert len({(f / "vr.zip").read_bytes() for f in folders}) == 1, ("the linked cabinets ran different sets", folders)
    return decode_directory(RomSet.from_zip(folders[0] / "vr.zip", verify=False))


def check_vote(runs, fields: Sequence[str] = ("entry",)) -> linked.Raced:
    """same_race(runs); R_OURS set on the leader; for each field f: getattr(raced, f) == vote.settle([s[f] for s in sent(runs)],
    draws(runs)[f]); and on every cabinet RANKING_INDEX at "load" == ranking.ranking_ids(d)[raced.entry]."""
    from vrtools.arcade.ranking import ranking_ids
    raced = linked.same_race(runs)
    lead = _leader_run(runs)
    assert byte(region(lead, "own", lead.frame_of("settled")), frame.R_OURS) == 1, "the leader did not settle the group as ours"
    picks, r = sent(runs), draws(runs)
    for f in fields:
        assert getattr(raced, f) == vote.settle([s[f] for s in picks], r[f]), (f, getattr(raced, f), picks, r)
    want = ranking_ids(_directory(runs))[raced.entry]
    assert [x.cell("load", RANKING_INDEX) for x in _mine(runs)] == [want] * len(_mine(runs)), "the ranking id at the load"
    return raced


def cells(run, at: int = layout.GATE) -> list[tuple[int, bytes]]:
    """(frame, the range of CELLS that starts at `at`) at each change, from link_watch.lua's log."""
    out = []
    for line in open(Path(run.wd) / LINK_WATCH):
        p = line.split()
        if len(p) == 4 and p[0] == "C" and int(p[2], 16) == at:
            out.append((int(p[1]), bytes.fromhex(p[3])))
    return out
