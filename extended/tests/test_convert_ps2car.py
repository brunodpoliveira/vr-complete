"""Cars stage 1: `vrtools.convert.ps2car` turns a disc car into arcade objects within the caps (`vrtools.arcade.cars.slots`). Synthetic
meshes built here (no disc data); the owner's disc only through VR_PS2_DISC (skip without it, fail under VR_REQUIRE_REFERENCE_SETS=1).
The disc test writes the contact sheets to VR_CARS_CONTACT_SHEETS (a scratch folder), else to pytest's temporary folder: never into
the repository."""
import math
import os
from pathlib import Path

import numpy as np
import pytest

from tests.reference_sets import required_ps2_disc
from vrtools.arcade import polyrom
from vrtools.arcade.cars import slots
from vrtools.arcade.cars.wheels import SECTOR, WheelDraw
from vrtools.convert import carlook
from vrtools.convert import ps2car as P
from vrtools.ps2 import car as disc_car
from vrtools.ps2.picture import Picture

# ---- a synthetic car (model frame: y down, ground at y 0, front toward −z, left toward +x) -----------------------------------------


def ellipsoid(centre, axes, lat: int, lon: int, uv_top=(0.1, 0.1), uv_bottom=(0.6, 0.1)) -> tuple[np.ndarray, np.ndarray]:
    """(triangles, texture coordinates) of a closed ellipsoid: its upper half (y < centre, y down) on one swatch, its lower on
    another."""
    c, a = np.asarray(centre, float), np.asarray(axes, float)
    th = np.linspace(-math.pi / 2, math.pi / 2, lat + 1)
    ph = np.linspace(0, 2 * math.pi, lon + 1)
    p = lambda i, j: c + a * np.array([math.cos(th[i]) * math.cos(ph[j]), math.sin(th[i]), math.cos(th[i]) * math.sin(ph[j])])
    tris = []
    for i in range(lat):
        for j in range(lon):
            q = [p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)]
            for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                if np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) > 1e-9:
                    tris.append(t)
    tris = np.array(tris)
    top = tris.mean(axis=1)[:, 1] < c[1]
    uvs = np.where(top[:, None, None], np.array(uv_top), np.array(uv_bottom)) * np.ones((len(tris), 3, 2))
    return tris, uvs


def rod(lo, hi) -> tuple[np.ndarray, np.ndarray]:
    """A thin box (a suspension rod): 12 triangles."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    c = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = np.array([t for a, b, cc, d in faces for t in ((c[a], c[b], c[cc]), (c[a], c[cc], c[d]))], float)
    return tris, np.full((len(tris), 3, 2), 0.35)


def cylinder(radius: float, x0: float, x1: float, sides: int = 12) -> tuple[np.ndarray, np.ndarray]:
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = lambda x: np.stack([np.full(sides, x), radius * np.sin(a), radius * np.cos(a)], 1)
    r0, r1 = ring(x0), ring(x1)
    tris = []
    for k in range(sides):
        j = (k + 1) % sides
        tris += [(r0[k], r1[k], r1[j]), (r0[k], r1[j], r0[j]), ((x0, 0, 0), r0[j], r0[k]), ((x1, 0, 0), r1[k], r1[j])]
    tris = np.array(tris, float)
    side = np.abs(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 0]) > 1e-9
    uvs = np.where(side[:, None, None], 0.1, 0.6) * np.ones((len(tris), 3, 2))   # the tread on the lighter swatch: the built
    return tris, uvs                                                                # wheels' marks (the lightest) differ from the sides


def mesh(parts: list[tuple[np.ndarray, np.ndarray]], texture: str) -> disc_car.DiscMesh:
    """A DiscMesh of convex parts, each corner's stored normal pointing away from its part's centre (the lit side)."""
    tris = np.concatenate([t for t, _ in parts])
    uvs = np.concatenate([u for _, u in parts])
    normals = np.concatenate([t - t.reshape(-1, 3).mean(axis=0) for t, _ in parts])
    normals /= np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-12)
    return disc_car.DiscMesh(tris, uvs, texture, np.full((len(tris), 3, 3), 128.0), normals)


def swatches(shift: int) -> Picture:
    """A 4 x 4 picture of 16 solid cells (one pixel each), its palette turned by `shift` (a different scheme)."""
    pal = np.array([((37 * k) % 256, (91 * k + 40) % 256, (53 * k + 80) % 256, 128) for k in range(16)], np.uint8)
    return Picture(np.arange(16, dtype=np.uint8).reshape(4, 4), np.roll(pal, shift, axis=0))


HUBS = [(0.9, -0.35, -1.25), (-0.9, -0.35, -1.25), (0.9, -0.36, 1.15), (-0.9, -0.36, 1.15)]   # FL FR RL RR (left +x)


def synthetic_car() -> disc_car.DiscCar:
    body_parts = [ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 22, 28)]
    body_parts += [rod((sx * 0.7, -0.42, z), (sx * 0.7 + sx * 0.4, -0.40, z + 0.02)) for sx in (1, -1) for z in (-1.5, 1.3)]
    wheels = []
    for (name, hub) in zip(disc_car.WHEELS, HUBS):
        r = -hub[1]
        if name.startswith("f"):
            x0, x1 = -0.15, 0.15
        else:
            x0, x1 = (0.0, 0.4) if hub[0] > 0 else (-0.4, 0.0)
        wheels.append(disc_car.Wheel(name, mesh([cylinder(r, x0, x1)], "Form_t.tm2"), hub, r, x1 - x0))
    placed = [(t + np.asarray(w.hub), u) for w in wheels for t, u in [(w.mesh.triangles, w.mesh.uvs)]]
    opponent = mesh([ellipsoid((0, -0.5, 0), (0.72, 0.38, 2.0), 8, 10)] + placed, "Form00.tm2")
    lamps = mesh([rod((-0.3, -0.5, 2.1), (0.3, -0.4, 2.12))], "car01tl.tm2")
    schemes = disc_car.Schemes(swatches(0), tuple(swatches(k + 1) for k in range(9)), swatches(5))
    return disc_car.DiscCar(1, "SYNTHETIC", mesh(body_parts, "Form00.tm2"), lamps, (255, 40, 40),
                            mesh([ellipsoid((0, -0.45, -0.6), (0.7, 0.35, 1.5), 18, 18)], "Form00.tm2"), tuple(wheels),
                            opponent, (0.0, -0.5, -0.3), (0.0, -0.5, -0.4), schemes)


# What the arcade program does to the wheels (the conversion is given it, read from the user's set: arcade.cars.wheels), made up for
# the synthetic car: a rear scale, a lift and a turn that are not the set's (the step one quarter of a hexagon's sector, derived from
# the sector, as test_the_wheels_show_their_turn needs).
DRAW = WheelDraw(rear_scale=1.25, set_lift=(0.0, -0.1, 0.0), set_angle_deg=0, set_step_deg=SECTOR // 4)


@pytest.fixture(scope="module")
def synthetic():
    c = synthetic_car()
    return c, P.convert_car(c, DRAW)


def drawn_quads(obj: P.ArcadeObject) -> list[polyrom.Quad]:
    return polyrom.quads(polyrom.decode_object(obj.poly.words, 0))


# ---- on synthetic meshes -----------------------------------------------------------------------------------------------------------

def test_the_slots_and_their_caps():
    assert {s.fill for s in slots.SLOTS} == set(slots.CAPS)
    for name, cap in slots.CAPS.items():
        assert cap == min(s.cap for s in slots.SLOTS if s.fill == name)
    assert (slots.CAPS["body"], slots.CAPS["body_damaged"], slots.CAPS["cockpit"]) == (374, 315, 149)
    # the body fills three slots: its own (386), the first damaged chase-view slot (374) and, since cars stage 2a (d5ef7b3), the
    # player's visibly damaged chase-view bodies, the table of 16 the collision code writes into its +0x18 ("body, visible damage",
    # 389: the F-1's smallest there); its cap stays the least of the three, 374 (the assert above)
    assert {s.cap for s in slots.SLOTS if s.fill == "body"} == {386, 374, 389}
    assert {s.cap for s in slots.SLOTS if s.fill == "body_damaged"} == {342, 315}
    assert (slots.CAPS["shadow"], slots.CAPS["shadow_small"], slots.CAPS["shadow_damage"]) == (25, 7, 14)
    assert (slots.CAPS["opponent_near"], slots.CAPS["opponent_far"]) == (109, 58)
    assert [slots.CAPS[f"opponent_wheels_{k}"] for k in range(8)] == [67] * 8
    assert [slots.CAPS[f"wheel_{w}"] for w in disc_car.WHEELS] == [47] * 4


@pytest.mark.parametrize("name", sorted(slots.CAPS))
def test_every_object_within_its_cap(synthetic, name):
    _, car = synthetic
    obj = car.objects[name]
    assert obj.records <= slots.CAPS[name]
    decoded = polyrom.decode_object(obj.poly.words, 0)
    assert len(decoded.records) == obj.records and decoded.word_count * 4 == len(obj.poly.words)


def test_the_body_was_reduced_to_fit(synthetic):
    c, car = synthetic
    body = car.objects["body"]
    assert body.disc_triangles > 1000 and body.disc_polygons > slots.CAPS["body"]      # the synthetic body needs the reduction
    assert body.records <= slots.CAPS["body"] and body.polygons < body.disc_polygons
    assert car.objects["cockpit"].polygons < car.objects["cockpit"].disc_polygons


def test_the_reduction_keeps_the_box_within_two_percent():
    part = P.body_part(synthetic_car())
    fitted = P.fit(part, 150)
    assert fitted.records <= 150 and len(fitted.quads) < len(P.to_quads(part))
    a, b = part.triangles.reshape(-1, 3), P.quad_triangles(fitted.quads).reshape(-1, 3)
    extent = a.max(axis=0) - a.min(axis=0)
    assert np.all(np.abs(b.min(axis=0) - a.min(axis=0)) <= 0.02 * extent)
    assert np.all(np.abs(b.max(axis=0) - a.max(axis=0)) <= 0.02 * extent)


def test_no_degenerate_record(synthetic):
    """Every drawn polygon of every object has three distinct corners or more and an area; its first three drawn corners are
    distinct (the back-face test needs them)."""
    _, car = synthetic
    for name, obj in car.objects.items():
        for q in drawn_quads(obj):
            p = [np.asarray(c, float) for c in q.p]
            keys = {tuple(np.round(c, 4)) for c in p}
            assert len(keys) >= 3, name
            area = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) + np.linalg.norm(np.cross(p[2] - p[0], p[3] - p[0]))
            assert area > 1e-8, name
            assert len({tuple(np.round(c, 4)) for c in p[:3]}) == 3, name


def test_colour_lists_have_one_entry_a_record(synthetic):
    _, car = synthetic
    for name, obj in car.objects.items():
        records = polyrom.decode_object(obj.poly.words, 0).records
        assert all(r.flags & P.ADVANCE for r in records), name           # every record advances the colour entry
        for scheme, colours in obj.colours.items():
            assert len(colours) == obj.records == len(records), (name, scheme)
    assert set(car.objects["body"].colours) == {P.PLAYER}
    assert set(car.objects["opponent_near"].colours) == set(car.objects["opponent_far"].colours) == set(P.LIVERIES)
    assert set(car.objects["shadow"].colours) == set(car.objects["opponent_wheels_0"].colours) == {P.SHARED}


def test_the_liveries_are_the_opponents_schemes_one_to_seven(synthetic):
    c, car = synthetic
    near = P.opponent_part(c, wheels=False)
    for k, livery in enumerate(P.LIVERIES):
        want = {tuple(x) for x in c.opponent.colours(c.schemes.opponents[k + 1])}
        assert set(car.objects["opponent_near"].colours[livery]) <= want
        assert {tuple(x) for x in near.colours[livery]} <= want


def test_strips_decode_back_to_the_polygons_given():
    """`encode`'s records, decoded as MAME reads them, draw exactly the polygons given, each wound as given."""
    part = P.body_part(synthetic_car())
    quads = P.to_quads(part)[:300]
    words, records, colours = P.encode(quads, (P.PLAYER,))
    got = polyrom.quads(polyrom.decode_object(words, 0), tex_adr=-1)
    key = lambda pts: frozenset(tuple(np.round(c, 4)) for c in pts)
    want = {key(q.p): q for q in quads}
    assert len(got) == len(quads) and {key(q.p) for q in got} == set(want)
    for q in got:
        src = want[key(q.p)]
        assert float(P._newell(q.p) @ P._newell(src.p)) > 0.99                          # the winding kept
        assert float(np.asarray(q.normal) @ P._newell(src.p)) < -0.99                   # the stored normal turned inward
        assert colours[P.PLAYER][q.tex_adr] == src.colours[P.PLAYER]
    assert records == P.records_of(quads) == len(polyrom.decode_object(words, 0).records)


