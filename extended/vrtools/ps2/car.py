"""One of the disc's five cars, read for the arcade conversion (cars stage 1; the cars' PS2 recon = [P], a document that is not published).

A car's files ([P] §1.1): `DATA/CAR/CAR0N.PAC` holds the player's body `car0N.bin`, the driver's-view body `car0N_Dr.bin`, the tail
lamps' glow `car0Ntl.bin` (a real picture, `car0Ntl.TM2`: the brake glow, a soft sprite the PS2 fades in by vertex alpha with the
brake, not a body part; read and checked here, not drawn by the conversion), the four wheels `car0N_fl/_fr/_rl/_rr.bin` (each in its hub's own frame, the
tyre picture `Form_t.tm2`) and the nine colour schemes `Form00..07, 0e` (`FormEx..` for car 4); `DATA/CAR/CARE0N.PAC` the opponents'
models (`elodb0N.bin`, the lighter, wheels included) and their own nine schemes. The places are in the PS2 program `SLPM_624.43`, not in
the model files ([P] §2): the hubs table HUBS (5 cars × 4 wheels × (x, y, z, 0) float32, FL FR RL RR), the eye EYE and the look point
LOOK (5 × (x, y, z, w)), all in the program's frame (y up, +z forward, left toward −x: the arcade's own frame), turned here into the
models' frame (y down, ground at y 0, front toward −z, left toward +x, origin between the axles: model = (−x, −y, −z), PROGRAM_TO_MODEL).
[P] §2 wrote model = (x, −y, −z); the x is mirrored as well: with the table's wheels in the order FL FR RL RR (the arcade's own table
`0xfd3856` order), the F-1's rear wheel files, which reach from the hub toward one side only (`car00_rl` toward +x), stand outside the
body only with x mirrored (the stage plan, docs/superpowers/plans/2026-11-27-cars-stage-1-convert.md). Only the addresses and layouts
are held here; the values come from the player's own disc.

Every reader's error is a `Ps2ReadError` naming the file (`CarReadError`)."""
from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np

from vrtools.ps2 import Ps2ReadError, model, pac, picture

CAR_DIR = "DATA/CAR"
EXECUTABLE = "SLPM_624.43"
NAMES = ("F-1", "F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")
CARS = len(NAMES)
WHEELS = ("fl", "fr", "rl", "rr")
HUBS = 0x1ECA90                 # [P] §2.1: float32 (x, y, z, 0) per wheel, FL FR RL RR, per car; y = the wheel's radius
EYE = 0x1ED020                  # [P] §2.2: float32 (x, y, z, w) per car, the driver's eye
LOOK = 0x1ED070                 # [P] §2.2: a point a little ahead of the eye
OPPONENT_SCHEMES = ("00", "01", "02", "03", "04", "05", "06", "07", "0e")   # the nine scheme pictures, the order of the handles
FLAT_TOLERANCE = 6              # a channel's difference within one flat colour: the pairing's colour tolerance (CLASSIC's six
                                # triangles on a shaded cell, [P] §3)
GRID_SAMPLES = 5                # per triangle side: the barycentric grid a non-flat triangle's colour is averaged over

PT_LOAD = 1


class CarReadError(Ps2ReadError):
    pass


@dataclass(frozen=True)
class DiscMesh:
    """A car part: triangles in the model frame and the texture coordinates of their corners; `texture` the picture name the
    list samples (the scheme's `Form..`, the tyres' `Form_t`, the lamps' `car0Ntl`)."""
    triangles: np.ndarray       # (n, 3, 3) float
    uvs: np.ndarray             # (n, 3, 2)
    texture: str
    vertex_rgb: np.ndarray      # (n, 3, 3): the corners' colours as stored (128 = 1.0: the PS2 modulates the picture by them)
    normals: np.ndarray         # (n, 3, 3): the corners' normals as stored (the lit side; every car model winds its corners the
                                # other way round, [P] §1.3)

    def __len__(self) -> int:
        return len(self.triangles)

    def colours(self, pic: picture.Picture) -> np.ndarray:
        """(n, 3) uint8: each triangle's one flat colour, unshaded (the arcade lights each face itself; the PS2's vertex grey is its
        baked light, as the courses' `swatch_colours(shade=False)`): the picture under its mean texture coordinate where the triangle
        is flat (`flat`: every body triangle but six of the CLASSIC's, [P] §3), else the picture's mean over a GRID_SAMPLES grid of
        points in it (the CLASSIC's six lie on a shaded cell)."""
        out = _sample(pic, self.uvs.mean(axis=1)).astype(np.uint8)
        shaded = np.nonzero(~self.flat(pic))[0]
        if len(shaded):
            out[shaded] = np.round(_grid_mean(pic, self.uvs[shaded])).astype(np.uint8)
        return out

    def flat(self, pic: picture.Picture, tolerance: int = FLAT_TOLERANCE) -> np.ndarray:
        """(n,) bool: the triangle samples one colour (within `tolerance` a channel) at its three corners and its centroid ([P] §3's
        test)."""
        uv = np.concatenate([self.uvs, self.uvs.mean(axis=1, keepdims=True)], axis=1)
        rgb = _sample(pic, uv.reshape(-1, 2)).reshape(len(self), 4, 3).astype(int)
        return np.all(np.abs(rgb - rgb[:, :1]) <= tolerance, axis=(1, 2))


