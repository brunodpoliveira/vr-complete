"""vr-complete (docs/ROADMAP.md, report 12): a pit stop on the arcade course Bay Bridge, in the packs of this project only
(`pack.Pack.bay_bridge_pit`). The Saturn and PS2 packs stay as Extended v0.5 builds them.

The arcade game has the pit stop on Big Forest and Acropolis only. Its pit check (0xfe8e88, routed through the directory's
`pit`) starts the pit sequence when the player's lap-position quad (+0x150: the last tarmac quad that the car touched) is the
entry's pit quad q or q + 1, and the car heads along the road. The sequence then drives the car to the entry's box (`pitbox`,
`pitaim`, `pitpark`), the crew works, and the car is free again. `pitstops` gives two stops when the entry has a pit quad.
So a course needs three things for a stop: two tarmac quads q, q + 1 that a car touches only when it goes to the pit, a box
beside the road, and these two values in its directory entry. The crew comes from the game's code at the box, not from the
spawn list of the course.

Bay Bridge has no pit lane, and its start straight is 22 units wide with a wall on each side. Before the line, from z = -113
to the line, the road is wide: the side arm of the fork (quads 542 to 624, a closed road that the race does not use) joins the
road there, and the wide quads 660 to 673 cover both. The racing line keeps to the right of that area (x -178 to -186 from
z = -113 to z = -82), so its left part is the pit area:

- The pit pair: the left part of the quads 660 to 663 (x below SPLIT_X, z -113.55 to -81.55) is two new quads. They take the
  numbers of the two quads at the closed end of the side arm (PAIR: 542 and 543, z -777.55 to -761.55), and the next quad of
  the arm (ARM_END: 544) becomes longer to cover the end of the arm in their place. So the count of quads, the surface table
  and the segment array keep their sizes. Each quad of the pair keeps its surface byte (tarmac). Its segment gets the road
  point of the quads beside it and the flag of the arcade's pit lane quads (66).
- The quads 660 to 663 lose that left part.
- The box: BOX, on the left part of the wide area 60 units before the line, facing +z, as the arcade's boxes do. The game's
  crew stands round a car that faces +z. The other drivers' lines pass 12 units or more to its right.

The lists of the collision cells change only for the seven quads that change. The new lists and quads go to free TGP ROM
(`patch.patch_collision`) and the collision map of Bay Bridge's bank names them. The reverse race of Bay Bridge uses the same
collision map and TGP slot, and its segment array is read from the normal one after this change, so it agrees. The reverse
race has no pit stop."""
from __future__ import annotations

from dataclasses import replace

from vrtools.arcade.course import _win, collision_map, course_table, encode_segment, segments
from vrtools.arcade.patch import PatchError, patch_collision, write_data
from vrtools.arcade.romset import RomSet
from vrtools.arcade.tgp import Collision, Quad16, decode_collision

BAY_BRIDGE = 1                    # Bay Bridge in the course tables (Big Forest 0, Bay Bridge 1, Acropolis 2) and in the menu
SLOT = 0                          # its data index and TGP slot
PAIR = (542, 543)                 # the pit quad q and q + 1
ARM_END = 544
MERGE = ((660, 661), (662, 663))  # the wide quads under each quad of the pair
SPLIT_X = -198.0                  # the pair lies left of this x; the racing line runs at -178 to -186 beside it
BOX = (-206.5, 29.9, -60.0, 0)    # x, y, z, heading (1/65536 turn; 0 is +z)
FLAG_PIT_LANE = 66
# what the quads must be in the ROM: the stock Bay Bridge (x left, x right, z back, z front, rounded to 0.1)
STOCK = {542: (-210.9, -190.9, -777.5, -769.5), 543: (-210.9, -190.9, -769.5, -761.5), 544: (-210.9, -190.9, -761.5, -753.5),
         660: (-210.9, -163.6, -113.6, -105.6), 661: (-210.9, -163.6, -105.6, -97.6), 662: (-210.9, -163.9, -97.6, -89.6),
         663: (-210.9, -164.6, -89.6, -81.6)}


def _extent(q: Quad16) -> tuple[float, float, float, float]:
    xs, zs = [c[0] for c in q.corners], [c[2] for c in q.corners]
    return tuple(round(v, 1) for v in (min(xs), max(xs), min(zs), max(zs)))


def _quad(corners, attr: int) -> Quad16:
    corners = tuple(tuple(float(v) for v in c) for c in corners)
    return Quad16(corners, tuple(sum(c[i] for c in corners) / 4 for i in range(3)), attr)


def _cells(q: Quad16) -> set[int]:
    """The collision cells whose lists hold `q` by the builder's rule (`convert.collision.cell_lists`)."""
    from vrtools.convert.collision import cell_lists
    return set(cell_lists([q])[1])


