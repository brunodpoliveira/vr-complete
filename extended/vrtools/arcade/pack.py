"""Phase 90: a pack is a plan for the set's seven converted menu slots (design docs/superpowers/specs/2026-11-26-ps2-pack-design.md).

Pack 1 ("saturn", "Virtua Racing Extended") is the released set: the seven Saturn courses of `tencourse.COURSES`, ten entries on
the wheel, the start gantry's frames copied whole, the battery RAM magic `ranking.NEW_MAGIC`. `vrtools build` makes it byte for
byte as before, through `tencourse.build_all` (not `build_pack`); tests/test_pack1_identity.py holds it to the released digests.

Pack 2 ("ps2", "Virtua Racing Extended: PS2 Tracks") holds the arcade's three courses and the PS2 game's three (Sega Ages 2500
Vol. 8: Virtua Racing FlatOut, the Japanese release), each at the best detail the frame allows (`Ps2Plan.tiers`, note §13), on a
six-entry wheel: Island (bank 1, pit stop), Mountain (bank 2), Beltway (bank 1); slots 7-10 are hidden copies of Beltway (no
Saturn course fits beside them). Its spare polygon ROM comes first from the start gantry stored as the arcade's own frames plus a
small lettering object each (`gantry="lettering"`); its battery RAM magic is its own, so a battery RAM saved by the other pack is
cleared at boot instead of showing times under the wrong course (its run line names its own battery RAM folder).

A slot is a `Ps2Plan` (`ps2entry.convert_ps2_course`) or a `Hidden` copy of an earlier slot (pack 1's are `tencourse.CoursePlan`)."""
from __future__ import annotations

from dataclasses import dataclass, replace

from vrtools.arcade.ranking import NEW_MAGIC
from vrtools.arcade import shape
from vrtools.arcade.course import CLONE_OF_BANK
from vrtools.arcade.select import MENU
from vrtools.arcade.tencourse import BANK_ONE_GRID, BANK_ONE_PAIRS, COURSES, NEW_COURSES, CoursePlan  # noqa: F401

TEMPLATE_OF_BANK = {1: 0, 2: 1, 3: 2}                        # data bank -> its host's data index (0 Bay Bridge, 1 Acropolis, 2 Big Forest)
TEMPLATE_OF_BANK.update({b: TEMPLATE_OF_BANK[o] for b, o in CLONE_OF_BANK.items()})         # (M6b: a copy of a bank has that bank's host)
PACK2_MAGIC = b"S-RAM CHECK OK P2\x00"      # pack 2's battery RAM magic (pack 1: ranking.NEW_MAGIC, "S-RAM CHECK OK 10")


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class Ps2Plan:
    """Where a PS2 course goes and how much of it: `index` is its number on the disc (`vrtools.ps2.course.COURSES`); bank, TGP slot,
    template (the bank's host) and label as a CoursePlan's. The detail: upright faces within `upright_keep` of the road never
    thinned (the roadside), every face beyond `far_cut` dropped (None: none), each structure's coplanar faces merged (`merge`;
    `windows`: the window bands folded into their wall's colour), the one-player mesh within `near_detail` of the road (None: the
    split-screen mesh everywhere), far silhouettes within `far_budget` bytes (0: none). `pit`: the PS2's pit lane as a pit stop
    (both directions: the reverse pair and box by the Saturn path's rule, `ps2entry.reverse_pit_of`). Tunnel and overpass
    stretches are always flagged (the tunnel sound; the storm's cover)."""
    index: int
    name: str
    bank: int
    tgp_slot: int
    template: int
    label: int
    laps: int = 5
    time_factor: float = 1.0
    pace: float = 1.0
    reverse: bool = True
    reverse_pairs: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, 7)
    reverse_grid: tuple[int, ...] | None = None
    pit: bool = False
    upright_keep: float = 60.0
    far_cut: float | None = None
    merge: bool = True
    windows: bool = False
    near_detail: float | None = None
    far_budget: int = 0
    tiers: tuple = ()                   # richer details, richest first: each (near_detail, far_cut, windows); with `frame_records`
                                        # every tile cell takes the richest tier the frame allows (`ps2entry.graded_cells`)
    frame_records: int | None = None    # scenery records a frame (Phase 28's model, every road point, both ways) never exceeded
    poly_budget: int | None = None      # with `tiers`: the scenery's polygon bytes at most (cells stepped down, the heaviest first)
    frame_cuts: tuple = ()              # with `tiers`: (direction "normal"/"reverse", first, last road point of that direction,
                                        # records) taken off those frames' caps, the farthest cells stepped down first: where MAME
                                        # measured a RAIN frame over the rain's room (tests/test_pack_rate.py's RECORDS_MAX)


@dataclass(frozen=True)
class PlainPlan(Ps2Plan):
    """vr-complete: a course that is not on the PS2 disc and goes through the PS2 course path (`coursekit.make_course`
    makes its source). `source` says where it comes from. `index` is not used."""
    source: str = ""


