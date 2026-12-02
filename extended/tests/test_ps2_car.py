"""Cars stage 1: `vrtools.ps2.car` reads a disc car. Synthetic archives and a synthetic program built here (no disc data); the owner's
disc only through VR_PS2_DISC (skip without it, fail under VR_REQUIRE_REFERENCE_SETS=1)."""
import struct

import numpy as np
import pytest

from tests.reference_sets import required_ps2_disc
from tests.test_ps2 import archive, model_file, pac_file
from vrtools.ps2 import Ps2ReadError, car, model
from vrtools.saturn.iso import IsoError

# ---- synthetic files -------------------------------------------------------------------------------------------------------------

SEGMENT = (0x100, 0x1EC000, 0x2000)          # (file offset, address, size) of the synthetic program's one loaded segment


def tim2(width: int, height: int, colours: list[tuple[int, int, int, int]], pixels: np.ndarray | None = None) -> bytes:
    """A 4-bit TIM2 picture: the 64-byte header (magic, pixel format 4 at 0x23, width at 0x24), the pixels, a 16-entry CLUT."""
    head = bytearray(64)
    head[:4] = b"TIM2"
    head[0x23] = 4
    struct.pack_into("<HH", head, 0x24, width, height)
    px = np.zeros((height, width), np.uint8) if pixels is None else pixels.astype(np.uint8)
    flat = px.reshape(-1)
    packed = (flat[0::2] | (flat[1::2] << 4)).astype(np.uint8)
    clut = np.zeros((16, 4), np.uint8)
    clut[:len(colours)] = colours
    return bytes(head) + packed.tobytes() + clut.tobytes()


def elf(tables: dict[int, np.ndarray]) -> bytes:
    """A little ELF image whose one PT_LOAD segment (SEGMENT) holds `tables` (address: float32 values)."""
    offset, address, size = SEGMENT
    data = bytearray(offset + size)
    data[:4] = b"\x7fELF"
    struct.pack_into("<I", data, 0x1C, 0x34)                     # e_phoff
    struct.pack_into("<HH", data, 0x2A, 32, 1)                   # e_phentsize, e_phnum
    struct.pack_into("<8I", data, 0x34, 1, offset, address, address, size, size, 5, 16)
    for at, values in tables.items():
        raw = np.asarray(values, "<f4").tobytes()
        data[offset + at - address:offset + at - address + len(raw)] = raw
    return bytes(data)


def cylinder(radius: float, x0: float, x1: float, sides: int = 8) -> np.ndarray:
    """Triangles of a closed cylinder along x (the hub at the origin)."""
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = lambda x: np.stack([np.full(sides, x), radius * np.sin(a), radius * np.cos(a)], 1)
    r0, r1 = ring(x0), ring(x1)
    tris = []
    for k in range(sides):
        j = (k + 1) % sides
        tris += [(r0[k], r1[k], r1[j]), (r0[k], r1[j], r0[j]), ((x0, 0, 0), r0[j], r0[k]), ((x1, 0, 0), r1[k], r1[j])]
    return np.array(tris, float)


def box(lo, hi) -> np.ndarray:
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    c = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([t for a, b, cc, d in faces for t in ((c[a], c[b], c[cc]), (c[a], c[cc], c[d]))], float)


HUBS = np.array([[-0.9, 0.35, 1.25, 0], [0.9, 0.35, 1.25, 0], [-0.9, 0.36, -1.15, 0], [0.9, 0.36, -1.15, 0]])   # program frame (y up, +z ahead)
EYE = np.array([0.1, 0.5, -0.3, 1.0])
LOOK = np.array([0.1, 0.5, -0.4, 1.0])