def test_car_and_shadow_records_carry_the_arcades_flags(synthetic):
    _, car = synthetic
    for name, obj in car.objects.items():
        for r in polyrom.decode_object(obj.poly.words, 0).records:
            if name.startswith("shadow"):
                assert r.no_cull and r.moire and r.zmode == 2 and r.light_mode == 0, name
                assert r.normal == P.SHADOW_NORMAL
            else:
                assert not r.no_cull and not r.moire and r.zmode == 1 and r.light_mode == 1, name


def test_the_shadows_lie_flat_and_outline_the_car(synthetic):
    c, car = synthetic
    for name in ("shadow", "shadow_small", "shadow_damage"):
        obj = car.objects[name]
        assert obj.records == slots.CAPS[name]
        pts = np.array([p for q in drawn_quads(obj) for p in q.p])
        assert np.all(pts[:, 1] == 0.0)
    body = P.body_part(c).triangles.reshape(-1, 3)
    wide = np.array([p for q in drawn_quads(car.objects["shadow"]) for p in q.p])
    small = np.array([p for q in drawn_quads(car.objects["shadow_small"]) for p in q.p])
    assert 0.7 <= np.abs(small[:, 0]).max() <= np.abs(body[:, 0]).max() + 1e-6     # the body alone (the start): its hull (0.75)
    assert np.abs(wide[:, 0]).max() == pytest.approx(0.9 + 0.4, abs=0.02)         # with the wheels: the rear ones' outer faces
    assert small[:, 2].min() == pytest.approx(body[:, 2].min(), abs=0.02)
    assert small[:, 2].max() == pytest.approx(body[:, 2].max(), abs=0.02)


def test_the_player_wheels_stand_in_their_hubs_frame(synthetic):
    """[M] §3.2: one object a wheel about its hub (spun about x, steered about y by the matrix), the rear ones 1/rear_scale as wide."""
    c, car = synthetic
    for w, offset in zip(c.wheels, car.wheel_offsets):
        assert offset == pytest.approx(tuple(-v for v in w.hub))
        pts = np.array([p for q in drawn_quads(car.objects[f"wheel_{w.name}"]) for p in q.p])
        assert np.hypot(pts[:, 1], pts[:, 2]).max() == pytest.approx(w.radius, abs=1e-4)
        width = pts[:, 0].max() - pts[:, 0].min()
        assert width == pytest.approx(w.width / (DRAW.rear_scale if w.name.startswith("r") else 1.0), abs=1e-4)
        outward = pts[:, 0].mean() * offset[0]
        assert outward >= -1e-6                                     # the wheel reaches away from the car's centre line, or is centred


def test_front_and_rear_wheels_keep_their_places_and_sizes():
    """Fix round 4, part 2: the frame of the wheels, on a synthetic car whose rear wheels are larger than its front ones. Index 0
    of `DiscCar.wheels`, of `ArcadeCar.wheel_offsets` and of the player's wheel objects is the front left (arcade frame: front
    toward +z, left toward -x; the disc's model frame: front toward -z, left toward +x); the wheel set draws the front-sized
    wheels at the front hubs and the rear-sized at the rear."""
    import dataclasses
    c = synthetic_car()
    big = 0.5
    wheels = tuple(w if w.name.startswith("f") else dataclasses.replace(
        w, hub=(w.hub[0], -big, w.hub[2]), radius=big,
        mesh=mesh([cylinder(big, *((0.0, 0.4) if w.hub[0] > 0 else (-0.4, 0.0)))], "Form_t.tm2")) for w in c.wheels)
    c = dataclasses.replace(c, wheels=wheels)
    car = P.convert_car(c, DRAW)
    assert [w.name for w in c.wheels] == list(disc_car.WHEELS) == ["fl", "fr", "rl", "rr"]
    fl, fr, rl, rr = car.wheel_offsets
    assert fl[2] > 0 and fr[2] > 0 and rl[2] < 0 and rr[2] < 0                 # front toward +z
    assert fl[0] < 0 < fr[0] and rl[0] < 0 < rr[0]                             # left toward -x
    radius = lambda name: np.hypot(*np.array([p for q in drawn_quads(car.objects[name]) for p in q.p])[:, 1:].T).max()
    assert radius("wheel_fl") == pytest.approx(c.wheels[0].radius, abs=1e-4)
    assert radius("wheel_rl") == pytest.approx(big, abs=1e-4)
    pts = np.array([p for q in drawn_quads(car.objects["opponent_wheels_0"]) for p in q.p]) + np.asarray(DRAW.set_lift)
    for hub, r in ((fl, c.wheels[0].radius), (rl, big)):
        near = pts[(np.abs(pts[:, 2] - hub[2]) <= r + 1e-3) & (np.sign(pts[:, 0]) == np.sign(hub[0]))]
        assert np.hypot(near[:, 1] - hub[1], near[:, 2] - hub[2]).max() == pytest.approx(r, abs=1e-3)