@dataclass(frozen=True)
class DeluxePlan(PlainPlan):
    """vr-complete (docs/ROADMAP.md, M13): a course of the 32X ROM of Virtua Racing Deluxe. `source` is its name in
    `deluxe32x.COURSES`. The ROM is the file that VR_DELUXE_ROM names."""


@dataclass(frozen=True)
class CustomPlan(PlainPlan):
    """vr-complete (docs/ROADMAP.md, M11): a custom track of the player. `source` is its folder (`custom.course_source`)."""


@dataclass(frozen=True)
class Hidden:
    """A menu entry past the wheel's last band: a copy of slot `of` (its data, panel and picture), never chosen."""
    of: int


@dataclass(frozen=True)
class Pack:
    name: str
    slots: tuple
    menu: int = MENU                    # entries on the wheel (the slots past it are Hidden)
    gantry: str = "frames"              # "frames": the converted courses' own whole copy of the start gantry (pack 1);
                                        # "lettering": the arcade's frames, each followed by a lettering object (pack 2)
    magic: bytes = NEW_MAGIC
    reserve_weather: bool = False       # the storm's bank-0 blocks kept out of the select panels' and pictures' first fit
    # vr-complete (docs/ROADMAP.md, M6b): the ROM past the board's sizes that the pack's set has (`RomSet.with_room`: "polygons",
    # "copro", "program", "data"), and where its per-course blocks start (`shape.blocks_base`; None: in the code area). Only a
    # runtime that reads the extension files runs such a set: MAME does not
    room: tuple = ()
    blocks_base: int | None = None
    cars: bool = False                  # (M7) the four other PS2 cars as models for the player's car (`cardir.install_cars`; pack 2 gets the cars of `arcade.cars` instead)
    link_vote: bool = False             # (M10) the course vote of a linked race counts the set's menu entries (`linkvote.py`)
    music_by_level: bool = False        # (report 13.1) each new entry's start jingle is that of the arcade course of its level
    two_row_grid: bool = False          # (report 14) the cars of a new entry start in pairs, side by side (TWO_ROW_GRID)
    bay_bridge_pit: bool = False        # (report 12) Bay Bridge has a pit stop (`baypit.py`)
    more_cars: bool = False             # (more cars, step 1) room for 40 cars in one block (`morecars.py`)

    @property
    def entries(self) -> int:
        """vr-complete (M6b): the menu entries of the pack's set, the originals with them: the value its build runs under
        (`shape.using`)."""
        return shape.ORIGINALS + len(self.slots)


def ps2_names(pack: Pack) -> list[str]:
    return [s.name for s in pack.slots if isinstance(s, Ps2Plan)]


def check(pack: Pack) -> Pack:
    """PackError unless the plan can be built: seven slots; unique names and TGP slots (0..15, past the originals' 0..2); each
    course in a bank 1..3 hosted by its template; the Hidden slots last, copying an earlier visible slot, and exactly the slots
    past the wheel; gantry and magic as known."""
    if not NEW_COURSES <= len(pack.slots) <= shape.MOST - shape.ORIGINALS:      # vr-complete (M6b): seven, as released, or more
        raise PackError(f"{pack.name}: {len(pack.slots)} slots, {NEW_COURSES} to {shape.MOST - shape.ORIGINALS} needed")
    visible = [s for s in pack.slots if not isinstance(s, Hidden)]
    names = [s.name for s in visible]
    if len(set(names)) != len(names):
        raise PackError(f"{pack.name}: a course twice: {names}")
    slots = [s.tgp_slot for s in visible]
    if len(set(slots)) != len(slots) or not all(3 <= t < 16 for t in slots):
        raise PackError(f"{pack.name}: TGP slots {slots} (unique, 3..15)")
    for s in visible:
        if TEMPLATE_OF_BANK.get(s.bank) != s.template:
            raise PackError(f"{pack.name}: {s.name} in bank {s.bank} with template {s.template} (bank 1 Bay Bridge 0, 2 Acropolis 1, "
                            "3 Big Forest 2)")
    hidden = [k for k, s in enumerate(pack.slots) if isinstance(s, Hidden)]
    if hidden != list(range(pack.menu - 3, len(pack.slots))):
        raise PackError(f"{pack.name}: hidden slots {hidden} for a wheel of {pack.menu} entries")
    for k in hidden:
        if not (0 <= pack.slots[k].of < pack.menu - 3):
            raise PackError(f"{pack.name}: slot {k} copies slot {pack.slots[k].of}, not a visible one")
    if pack.gantry not in ("frames", "lettering"):
        raise PackError(f"{pack.name}: gantry {pack.gantry!r}")
    if len(pack.magic) != len(NEW_MAGIC) or pack.magic[-1:] != b"\0":
        raise PackError(f"{pack.name}: magic {pack.magic!r}")
    return pack


