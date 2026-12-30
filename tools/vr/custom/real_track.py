#!/usr/bin/env python3
"""Real circuits as custom tracks (docs/CUSTOM-TRACKS.md): the line of the circuit comes from OpenStreetMap, and the
heights come from the SRTM elevation model. The script writes a track folder with track.obj, track.mtl, line.txt and
track.ini. The model is made here from numbers: a road as wide as the roads of the arcade courses, with kerbs and verges, walls where the circuit
has walls, simple buildings, stands and trees, and the land. It has nothing from a game.

    python3 tools/vr/custom/real_track.py fetch CIRCUIT [SOURCE_FOLDER]
    python3 tools/vr/custom/real_track.py make CIRCUIT OUT_FOLDER [SOURCE_FOLDER]
    python3 tools/vr/custom/real_track.py all OUT_FOLDER [SOURCE_FOLDER]

CIRCUIT is a key of CIRCUITS (interlagos, monaco, suzuka, spa, monza, le-mans, cota, laguna-seca, fuji, autopolis). `fetch` downloads the data to SOURCE_FOLDER (the default is
/home/pc/vr-sets/tracks-src, or $VR_TRACKS_SRC): the circuit relation of OpenStreetMap from the Overpass API, and the
heights from the OpenTopoData API (the dataset srtm30m). `make` writes the track folder from these files only. `all`
writes the folder of each circuit in OUT_FOLDER, as 01-interlagos, 02-monaco and so on.

The objects beside the road (2026-12-28): the grandstands, the buildings, the woods and the gravel traps stand at their real
places, from OpenStreetMap (`fetch` writes KEY-features.json). The road of the game is wider than the real road, so an object
near the road moves outward. The distance boards, the arrow boards, the marshal posts and the billboards have no real places:
the script puts them where a circuit has them. They have no names and no marks of a company.

Each circuit has a pit lane beside its start straight, on the side of the real pit lane (report 24 of docs/ROADMAP.md),
and the setting `pit` in its track.ini. The lane is not the real lane of OpenStreetMap: the real lanes do not keep to the
rules of a lane for the builder (docs/CUSTOM-TRACKS.md, "A pit lane"). The pit building stands behind the lane.

The data licenses:
- OpenStreetMap: the Open Database License (ODbL) 1.0, (c) OpenStreetMap contributors, https://www.openstreetmap.org/copyright.
  A track folder is a produced work of the database. It must show the attribution (track.ini and track.obj have it).
- SRTM GL1 (NASA, USGS): public domain. OpenTopoData (https://www.opentopodata.org) is the service that sends it."""
from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ATTRIBUTION = "Map data (c) OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright. Heights: SRTM GL1 (NASA, USGS), public domain"
OVERPASS = "https://overpass-api.de/api/interpreter"
ELEVATION = "https://api.opentopodata.org/v1/srtm30m"
AGENT = "vr-complete-real-track/1.0"

# The circuits. relation: the OpenStreetMap relation of the circuit (type=circuit). ahead: a way whose direction is the
# race direction. start: the node of the start line, or (way, part of the way). width: the real road width for a way with
# no width tag. road: the width of the road in the game, in metres of the game, without the kerbs (the real widths of the
# circuit are made wider to it: they keep their changes along the lap). walls: the circuit has walls at the edge of the road (a street circuit), not run-off areas. round: the
# `round` setting of track.ini. grow: the course in the game is larger than the real one by this factor.
# Measured with the test driver (vr_course_choice_test --autopilot, 20,000 frames, no time limit), the frames that the 15
# other drivers stood: round 26 gave 4,418 on Interlagos and 57,763 on Suzuka, round 40 gave 0 and 21,459. Monaco at its
# real size gave 157,956 (its hairpins are tighter than each arcade corner), a wider road 136,731, and 1.6 times its real
# size with round 40 gave 12,200. A car that stands for the full race gives 20,000. So these numbers are coarse.
# The road: the arcade courses have a road (tarmac and kerbs) of about 30 metres, measured across the collision quads on
# the line: Big Forest 33, Acropolis 27, Bay Bridge 25 (the medians). At the real widths of 9 to 15 metres the road was
# 14 to 18 metres in the game, and the cars did not have room to pass. Monaco stays narrower than the other two.
# way: the circuit is one closed way of OpenStreetMap, with no relation. start ("pit", way): the place on the line beside the
# middle of that pit lane, for a circuit whose map has no start line (so the place is not exact). warp: the straights are made
# shorter than the corners, until the circuit fits (Le Mans has 13.6 km). Three settings are for a circuit with warp only.
# start_long (first, last, factor): the piece of the line around the start line, in metres of the map, that keeps its length
# times the factor, so the pit lane has a straight. bend_least: the smallest radius of the line in metres. Below about half
# the road, the kerb and the verge (26 metres), the inner edges of the road pieces cross each other. climb: the heights times
# this factor, because a hill on a shorter line is steeper. open_land: no land below the road and its banks. The game draws
# the far faces first, one depth for each face, so a large cell of land below the road can come over the road near the car.
# landmark: (kind, way or (latitude, longitude)).
# The four checkpoints give the race clock of the arcade game a little more time (an extension at each checkpoint).
CIRCUITS = {
    "interlagos": dict(
        relation=6781071, ahead=138567001, start=13826424125, name="INTERLAGOS", host="bay bridge", level="medium", laps=4,
        pit=(-1, -250.0, -180.0, 120.0, 190.0),
        width=13.0, road=30.0, verge=10.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="110 150 200 215 225 240",
        land=(0.36, 0.52, 0.26), town=0.45, trees=0.6),
    "monaco": dict(
        relation=148194, ahead=1081401616, start=4937755860, name="MONACO", host="acropolis", level="expert", laps=3,
        pit=(1, -220.0, -160.0, 80.0, 140.0),
        width=9.0, road=24.0, verge=2.5, walls=True, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, grow=1.6, sky="95 150 215 205 225 245",
        land=(0.62, 0.60, 0.55), town=1.0, trees=0.25, sea=True, smooth=60),
    "suzuka": dict(
        relation=284570, ahead=183391665, start=(183391665, 0.55), name="SUZUKA", host="acropolis", level="expert", laps=3,
        pit=(1, -260.0, -190.0, 120.0, 190.0),
        width=13.0, road=30.0, verge=11.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="100 140 195 210 220 238",
        land=(0.30, 0.50, 0.24), town=0.25, trees=1.0, landmark=("wheel", (34.8465, 136.5383))),
    "spa": dict(
        relation=284560, ahead=178964809, start=258602622, name="SPA", host="bay bridge", level="expert", laps=3,
        pit=(1, -200.0, -140.0, 90.0, 150.0),
        width=12.0, road=30.0, verge=11.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="120 150 185 215 222 232",
        land=(0.26, 0.46, 0.22), town=0.2, trees=1.0),
    "monza": dict(
        relation=284565, ahead=19842206, start=1828499259, name="MONZA", host="bay bridge", level="medium", laps=3,
        pit=(1, -260.0, -190.0, 120.0, 190.0),
        width=12.0, road=30.0, verge=11.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="95 145 205 210 225 240",
        land=(0.30, 0.50, 0.22), town=0.2, trees=1.0),
    "le-mans": dict(
        relation=2126739, ahead=773623629, start=3599294865, name="LE MANS", host="acropolis", level="expert", laps=2,
        pit=(1, -100.0, -40.0, 150.0, 215.0), warp=True, start_long=(-125, 235, 1.1), bend_least=36.0, climb=0.5, open_land=True,
        width=13.0, road=30.0, verge=10.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="105 145 200 215 222 235",
        land=(0.32, 0.50, 0.24), town=0.25, trees=1.0, landmark=("arch", 773623626)),
    "cota": dict(
        relation=6537729, ahead=118258939, start=7909207460, name="COTA", host="bay bridge", level="medium", laps=3,
        pit=(-1, -240.0, -170.0, 110.0, 180.0),
        width=14.0, road=30.0, verge=11.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="80 130 205 215 222 232",
        land=(0.50, 0.52, 0.28), town=0.2, trees=0.4, landmark=("tower", (30.1326, -97.6365))),
    "laguna-seca": dict(
        relation=21195763, ahead=10464852, start=("pit", 109859349), name="LAGUNA SECA", host="acropolis", level="expert", laps=4,
        pit=(-1, -180.0, -120.0, 90.0, 150.0),
        width=12.0, road=28.0, verge=10.0, walls=False, checkpoints="0.25, 0.5, 0.75", round=40, sky="90 140 205 225 225 225",
        land=(0.66, 0.58, 0.34), town=0.1, trees=0.35),
    "fuji": dict(
        way=148622740, ahead=148622740, start=("pit", 148621414), name="FUJI SPEEDWAY", host="bay bridge", level="beginner", laps=4,
        pit=(1, -260.0, -190.0, 120.0, 190.0),
        width=15.0, road=30.0, verge=11.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="90 140 210 215 225 240",
        land=(0.32, 0.50, 0.26), town=0.2, trees=0.8, landmark=("volcano", (35.3606, 138.7274))),
    "autopolis": dict(
        way=115069063, ahead=115069063, start=("pit", 825060569), name="AUTOPOLIS", host="bay bridge", level="medium", laps=4,
        pit=(-1, -200.0, -140.0, 100.0, 160.0),
        width=13.0, road=30.0, verge=10.0, walls=False, checkpoints="0.2, 0.4, 0.6, 0.8", round=40, sky="100 145 205 212 224 238",
        land=(0.34, 0.52, 0.26), town=0.1, trees=0.9),
}
EARTH = 6371008.8                  # metres, the mean radius
LINE_SAMPLE = 20                   # metres of line between two height samples
GRID_SAMPLE = 80.0                 # metres between two height samples of the land
GRID_MARGIN = 450.0                # metres of land around the circuit with heights
FEATURES_NEAR = 260.0              # metres from the line: the objects of the map farther away are left out
GAP_MOST = 60.0                    # the largest gap between two ways of a relation that the chain closes


# ---------------------------------------------------------------------------------------------------------------- data