def test_the_wheel_set_frames_are_one_wheel_set_turning(synthetic):
    c, car = synthetic
    frames = [car.objects[f"opponent_wheels_{k}"] for k in range(P.WHEEL_SET_FRAMES)]
    assert len({f.colours[P.SHARED] for f in frames}) == 1                       # one colour list can serve the eight frames
    for f in frames:
        pts = np.array([p for q in drawn_quads(f) for p in q.p])
        for w in c.wheels:
            hub = np.asarray(car.wheel_offsets[disc_car.WHEELS.index(w.name)]) - np.asarray(DRAW.set_lift)
            near = pts[np.abs(pts[:, 2] - hub[2]) < w.radius + 1e-3]
            near = near[np.sign(near[:, 0]) == np.sign(hub[0])]
            assert np.hypot(near[:, 1] - hub[1], near[:, 2] - hub[2]).max() == pytest.approx(w.radius, abs=1e-4)
    a = np.array([p for q in drawn_quads(frames[0]) for p in q.p])
    b = np.array([p for q in drawn_quads(frames[1]) for p in q.p])
    assert not np.allclose(np.sort(a, axis=0), np.sort(b, axis=0))                # the frames differ by the turn


def synthetic_car_wheels_inside():
    """The synthetic car with its wheels under its body (a closed body: the PROTOTYPE, the COUPE)."""
    import dataclasses
    c = synthetic_car()
    wheels = tuple(dataclasses.replace(w, hub=(math.copysign(0.45, w.hub[0]), w.hub[1], w.hub[2]),
                                       mesh=mesh([cylinder(w.radius, -0.1, 0.1)], "Form_t.tm2"), width=0.2) for w in c.wheels)
    placed = [(w.mesh.triangles + np.asarray(w.hub), w.mesh.uvs) for w in wheels]
    opponent = mesh([ellipsoid((0, -0.5, 0), (0.72, 0.38, 2.0), 8, 10)] + placed, "Form00.tm2")
    return dataclasses.replace(c, wheels=wheels, opponent=opponent)


@pytest.mark.parametrize("inside", [False, True], ids=["wheels outside the body", "wheels inside the body"])
def test_the_far_model_is_built_closed_and_symmetric(inside):
    """Fix round 2: the far model is a built hull, within its cap, closed from every gate view (drawn one-sided from its records,
    no see-through), its own mirror image; boxes about wheels outside the body, dark quads on the side for wheels inside it."""
    c = synthetic_car_wheels_inside() if inside else synthetic_car()
    car = P.convert_car(c, DRAW)
    far = car.objects["opponent_far"]
    assert far.records <= slots.CAPS["opponent_far"]
    tris, _, culled = far.drawn(P.LIVERIES[0])
    assert _open_share(tris, culled) < 0.005
    key = lambda pts, sx: frozenset((round(sx * float(p[0]), 4) + 0.0, round(float(p[1]), 4), round(float(p[2]), 4)) for p in pts)
    drawn = {key(q.p, 1) for q in drawn_quads(far)}
    assert {key(q.p, -1) for q in drawn_quads(far)} == drawn
    boxes = [q for q in drawn_quads(far) if max(abs(p[0]) for p in q.p) > 0.8]
    hub = 0.45 if inside else 0.9
    if inside:
        assert not boxes                                   # no box: a dark quad on the hull's side
    else:
        r = max(w.radius for w in c.wheels)
        pts = np.array([p for q in boxes for p in q.p])
        assert pts[:, 1].max() == pytest.approx(r + max(-w.hub[1] for w in c.wheels), abs=0.02)   # about the wheel, not inside it


def synthetic_open_wheeler_with_wing():
    """The synthetic car narrowed between its wheels (an open-wheel car) with a rear wing: a plate wider than the body and two end
    plates at its tips (pieces of their own, as on the disc's open-wheel car)."""
    import dataclasses
    c = synthetic_car()
    body = ellipsoid((0, -0.5, 0), (0.4, 0.38, 2.0), 8, 10)
    plate = rod((-0.88, -0.96, 1.5), (0.88, -0.94, 1.9))
    ends = [rod((sx * 0.9 - 0.005, -1.0, 1.5), (sx * 0.9 + 0.005, -0.75, 1.9)) for sx in (1, -1)]
    placed = [(w.mesh.triangles + np.asarray(w.hub), w.mesh.uvs) for w in c.wheels]
    return dataclasses.replace(c, opponent=mesh([body, plate] + ends + placed, "Form00.tm2"))


def _rear_pixel(frame, pic, x, y, z=0.0):
    col, row = frame.project(np.array([[x, y, z]]))[0, :2]
    return tuple(int(v) for v in pic[int(row), int(col)])


def test_the_far_model_keeps_an_open_wheelers_gaps_and_wing():
    """Fix round 3 (1a, 1c): the hull is built from the body alone (not the wing's plate or end plates), so seen from behind there
    is open space between the body and the wheel boxes and under the wing; the wing is its own plate at its own height and span;
    each face takes the colour the near model shows from its side over its area (the body's rear face split into its upper and
    lower colours)."""
    c = synthetic_open_wheeler_with_wing()
    far = P.convert_car(c, DRAW).objects["opponent_far"]
    assert far.records <= slots.CAPS["opponent_far"]
    tris, cols, culled = far.drawn(P.LIVERIES[0])
    frame = P.Frame2D.around(tris, "rear", size=240)
    _, pic = P.rasterise(tris, frame, cols, culled, shade=False)
    white = (255, 255, 255)
    assert _rear_pixel(frame, pic, 0.6, 0.45) == white and _rear_pixel(frame, pic, -0.6, 0.45) == white   # body to wheels
    assert _rear_pixel(frame, pic, 0.6, 0.8) == white                                                       # under the wing
    near = P.opponent_part(c, wheels=False)
    centre = near.triangles.mean(axis=1)
    colour = lambda sel: tuple(int(v) for v in near.colours[P.LIVERIES[0]][np.nonzero(sel)[0][0]])
    wing = colour(centre[:, 1] > 0.93)
    upper = colour((np.abs(centre[:, 0]) < 0.4) & (centre[:, 1] > 0.6) & (centre[:, 1] < 0.9))
    lower = colour((np.abs(centre[:, 0]) < 0.4) & (centre[:, 1] < 0.4) & (centre[:, 1] > 0.05))
    assert upper != lower and wing not in (upper, lower)
    assert _rear_pixel(frame, pic, 0.0, 0.95) == wing and _rear_pixel(frame, pic, 0.8, 0.95) == wing        # the wing's span
    assert _rear_pixel(frame, pic, 0.0, 0.3) == lower and _rear_pixel(frame, pic, 0.0, 0.75) == upper       # the rear, split


def _wheel_disc_share(c, far, view: str) -> float:
    """The share of the wheels' discs (seen from `view`, about each hub) that the far model, drawn one-sided from its records,
    shows in the wheels' tread colour."""
    tris, cols, culled = far.drawn(P.LIVERIES[0])
    frame = P.Frame2D.around(tris, view, size=200)
    _, pic = P.rasterise(tris, frame, cols, culled, shade=False)
    disc = np.zeros(pic.shape[:2], bool)
    for k, w in enumerate(c.wheels):
        hub = np.asarray(P.to_arcade(np.asarray(w.hub)))
        a = np.linspace(0, 2 * math.pi, 25)
        rim = np.stack([np.full(25, hub[0]), hub[1] + w.radius * np.sin(a), hub[2] + w.radius * np.cos(a)], 1)
        fan = np.array([(hub, rim[i], rim[i + 1]) for i in range(24)])
        disc |= P.rasterise(fan, frame)[0]
    tread = np.array(P.wheel_look(c, 0).tread)
    return float((np.abs(pic.astype(int) - tread).max(axis=2) <= 2)[disc].mean())


def test_the_far_models_hidden_wheels_are_seen():
    """Fix round 3 (1b): where the wheels stand inside the body's width, their dark quads lie on the hull's side as built (one
    piece on each side face they cross, just out of it), so that from either side the wheels' discs show the tread colour, drawn
    one-sided from the records (a quad straight from one end of the wheel to the other was buried where the side bends)."""
    c = synthetic_car_wheels_inside()
    far = P.convert_car(c, DRAW).objects["opponent_far"]
    for view in ("side", "other_side"):
        assert _wheel_disc_share(c, far, view) >= 0.5, view


def test_the_near_model_leaves_out_a_tyre_at_a_wheel_sets_hub():
    """Fix round 4 (2): a piece of the disc's opponent model that is a tyre at one of the wheel set's hubs (here larger than the
    wheel file, so not inside its cylinder) is left out of the near body: the wheel set's wheels are the only wheels. A fender over
    the wheel (above the axle, not round it) stays."""
    import dataclasses
    c = synthetic_car()
    hub = np.asarray(c.wheels[0].hub)
    r = c.wheels[0].radius
    tyre = cylinder(1.2 * r, -0.15, 0.15, sides=8)
    tyre = (tyre[0] + hub + (0.0, -0.08, 0.0), tyre[1])                        # bigger and a little higher (model y down)
    fender = rod(hub + (-0.15, -1.25 * r, -0.9 * r), hub + (0.15, -1.15 * r, 0.9 * r))
    placed = [(w.mesh.triangles + np.asarray(w.hub), w.mesh.uvs) for w in c.wheels]
    body = ellipsoid((0, -0.5, 0), (0.72, 0.38, 2.0), 8, 10)
    c = dataclasses.replace(c, opponent=mesh([body, tyre, fender] + placed, "Form00.tm2"))
    near = P.opponent_part(c, wheels=False)
    assert len(near) == len(body[0]) + len(fender[0])
    assert len(P.opponent_part(c, wheels=False, keep_tyres=True)) > len(near)          # the far model's look keeps it