ISLAND = Ps2Plan(4, "ISLAND", 1, 4, 0, 0, pit=True, reverse_pairs=BANK_ONE_PAIRS, reverse_grid=BANK_ONE_GRID, far_budget=74000)
MOUNTAIN = Ps2Plan(3, "MOUNTAIN", 2, 6, 1, 1, far_budget=57000)
BELTWAY = Ps2Plan(5, "BELTWAY", 1, 9, 0, 2, far_cut=60.0, windows=True, reverse_pairs=BANK_ONE_PAIRS, reverse_grid=BANK_ONE_GRID)

SATURN = check(Pack("saturn", tuple(COURSES)))
# Pack 2 at the best detail the arcade can draw (note §13; the owner: "it would be best to add more polygon for the draw distance
# and side details"): each tile cell takes the richest tier its frames allow (the one-player mesh out to 100 / 60 / 30 units, the
# split-screen mesh as driven last) under the course's records cap (`frame_records`) on Phase 28's model of the scenery records a
# frame at every road point both ways. The caps are MEASURED, not computed: the model's first caps (the as-driven set's measured
# RAIN peak plus the headroom to 10 200: Island 5 287 + 1 770 = 7 057, Mountain 2 641 + 2 242 = 4 883, Beltway 4 981 + 1 279 =
# 6 260) gave RAIN frames of 10 495-10 500 records in MAME, so they were lowered by hand until the RAIN peaks held (note §13.2):
# Island 6 500, Mountain 4 450, Beltway 6 000. The polygon ROM is the next limit: with the PS2 courses at that detail no Saturn
# extra fits, so the wheel has six entries (Beltway first, whole; Island and Mountain share the rest by their asks:
# `poly_budget`).
# Phase 90 (the session lead's ruling on the rain's room): where headless RAIN races measured a frame's records over 10 200
# (tests/test_pack_rate.py), those views' caps are lowered and their farthest cells stepped down first (`frame_cuts`): Beltway
# normal 10 494 at road point 257 and 10 117-10 256 at 183-224 (the city, the first lap's bunched field, the player on the
# right-hand side), reverse 10 144 at 101-112. Island's 10 500 at 152-160 was the scripted car's crash there (lookahead 3), not
# the course: on the test's line it peaks at 9 705 / 9 682, so it keeps its detail; Mountain peaks at 8 693 / 9 262.
# BELTWAY_CUTS and the `frame_records` caps are measured values: a change to the converter, the grading or the tiers invalidates
# them; tests/pack2_cuts.py says how to redo them from a failure of tests/test_pack_rate.py (frame -> road point -> the cells that
# view draws -> the cap to lower).
BELTWAY_CUTS = (("normal", 180, 226, 400), ("normal", 252, 262, 700), ("reverse", 99, 115, 400))
ISLAND_TOP = replace(ISLAND, tiers=((100.0, None, False), (60.0, None, False), (30.0, None, False)), frame_records=6500,
                     poly_budget=930000)
MOUNTAIN_TOP = replace(MOUNTAIN, tiers=((100.0, None, False), (60.0, None, False), (30.0, None, False)), frame_records=4450,
                       poly_budget=1045000)
BELTWAY_TOP = replace(BELTWAY, tiers=((60.0, None, False), (30.0, 100.0, False), (None, 100.0, False)), frame_records=6000,
                      poly_budget=1420000, frame_cuts=BELTWAY_CUTS)
PS2 = check(Pack("ps2", (ISLAND_TOP, MOUNTAIN_TOP, BELTWAY_TOP, Hidden(2), Hidden(2), Hidden(2), Hidden(2)),
                 menu=6, gantry="lettering", magic=PACK2_MAGIC, reserve_weather=True))
# vr-complete (docs/ROADMAP.md, M6b step 5): the first pack with courses of the two discs, and the test of the new ROM regions
# together. It keeps the released count of 10 entries (4 Saturn courses, the 3 PS2 courses), so the rankings and the weather
# are as in the released packs. The PS2 courses are in the copies of their banks, with TGP slots that pack 1 does not use.
MIXED_MAGIC = b"S-RAM CHECK OK MX\x00"
MIXED = check(Pack("mixed", (*COURSES[:4], replace(ISLAND_TOP, bank=4, tgp_slot=10), replace(MOUNTAIN_TOP, bank=5, tgp_slot=11),
                             replace(BELTWAY_TOP, bank=4, tgp_slot=12)),
                   magic=MIXED_MAGIC, reserve_weather=True, room=("polygons", "copro", "program", "data"), blocks_base=0x300000))