def car_files(index: int = 1) -> dict[str, bytes]:
    """{disc path: bytes} of a whole synthetic car `index`: both archives, every member read_car reads, and the program."""
    n = f"{index:02d}"
    uvs = lambda tris: np.full((len(tris), 3, 2), 0.1)
    body = box((-0.7, -0.9, -2.0), (0.7, -0.1, 2.0))
    wheel = cylinder(0.3, -0.15, 0.15)
    form = tim2(4, 4, [(200, 30, 30, 128)] + [(40, 40, 40, 128)] * 15)
    members = [(f"car{n}.bin", model_file(body, uvs(body), texture="Form00.tm2")),
               (f"car{n}_Dr.bin", model_file(body[:6], uvs(body[:6]), texture="Form00.tm2")),
               (f"car{n}tl.bin", model_file(body[:2], uvs(body[:2]), texture=f"car{n}tl.tm2")),
               (f"car{n}tl.TM2", tim2(4, 4, [(255, 255, 255, 128)])),
               ("Form_t.tm2", tim2(4, 4, [(30, 30, 30, 128)])), ("Form00.tm2", form)]
    members += [(f"car{n}_{w}.bin", model_file(wheel, uvs(wheel), texture="Form_t.tm2")) for w in car.WHEELS]
    care = [(f"elodb{n}.bin", model_file(body, uvs(body), texture="Form00.tm2"))]
    care += [(f"Form{s}.tm2", form) for s in car.OPPONENT_SCHEMES]
    hubs = np.zeros((car.CARS, 4, 4))
    hubs[index] = HUBS
    eyes, looks = np.zeros((car.CARS, 4)), np.zeros((car.CARS, 4))
    eyes[index], looks[index] = EYE, LOOK
    return {f"DATA/CAR/CAR{n}.PAC": pac_file(archive(members)), f"DATA/CAR/CARE{n}.PAC": pac_file(archive(care)),
            car.EXECUTABLE: elf({car.HUBS: hubs, car.EYE: eyes, car.LOOK: looks})}


class FakeDisc:
    """`read(path)` from a dict, raising IsoError for a missing path (as `disc.Ps2Disc` does)."""

    def __init__(self, files: dict[str, bytes]):
        self.files = files

    def read(self, path: str) -> bytes:
        if path not in self.files:
            raise IsoError(f"fake.iso: no file {path!r}")
        return self.files[path]


# ---- on synthetic files ----------------------------------------------------------------------------------------------------------

def test_the_bit_31_format_word_is_read():
    """The F-1's wheel lists carry format 0x80001813 ([P] §1.3): read as 0x1813, the word kept as stored."""
    tris = cylinder(0.25, -0.15, 0.15)
    ms = model.meshes(model_file(tris, np.full((len(tris), 3, 2), 0.5), fmt=0x80001813, texture="Form_t.tm2"))
    assert len(ms) == 1 and len(ms[0]) == len(tris) and ms[0].format == 0x80001813
    np.testing.assert_allclose(ms[0].triangles, tris, atol=1e-6)


def test_a_synthetic_car_reads_with_its_places_in_the_models_frame():
    c = car.read_car(FakeDisc(car_files(1)), 1)
    assert c.name == "F-1 70'S" and len(c.body) == 12 and len(c.opponent) == 12 and len(c.wheels) == 4
    for w, hub in zip(c.wheels, HUBS):
        assert w.hub == pytest.approx((-hub[0], -hub[1], -hub[2]))          # program (y up, +z ahead, left −x) → model
        assert w.radius == pytest.approx(hub[1]) and w.width == pytest.approx(0.3, abs=1e-6)
        assert w.mesh_radius() == pytest.approx(0.3, abs=1e-6)
    assert c.eye == pytest.approx(tuple(-EYE[:3])) and c.look == pytest.approx(tuple(-LOOK[:3]))
    assert len(c.schemes.opponents) == len(car.OPPONENT_SCHEMES)
    assert c.body.colours(c.schemes.player).tolist() == [[200, 30, 30]] * 12
    assert c.lamp_colour == (128, 128, 128)                     # a white picture × the synthetic corners' grey 64 (0.5 of 128)
    assert c.body.flat(c.schemes.player).all()


