"""vr-complete (docs/ROADMAP.md, report 26): a sign at the mouth of the pit of Bay Bridge (`baypit.py`), in the packs of this
project only. The project owner, 2026-12-01, after he found the pit by chance: "at least a sign or that the pit stop is there
so a player can use it". His choice, 2026-12-02: a 3D sign in the course.

The sign is a new object: two grey posts, a white board 8 units wide from 3 to 6 units above the road, and on its front a red
arrow that points to the pit and the red letters "PIT". The front faces a car that comes to the pit (the race goes to +z
there, and the pit is on the driver's left, at the lower x). Every quad is drawn from both sides: from behind, the board is
nearer than the letters and covers them.

The game draws it through the spawn list of Bay Bridge, as an entity of the lamp posts' handler (`LAMP`, 0xffaa67): that
handler draws the object list of its record at the entity's place and heading (the builder calls it `spawn.ARROW_BOARD`,
but on Bay Bridge and Big Forest it places the lamp posts). So the normal race of Bay Bridge gets a spawn list of its own: the
game's 107 entities, then the sign. The reverse race keeps its own list, with no sign (it has no pit stop).

Where it goes:
- the sign's object: first fit in free polygon ROM;
- its three colour words: the last three entries but some of the last erased run of the colour table (`colours.free_runs`,
  below `colours.TILE_RECORD_ROM`: the boot's colour upload reads only the first megabyte of the program ROM);
- its object list record and the new spawn list: `BLOCK`, at the top of the program ROM's second megabyte, which no other
  writer uses."""
from __future__ import annotations

import struct

from vrtools.arcade.colours import colour_table, free_runs
from vrtools.arcade.patch import Allocator, PatchError, poly_free_runs, write_colour_entries, write_polygons, write_program_blob
from vrtools.arcade.polyrom import Quad, encode_object
from vrtools.arcade.romset import V60_PROGRAM, RomSet
from vrtools.arcade.spawn import Entity, decode_spawn_list, encode_spawn_list

LAMP = 0xFFAA67                       # the handler of the lamp posts: draws its record's object list
BLOCK = (0x3FE000, 0x400000)          # the object list record, then the spawn list (program ROM, second megabyte)
COLOUR_MARGIN = 8                     # erased entries left after the sign's colour words, at the end of their run
WHITE, RED, GREY = 0x1F, 0x02, 0x6E   # palette words: the start gantry's banner and letters, the lamp posts' grey
PLACE = (-190.0, 30.0, -145.0, 0)     # x, y, z, heading: before the pit, the race road (x -185 to -155) and the closed side arm of
                                      # the fork (x -211 to -191, the pit's side) run side by side with a raised median between them
                                      # (x -189 to -185); they join at z -113.6, where the pit pair starts. The sign stands on the
                                      # median's left side, 31 units before the junction, facing a car that comes up the race road
                                      # (heading 0 is +z; the front faces -z). Its right post is at x -186.3, the median's middle.
BOARD = (-4.0, 4.0, 3.0, 6.0)         # x from, x to, y from, y to (model space)
PIXEL = 0.3                           # the side of a letter's pixel
LETTERS = {
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
}
TEXT_X = -1.0                         # the left edge of "PIT"
FRONT = -0.15                         # the arrow and the letters stand this far in front of the board (z)
NORMAL = (0.0, 0.0, 1.0)              # away from the side that is seen, the originals' convention


def _rect(x0: float, x1: float, y0: float, y1: float, z: float, tex: int) -> Quad:
    p = ((x0, y0, z), (x0, y1, z), (x1, y1, z), (x1, y0, z))
    return Quad(p, NORMAL, 0, tex)