# vr-complete (docs/ROADMAP.md, M13 step 5): the two courses of the 32X ROM that no other version has, through the PS2 course
# path. Sand Park's ground is 1640 by 1603 units and Highland's 846 by 1350: each has its own place on the map
# (`deluxe32x.course_source`).
NEW_COURSES_32X = 7                                                                  # (tencourse.NEW_COURSES: a set has 7 new entries)
DELUXE_TIERS = ((100.0, None, False), (60.0, None, False), (30.0, None, False))     # (the 32X ground is one set: each tier has it)
# The time factors (docs/ROADMAP.md, the time of the 32X courses, 2026-12-03). The time follows the length of the course
# (`ps2entry.distance_factor`). These factors add time for the bends, and they come from races. The leader of 16 game
# drivers goes 1.22 units of road each frame on Sand Park and 1.20 on Highland. On the arcade courses it goes 1.32 to 1.35.
# With these factors the clock of a 5-lap race gives that leader the same margin as the host course. The host of Sand
# Park is Bay Bridge (9% of the race at level 0). The host of Highland is Acropolis (4%). Before, the clock stopped
# 12% before the finish on Sand Park and 1% on Highland. A model of the time by the bends of the line did not fit
# the two courses. For each of them it gave a lap 5% shorter than the race.
SAND_PARK = DeluxePlan(0, "SAND PARK", 1, 4, 0, 0, reverse_pairs=BANK_ONE_PAIRS, reverse_grid=BANK_ONE_GRID, source="SAND PARK",
                       tiers=DELUXE_TIERS, frame_records=6500, poly_budget=930000, time_factor=1.34)
HIGHLAND = DeluxePlan(0, "HIGHLAND", 2, 6, 1, 1, source="HIGHLAND", tiers=DELUXE_TIERS, frame_records=6500, poly_budget=930000,
                      time_factor=1.08)
# A test pack for them: the PS2 pack with Sand Park in the place of Island and Highland in the place of Mountain, so each
# other part of the pack is as in a pack that works.
DELUXE_TEST = check(Pack("deluxe-test", (SAND_PARK, HIGHLAND, BELTWAY_TOP, Hidden(2), Hidden(2), Hidden(2), Hidden(2)),
                         menu=6, gantry="lettering", magic=PACK2_MAGIC, reserve_weather=True))
# The unified pack (docs/ROADMAP.md, M6b step 8 and M13): each course of the two discs in one set, and the two courses of the
# 32X ROM when the build has that ROM. The set has 15 entries in both cases, so the battery RAM has one layout and the best
# times stay when the player adds the ROM later: without the ROM the two last entries are hidden copies, and the wheel has 13.
# The Saturn courses are where pack 1 has them. The PS2 courses are as in the mixed pack. Highland is in the copy of bank 2
# with Mountain, and Sand Park in the last copy of bank 1.
UNIFIED_MAGIC = b"S-RAM CHECK OK 15\x00"
UNIFIED_COURSES = (*COURSES, replace(ISLAND_TOP, bank=4, tgp_slot=10), replace(MOUNTAIN_TOP, bank=5, tgp_slot=11),
                   replace(BELTWAY_TOP, bank=4, tgp_slot=12))
UNIFIED = check(Pack("unified", (*UNIFIED_COURSES, Hidden(9), Hidden(9)),
                     menu=13, magic=UNIFIED_MAGIC, reserve_weather=True, room=("polygons", "copro", "program", "data"),
                     blocks_base=0x300000, cars=True, link_vote=True, music_by_level=True, two_row_grid=True, bay_bridge_pit=True, more_cars=True))
UNIFIED_DELUXE = check(Pack("unified", (*UNIFIED_COURSES, replace(HIGHLAND, bank=5, tgp_slot=13), replace(SAND_PARK, bank=7, tgp_slot=14)),
                            menu=15, magic=UNIFIED_MAGIC, reserve_weather=True, room=("polygons", "copro", "program", "data"),
                            blocks_base=0x300000, cars=True, link_vote=True, music_by_level=True, two_row_grid=True, bay_bridge_pit=True, more_cars=True))
# vr-complete (GitHub issue 3, 2026-12-03): the arcade courses and the two courses of the 32X ROM, for a player who has the ROM
# and no disc. The two courses go in the copies of their hosts' banks and in the first new TGP slots, as the custom pack puts its
# tracks (Sand Park's host is Bay Bridge, Highland's is Acropolis). The cars come from the 32X ROM only (`cardir.install_cars`).
# (GitHub issue 8: a new tag with the new order of the 32X courses. The game clears battery RAM with another tag, so the best
# times of the old order go: Sand Park's times are not kept under Highland. His word of 2026-12-21: "Reset".)
ARCADE32X_MAGIC = b"S-RAM CHECK OK D2\x00"
# The order of the 32X game (GitHub issue 8): Highland is its fourth course and Sand Park its fifth (deluxe32x.COURSES).
ARCADE32X = check(Pack("arcade32x", (replace(HIGHLAND, bank=5, tgp_slot=3), replace(SAND_PARK, bank=4, tgp_slot=4),
                                     *[Hidden(1)] * (NEW_COURSES_32X - 2)),
                       menu=5, magic=ARCADE32X_MAGIC, reserve_weather=True, room=("polygons", "copro", "program", "data"),
                       blocks_base=0x300000, cars=True, link_vote=True, music_by_level=True, two_row_grid=True, bay_bridge_pit=True,
                       more_cars=True))