def test_the_near_model_leaves_out_the_disc_models_ground_shadow():
    """Fix round 3 (3): the opponents' near model leaves out the disc model's shadow plates on the ground (the arcade draws the
    opponents' shadow as the shadow object; the plates, on the box's floor where the collapse cannot take them, made the collapse
    take a tail lamp instead)."""
    import dataclasses
    c = synthetic_car()
    plate = np.array([[(-0.8, 0.0, -2.0), (0.8, 0.0, -2.0), (0.8, 0.0, 2.0)], [(-0.8, 0.0, -2.0), (0.8, 0.0, 2.0), (-0.8, 0.0, 2.0)]])
    m = mesh([ellipsoid((0, -0.5, 0), (0.72, 0.38, 2.0), 8, 10), (plate, np.full((2, 3, 2), 0.1))], "Form00.tm2")
    c = dataclasses.replace(c, opponent=m)
    near = P.opponent_part(c, wheels=False)
    assert len(near) == len(P.opponent_part(c, wheels=True)) - 2
    assert not np.any(np.all(np.abs(near.triangles[..., 1]) < 0.01, axis=1))


def test_a_far_model_over_its_cap_is_refused_by_name():
    """Fix round 4 (5): the far model's error path counts the smallest plan's records before any face is coloured."""
    c = synthetic_car()
    with pytest.raises(P.CarConvertError, match="smallest built far model"):
        P.far_hull(c, P.opponent_part(c, wheels=False, keep_tyres=True), 10)


def lamp_triangles_taken(c, car, draw) -> dict[str, int]:
    """{object: its triangles from the car's tail-lamp list} (only the objects that took any): by provenance, in every part an
    object is made from (`reference_parts`: a triangle whose three corners are a lamp triangle's, arcade frame); and by colour, in
    the player's body objects as their records draw (a drawn triangle whose colour is none of the body list's own: the lamp list's
    flat colour is the only other colour the body's part could carry)."""
    key = lambda t: frozenset(P._key(p) for p in t)
    lamps = {key(t) for t in P.to_arcade(c.tail_lamps.triangles)}
    out = {}
    for name, part in P.reference_parts(c, draw).items():
        n = sum(key(t) in lamps for t in part.triangles)
        if n:
            out[f"{name} (made from)"] = n
    own = {tuple(int(v) for v in rgb) for rgb in c.body.colours(c.schemes.player)}
    for name in ("body", "body_damaged"):
        _, cols, _ = car.objects[name].drawn(P.PLAYER)
        n = sum(tuple(int(v) for v in rgb) not in own for rgb in cols)
        if n:
            out[f"{name} (drawn)"] = n
    return out


def test_no_body_object_takes_the_tail_lamp_list(synthetic):
    """The tail-lamp list (`car0Ntl`) is the brake glow the PS2 fades in by vertex alpha, not a body panel (found after v0.6, the
    COUPE's rear plates): no converted object of the synthetic car is made from its triangles or draws its flat colour (which no
    body colour of the synthetic car equals, so the colour check bites)."""
    c, car = synthetic
    assert tuple(c.lamp_colour) not in {tuple(int(v) for v in rgb) for rgb in c.body.colours(c.schemes.player)}
    assert lamp_triangles_taken(c, car, DRAW) == {}


HOUSING_UV = 0.85                  # the housings' swatch: a cell of the scheme no other part of the synthetic car samples


def synthetic_car_with_housings():
    """(the synthetic car with two lamp housings in its body list, each housing's 8 corners in the arcade frame): small boxes standing
    out of the tail's surface either side of the centre line, faces of the body list itself (no glow list involved)."""
    import dataclasses
    c = synthetic_car()
    boxes = [rod((sx * 0.25 - 0.08, -0.62, 1.94), (sx * 0.25 + 0.08, -0.5, 2.04)) for sx in (1, -1)]
    parts = [ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 22, 28)]
    parts += [rod((sx * 0.7, -0.42, z), (sx * 0.7 + sx * 0.4, -0.40, z + 0.02)) for sx in (1, -1) for z in (-1.5, 1.3)]
    parts += [(t, np.full((len(t), 3, 2), HOUSING_UV)) for t, _ in boxes]
    corners = [{P._key(p) for p in P.to_arcade(t.reshape(-1, 3))} for t, _ in boxes]
    return dataclasses.replace(c, body=mesh(parts, "Form00.tm2")), corners


def test_the_bodys_own_lamp_housings_stay_whole_on_the_rear_face():
    """Phase 98, fix round 1 (the review's minor 1): with the glow list gone and the rear face's second pass with it, a lamp housing
    that is a face of the body list itself, on the rear face, is still protected by `piece_rules` ("rear face") and stays whole
    through the reduction: every corner of each housing is a corner the converted body and its lighter copy draw, and seen from
    behind each draws the housings' colour on at least half as many pixels as the unreduced body."""
    c, corners = synthetic_car_with_housings()
    part = P.body_part(c)
    rules = P.piece_rules(part)
    keys = [{P._key(p) for p in part.triangles[g].reshape(-1, 3)} for g in rules.pieces]
    for box in corners:
        i = next(i for i, k in enumerate(keys) if k == box)
        assert rules.protected.get(i) == "rear face", (i, rules.protected.get(i))
    car = P.convert_car(c, DRAW)
    rgb = c.schemes.player.rgb()[int(HOUSING_UV * 4), int(HOUSING_UV * 4)]
    frame = P.Frame2D.around(part.triangles, "rear", 256)
    _, ref = P.rasterise(part.triangles, frame, part.colours[P.PLAYER], np.ones(len(part), bool), shade=False)
    want = int(np.all(ref == rgb, axis=2).sum())
    assert want > 0
    for name in ("body", "body_damaged"):
        tris, cols, culled = car.objects[name].drawn(P.PLAYER)
        drawn = {P._key(p) for p in tris.reshape(-1, 3)}
        for box in corners:
            assert box <= drawn, (name, len(box - drawn))
        _, pic = P.rasterise(tris, frame, cols, culled, shade=False)
        got = int(np.all(pic == rgb, axis=2).sum())
        assert got >= want / 2, (name, want, got)


def test_the_silhouette_error_is_zero_for_the_same_triangles_and_counts_a_missing_part():
    tris, _ = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 10, 12)
    assert max(carlook.silhouette_error(tris, tris).values()) == 0.0
    half = tris[tris.mean(axis=1)[:, 2] < 0]
    err = carlook.silhouette_error(tris, half)
    assert err["side"] > 0.3 and err["top"] > 0.3


# ---- with the disc -----------------------------------------------------------------------------------------------------------------

CONVERTED = (1, 2, 3, 4)


@pytest.fixture(scope="module")
def disc_draw():
    """The arcade's wheel draw read from the original set (VR_ROMDIR), as the build reads it."""
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade.cars.wheels import read_wheel_draw
    from vrtools.arcade.romset import RomSet
    return read_wheel_draw(RomSet.from_zip(required_romset_zip()))


@pytest.fixture(scope="module")
def disc_cars(disc_draw):
    from vrtools.ps2.disc import Ps2Disc
    disc = Ps2Disc(required_ps2_disc())
    out = []
    for i in CONVERTED:
        c = disc_car.read_car(disc, i)
        out.append((c, P.convert_car(c, disc_draw)))
    return out


def test_four_cars_convert_each_object_within_its_cap(disc_cars):
    for c, car in disc_cars:
        assert set(car.objects) == set(slots.CAPS), c.name
        for name, obj in car.objects.items():
            assert obj.records <= slots.CAPS[name], (c.name, name, obj.records)
            for colours in obj.colours.values():
                assert len(colours) == obj.records
        assert len(car.wheel_offsets) == 4


