"""vr-complete (GitHub issue 12): the way of the other drivers along their road lines, and lines that keep them off the walls.

The game steers another driver with a simple rule (boot 0xfec69d to 0xfecec4, `src/games/vr/opponent.cpp`, formats §15). Each logic
frame the car takes the point two after its cursor as its target, and turns by the angle to the target divided by the number of
frames to it. So a car cuts each bend, by up to 8 units at a corner of 90 degrees, and it gets back to its line some points later.
The lines of a converted course are the centreline moved sideways, with no regard to this. On the 32X courses the road has sharp
corners between walls: with the player's car parked, 20 cars a lap hit a wall on Highland and 16 on Sand Park, against 0, 2
and 9 on the three arcade courses. The 32X game has no such crashes.

`lap` drives cars along the lines with that rule, all lines and paces at the same time. `fit_lines` moves the points of the
lines sideways until no car of `lap` comes near a wall."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from vrtools.convert.road import RoadTables

PACES = (1.736, 2.0, 2.26, 2.5, 2.786)   # units a logic frame: the base paces of the game's 15 drivers lie in this range (1.736 to 2.786)
BEND_FREE, BEND_COST, BEND_PACE = 0x1000, 6.7e-5, 2.847   # the pace in a bend: BEND_PACE - BEND_COST * (4 * the turn - BEND_FREE)
TURN = 0x4000                            # one full turn in the heading unit of a line point
FASTER, SLOWER = 0.010, 0.025            # units a logic frame, each frame: measured in races on Highland and Sand Park
AHEAD, BEND_AHEAD = 2, 8                 # line points: from the cursor to the target, from the target to the point that sets the pace
HIT, CLEAR = 1.0, 2.5                    # units from the middle of a car to a wall: nearer than HIT is a contact, CLEAR is wanted
LEVEL = 6.0                              # a wall farther than this above or below the road does not count
REACH = 40.0                             # ... or farther than this from the middle of the road
NEARBY = 5                               # road points: the tarmac that a car can stand on is credited this near to its own point
LAP, SETTLE = 1.1, 60                    # the laps that `lap` drives, and its first frames, which do not count (the last part of the lap is there again)
ROUNDS, GAIN, LESS = 12, 0.6, 0.85       # `fit_lines`: the most rounds, the part of the error that the first one takes back, and the next ones
LEAD, TAIL, TAPER = 20, 12, 6            # road points before and after a near wall where a line moves, and how it starts and ends
SMOOTH = ((-2, 1), (-1, 2), (0, 3), (1, 2), (2, 1))       # the weights of the points around a point, for its error
MOST = 12.0                              # units: the most that a point of a line moves


def _padded(groups: list[list[int]], quads: np.ndarray) -> np.ndarray:
    """(groups, the most quads in one, 4, 2): the corners of the quads of each group, the rest far away."""
    out = np.full((len(groups), max(1, max(map(len, groups), default=1)), 4, 2), 1e6)
    for k, g in enumerate(groups):
        if g:
            out[k, :len(g)] = quads[g]
    return out


def _inside(quads: np.ndarray, p: np.ndarray) -> np.ndarray:
    """For each car (its own `quads`, its place `p`): which of its quads hold it (a quad with no area holds nothing)."""
    e = np.roll(quads, -1, 2) - quads
    d = p[:, None, None, :] - quads
    s = e[..., 0] * d[..., 1] - e[..., 1] * d[..., 0]
    return (s <= 1e-9).all(-1) ^ (s >= -1e-9).all(-1)


class Course:
    """The road, the walls and the line points of a course, by road point, for `drive`. `quads`: the tarmac (segment k = quad k),
    `walls`: the wall quads, `heights`: of each road point."""

    def __init__(self, tables: RoadTables, quads: list, walls: list, heights):
        centre = tables.lines[0]
        self.n = n = len(centre)
        self.middle = np.array([(p.x, p.z) for p in centre])
        way = np.roll(self.middle, -1, 0) - np.roll(self.middle, 1, 0)
        way /= np.maximum(np.hypot(*way.T), 1e-9)[:, None]
        self.right = np.stack([way[:, 1], -way[:, 0]], 1)
        self.heading = np.array([((p.heading >> 16) ^ 0x8000) - 0x8000 for p in centre])
        self.credit = np.array([s.road_point for s in tables.segments])
        self.gate = self.credit[[p.link >> 16 for p in centre]]
        flat = np.array([[(c[0], c[2]) for c in q.corners] for q in quads])
        near = [[] for _ in range(n)]
        for k, c in enumerate(self.credit):                     # the tarmac that a car near a road point can stand on
            for j in range(-NEARBY, NEARBY + 1):
                near[(int(c) + j) % n].append(k)
        self.tarmac, self.tarmac_id = _padded(near, flat), np.full((n, max(map(len, near))), -1)
        for k, g in enumerate(near):
            self.tarmac_id[k, :len(g)] = g
        solid = np.array([[(c[0], c[2]) for c in q.corners] for q in walls]).reshape(-1, 4, 2)
        level = np.array([q.centre[1] for q in walls])
        beside = []
        for k in range(n):
            a = solid - self.middle[k]
            e = np.roll(a, -1, 1) - a
            t = np.clip(-(a * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-9), 0, 1)
            gap = np.hypot(*np.moveaxis(a + e * t[..., None], -1, 0)).min(1) if len(solid) else np.zeros(0)
            beside.append(np.flatnonzero((gap < REACH) & (abs(level - heights[k]) < LEVEL)).tolist())
        self.walls = _padded(beside, solid)

    def room(self, at: np.ndarray, p: np.ndarray) -> np.ndarray:
        """The distance from each car (at road point `at`, place `p`) to the nearest wall, less than 0 in a wall."""
        w = self.walls[at]
        e = np.roll(w, -1, 2) - w
        d = p[:, None, None, :] - w
        t = np.clip((d * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-9), 0, 1)
        gap = np.hypot(*np.moveaxis(d - e * t[..., None], -1, 0)).reshape(len(p), -1).min(1)
        return np.where(_inside(w, p).any(1), -gap, gap)


class Cars:
    """A car for each line of `lines` and each of PACES, from the first point of its line."""

    def __init__(self, lines: np.ndarray):
        self.lines = lines
        self.line = np.repeat(np.arange(len(lines)), len(PACES))
        self.pace = np.tile(np.array(PACES), len(lines))
        self.cursor = np.zeros(len(self.line), int)             # the line point of the car (the cursor of the game)
        self.point = np.zeros(len(self.line), int)              # the road point of the tarmac under it
        self.at = np.zeros(len(self.line), int)                 # the road point nearest to it
        self.place = lines[self.line, 0].copy()
        way = lines[self.line, 1] - self.place
        self.yaw, self.speed = np.arctan2(way[:, 0], way[:, 1]), np.ones(len(self.line))

    def step(self, course: Course) -> None:
        """One logic frame."""
        n = course.n
        on = _inside(course.tarmac[self.at], self.place)
        last = on.shape[1] - 1 - on[:, ::-1].argmax(1)          # (the last quad under the car, as the game takes it)
        self.point = np.where(on.any(1), course.credit[course.tarmac_id[self.at, last]], self.point)
        ahead = (course.gate[self.cursor] - self.point + n // 2) % n - n // 2
        self.cursor = np.where(ahead <= 0, (self.cursor + 1) % n, self.cursor)
        target = (self.cursor + AHEAD) % n
        turn = (course.heading[(target + BEND_AHEAD) % n] - course.heading[target] + TURN // 2) % TURN - TURN // 2
        over = 4 * abs(turn) - BEND_FREE
        pace = np.where(over > 0, np.minimum(self.pace, BEND_PACE - BEND_COST * over), self.pace)
        self.speed = self.speed + np.clip(pace - self.speed, -SLOWER, FASTER)
        to = self.lines[self.line, target] - self.place
        frames = np.maximum(np.round(np.hypot(*to.T) / self.speed), 1.0)
        self.yaw = self.yaw + ((np.arctan2(to[:, 0], to[:, 1]) - self.yaw + math.pi) % (2 * math.pi) - math.pi) / frames
        self.place = self.place + self.speed[:, None] * np.stack([np.sin(self.yaw), np.cos(self.yaw)], 1)
        around = (self.at[:, None] + np.arange(-2, 4)) % n
        self.at = around[np.arange(len(around)), ((self.place[:, None] - course.middle[around]) ** 2).sum(-1).argmin(1)]


def lap(course: Course, lines: np.ndarray):
    """A lap of every car. Returns (way, near): `way` is the mean distance of the cars of each line from the middle of the road,
    right positive, at each road point (NaN where none was seen), and `near` is {(line, index in PACES, road point // 8): (its least
    distance to a wall, that road point)} of the cars nearer than CLEAR to a wall. A car that does not finish the lap (it lost the
    road) is in `near` as a contact, at the last road point that it had, with road point // 8 = -1."""
    n, m, cars, near = course.n, len(lines), Cars(lines), {}
    total, seen, done = np.zeros((m, n)), np.zeros((m, n)), np.zeros(len(lines) * len(PACES), int)
    for frame in range(int(LAP * n * 10.0 / min(PACES)) + 400):
        before = cars.at
        cars.step(course)
        done += (cars.at - before + n // 2) % n - n // 2
        if (done >= LAP * n).all():
            break
        if frame < SETTLE or frame % 2:                         # (a car moves 2 to 3 units a frame: each second frame is enough)
            continue
        at = cars.at
        side = ((cars.place - course.middle[at]) * course.right[at]).sum(1)
        good = abs(side) < 30.0
        np.add.at(total, (cars.line[good], at[good]), side[good])
        np.add.at(seen, (cars.line[good], at[good]), 1)
        gap = course.room(at, cars.place)
        for c in np.flatnonzero(gap < CLEAR):
            key = int(cars.line[c]), int(c) % len(PACES), int(at[c]) // 8
            near[key] = min(near.get(key, (CLEAR, 0)), (float(gap[c]), int(at[c])))
    for c in np.flatnonzero(done < LAP * n):
        near[int(cars.line[c]), int(c) % len(PACES), -1] = -CLEAR, int(cars.at[c])
    return np.where(seen > 0, total / np.maximum(seen, 1), np.nan), near


def fit_lines(tables: RoadTables, quads: list, walls: list, heights) -> RoadTables:
    """`tables` with its seven lines moved sideways near the walls that a driver on them comes too near to, so that the cars go
    where the lines were before. Each round drives a lap and moves the points the other way by a part of the error of the cars,
    the points that they steered to. Each line keeps its best round. A course where no car comes near a wall does not change."""
    course = Course(tables, quads, walls, heights)
    first = np.array([[(p.x, p.z) for p in line] for line in tables.lines[1:]])
    wanted = ((first - course.middle) * course.right).sum(-1)
    m, n = wanted.shape
    shift, best, where = np.zeros((m, n)), np.zeros((m, n)), np.zeros((m, n))
    cost, gain = np.full(m, math.inf), GAIN
    for _ in range(ROUNDS):
        way, near = lap(course, first + shift[..., None] * course.right)
        now = np.zeros(m)
        for (line, _, _), (gap, k) in near.items():
            now[line] += (CLEAR - gap) ** 2
            for j in range(-LEAD, TAIL + 1):
                where[line, (k + j) % n] = max(where[line, (k + j) % n], min(1.0, (LEAD + j) / TAPER, (TAIL - j) / TAPER))
        better = now < cost
        best[better], cost[better] = shift[better], now[better]
        if not cost.any():
            break
        error = np.nan_to_num(wanted - way)
        error = sum(w * np.roll(error, j, 1) for j, w in SMOOTH) / sum(w for _, w in SMOOTH)
        moved = np.clip(shift + gain * where * np.roll(error, 1, 1), -MOST, MOST)
        shift = np.where((cost > 0)[:, None], moved, best)
        gain *= LESS
    moved = first + best[..., None] * course.right
    lines = [tables.lines[0]] + [[replace(p, x=float(x), z=float(z)) if s else p for p, (x, z), s in zip(line, new, by)]
                                 for line, new, by in zip(tables.lines[1:], moved, best)]
    return replace(tables, lines=lines)