# vr-complete (his word of 2026-12-04: "Give the program's Saturn pack the extra ROM room; i've no intention of it being a
# valid MAME rom"): the seven Saturn courses as pack 1 has them, with the ROM room and the features of the unified pack. The
# set at the board's sizes was full to a few bytes (db5e659), so it had no room for 40 cars, the time trial or the course
# vote. The Saturn's cars come from the disc, and the 32X cars from the 32X ROM when the build has it. The battery RAM tag
# is pack 1's, so the best times of a Saturn pack stay. MAME does not run this set: it needs the extension files.
# `--pack saturn` (the default) still builds pack 1 at the board's sizes, for MAME and for the identity gate.
SATURN_ROOM = check(Pack("saturn-room", tuple(COURSES), reserve_weather=True, room=("polygons", "copro", "program", "data"),
                         blocks_base=0x300000, cars=True, link_vote=True, music_by_level=True, two_row_grid=True,
                         bay_bridge_pit=True, more_cars=True))
PACKS = {"saturn": SATURN, "ps2": PS2, "mixed": MIXED, "unified": UNIFIED, "deluxe-test": DELUXE_TEST, "arcade32x": ARCADE32X,
         "saturn-room": SATURN_ROOM}


# vr-complete (docs/ROADMAP.md, M11): the custom pack. It has the three arcade courses and the custom tracks of a folder,
# one track for each folder in it that has a track.obj, in the order of the folder names. It is a set of the program of
# this project, as the unified pack: its courses are in the copies of the data banks, and a linked race votes for them.
CUSTOM_MAGIC = b"S-RAM CHECK OK CU\x00"
CUSTOM_MOST = shape.MOST - shape.ORIGINALS            # 12: the TGP has slots for 12 new courses
# for each host (0 Bay Bridge, 1 Acropolis, 2 Big Forest) the bank copies of its tracks, in their order; a later track goes to the
# last one. (Bank 7 takes two tracks at most: the rain keeps data of the courses in its upper half, `weather.carrier.
# COURSE_DATA_MORE`, `more_room`.)
CUSTOM_BANKS = {0: (4, 7, 4, 7, 4), 1: (5,), 2: (6,)}


def custom_tracks(folder) -> list:
    """The track folders in `folder`, in the order of their names."""
    from pathlib import Path
    folder = Path(folder)
    if not folder.is_dir():
        raise PackError(f"custom: {folder} is not a folder")
    return sorted(d for d in folder.iterdir() if d.is_dir() and (d / "track.obj").is_file())


def custom_pack(folder) -> Pack:
    """The plan of the custom pack for the tracks in `folder`. PackError when the folder has no track or too many, or when
    the settings of a track cannot be read."""
    from vrtools import custom
    tracks = custom_tracks(folder)
    if not tracks:
        raise PackError(f"custom: {folder} has no track. A track is a folder with a track.obj in it (docs/CUSTOM-TRACKS.md)")
    if len(tracks) > CUSTOM_MOST:
        raise PackError(f"custom: {folder} has {len(tracks)} tracks, and a pack has room for {CUSTOM_MOST}")
    slots, used = [], {host: 0 for host in CUSTOM_BANKS}
    for k, path in enumerate(tracks):
        try:
            t = custom.read_settings(path)
        except (OSError, custom.CustomError) as e:
            raise PackError(f"custom: {e}") from None
        banks = CUSTOM_BANKS[t.host]
        bank = banks[min(used[t.host], len(banks) - 1)]
        used[t.host] += 1
        slots.append(CustomPlan(0, t.name, bank, 3 + k, t.host, t.level, laps=t.laps, source=str(path), tiers=DELUXE_TIERS, pit=t.pit is not None,
                                frame_records=6500, poly_budget=930000,
                                **({"reverse_pairs": BANK_ONE_PAIRS, "reverse_grid": BANK_ONE_GRID} if t.host == 0 else {})))
    # (a set has seven new entries or more. A hidden entry copies the last track: the program finds the end of the wheel
    # at the first name that comes two times, `course_pack_names` in src/games/vr/romset.cpp)
    slots += [Hidden(len(tracks) - 1)] * max(0, NEW_COURSES - len(slots))
    return check(Pack("custom", tuple(slots), menu=3 + len(tracks), magic=CUSTOM_MAGIC, reserve_weather=True,
                      room=("polygons", "copro", "program", "data"), blocks_base=0x300000, link_vote=True, music_by_level=True, two_row_grid=True, bay_bridge_pit=True, more_cars=True))


def _hidden(c, of: int):
    """A Converted for a hidden slot: slot `of`'s entry (its tables, tile table, race blob and spawn list) under `hidden`, without
    a reverse variant or far copies of its own."""
    from dataclasses import replace
    return replace(c, entry=replace(c.entry, hidden=True), reverse=None, far_cells=None, prop_frames=(),
                   report={**c.report, "hidden_copy_of": 3 + of})