# Fix round 1: the objects over the gate's bounds on the owner's disc, reported by name with their numbers in the task report (the
# owner judges them); every other object must pass, and these must not get worse than the numbers measured.
OVER_THE_GATE = {                  # (worst coverage error, worst defect) as measured, rounded up; the wheels: their rim-grey
                                   # sectors (fix round 2, C, ordered) differ in colour from the disc wheel's dark side on purpose
    ("F-1 70'S", "wheel_fl"): (0.146, 0.374),
    ("F-1 70'S", "wheel_fr"): (0.146, 0.374),
    ("F-1 70'S", "wheel_rl"): (0.151, 0.380),
    ("F-1 70'S", "wheel_rr"): (0.151, 0.380),
    ("F-1 70'S", "body_damaged"): (0.028, 0.015),       # fix round 5: the body's gate gains the off-axis chase views (the
    ('PROTOTYPE', "body"): (0.017, 0.012),               # wheels in place); the body and lighter-copy pins restated at
    ('PROTOTYPE', "body_damaged"): (0.030, 0.034),       # their measured values (the report lists each); phase 98 (the tail
                                                         # lamps' glow list left out of the body): restated at the values
                                                         # measured. The PROTOTYPE lighter copy's defect 0.034: the lead's
                                                         # ruling of 2 Dec 2026, its excess is in the front view, outside the
                                                         # chase views (fix round 4's ruling), its coverage and chase score better
    ('PROTOTYPE', "cockpit"): (0.060, 0.011),
    ('PROTOTYPE', "wheel_fl"): (0.098, 0.285),
    ('PROTOTYPE', "wheel_fr"): (0.098, 0.285),
    ('PROTOTYPE', "wheel_rl"): (0.094, 0.285),
    ('PROTOTYPE', "wheel_rr"): (0.094, 0.285),

    ('COUPE', "body_damaged"): (0.024, 0.011),
    ('COUPE', "wheel_fl"): (0.119, 0.184),
    ('COUPE', "wheel_fr"): (0.119, 0.210),
    ('COUPE', "wheel_rl"): (0.119, 0.185),
    ('COUPE', "wheel_rr"): (0.119, 0.213),
    ('CLASSIC', "body"): (0.043, 0.013),
    ('CLASSIC', "body_damaged"): (0.050, 0.020),
    ('CLASSIC', "wheel_fl"): (0.117, 0.309),
    ('CLASSIC', "wheel_fr"): (0.117, 0.309),
    ('CLASSIC', "wheel_rl"): (0.119, 0.313),
    ('CLASSIC', "wheel_rr"): (0.119, 0.313),
}


def test_each_object_passes_the_gate_or_is_reported(disc_cars):
    """The gate (`carlook.drawn_error` on the records as the game draws them, one-sided, seven views) within QUALITY_BOUNDS, but
    for the objects named in OVER_THE_GATE, which must stay within their measured numbers."""
    for c, car in disc_cars:
        for name, worst in car.failures().items():
            known = OVER_THE_GATE.get((c.name, name))
            assert known is not None, (c.name, name, worst)
            assert worst[0] <= known[0] and worst[1] <= known[1], (c.name, name, worst, known)


def test_no_body_object_takes_the_tail_lamp_list_on_the_disc(disc_cars, disc_draw, record_property):
    """The tail-lamp list on each converted car of the owner's disc (the COUPE's two rear plates, found after v0.6): no object is
    made from its triangles and the player's body objects draw no face in its flat colour (none of the body list's own colours
    equals it on any car, so the colour check bites)."""
    seen = {}
    for c, car in disc_cars:
        assert tuple(c.lamp_colour) not in {tuple(int(v) for v in rgb) for rgb in c.body.colours(c.schemes.player)}, c.name
        seen[c.name] = lamp_triangles_taken(c, car, disc_draw)
    record_property("lamp_triangles_taken", seen)
    assert all(v == {} for v in seen.values()), seen


LAMP_VIEWS = ("rear", "three_quarter_rear")     # where the glow's plates showed: from behind, and as the chase camera sees the car
LAMP_COVERED = 0.5                 # phase 98, fix round 1: the least share of the footprint the body covers (measured 0.651 at least:
                                   # the uncovered rest is sky through a wing's gap or past its stalks); a hole where the plates were fails


def lamp_footprint(c, obj: P.ArcadeObject, view: str, size: int = 256) -> tuple[int, float, float]:
    """(the tail-lamp list's footprint in pixels, the share of it the object draws in the list's flat colour, the share of it the
    object covers at all): `view` framed about the body list, the lamp list's footprint drawn from both sides, the object as its
    records draw (one-sided, unshaded)."""
    frame = P.Frame2D.around(P.to_arcade(c.body.triangles), view, size)
    foot, _ = P.rasterise(P.to_arcade(c.tail_lamps.triangles), frame)
    tris, cols, culled = obj.drawn(P.PLAYER)
    cover, pic = P.rasterise(tris, frame, cols, culled, shade=False)
    lamp = cover & np.all(pic == np.array(c.lamp_colour, np.uint8), axis=2)
    n = int(foot.sum())
    return n, float((lamp & foot).sum()) / n, float((cover & foot).sum()) / n


def test_the_lamp_lists_footprint_is_not_covered_in_its_colour(disc_cars, record_property):
    """Seen from behind and three quarters behind, the tail-lamp list's footprint on each car is no longer covered by faces in the
    list's flat colour in the body objects (v0.6: the glow's whole sprite drew as solid plates there); what covers it is the body's
    own rear (its lamp housings and lenses), which covers at least LAMP_COVERED of it in every car, object and view."""
    seen = {}
    for c, car in disc_cars:
        for name in ("body", "body_damaged"):
            for view in LAMP_VIEWS:
                n, lamp, covered = lamp_footprint(c, car.objects[name], view)
                assert n > 0, (c.name, view)
                seen[f"{c.name} {name} {view}"] = (n, round(lamp, 4), round(covered, 4))
    record_property("lamp_footprint", seen)
    assert all(lamp == 0.0 for _, lamp, _ in seen.values()), seen
    assert all(covered >= LAMP_COVERED for _, _, covered in seen.values()), seen


def test_the_near_models_show_every_colour_of_their_rear(disc_cars):
    """Fix round 3 (3): an opponent is seen mostly from behind: every colour the disc's near model shows from behind and three
    quarters behind (15 pixels or more at 256) shows in the converted near model there, on at least half as many pixels (the F-1
    70'S's orange tail lamp was lost to the collapse)."""
    for c, car in disc_cars:
        ref, obj = P.opponent_part(c, wheels=False), car.objects["opponent_near"]
        tris, cols, culled = obj.drawn(P.LIVERIES[0])
        for view in ("rear", "three_quarter_rear"):
            frame = P.Frame2D.around(ref.triangles, view, 256)
            _, a = P.rasterise(ref.triangles, frame, ref.colours[P.LIVERIES[0]], np.ones(len(ref), bool), shade=False)
            _, b = P.rasterise(tris, frame, cols, culled, shade=False)
            want, n = np.unique(a.reshape(-1, 3), axis=0, return_counts=True)
            for rgb, k in zip(want, n):
                if k >= 15 and tuple(rgb) != (255, 255, 255):
                    got = int(np.all(b.reshape(-1, 3) == rgb, axis=1).sum())
                    assert got >= k / 2, (c.name, view, k, got)


# Fix round 3 (2b, 2d), round 4 (4): the body and the lighter copy on the owner's disc, pinned so that a later change shows: per
# car and object, the candidate taken and what it leaves out (place and triangles, or the count of faces no gate view sees), and
# for the lighter copy what the whole-pieces candidate would leave out with its share of the body's surface. Three cars have no
# piece the rules let go, so their whole-pieces candidate does not exist.
# Phase 98 (the tail lamps' glow list left out of the body): the faces inside the shell behind the rear axle that the glow's plates
# hid (F-1 70'S, COUPE) are seen now and stay; the CLASSIC's chase candidate now beats its collapse.
F1_OUT = ('the underside, between the axles, low: 6 triangles', 'the underside, behind the rear axle, low: 2 triangles', 'the underside, ahead of the front axle, low: 1 triangle', 'the underside, behind the rear axle, high: 1 triangle')
PROTOTYPE_OUT = ('faces inside the shell, between the axles, high: 13 triangles', 'the underside, between the axles, low: 12 triangles', 'the underside, ahead of the front axle, low: 11 triangles', 'the underside, behind the rear axle, low: 7 triangles', 'the underside, behind the rear axle, high: 6 triangles', 'the underside, between the axles, high: 2 triangles')
COUPE_OUT = ('the underside, between the axles, low: 15 triangles', 'the underside, ahead of the front axle, low: 11 triangles', 'faces inside the shell, ahead of the front axle, low: 2 triangles')
CLASSIC_OUT = ('faces inside the shell, between the axles, high: 19 triangles', 'faces inside the shell, between the axles, low: 9 triangles', 'the underside, ahead of the front axle, high: 2 triangles', 'the underside, behind the rear axle, high: 2 triangles', 'the underside, between the axles, high: 2 triangles', 'the underside, between the axles, low: 2 triangles')
CHOSEN = {                         # fix round 5: what the chase candidate leaves out is only what no camera of the envelope sees
    ("F-1 70'S", "body"): ("chase, hold 0.1", F1_OUT),
    ("F-1 70'S", "body_damaged"): ("chase, hold 0.02", F1_OUT),
    ("PROTOTYPE", "body"): ("chase, hold 50", PROTOTYPE_OUT),
    ("PROTOTYPE", "body_damaged"): ("chase, hold 50", PROTOTYPE_OUT),
    ("COUPE", "body"): ("chase, hold 50", COUPE_OUT),
    ("COUPE", "body_damaged"): ("chase, hold 0.1", COUPE_OUT),
    ("CLASSIC", "body"): ("chase, hold 0.02", CLASSIC_OUT),
    ("CLASSIC", "body_damaged"): ("chase, hold 0.02", CLASSIC_OUT),
}
PIECES = {"CLASSIC": (("front, high, right: 34 triangles", "front, high, left: 34 triangles"), 0.0115)}