def sign_quads(tex: int) -> list[Quad]:
    """The sign's quads, in the order of their colour entries: the board (tex), the arrow and the letters (tex + 1), the posts
    (tex + 2)."""
    x0, x1, y0, y1 = BOARD
    out = [_rect(x0, x1, y0, y1, 0.0, tex)]
    red = tex + 1
    # the arrow: a head (its tip at the left) and a shaft
    tip, base, mid = x0 + 0.3, x0 + 1.5, (y0 + y1) / 2
    out.append(Quad(((tip, mid, FRONT), (base, y1 - 0.4, FRONT), (base, y0 + 0.4, FRONT), (tip, mid - 0.001, FRONT)), NORMAL, 0, red))
    out.append(_rect(base, base + 1.0, mid - 0.35, mid + 0.35, FRONT, red))
    # "PIT": each row of a letter as runs of pixels, from the top row down
    top = mid + 3.5 * PIXEL
    x = TEXT_X
    for ch in "PIT":
        rows = LETTERS[ch]
        for r, row in enumerate(rows):
            c = 0
            while c < len(row):
                if row[c] != "#":
                    c += 1
                    continue
                end = c
                while end < len(row) and row[end] == "#":
                    end += 1
                out.append(_rect(x + c * PIXEL, x + end * PIXEL, top - (r + 1) * PIXEL, top - r * PIXEL, FRONT, red))
                c = end
        x += (len(rows[0]) + 1) * PIXEL
    # the posts: two crossed quads each, at the ends of the board
    grey = tex + 2
    for px in (x0 + 0.3, x1 - 0.3):
        out.append(Quad(((px - 0.15, 0.0, 0.0), (px - 0.15, y0, 0.0), (px + 0.15, y0, 0.0), (px + 0.15, 0.0, 0.0)), NORMAL, 0, grey))
        out.append(Quad(((px, 0.0, -0.15), (px, y0, -0.15), (px, y0, 0.15), (px, 0.0, 0.15)), (1.0, 0.0, 0.0), 0, grey))
    return out


def install(rs: RomSet, spawn_table: int) -> int:
    """Bay Bridge's sign and its spawn list in `rs` (in place). `spawn_table`: the game's spawn list of Bay Bridge. Returns the
    address of the new spawn list. PatchError when a target is not erased or does not fit."""
    lo, hi = BLOCK
    if len(rs.program) < hi - V60_PROGRAM:
        raise PatchError("the pit sign needs the program ROM's second megabyte (RomSet.with_room(program=True))")
    runs = free_runs(colour_table(rs), min_entries=16)
    if not runs:
        raise PatchError("no erased run of 16 colour entries for the pit sign")
    start, count = runs[-1]
    tex = start + count - COLOUR_MARGIN - 3
    blob, layout = encode_object(sign_quads(tex), tex, no_cull=True)
    word = write_polygons(rs, blob, Allocator(poly_free_runs(rs)).alloc(len(blob), align=4, unit="bytes"))
    write_colour_entries(rs, {tex: WHITE, tex + 1: RED, tex + 2: GREY})
    record = lo
    write_program_blob(rs, record, struct.pack("<4I", word, tex, layout.record_count, 0))
    x, y, z, heading = PLACE
    entities = decode_spawn_list(rs, spawn_table) + [Entity(x, y, z, heading, 0, LAMP, record)]
    table = lo + 16
    spawn = encode_spawn_list(entities, table)
    if table + len(spawn) > hi:
        raise PatchError(f"the spawn list of Bay Bridge with its pit sign ({len(spawn)} bytes) does not fit {lo:#x}..{hi:#x}")
    write_program_blob(rs, table, spawn)
    return table


def check(rs: RomSet, spawn_table: int) -> list[str]:
    """What is wrong with the sign in `rs`, when `spawn_table` is the spawn list that the directory gives Bay Bridge."""
    ents = decode_spawn_list(rs, spawn_table)
    signs = [e for e in ents if e.handler == LAMP and e.objlist == BLOCK[0]]
    if len(signs) != 1:
        return [f"{len(signs)} pit signs in the spawn list at {spawn_table:#x}"]
    word, tex, size, end = struct.unpack("<4I", rs.read_v60(BLOCK[0], 16))
    problems = []
    if end or not size:
        problems.append(f"the sign's object list record is not (poly, tex, size, 0): {word:#x} {tex:#x} {size} {end:#x}")
    if (signs[0].x, signs[0].z) != (PLACE[0], PLACE[2]):
        problems.append(f"the sign stands at ({signs[0].x}, {signs[0].z}), not at the pit")
    return problems