def build_pack(rs, pack: Pack, ps2_disc=None, saturn_cue=None):
    """Every slot of `pack` into `rs` in order (vr-complete, M6b: a Saturn slot too, read from `saturn_cue`, as
    `tencourse.build_all` builds it), the k-th behind tile table k (`tencourse.build_all`'s steps; a PS2 slot through
    `ps2entry.convert_ps2_course`, read from the disc image `ps2_disc`); then the start gantry the converted courses name (pack 1:
    the frames copied whole; pack 2: the arcade's frames with a lettering object each). Returns (set, converted)."""
    import os
    from vrtools.arcade import tencourse as T
    from vrtools.arcade.gantry import install_start_gantry, install_start_lettering
    from vrtools.arcade.ps2entry import convert_ps2_course
    check(pack)
    out, converted = T.install_dirscreen_block(rs), []
    gantry_list = T.start_gantry_address()
    disc = None
    saturn_plans = [p for p in pack.slots if isinstance(p, CoursePlan)]
    if saturn_plans:
        if saturn_cue is None:
            raise PackError(f"{pack.name}: {saturn_plans[0].name} is a Saturn course and no Saturn disc was given (--saturn)")
        from vrtools.arcade.precompute import precompute               # the heavy steps of the Saturn courses, a process each
        precompute(out, saturn_cue, saturn_plans)
    ahead = {}
    if os.environ.get("VR_DELUXE_ROM"):
        from vrtools.arcade.precompute import precompute_deluxe        # the heavy steps of the 32X courses, a process each
        ahead = precompute_deluxe(out, os.environ["VR_DELUXE_ROM"], [p for p in pack.slots if isinstance(p, DeluxePlan)])
    for k, p in enumerate(pack.slots):
        if isinstance(p, Hidden):
            converted.append(_hidden(converted[p.of], p.of))
            continue
        if isinstance(p, CoursePlan):
            from vrtools.arcade.precompute import progress
            progress(f"writing course {saturn_plans.index(p) + 1} of {len(saturn_plans)}: {p.name}")
            out, c = T.convert_planned(out, saturn_cue, p, k, gantry_list)
            converted.append(c)
            continue
        if not isinstance(p, Ps2Plan):
            raise PackError(f"{pack.name}: slot {k} is not a course ({type(p).__name__})")
        if isinstance(p, DeluxePlan):                                   # vr-complete (M13): a course of the 32X ROM
            from vrtools import deluxe32x
            from vrtools.arcade.precompute import progress
            rom = os.environ.get("VR_DELUXE_ROM")
            if not rom:
                raise PackError(f"{pack.name}: {p.name} is a course of the 32X ROM and no ROM was given (--deluxe)")
            course, heavy = ahead.pop(p.name, (None, None))
            progress(f"{'writing' if course else 'converting'} the 32X course {p.name}")
            try:
                course = course or deluxe32x.course_source(deluxe32x.load(rom), p.source)
            except (OSError, deluxe32x.DeluxeError) as e:
                raise PackError(f"{pack.name}: {p.name} cannot be read from the 32X ROM: {e}") from None
            wide = sum(isinstance(q, DeluxePlan) for q in pack.slots[:k]) if pack.gantry == "frames" and len(out.program) > 0x100000 else None
            out, c = convert_ps2_course(out, course, p, k, gantry_list, wide_slot=wide, ahead=heavy)  # (GitHub issue 12: a START gate as wide as
            c.report["deluxe"] = course.deluxe_report                                        # the road, in a set with the program room)
            converted.append(c)
            continue
        if isinstance(p, CustomPlan):                                   # vr-complete (M11): a custom track of the player
            from vrtools import custom
            from vrtools.arcade.precompute import progress
            progress(f"converting the custom track {p.name}")
            try:
                course = custom.course_source(p.source)
            except (OSError, custom.CustomError) as e:
                raise PackError(f"{pack.name}: the custom track {p.name} cannot be read: {e}") from None
            out, c = convert_ps2_course(out, course, p, k, gantry_list, avoid=frozenset(e.entry.header_base for e in converted))
            c.report["custom"] = course.custom_report
            converted.append(c)
            continue
        from vrtools.ps2.course import load_from_disc
        from vrtools.ps2.disc import Ps2Disc
        if disc is None:
            if ps2_disc is None:
                raise PackError(f"{pack.name}: {p.name} is a PS2 course and no PS2 disc was given (--ps2)")
            disc = Ps2Disc(ps2_disc)
        from vrtools.arcade.precompute import progress                  # vr-complete (M4): how far the build is, for the program
        n_ps2 = sum(isinstance(q, Ps2Plan) for q in pack.slots)
        progress(f"converting course {sum(isinstance(q, Ps2Plan) for q in pack.slots[:k]) + 1} of {n_ps2}: {p.name}")
        out, c = convert_ps2_course(out, load_from_disc(disc, p.index), p, k, gantry_list)
        converted.append(c)
    if any(c.report.get("start_gantry_list") for c in converted):
        installed = (install_start_gantry if pack.gantry == "frames" else install_start_lettering)(out, gantry_list)
        for c in converted:
            c.report["start_gantry_objects"] = installed if c.report.get("start_gantry_list") else None
        from vrtools.arcade.gantry import install_solid_checkpoint, install_wide_start_gantry
        wide = sorted({c.report["wide_start"] for c in converted if c.report.get("wide_start")})
        for slot, post in wide:
            install_wide_start_gantry(out, installed, slot, post)
        if wide:
            install_solid_checkpoint(out)
    return out, converted