def _sample(pic: picture.Picture, uv: np.ndarray) -> np.ndarray:
    """(n, 3) uint8: the picture's colour at each texture coordinate (wrapped)."""
    h, w = pic.pixels.shape
    uv = np.asarray(uv, float) % 1.0
    px = np.clip((uv[:, 0] * w).astype(int), 0, w - 1)
    py = np.clip((uv[:, 1] * h).astype(int), 0, h - 1)
    return pic.rgb()[py, px]


def _barycentric_grid() -> np.ndarray:
    s = GRID_SAMPLES
    return np.array([(i, j, s - 1 - i - j) for i in range(s) for j in range(s - i)], float) / (s - 1)


def _grid_mean(pic: picture.Picture, uvs: np.ndarray) -> np.ndarray:
    """(n, 3) float: the picture's mean colour over a barycentric grid of points in each triangle (texture coordinates (n, 3, 2))."""
    uv = np.einsum("kc,ncd->nkd", _barycentric_grid(), uvs)
    return _sample(pic, uv.reshape(-1, 2)).reshape(len(uvs), -1, 3).astype(float).mean(axis=1)


@dataclass(frozen=True)
class Wheel:
    name: str                   # fl fr rl rr
    mesh: DiscMesh              # in the hub's own frame (the hub at the origin), model axes
    hub: tuple[float, float, float]     # model frame
    radius: float               # the program's (the hub's height above the ground)
    width: float                # the mesh's extent across the car (x)

    def mesh_radius(self) -> float:
        """The wheel file's own radius: the farthest corner from the axle (the x axis through the hub)."""
        p = self.mesh.triangles.reshape(-1, 3)
        return float(np.hypot(p[:, 1], p[:, 2]).max())


@dataclass(frozen=True)
class Schemes:
    player: picture.Picture                     # scheme 0 of `CAR0N` (the player's car, [P] §3)
    opponents: tuple[picture.Picture, ...]      # the `CARE0N` schemes in OPPONENT_SCHEMES order (the opponents' own palettes)
    tyres: picture.Picture                      # `Form_t`


@dataclass(frozen=True)
class DiscCar:
    index: int
    name: str
    body: DiscMesh
    tail_lamps: DiscMesh                        # the brake glow (`car0Ntl`): faded in by vertex alpha on the PS2, not drawn by
                                                # the conversion (found after v0.6: it is no body panel)
    lamp_colour: tuple[int, int, int]           # the glow's picture averaged under its triangles (`lamp_colour`): unused by the
                                                # conversion; reading it reads the glow's picture (`check` names a damaged one)
    drivers_view: DiscMesh
    wheels: tuple[Wheel, ...]                   # FL FR RL RR
    opponent: DiscMesh                          # `elodb0N` (wheels included)
    eye: tuple[float, float, float]             # model frame
    look: tuple[float, float, float]
    schemes: Schemes


def scheme_prefix(index: int) -> str:
    return "FormEx" if index == 4 else "Form"


def files_of(index: int) -> tuple[str, str, str]:
    """The disc files car `index` is read from: its two archives and the program (its places)."""
    n = f"{index:02d}"
    return f"{CAR_DIR}/CAR{n}.PAC", f"{CAR_DIR}/CARE{n}.PAC", EXECUTABLE