@pytest.mark.parametrize("damage,named", [
    (lambda f: f.pop("DATA/CAR/CAR01.PAC"), "CAR01.PAC"),
    (lambda f: f.update({"DATA/CAR/CARE01.PAC": f["DATA/CAR/CARE01.PAC"][:200]}), "CARE01.PAC"),
    (lambda f: f.update({"DATA/CAR/CAR01.PAC": f["DATA/CAR/CAR01.PAC"][:7]}), "CAR01.PAC"),
    (lambda f: f.pop(car.EXECUTABLE), car.EXECUTABLE),
    (lambda f: f.update({car.EXECUTABLE: f[car.EXECUTABLE][:0x200]}), car.EXECUTABLE),
])
def test_a_missing_or_short_file_raises_naming_it(damage, named):
    files = car_files(1)
    damage(files)
    with pytest.raises(Ps2ReadError, match=named.replace(".", r"\.")):
        car.read_car(FakeDisc(files), 1)


def test_a_missing_member_raises_naming_it():
    files = car_files(1)
    image = archive([(n, d) for n, d in _members(files["DATA/CAR/CAR01.PAC"]) if n != "car01_rl.bin"])
    files["DATA/CAR/CAR01.PAC"] = pac_file(image)
    with pytest.raises(Ps2ReadError, match=r"CAR01\.PAC.*car01_rl\.bin"):
        car.read_car(FakeDisc(files), 1)


def _members(pac_bytes: bytes) -> list[tuple[str, bytes]]:
    from vrtools.ps2 import pac
    return list(pac.read_pac(pac_bytes).items())


def _width_zero(files: dict[str, bytes], index: int = 1) -> dict[str, bytes]:
    """`files` with car `index`'s tyre picture damaged: its TIM2 header says width 0 (the picture reader divides by it)."""
    path = f"DATA/CAR/CAR{index:02d}.PAC"
    members = []
    for n, d in _members(files[path]):
        if n == "Form_t.tm2":
            d = d[:0x24] + b"\0\0" + d[0x26:]
        members.append((n, d))
    return {**files, path: pac_file(archive(members))}


def test_damaged_content_raises_naming_the_file():
    """The whole-branch review's M2: a member whose content the readers did not foresee (a picture of width 0) is a Ps2ReadError
    naming the archive and the member, not the reader's own exception."""
    with pytest.raises(Ps2ReadError, match=r"DATA/CAR/CAR01\.PAC/Form_t\.tm2: damaged \(ZeroDivisionError"):
        car.read_car(FakeDisc(_width_zero(car_files(1))), 1)


def test_the_inputs_check_names_a_damaged_car_without_a_traceback(monkeypatch, tmp_path):
    """pack.check_ps2 (the build's and `vrtools check`'s first look at the disc): a damaged car is a problem naming the car and the
    file, the others' too, and the build's way out without the cars (cars.NO_CARS) is noted once; an error the reader does not
    raise (anything else) is a problem naming the car and its files, not a traceback."""
    from vrtools.arcade import cars, pack
    files = {"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLPM_624.43;1\n", **_width_zero(car_files(1))}
    image = tmp_path / "disc.iso"
    image.write_bytes(b"")
    monkeypatch.setattr("vrtools.ps2.disc.bin_of", lambda path: path)
    monkeypatch.setattr("vrtools.ps2.disc.Ps2Disc", lambda path: FakeDisc(files))
    monkeypatch.setattr("vrtools.ps2.course.load_from_disc", lambda disc, index: None)
    problems, notes = pack.check_ps2(image, pack.PS2)
    assert any("car 1 (F-1 70'S) cannot be read: DATA/CAR/CAR01.PAC/Form_t.tm2: damaged" in p for p in problems), problems
    assert any("car 2 (PROTOTYPE) cannot be read: DATA/CAR/CAR02.PAC" in p for p in problems), problems
    assert notes.count(cars.NO_CARS) == 1, notes

    def odd(disc, index):
        raise IndexError("list index out of range")
    monkeypatch.setattr(car, "read_car", odd)
    problems, notes = pack.check_ps2(image, pack.PS2)
    assert any("car 3 (COUPE) cannot be read: IndexError: list index out of range (its files: DATA/CAR/CAR03.PAC, "
               "DATA/CAR/CARE03.PAC, SLPM_624.43)" in p for p in problems), problems


