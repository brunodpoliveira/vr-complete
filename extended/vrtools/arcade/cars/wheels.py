"""How the arcade program draws the cars' wheels, read from the set (the whole-branch review's C1 and M7, done as stage 3b did the
F-1's wheel table: no value of the arcade program is typed here). The conversion (`convert.ps2car`) authors the four cars' wheels
against what `read_wheel_draw` returns (`cars.convert_cars` reads it from the user's set), and the install checks that the set it
writes into still draws the wheels so (`install`): a set that drew them otherwise would put the converted wheels off their hubs.

What is read, each instruction's form checked byte for byte before its value is taken:
- the player's rear wheels' scale: the wheel draw's two scale commands (the coprocessor's command SCALE, then x, y and z as
  `mov.w #f32, [R24]`), one for each rear wheel: x the same in both, y and z 1 (the conversion narrows the rear wheels' objects
  along x only);
- the opponents' wheel set's translation: the ladder's translate command (TRANSLATE, then x, y, z) just before it draws the set;
- the wheel set's turn: the eight frames the table WHEEL_SET_TABLE names, decoded from the polygon ROM: each frame's four wheels
  are hexagons whose corners all stand at one turn (modulo a sixth of a turn) within TURN_TOLERANCE of a whole degree; frame 0's
  turn and the step between frames (every frame the same step) are taken in whole degrees.
The f32 values are taken as the decimal each stands for (its shortest round-trip form, `np.format_float_positional(unique=True)`),
so that the conversion's arithmetic is the one it was reviewed with."""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

import numpy as np

from vrtools.arcade.cars import layout
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import RomSet

MOV_TO_LIST = (bytes.fromhex("2d80"), bytes.fromhex("78"))   # `mov.w #imm, [R24]` (the coprocessor's FIFO): the bytes round #imm
AM_IMM, AM_QUICK = 0xF4, 0xE0                                # #imm32; the quick immediate #0..#15 (its low nibble)
SCALE, TRANSLATE = 0x09800000, 0x09000000                    # the coprocessor's command words (its commands 0x098, 0x090)
ONE = 0x3F800000                                             # f32 1
REAR_SCALES = {"RL": 0xFF11E1, "RR": 0xFF123D}               # the wheel draw: each rear wheel's SCALE and its three operands
SET_TRANSLATE = 0xFEFCE6                                     # the opponent ladder: TRANSLATE and its three operands, then the set
WHEEL_SET_FRAMES = 8
WHEEL_SET_SIDES = 6                                          # hexagons: a turn is read modulo a sixth of a turn
SECTOR = 360 // WHEEL_SET_SIDES
TURN_TOLERANCE = 0.25                                        # degrees: a corner's turn this near the frame's whole degree
RIM_SHARE = 0.9                                              # a wheel's corners on its tread: this share of its largest radius out
WHEEL_SET_TABLE = next(s.expect for s in layout.SITES if s.name == "wheel set")   # the eight frames' object records


@dataclass(frozen=True)
class WheelDraw:
    """What the arcade program does to the wheels it draws (`read_wheel_draw`)."""
    rear_scale: float                       # the player's rear wheels' x scale: their objects are authored 1/rear_scale as wide
    set_lift: tuple[float, float, float]    # the translation the opponents' wheel set is drawn with: authored against it
    set_angle_deg: int                      # the wheel set's frame 0 turn (atan2(y, z) about the hub, modulo a sector)
    set_step_deg: int                       # the turn from a frame to the next

    @property
    def set_angle(self) -> float:
        return math.radians(self.set_angle_deg)

    @property
    def set_step(self) -> float:
        return math.radians(self.set_step_deg)


def _decimal(raw: int) -> float:
    return float(np.format_float_positional(np.frombuffer(struct.pack("<I", raw), "<f4")[0], unique=True))


def _operand(rs: RomSet, address: int, what: str) -> tuple[int, int]:
    """(the raw 32-bit immediate, the instruction's length) of `mov.w #imm, [R24]` at `address`; PatchError naming `what` else."""
    pre, post = MOV_TO_LIST
    raw = rs.read_v60(address, len(pre) + 5 + len(post))
    if raw[:len(pre)] == pre and raw[len(pre)] == AM_IMM and raw[len(pre) + 5:] == post:
        return struct.unpack_from("<I", raw, len(pre) + 1)[0], len(raw)
    if raw[:len(pre)] == pre and raw[len(pre)] & 0xF0 == AM_QUICK and raw[len(pre) + 1:len(pre) + 2] == post:
        return raw[len(pre)] & 0x0F, len(pre) + 2
    raise PatchError(f"the arcade's wheel draw: {what} ({address:#x}) holds {raw.hex()}, not `mov.w #imm, [R24]`: not the set "
                     "this build reads")