def pack_tunes(pack: Pack, tunes=None):
    """The weather's tunes for the pack: pack 1's own; another pack's without the lightning's per-entry aims (pack 1's are set
    for its own entries: Metropolis's at entry 6)."""
    from dataclasses import replace
    from vrtools.arcade.weather.tune import Tunes
    tunes = Tunes() if tunes is None else tunes
    if pack.name in ("saturn", "unified"):               # (the unified pack's entries 3 to 9 are pack 1's)
        return tunes
    return replace(tunes, lightning=replace(tunes.lightning, aim_by_entry=()))


# vr-complete (report 14 of docs/ROADMAP.md): the start point of each car of a new course's normal race, in pairs. On a
# converted course the lines of the game's car table are the one line moved to the side (car k's line: GAME_CAR_LINES), and
# car k started on road point k: one car each 10 units, in a snake across the road. Here two cars of lines on the two sides
# share a road point: (car 1, car 7) on -8 and +8 at point 2, (3, 5) on -3 and +3 at point 6, (13, 9) on -5 and +5 at
# point 10, and so on. No two cars of one line share a point, and the lines of the race do not change.
TWO_ROW_GRID = (0,                       # the player
                2, 4, 6, 8,              # cars 1-4 (lines 1, 1, 2, 2: the left side)
                6, 8, 2, 4,              # cars 5-8 (lines 3, 3, 4, 4: the right side)
                10, 12, 14, 16,          # cars 9-12 (lines 5, 5, 6, 6)
                10, 12, 14)              # cars 13-15 (line 7)


def two_row_grid(rs, converted) -> None:
    """The start points of TWO_ROW_GRID in the normal race table of each entry of `converted` that has its own race table
    with the game's car lines (another table stays as it is)."""
    import struct
    from vrtools.arcade.patch import V60_PROGRAM
    from vrtools.arcade.race import CAR_SIZE, CARS, race_blob_layout
    from vrtools.arcade.tencourse import GAME_CAR_LINES
    program = bytearray(rs.program)
    for c in converted:
        if not c.entry.race:
            continue
        at = race_blob_layout(c.entry.race)["cars"] - V60_PROGRAM
        lines = tuple(struct.unpack_from("<I", program, at + k * CAR_SIZE + 20)[0] for k in range(CARS))
        if lines != GAME_CAR_LINES:
            continue
        for k in range(CARS):
            struct.pack_into("<I", program, at + k * CAR_SIZE + 24, TWO_ROW_GRID[k])
    object.__setattr__(rs, "program", bytes(program))


def pack_set(rs, converted, pack: Pack, weather: bool = True, tunes=None, cars: bool = True, arcade_cars=None,
             fixed_car: int | None = None, link: bool = True):
    """`tencourse.ten_course_set` with the pack's wheel, battery RAM magic and the storm's blocks reserved as the pack says; then,
    for pack 2 with `cars` (--no-cars: False), the cars (`cars.install_cars`, the last writer): `arcade_cars` (the four converted
    cars, `cars.convert_cars`; the build converts them before it writes anything) with the index fixed to `fixed_car` (--car) at
    every select screen's start, or 0. Pack 1 never gets the cars: `cars` changes nothing there. PackError when pack 2 with the
    cars has no `arcade_cars`, or a car is fixed without the cars. Linked play (stage A0): the standard build alone (pack 2 with
    `link`, `weather` and `cars`, no car fixed) then gets the link layer (`link.install_link`, the last writer); `link` False
    (--no-link) and every other build have none.

    vr-complete: the unified packs get their cars from `cardir` (Pack.cars, M7), not from this step, which is for pack 2 only."""
    from vrtools.arcade import tencourse as T
    if fixed_car and (pack.name != PS2.name or not cars):
        raise PackError(f"{pack.name}: a fixed car (--car) needs pack 2 with the cars on")
    if pack.music_by_level:
        # vr-complete (report 13.1 of docs/ROADMAP.md): the jingle at the start of a race is the one of the arcade course of the
        # entry's level (BEGINNER Big Forest, MEDIUM Bay Bridge, EXPERT Acropolis), not of its host course
        music = {o.label: o.music for o in T.ORIGINALS}
        converted = [replace(c, entry=replace(c.entry, music=music[c.entry.label])) for c in converted]
    if pack.two_row_grid:
        two_row_grid(rs, converted)
    pits = {}
    if pack.bay_bridge_pit:
        # vr-complete (report 12 of docs/ROADMAP.md): a pit stop on Bay Bridge, which the arcade game does not have
        from vrtools.arcade import baypit
        rs, quad, box = baypit.install(rs)
        pits[baypit.BAY_BRIDGE] = (quad, box)
    wtunes = pack_tunes(pack, tunes)
    out = T.ten_course_set(rs, converted, weather=weather, weather_tunes=wtunes, menu=pack.menu,
                           magic=pack.magic, reserve_weather=pack.reserve_weather, original_pits=pits,
                           pit_sign=pack.bay_bridge_pit)   # (report 26: the pit's sign, with the pit)
    if pack.name != PS2.name or not cars:
        return out
    if arcade_cars is None:
        raise PackError(f"{pack.name}: the cars are on but no converted cars were given (cars.convert_cars)")
    from vrtools.arcade.cars import install_cars
    out = install_cars(out, arcade_cars, fixed_car=fixed_car, handling=wtunes.handling)      # stage 4: the driving's RAIN patches
    if not (link and weather and fixed_car is None):
        return out
    from vrtools.arcade.link import install_link
    return install_link(out, pack=pack.name)