def _read(disc, path: str) -> bytes:
    try:
        return disc.read(path)
    except Exception as e:                      # the disc's own errors (IsoError, OSError) name the image, not the car
        raise CarReadError(f"{path}: cannot be read from the PS2 disc ({e})") from e


def _archive(disc, path: str) -> dict[str, bytes]:
    data = _read(disc, path)
    try:
        return pac.read_pac(data)
    except Ps2ReadError as e:
        raise CarReadError(f"{path}: {e}") from e
    except Exception as e:                      # damaged content the archive reader did not foresee (the review's M2)
        raise CarReadError(f"{path}: damaged ({type(e).__name__}: {e})") from e


def _member(files: dict[str, bytes], archive: str, name: str) -> bytes:
    try:
        return pac.find(files, name)
    except KeyError:
        raise CarReadError(f"{archive}: no member {name}") from None


def _mesh(files: dict[str, bytes], archive: str, name: str) -> DiscMesh:
    data = _member(files, archive, name)
    try:
        lists = model.meshes(data)
        if len(lists) != 1:
            raise CarReadError(f"{archive}/{name}: {len(lists)} triangle lists (one expected)")
        m = lists[0]
        return DiscMesh(m.triangles.astype(float), m.uvs.reshape(-1, 3, 2).astype(float), m.texture_name,
                        m.colours[:, :3].reshape(-1, 3, 3).astype(float), m.normals.reshape(-1, 3, 3).astype(float))
    except CarReadError:
        raise
    except Ps2ReadError as e:
        raise CarReadError(f"{archive}/{name}: {e}") from e
    except Exception as e:                      # damaged content the model reader did not foresee (the review's M2)
        raise CarReadError(f"{archive}/{name}: damaged ({type(e).__name__}: {e})") from e


def tim2_picture(data: bytes, where: str) -> picture.Picture:
    """A car picture: these carry a real TIM2 header ([P] §3), whose width and pixel format are read (`picture.decode` takes the
    rest: the 64-byte header, the pixels, the CLUT at the end)."""
    if len(data) < picture.HEADER or data[:4] != b"TIM2":
        raise CarReadError(f"{where}: not a TIM2 picture")
    kind = data[0x23]
    bpp = {4: 4, 5: 8}.get(kind)
    if bpp is None:
        raise CarReadError(f"{where}: TIM2 pixel format {kind} (4-bit or 8-bit indexed expected)")
    width = struct.unpack_from("<H", data, 0x24)[0]
    try:
        return picture.decode(data, width, bpp)
    except Ps2ReadError as e:
        raise CarReadError(f"{where}: {e}") from e
    except Exception as e:                      # damaged content the picture reader did not foresee (the review's M2: width 0)
        raise CarReadError(f"{where}: damaged ({type(e).__name__}: {e})") from e


def _picture(files: dict[str, bytes], archive: str, name: str) -> picture.Picture:
    return tim2_picture(_member(files, archive, name), f"{archive}/{name}")


def program_floats(elf: bytes, address: int, count: int) -> np.ndarray:
    """`count` float32 at the program address `address` of the ELF image (its PT_LOAD segments map addresses to file offsets)."""
    if len(elf) < 0x34 or elf[:4] != b"\x7fELF":
        raise CarReadError(f"{EXECUTABLE}: not an ELF file")
    phoff = struct.unpack_from("<I", elf, 0x1C)[0]
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x2A)
    if phoff + phentsize * phnum > len(elf) or phentsize < 20:
        raise CarReadError(f"{EXECUTABLE}: its segment table runs past its {len(elf)} bytes")
    for k in range(phnum):
        p_type, p_offset, p_vaddr, _, p_filesz = struct.unpack_from("<5I", elf, phoff + k * phentsize)
        if p_type == PT_LOAD and p_vaddr <= address and address + 4 * count <= p_vaddr + p_filesz:
            at = p_offset + address - p_vaddr
            if at + 4 * count > len(elf):
                raise CarReadError(f"{EXECUTABLE}: {len(elf)} bytes, cut short before {at + 4 * count:#x}")
            return np.frombuffer(elf, "<f4", count, at).astype(float)
    raise CarReadError(f"{EXECUTABLE}: no loaded segment holds {4 * count} bytes at {address:#x}")