def _get(url: str, data: dict, post: bool) -> bytes:
    """The reply of `url` to `data` (a form). It tries again after a busy server or an error, 6 times at most."""
    body = urllib.parse.urlencode(data)
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, body.encode(), {"User-Agent": AGENT}) if post else \
                urllib.request.Request(f"{url}?{body}", None, {"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=120) as r:
                out = r.read()
            if out[:1] in (b"{", b"["):
                return out
        except OSError as e:
            print(f"  {url}: {e}, try {attempt + 1}", file=sys.stderr)
        time.sleep(10 * (attempt + 1))
    raise SystemExit(f"{url}: no data after 6 tries")


def fetch(key: str, src: Path) -> None:
    c = CIRCUITS[key]
    src.mkdir(parents=True, exist_ok=True)
    osm = src / f"{key}-relation.json"
    if not osm.is_file():         # (the public Overpass server is often busy: the script keeps a file that it has)
        query = f"[out:json][timeout:90];way({c['way']});out body geom;" if "way" in c else \
            f"[out:json][timeout:90];relation({c['relation']})->.c;.c out body;way(r.c);out body geom;node(r.c);out body;"
        osm.write_bytes(_get(OVERPASS, {"data": query}, True))
        print(f"{osm}: {osm.stat().st_size} bytes")
    near = src / f"{key}-features.json"
    if not near.is_file():        # the objects beside the road
        ways = f"way({c['way']})->.w;" if "way" in c else f"relation({c['relation']});way(r)->.w;"
        a = f"(around.w:{FEATURES_NEAR:.0f})"
        query = (f"[out:json][timeout:120];{ways}(way{a}[building];way{a}[landuse=forest];way{a}[natural~'^(wood|water|scrub|sand)$'];"
                 f"way{a}[leisure=bleachers];way{a}[highway=raceway];node{a}[natural=tree];rel{a}[natural=wood];rel{a}[landuse=forest];);out body geom;")
        near.write_bytes(_get(OVERPASS, {"data": query}, True))
        print(f"{near}: {near.stat().st_size} bytes")
    line = centre_line(key, src)
    # heights: along the line, each LINE_SAMPLE metres, and on a grid of GRID_SAMPLE metres over the land
    lat0, lon0 = line["origin"]
    pts = line["points"][::LINE_SAMPLE]
    xs, zs = [p[0] for p in line["points"]], [p[1] for p in line["points"]]
    lo_x, lo_z = min(xs) - GRID_MARGIN, min(zs) - GRID_MARGIN
    nx, nz = int((max(xs) + GRID_MARGIN - lo_x) / GRID_SAMPLE) + 2, int((max(zs) + GRID_MARGIN - lo_z) / GRID_SAMPLE) + 2
    grid = [(lo_x + i * GRID_SAMPLE, lo_z + j * GRID_SAMPLE) for j in range(nz) for i in range(nx)]
    places = [_to_latlon(x, z, lat0, lon0) for x, z, *_ in pts] + [_to_latlon(x, z, lat0, lon0) for x, z in grid]
    heights = []
    for k in range(0, len(places), 100):
        part = "|".join(f"{a:.6f},{b:.6f}" for a, b in places[k:k + 100])
        reply = json.loads(_get(ELEVATION, {"locations": part}, False))
        heights += [r["elevation"] if r["elevation"] is not None else 0.0 for r in reply["results"]]
        time.sleep(1.2)
    out = {"dataset": "srtm30m (SRTM GL1, NASA and USGS, public domain)", "service": ELEVATION, "origin": [lat0, lon0],
           "line_step": LINE_SAMPLE, "line": [[a, b, h] for (a, b), h in zip(places, heights[:len(pts)])],
           "grid": {"step": GRID_SAMPLE, "nx": nx, "nz": nz, "corner": list(places[len(pts)]), "heights": heights[len(pts):]}}
    (src / f"{key}-heights.json").write_text(json.dumps(out))
    print(f"{src / f'{key}-heights.json'}: {len(heights)} heights")


def _steps(lo: float, hi: float, step: float) -> list[float]:
    return [lo + i * step for i in range(int((hi - lo) / step) + 1)]


def _to_xz(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Metres east (x) and north (z) of (lat0, lon0)."""
    return (math.radians(lon - lon0) * EARTH * math.cos(math.radians(lat0)), math.radians(lat - lat0) * EARTH)


def _to_latlon(x: float, z: float, lat0: float, lon0: float) -> tuple[float, float]:
    return lat0 + math.degrees(z / EARTH), lon0 + math.degrees(x / (EARTH * math.cos(math.radians(lat0))))


def centre_line(key: str, src: Path) -> dict:
    """The centre line of the circuit: the ways of the relation (not the pit lane) in one closed chain, in the race
    direction, from the start line. Returns {"origin": (lat, lon), "points": [(x, z, width, level, tunnel), ...] about
    one metre apart, "length": metres}. level: +1 on a bridge, -1 in a tunnel, else 0."""
    c = CIRCUITS[key]
    data = json.loads((src / f"{key}-relation.json").read_text())
    rel = next((e for e in data["elements"] if e["type"] == "relation"),
               {"members": [{"type": "way", "ref": c.get("way"), "role": ""}]})
    ways = {e["id"]: e for e in data["elements"] if e["type"] == "way"}
    nodes = {e["id"]: e for e in data["elements"] if e["type"] == "node"}
    members = [ways[m["ref"]] for m in rel["members"] if m["type"] == "way" and m["role"] not in ("pit_lane", "pit lane")
               and m["ref"] in ways and "pit" not in ways[m["ref"]].get("tags", {}).get("name:en", "").lower()
               and "pit" not in ways[m["ref"]].get("tags", {}).get("name", "").lower().split()
               and "stands" not in ways[m["ref"]].get("tags", {}).get("name", "").lower()]
    pieces = []                    # (node ids, coordinates, tags) of each way
    for w in members:
        pieces.append((list(w["nodes"]), [(g["lat"], g["lon"]) for g in w["geometry"]], w.get("tags", {}), w["id"]))
    # the chain: from the way `ahead`, in its direction, the way that goes on at the end node (or the nearest end)
    first = next(p for p in pieces if p[3] == c["ahead"])
    chain, used = [first], {first[3]}
    while True:
        end_id, end_at = chain[-1][0][-1], chain[-1][1][-1]
        best, best_d, flip = None, GAP_MOST, False
        for p in pieces:
            if p[3] in used:
                continue
            for rev in (False, True):
                nid, at = (p[0][-1], p[1][-1]) if rev else (p[0][0], p[1][0])
                d = 0.0 if nid == end_id else _metres(end_at, at)
                if d < best_d or (d == best_d == 0.0 and best is None):
                    best, best_d, flip = p, d, rev
        if best is None:
            break
        if best_d > 0:
            print(f"  {key}: a gap of {best_d:.0f} m before way {best[3]}: the chain closes it", file=sys.stderr)
        used.add(best[3])
        chain.append((best[0][::-1], best[1][::-1], best[2], best[3]) if flip else best)
    left = [p[3] for p in pieces if p[3] not in used]
    if left:
        print(f"  {key}: ways not in the chain: {left}", file=sys.stderr)
    if _metres(chain[-1][1][-1], chain[0][1][0]) > GAP_MOST:
        raise SystemExit(f"{key}: the chain of ways is not closed")
    lat0 = sum(a for p in chain for a, _ in p[1]) / sum(len(p[1]) for p in chain)
    lon0 = sum(b for p in chain for _, b in p[1]) / sum(len(p[1]) for p in chain)
    raw = []                       # (x, z, width, level, tunnel)
    for ids, coords, tags, _ in chain:
        width = _number(tags.get("width"), c["width"])
        level = 1 if tags.get("bridge") in ("yes", "viaduct") else -1 if tags.get("tunnel") == "yes" else 0
        for k, (a, b) in enumerate(coords):
            x, z = _to_xz(a, b, lat0, lon0)
            if raw and math.hypot(x - raw[-1][0], z - raw[-1][1]) < 0.5:
                continue
            raw.append((x, z, width, level, level < 0))
    # a fine line, one point for each metre
    fine = []
    for k in range(len(raw)):
        a, b = raw[k], raw[(k + 1) % len(raw)]
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1])))
        for i in range(n):
            t = i / n
            fine.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2], a[3] if (a[3] == b[3] or t < 0.5) else b[3], a[4]))
    # the start: the fine point nearest to the start node, or a part of a way
    start = c["start"]
    if isinstance(start, tuple) and start[0] == "pit":
        lane = next(e for e in _features(key, src) if e["id"] == start[1])["geometry"]
        sx, sz = _to_xz(lane[len(lane) // 2]["lat"], lane[len(lane) // 2]["lon"], lat0, lon0)
    elif isinstance(start, tuple):
        way = ways[start[0]]
        g = way["geometry"]
        lengths = [0.0]
        for p, q in zip(g, g[1:]):
            lengths.append(lengths[-1] + _metres((p["lat"], p["lon"]), (q["lat"], q["lon"])))
        want = start[1] * lengths[-1]
        k = max(i for i in range(len(g)) if lengths[i] <= want)
        t = 0.0 if k + 1 >= len(g) else (want - lengths[k]) / max(1e-6, lengths[k + 1] - lengths[k])
        k2 = min(k + 1, len(g) - 1)
        sx, sz = _to_xz(g[k]["lat"] + (g[k2]["lat"] - g[k]["lat"]) * t, g[k]["lon"] + (g[k2]["lon"] - g[k]["lon"]) * t, lat0, lon0)
    else:
        sx, sz = _to_xz(nodes[start]["lat"], nodes[start]["lon"], lat0, lon0)
    k0 = min(range(len(fine)), key=lambda i: (fine[i][0] - sx) ** 2 + (fine[i][1] - sz) ** 2)
    fine = fine[k0:] + fine[:k0]
    length = sum(math.hypot(fine[(i + 1) % len(fine)][0] - fine[i][0], fine[(i + 1) % len(fine)][1] - fine[i][1]) for i in range(len(fine)))
    return {"origin": (lat0, lon0), "points": fine, "length": length}


def _features(key: str, src: Path) -> list[dict]:
    """The objects of the map near the circuit. A source folder from before 2026-12-28 has no file of them: none then."""
    f = src / f"{key}-features.json"
    return json.loads(f.read_text())["elements"] if f.is_file() else []


def _metres(p, q) -> float:
    x, z = _to_xz(q[0], q[1], p[0], p[1])
    return math.hypot(x, z)


def _number(text, default: float) -> float:
    try:
        return float(str(text).split()[0])
    except (TypeError, ValueError, IndexError):
        return default


# ---------------------------------------------------------------------------------------------------------- the model

WARP_START = 350                   # line points on each side of the start line that `_warp` keeps as long as a corner (the pits)
ROWS_MOST = 480                    # cross sections of the road (20 to 28 triangles each)
TRIANGLES = 13900                  # the importer accepts 14,000 at most
SIZE_MOST = 1880.0                 # metres: the importer accepts 1,900 at most, after the scale
KERB = 1.2                         # metres: the width of a kerb outside the road edge
BARRIER_UP, BARRIER_DOWN = 1.0, 1.0    # the barrier at the outer edge: its height over the ground, and its skirt below
SHOULDER = 24.0                    # metres: the bank of land beside the barrier, from the road height down to the land
LAND_UNDER, LAND_RISE = 4.5, 0.05  # near the road, the land is LAND_UNDER metres under the road, and it rises 5 % at most
LAND_PARTS = 5                     # a cell of the land beside the road is cut in this many parts each way (`open_land`)
CLEARANCE = 8.0                    # metres between the two roads at a crossing
TUNNEL_HEIGHT = 6.5
START_BAND = 1.5                   # metres: the length of the white start line
# The pit lane (report 24): `pit` of CIRCUITS is (its side: -1 left, 1 right, then four places in metres from the start
# line along the lap: the start of the mouth, the start of the pit wall, the end of the pit wall, the end of the exit).
# Beside the pit wall the lane is PIT_LANE wide, PIT_GAP outside the barrier of the road: the barrier is the pit wall, and
# the gap with no ground gives the wall of the builder. In the mouth and the exit the road widens out to the lane.
PIT_GAP = 2.5
PIT_LANE = 11.0
PIT_VERGE = 3.0                    # metres of grass outside the mouth and the exit
PIT_FULL = 10.0                    # the mouth is as wide as the lane this many metres before the pit wall
COLOURS = {
    "road": (0.36, 0.36, 0.38), "road_dark": (0.32, 0.32, 0.34), "road_line": (0.92, 0.92, 0.92),
    "kerb_red": (0.80, 0.12, 0.10), "kerb_white": (0.95, 0.95, 0.95), "paint_start": (0.97, 0.97, 0.97),
    "grass": (0.28, 0.56, 0.22), "grass_dark": (0.24, 0.50, 0.19), "verge_pavement": (0.62, 0.60, 0.57),
    "barrier": (0.72, 0.74, 0.76), "barrier_red": (0.78, 0.16, 0.14), "wall": (0.84, 0.83, 0.80), "wall_red": (0.80, 0.20, 0.18),
    "tunnel": (0.40, 0.38, 0.36), "tunnel_light": (0.95, 0.88, 0.55), "tunnel_shell": (0.66, 0.64, 0.60), "bridge": (0.55, 0.55, 0.58),
    "land": (0.36, 0.52, 0.26), "land_light": (0.40, 0.57, 0.29), "sea": (0.10, 0.32, 0.55), "sea_light": (0.14, 0.38, 0.62),
    "tree": (0.10, 0.38, 0.15), "tree_dark": (0.07, 0.30, 0.12), "tree_light": (0.20, 0.46, 0.16),
    "building_cream": (0.86, 0.80, 0.66), "building_ochre": (0.82, 0.62, 0.38), "building_pink": (0.86, 0.62, 0.58),
    "building_white": (0.90, 0.90, 0.88), "building_grey": (0.62, 0.63, 0.66), "building_glass": (0.42, 0.55, 0.66),
    "roof": (0.46, 0.24, 0.18), "roof_flat": (0.50, 0.50, 0.52),
    "stand": (0.70, 0.70, 0.72), "stand_seats": (0.18, 0.36, 0.70), "stand_seats_red": (0.75, 0.20, 0.18), "stand_roof": (0.92, 0.92, 0.94),
    "pit_building": (0.88, 0.88, 0.90), "pit_glass": (0.30, 0.42, 0.55), "boat": (0.97, 0.97, 0.97),
    "gravel": (0.80, 0.72, 0.54), "gravel_dark": (0.75, 0.67, 0.49), "board_white": (0.96, 0.96, 0.96), "board_red": (0.84, 0.10, 0.10),
    "board_blue": (0.12, 0.28, 0.70), "board_yellow": (0.96, 0.80, 0.12), "board_green": (0.10, 0.48, 0.26), "board_orange": (0.94, 0.48, 0.10),
    "board_back": (0.45, 0.46, 0.48), "post": (0.40, 0.41, 0.43), "snow": (0.95, 0.96, 0.98), "volcano": (0.42, 0.47, 0.60),
    "mountain": (0.46, 0.52, 0.44), "mountain_dark": (0.38, 0.44, 0.38),
}
BUILDINGS = ("building_cream", "building_ochre", "building_pink", "building_white", "building_grey", "building_glass")


class Model:
    """Faces with materials. A point is (x, y, z) with x east, y up and z north (z is ahead at the start). The OBJ file has
    its z toward the viewer, so the file gets -z. `face` keeps the front of each face toward `toward`."""

    def __init__(self):
        self.vertices, self.ids, self.faces = [], {}, {}

    def vertex(self, p) -> int:
        key = (round(p[0], 3), round(p[1], 3), round(p[2], 3))
        if key not in self.ids:
            self.vertices.append(key)
            self.ids[key] = len(self.vertices)
        return self.ids[key]

    def face(self, material: str, points, toward=(0.0, 1.0, 0.0)) -> None:
        if material not in COLOURS:
            raise KeyError(material)
        # the normal in the OBJ frame (z changes its sign), against `toward` in the same frame
        q = [(p[0], p[1], -p[2]) for p in points]
        n = [0.0, 0.0, 0.0]
        for k in range(len(q)):
            a, b = q[k], q[(k + 1) % len(q)]
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        if n[0] * toward[0] + n[1] * toward[1] - n[2] * toward[2] < 0:
            points = points[::-1]
        ids = [self.vertex(p) for p in points]
        if len(set(ids)) >= 3:
            self.faces.setdefault(material, []).append(ids)

    def triangles(self) -> int:
        return sum(len(ids) - 2 for group in self.faces.values() for ids in group)


class Heights:
    """The SRTM heights: along the line (by the index of a line point) and on the grid of the land."""

    def __init__(self, key: str, src: Path, line: dict):
        data = json.loads((src / f"{key}-heights.json").read_text())
        lat0, lon0 = line["origin"]
        pts = line["points"]
        n = len(pts)
        # each line sample goes to the nearest line point near its index (the line can cross itself)
        known = []
        for s, (a, b, h) in enumerate(data["line"]):
            x, z = _to_xz(a, b, lat0, lon0)
            centre = s * data["line_step"]
            best = min(range(centre - 60, centre + 61), key=lambda i: (pts[i % n][0] - x) ** 2 + (pts[i % n][1] - z) ** 2)
            known.append((best % n, h))
        known.sort()
        self.road = [0.0] * n
        for k in range(len(known)):
            (i0, h0), (i1, h1) = known[k], known[(k + 1) % len(known)]
            span = (i1 - i0) % n or n
            for t in range(span):
                self.road[(i0 + t) % n] = h0 + (h1 - h0) * t / span
        g = data["grid"]
        self.step, self.nx, self.nz = g["step"], g["nx"], g["nz"]
        self.x0, self.z0 = _to_xz(g["corner"][0], g["corner"][1], lat0, lon0)
        self.grid = g["heights"]

    def land(self, x: float, z: float) -> float:
        fx = min(max((x - self.x0) / self.step, 0.0), self.nx - 1.001)
        fz = min(max((z - self.z0) / self.step, 0.0), self.nz - 1.001)
        i, j = int(fx), int(fz)
        tx, tz = fx - i, fz - j
        h = lambda a, b: self.grid[b * self.nx + a]
        return (h(i, j) * (1 - tx) + h(i + 1, j) * tx) * (1 - tz) + (h(i, j + 1) * (1 - tx) + h(i + 1, j + 1) * tx) * tz


def _smooth_closed(values: list[float], half: int, passes: int = 1) -> list[float]:
    n = len(values)
    for _ in range(passes):
        prefix = [0.0]
        for v in values + values + values:
            prefix.append(prefix[-1] + v)
        values = [(prefix[n + i + half + 1] - prefix[n + i - half]) / (2 * half + 1) for i in range(n)]
    return values


class Near:
    """The points of the line in cells, for the distance from a place to the road."""

    def __init__(self, xs, zs, cell: float = 40.0):
        self.cell, self.cells, self.xs, self.zs = cell, {}, xs, zs
        for i in range(0, len(xs), 2):
            self.cells.setdefault((int(xs[i] // cell), int(zs[i] // cell)), []).append(i)

    def within(self, x: float, z: float, reach: float) -> list[tuple[float, int]]:
        """(distance, line index) of the line points within `reach` of (x, z)."""
        out, r = [], int(reach // self.cell) + 1
        cx, cz = int(x // self.cell), int(z // self.cell)
        for i in range(cx - r, cx + r + 1):
            for j in range(cz - r, cz + r + 1):
                for k in self.cells.get((i, j), ()):
                    d = math.hypot(self.xs[k] - x, self.zs[k] - z)
                    if d <= reach:
                        out.append((d, k))
        return out

    def nearest(self, x: float, z: float, reach: float) -> float:
        hits = self.within(x, z, reach)
        return min(hits)[0] if hits else reach + 1.0


def make(key: str, out: Path, src: Path, overrides: dict | None = None) -> dict:
    """Write the track folder of the circuit `key` to `out`. `overrides`: values of CIRCUITS to change for this folder."""
    c = dict(CIRCUITS[key], **(overrides or {}))
    rng = __import__("random").Random(key)
    line = centre_line(key, src)
    pts = line["points"]
    n = len(pts)
    # a smooth centre line: OpenStreetMap has a point each 10 to 30 metres, with a corner at each point
    xs = _smooth_closed([p[0] for p in pts], 5, 2)
    zs = _smooth_closed([p[1] for p in pts], 5, 2)
    widths = _smooth_closed([p[2] for p in pts], 15)
    tunnel = [p[4] for p in pts]
    # the heights of the road: SRTM along the line, straight through a tunnel (SRTM has the buildings over it), smooth
    heights = Heights(key, src, line)
    road = heights.road[:]
    k = 0
    while k < n:
        if tunnel[k]:
            a = k
            while k < n and tunnel[k]:
                k += 1
            h0, h1 = road[(a - 1) % n], road[k % n]
            for t in range(a, k):
                road[t] = h0 + (h1 - h0) * (t - a + 1) / (k - a + 1)
        k += 1
    road = _smooth_closed(road, c.get("smooth", 40), 3)
    base = max(0.0, min(road) - 5.0)
    road = [h - base for h in road]
    levels = [p[3] for p in pts]
    real_xs, real_zs = xs, zs                            # the line on the map, for the objects beside the road
    of_real = list(range(n))                             # the line point of the model for each point of the map's line
    if c.get("warp"):
        xs, zs, source = _warp(xs, zs, SIZE_MOST - c["road"] - 2 * (KERB + c["verge"] + SHOULDER) - 30.0,
                                c.get("start_long"), c.get("bend_least", 0.0))
        climb = c.get("climb", 1.0)
        road = _smooth_closed([road[i] * climb for i in source], 40 if climb == 1.0 else 60, 2 if climb == 1.0 else 3)
        widths, tunnel, levels = [widths[i] for i in source], [tunnel[i] for i in source], [levels[i] for i in source]
        of_real = [0] * n
        j = 0
        for i in range(n):
            while j + 1 < len(source) and source[j + 1] <= i:
                j += 1
            of_real[i] = j
        n = len(xs)
    crossings = _crossings(xs, zs, levels)
    for upper, lower in crossings:
        need = road[lower] + CLEARANCE - road[upper]
        if need > 0:
            for i, sign in ((upper, 0.6), (lower, -0.4)):
                for t in range(-220, 221):
                    road[(i + t) % n] += sign * need * 0.5 * (1 + math.cos(math.pi * t / 220))
    # the scale: the model and its land must fit in SIZE_MOST after the scale
    span_x, span_z = max(xs) - min(xs), max(zs) - min(zs)
    # (grow: the course in the game is larger than the real one by this factor, when the size permits it)
    # (the road, its kerbs, its verges and the bank beside it go past the line at each side, and the land is the box: so
    # the room is the span of the line, two reaches and 20 metres. The reach of the road grows with the scale.)
    wide = max(widths) / _median(widths)
    scale = max(1.0 / c.get("grow", 1.0),
                (max(span_x, span_z) + 2 * (KERB + c["verge"] + SHOULDER) + 20.0) / (SIZE_MOST - c["road"] * wide))
    # the road: c["road"] metres of the game wide at the median, so c["road"] * scale in the units of the model. Where
    # another part of the circuit is near, the verge and then the road are narrower (`_room`)
    near = Near(xs, zs)
    beside = _Beside(_features(key, src), line["origin"], real_xs, real_zs, of_real, xs, zs)
    widths, verges = _room(xs, zs, crossings, widths, [w * c["road"] * scale / _median(widths) for w in widths], c["verge"], near)
    room = SIZE_MOST * scale
    margin_x, margin_z = min(400.0, (room - span_x) / 2), min(400.0, (room - span_z) / 2)
    box = (min(xs) - margin_x, max(xs) + margin_x, min(zs) - margin_z, max(zs) + margin_z)

    m = Model()
    rows, spacing = _rows(xs, zs), 1.0
    while len(rows) > ROWS_MOST:                         # (a long lap: longer pieces of road, so the objects get triangles too)
        spacing += 0.05
        rows = _rows(xs, zs, spacing)
    half_reach = [w / 2 + KERB + v for w, v in zip(widths, verges)]
    sea = c.get("sea", False)
    arc = [0.0]
    for k in range(1, n):
        arc.append(arc[-1] + math.hypot(xs[k] - xs[k - 1], zs[k] - zs[k - 1]))
    lap_length = arc[-1] + math.hypot(xs[0] - xs[-1], zs[0] - zs[-1])
    pit = c.get("pit")

    def pit_side(k: int):
        """The pit lane at line point k on the side pit[0]: None, or (mouth, road from, road to, ground to) as distances
        from the middle. mouth is True in the mouth and the exit, where the road of the course widens out to the lane."""
        if not pit:
            return None
        side, p0, p1, p2, p3 = pit
        s = arc[k] if arc[k] <= lap_length / 2 else arc[k] - lap_length
        if not p0 <= s <= p3:
            return None
        w = widths[k] / 2
        full = half_reach[k] + PIT_GAP + PIT_LANE
        if p1 <= s <= p2:
            return False, half_reach[k] + PIT_GAP, full, full
        t = (s - p0) / (p1 - PIT_FULL - p0) if s < p1 else (p3 - s) / (p3 - p2 - PIT_FULL)
        out = w + (full - w) * min(1.0, max(0.0, t))
        return True, w, out, out + PIT_VERGE

    bank = {-1: {}, 1: {}}                               # side: {line point: the width of the bank beside it}
    laned = set()                                        # the line points beside a piece of the lane in the model
    lane_points = []                                     # (x, z, half width) along the middle of the lane, for `free`

    def land_height(x: float, z: float) -> float:
        """The land: SRTM, near the road a little under the road (the lowest road at a crossing)."""
        if c.get("warp"):      # (the model does not keep the map's places: the land goes down a little from the road)
            hits = near.within(x, z, 400.0)
            h = road[min(hits)[1]] - 2.0 if hits else sum(road) / n - 6.0
        else:
            h = heights.land(x, z) - base
        # (a cell of the land is a plane between its corners, and each place of a cell is 85 metres or less from
        # its corners. So each corner within 90 metres of the road stays well under the road, and the land does not
        # come through the road between the corners.)
        hits = near.within(x, z, 90.0)
        if hits:
            d, i = min(hits)
            under = min(road[k] for dd, k in hits if dd < d + 6.0) - LAND_UNDER
            return min(h, under + LAND_RISE * max(0.0, d - half_reach[i]))
        return h

    def over_road(k: int) -> bool:
        """True when the road at line point k goes over another part of the road (a bridge)."""
        return any(min(abs(q - k), n - abs(q - k)) > 100 and road[q] < road[k] - 4.0
                   for _, q in near.within(xs[k], zs[k], half_reach[k] * 2 + 4.0))

    def shoulder(k: int, side: int) -> float:
        """The width of the bank beside the barrier at line point k: SHOULDER, or less when another part of the road is near."""
        rx, rz = _right(xs, zs, k)
        most = SHOULDER
        if c.get("open_land"):     # (on the inside of a tight corner, the pieces of a wide bank go over each other)
            bend = max((curve[(k + t) % n] * side for t in range(-12, 13, 2)), default=0.0)
            most = min(SHOULDER, max(6.0, 0.9 / bend - half_reach[k])) if bend > 0 else SHOULDER
        for width in (most, most * 0.6, most * 0.3):
            o = side * (half_reach[k] + width)
            px, pz = xs[k] + rx * o, zs[k] + rz * o
            if all(dd > half_reach[q] + 3.0 for dd, q in near.within(px, pz, 40.0) if min(abs(q - k), n - abs(q - k)) > 60):
                return width
        return 0.0

    # the corners of the cells of the land (part 3), and its height in a cell between them
    cell = 60.0
    nx_, nz_ = int((box[1] - box[0]) / cell) + 1, int((box[3] - box[2]) / cell) + 1
    gx = [box[0] + (box[1] - box[0]) * i / nx_ for i in range(nx_ + 1)]
    gz = [box[2] + (box[3] - box[2]) * j / nz_ for j in range(nz_ + 1)]
    raw = [[heights.land(x, z) - base for x in gx] for z in gz]
    lh = [[land_height(x, z) for x in gx] for z in gz]

    def surface(x: float, z: float) -> float:
        fx, fz = (x - box[0]) / (box[1] - box[0]) * nx_, (z - box[2]) / (box[3] - box[2]) * nz_
        i, j = min(max(int(fx), 0), nx_ - 1), min(max(int(fz), 0), nz_ - 1)
        tx, tz = fx - i, fz - j
        return (lh[j][i] * (1 - tx) + lh[j][i + 1] * tx) * (1 - tz) + (lh[j + 1][i] * (1 - tx) + lh[j + 1][i + 1] * tx) * tz

    # (open_land: the bank ends on the land. With the land over the end of the bank, the view goes below the land.)
    bank_end = surface if c.get("open_land") else land_height
    slot = 0.0 if c.get("open_land") else 0.3            # (metres from the edge of the verge down to the bank: a slot shows the sky)
    # 1. the road, its kerbs and verges, and the barrier at the outer edge
    curve = _curvature(xs, zs)
    verge_name = "verge_pavement" if c["walls"] else "grass"
    for r, (i, j) in enumerate(zip(rows, rows[1:] + rows[:1])):
        sections = []
        for k in (i, j):
            x, z, rx, rz = xs[k], zs[k], *_right(xs, zs, k)
            w = widths[k] / 2
            radius = 1.0 / max(abs(curve[k]), 1e-6)
            inner = 1 if curve[k] > 0 else -1          # the side of the centre of the corner: +1 right, -1 left
            offsets = [-(w + KERB + verges[k]), -(w + KERB), -w, w, w + KERB, w + KERB + verges[k]]
            lane = pit_side(k)
            if lane and lane[0]:                       # the mouth or the exit: no kerb and no verge on the side of the lane
                if pit[0] > 0:
                    offsets[4] = offsets[5] = w
                else:
                    offsets[0] = offsets[1] = -w
            offsets = [o if (o > 0) != (inner > 0) else math.copysign(min(abs(o), 0.8 * radius), o) for o in offsets]
            sections.append([(x + rx * o, road[k], z + rz * o) for o in offsets])
        a, b = sections
        kerb = abs(curve[i]) > 1 / 250.0 or abs(curve[j]) > 1 / 250.0
        stripe = "kerb_red" if r % 2 else "kerb_white"
        trap = [not c["walls"] and beside.gravel(i, side) for side in (-1, 1)]
        green = lambda t: ("gravel" if r % 2 else "gravel_dark") if trap[t] else verge_name if r % 2 or c["walls"] else "grass_dark"
        m.face(green(0), [a[0], a[1], b[1], b[0]])
        m.face(stripe if kerb else "road_line", [a[1], a[2], b[2], b[1]])
        m.face("road" if (r // 3) % 2 else "road_dark", [a[2], a[3], b[3], b[2]])
        if r == 0:      # the start line: a white band of START_BAND metres, a little over the road, a part of the picture only
            t = START_BAND / max(1.0, math.dist((a[2][0], a[2][2]), (b[2][0], b[2][2])))
            lift = lambda p, q: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t + 0.06, p[2] + (q[2] - p[2]) * t)
            m.face("paint_start", [(a[2][0], a[2][1] + 0.06, a[2][2]), (a[3][0], a[3][1] + 0.06, a[3][2]), lift(a[3], b[3]), lift(a[2], b[2])])
        m.face(stripe if kerb else "road_line", [a[3], a[4], b[4], b[3]])
        m.face(green(1), [a[4], a[5], b[5], b[4]])
        # the barrier (a wall on a street circuit) with a skirt under it, and a bank of land from it down to the land
        up = 1.6 if c["walls"] else BARRIER_UP
        wall = ("wall_red" if (r // 6) % 2 else "wall") if c["walls"] else ("barrier_red" if (r // 8) % 2 else "barrier")
        bridge = over_road(i) or over_road(j)
        lanes = (pit_side(i), pit_side(j))
        for k, lane in ((i, lanes[0]), (j, lanes[1])):
            if lane:
                lane_points.append((xs[k] + _right(xs, zs, k)[0] * pit[0] * (lane[1] + lane[2]) / 2,
                                    zs[k] + _right(xs, zs, k)[1] * pit[0] * (lane[1] + lane[2]) / 2, (lane[2] - lane[1]) / 2))
        if lanes[0] and lanes[1]:                      # the lane: road, grass outside the mouth, a barrier at its outer edge
            ring = []
            laned.update((i + t) % n for t in range((j - i) % n + 1))
            for k, lane in ((i, lanes[0]), (j, lanes[1])):
                rx, rz = _right(xs, zs, k)
                ring.append([(xs[k] + rx * pit[0] * o, road[k], zs[k] + rz * pit[0] * o) for o in lane[1:]])
            (a0, a1, a2), (b0, b1, b2) = ring
            m.face("road" if (r // 3) % 2 else "road_dark", [a0, a1, b1, b0])
            m.face("grass", [a1, a2, b2, b1])
            if c.get("open_land"):                     # a floor in the gap at the pit wall, a part of the picture only
                e = 5 if pit[0] > 0 else 0
                m.face("land", [a[e], a0, b0, b[e]])
                foot = [(q[0], min(q[1] - BARRIER_DOWN, surface(q[0], q[2]) - 0.5), q[2]) for q in (a2, b2)]
                rx, rz = _right(xs, zs, i)             # the outer side of the lane, down to the land
                m.face("land", [a2, b2, foot[1], foot[0]], (rx * pit[0], 0.0, rz * pit[0]))
            rx, rz = _right(xs, zs, i)
            m.face("barrier", [(a2[0], a2[1] - BARRIER_DOWN, a2[2]), (b2[0], b2[1] - BARRIER_DOWN, b2[2]), (b2[0], b2[1] + BARRIER_UP, b2[2]),
                               (a2[0], a2[1] + BARRIER_UP, a2[2])], (-rx * pit[0], 0.0, -rz * pit[0]))
        for e, side in ((0, -1), (5, 1)):
            if pit and side == pit[0] and any(lane and lane[0] for lane in lanes):
                continue                               # (no barrier across the mouth and the exit)
            rx, rz = _right(xs, zs, i)
            wide = 0.0 if bridge else min(shoulder(i, side), shoulder(j, side))
            if c.get("open_land") and pit and side == pit[0] and lanes[0] and lanes[1]:
                wide = 0.0                             # (no bank below the pit lane)
            for t in range((j - i) % n + 1):           # (the bank as the model has it, for `cover`)
                bank[side][(i + t) % n] = min(wide, bank[side].get((i + t) % n, wide))
            if bridge:
                low_a, low_b = a[e][1] - 1.5, b[e][1] - 1.5
            elif wide:
                low_a, low_b = a[e][1] - BARRIER_DOWN, b[e][1] - BARRIER_DOWN
            else:
                low_a = min(a[e][1] - BARRIER_DOWN, land_height(a[e][0], a[e][2]) - 0.5)
                low_b = min(b[e][1] - BARRIER_DOWN, land_height(b[e][0], b[e][2]) - 0.5)
            m.face(wall, [(a[e][0], low_a, a[e][2]), (b[e][0], low_b, b[e][2]), (b[e][0], b[e][1] + up, b[e][2]), (a[e][0], a[e][1] + up, a[e][2])],
                   (-rx * side, 0.0, -rz * side))
            if wide:
                ra, rb = _right(xs, zs, i), _right(xs, zs, j)
                # (open_land: the same width as the next piece at their common edge. A step between two pieces shows the sky)
                wa, wb = (shoulder(i, side), shoulder(j, side)) if c.get("open_land") else (wide, wide)
                pa = (a[e][0] + ra[0] * side * wa, 0.0, a[e][2] + ra[1] * side * wa)
                pb = (b[e][0] + rb[0] * side * wb, 0.0, b[e][2] + rb[1] * side * wb)
                pa = (pa[0], min(a[e][1] - 0.3, bank_end(pa[0], pa[2])), pa[2])
                pb = (pb[0], min(b[e][1] - 0.3, bank_end(pb[0], pb[2])), pb[2])
                m.face("land", [(a[e][0], a[e][1] - slot, a[e][2]), (b[e][0], b[e][1] - slot, b[e][2]), pb, pa])
        if tunnel[i]:
            _tunnel_piece(m, a, b, _right(xs, zs, i), r)
    # 2. bridges: the underside of the upper road over a crossing
    for upper, lower in crossings:
        for t in range(-14, 15, 7):
            k0, k1 = (upper + t) % n, (upper + t + 7) % n
            rx0, rz0 = _right(xs, zs, k0)
            rx1, rz1 = _right(xs, zs, k1)
            o0, o1 = half_reach[k0] + 0.3, half_reach[k1] + 0.3
            under = [(xs[k0] - rx0 * o0, road[k0] - 1.5, zs[k0] - rz0 * o0), (xs[k0] + rx0 * o0, road[k0] - 1.5, zs[k0] + rz0 * o0),
                     (xs[k1] + rx1 * o1, road[k1] - 1.5, zs[k1] + rz1 * o1), (xs[k1] - rx1 * o1, road[k1] - 1.5, zs[k1] - rz1 * o1)]
            m.face("bridge", under, (0.0, -1.0, 0.0))
    # 3. the land, as a grid of cells (picture only); the sea where SRTM gives the sea

    def cover(x: float, z: float) -> int:
        """What hides the land at the place (x, z): 2 the road, 1 its verge, its bank or the pit lane, 0 nothing."""
        hits = near.within(x, z, max(half_reach) + SHOULDER)
        if not hits:
            return 0
        d, k = min(hits)
        if d < widths[k] / 2 + KERB:
            return 2
        rx, rz = _right(xs, zs, k)
        side = 1 if (x - xs[k]) * rx + (z - zs[k]) * rz > 0 else -1
        if pit and side == pit[0] and any(pit_side((k + t) % n) for t in (-14, 0, 14)):
            lane = pit_side(k) if k in laned else None
            return int(d < lane[3] - 1.0) if lane else 0        # (the verge ends where the mouth starts)
        return int(d < half_reach[k] + bank[side].get(k, 0.0) - 1.5)

    def open_cell(i: int, j: int, name: str) -> bool:
        """The cell (i, j) of the land in LAND_PARTS x LAND_PARTS parts without the hidden ones. False when no part is hidden."""
        at = lambda u, v: (gx[i] + (gx[i + 1] - gx[i]) * u, gz[j] + (gz[j + 1] - gz[j]) * v)
        tall = lambda u, v: (lh[j][i] * (1 - u) + lh[j][i + 1] * u) * (1 - v) + (lh[j + 1][i] * (1 - u) + lh[j + 1][i + 1] * u) * v

        def over(u: float, v: float, size: float) -> list[int]:
            return [cover(*at(u + size * a, v + size * b)) for a in (0.0, 0.5, 1.0) for b in (0.0, 0.5, 1.0)]

        def rows(u0: float, v0: float, size: float, keep) -> None:
            """The parts of a square of LAND_PARTS x LAND_PARTS parts that `keep` holds, as few faces as possible."""
            left = set(keep)
            while left:
                b, a = min((b, a) for a, b in left)
                e, f = a + 1, b + 1
                while (e, b) in left:
                    e += 1
                while all((p, f) in left for p in range(a, e)):
                    f += 1
                left -= {(p, q) for p in range(a, e) for q in range(b, f)}
                corners = ((a, b), (e, b), (e, f), (a, f))
                m.face(name, [(at(u, v)[0], tall(u, v), at(u, v)[1]) for u, v in ((u0 + size * p, v0 + size * q) for p, q in corners)])

        part = 1.0 / LAND_PARTS
        whole, cut = set(), []
        for b in range(LAND_PARTS):
            for a in range(LAND_PARTS):
                found = over(a * part, b * part, part)
                if min(found):
                    continue                           # (covered)
                if max(found) == 2:
                    cut.append((a, b))                 # (it goes below the road: only its open places stay)
                else:
                    whole.add((a, b))
        if len(whole) == LAND_PARTS * LAND_PARTS:
            return False
        rows(0.0, 0.0, part, whole)
        for a, b in cut:
            small = part / LAND_PARTS
            rows(a * part, b * part, small, {(p, q) for p in range(LAND_PARTS) for q in range(LAND_PARTS)
                                             if not min(over(a * part + p * small, b * part + q * small, small))})
        return True

    for j in range(nz_):
        for i in range(nx_):
            water = sea and max(raw[j][i], raw[j][i + 1], raw[j + 1][i], raw[j + 1][i + 1]) < 1.0 and \
                near.nearest((gx[i] + gx[i + 1]) / 2, (gz[j] + gz[j + 1]) / 2, 30.0) > 30.0
            corner = lambda a, b: (gx[a], (min(lh[b][a], 0.0) if water else lh[b][a]), gz[b])
            name = ("sea" if (i + j) % 2 else "sea_light") if water else ("land" if (i + j) % 2 else "land_light")
            if c.get("open_land") and not water and open_cell(i, j, name):
                continue
            p, q, t, u = corner(i, j), corner(i + 1, j), corner(i + 1, j + 1), corner(i, j + 1)
            if abs(p[1] + t[1] - q[1] - u[1]) > 3.0:     # (a twisted cell on a steep hill: its two halves face different ways)
                for half in ([p, q, t], [p, t, u]) if abs(p[1] - t[1]) < abs(q[1] - u[1]) else ([p, q, u], [q, t, u]):
                    m.face(name, half)
            else:
                m.face(name, [p, q, t, u])

    def free(x: float, z: float, reach: float) -> bool:
        if not (box[0] + 5 < x < box[1] - 5 and box[2] + 5 < z < box[3] - 5):
            return False
        if any(math.hypot(x - lx, z - lz) < half + PIT_VERGE + 3.0 for lx, lz, half in lane_points):
            return False
        if sea and heights.land(x, z) - base < 1.5 and base == 0.0:
            return False
        return near.nearest(x, z, reach) > reach

    # 4. the start: a pit building on the right of the start straight, and stands on the left
    stand_spots = [(-150, 1), (-80, 1), (-10, 1)]
    for along, _ in stand_spots:
        k = along % n
        rx, rz = _right(xs, zs, k)
        d = -(half_reach[k] + 6.0)
        if pit and pit[0] < 0 and pit_side(k):                    # (behind the pit lane)
            d -= PIT_GAP + PIT_LANE + PIT_VERGE + 4.0
        if free(xs[k] + rx * d * 1.6, zs[k] + rz * d * 1.6, half_reach[k] + 4.0):
            _stand(m, xs, zs, k, d, road[k], rng)
    _pit_building(m, xs, zs, road, half_reach, lambda x, z, k: free(x, z, half_reach[k] + 4.0), pit[0] if pit else 1,
                  PIT_GAP + PIT_LANE + PIT_VERGE if pit else 0.0)
    # 5. the objects beside the road: from the map first, then by chance where the map has none
    placed = []

    def clear(x: float, z: float, reach: float) -> bool:
        """True when a circle at (x, z) is free of the road, of the pit lane, of the water and of the objects placed before."""
        if not (box[0] + reach + 5 < x < box[1] - reach - 5 and box[2] + reach + 5 < z < box[3] - reach - 5):
            return False
        if sea and base == 0.0 and heights.land(x, z) - base < 1.5:
            return False
        return all(d > half_reach[q] + reach + 2.0 for d, q in near.within(x, z, reach + max(half_reach) + 3.0)) and \
            all(math.hypot(x - lx, z - lz) > half + PIT_VERGE + reach + 2.0 for lx, lz, half in lane_points) and \
            all(math.hypot(x - px, z - pz) > ps + reach for px, pz, ps in placed)

    real_stands, real_houses = beside.buildings()
    stands = 0
    for f in real_stands:
        k, side, off = f["k"], f["side"], f["off"]
        long = min(90.0, max(18.0, f["long"]))
        rx, rz = _right(xs, zs, k)
        for push in (0.0, 8.0, 18.0):
            d = max(half_reach[k] + 6.0, off - 7.0) + push
            spots = [(xs[k] + rx * side * (d + 7.0) + t * long * -rz, zs[k] + rz * side * (d + 7.0) + t * long * rx) for t in (-0.35, 0.0, 0.35)]
            if all(clear(x, z, 7.5) for x, z in spots) and stands < 45:
                _stand(m, xs, zs, k, side * d, road[k], rng, length=long)
                placed += [(x, z, 8.0 + long * 0.1) for x, z in spots]
                stands += 1
                break
    houses = 0
    for f in real_houses:
        if houses >= (150 if c["walls"] else 90):
            break
        k, side = f["k"], f["side"]
        long, wide_ = min(60.0, f["long"]), min(40.0, f["wide"])
        reach = math.hypot(long, wide_) / 2 * 0.8
        rx, rz = _right(xs, zs, k)
        d = max(half_reach[k] + reach + 4.0, f["off"])
        x, z = xs[k] + rx * side * d, zs[k] + rz * side * d
        if clear(x, z, reach):
            placed.append((x, z, reach))
            _building(m, x, z, long, wide_, f["tall"], land_height(x, z), math.atan2(-rz, rx) + f["turn"], rng)
            houses += 1
    _furniture(m, xs, zs, road, half_reach, curve, clear, placed, c, rng)
    landmark = c.get("landmark")
    if landmark:
        _landmark(m, landmark, line, key, src, beside, xs, zs, road, half_reach, box, clear, placed, land_height, base)
    for k in range(0, n, 3) if stands + houses < 12 else ():
        if rng.random() > 0.08:
            continue
        side = rng.choice((-1, 1))
        rx, rz = _right(xs, zs, k)
        if abs(curve[k]) > 1 / 120.0 and rng.random() < 0.25:
            d = side * (half_reach[k] + 7.0)
            if free(xs[k] + rx * d * 1.5, zs[k] + rz * d * 1.5, half_reach[k] + 4.0):
                _stand(m, xs, zs, k, d, road[k], rng, length=30.0)
            continue
        if rng.random() < c["town"]:
            d = side * (half_reach[k] + rng.uniform(8.0, 70.0) if c["walls"] else half_reach[k] + rng.uniform(30.0, 200.0))
            x, z = xs[k] + rx * d, zs[k] + rz * d
            size = rng.uniform(8.0, 22.0)
            if free(x, z, size * 1.5 + half_reach[k]) and all(math.hypot(x - px, z - pz) > ps + size for px, pz, ps in placed):
                placed.append((x, z, size))
                tall = rng.uniform(14.0, 48.0) if c["walls"] else rng.uniform(6.0, 22.0)
                _building(m, x, z, size, rng.uniform(0.6, 1.0) * size, tall, land_height(x, z), math.atan2(rx, rz), rng)
    trees = 0
    # the woods and the single trees of the map: the budget is the triangles that are left (a tree has 3)
    room_left = max(0, (TRIANGLES - m.triangles() - 40) // 3)
    spots = beside.woods(half_reach, rng) if beside.any_wood else []
    for x, z in spots:
        if trees >= room_left * 0.85:
            break
        if clear(x, z, 2.5):
            _tree(m, x, z, land_height(x, z), rng)
            trees += 1
    for _ in range(int(1500 * c["trees"])):
        if trees >= room_left:
            break
        x, z = rng.uniform(box[0], box[1]), rng.uniform(box[2], box[3])
        if trees < (420 * c["trees"] if not spots else room_left) and free(x, z, 22.0 if not c["walls"] else 14.0) and all(math.hypot(x - px, z - pz) > ps + 4 for px, pz, ps in placed):
            _tree(m, x, z, land_height(x, z), rng)
            trees += 1
    if sea:
        for _ in range(40):
            x, z = rng.uniform(box[0], box[1]), rng.uniform(box[2], box[3])
            if heights.land(x, z) - base < 0.5 and near.nearest(x, z, 35.0) > 35.0 and box[0] + 20 < x < box[1] - 20 and box[2] + 20 < z < box[3] - 20:
                _boat(m, x, z, rng)
    # 6. hills at the edge of the land
    TOP = 0.45 if landmark and landmark[0] == "volcano" else 1.0
    cx, cz = (box[0] + box[1]) / 2, (box[2] + box[3]) / 2
    for k in range(16):
        a0, a1 = 2 * math.pi * k / 16, 2 * math.pi * (k + 1) / 16
        p = [_edge(box, cx, cz, a) for a in (a0, (a0 + a1) / 2, a1)]
        top = (p[1][0] + (cx - p[1][0]) * 0.04, (40.0 + 30.0 * ((k * 7) % 3)) * TOP, p[1][1] + (cz - p[1][1]) * 0.04)
        m.face("mountain" if k % 2 else "mountain_dark", [(p[0][0], 0.0, p[0][1]), (p[2][0], 0.0, p[2][1]), top], (cx - p[1][0], 0.0, cz - p[1][1]))

    # the files
    out.mkdir(parents=True, exist_ok=True)
    used = [k for k in COLOURS if k in m.faces]
    colours = dict(COLOURS, land=c["land"], land_light=tuple(min(1.0, v + 0.04) for v in c["land"]))
    with open(out / "track.mtl", "w") as f:
        f.write(f"# {ATTRIBUTION}\n\n")
        for name in used:
            r, g, b = colours[name]
            f.write(f"newmtl {name}\nKd {r:.3f} {g:.3f} {b:.3f}\n\n")
    with open(out / "track.obj", "w") as f:
        f.write(f"# {c['name'].title()}, made by tools/vr/custom/real_track.py from open data. A unit is a metre.\n# {ATTRIBUTION}\n"
                "mtllib track.mtl\no track\n")
        for x, y, z in m.vertices:
            f.write(f"v {x:.2f} {y:.2f} {-z:.2f}\n")
        for name in used:
            f.write(f"usemtl {name}\n")
            for ids in m.faces[name]:
                f.write("f " + " ".join(str(i) for i in ids) + "\n")
    with open(out / "line.txt", "w") as f:
        f.write("# The centre line of the circuit (OpenStreetMap), x z in metres, in the race direction, from the start line\n"
                f"# {ATTRIBUTION}\n")
        for k in range(0, n, 12):
            f.write(f"{xs[k]:.2f} {-zs[k]:.2f}\n")
    lap = sum(math.hypot(xs[(k + 1) % n] - xs[k], zs[(k + 1) % n] - zs[k]) for k in range(n))
    with open(out / "track.ini", "w") as f:
        f.write(f"# {c['name'].title()} for vr-complete (docs/CUSTOM-TRACKS.md), made by tools/vr/custom/real_track.py\n"
                f"# {ATTRIBUTION}\n"
                f"# The real lap is {line['length']:.0f} metres. The model makes it {lap / scale:.0f} metres in the game.\n"
                f"name = {c['name']}\nhost = {c['host']}\nlevel = {c['level']}\nlaps = {c['laps']}\nscale = {scale:.4f}\n"
                f"checkpoints = {c['checkpoints']}\nsky = {c['sky']}\n" + (f"round = {int(c['round'])}\n" if "round" in c else "") +
                (f"pit = {(pit[1] % lap_length) / lap_length:.4f} {pit[4] / lap_length:.4f} {'left' if pit[0] < 0 else 'right'}\n" if pit else ""))
    report = {"track": key, "triangles": m.triangles(), "materials": len(used), "scale": round(scale, 4),
              "lap_real": round(line["length"]), "lap_game": round(lap / scale), "size_game": (round((box[1] - box[0]) / scale), round((box[3] - box[2]) / scale)),
              "road_game": (round(min(widths) / scale, 1), round(_median(widths) / scale, 1), round(max(widths) / scale, 1)), "stands": stands, "houses": houses, "trees": trees, "crossings": len(crossings), "rows": len(rows), "base_height": round(base, 1),
              "road_heights": (round(min(road), 1), round(max(road), 1))}
    print(f"{out}: {report}")
    return report


def _open_bends(xs, zs, least: float):
    """The closed line with no radius below `least` metres: only the points of a tighter corner and near it move, each toward
    the middle of its neighbours, in small steps. Returns the points one metre apart, and the index of the old point of each."""
    n, source = len(xs), list(range(len(xs)))
    for _ in range(4000):
        n = len(xs)
        tight = [abs(v) > 1.0 / least for v in _curvature(xs, zs)]
        if not any(tight):
            break
        share = [0.0] * n
        for k in range(n):
            if tight[k]:
                for t in range(-24, 25):
                    share[(k + t) % n] = max(share[(k + t) % n], 1.0 - abs(t) / 25.0)
        sx, sz = _smooth_closed(xs, 6), _smooth_closed(zs, 6)
        xs, zs, old = _metre_apart([a + (b - a) * w for a, b, w in zip(xs, sx, share)], [a + (b - a) * w for a, b, w in zip(zs, sz, share)])
        source = [source[i] for i in old]
    else:
        raise SystemExit(f"the line keeps a corner with a radius below {least} metres")
    return xs, zs, source


def _metre_apart(px, pz):
    """The closed line px, pz with its points one metre apart, and the index of the old point of each new one."""
    n, out_x, out_z, source, left = len(px), [], [], [], 0.0
    for i in range(n):
        dx, dz = px[(i + 1) % n] - px[i], pz[(i + 1) % n] - pz[i]
        d = math.hypot(dx, dz)
        while left < d:
            out_x.append(px[i] + dx * left / d)
            out_z.append(pz[i] + dz * left / d)
            source.append(i)
            left += 1.0
        left -= d
    return out_x, out_z, source


def _warp(xs, zs, most: float, start_long=None, bend_least: float = 0.0):
    """A shorter line with the same corners in the same order: each piece of the line keeps its direction, and its length gets a
    factor. A corner gets CORNER, and a straight gets less, as far as the line needs to fit in `most` metres. The two sums of
    the pieces must stay zero, or the line does not close: the least change of the factors that does this (least squares).
    `start_long`, `bend_least`: the settings of CIRCUITS.
    Returns the new points, one metre apart, and the index of the old point for each one."""
    n, piece, corner = len(xs), 20, 0.72
    curve = _smooth_closed([abs(v) for v in _curvature(xs, zs, 10)], 30)
    starts = list(range(0, n, piece))
    vec = [(xs[(min(i + piece, n)) % n] - xs[i], zs[(min(i + piece, n)) % n] - zs[i]) for i in starts]
    bend = [min(1.0, max(curve[i:i + piece]) * 260.0) if WARP_START < i < n - WARP_START else 1.0 for i in starts]
    best = None
    for low in [0.60 - 0.02 * t for t in range(26)]:
        want = [low + (corner - low) * b for b in bend]
        if start_long:
            want = [start_long[2] if start_long[0] <= (i if i < n / 2 else i - n) < start_long[1] else w for i, w in zip(starts, want)]
        # f = want + a * vx + b * vz, with sum(f * v) = 0
        xx = sum(v[0] * v[0] for v in vec); xz = sum(v[0] * v[1] for v in vec); zz = sum(v[1] * v[1] for v in vec)
        gx = -sum(w * v[0] for w, v in zip(want, vec)); gz = -sum(w * v[1] for w, v in zip(want, vec))
        det = xx * zz - xz * xz
        a, b = (gx * zz - gz * xz) / det, (gz * xx - gx * xz) / det
        f = [max(0.08, w + a * v[0] + b * v[1]) for w, v in zip(want, vec)]
        f = _smooth_closed(f, 2)
        px, pz = [0.0], [0.0]
        for i in range(n):
            g = f[i // piece]
            px.append(px[-1] + (xs[(i + 1) % n] - xs[i]) * g)
            pz.append(pz[-1] + (zs[(i + 1) % n] - zs[i]) * g)
        ex, ez = px[-1], pz[-1]                            # (the small rest of the smoothing goes along the whole line)
        px = [p - ex * i / n for i, p in enumerate(px)][:-1]
        pz = [p - ez * i / n for i, p in enumerate(pz)][:-1]
        best = px, pz
        if max(max(px) - min(px), max(pz) - min(pz)) <= most:
            break
    out_x, out_z, source = _metre_apart(*best)
    out_x, out_z = _smooth_closed(out_x, 7, 2), _smooth_closed(out_z, 7, 2)
    if bend_least:
        out_x, out_z, old = _open_bends(out_x, out_z, bend_least)
        source = [source[i] for i in old]
    return out_x, out_z, source


class _Beside:
    """The objects of the map beside the road, each one by its nearest line point, its side and its distance from the line. So
    an object keeps its place beside the road where the model is not the map (a wider road, a shorter straight)."""

    def __init__(self, elements, origin, real_xs, real_zs, of_real, xs, zs):
        self.real_xs, self.real_zs, self.of_real, self.xs, self.zs = real_xs, real_zs, of_real, xs, zs
        self.near = Near(real_xs, real_zs)
        self.real_of = [0] * len(xs)
        for i, k in enumerate(of_real):
            self.real_of[min(k, len(xs) - 1)] = i
        for k in range(1, len(xs)):
            self.real_of[k] = self.real_of[k] or self.real_of[k - 1]
        xz = lambda g: [_to_xz(p["lat"], p["lon"], *origin) for p in g if p]
        self.sand, self.wood, self.trees, self.houses, self.ways = [], [], [], [], {}
        for e in elements:
            t = e.get("tags", {})
            if e["type"] == "node":
                if t.get("natural") == "tree":
                    self.trees.append(_to_xz(e["lat"], e["lon"], *origin))
                continue
            rings = [xz(e["geometry"])] if e.get("geometry") else [xz(q["geometry"]) for q in e.get("members", ()) if q.get("role") == "outer" and q.get("geometry")]
            for ring in rings:
                if len(ring) < 3:
                    continue
                area = (min(p[0] for p in ring), max(p[0] for p in ring), min(p[1] for p in ring), max(p[1] for p in ring), ring)
                if t.get("natural") == "sand":
                    self.sand.append(area)
                elif t.get("natural") == "wood" or t.get("landuse") == "forest":
                    self.wood.append(area)
                elif e["type"] == "way" and ("building" in t or t.get("leisure") == "bleachers"):
                    self.houses.append((ring, t))
        self.any_wood = bool(self.wood or self.trees)

    @staticmethod
    def _inside(areas, x: float, z: float) -> bool:
        for x0, x1, z0, z1, ring in areas:
            if x0 <= x <= x1 and z0 <= z <= z1:
                hit = False
                for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
                    if (az > z) != (bz > z) and x < (bx - ax) * (z - az) / (bz - az) + ax:
                        hit = not hit
                if hit:
                    return True
        return False

    def place(self, x: float, z: float):
        """(line point of the model, side, distance from the line, index on the map's line) of a place of the map, or None."""
        hits = self.near.within(x, z, FEATURES_NEAR)
        if not hits:
            return None
        d, i = min(hits)
        rx, rz = _right(self.real_xs, self.real_zs, i)
        side = 1 if (x - self.real_xs[i]) * rx + (z - self.real_zs[i]) * rz > 0 else -1
        return self.of_real[i], side, d, i

    def gravel(self, k: int, side: int) -> bool:
        """True when the map has a gravel trap beside the road at line point k: 12 to 30 metres from the line."""
        if not self.sand:
            return False
        i = self.real_of[k]
        rx, rz = _right(self.real_xs, self.real_zs, i)
        return any(self._inside(self.sand, self.real_xs[i] + rx * side * o, self.real_zs[i] + rz * side * o) for o in (12.0, 18.0, 25.0, 32.0))

    def buildings(self):
        """The grandstands and the other buildings, the nearest first, as rectangles."""
        stands, houses = [], []
        for ring, t in self.houses:
            cx, cz = sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
            at = self.place(cx, cz)
            if not at:
                continue
            # the rectangle along the longest edge of the outline
            edge = max(zip(ring, ring[1:]), key=lambda e: math.dist(*e), default=None)
            if not edge or math.dist(*edge) < 1.0:
                continue
            h = math.atan2(edge[1][0] - edge[0][0], edge[1][1] - edge[0][1])
            u = [p[0] * math.sin(h) + p[1] * math.cos(h) for p in ring]
            v = [p[0] * math.cos(h) - p[1] * math.sin(h) for p in ring]
            long, wide = max(u) - min(u), max(v) - min(v)
            if long * wide < 40.0:
                continue
            k, side, d, i = at
            rx, rz = _right(self.real_xs, self.real_zs, i)
            tall = _number(t.get("height"), 0.0) or 3.3 * _number(t.get("building:levels"), 0.0) or min(16.0, 4.0 + math.sqrt(long * wide) / 5.0)
            f = {"k": k, "side": side, "off": d, "long": long, "wide": wide, "tall": min(tall, 70.0), "turn": h - math.atan2(-rz, rx)}
            (stands if t.get("building") == "grandstand" or t.get("leisure") == "bleachers" else houses).append(f)
        big = lambda f: f["off"] - 0.6 * math.sqrt(f["long"] * f["wide"])
        return sorted(stands, key=lambda f: (-f["long"] // 25, f["off"])), sorted(houses, key=big)

    def woods(self, half_reach, rng):
        """Places for trees in the woods of the map, in turns along the lap, and the single trees of the map."""
        out = []
        for x, z in self.trees:
            at = self.place(x, z)
            if at:
                k, side, d, _ = at
                rx, rz = _right(self.xs, self.zs, k)
                d = max(d, half_reach[k] + 5.0)
                out.append((self.xs[k] + rx * side * d, self.zs[k] + rz * side * d))
        rng.shuffle(out)
        out = out[:120]
        rows = []
        for k in range(0, len(self.xs), 5):
            i = self.real_of[k]
            rr, rn = _right(self.real_xs, self.real_zs, i), _right(self.xs, self.zs, k)
            for side in (-1, 1):
                d = half_reach[k] + 5.0 + 75.0 * rng.random() ** 1.8
                if self._inside(self.wood, self.real_xs[i] + rr[0] * side * (d + 4.0), self.real_zs[i] + rr[1] * side * (d + 4.0)):
                    rows.append((self.xs[k] + rn[0] * side * d, self.zs[k] + rn[1] * side * d))
        rng.shuffle(rows)
        return out + rows


def _panel(m: Model, x, z, heading: float, wide: float, low: float, high: float, name: str) -> None:
    """A flat board with its front toward a driver who comes in the direction `heading`."""
    fx, fz = math.sin(heading), math.cos(heading)
    p, q = (x - fz * wide / 2, z + fx * wide / 2), (x + fz * wide / 2, z - fx * wide / 2)
    face = [(p[0], low, p[1]), (q[0], low, q[1]), (q[0], high, q[1]), (p[0], high, p[1])]
    m.face(name, face, (-fx, 0.0, -fz))
    m.face("board_back", face, (fx, 0.0, fz))


def _furniture(m: Model, xs, zs, road, half_reach, curve, clear, placed, c, rng) -> None:
    """The small objects of a race circuit, all outside the barrier: distance boards before the sharp corners, arrow boards
    on their outside, marshal posts, and billboards along the straights."""
    n = len(xs)
    way = lambda k: math.atan2(xs[(k + 4) % n] - xs[k - 4], zs[(k + 4) % n] - zs[k - 4])

    def at(k, side, out):
        rx, rz = _right(xs, zs, k)
        return xs[k] + rx * side * (half_reach[k] + out), zs[k] + rz * side * (half_reach[k] + out)

    sharp = [abs(v) > 1 / 75.0 for v in _smooth_closed(curve, 8)]
    corners, k = [], 0
    while k < n:
        if sharp[k]:
            a = k
            while k < n and (sharp[k] or any(sharp[(k + t) % n] for t in range(1, 25))):
                k += 1
            corners.append((a, k))
        k += 1
    for a, b in corners:
        turn = sum(curve[i % n] for i in range(a, b))
        outside = -1 if turn > 0 else 1
        if not any(any(sharp[(a - t) % n] for t in range(20, 60)) for _ in (0,)):
            for back, name in ((150, "board_white"), (100, "board_yellow"), (50, "board_red")):
                x, z = at((a - back) % n, outside, 3.2)
                if clear(x, z, 0.8):
                    _panel(m, x, z, way((a - back) % n), 2.4, road[(a - back) % n] + 0.8, road[(a - back) % n] + 4.0, name)
        middle = (a + b) // 2 % n
        if abs(turn) > 0.8:
            for t in range(-2, 3):
                k2 = (middle + t * 6) % n
                x, z = at(k2, outside, 3.0)
                if clear(x, z, 0.8):
                    rx, rz = _right(xs, zs, k2)
                    _panel(m, x, z, math.atan2(rx * outside, rz * outside), 5.0, road[k2] + 1.2, road[k2] + 3.4, "board_red" if t % 2 else "board_white")
    names = ("board_blue", "board_red", "board_yellow", "board_green", "board_white", "board_orange")
    for number, k in enumerate(range(120, n - 60, 170)):
        side = 1 if number % 2 else -1
        if number % 3 == 0:                                # a marshal post
            x, z = at(k, side, 5.5)
            if clear(x, z, 2.5):
                placed.append((x, z, 3.0))
                _box(m, _rect(x, z, 3.6, 3.0, way(k)), road[k] - 2.0, road[k] + 3.4, "board_orange", "board_white")
        elif abs(curve[k]) < 1 / 300.0 and not c["walls"]:   # a billboard: a coloured panel on a white one, turned toward the driver
            x, z = at(k, side, 9.0)
            if clear(x, z, 6.0):
                placed.append((x, z, 7.0))
                h, g = way(k) - side * 0.45, road[k]
                _panel(m, x, z, h, 13.0, g + 2.2, g + 7.4, names[rng.randrange(len(names))])
                _panel(m, x, z, h, 0.7, g - 3.0, g + 2.2, "post")


def _landmark(m: Model, landmark, line, key, src, beside, xs, zs, road, half_reach, box, clear, placed, land_height, base) -> None:
    kind, where = landmark
    n = len(xs)
    if kind == "arch":                                     # a bridge for people in the shape of a tyre, over the road
        way = next(e for e in json.loads((src / f"{key}-relation.json").read_text())["elements"] if e["id"] == where)
        end = way["geometry"][-1]
        k = (beside.place(*_to_xz(end["lat"], end["lon"], *line["origin"]))[0] + 40) % n
        rx, rz = _right(xs, zs, k)
        fx, fz = -rz, rx
        reach, g = half_reach[k] + 5.0, road[k]
        ring = lambda size, t: (reach * size * math.cos(t), (reach * 0.62) * size * math.sin(t))
        steps = [math.pi * i / 10 for i in range(11)]
        for t0, t1 in zip(steps, steps[1:]):
            (a0, h0), (a1, h1) = ring(1.0, t0), ring(1.0, t1)
            (c0, j0), (c1, j1) = ring(1.28, t0), ring(1.28, t1)
            spot = lambda a, h, d: (xs[k] + rx * a + fx * d, g - 1.0 + h, zs[k] + rz * a + fz * d)
            for d, face in ((-3.0, -1.0), (3.0, 1.0)):
                m.face("board_yellow", [spot(a0, h0, d), spot(a1, h1, d), spot(c1, j1, d), spot(c0, j0, d)], (fx * face, 0.0, fz * face))
            m.face("post", [spot(a0, h0, -3.0), spot(a1, h1, -3.0), spot(a1, h1, 3.0), spot(a0, h0, 3.0)], (-rx * (a0 + a1), -(h0 + h1), -rz * (a0 + a1)))
            m.face("board_yellow", [spot(c0, j0, -3.0), spot(c1, j1, -3.0), spot(c1, j1, 3.0), spot(c0, j0, 3.0)], (rx * (a0 + a1), h0 + h1, rz * (a0 + a1)))
        return
    x, z = _to_xz(*where, *line["origin"])
    if kind == "volcano":                                  # far away: a wide cone on the edge of the land, in its real direction
        cx, cz = (box[0] + box[1]) / 2, (box[2] + box[3]) / 2
        a = math.atan2(z - cz, x - cx)
        ex, ez = _edge(box, cx, cz, a)
        sx, sz = -math.sin(a), math.cos(a)
        ex, ez = ex + (cx - ex) * 0.03, ez + (cz - ez) * 0.03
        lay = lambda s, h: (ex + sx * s, h, ez + sz * s)
        m.face("volcano", [lay(-760.0, -10.0), lay(760.0, -10.0), lay(190.0, 215.0), lay(-190.0, 215.0)], (cx - ex, 0.0, cz - ez))
        m.face("snow", [lay(-190.0, 215.0), lay(190.0, 215.0), lay(48.0, 300.0), lay(-48.0, 300.0)], (cx - ex, 0.0, cz - ez))
        return
    at = beside.place(x, z)
    if at:                                                 # (the place beside the road, clear of the wider road)
        k, side, d, _ = at
        rx, rz = _right(xs, zs, k)
        for push in range(0, 90, 10):
            d2 = max(d, half_reach[k] + 26.0) + push
            x, z = xs[k] + rx * side * d2, zs[k] + rz * side * d2
            if clear(x, z, 20.0):
                break
        else:
            return
    elif not clear(x, z, 20.0):
        return
    g = land_height(x, z)
    placed.append((x, z, 22.0))
    if kind == "tower":                                    # a lookout tower with a red veil of tubes behind it
        _box(m, _rect(x, z, 7.0, 7.0, 0.4), g - 2.0, g + 66.0, "building_white", "roof_flat")
        _box(m, _rect(x, z, 15.0, 15.0, 0.4), g + 66.0, g + 71.0, "building_glass", "roof_flat")
        for t in range(-2, 3):
            _box(m, _rect(x + t * 3.2, z - 9.0 - abs(t), 1.2, 1.2, 0.4), g - 2.0, g + 74.0 - 9.0 * abs(t), "board_red", "board_red")
    elif kind == "wheel":                                  # a big wheel
        r, h = 24.0, 29.0
        q = [(x + r * math.cos(2 * math.pi * i / 16), g + h + r * math.sin(2 * math.pi * i / 16)) for i in range(16)]
        w = [(x + (r - 2.2) * math.cos(2 * math.pi * i / 16), g + h + (r - 2.2) * math.sin(2 * math.pi * i / 16)) for i in range(16)]
        for i in range(16):
            j = (i + 1) % 16
            for toward in (-1.0, 1.0):
                m.face("board_red" if i % 2 else "board_white", [(*q[i], z), (*q[j], z), (*w[j], z), (*w[i], z)], (0.0, 0.0, toward))
                if i % 2 == 0:
                    m.face("post", [(x - 0.3, g + h, z), (x + 0.3, g + h, z), (w[i][0] + 0.3, w[i][1], z), (w[i][0] - 0.3, w[i][1], z)], (0.0, 0.0, toward))
            if i % 2:
                _box(m, _rect(q[i][0], z, 3.0, 3.0, 0.0), q[i][1] - 3.4, q[i][1] - 0.4, BUILDINGS[i // 2 % 5], "board_white")
        for t in (-1, 1):
            for toward in (-1.0, 1.0):
                m.face("post", [(x + t * 13.0 - 1, g - 2.0, z + 1), (x + t * 13.0 + 1, g - 2.0, z + 1), (x + 0.8, g + h, z + 1), (x - 0.8, g + h, z + 1)], (0.0, 0.0, toward))


# Two parts of a circuit that come near each other (the two sides of a hairpin, two straights side by side): the verge
# of one part must not lie on the road of the other part, or the ground of the cars has two kinds there.
APART = 3.0                        # metres between the outer edges of the verges of two such parts
VERGE_LEAST = 2.0                  # metres: the verge gets narrower down to this, then the road gets narrower
TAPER = 0.25                       # a width that is less for a near part changes by this much for each metre of line
BRIDGE_REACH = 250                 # line points: near a crossing, the upper and the lower road do not touch


def _room(xs, zs, crossings, real, wide, verge: float, near: "Near") -> tuple[list[float], list[float]]:
    """The width of the road and of the verge at each line point. `wide`: the widths that the road gets where no other
    part of the circuit is near. `real`: the real widths, which the road keeps at least. A point of another part is a
    line point that is near in the model and much farther along the line (more than 1.4 times the distance and 10
    metres), and not the other road at a crossing (`crossings`: pairs of line points, as `_crossings` gives them)."""
    n = len(xs)
    along = lambda a, b: min(abs(a - b), n - abs(a - b))
    bridge = lambda a, b: any(along(a, u) < BRIDGE_REACH and along(b, v) < BRIDGE_REACH for p in crossings for u, v in (p, p[::-1]))
    room = [1e9] * n                   # the reach at each side of the line (half the road, the kerb, the verge) at most
    for k in range(n):
        for d, q in near.within(xs[k], zs[k], wide[k] + 2 * (KERB + verge) + APART):
            if along(q, k) > 1.4 * d + 10 and not bridge(k, q):
                room[k] = min(room[k], (d - APART) / 2)
    reach = int(max(wide) / TAPER)
    for k in [k for k in range(n) if room[k] < 1e9]:
        for j in range(-reach, reach + 1):
            q = (k + j) % n
            room[q] = min(room[q], room[k] + TAPER * abs(j))
    verges = [max(min(verge, VERGE_LEAST), min(verge, room[k] - wide[k] / 2 - KERB)) for k in range(n)]
    widths = [max(real[k], min(wide[k], 2 * (room[k] - KERB - verges[k]))) for k in range(n)]
    return widths, verges


def _median(values: list[float]) -> float:
    v = sorted(values)
    return (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2


def _right(xs, zs, k: int) -> tuple[float, float]:
    n = len(xs)
    dx, dz = xs[(k + 2) % n] - xs[k - 2], zs[(k + 2) % n] - zs[k - 2]
    d = math.hypot(dx, dz) or 1.0
    return dz / d, -dx / d


def _curvature(xs, zs, reach: int = 6) -> list[float]:
    """The curvature at each line point (1 / radius): above 0 for a corner to the right."""
    n = len(xs)
    out = []
    for k in range(n):
        h0 = math.atan2(xs[k] - xs[k - reach], zs[k] - zs[k - reach])
        h1 = math.atan2(xs[(k + reach) % n] - xs[k], zs[(k + reach) % n] - zs[k])
        turn = (h1 - h0 + math.pi) % (2 * math.pi) - math.pi
        out.append(turn / reach)
    return out


def _rows(xs, zs, spacing: float = 1.0) -> list[int]:
    """The line points that get a cross section of the road: each 12 metres on a straight, closer in a corner, times `spacing`."""
    n = len(xs)
    curve = _curvature(xs, zs)
    rows, run, turn = [0], 0.0, 0.0
    for k in range(1, n - 3):
        run += 1.0
        turn += abs(curve[k])
        if run >= 12.0 * spacing or (run >= 3.0 and turn >= math.radians(9.0 * spacing)):
            rows.append(k)
            run, turn = 0.0, 0.0
    return rows


def _crossings(xs, zs, levels) -> list[tuple[int, int]]:
    """The places where the line crosses itself: (the index on the upper road, the index on the lower road). The upper
    road is the one that OpenStreetMap marks as a bridge (layer 1), else the second one."""
    n, cell, cells, out = len(xs), 30.0, {}, []
    for k in range(0, n, 2):
        cells.setdefault((int(xs[k] // cell), int(zs[k] // cell)), []).append(k)
    seen = set()
    for (ci, cj), group in cells.items():
        for k in group:
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    for q in cells.get((ci + di, cj + dj), ()):
                        if q <= k or min(q - k, n - q + k) < 300:
                            continue
                        hit = _segments_cross((xs[k], zs[k]), (xs[(k + 2) % n], zs[(k + 2) % n]), (xs[q], zs[q]), (xs[(q + 2) % n], zs[(q + 2) % n]))
                        if hit and not any(abs(k - a) < 100 and abs(q - b) < 100 for a, b in seen):
                            seen.add((k, q))
                            lk = max(levels[(k + t) % n] for t in range(-80, 81))
                            lq = max(levels[(q + t) % n] for t in range(-80, 81))
                            out.append((k, q) if lk > lq else (q, k))
    return out


def _segments_cross(a, b, c, d) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _edge(box, cx, cz, angle) -> tuple[float, float]:
    """The point of the edge of `box` in the direction `angle` from (cx, cz)."""
    dx, dz = math.cos(angle), math.sin(angle)
    t = min(((box[1] if dx > 0 else box[0]) - cx) / dx if abs(dx) > 1e-9 else 1e9,
            ((box[3] if dz > 0 else box[2]) - cz) / dz if abs(dz) > 1e-9 else 1e9)
    return cx + dx * t, cz + dz * t


def _tunnel_piece(m: Model, a, b, right, r: int) -> None:
    """A piece of a tunnel over the road between the sections a and b: walls and a ceiling inside, and outside a roof and two
    side walls. The builder draws each face from its front only (report 26), so without the outside walls a driver near the
    tunnel saw into it: the inside of the far wall through the back of the near wall."""
    rx, rz = right
    up = TUNNEL_HEIGHT
    la, lb, ra, rb = a[1], b[1], a[4], b[4]
    top = lambda p, h: (p[0], p[1] + h, p[2])
    m.face("tunnel", [la, lb, top(lb, up), top(la, up)], (rx, 0.0, rz))
    m.face("tunnel", [ra, rb, top(rb, up), top(ra, up)], (-rx, 0.0, -rz))
    m.face("tunnel_light" if r % 4 == 0 else "tunnel", [top(la, up), top(ra, up), top(rb, up), top(lb, up)], (0.0, -1.0, 0.0))
    m.face("roof_flat", [top(a[0], up + 1), top(a[5], up + 1), top(b[5], up + 1), top(b[0], up + 1)], (0.0, 1.0, 0.0))
    for e, side in ((0, -1.0), (5, 1.0)):
        low_a, low_b = (a[e][0], a[e][1] - 1.5, a[e][2]), (b[e][0], b[e][1] - 1.5, b[e][2])
        m.face("tunnel_shell", [low_a, low_b, top(b[e], up + 1), top(a[e], up + 1)], (rx * side, 0.0, rz * side))


def _box(m: Model, corners, y0: float, y1: float, wall: str, roof: str) -> None:
    cx, cz = sum(p[0] for p in corners) / 4, sum(p[1] for p in corners) / 4
    for k in range(4):
        p, q = corners[k], corners[(k + 1) % 4]
        mx, mz = (p[0] + q[0]) / 2 - cx, (p[1] + q[1]) / 2 - cz
        m.face(wall, [(p[0], y0, p[1]), (q[0], y0, q[1]), (q[0], y1, q[1]), (p[0], y1, p[1])], (mx, 0.0, mz))
    m.face(roof, [(p[0], y1, p[1]) for p in corners])


def _rect(x: float, z: float, along: float, across: float, heading: float):
    """The corners of a rectangle with its middle at (x, z), `along` long in the direction `heading` (radians from north)."""
    fx, fz = math.sin(heading), math.cos(heading)
    rx, rz = fz, -fx
    return [(x + fx * a * along / 2 + rx * s * across / 2, z + fz * a * along / 2 + rz * s * across / 2) for a, s in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _building(m: Model, x, z, along, across, tall, ground, heading, rng) -> None:
    wall = rng.choice(BUILDINGS)
    roof = "roof_flat" if tall > 14 or rng.random() < 0.5 else "roof"
    _box(m, _rect(x, z, along, across, heading), ground - 2.0, ground + tall, wall, roof)


def _tree(m: Model, x, z, ground, rng) -> None:
    tall = rng.uniform(7.0, 14.0)
    reach = tall * rng.uniform(0.22, 0.32)
    name = rng.choice(("tree", "tree_dark", "tree_light"))
    turn = rng.uniform(0, 2 * math.pi)
    base = [(x + reach * math.cos(turn + a), ground + 1.2, z + reach * math.sin(turn + a)) for a in (0.0, 2.094, 4.189)]
    tip = (x, ground + tall, z)
    for k in range(3):
        p, q = base[k], base[(k + 1) % 3]
        m.face(name, [p, q, tip], ((p[0] + q[0]) / 2 - x, 0.3, (p[2] + q[2]) / 2 - z))


def _boat(m: Model, x, z, rng) -> None:
    long = rng.uniform(12.0, 40.0)
    _box(m, _rect(x, z, long, long * 0.3, rng.uniform(0, math.pi)), -0.5, 2.0 + long * 0.08, "boat", "boat")


def _stand(m: Model, xs, zs, k: int, d: float, ground: float, rng, length: float = 60.0) -> None:
    """A grandstand beside the line point k, `d` metres to the right (to the left when d < 0), its seats toward the road."""
    n = len(xs)
    rx, rz = _right(xs, zs, k)
    heading = math.atan2(xs[(k + 4) % n] - xs[k - 4], zs[(k + 4) % n] - zs[k - 4])
    side = 1 if d > 0 else -1
    deep, tall = 14.0, 10.0
    front = (xs[k] + rx * d, zs[k] + rz * d)
    back = (front[0] + rx * side * deep, front[1] + rz * side * deep)
    fx, fz = math.sin(heading) * length / 2, math.cos(heading) * length / 2
    f0, f1 = (front[0] - fx, ground + 1.0, front[1] - fz), (front[0] + fx, ground + 1.0, front[1] + fz)
    b0, b1 = (back[0] - fx, ground + tall, back[1] - fz), (back[0] + fx, ground + tall, back[1] + fz)
    g0, g1 = (back[0] - fx, ground - 2.0, back[1] - fz), (back[0] + fx, ground - 2.0, back[1] + fz)
    seats = rng.choice(("stand_seats", "stand_seats_red"))
    m.face(seats, [f0, f1, b1, b0], (-rx * side, 1.0, -rz * side))
    up = lambda p: (p[0], p[1] + 4.0, p[2])                 # (the back wall goes up to the roof, and holds it)
    m.face("stand", [g0, g1, up(b1), up(b0)], (rx * side, 0.0, rz * side))
    m.face("stand", [b0, b1, up(b1), up(b0)], (-rx * side, 0.0, -rz * side))
    m.face("stand", [(f0[0], ground - 2.0, f0[2]), f0, b0, g0], (-fx, 0.0, -fz))
    m.face("stand", [(f1[0], ground - 2.0, f1[2]), f1, b1, g1], (fx, 0.0, fz))
    m.face("stand", [(f0[0], ground - 2.0, f0[2]), (f1[0], ground - 2.0, f1[2]), f1, f0], (-rx * side, 0.0, -rz * side))
    roof = [(b0[0], b0[1] + 4, b0[2]), (b1[0], b1[1] + 4, b1[2]),
            (b1[0] - rx * side * deep * 0.9, b1[1] + 4, b1[2] - rz * side * deep * 0.9), (b0[0] - rx * side * deep * 0.9, b0[1] + 4, b0[2] - rz * side * deep * 0.9)]
    m.face("stand_roof", roof, (0.0, 1.0, 0.0))
    m.face("stand_roof", roof, (0.0, -1.0, 0.0))


def _pit_building(m: Model, xs, zs, road, half_reach, free, side: int = 1, behind: float = 0.0) -> None:
    """A long low pit building on the start straight, from 60 metres before the line to 200 after it, on the right (side 1)
    or on the left (side -1), `behind` metres farther out (behind the pit lane). The building is a part of the picture only:
    the check `free` is for the land at its corners."""
    n = len(xs)
    for a in range(-60, 200, 40):
        k0, k1 = a % n, (a + 40) % n
        r0, r1 = _right(xs, zs, k0), _right(xs, zs, k1)
        r0, r1 = (r0[0] * side, r0[1] * side), (r1[0] * side, r1[1] * side)
        d0, d1 = half_reach[k0] + 9.0 + behind, half_reach[k1] + 9.0 + behind
        corners = [(xs[k0] + r0[0] * d0, zs[k0] + r0[1] * d0), (xs[k1] + r1[0] * d1, zs[k1] + r1[1] * d1),
                   (xs[k1] + r1[0] * (d1 + 14), zs[k1] + r1[1] * (d1 + 14)), (xs[k0] + r0[0] * (d0 + 14), zs[k0] + r0[1] * (d0 + 14))]
        if not all(free(x, z, k) for (x, z), k in zip(corners, (k0, k1, k1, k0))):
            continue
        _box(m, corners, min(road[k0], road[k1]) - 2.0, max(road[k0], road[k1]) + 7.0, "pit_building", "roof_flat")


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("fetch", "make", "all"):
        print(__doc__)
        return 2
    default_src = Path(os.environ.get("VR_TRACKS_SRC", "/home/pc/vr-sets/tracks-src"))
    if argv[0] == "fetch":
        fetch(argv[1], Path(argv[2]) if len(argv) > 2 else default_src)
    elif argv[0] == "make":
        # (KEY=VALUE after the folders: a value of CIRCUITS for this folder only, for a test. Example: grow=1.2 round=40)
        rest = [a for a in argv[3:] if "=" not in a]
        overrides = {k: (v if k in ("name", "host", "level", "checkpoints", "sky") else float(v)) for k, v in (a.split("=", 1) for a in argv[3:] if "=" in a)}
        make(argv[1], Path(argv[2]), Path(rest[0]) if rest else default_src, overrides)
    else:
        src = Path(argv[2]) if len(argv) > 2 else default_src
        for number, key in enumerate(CIRCUITS, 1):
            make(key, Path(argv[1]) / f"{number:02d}-{key}", src)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
