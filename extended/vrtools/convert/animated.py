"""vr-complete (docs/STUDY-PROPS.md, sections 7 and 8): the Saturn props that move by a change of mesh, played by the program.

The Saturn game moves a prop by drawing another mesh of the group 4 list on each step: the frames of a prop are the meshes
right after its placed mesh, with no placement of their own. Its code (VRCODELO, the switch at 0x0602839C on the course and the
mesh number) gives each prop its first and last frame. The builder bakes only the placed mesh, so these props stood still.

With the frame sets here, `geometry.convert_tiles` leaves the moving placements out of the scenery cells and writes each one as
one object for each frame, in world space (`AnimatedProp`). The program draws the current frame of each prop in a drawn cell
(`arcade.propframes` writes the table it reads; `src/games/vr/gameplay.cpp`, `prop_frame_objects`). The game code does not see
these objects: the race, the polygon budget and the linked play stay the same.

A placement of mesh m of a set starts on frame m - first (the Saturn's birds of one flock beat out of step this way).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from vrtools.saturn.course import SaturnCourse

PROP_GROUP = 4


@dataclass(frozen=True)
class FrameSet:
    first: int          # the first mesh of the set (group 4)
    last: int           # the last mesh (inclusive)
    ticks: int = 4      # video frames for each frame of the set (the Saturn's own rate is not read: about 14 steps a second)


# By the course name of `tencourse.COURSES`. From the Saturn code's switch (docs/STUDY-PROPS.md, section 7.1). The Saturn's
# course numbers 8 and 9 are the two Surfers files, which one is which is not known: both files have the same meshes, and both
# get the waterfall here. The switch also names Surfers' meshes 0-3 (the brown animals) and 5-7 (the palm leaves), but their
# frames move their points by 0.05 units at most: no one sees it, and the palm is the one that Surfers Road copies
# (`tencourse.SURFERS_ROAD_PALM`, cut from the cells' faces). They stay baked.
FRAME_SETS: dict[str, tuple[FrameSet, ...]] = {
    "PACIFIC COAST": (FrameSet(0, 3),),                              # 14 birds: wings down, level, up, the body alone
    "AMAZON FALLS": (FrameSet(18, 21), FrameSet(22, 25)),           # two waterfalls
    "SURFERS OVAL": (FrameSet(19, 22),),                            # a waterfall
    "SURFERS ROAD": (FrameSet(19, 22),),
}


@dataclass(frozen=True)
class AnimatedProp:
    placement: int      # its index in the group 4 placements
    start: int          # the frame it shows first (its mesh - the set's first)
    ticks: int
    frames: tuple       # one list of WorldQuads for each frame, in world space


def frame_set_of(mesh: int, sets: tuple[FrameSet, ...]) -> FrameSet | None:
    return next((s for s in sets if s.first <= mesh <= s.last), None)


def split_animated(sat: SaturnCourse, sets: tuple[FrameSet, ...]) -> tuple[SaturnCourse, list[AnimatedProp]]:
    """`sat` without the placements of a frame set (for the scenery cells only: the collision reads the course itself), and
    those placements as AnimatedProps with the faces of each frame. A set whose meshes are not all in the course is left
    as it is (baked as before)."""
    from vrtools.convert.geometry import face_quads
    meshes = sat.meshes.get(PROP_GROUP, [])
    usable = tuple(s for s in sets if 0 <= s.first <= s.last < len(meshes))
    if not usable:
        return sat, []
    kept, props = [], []
    for n, p in enumerate(sat.placements.get(PROP_GROUP, [])):
        s = frame_set_of(p.mesh, usable)
        if s is None:
            kept.append(p)
            continue
        frames = tuple(face_quads(meshes[m], p) for m in range(s.first, s.last + 1))
        props.append(AnimatedProp(n, p.mesh - s.first, s.ticks, frames))
    return dataclasses.replace(sat, placements={**sat.placements, PROP_GROUP: kept}), props


def split_gates(sat: SaturnCourse, wave) -> tuple[SaturnCourse, list, list[AnimatedProp]]:
    """`sat` without its START and C.P. gates (for the scenery cells only, as `split_animated`), the faces of those gates that
    stay (the posts: they go to the cells), and the banners as AnimatedProps on the arcade's `wave` (`flap.BannerWave`,
    docs/STUDY-PROPS.md, section 11). Each banner has its lettering on both sides, as `gates.lettered_quads` gives it."""
    from vrtools.convert.flap import TICKS
    from vrtools.convert.gates import GATE_VERTICES, lettered_quads
    meshes, places = sat.meshes.get(PROP_GROUP, []), sat.placements.get(PROP_GROUP, [])
    kept, still, props = [], [], []
    for n, p in enumerate(places):
        if not (0 <= p.mesh < len(meshes) and len(meshes[p.mesh].vertices) in GATE_VERTICES):
            kept.append(p)
            continue
        stay, frames = wave.frames(lettered_quads(dataclasses.replace(sat, placements={PROP_GROUP: [p]})))
        still += stay
        props.append(AnimatedProp(n, 0, TICKS, frames))
    return dataclasses.replace(sat, placements={**sat.placements, PROP_GROUP: kept}), still, props


def prop_cell(prop: AnimatedProp, grid) -> int | None:
    """The tile cell of the prop's first frame (the centre of its points)."""
    pts = [q for f in prop.frames[0] for q in f.p]
    if not pts:
        return None
    return grid.cell_of(sum(p[0] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts))


def encode_animated(props: list[AnimatedProp], grid, pal, tex: int, tex_end: int):
    """Each prop's frames as polygon-ROM objects (`polyrom.encode_object`, two-sided as the cells), coloured from `pal` with
    colour-table entries from `tex` (below `tex_end`). Frames with the same colours share their entries. Returns
    ([(cell, start, ticks, [(blob, layout, tex_start), ...]), ...], {tex: word}, the next free tex). A prop outside the
    tile grid is left out (none is, on the Saturn courses)."""
    from vrtools.arcade.polyrom import encode_object
    from vrtools.convert.geometry import ConvertError, assign_colours
    out, words, shared = [], {}, {}
    for prop in props:
        cell = prop_cell(prop, grid)
        if cell is None:
            continue
        objects = []
        for quads in prop.frames:
            _, trial = assign_colours(quads, pal, tex_start=0)
            key = tuple(trial.values())
            start = shared.get(key)
            if start is None:
                start = shared[key] = tex
                tex += len(trial)
                if tex > tex_end:
                    raise ConvertError("colour table free run exhausted by the moving props")
            coloured, w = assign_colours(quads, pal, tex_start=start)
            words.update(w)
            blob, layout = encode_object(coloured, tex_start=start, no_cull=True)
            objects.append((blob, layout, start))
        out.append((cell, prop.start, prop.ticks, objects))
    return out, words, tex