def test_the_body_and_lighter_copy_choices_and_what_they_leave_out_are_pinned(disc_cars):
    for c, car in disc_cars:
        for name in ("body", "body_damaged"):
            o = car.objects[name]
            assert (o.chosen, o.left_out) == CHOSEN[(c.name, name)], (c.name, name, o.chosen, o.left_out)
            assert len(o.left_out) == len(set(o.left_out))
            labels = [k.label for k in o.candidates]
            assert len(labels) == len(set(labels)) and "collapse" in labels and o.chosen in labels
            today = next(k for k in o.candidates if k.label == ("pieces, then collapse" if name == "body_damaged" and c.name in PIECES
                                                                  and o.chosen.startswith("pieces") else "collapse"))
            taken = next(k for k in o.candidates if k.label == o.chosen)
            if o.chosen.startswith("chase"):                                     # better in the chase views than today's
                assert P._score(taken) < P._score(today)
        pieces = {k.label: k for k in car.objects["body_damaged"].candidates}.get("pieces, then collapse")
        if c.name in PIECES:
            assert pieces.left_out == PIECES[c.name][0] and pieces.share == pytest.approx(PIECES[c.name][1], abs=0.0005)
        else:
            assert pieces is None
        assert car.objects["body_damaged"].records <= slots.CAPS["body_damaged"] and car.objects["body"].records <= 374


def sheets_folder_allowed(folder: Path, root: Path) -> bool:
    """The project's rule for scratch output: outside the repository, or under its git-ignored `out/`; anything else under the
    repository's root is refused (the whole suite runs from the checkout with its basetemp in `out/`)."""
    f, root = folder.resolve(), root.resolve()
    if f != root and root not in f.parents:
        return True
    out = root / "out"
    return f == out or out in f.parents


def test_the_contact_sheets_guard(tmp_path):
    """The guard of test_the_contact_sheets on made-up paths (no disc): a folder outside the repository and one under its out/ are
    allowed; one elsewhere in the repository (or the root itself) is refused."""
    root = tmp_path / "repo"
    assert sheets_folder_allowed(tmp_path / "scratch" / "sheets", root)
    assert sheets_folder_allowed(root / "out" / "p96" / "bt" / "cars-contact-sheets0", root)
    assert not sheets_folder_allowed(root / "tests" / "sheets", root)
    assert not sheets_folder_allowed(root, root)


def test_the_contact_sheets(disc_cars, disc_draw, tmp_path_factory):
    """Each car's objects drawn flat-shaded from the four views beside the unreduced disc part at the same scale, with records and
    caps printed: PNGs in VR_CARS_CONTACT_SHEETS (scratch), else pytest's temporary folder."""
    pytest.importorskip("PIL")
    folder = Path(os.environ.get("VR_CARS_CONTACT_SHEETS") or tmp_path_factory.mktemp("cars-contact-sheets"))
    folder.mkdir(parents=True, exist_ok=True)
    assert sheets_folder_allowed(folder, Path(__file__).resolve().parents[1]), \
        f"the contact sheets never go into the repository (only under its git-ignored out/): {folder}"
    for c, car in disc_cars:
        path = folder / f"car{c.index}-{c.name.replace(' ', '_').replace(chr(39), '')}.png"
        contact_sheet(c, car, path, disc_draw)
        assert path.stat().st_size > 10_000


SHEET_ROWS = (("body", P.PLAYER), ("body_damaged", P.PLAYER), ("cockpit", P.PLAYER), ("wheel_fl", P.PLAYER), ("wheel_fr", P.PLAYER),
              ("wheel_rl", P.PLAYER), ("wheel_rr", P.PLAYER), ("shadow", P.SHARED), ("shadow_small", P.SHARED),
              ("shadow_damage", P.SHARED), ("opponent_near", "livery1"), ("opponent_near+wheels", "livery1"),
              ("opponent_wheel_set", P.SHARED), ("opponent_far", "livery1"), ("opponent_far_small", "livery1"))
CELL = 180