def test_the_conversion_names_a_damaged_car(monkeypatch):
    """cars.convert_cars: a car whose content is damaged stops it with a CarsError (a PatchError: the build prints "build failed"
    and the way out) naming the car and the file; an error of the conversion that is not its own (anything else) names the car and
    its files. The wheel draw is a stand-in (no ROM here)."""
    from types import SimpleNamespace
    from vrtools.arcade import cars
    from vrtools.convert import ps2car
    monkeypatch.setattr("vrtools.arcade.cars.wheels.read_wheel_draw", lambda rs: "the wheel draw")
    with pytest.raises(cars.CarsError, match=r"car 1 \(F-1 70'S\) cannot be converted: DATA/CAR/CAR01\.PAC/Form_t\.tm2: damaged"):
        cars.convert_cars(FakeDisc({**car_files(0), **_width_zero(car_files(1))}), "the set")
    monkeypatch.setattr(car, "read_car", lambda disc, index: SimpleNamespace(index=index, eye=(0.0, 0.0, 0.0)))

    def convert(c, draw):
        if c.index == 2:
            raise FloatingPointError("overflow encountered in multiply")
        return SimpleNamespace(index=c.index)
    monkeypatch.setattr(ps2car, "convert_car", convert)
    with pytest.raises(cars.CarsError, match=r"car 2 \(PROTOTYPE\) cannot be converted: FloatingPointError: overflow encountered in "
                                             r"multiply \(its files on the disc: DATA/CAR/CAR02\.PAC, DATA/CAR/CARE02\.PAC, SLPM_624\.43\)"):
        cars.convert_cars("the disc", "the set")


# ---- with the disc ---------------------------------------------------------------------------------------------------------------

RADIUS_TOLERANCE = {("CLASSIC", "rl"): 0.003, ("CLASSIC", "rr"): 0.003}   # measured over 0.002 there ([P] §2.1 rounds to "0.001-0.002")


@pytest.fixture(scope="module")
def disc():
    from vrtools.ps2.disc import Ps2Disc
    return Ps2Disc(required_ps2_disc())


def test_five_cars_read(disc):
    cars = [car.read_car(disc, i) for i in range(car.CARS)]
    assert [c.name for c in cars] == list(car.NAMES)
    for c in cars:
        assert len(c.body) > 500 and len(c.drivers_view) > 400 and len(c.opponent) > 190 and len(c.tail_lamps) >= 6
        assert c.body.texture.lower().startswith(car.scheme_prefix(c.index).lower())
        for w in c.wheels:
            tolerance = RADIUS_TOLERANCE.get((c.name, w.name), 0.002)
            assert abs(w.radius - w.mesh_radius()) <= tolerance, (c.name, w.name, w.radius, w.mesh_radius())
            assert w.hub[1] == pytest.approx(-w.radius)                     # the hub one radius above the ground (y down)
        rl, rr = c.wheels[2], c.wheels[3]
        assert rl.hub[0] > 0 > rr.hub[0]                                    # left is +x in the models' frame ([P] §2)
        xs = rl.mesh.triangles[..., 0] + rl.hub[0]
        assert xs.max() > c.body.triangles[..., 0].max() - 0.05             # the rear wheel reaches the body's side, not inside it


SHADED_TRIANGLES = {"CLASSIC": 6}       # [P] §3: 869 of the CLASSIC body's 875 triangles are flat; six lie on a shaded cell


def test_every_body_triangle_has_one_flat_colour(disc):
    """Every body triangle samples one swatch (corners and centroid), but the CLASSIC's six on a shaded cell ([P] §3), which take
    the cell's mean under them: every triangle gets one colour."""
    for i in range(car.CARS):
        c = car.read_car(disc, i)
        flat = c.body.flat(c.schemes.player)
        assert int((~flat).sum()) == SHADED_TRIANGLES.get(c.name, 0), (c.name, int((~flat).sum()))
        assert c.body.colours(c.schemes.player).shape == (len(c.body), 3)
