"""vr-complete (docs/ROADMAP.md, M11): a custom track of the player, from a folder with three files.

    track.obj   the model (Wavefront OBJ, with its track.mtl): what the player sees, and the ground for the cars
    line.txt    the line of the course: a row "x z" (or "x y z") for each point, in the race direction, closed,
                the first point on the start and finish line. Not needed when the model has an object "line".
    track.ini   the settings, a row "key = value" each: the name of the course and more (SETTINGS)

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
}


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


def read_settings(folder: Path) -> Track:
    """The settings of the track in `folder` (track.ini). CustomError for a key or a value that is not known."""
    folder = Path(folder)
    values = {"name": folder.name.upper().replace("_", " ").replace("-", " "), "host": "bay bridge", "level": "medium", "laps": "5",
              "scale": "1", "checkpoints": "", "round": str(coursekit.LINE_ROUND), "reverse line": "no",
              "sky": "70 120 200 220 230 250"}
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
    return Track(folder, name, host, level, laps, scale, checkpoints, round_length,
                 values["reverse line"].lower() in ("yes", "true", "1"), (sky[:3], sky[3:]))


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
    (`_kind`), the points of the object "line" in order, or None). In the frame of `coursekit`: x to the right, y up, z
    ahead. An OBJ file has its z toward the viewer, so z changes its sign here, and each face keeps its front side."""
    path = track.folder / "track.obj"
    if not path.is_file():
        raise CustomError(f"{path}: the model of the track is not there")
    points, tris, colour_of, kinds, colours, entry = [], [], [], [], [], {}
    library: dict[str, tuple[int, int, int]] = {}
    material, in_line, segments = "", False, []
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
                in_line = " ".join(parts[1:]).lower().startswith(LINE_OBJECT)
            elif parts[0] == "l":
                ids = [int(v.split("/")[0]) for v in parts[1:]]
                ids = [i - 1 if i > 0 else len(points) + i for i in ids]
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
    return np.array(tris, dtype=float).reshape(-1, 3, 3), np.array(colour_of, dtype=int), colours, np.array(kinds, dtype=int), line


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


def read_line(track: Track) -> list[tuple[float, float]] | None:
    """The points (x, z) of line.txt, in the frame of `coursekit`, or None when the file is not there."""
    path = track.folder / "line.txt"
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
    tris, colour_of, colours, kinds, model_line = read_model(track)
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
    try:
        course = coursekit.make_course(track.name, tris, colour_of, colours, tris[ground], kinds[ground] == 2, line, gates, sky=track.sky)
    except coursekit.CourseError as e:
        raise CustomError(f"{where}: {e}") from None
    report = course.source_report
    if report["line_points_off_the_ground"]:
        raise CustomError(f"{where}: the line is not over the ground of the model at {report['line_points_off_the_ground']} of its "
                          f"{report['line_points']} points. Each point of the line must be over a face with a road material or a slow material")
    course.custom_report = {**report, "folder": str(where), "materials": len(colours), "host": track.host, "laps": track.laps}
    return course