def contact_sheet(c, car: P.ArcadeCar, path: Path, wheel_draw: WheelDraw) -> None:
    from PIL import Image, ImageDraw
    ref = P.reference_parts(c, wheel_draw)
    img = Image.new("RGB", (CELL * 8 + 12, (CELL + 18) * len(SHEET_ROWS) + 34), (228, 228, 228))
    draw = ImageDraw.Draw(img)
    draw.text((6, 4), f"{car.name}: left, the converted objects as their words draw (one-sided, the disc's RGB colours, the palette "
                      f"comes in stage 2); right, the unreduced disc part at the same scale. Views: {', '.join(P.SHEET_VIEWS)}.", fill=0)
    draw.text((6, 18), f"colour entries {car.colour_entries()} (wheel-set frames sharing one list: "
                       f"{car.colour_entries() - 7 * car.objects['opponent_wheels_0'].records})", fill=0)
    for row, (name, scheme) in enumerate(SHEET_ROWS):
        y = 34 + row * (CELL + 18)
        if name == "opponent_far_small":
            draw.text((6, y), "opponent far at the size the game draws it (beyond about 40 units): 45 and 25 pixels long, side, three "
                              "quarters rear, rear; each pair: built far model, disc model with its wheels (each pixel drawn 2 x 2)", fill=0)
            far, ref_far = car.objects["opponent_far"].drawn(scheme), ref["opponent_far"]
            x = 0
            for px in (45, 25):
                for view in ("side", "three_quarter_rear", "rear"):
                    frame = P.Frame2D.around(ref_far.triangles, view, size=px, margin=0.0)
                    for tris, cols, cull in (far, (ref_far.triangles, ref_far.colours[scheme], np.ones(len(ref_far), bool))):
                        pic = Image.fromarray(P.rasterise(tris, frame, cols, cull)[1]).resize((px * 4 // 2, px * 4 // 2), Image.NEAREST)
                        img.paste(pic, (x, y + 16))
                        x += px * 2 + 6
            continue
        if name == "opponent_wheel_set":
            draw.text((6, y), "opponent wheel set: the eight spin frames 0-7, three-quarter view, each "
                              f"{car.objects['opponent_wheels_0'].records}/{slots.CAPS['opponent_wheels_0']} records", fill=0)
            frame = P.Frame2D.around(car.objects["opponent_wheels_0"].drawn(P.SHARED)[0], "three_quarter", size=CELL)
            for k in range(8):
                tris, cols, cull = car.objects[f"opponent_wheels_{k}"].drawn(P.SHARED)
                img.paste(Image.fromarray(P.rasterise(tris, frame, cols, cull)[1]), (k * CELL + (12 if k >= 4 else 0), y + 16))
            continue
        if name == "opponent_near+wheels":
            near, wheels = car.objects["opponent_near"], car.objects["opponent_wheels_0"]
            t1, c1, k1 = near.drawn(scheme)
            t2, c2, k2 = wheels.drawn(P.SHARED)
            tris = np.concatenate([t1, t2 + np.asarray(wheel_draw.set_lift)])
            cols, cull = np.concatenate([c1, c2]), np.concatenate([k1, k2])
            reference = ref["opponent_far"]
            label = (f"opponent near {near.records}/{slots.CAPS['opponent_near']} + wheel set frame 0 {wheels.records}/"
                     f"{slots.CAPS['opponent_wheels_0']} (x 8 frames), drawn translated as the arcade does; right: elodb with its wheels")
        else:
            obj = car.objects[name]
            tris, cols, cull = obj.drawn(scheme)
            reference = ref[name]
            sil = (f", gate: coverage {obj.worst()[0]:.3f} defect {obj.worst()[1]:.4f} (bounds {P.QUALITY_BOUNDS.get(name, 'none: built')})"
                   if obj.quality else "")
            made = f"from {obj.disc_triangles} triangles / {obj.disc_polygons} polygons" if obj.disc_triangles else "made here"
            label = f"{name}: {obj.records}/{slots.CAPS[name]} records, {obj.polygons} polygons ({made}){sil}"
            if obj.chosen:
                label += f"; candidate taken: {obj.chosen}, {len(obj.left_out)} pieces left out"
        rcols = (np.tile([96, 96, 96], (len(reference), 1)) if name.startswith("shadow")
                 else reference.colours[scheme if scheme in reference.colours else P.PLAYER])
        draw.text((6, y), label, fill=0)
        for v, view in enumerate(P.SHEET_VIEWS):
            frame = P.Frame2D.around(reference.triangles, view, size=CELL)
            _, pic = P.rasterise(tris, frame, cols, cull)
            img.paste(Image.fromarray(pic), (v * CELL, y + 16))
            _, pic = P.rasterise(reference.triangles, frame, np.asarray(rcols), None if name.startswith("shadow") else
                                 np.ones(len(reference), bool))
            img.paste(Image.fromarray(pic), (12 + (4 + v) * CELL, y + 16))
    img.save(path)


def test_a_plate_drawn_from_both_sides_strips_back_to_its_two_faces():
    """Fix round 1 (3): a double-sided plate (a CLASSIC fender) is two faces sharing all their edges; a strip leaving one face by
    an edge must enter the next by that same edge (a strip that entered by another shared edge drew a stray triangle)."""
    from collections import Counter
    front = [((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)), ((1, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0))]
    back = [tuple(reversed(q)) for q in front]
    body = [((0, 0, 0), (0, 1, 0), (0, 1, -1), (0, 0, -1))]          # a face beside the plate, sharing an edge with it
    quads = [P.CarQuad(q, {P.PLAYER: (k, 0, 0)}) for k, q in enumerate(front + back + body)]
    words, records, colours = P.encode(quads, (P.PLAYER,))
    got = polyrom.quads(polyrom.decode_object(words, 0), tex_adr=-1)
    sig = lambda pts: (frozenset(tuple(np.round(c, 4)) for c in pts), tuple(np.round(P._newell(pts), 3)))
    assert Counter(sig(q.p) for q in got) == Counter(sig(q.p) for q in quads)
    by_sig = {sig(q.p): q for q in quads}
    assert all(colours[P.PLAYER][g.tex_adr] == by_sig[sig(g.p)].colours[P.PLAYER] for g in got)


# ---- the gate (fix round 1): it measures the records as drawn and fails on each kind of defect injected into a clean object ----

def gate_part() -> P.Part:
    """A clean object: a coarse body (large faces) with a thin red plate standing on it, wound to be seen from outside."""
    body, buv = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 6, 8)
    plate = []
    for k in range(4):                                         # the plate in four pieces along its length (to break it up)
        t, _ = rod((-0.01, -1.25, -0.6 + 0.3 * k), (0.01, -0.85, -0.3 + 0.3 * k))
        plate.append(t)
    m = mesh([(body, buv)] + [(t, np.full((len(t), 3, 2), 0.35)) for t in plate], "Form00.tm2")
    car = synthetic_car()
    return P.part_from_mesh(m, {P.PLAYER: m.colours(car.schemes.player)})


def gate_of(part: P.Part, quads: list) -> tuple[float, float]:
    return P._object("gate", quads, (P.PLAYER,), 100_000, reference=part).worst()


def test_the_gate_passes_the_clean_object():
    part = gate_part()
    cov, defect = gate_of(part, P.to_quads(part))
    assert cov < 0.002 and defect < 0.002


def _big_body_face(quads):
    return max(range(len(quads)), key=lambda i: np.linalg.norm(np.cross(np.subtract(quads[i].p[2], quads[i].p[0]),
                                                                          np.subtract(quads[i].p[3], quads[i].p[1]))))


@pytest.mark.parametrize("defect", ["one face reversed", "a hole inside the outline", "a thin part lost", "a part left as fragments",
                                    "a face in the wrong colour"])
def test_the_gate_fails_on_an_injected_defect(defect):
    part = gate_part()
    quads = P.to_quads(part)
    big, plate = _big_body_face(quads), [i for i, q in enumerate(quads) if min(p[1] for p in q.p) > 0.8]
    assert plate
    if defect == "one face reversed":
        q = quads[big]
        quads[big] = P.CarQuad(tuple(reversed(q.p)), q.colours)
    elif defect == "a hole inside the outline":
        del quads[big]
    elif defect == "a thin part lost":
        quads = [q for i, q in enumerate(quads) if i not in plate]
    elif defect == "a part left as fragments":
        middle = [i for i in plate if -0.3 < np.mean([p[2] for p in quads[i].p]) < 0.3]
        quads = [q for i, q in enumerate(quads) if i not in middle]
    else:
        q = quads[big]
        quads[big] = P.CarQuad(q.p, {P.PLAYER: tuple(255 - int(v) for v in q.colours[P.PLAYER])})
    cov, worst = gate_of(part, quads)
    assert worst > P.QUALITY_BOUNDS["body"][1], (defect, cov, worst)


# ---- the built wheels are closed (fix round 1) -------------------------------------------------------------------------------------

def _open_share(tris, culled) -> float:
    """The most, over every gate view, of the pixels the object covers drawn from both sides and not drawn one-sided (an open side
    shows as such pixels: through it the inside faces, turned away, are not drawn)."""
    worst = 0.0
    for view in P.GATE_VIEWS:
        frame = P.Frame2D.around(tris, view, size=160)
        both, _ = P.rasterise(tris, frame)
        one, _ = P.rasterise(tris, frame, culled=culled)
        worst = max(worst, float((both & ~one).sum()) / max(1, int(both.sum())))
    return worst


def test_every_built_wheel_is_closed(synthetic):
    """The player's wheels, the opponents' wheel set (every frame) and the far model's box wheels, drawn one-sided from their
    records, show no open side from any of the gate's views."""
    c, car = synthetic
    names = [f"wheel_{w}" for w in disc_car.WHEELS] + [f"opponent_wheels_{k}" for k in range(P.WHEEL_SET_FRAMES)]
    for name in names:
        obj = car.objects[name]
        tris, _, culled = obj.drawn(next(iter(obj.colours)))
        assert _open_share(tris, culled) < 0.005, name


# ---- fix round 2: the wheels show their turn; the damaged copy leaves out whole small pieces -------------------------------------

def _same_outline_other_picture(a, b, view: str = "side") -> tuple[float, float]:
    """(share of pixels covered by one drawing only, share of the covered pixels whose colour differs): two drawings of a wheel,
    unshaded, framed alike."""
    frame = P.Frame2D.around(a[0], view, 200)
    ca, pa = P.rasterise(a[0], frame, a[1], a[2], shade=False)
    cb, pb = P.rasterise(b[0], frame, b[1], b[2], shade=False)
    both = ca & cb
    return float((ca ^ cb).sum()) / ca.sum(), float((pa != pb).any(axis=2)[both].sum()) / both.sum()


def test_the_wheels_show_their_turn(synthetic):
    """Fix round 3 (4a): a wheel turned by one sector of its outer ring has the same outline (a regular prism) and only its marks
    (the ring's sectors alternating the disc wheel's rim grey and its dark) tell the two apart: the opponents' wheel set's frames 0
    and 4 (4 x DRAW's step = one hexagon sector), the player's wheel drawn turned by one of its sectors. Drawn unshaded, the outlines
    match and the pictures differ; without the marks they would be the same picture."""
    c, car = synthetic
    a = car.objects["opponent_wheels_0"].drawn(P.SHARED)
    b = car.objects["opponent_wheels_4"].drawn(P.SHARED)
    assert round(4 * abs(DRAW.set_step), 9) == round(2 * math.pi / P.WHEEL_SET_SIDES, 9)
    outline, picture = _same_outline_other_picture(a, b)
    assert outline < 0.005 and picture > 0.05, (outline, picture)
    tris, cols, cull = car.objects["wheel_fl"].drawn(P.PLAYER)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    tread = np.abs(n[:, 0]) < 1e-6 * np.linalg.norm(n, axis=1)                  # the tread's faces: normals across the axle
    sides = len({tuple(np.round(cols[i], 0)) + tuple(np.round(tris[i].mean(axis=0), 3)) for i in np.nonzero(tread)[0]}) // 2
    t = 2 * math.pi / sides
    turn = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
    outline, picture = _same_outline_other_picture((tris, cols, cull), (tris @ turn.T, cols, cull))
    assert outline < 0.005 and picture > 0.05, (sides, outline, picture)


def test_mirror_twins_are_reduced_together():
    """Fix round 4 (3): a piece and its mirror image (end plates) are kept, flattened or lost together by the reduction, never one
    side only, even when the part as a whole is not its own mirror image (a bump on one side)."""
    body, buv = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 12, 14)
    bump, _ = ellipsoid((0.4, -0.85, 0.3), (0.15, 0.1, 0.3), 4, 6)
    parts, plates = [(body, buv), (bump, np.full((len(bump), 3, 2), 0.6))], []
    for k in range(4):
        for sx in (1, -1):
            t, _ = rod((sx * 0.8 - 0.005, -0.95, 1.2 + 0.2 * k), (sx * 0.8 + 0.005, -0.7, 1.35 + 0.2 * k))
            plates.append((sx, k, t))
            parts.append((t, np.full((12, 3, 2), 0.35)))
    m = mesh(parts, "Form00.tm2")
    part = P.part_from_mesh(m, {P.PLAYER: m.colours(synthetic_car().schemes.player)})
    assert not P.symmetric(part)
    for cap in (80, 120):
        kept = P.fit(part, cap).part
        assert P.records_of(P.to_quads(kept)) <= cap
        centre = kept.triangles.mean(axis=1)
        for k in range(4):
            seen = {}
            for sx, kk, t in plates:
                if kk == k:
                    a = P.to_arcade(t.reshape(-1, 3))
                    sel = np.all((centre >= a.min(axis=0) - 0.02) & (centre <= a.max(axis=0) + 0.02), axis=1)
                    seen[sx] = (int(sel.sum()), {tuple(np.round(p * [sx, 1, 1], 3)) for p in kept.triangles[sel].reshape(-1, 3)})
            assert seen[1] == seen[-1], (cap, k, seen[1][0], seen[-1][0])