def pit_quads(col: Collision) -> dict[int, Quad16]:
    """The seven quads that change, by number: the pair, the end of the arm and the four wide quads. PatchError when the
    collision is not the stock Bay Bridge's."""
    for i, want in STOCK.items():
        if i >= len(col.quads) or _extent(col.quads[i]) != want:
            raise PatchError(f"Bay Bridge's quad {i} is not where the pit stop expects it: {_extent(col.quads[i]) if i < len(col.quads) else None}")
    out = {}
    for k, (a, b) in enumerate(MERGE):
        back, front = col.quads[a], col.quads[b]
        # corners: front-left, front-right, back-right, back-left (the arcade's order for a quad that faces +z)
        fl, bl = front.corners[0], back.corners[3]
        out[PAIR[k]] = _quad([fl, (SPLIT_X, fl[1], fl[2]), (SPLIT_X, bl[1], bl[2]), bl], 0)
        for i in (a, b):
            c = col.quads[i].corners
            out[i] = _quad([(SPLIT_X, c[0][1], c[0][2]), c[1], c[2], (SPLIT_X, c[3][1], c[3][2])], col.quads[i].attr)
    arm, first = col.quads[ARM_END], col.quads[PAIR[0]]
    c = arm.corners
    out[ARM_END] = _quad([c[0], c[1], first.corners[2], first.corners[3]], arm.attr)
    return out


def with_pit(col: Collision, cells: list[int]) -> tuple[Collision, dict[int, int]]:
    """Bay Bridge's collision with the pit pair (`pit_quads`), and its new cell -> list offset map. `cells` is the stock
    collision map (128 x 128 list offsets). The lists keep their order; a changed quad leaves the lists of the cells it no longer
    touches and goes to the end of the lists of the cells it now touches."""
    changed = pit_quads(col)
    quads = list(col.quads)
    for i, q in changed.items():
        quads[i] = q
    of_cell = {cell: list(col.lists[off]) for cell, off in enumerate(cells) if off}
    for i, q in changed.items():
        now = _cells(q)
        for cell in list(of_cell):
            if i in of_cell[cell] and cell not in now:
                of_cell[cell].remove(i)
        for cell in sorted(now):
            lst = of_cell.setdefault(cell, [])
            if i not in lst:
                lst.append(i)
    order = sorted(of_cell, key=lambda cell: (cells[cell] == 0, cells[cell], cell))   # the stock order, new cells last
    lists, offsets, pos = {}, {}, next(iter(col.lists))
    for cell in order:
        lists[pos] = of_cell[cell]
        offsets[cell] = pos
        pos += 1 + len(of_cell[cell])
    return Collision(lists, quads), offsets


def install(rs: RomSet) -> tuple[RomSet, int, tuple[float, float, float, int]]:
    """`rs` with Bay Bridge's pit pair in its collision and segments. Returns (the set, the pit quad, the box) for its
    directory entry."""
    col = decode_collision(rs, BAY_BRIDGE)
    entry = course_table(rs)[BAY_BRIDGE]
    new, offsets = with_pit(col, collision_map(rs, entry))
    out = patch_collision(rs, BAY_BRIDGE, new, SLOT, force=True, cell_offsets=offsets)
    segs = segments(out, entry)
    base = _win(entry.base, entry.header.seg_array, "segment array")
    for k, (a, b) in enumerate(MERGE):
        s = replace(segs[PAIR[k]], road_point=segs[b].road_point, flag=FLAG_PIT_LANE)
        write_data(out, base + 8 * (PAIR[k] + 1), encode_segment(s))
    return out, PAIR[0], BOX


def check(rs: RomSet) -> list[str]:
    """What is wrong with Bay Bridge's pit pair in `rs`: the quads, their cells and segments (an empty list when all is right)."""
    problems = []
    col = decode_collision(rs, BAY_BRIDGE)
    entry = course_table(rs)[BAY_BRIDGE]
    cells = collision_map(rs, entry)
    listed = {}
    for cell, off in enumerate(cells):
        for i in col.lists.get(off, []) if off else []:
            listed.setdefault(i, set()).add(cell)
    for k, i in enumerate(PAIR):
        q = col.quads[i]
        xs, zs = sorted({round(c[0], 2) for c in q.corners}), sorted({round(c[2], 2) for c in q.corners})
        under = [round(c[2], 2) for a in MERGE[k] for c in col.quads[a].corners]
        if xs[-1] != SPLIT_X or zs != [min(under), max(under)]:
            problems.append(f"quad {i} is not the left part of quads {MERGE[k]}: x {xs}, z {zs}")
        if not _cells(q) <= listed.get(i, set()):
            problems.append(f"quad {i} is not in the list of each cell it touches")
        s = segments(rs, entry)[i]
        if s.flag != FLAG_PIT_LANE:
            problems.append(f"segment {i} has the flag {s.flag}, not {FLAG_PIT_LANE}")
    for a in (i for pair in MERGE for i in pair):
        if round(min(c[0] for c in col.quads[a].corners), 2) != SPLIT_X:
            problems.append(f"quad {a} still reaches left of {SPLIT_X}")
    return problems