PROGRAM_TO_MODEL = (-1.0, -1.0, -1.0)   # the program's frame (y up, +z forward, left −x) to the models' (y down, front −z, left +x)


def _model_frame(p) -> tuple[float, float, float]:
    return tuple(float(p[k]) * PROGRAM_TO_MODEL[k] for k in range(3))


def lamp_colour(mesh: DiscMesh, pic: picture.Picture) -> tuple[int, int, int]:
    """The glow list's mean colour: the lamp picture modulated by the corners' colours (texel × colour / 128, as the PS2 draws it),
    averaged over a GRID_SAMPLES grid of barycentric points in each triangle, weighted by the picture's alpha (the lamp's glow; the
    lamp pictures are white with the glow in their alpha and the red in the corners' colours). Unused by the conversion since the
    glow was found not to be a body part (after v0.6): the tests use it to show no converted face takes the glow's colour."""
    h, w = pic.pixels.shape
    bary = _barycentric_grid()
    uv = np.einsum("kc,ncd->nkd", bary, mesh.uvs).reshape(-1, 2) % 1.0
    vertex = np.einsum("kc,ncd->nkd", bary, mesh.vertex_rgb).reshape(-1, 3)
    px = np.clip((uv[:, 0] * w).astype(int), 0, w - 1)
    py = np.clip((uv[:, 1] * h).astype(int), 0, h - 1)
    texel = pic.palette[pic.pixels[py, px]].astype(float)
    rgb = np.clip(texel[:, :3] * vertex / 128.0, 0, 255)
    weight = texel[:, 3] if texel[:, 3].sum() > 0 else np.ones(len(texel))
    mean = (rgb * weight[:, None]).sum(axis=0) / weight.sum()
    return tuple(int(round(v)) for v in mean)


def read_car(disc, index: int) -> DiscCar:
    """Car `index` (0 F-1 … 4 CLASSIC) from an open disc (anything with `read(path) -> bytes`: `disc.Ps2Disc`). CarReadError (a
    Ps2ReadError) naming the file when an archive, a member or the program cannot be read as this reader expects."""
    if not 0 <= index < CARS:
        raise ValueError(f"car index {index}: 0..{CARS - 1}")
    try:
        return _read_car(disc, index)
    except CarReadError:
        raise
    except Exception as e:                      # damaged content past the members' own readers (an empty wheel, the lamps' colour)
        raise CarReadError(f"{', '.join(files_of(index)[:2])}: damaged ({type(e).__name__}: {e})") from e


def _read_car(disc, index: int) -> DiscCar:
    n = f"{index:02d}"
    car_pac, care_pac = f"{CAR_DIR}/CAR{n}.PAC", f"{CAR_DIR}/CARE{n}.PAC"
    a = _archive(disc, car_pac)
    e = _archive(disc, care_pac)
    elf = _read(disc, EXECUTABLE)
    hubs = program_floats(elf, HUBS, CARS * len(WHEELS) * 4).reshape(CARS, len(WHEELS), 4)[index]
    eye = program_floats(elf, EYE, CARS * 4).reshape(CARS, 4)[index]
    look = program_floats(elf, LOOK, CARS * 4).reshape(CARS, 4)[index]
    prefix = scheme_prefix(index)
    tyres = _picture(a, car_pac, "Form_t.tm2")
    wheels = []
    for k, w in enumerate(WHEELS):
        mesh = _mesh(a, car_pac, f"car{n}_{w}.bin")
        xs = mesh.triangles[..., 0]
        wheels.append(Wheel(w, mesh, _model_frame(hubs[k]), float(hubs[k][1]), float(xs.max() - xs.min())))
    lamps = _mesh(a, car_pac, f"car{n}tl.bin")
    schemes = Schemes(_picture(a, car_pac, f"{prefix}00.tm2"),
                      tuple(_picture(e, care_pac, f"{prefix}{s}.tm2") for s in OPPONENT_SCHEMES), tyres)
    return DiscCar(index, NAMES[index], _mesh(a, car_pac, f"car{n}.bin"), lamps,
                   lamp_colour(lamps, _picture(a, car_pac, f"car{n}tl.TM2")), _mesh(a, car_pac, f"car{n}_Dr.bin"), tuple(wheels),
                   _mesh(e, care_pac, f"elodb{n}.bin"), _model_frame(eye), _model_frame(look), schemes)
