"""vr-complete (docs/ROADMAP.md, M11): a custom track of the player, from a folder with three files.

    track.obj   the model (Wavefront OBJ, with its track.mtl): what the player sees, and the ground for the cars
    line.txt    the line of the course: a row "x z" (or "x y z") for each point, in the race direction, closed,
                the first point on the start and finish line. Not needed when the model has an object "line".
    track.ini   the settings, a row "key = value" each: the name of the course and more (SETTINGS)
    fork.txt    a fork (report 24 of docs/ROADMAP.md): the line of a second route, from where it leaves the road to where it
                joins the road again. Not needed: a track has no fork, or up to FORKS_MOST (fork.txt, fork2.txt, ..., or
                objects of edges in the model with a name that starts with "fork"). Only the player can take a fork.

The model: y is up, and a unit is a metre. The name of a material says what a face is for the cars:
    road, tarmac, asphalt, kerb, curb        the road
    grass, sand, verge, dirt, gravel         ground beside the road, which slows the car
    each other name                          a part of the picture only: a car does not stand on it
The colour of a face is the diffuse colour of its material (Kd). The model has no textures. A wall goes at each edge of
the ground by itself, so a car cannot leave it.

docs/CUSTOM-TRACKS.md is the guide for the player. The course goes through the PS2 course path of the builder
(`coursekit.make_course`), as a course of the 32X ROM does."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vrtools import coursekit

ROAD_MATERIALS = ("road", "tarmac", "asphalt", "kerb", "curb")
SLOW_MATERIALS = ("grass", "sand", "verge", "dirt", "gravel")
LINE_OBJECT = "line"
HOSTS = {"bay bridge": 0, "acropolis": 1, "big forest": 2}        # the arcade course that gives its sky, sounds and times
LEVELS = {"beginner": 0, "medium": 1, "expert": 2}
NAME_LETTERS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")
NAME_MOST = 13
SIZE_MOST = 1900.0                  # the map of the arcade game is 2048 units wide
GATE_FROM_START = 560.0              # the least distance of a checkpoint from the start line, along the lap, each way
LAP_LEAST = 2100.0                   # a shorter lap: the other drivers lose their line after their first lap (measured: a lap
                                     # of 1,810 fails and a lap of 2,020 works. The cause in the arcade program is not known)
LAP_FOR_TWO = 3000.0                 # a lap of this length or more has two checkpoints when track.ini gives none
TRIANGLES_MOST = 14000              # (a course of the 32X ROM has 9,400. More than this is not tested)
SETTINGS = {
    "name": "the name on the wheel and in the race: capital letters, digits and spaces, 13 at most",
    "host": "bay bridge, acropolis or big forest: the arcade course that gives its sounds and its race times (bay bridge)",
    "level": "beginner, medium or expert: the word of the course in the rankings (medium)",
    "laps": "the laps of a race (5)",
    "scale": "the units of the model for one metre (1)",
    "checkpoints": "the places of the checkpoints as parts of the lap (0.33, 0.66. For a lap below 3,000 metres: 0.5)",
    "round": "the length of line that makes one point of the rounded line, 0 for the line as it is (26)",
    "reverse line": "yes when the points of the line go against the race direction (no)",
    "sky": "the colour of the sky at the horizon and at the top, as six numbers r g b r g b (70 120 200 220 230 250)",
    "pit": "the pit lane: where its stretch starts and ends as parts of the lap, and its side, as 0.92 0.05 left (none)",
    "both sides": "yes when the faces of the model do not have their fronts toward the viewer: each face is then drawn from both sides (no)",
}
PIT_SIDES = {"left": -1, "right": 1}
PIT_SCAN = 60.0                      # the lane is looked for this far from the line, on its side
PIT_SCAN_STEP = 0.5
PIT_APART = 13.0                     # the near edge of the lane is this far from the line or more (the PS2 path's entry quad is
                                     # the first piece of the lane 12 units or more clear of the middle of the road)
PIT_LANE_WIDTH = 4.0                 # the lane is this wide or more
PIT_LEAST = 120.0                    # the part of the lane apart from the road is this long or more (a box 40 units or more
                                     # after the entry of the lane, and room after the box)
PIT_HEIGHT = 4.0                     # the lane's height is within this of the road's beside it
PIT_MOUTH = 45.0                     # the path of the lane goes on this far into the mouth and the exit, where the lane joins the road
FORK_OBJECT = "fork"                 # (report 24) a model object of edges with a name that starts with this is the line of a fork
FORKS_MOST = 4
FORK_END_NEAR = 8.0                  # each end of the line of a fork is this near the line of the course or nearer
FORK_LEAST = 60.0                    # the line of a fork is this long or longer
FORK_SMOOTH = 5                      # the points of the line of a fork (LINE_STEP apart) that one point is the mean of
FORK_EDGE = 0.5                      # a road face of a fork has its middle this far or more past the edge of the road of the course
FORK_EDGE_AT = 5                     # the edge of the road is measured this many line points before the split and after the join
FORK_REACH = 40.0                    # the road edge is looked for this far from the line, or less


class CustomError(ValueError):
    """A custom track cannot be read. The message names the file and says what to change."""


@dataclass(frozen=True)
class Track:
    folder: Path
    name: str
    host: int
    level: int
    laps: int
    scale: float
    checkpoints: tuple[float, ...]
    round_length: int
    reverse_line: bool
    sky: tuple
    pit: tuple | None = None          # (start, end, side): parts of the lap and -1 left, 1 right; None: no pit stop
    both_sides: bool = False          # report 26: each face drawn from both sides, as before (a model with faces wound by chance)


def read_settings(folder: Path) -> Track:
    """The settings of the track in `folder` (track.ini). CustomError for a key or a value that is not known."""
    folder = Path(folder)
    values = {"name": folder.name.upper().replace("_", " ").replace("-", " "), "host": "bay bridge", "level": "medium", "laps": "5",
              "scale": "1", "checkpoints": "", "round": str(coursekit.LINE_ROUND), "reverse line": "no",
              "sky": "70 120 200 220 230 250", "pit": "none", "both sides": "no"}
    ini = folder / "track.ini"
    if ini.is_file():
        for number, row in enumerate(ini.read_text(encoding="utf-8").splitlines(), 1):
            row = row.split("#", 1)[0].strip()
            if not row:
                continue
            key, mark, value = row.partition("=")
            key = key.strip().lower().replace("_", " ")
            if not mark or key not in SETTINGS:
                raise CustomError(f"{ini}, row {number}: '{row}' is not a setting. The settings are: {', '.join(SETTINGS)}")
            values[key] = value.strip()
    name = values["name"].upper()
    if not name.strip() or set(name) - NAME_LETTERS or len(name) > NAME_MOST or name != name.strip():
        raise CustomError(f"{ini}: the name '{name}' must have capital letters, digits and spaces only, {NAME_MOST} at most")
    try:
        host, level = HOSTS[values["host"].lower()], LEVELS[values["level"].lower()]
    except KeyError as e:
        raise CustomError(f"{ini}: {e.args[0]!r} is not known. host: {', '.join(HOSTS)}. level: {', '.join(LEVELS)}") from None
    try:
        laps, scale, round_length = int(values["laps"]), float(values["scale"]), int(values["round"])
        checkpoints = tuple(float(v) for v in values["checkpoints"].replace(",", " ").split())
        sky = tuple(int(v) for v in values["sky"].replace(",", " ").split())
    except ValueError as e:
        raise CustomError(f"{ini}: a number is not a number ({e})") from None
    if not 1 <= laps <= 20 or scale <= 0 or not 0 <= round_length <= 80:
        raise CustomError(f"{ini}: laps 1 to 20, a scale above 0 and a round length of 0 to 80")
    if len(checkpoints) > 4 or any(not 0.05 < c < 0.95 for c in checkpoints) or list(checkpoints) != sorted(checkpoints):
        raise CustomError(f"{ini}: 1 to 4 checkpoints, each between 0.05 and 0.95, in the order of the lap")
    if len(sky) != 6 or any(not 0 <= v <= 255 for v in sky):
        raise CustomError(f"{ini}: the sky is six numbers from 0 to 255")
    pit = None
    if values["pit"].strip().lower() not in ("", "none", "no"):
        words = values["pit"].replace(",", " ").split()
        try:
            start, end = float(words[0]), float(words[1])
        except (ValueError, IndexError):
            start = end = -1.0
        if len(words) != 3 or words[2].lower() not in PIT_SIDES or not (0 <= start < 1 and 0 <= end < 1) or start == end:
            raise CustomError(f"{ini}: the pit is two parts of the lap from 0 to 1 and a side, as 'pit = 0.92 0.05 left'")
        pit = (start, end, PIT_SIDES[words[2].lower()])
    return Track(folder, name, host, level, laps, scale, checkpoints, round_length,
                 values["reverse line"].lower() in ("yes", "true", "1"), (sky[:3], sky[3:]), pit,
                 values["both sides"].lower() in ("yes", "true", "1"))


def _materials(path: Path) -> dict[str, tuple[int, int, int]]:
    """The diffuse colour of each material of an MTL file."""
    out, name = {}, None
    for row in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = row.split()
        if len(parts) >= 2 and parts[0] == "newmtl":
            name = " ".join(parts[1:])
            out[name] = (200, 200, 200)
        elif len(parts) >= 4 and parts[0] == "Kd" and name is not None:
            try:
                out[name] = tuple(max(0, min(255, int(round(float(v) * 255)))) for v in parts[1:4])
            except ValueError:
                raise CustomError(f"{path}: the colour of the material '{name}' is not three numbers") from None
    return out


def _kind(material: str) -> int:
    """2 for a road material, 1 for a slow ground, 0 for a part of the picture only."""
    low = material.lower()
    return 2 if low.startswith(ROAD_MATERIALS) else 1 if low.startswith(SLOW_MATERIALS) else 0


def read_model(track: Track):
    """The model of `track`: (triangles (N, 3, 3), the colour entry of each one, the colours, the kind of each one
    (`_kind`), the points of the object "line" in order, or None, the points of each object "fork..." in order). In the frame of `coursekit`: x to the right, y up, z
    ahead. An OBJ file has its z toward the viewer, so z changes its sign here, and each face keeps its front side."""
    path = track.folder / "track.obj"
    if not path.is_file():
        raise CustomError(f"{path}: the model of the track is not there")
    points, tris, colour_of, kinds, colours, entry = [], [], [], [], [], {}
    library: dict[str, tuple[int, int, int]] = {}
    material, in_line, segments = "", False, []
    obj, forks = "", {}                                  # (report 24) the edges of each fork object
    for number, row in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        parts = row.split()
        if not parts or parts[0].startswith("#"):
            continue
        try:
            if parts[0] == "v":
                x, y, z = (float(v) / track.scale for v in parts[1:4])
                points.append((x, y, -z))
            elif parts[0] == "mtllib":
                mtl = track.folder / " ".join(parts[1:])
                if not mtl.is_file():
                    raise CustomError(f"{path}, row {number}: the material file {mtl.name} is not in the folder")
                library.update(_materials(mtl))
            elif parts[0] == "usemtl":
                material = " ".join(parts[1:])
            elif parts[0] in ("o", "g"):
                obj = " ".join(parts[1:])
                in_line = obj.lower().startswith(LINE_OBJECT)
            elif parts[0] == "l":
                ids = [int(v.split("/")[0]) for v in parts[1:]]
                ids = [i - 1 if i > 0 else len(points) + i for i in ids]
                if obj.lower().startswith(FORK_OBJECT):
                    forks.setdefault(obj, []).extend(zip(ids, ids[1:]))
                else:
                    segments += list(zip(ids, ids[1:]))
            elif parts[0] == "f" and not in_line:
                ids = [int(v.split("/")[0]) for v in parts[1:]]
                ids = [i - 1 if i > 0 else len(points) + i for i in ids][::-1]       # (z changed its sign: the other order)
                if material not in entry:
                    entry[material] = len(colours)
                    colours.append(library.get(material, (200, 200, 200)))
                for k in range(1, len(ids) - 1):
                    tris.append((points[ids[0]], points[ids[k]], points[ids[k + 1]]))
                    colour_of.append(entry[material])
                    kinds.append(_kind(material))
        except (ValueError, IndexError):
            raise CustomError(f"{path}, row {number}: '{row.strip()}' cannot be read") from None
    line = None
    if segments:
        line = [points[i][::2] for i in _chain(segments, path)]
    fork_lines = [[points[i][::2] for i in _open_chain(forks[name], path, name)] for name in sorted(forks)]
    return (np.array(tris, dtype=float).reshape(-1, 3, 3), np.array(colour_of, dtype=int), colours, np.array(kinds, dtype=int), line,
            fork_lines)


def _chain(segments: list[tuple[int, int]], path: Path) -> list[int]:
    """The points of a closed line from its segments (pairs of point numbers), from the first point of the first segment
    toward its second point."""
    after: dict[int, list[int]] = {}
    for a, b in segments:
        after.setdefault(a, []).append(b)
        after.setdefault(b, []).append(a)
    if any(len(v) != 2 for v in after.values()):
        raise CustomError(f"{path}: the object '{LINE_OBJECT}' must be one closed line: each of its points has two neighbours")
    out, before, at = [segments[0][0]], segments[0][0], segments[0][1]
    while at != out[0]:
        out.append(at)
        onward = [n for n in after[at] if n != before]
        before, at = at, onward[0] if onward else before
        if len(out) > len(after):
            raise CustomError(f"{path}: the object '{LINE_OBJECT}' is not one closed line")
    if len(out) != len(after):
        raise CustomError(f"{path}: the object '{LINE_OBJECT}' has more than one line")
    return out


def _open_chain(segments: list[tuple[int, int]], path: Path, name: str) -> list[int]:
    """The points of an open line (the object `name` of the model) from its segments, from one end to the other."""
    after: dict[int, list[int]] = {}
    for a, b in segments:
        after.setdefault(a, []).append(b)
        after.setdefault(b, []).append(a)
    ends = [k for k, v in after.items() if len(v) == 1]
    if len(ends) != 2 or any(len(v) > 2 for v in after.values()):
        raise CustomError(f"{path}: the object '{name}' must be one line with two ends: each of its points has two neighbours, "
                          "and each end has one")
    out, before = [ends[0]], None
    while len(out) <= len(after):
        onward = [k for k in after[out[-1]] if k != before]
        if not onward:
            break
        before = out[-1]
        out.append(onward[0])
    if len(out) != len(after):
        raise CustomError(f"{path}: the object '{name}' has more than one line")
    return out


def read_line(track: Track, name: str = "line.txt") -> list[tuple[float, float]] | None:
    """The points (x, z) of line.txt (or of the file `name`), in the frame of `coursekit`, or None when the file is not there."""
    path = track.folder / name
    if not path.is_file():
        return None
    out = []
    for number, row in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = row.split("#", 1)[0].replace(",", " ").split()
        if not row:
            continue
        try:
            values = [float(v) / track.scale for v in row]
        except ValueError:
            raise CustomError(f"{path}, row {number}: a point is two or three numbers") from None
        if len(values) not in (2, 3):
            raise CustomError(f"{path}, row {number}: a point is two numbers (x z) or three (x y z)")
        out.append((values[0], -values[-1]))
    return out


def course_source(folder):
    """The custom track in `folder` in the shape of a `ps2.course.Ps2Course`. CustomError when a file is not there or the
    track cannot be a course: the message says what to change."""
    track = read_settings(Path(folder))
    tris, colour_of, colours, kinds, model_line, model_forks = read_model(track)
    where = track.folder
    if not len(tris):
        raise CustomError(f"{where / 'track.obj'}: the model has no faces")
    if len(tris) > TRIANGLES_MOST:
        raise CustomError(f"{where / 'track.obj'}: the model has {len(tris)} triangles, and {TRIANGLES_MOST} is the most. Use fewer faces")
    if not (kinds == 2).any():
        raise CustomError(f"{where / 'track.obj'}: no face has a road material. Give the road a material with a name that starts "
                          f"with one of: {', '.join(ROAD_MATERIALS)}")
    if len(colours) > 256:
        raise CustomError(f"{where / 'track.obj'}: the model has {len(colours)} materials, and 256 is the most")
    size = np.ptp(tris[:, :, [0, 2]].reshape(-1, 2), axis=0)
    if size.max() > SIZE_MOST:
        raise CustomError(f"{where / 'track.obj'}: the model is {size[0]:.0f} by {size[1]:.0f} metres, and {SIZE_MOST:.0f} is the most. "
                          "Make it smaller, or set a scale in track.ini")
    points = read_line(track) or model_line
    if not points or len(points) < 8:
        raise CustomError(f"{where}: the track has no line. Add line.txt with 8 points or more, or an object '{LINE_OBJECT}' in the model")
    if track.reverse_line:
        points = points[:1] + points[:0:-1]
    line, _ = coursekit.round_line(np.array(points, dtype=float), track.round_length)
    ground = kinds > 0
    lap = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.vstack([line, line[:1]]), axis=0).T))])
    # The checkpoints. The builder does not keep a gate that is near the start line, in the race direction or against it
    # (`convert.race.gate_checkpoints`: 50 road points of 10 units): the start line is a checkpoint itself.
    shares = track.checkpoints or ((1 / 3, 2 / 3) if lap[-1] >= LAP_FOR_TWO else (0.5,))
    if lap[-1] < LAP_LEAST:
        raise CustomError(f"{where}: the lap is {lap[-1]:.0f} metres, and {LAP_LEAST:.0f} is the least. On a shorter lap the other "
                          "drivers of the arcade game do not keep their line. Make the course longer, or set a scale in track.ini")
    for share in shares:
        near = min(share, 1 - share) * lap[-1]
        if near < GATE_FROM_START:
            raise CustomError(f"{where}: the checkpoint at {share:.2f} of the lap is {near:.0f} metres from the start line, and "
                              f"{GATE_FROM_START:.0f} is the least. Set 'checkpoints' in track.ini (0.5 is the middle of the lap)")
    gates = [line[int(np.searchsorted(lap, share * lap[-1])) % len(line)] for share in shares]
    pit = pit_lane(track, tris[kinds == 2], tris[ground], line, lap) if track.pit else None
    forks = fork_lines(track, model_forks, tris[ground], line)
    fork_ground = fork_road(tris[ground], kinds[ground] == 2, line, forks)
    try:
        course = coursekit.make_course(track.name, tris, colour_of, colours, tris[ground], kinds[ground] == 2, line, gates, sky=track.sky,
                                       pit=pit, one_sided=not track.both_sides, forks=[f for f, _, _ in forks],
                                       fork_ground=fork_ground)
    except coursekit.CourseError as e:
        raise CustomError(f"{where}: {e}") from None
    report = course.source_report
    if report["line_points_off_the_ground"]:
        raise CustomError(f"{where}: the line is not over the ground of the model at {report['line_points_off_the_ground']} of its "
                          f"{report['line_points']} points. Each point of the line must be over a face with a road material or a slow material")
    course.custom_report = {**report, "folder": str(where), "materials": len(colours), "host": track.host, "laps": track.laps,
                            "pit_lane_points": len(pit[0]) if pit else 0, "pit_box": tuple(round(float(v), 1) for v in pit[1]) if pit else None,
                            "forks": [(len(f), a, b) for f, a, b in forks], "fork_road_triangles": int(fork_ground.sum())}
    return course


def _resample_open(points: np.ndarray, step: float) -> np.ndarray:
    """The open line `points` as points `step` apart along it, the two ends kept."""
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])
    at = np.linspace(0.0, s[-1], max(2, int(round(s[-1] / step)) + 1))
    return np.stack([np.interp(at, s, points[:, 0]), np.interp(at, s, points[:, 1])], 1)


def fork_lines(track: Track, model_forks: list, ground: np.ndarray, line: np.ndarray) -> list[tuple[np.ndarray, int, int]]:
    """The forks of `track` (report 24 of docs/ROADMAP.md): for each one (its line (x, z) LINE_STEP apart from the split to
    the join, the point of `line` at the split, the point of `line` at the join). The forks come from the files fork*.txt in
    the order of their names, then from the objects "fork..." of the model (`model_forks`). The direction of a fork is the
    race direction: its split is the end that comes first along the line (the shorter way round). CustomError when a fork
    has an end far from the line, a point off the ground, or goes across the start line."""
    from vrtools.convert.ps2course import _TriIndex
    files = sorted(track.folder.glob("fork*.txt"))
    raw = [(f.name, read_line(track, f.name)) for f in files] + [(f"the object {k + 1} of the model", pts) for k, pts in enumerate(model_forks)]
    if len(raw) > FORKS_MOST:
        raise CustomError(f"{track.folder}: the track has {len(raw)} forks, and {FORKS_MOST} is the most")
    index = _TriIndex(ground)
    return [fork_line(pts, index, line, f"{track.folder}, {name}") for name, pts in raw]


def fork_line(pts, index, line: np.ndarray, where: str, over_start: bool = False) -> tuple[np.ndarray, int, int]:
    """One fork (`fork_lines`) from its points `pts` (x, z) in either direction: (its line LINE_STEP apart from the split to
    the join, the point of `line` at the split, the point of `line` at the join). `index`: a `_TriIndex` of the ground.
    `where` names the fork in a CustomError. vr-complete (his report of 2026-12-08): the 32X courses use it too
    (`deluxe32x.course_source`). With `over_start` a fork can go across the start line: its split comes after its join then."""
    n = len(line)
    if pts is None or len(pts) < 2:
        raise CustomError(f"{where}: a fork has 2 points or more")
    f = _resample_open(np.array(pts, dtype=float), coursekit.LINE_STEP)
    if len(f) > 2 * FORK_SMOOTH:                         # the mean of FORK_SMOOTH points, with the two ends kept
        k = FORK_SMOOTH // 2
        middle = np.stack([np.convolve(f[:, j], np.ones(FORK_SMOOTH) / FORK_SMOOTH, mode="valid") for j in (0, 1)], 1)
        f = np.vstack([f[:k], middle, f[-k:]])
    length = float(np.hypot(*np.diff(f, axis=0).T).sum())
    if length < FORK_LEAST:
        raise CustomError(f"{where}: the fork is {length:.0f} metres long, and {FORK_LEAST:.0f} is the least")
    ends = []
    for q in (f[0], f[-1]):
        d = np.hypot(line[:, 0] - q[0], line[:, 1] - q[1])
        i = int(np.argmin(d))
        if d[i] > FORK_END_NEAR:
            raise CustomError(f"{where}: an end of the fork is {d[i]:.0f} metres from the line of the course, and "
                              f"{FORK_END_NEAR:.0f} is the most. Start and end the fork on the road of the course")
        ends.append(i)
    a, b = ends
    if (b - a) % n > n // 2:                             # the points go against the race direction
        f, a, b = f[::-1].copy(), b, a
    if a >= b and not over_start:
        raise CustomError(f"{where}: the fork goes across the start line. Put the whole fork between the start line and the "
                          "next lap")
    off = sum(1 for x, z in f if not index.at(float(x), float(z)))
    if off:
        raise CustomError(f"{where}: {off} points of the fork are not over the ground. Each point of a fork must be over a "
                          "face with a road material")
    return f, a, b


def fork_road(ground: np.ndarray, tarmac: np.ndarray, line: np.ndarray, forks: list) -> np.ndarray:
    """For each triangle of `ground`: True when it is road of a fork and not road of the course. Such a triangle is road
    (`tarmac`) beside the line between the split and the join of a fork, on the side of the fork, nearer to the line of the
    fork than to the line of the course, and with its middle FORK_EDGE or more past the edge of the road of the course. The
    edge of the road on that side is measured before the split and after the join, where the course has one road (the line
    can be off the middle of the road). The PS2 course path makes the road of the course from the other road triangles only."""
    from vrtools.convert.ps2course import _TriIndex
    out = np.zeros(len(ground), dtype=bool)
    if not forks or not tarmac.any():
        return out
    n = len(line)
    ahead = np.roll(line, -1, axis=0) - np.roll(line, 1, axis=0)
    ahead /= np.hypot(ahead[:, 0], ahead[:, 1])[:, None]
    right = np.stack([ahead[:, 1], -ahead[:, 0]], 1)
    road = _TriIndex(ground[tarmac])
    middle = ground[:, :, [0, 2]].mean(1)
    tarmac_ids = np.flatnonzero(tarmac)

    def edge(i: int, side: float) -> float:
        p, h = line[i], max((y for _, y in road.at(*map(float, line[i]))), default=None)
        o = 0.0
        while o < FORK_REACH and any(h is None or abs(y - h) < 4.0 for _, y in road.at(*map(float, p + (o + 0.5) * side * right[i]))):
            o += 0.5
        return o
    for f, a, b in forks:
        span = [k % n for k in range(a, b + 1)]
        # the side of the fork: the side of its point farthest from the line
        d = np.hypot(f[:, None, 0] - line[None, span, 0], f[:, None, 1] - line[None, span, 1])
        far = int(np.argmax(d.min(1)))
        i = span[int(np.argmin(d[far]))]
        side = 1.0 if float(np.dot(f[far] - line[i], right[i])) >= 0 else -1.0
        w0, w1 = edge((a - FORK_EDGE_AT) % n, side), edge((b + FORK_EDGE_AT) % n, side)
        for t in tarmac_ids:
            c = middle[t]
            dl = np.hypot(line[span, 0] - c[0], line[span, 1] - c[1])
            j = int(np.argmin(dl))
            k = span[j]
            if j in (0, len(span) - 1) and np.hypot(*(line[k] - c)) > float(np.hypot(line[:, 0] - c[0], line[:, 1] - c[1]).min()) + 1e-6:
                continue                                 # (nearer to a point of the line outside the fork)
            lateral = float(np.dot(c - line[k], right[k])) * side
            width = w0 + (w1 - w0) * j / max(1, len(span) - 1)
            if lateral < width + FORK_EDGE:
                continue
            if float(np.hypot(f[:, 0] - c[0], f[:, 1] - c[1]).min()) < float(np.hypot(line[:, 0] - c[0], line[:, 1] - c[1]).min()):
                out[t] = True
    return out


def pit_lane(track: Track, road: np.ndarray, ground: np.ndarray, line: np.ndarray, lap: np.ndarray):
    """The pit lane of `track` in its model (report 12 of docs/ROADMAP.md): (the points (x, z) of the middle of the lane in the
    race direction, the place (x, z) of the box). On each point of `line` in the stretch of the `pit` setting, the model is read
    across the line on the side of the lane: the road of the race, then a part with no road that has a gap in the ground (the pit
    wall), then the road of the lane. The lane is the longest run of points where the lane is PIT_APART or more from the line.
    The box is at the middle of that run. `road`, `ground`: the road triangles and the ground triangles of the model. `lap`: the
    distance along the line of each point. CustomError when the model has no lane there.

    (Why the gap: the PS2 course path gives the road of the race a verge out to the end of the ground beside it. Over the
    lane, that verge at the height of the road's edge takes the car, and its lap position stops: measured on the sample with
    grass between the road and the lane, the pit stop did not start. A gap ends the verge, and a wall stands there.)"""
    from vrtools.convert.ps2course import _TriIndex
    start, end, side = track.pit
    n = len(line)
    index, solid = _TriIndex(road), _TriIndex(ground)
    i0, i1 = int(np.searchsorted(lap, start * lap[-1])) % n, int(np.searchsorted(lap, end * lap[-1])) % n
    stretch = list(range(i0, i1 + 1)) if i0 <= i1 else list(range(i0, n)) + list(range(0, i1 + 1))
    offsets = np.arange(0.0, PIT_SCAN + PIT_SCAN_STEP / 2, PIT_SCAN_STEP)
    def frame(i: int):
        p, ahead = line[i], line[(i + 1) % n] - line[i - 1]
        ahead = ahead / (np.hypot(*ahead) or 1.0)
        return p, np.array([ahead[1], -ahead[0]]) * side

    def road_at(q, h: float) -> bool:
        return any(abs(y - h) < PIT_HEIGHT for _, y in index.at(float(q[0]), float(q[1])))
    found = []                                           # for each point of the stretch: (its offset to the lane, height) or None
    for i in stretch:
        p, right = frame(i)
        level = [y for _, y in index.at(float(p[0]), float(p[1]))]
        lane = None
        if level:
            h = max(level)
            on = [road_at(p + o * right, h) for o in offsets]
            k = 0
            while k < len(on) and on[k]:                 # the road of the race
                k += 1
            gap = False
            while k < len(on) and not on[k]:             # the part with no road: a gap in the ground in it
                gap = gap or not any(abs(y - h) < PIT_HEIGHT for _, y in solid.at(*(p + offsets[k] * right)))
                k += 1
            a = k if gap else len(on)
            while k < len(on) and on[k]:                 # the lane
                k += 1
            if a < len(on) and offsets[a] >= PIT_APART and offsets[k - 1] - offsets[a] >= PIT_LANE_WIDTH:
                lane = ((offsets[a] + offsets[k - 1]) / 2, h)
        found.append(lane)
    runs, run = [], []
    for j, lane in enumerate(found + [None]):
        if lane is None:
            if run:
                runs.append(run)
            run = []
        else:
            run.append(j)
    best = max(runs, key=len, default=[])
    points = [frame(stretch[j])[0] + found[j][0] * frame(stretch[j])[1] for j in best]
    length = float(sum(np.hypot(*(b - a)) for a, b in zip(points, points[1:])))
    ini = track.folder / "track.ini"
    if length < PIT_LEAST:
        raise CustomError(f"{ini}: the pit is set, but the model has no pit lane of {PIT_LEAST:.0f} metres or more in that stretch "
                          f"(the longest is {length:.0f} metres). The lane is road beside the road of the race, on the side of the "
                          f"setting, {PIT_APART:.0f} metres or more from the line and {PIT_LANE_WIDTH:.0f} metres or more wide. Between "
                          "the lane and the road there is a gap with no ground, for the pit wall. The lane joins the road at its two ends")
    # The path goes on at the same offset from the line where the lane joins the road, up to PIT_MOUTH metres each way: the
    # PS2 course path makes the lane's road pieces along the path, and without them the part of the mouth beside the pit wall's
    # end has no road piece (measured: the car left the course there). The box stays at the middle of the part apart from the road.
    box = points[len(points) // 2]
    before, after = [], []
    for step, (j, out) in ((-1, (best[0], before)), (1, (best[-1], after))):
        offset, h = found[j]
        for k in range(1, int(PIT_MOUTH / coursekit.LINE_STEP) + 1):
            p, right = frame((stretch[0] + j + step * k) % n)      # (the stretch is consecutive points of the closed line)
            q = p + offset * right
            if not road_at(q, h):
                break
            out.append(q)
    points = before[::-1] + points + after
    return [tuple(map(float, q)) for q in points], tuple(map(float, box))