PS2_EXECUTABLE = "SLPM_624.43"      # Sega Ages 2500 Vol. 8: Virtua Racing FlatOut (Japan): the one release this build reads


def check_ps2(path, pack: Pack = PS2, cars: bool = True) -> tuple[list[str], list[str]]:
    """(problems, notes) for the PS2 disc image `path` (.cue or .bin): the Japanese release (its SYSTEM.CNF names SLPM_624.43;
    another release, as Sega Classics Collection's Virtua Racing, is refused by name) holding every course the pack plans and, for
    pack 2 with `cars` (--no-cars: False), the four other cars (`ps2.car.read_car`, cars 1-4): a car archive missing or damaged is a
    problem, so the build stops before it writes a set, never a set with some of the cars (cars stage 1)."""
    from pathlib import Path
    from vrtools.ps2.disc import Ps2Disc, bin_of
    from vrtools.saturn.iso import IsoError
    problems, notes = [], []
    path = Path(path)
    if not path.is_file():
        return [f"PS2 disc {path} does not exist (the .cue of Sega Ages 2500 Vol. 8: Virtua Racing FlatOut, Japan)"], notes
    try:
        track = bin_of(path)
        if not track.is_file():
            return [f"{path} names {track.name}, which is not beside it"], notes
        disc = Ps2Disc(path)
        cnf = disc.read("SYSTEM.CNF").decode("ascii", "replace")
    except (IsoError, OSError, UnicodeError) as e:
        return [f"{path}: not a PS2 disc image this build can read ({e})"], notes
    boot = next((line.split("\\")[-1].split(";")[0].strip() for line in cnf.splitlines() if line.upper().startswith("BOOT2")), "")
    if boot != PS2_EXECUTABLE:
        return [f"{path}: the disc boots {boot or 'nothing'}, not {PS2_EXECUTABLE}: this build reads only Sega Ages 2500 Vol. 8: "
                "Virtua Racing FlatOut (Japan, SLPM-62443); other releases (Sega Classics Collection and the like) are refused"], notes
    notes.append(f"{track.name}: Sega Ages 2500 Vol. 8: Virtua Racing FlatOut (Japan), {PS2_EXECUTABLE}")
    from vrtools.ps2.course import load_from_disc
    for p in pack.slots:
        if isinstance(p, Ps2Plan) and not isinstance(p, PlainPlan):
            try:
                load_from_disc(disc, p.index)
                notes.append(f"{track.name}: course {p.index} ({p.name}) read")
            except Exception as e:                      # the reader's errors name the file
                problems.append(f"{track.name}: course {p.index} ({p.name}) cannot be read: {e}")
    if cars and pack.name == PS2.name:
        from vrtools.arcade.cars import NO_CARS
        from vrtools.ps2 import Ps2ReadError
        from vrtools.ps2.car import CARS, NAMES, files_of, read_car
        unread = False
        for index in range(1, CARS):                    # car 0 is the arcade's own F-1
            try:
                read_car(disc, index)
                notes.append(f"{track.name}: car {index} ({NAMES[index]}) read")
            except Ps2ReadError as e:                   # CarReadError names the archive or the member
                problems.append(f"{track.name}: car {index} ({NAMES[index]}) cannot be read: {e}")
                unread = True
            except Exception as e:                      # anything else damaged content raises (the review's M2): no traceback
                problems.append(f"{track.name}: car {index} ({NAMES[index]}) cannot be read: {type(e).__name__}: {e} (its files: "
                                f"{', '.join(files_of(index))})")
                unread = True
        if unread:
            notes.append(NO_CARS)
    return problems, notes
