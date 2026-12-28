"""vr-complete (docs/STUDY-PROPS.md, section 8): the frames of the Saturn props that move, and the table the program reads.

`write_frame_objects` writes each frame object of a converted course (`animated.encode_animated`) to the polygon ROM.
`install_prop_frames` writes the table of all the courses to the program ROM at PROP_FRAMES, after the courses.

The table (little-endian, as the V60 reads it):

    "VRPF", u32 course count
    for each course: u32 tile table (the address the game keeps at 0x501948), u32 prop count
        for each prop: u8 cell, u8 first frame shown, u8 video frames for each frame, u8 frame count
            for each frame: u32 polygon word, u32 colour-table address

The program (`src/games/vr/gameplay.cpp`, `prop_frame_objects`) reads it once and, when the game draws its scenery cells,
adds the current frame of each prop in a drawn cell. The game code does not read it.
"""
from __future__ import annotations

import dataclasses
import struct

from vrtools.arcade.patch import Allocator, PatchError, poly_free_runs, write_polygons, write_program_blob
from vrtools.arcade.romset import RomSet

PROP_FRAMES = 0x32B000          # program ROM, after the more cars' routines (morecars.COUNT_CODE + 0x400), erased in the packs
PROP_FRAMES_BYTES = 0x4800      # with program room; then the wide start gantries (gantry.WIDE_BLOCK), and 0x330000 starts the reverse
                                # annex's second room (tencourse.ANNEX_MORE). The program has the same number (src/games/vr/gameplay.cpp)
MAGIC = b"VRPF"


def write_frame_objects(rs: RomSet, animated) -> tuple[RomSet, tuple]:
    """`animated` ([(cell, start, ticks, [(blob, layout, tex), ...]), ...]) in the polygon ROM's free runs. Returns the set and
    the props as the table holds them: ((cell, start, ticks, ((polygon word, tex), ...)), ...)."""
    out = dataclasses.replace(rs)
    alloc = Allocator(poly_free_runs(out))
    props = []
    for cell, start, ticks, objects in animated:
        frames = []
        for blob, layout, tex in objects:
            if tex != layout.tex_first:
                raise PatchError(f"cell {cell}: frame tex_start {tex:#x} != object tex_first {layout.tex_first:#x}")
            frames.append((write_polygons(out, blob, alloc.alloc(len(blob), align=4, unit="bytes")), tex))
        props.append((cell, start, ticks, tuple(frames)))
    return out, tuple(props)


def encode_table(courses) -> bytes:
    """courses: [(tile table, props as `write_frame_objects` gives them), ...] -> the table's bytes."""
    data = bytearray(MAGIC + struct.pack("<I", len(courses)))
    for tile_table, props in courses:
        data += struct.pack("<II", tile_table, len(props))
        for cell, start, ticks, frames in props:
            if not (0 <= cell < 256 and 0 <= start < len(frames) <= 255 and 1 <= ticks <= 255):
                raise PatchError(f"prop frames: bad prop (cell {cell}, start {start}, ticks {ticks}, {len(frames)} frames)")
            data += struct.pack("<4B", cell, start, ticks, len(frames))
            for polygon, tex in frames:
                data += struct.pack("<II", polygon, tex)
    return bytes(data)


def install_prop_frames(rs: RomSet, courses) -> RomSet:
    """The table of `courses` at PROP_FRAMES (the block must be erased). No course with props: the set as it is."""
    courses = [(t, p) for t, p in courses if p]
    if not courses:
        return rs
    data = encode_table(courses)
    if len(data) > PROP_FRAMES_BYTES:
        raise PatchError(f"the prop frames' table needs {len(data)} bytes, the block has {PROP_FRAMES_BYTES}")
    out = dataclasses.replace(rs)
    write_program_blob(out, PROP_FRAMES, data)
    return out


def decode_table(rs: RomSet) -> list:
    """The table as `install_prop_frames` wrote it ([] when the block holds none): for the tests and the reports."""
    head = rs.read_v60(PROP_FRAMES, 8)
    if head[:4] != MAGIC:
        return []
    count = struct.unpack_from("<I", head, 4)[0]
    data = rs.read_v60(PROP_FRAMES, PROP_FRAMES_BYTES)
    at, courses = 8, []
    for _ in range(count):
        table, n = struct.unpack_from("<II", data, at)
        at += 8
        props = []
        for _ in range(n):
            cell, start, ticks, frames = struct.unpack_from("<4B", data, at)
            at += 4
            props.append((cell, start, ticks, tuple(struct.unpack_from("<II", data, at + 8 * k) for k in range(frames))))
            at += 8 * frames
        courses.append((table, tuple(props)))
    return courses