def _command(rs: RomSet, address: int, command: int, what: str) -> list[int]:
    """The three operands of the coprocessor command `command` sent at `address` (four `mov.w #imm, [R24]` in a row)."""
    word, n = _operand(rs, address, what)
    if word != command:
        raise PatchError(f"the arcade's wheel draw: {what} ({address:#x}) sends {word:#x}, not {command:#x}: not the set this build reads")
    out, at = [], address + n
    for axis in "xyz":
        v, n = _operand(rs, at, f"{what}, {axis}")
        out.append(v)
        at += n
    return out


def _frame_turns(rs: RomSet) -> list[int]:
    """Each wheel set frame's turn in whole degrees (0..SECTOR-1): PatchError when a frame is not four hexagons at one turn."""
    from vrtools.arcade.polyrom import PolyError, decode_object, quads
    turns = []
    for k in range(WHEEL_SET_FRAMES):
        record = struct.unpack("<I", rs.read_v60(WHEEL_SET_TABLE + 4 * k, 4))[0]
        poly, _tex, n = struct.unpack("<3I", rs.read_v60(record, 12))
        try:
            pts = np.array([p for q in quads(decode_object(rs.polygons, poly, n)) for p in q.p], float)
        except PolyError as e:
            raise PatchError(f"the arcade's wheel set frame {k} ({record:#x}) cannot be decoded: {e}") from e
        angles = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                w = pts[(np.sign(pts[:, 0]) == sx) & (np.sign(pts[:, 2]) == sz)]
                if len(w) == 0:
                    raise PatchError(f"the arcade's wheel set frame {k} ({record:#x}) has no wheel at x {sx:+d}, z {sz:+d}")
                c = (w.max(axis=0) + w.min(axis=0)) / 2
                r = np.hypot(w[:, 1] - c[1], w[:, 2] - c[2])
                rim = w[r > RIM_SHARE * r.max()]
                angles += [math.degrees(math.atan2(p[1] - c[1], p[2] - c[2])) for p in rim]
        a = np.asarray(angles) % SECTOR
        phase = np.exp(2j * np.pi * a / SECTOR).mean()             # the corners' mean turn on the sector's circle (0 and 59.98 agree)
        turn = round(float(np.angle(phase)) * SECTOR / (2 * np.pi)) % SECTOR
        off = np.abs((a - turn + SECTOR / 2) % SECTOR - SECTOR / 2)
        if off.max() > TURN_TOLERANCE:
            raise PatchError(f"the arcade's wheel set frame {k} ({record:#x}): its wheels' corners are not hexagons at one whole-degree "
                             f"turn (off by {off.max():.3f} degrees, {TURN_TOLERANCE} allowed): not the set this build reads")
        turns.append(turn)
    return turns


def read_wheel_draw(rs: RomSet) -> WheelDraw:
    """The set's WheelDraw (the module docstring); PatchError naming the instruction or the frame that is not as this build reads."""
    scales = {}
    for wheel, at in REAR_SCALES.items():
        x, y, z = _command(rs, at, SCALE, f"the {wheel} wheel's scale")
        if y != ONE or z != ONE:
            raise PatchError(f"the arcade's wheel draw: the {wheel} wheel's scale ({at:#x}) is not along x alone (y {y:#x}, z {z:#x})")
        scales[wheel] = x
    if len(set(scales.values())) != 1:
        raise PatchError(f"the arcade's wheel draw: the rear wheels' scales differ ({', '.join(f'{k} {v:#x}' for k, v in scales.items())})")
    lift = tuple(_decimal(v) for v in _command(rs, SET_TRANSLATE, TRANSLATE, "the opponents' wheel set's translation"))
    turns = _frame_turns(rs)
    step = (turns[1] - turns[0] + SECTOR // 2) % SECTOR - SECTOR // 2
    if step == -(SECTOR // 2):
        step = SECTOR // 2                                     # (-30, 30]: half a sector is taken forward
    if step == 0 or any((turns[0] + k * step - t) % SECTOR for k, t in enumerate(turns)):
        raise PatchError(f"the arcade's wheel set frames do not turn by one step ({turns} degrees, modulo {SECTOR})")
    return WheelDraw(_decimal(scales["RL"]), lift, turns[0], step)