def arched_car():
    """(part, placed wheels, the arch walls' triangle indices): a box body with a slot for a wheel in each side (the slot's front
    wall faces backward, hidden straight behind by the block behind it, edge-on from the side and from above, seen by the gate's
    one three-quarter-rear view on one side only), and a wheel in each slot."""
    parts = [rod((-0.5, -0.9, -2.0), (0.5, -0.1, 2.0))]
    for x0, x1 in ((0.5, 0.8), (-0.8, -0.5)):
        parts += [rod((x0, -0.9, -2.0), (x1, -0.1, -0.6)), rod((x0, -0.9, 0.6), (x1, -0.1, 2.0))]
    m = mesh(parts, "Form00.tm2")
    part = P.part_from_mesh(m, {P.PLAYER: m.colours(synthetic_car().schemes.player)})
    wheel = mesh([cylinder(0.35, -0.12, 0.12)], "Form_t.tm2")
    cols = {P.PLAYER: wheel.colours(synthetic_car().schemes.tyres)}
    wheels = P.Part.join([P.part_from_mesh(wheel, cols, offset=(sx * 0.65, -0.35, 0.0)) for sx in (1, -1)])
    t = part.triangles
    walls = np.nonzero(np.all(np.isclose(t[..., 2], 0.6), axis=1) & np.all(np.abs(t[..., 0]) >= 0.5 - 1e-6, axis=1))[0]
    return part, wheels, walls


def test_the_chase_candidate_keeps_what_an_off_axis_camera_sees():
    """Fix round 5 (1a, 1c): a face may be left out whole only if no camera of the envelope sees it (every heading 15 degrees
    apart, every pitch from level to 60 degrees above, 10 degrees apart; the wheels in place): the slots' front walls, hidden in
    the gate's seven views on one side, are seen off-axis from behind and stay; only faces no camera sees go."""
    part, wheels, walls = arched_car()
    assert len(walls) == 4                                                       # two triangles a side
    assert not P.seen_faces(part, views=P.GATE_VIEWS)[walls].all()                # the seven views miss a wall
    seen = P.seen_faces(part, occluders=wheels)
    assert seen[walls].all()
    under = np.all(np.isclose(part.triangles[..., 1], 0.1), axis=1)              # the floors face the ground: no camera
    assert not seen[under].any()
    names = P.describe_faces(part, ~seen, wheels)
    assert sum(int(n.rsplit(": ", 1)[1].split()[0]) for n in names) == int((~seen).sum())
    assert all(n.startswith(("the underside", "faces inside the shell")) for n in names)


def test_the_chase_candidate_leaves_out_what_no_view_sees_and_is_taken_only_when_better():
    """Fix round 4 (4): the body's chase candidate leaves out whole the faces no view of the gate sees (a floor's underside) and
    holds the rear face; it is taken only when it scores better in the chase views than today's object, its gate no worse than
    today's (rounded up) or the bound; every candidate's numbers are kept."""
    body, buv = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 16, 20)
    floor = (np.array([[(-0.5, -0.15, -1.5), (0.5, -0.15, -1.5), (0.5, -0.15, 1.5)], [(-0.5, -0.15, -1.5), (0.5, -0.15, 1.5),
                                                                                       (-0.5, -0.15, 1.5)]]), np.full((2, 3, 2), 0.6))
    m = mesh([(body, buv), floor], "Form00.tm2")
    normals = m.normals.copy()
    normals[-2:] = (0.0, 1.0, 0.0)                                               # the floor faces the ground (model y down)
    m = __import__("dataclasses").replace(m, normals=normals)
    part = P.part_from_mesh(m, {P.PLAYER: m.colours(synthetic_car().schemes.player)})
    seen = P.seen_faces(part)
    under = np.all(np.isclose(part.triangles[..., 1], 0.15), axis=1)
    assert under.sum() == 2 and not seen[under].any() and seen[~under].mean() > 0.4
    obj = P.body_object("body", part, 150)
    assert obj.records <= 150
    labels = {k.label: k for k in obj.candidates}
    today = labels["collapse"]
    chase = [labels[f"chase, hold {w:g}"] for w in P.CHASE_HOLDS if f"chase, hold {w:g}" in labels]
    assert chase                                                                  # weighed, the strongest hold first
    expected = next((k.label for k in chase if P._score(k) < P._score(today) and not k.over), "collapse")
    assert obj.chosen == expected, (obj.chosen, [(k.label, P._score(k), k.over) for k in obj.candidates])
    for k in chase[:[k.label for k in chase].index(expected) if expected != "collapse" else len(chase)]:
        assert P._score(k) >= P._score(today) or k.over                           # every stronger hold failed the rule
    if expected != "collapse":
        assert obj.left_out and all(n.startswith(("the underside", "faces inside the shell")) for n in obj.left_out)
    else:
        assert obj.left_out == ()


def test_a_front_wing_is_never_left_out():
    """Fix round 4 (1): a wing's plane, its end plates and its supports are never left out, at the front as at the rear, by what the
    piece is (a horizontal plate, and what stands on it), whatever its size: here a front wing in two halves with small end plates
    and a small support, all under the size bound."""
    body, buv = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 12, 14)
    wing = {
        "plane, right": rod((0.2, -0.46, -1.9), (0.9, -0.44, -1.7))[0],          # model front is -z: the nose, low
        "plane, left": rod((-0.9, -0.46, -1.9), (-0.2, -0.44, -1.7))[0],
        "end plate, right": rod((0.9, -0.5, -1.85), (0.91, -0.4, -1.75))[0],
        "end plate, left": rod((-0.91, -0.5, -1.85), (-0.9, -0.4, -1.75))[0],
        "support": rod((0.6, -0.56, -1.82), (0.61, -0.46, -1.78))[0],            # under the right plane only (no twin)
    }
    lamp, _ = rod((0.0, -0.93, 0.0), (0.04, -0.89, 0.04))                       # a small piece the rules let go
    m = mesh([(body, buv), (lamp, np.full((12, 3, 2), 0.35))] + [(t, np.full((len(t), 3, 2), 0.35)) for t in wing.values()],
             "Form00.tm2")
    part = P.part_from_mesh(m, {P.PLAYER: m.colours(synthetic_car().schemes.player)})
    rules = P.piece_rules(part)
    small = [i for i in range(1, len(rules.pieces)) if rules.area[i] <= P.REMOVABLE_AREA]
    assert len(small) >= 4                                                     # the end plates, the support, the lamp
    kept, out, _ = P.fit_by_parts(part, 50)
    assert len(out) == 1 and out[0].endswith(f"{len(lamp)} triangles") and "middle" in out[0], out
    assert len(kept) == len(part) - len(lamp)
    assert sum(1 for why in rules.protected.values() if why == "wing") == len(wing)


def test_the_lighter_copy_leaves_out_only_what_the_rules_allow():
    """Fix round 3 (2c, 2d): a small piece on the body goes; never a piece on the rear face, an arm reaching into a wheel or the
    fender the wheel holds up; a piece goes with what it alone holds up (a stalk with its lamp), with its mirror image, and each
    piece is named once (a lamp whose mirror image already went with its stalk is not named twice)."""
    body, buv = ellipsoid((0, -0.5, 0), (0.75, 0.4, 2.1), 12, 14)
    small = lambda c: ellipsoid(c, (0.05, 0.03, 0.03), 2, 4)[0]
    pieces = {
        "front lamp": rod((0.0, -0.93, -1.0), (0.04, -0.89, -0.96))[0],          # on the body's top, toward the front
        "rear lamp": rod((-0.1, -0.55, 2.08), (0.1, -0.45, 2.12))[0],            # on the tail, seen from behind
        "arm": rod((0.5, -0.37, -1.27), (0.85, -0.33, -1.23))[0],                 # from inside the body into the wheel
        "fender": rod((0.75, -0.75, -1.6), (1.05, -0.72, -0.9))[0],               # over the wheel, held by it
        "stalk": rod((-0.445, -0.75, -1.495), (-0.435, -0.66, -1.485))[0],        # out of the body's top, left (the smallest)
        "stalk's lamp": small((-0.44, -0.78, -1.49)),                             # on the stalk only
        "lamp's image": small((0.44, -0.78, -1.49)),                              # its mirror image, on nothing
    }
    m = mesh([(body, buv)] + [(t, np.full((len(t), 3, 2), 0.35)) for t in pieces.values()], "Form00.tm2")
    part = P.part_from_mesh(m, {P.PLAYER: m.colours(synthetic_car().schemes.player)})
    wheel = mesh([cylinder(0.35, -0.15, 0.15)], "Form_t.tm2")
    wheels = [P.part_from_mesh(wheel, {P.PLAYER: np.zeros((len(wheel.triangles), 3), np.uint8)}, offset=(0.9, -0.35, -1.25))]
    kept, out, share = P.fit_by_parts(part, 50, wheels)
    assert len(out) == len(set(out)) == 4, out                                   # each piece named once
    lamp = len(pieces["stalk's lamp"])
    assert sorted(n.split(": ")[1] for n in out) == sorted(["12 triangles"] * 2 + [f"{lamp} triangles"] * 2)
    gone = len(pieces["front lamp"]) + len(pieces["stalk"]) + 2 * lamp
    assert len(kept) == len(part) - gone                                        # the rear lamp, the arm and the fender stay
    assert 0 < share < 4 * P.REMOVABLE_AREA
    ax = np.abs(kept.triangles[..., 0])
    assert ax.max() > 1.0                                                       # (the arcade frame) the fender is there


