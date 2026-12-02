"""Cars stage 4: each car's own driving on the arcade's own model (docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md; spec
section 5: "The arcade's driving model stays. Each new car has a parameter block"). The player's car only (the field and the clock are
Task 5); the attract, the operator's fixed course and linked play keep index 0 (install._f1_only clears the index there).

THE BLOCK. layout.DRIVE (right after the slot cells; hook B copies a car's slot cells and its driving block in one copy at every
course load): the pedal law's `1 + e` and `e`, the four tables' addresses (the manual and automatic torque curves, the gear ratios,
the air drag), the brake force and its clamp, the inverse mass, the steering's speed term and its inverse, the grip base's address
and a car's own grip base, the slide threshold and its negative; RAIN: the wet brake clamp, slide threshold and grip base (D_*).
Index 0's block is the game's own values read from the set: the immediates as the sites hold them, the tables the sites name (no
copy), the grip base's address the game's own cell (so linked play's base and the single cabinet's are what the game wrote), the wet
values the handling tune's (its wet grip base a constant, the single cabinet's base + the tune's change, where v0.5 read the
cell: the same, since RAIN never runs in linked play). A car's block: index 0's values x its `tune.CarTune` factors; its tables
(the set's x the factor) in "cars driving"; a factor of 1.0 names the game's table.

THE SITES (`SITES`, in place: the same instruction, its operand's mode byte and four bytes changed): `#imm32` -> absolute;
`table[PC](Rx)` -> `[cell](Rx)` (direct address deferred indexed: the table at the address the cell holds); `cell[PC]` -> `[cell]`.
`OWN_SITES` are in place only in a set without the weather: there the weather's handling owns them (its sites jump to its stub), and
the same operand change is made in its stub's dry path (`handling.stub_block(..., drive=)`). The slide threshold's two tests take a
16-bit immediate (an absolute operand is two bytes longer): the cars' stub (`slide_code`) does both tests on the cells and jumps to
the game's two continuations; with the weather it also does the weather's tests (its own copy of the weather's slide stub, to which
the weather's site now jumps), so every path runs as many instructions as before; without it the site jumps to the dry path (two
instructions more a logic frame: the only cost, and only in that variant).

RAIN (with the weather): the storm image's wet slide, brake and grip routines and the stub block's brake and grip dry paths are
rewritten in place with the cars' cells (`handling.wet_code` / `stub_block` with a `handling.Drive`), after a check that they are that
module's code with the build's handling tune (PatchError otherwise). Each car's wet value is its dry value x the F-1's wet / dry.

The wheelspin rules and the launch's grip floor (`WHEELSPIN`) are the game's bytes for every car: no cell is read there."""
from __future__ import annotations

import dataclasses
import struct
from dataclasses import dataclass

from vrtools.arcade.cars import layout
from vrtools.arcade.cars.tune import TUNES, CarTune
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block, asm
from vrtools.arcade.weather import handling
from vrtools.arcade.weather.carrier import IMAGE
from vrtools.arcade.weather.tune import HandlingTune

# ---- the block's offsets (layout.DRIVE + ...) -------------------------------------------------------------------------------------
D_PEDAL_A, D_PEDAL_E = 0x00, 0x04                    # f32: the pedal law (1 + e) c - e
D_TORQUE_MANUAL, D_TORQUE_AUTO, D_RATIOS, D_DRAG = 0x08, 0x0C, 0x10, 0x14     # the tables' addresses
D_BRAKE, D_CLAMP = 0x18, 0x1C                        # f32: the brake force, its clamp (negative)
D_INVERSE_MASS = 0x20                                # f32
D_STEER, D_STEER_INV = 0x24, 0x28                    # f32: the steering's speed term, its inverse
D_GRIP_AT, D_GRIP = 0x2C, 0x30                       # the grip base's address; a car's own grip base (s32)
D_SLIDE, D_SLIDE_NEG = 0x34, 0x36                    # s16: the slide threshold, its negative
D_WET_CLAMP, D_WET_SLIDE, D_WET_GRIP = 0x38, 0x3C, 0x40     # RAIN: f32, s32, s32
TORQUE_ENTRIES, RATIO_ENTRIES, DRAG_ENTRIES = 144, 7, 512    # the tables' lengths (the rpm >> 7 to the limit, the gears, km/h)
AM_IMM, AM_PC32, AM_ABS, AM_DEFERRED = 0xF4, 0xF2, 0xF3, 0xFB
GRIP_WRITE = 0xFE1103                                # `mov.w #base, 5011A8`: the single cabinet's grip base, written per game
SLIDE_SITE, SLIDE_TESTS_END = 0xFED8BE, 0xFED8D4     # the slide threshold's two tests and branches; the slide grows from the end
SLIDE_GROWS, SLIDE_DECAYS = 0xFED8D4, 0xFED97E
SLIDE_TESTS = bytes.fromhex("ba80f4"), bytes.fromhex("395401")   # `cmp.h #s16, 154[R25]` around its immediate
L_FIELD = 0x154                                      # the player's lateral demand (the slide tests' operand)


@dataclass(frozen=True)
class Site:
    """A boot-ROM instruction reading a driving value: `prefix`, the operand's mode byte (the game's `mode`: #imm32 or PC + disp32,
    indexed when the prefix ends with the index byte) and its four bytes, then `suffix`; `cell` its cell's offset."""
    name: str
    address: int
    prefix: bytes
    mode: int
    suffix: bytes
    cell: int

    @property
    def am(self) -> int:
        return len(self.prefix)

    @property
    def length(self) -> int:
        return len(self.prefix) + 5 + len(self.suffix)

    def new_bytes(self) -> bytes:
        return self.prefix + bytes([AM_ABS if self.mode == AM_IMM else AM_DEFERRED]) + \
            struct.pack("<I", layout.DRIVE + self.cell) + self.suffix


def _s(name, address, prefix, mode, suffix, cell) -> Site:
    return Site(name, address, bytes.fromhex(prefix), mode, bytes.fromhex(suffix), cell)


SITES: tuple[Site, ...] = (
    _s("pedal law 1 + e", 0xFED014, "2d80", AM_IMM, "78", D_PEDAL_A),           # mov.w #f32, [R24]
    _s("pedal law e", 0xFED02D, "2d80", AM_IMM, "78", D_PEDAL_E),
    _s("torque, manual", 0xFED073, "2dc0cb", AM_PC32, "78", D_TORQUE_MANUAL),    # mov.w table[PC](R11), [R24]
    _s("ratios, manual", 0xFED07C, "2dc0cc", AM_PC32, "78", D_RATIOS),           # mov.w table[PC](R12), [R24]
    _s("torque, automatic", 0xFED092, "2dc0cb", AM_PC32, "78", D_TORQUE_AUTO),
    _s("ratios, automatic", 0xFED09B, "2dc0cc", AM_PC32, "78", D_RATIOS),
    _s("drag", 0xFED0BC, "2d6dcc", AM_PC32, "", D_DRAG),                         # mov.w table[PC](R12), R13
    _s("brake force", 0xFED153, "2d80", AM_IMM, "78", D_BRAKE),
    _s("brake clamp", 0xFED183, "2d2b", AM_IMM, "", D_CLAMP),                    # mov.w #f32, R11
    _s("inverse mass", 0xFED20E, "2d80", AM_IMM, "78", D_INVERSE_MASS),
    _s("ratios, revs", 0xFED252, "2dc0c0", AM_PC32, "78", D_RATIOS),             # mov.w table[PC](R0), [R24]
    _s("steering speed term", 0xFEB1F1, "2d80", AM_IMM, "78", D_STEER),
    _s("steering speed term's inverse", 0xFEB21A, "2d80", AM_IMM, "78", D_STEER_INV),
)
OWN_SITES: tuple[Site, ...] = (                                                  # the weather's handling sites when it is there
    _s("brake clamp's test", 0xFED178, "5ca0", AM_IMM, "6b", D_CLAMP),           # cmpf.s #f32, R11
    _s("grip base", 0xFEB43D, "2d34", AM_PC32, "", D_GRIP_AT),                   # mov.w cell[PC], R20
)
# the wheelspin rules and the launch's grip floor: the threshold (the weather's site on it), the threshold, the slope, the floor's
# test and its value; the game's bytes for every car
WHEELSPIN = ((0xFED190, 8), (0xFED1A6, 8), (0xFED1B9, 8), (0xFED1DA, 8), (0xFED1E5, 7))
if {(s.name, s.address, s.length) for s in SITES} != set(layout.DRIVING_SITES):       # one table in two places: checked at import
    raise PatchError("cars/layout.py's DRIVING_SITES and cars/driving.py's SITES do not name the same sites")


def _boot(rs: RomSet, addr: int, n: int) -> bytes:
    return rs.boot[addr - V60_BOOT:addr - V60_BOOT + n]


def _f32(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def _bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


# ---- the weather in the set -----------------------------------------------------------------------------------------------------
def weather_in(rs: RomSet) -> bool:
    """True when the weather's handling owns its sites (each jumps to its stub), False when every one holds the game's instruction;
    the same once the driving is installed (with the weather the slide site jumps to the cars' stub; without it the brake clamp's test
    and the grip base read their cells and the slide site jumps to the cars' dry path). PatchError on anything else."""
    own = {"brake": OWN_SITES[0], "grip": OWN_SITES[1]}
    states = []
    for s in handling.SITES:
        have = _boot(rs, s.addr, len(s.original))
        if s.name == "slide" and have in (_slide_site_bytes(True), _slide_site_bytes(False)):
            continue                                     # the cars' slide code starts the block either way: the others decide
        if have == s.original or (s.name in own and have == own[s.name].new_bytes()):
            states.append(False)
        elif have == handling.site_bytes(s):
            states.append(True)
        else:
            raise PatchError(f"the weather's handling site {s.name} ({s.addr:#x}) holds {have.hex()}, neither the game's nor the "
                             "weather's")
    if len(set(states)) != 1:
        raise PatchError("the weather's handling sites are not all the weather's or all the game's")
    return states[0]


def wet_entry(rs: RomSet, name: str) -> int:
    """The storm image's wet routine `name` (its RAM address): the `jmp` right before the stub's dry label."""
    at = handling.stub_labels()[name + "_dry"] - 6
    raw = _boot(rs, at, 6)
    if raw[:2] != bytes.fromhex("d6f3"):
        raise PatchError(f"the weather's {name} stub at {at:#x} holds {raw.hex()}, not its jmp")
    return struct.unpack_from("<I", raw, 2)[0]


def image_offset(rs: RomSet, ram: int) -> int:
    """The offset in `rs.data` of the storm image's byte that the storm's load copies to RAM `ram`."""
    from vrtools.arcade.weather import layout as weather_layout
    blk = weather_layout.block("storm image")
    if not IMAGE[0] <= ram < IMAGE[0] + blk.size:
        raise PatchError(f"{ram:#x} is not in the storm image")
    return 3 * 0x100000 + blk.start - 0x100000 + ram - IMAGE[0]


def wet_routine(rs: RomSet, name: str) -> bytes:
    """The bytes of the wet routine `name` (to the next routine's entry) as the set's storm image holds them."""
    entries = sorted(wet_entry(rs, n) for n in handling.NAMES)
    at = wet_entry(rs, name)
    end = next(e for e in entries if e > at)
    return rs.data[image_offset(rs, at):image_offset(rs, end)]


def _handling_cells(rs: RomSet, at: int, tune: HandlingTune):
    """A carrier.Layout with the handling module's cells as the image's code names them: the code generated with two placeholder
    layouts differs first in a cell's operand (the module's cells are laid out one after another, 4 bytes each)."""
    from vrtools.arcade.weather import carrier
    def lay_at(st):
        lay = carrier.Layout()
        for k, (name, _) in enumerate(handling.CELLS):
            lay.cells[("handling", name)] = st + 4 * k
        return lay
    a0, b0 = 0x520400, 0x521800
    ca, cb = handling.wet_code(at, lay_at(a0), tune).bytes(), handling.wet_code(at, lay_at(b0), tune).bytes()
    i = next((k for k in range(min(len(ca), len(cb))) if ca[k] != cb[k]), None)
    if i is None or len(ca) != len(cb):
        raise PatchError("the weather's wet routines do not name the handling's cells as expected")
    for j in range(max(0, i - 3), i + 1):                # the operand's first byte: the first differing byte is within it
        va, vb = struct.unpack_from("<I", ca, j)[0], struct.unpack_from("<I", cb, j)[0]
        if va - a0 == vb - b0 and 0 <= va - a0 < 4 * len(handling.CELLS):
            got = struct.unpack_from("<I", rs.data, image_offset(rs, at) + j)[0]
            return lay_at(got - (va - a0))
    raise PatchError("the weather's wet routines do not name the handling's cells as expected")


# ---- the values -----------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Game:
    """The game's own driving values, read from the set (index 0's block)."""
    pedal_a: int
    pedal_e: int
    torque_manual: int
    torque_auto: int
    ratios: int
    drag: int
    brake: int
    clamp: int
    inverse_mass: int
    steer: int
    steer_inv: int
    grip_at: int
    grip: int
    slide: int


def _site_value(rs: RomSet, s: Site, at: int | None = None) -> int:
    """What the site's instruction (or its copy at `at`) names in the game: its immediate's bits, or the address its PC-relative
    operand names; PatchError naming the site when it is not the game's form."""
    at = s.address if at is None else at
    raw = _boot(rs, at, s.length)
    if raw[:s.am] != s.prefix or raw[s.am] != s.mode or raw[s.am + 5:] != s.suffix:
        raise PatchError(f"the driving site {s.name} ({s.address:#x}) holds {raw.hex()}, not the game's instruction")
    v = struct.unpack_from("<I", raw, s.am + 1)[0]
    return v if s.mode == AM_IMM else (s.address + v) & 0xFFFFFFFF


def game_values(rs: RomSet) -> Game:
    """The game's driving values in `rs` (before the driving is installed), each checked: every site in the game's form, the three
    ratio reads naming one table, the clamp's test and the clamp one value, the clamp the brake force's negative, the slide's two
    thresholds opposite, the grip base's write naming the cell the grip base is read from."""
    by = {s.name: _site_value(rs, s) for s in SITES}
    weather = weather_in(rs)
    stub = handling.stub_labels()
    own = {}
    for s in OWN_SITES:
        if weather:
            name = "brake" if s.cell == D_CLAMP else "grip"
            raw = _boot(rs, stub[name + "_dry"], s.length)
            want = handling.dry_bytes(handling.SITE[name])
            if raw != want:
                raise PatchError(f"the weather's {name} stub's dry path holds {raw.hex()}, not {want.hex()}")
            own[s.name] = struct.unpack_from("<I", raw, s.am + 1)[0]
        else:
            own[s.name] = _site_value(rs, s)
    if not by["ratios, manual"] == by["ratios, automatic"] == by["ratios, revs"]:
        raise PatchError("the three ratio reads do not name one table")
    if own["brake clamp's test"] != by["brake clamp"] or _f32(by["brake clamp"]) != -_f32(by["brake force"]):
        raise PatchError("the brake clamp's test, the clamp and the brake force do not agree")
    slide_raw = _boot(rs, stub["slide_dry"] if weather else SLIDE_SITE, 8)
    second = _boot(rs, SLIDE_SITE + 11, 8)
    for raw in (slide_raw, second):
        if raw[:3] != SLIDE_TESTS[0] or raw[5:] != SLIDE_TESTS[1]:
            raise PatchError(f"the slide threshold's test holds {raw.hex()}, not the game's")
    slide, neg = struct.unpack_from("<h", slide_raw, 3)[0], struct.unpack_from("<h", second, 3)[0]
    if neg != -slide or slide <= 0:
        raise PatchError(f"the slide threshold's two tests ({slide}, {neg}) are not opposite")
    w = _boot(rs, GRIP_WRITE, 12)
    if w[:3] != bytes.fromhex("2d80f4") or w[7] != AM_ABS or struct.unpack_from("<I", w, 8)[0] != own["grip base"]:
        raise PatchError(f"the grip base's write ({GRIP_WRITE:#x}) holds {w.hex()}, not the game's")
    return Game(by["pedal law 1 + e"], by["pedal law e"], by["torque, manual"], by["torque, automatic"], by["ratios, manual"],
                by["drag"], by["brake force"], by["brake clamp"], by["inverse mass"], by["steering speed term"],
                by["steering speed term's inverse"], own["grip base"], struct.unpack_from("<i", w, 3)[0], slide)


def _block(vals: dict) -> bytes:
    b = bytearray(layout.DRIVE_SIZE)
    for off, fmt, v in vals.values():
        struct.pack_into(fmt, b, off, v)
    return bytes(b)


def wet_values(g: Game, t: HandlingTune, clamp: float, slide: int, grip: int) -> tuple[float, int, int]:
    """A car's wet clamp, slide threshold and grip base: its dry ones x the F-1's wet / dry (the F-1's: the tune's exactly)."""
    if clamp == _f32(g.clamp) and slide == g.slide and grip == g.grip:
        # index 0: the wet grip base is a constant, the single cabinet's base + grip_change, where v0.5's wet routine read
        # [0x5011a8] + grip_change; the same because RAIN never runs in linked play (whose base is another)
        return t.brake_clamp, t.slide_threshold, g.grip + t.grip_change
    return (clamp * (t.brake_clamp / _f32(g.clamp)), round(slide * (t.slide_threshold / g.slide)),
            round(grip * (g.grip + t.grip_change) / g.grip))


# ---- the layout -----------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Layout:
    """What the driving install writes: each index's block (index 0 the game's values), the "cars driving" block's bytes (the slide
    code first, then the cars' tables), the slide code's labels, whether the set has the weather, the build's handling tune."""
    blocks: dict[int, bytes]
    rom: bytes
    labels: dict[str, int]
    weather: bool
    handling: HandlingTune
    tunes: dict


def slide_code(at: int, weather: bool, wet_slide: int = IMAGE[0]) -> Block:
    """The cars' slide threshold: with the weather, the weather's slide stub's gate first (`handling.emit_stub_gate`: the weather
    byte, SWITCH, then `jmp` to the wet slide `wet_slide`); the dry path ("slide_dry") the game's two tests on the cells, to the
    game's two continuations."""
    b = Block(at)
    if weather:
        b.label("slide")
        handling.emit_stub_gate(b, "slide_dry", wet_slide)              # the weather stub's own gate (fix round 1)
    b.label("slide_dry")
    b.emit("cmp.h abs,disp[reg]", layout.DRIVE + D_SLIDE, L_FIELD, "r25")      # over the threshold: grows
    b.branch("ble", "inside")
    b.emit("jmp abs", SLIDE_GROWS)
    b.label("inside")
    b.emit("cmp.h abs,disp[reg]", layout.DRIVE + D_SLIDE_NEG, L_FIELD, "r25")  # inside it either way: decays
    b.branch("bge", "decays")
    b.emit("jmp abs", SLIDE_GROWS)
    b.label("decays")
    b.emit("jmp abs", SLIDE_DECAYS)
    return b


def _slide_site_bytes(weather: bool) -> bytes:
    """The slide site's new bytes: `jmp` to the cars' slide code (its weather tests, or its dry path), nops after it (never run)."""
    blk = layout.block("cars driving")
    j = asm("jmp abs", slide_code(blk.start, weather).addr("slide" if weather else "slide_dry"))
    return j + b"\xcd" * (len(handling.SITE["slide"].original) - len(j))


def slide_dry(rs: RomSet) -> int:
    """The address of the cars' slide threshold's dry path in `rs` (with or without the weather)."""
    return slide_code(layout.block("cars driving").start, weather_in(rs)).addr("slide_dry")


def lay_out(rs: RomSet, tunes: dict[str, CarTune] | None = None, tune: HandlingTune | None = None) -> Layout:
    """The driving's blocks and ROM for `rs` (a set with the cars' slot install or without it; the driving not yet installed):
    PatchError when a site is not the game's or something does not fit."""
    from vrtools.arcade.cars import screen
    tunes = TUNES if tunes is None else tunes
    tune = HandlingTune() if tune is None else tune
    if tuple(tunes) != screen.NAMES or any(getattr(tunes["F-1"], f.name) != 1.0 for f in dataclasses.fields(CarTune)):
        raise PatchError(f"the driving's tunes must be the five cars in index order, the F-1's all 1.0: {tuple(tunes)}")
    g = game_values(rs)
    weather = weather_in(rs)
    blk = layout.block("cars driving")
    code = slide_code(blk.start, weather, wet_entry(rs, "slide") if weather else IMAGE[0])
    rom = bytearray(code.bytes())
    rom.extend(b"\xff" * (-len(rom) % 16))
    wc, ws, wg = wet_values(g, tune, _f32(g.clamp), g.slide, g.grip)
    blocks = {0: _block({"a": (D_PEDAL_A, "<I", g.pedal_a), "e": (D_PEDAL_E, "<I", g.pedal_e),
                         "tm": (D_TORQUE_MANUAL, "<I", g.torque_manual), "ta": (D_TORQUE_AUTO, "<I", g.torque_auto),
                         "r": (D_RATIOS, "<I", g.ratios), "d": (D_DRAG, "<I", g.drag), "b": (D_BRAKE, "<I", g.brake),
                         "c": (D_CLAMP, "<I", g.clamp), "m": (D_INVERSE_MASS, "<I", g.inverse_mass), "s": (D_STEER, "<I", g.steer),
                         "si": (D_STEER_INV, "<I", g.steer_inv), "ga": (D_GRIP_AT, "<I", g.grip_at), "g": (D_GRIP, "<i", g.grip),
                         "sl": (D_SLIDE, "<h", g.slide), "sn": (D_SLIDE_NEG, "<h", -g.slide), "wc": (D_WET_CLAMP, "<f", wc),
                         "ws": (D_WET_SLIDE, "<i", ws), "wg": (D_WET_GRIP, "<i", wg)})}

    def table(addr: int, n: int, factor: float) -> int:
        if factor == 1.0:
            return addr
        vals = struct.unpack(f"<{n}f", _boot(rs, addr, 4 * n))
        at = blk.start + len(rom)
        rom.extend(struct.pack(f"<{n}f", *(v * factor for v in vals)))
        return at
    for k, name in enumerate(screen.NAMES[1:], start=1):
        tu = tunes[name]
        e = _f32(g.pedal_e) * tu.coast
        clamp = _f32(g.clamp) * tu.brake
        grip, slide = round(g.grip * tu.grip), round(g.slide * tu.slide)
        if not 0 < slide < 0x8000:
            raise PatchError(f"{name}: a slide threshold of {slide} does not fit its test")
        wc, ws, wg = wet_values(g, tune, struct.unpack("<f", struct.pack("<f", clamp))[0], slide, grip)
        blocks[k] = _block({"a": (D_PEDAL_A, "<f", 1.0 + e), "e": (D_PEDAL_E, "<f", e),
                            "tm": (D_TORQUE_MANUAL, "<I", table(g.torque_manual, TORQUE_ENTRIES, tu.torque)),
                            "ta": (D_TORQUE_AUTO, "<I", table(g.torque_auto, TORQUE_ENTRIES, tu.torque)),
                            "r": (D_RATIOS, "<I", table(g.ratios, RATIO_ENTRIES, 1.0 / tu.top_speed)),
                            "d": (D_DRAG, "<I", table(g.drag, DRAG_ENTRIES, tu.drag)),
                            "b": (D_BRAKE, "<f", _f32(g.brake) * tu.brake), "c": (D_CLAMP, "<f", clamp),
                            "m": (D_INVERSE_MASS, "<f", _f32(g.inverse_mass) * tu.inverse_mass),
                            "s": (D_STEER, "<f", _f32(g.steer) * tu.steer), "si": (D_STEER_INV, "<f", _f32(g.steer_inv) / tu.steer),
                            "ga": (D_GRIP_AT, "<I", layout.DRIVE + D_GRIP), "g": (D_GRIP, "<i", grip),
                            "sl": (D_SLIDE, "<h", slide), "sn": (D_SLIDE_NEG, "<h", -slide), "wc": (D_WET_CLAMP, "<f", wc),
                            "ws": (D_WET_SLIDE, "<i", ws), "wg": (D_WET_GRIP, "<i", wg)})
    if len(rom) > blk.size:
        raise PatchError(f"the cars' driving block holds {len(rom)} bytes, {blk.size} at most")
    labels = {k: code.addr(k) for k in (("slide", "slide_dry") if weather else ("slide_dry",))}
    return Layout(blocks, bytes(rom), labels, weather, tune, dict(tunes))


def handling_drive(rs: RomSet) -> handling.Drive:
    """The handling's `Drive` for `rs`: the cars' cells and their slide dry path."""
    return handling.Drive(clamp=layout.DRIVE + D_CLAMP, grip_at=layout.DRIVE + D_GRIP_AT, wet_clamp=layout.DRIVE + D_WET_CLAMP,
                          wet_slide=layout.DRIVE + D_WET_SLIDE, wet_grip=layout.DRIVE + D_WET_GRIP, slide_dry=slide_dry(rs))


# ---- the install ----------------------------------------------------------------------------------------------------------------
def spans(rs: RomSet, lay: Layout) -> list[tuple[str, str, int, int]]:
    """Where `install` writes outside cars/layout.py's table (whose DRIVING_SITES and "cars driving" it also writes), on `rs` before
    it: (name, memory, start, end), memory "boot" by V60 address or "data" by data-ROM offset. The slide site (the weather's) either
    way; with the weather the handling stub block and the storm image's wet routines it rewrites in place, without it OWN_SITES.
    Read by the whole-branch review's M5 test (what the cars install may change); `install` does not use it."""
    slide = handling.SITE["slide"]
    out = [("the weather's slide site", "boot", slide.addr, slide.addr + len(slide.original))]
    if lay.weather:
        entries = {n: wet_entry(rs, n) for n in handling.NAMES}
        out.append(("the weather's handling stub block", "boot", handling.STUB_AT,
                    handling.STUB_AT + len(handling.stub_block(entries).bytes())))
        code_at = entries["slide"]
        n = len(handling.wet_code(code_at, _handling_cells(rs, code_at, lay.handling), lay.handling).bytes())
        out.append(("the storm image's wet routines", "data", image_offset(rs, code_at), image_offset(rs, code_at) + n))
    else:
        out += [(f"driving {s.name}", "boot", s.address, s.address + s.length) for s in OWN_SITES]
    return out


def install(rs: RomSet, lay: Layout, tunes: dict[str, CarTune] | None = None) -> RomSet:
    """`rs` with the driving's ROM, sites, stubs and (with the weather) storm image patches written, as a new set. `lay` from
    `lay_out` on the same set (with `tunes`). The blocks themselves (`lay.blocks`) are written by the cars install after each car's
    slot cells. PatchError, `rs` untouched, when a site, the weather's stub block or its wet routines are not what is expected."""
    if tunes is not None and dict(tunes) != lay.tunes:
        raise PatchError("the driving's layout was made from other tunes")
    if weather_in(rs) != lay.weather:
        raise PatchError("the driving's layout was made for a set with another weather")
    boot, program, data = bytearray(rs.boot), bytearray(rs.program), bytearray(rs.data)
    blk = layout.block("cars driving")
    if any(x != 0xFF for x in rs.program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + blk.size]):
        raise PatchError("the cars' driving block is not erased")
    for s in SITES:
        _site_value(rs, s)
        boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length] = s.new_bytes()
    slide = handling.SITE["slide"]
    if lay.weather:
        drive = handling_drive(rs)
        entries = {n: wet_entry(rs, n) for n in handling.NAMES}
        old = handling.stub_block(entries)
        at = handling.STUB_AT - V60_BOOT
        if bytes(boot[at:at + len(old.bytes())]) != old.bytes():
            raise PatchError("the weather's handling stub block is not the expected one")
        new = handling.stub_block(entries, drive=drive)
        if {k: new.addr(k) for k in handling.stub_labels()} != handling.stub_labels() or len(new.bytes()) != len(old.bytes()):
            raise PatchError("the weather's handling stubs would move with the cars' cells")
        boot[at:at + len(new.bytes())] = new.bytes()
        code_at = entries["slide"]
        lay_h = _handling_cells(rs, code_at, lay.handling)
        want = handling.wet_code(code_at, lay_h, lay.handling).bytes()
        off = image_offset(rs, code_at)
        if bytes(data[off:off + len(want)]) != want:
            raise PatchError("the storm image's wet routines are not the weather's handling with the build's tune")
        patched = handling.wet_code(code_at, lay_h, lay.handling, drive=drive).bytes()
        if len(patched) != len(want):
            raise PatchError("the wet routines with the cars' cells would change length")
        data[off:off + len(patched)] = patched
        boot[slide.addr - V60_BOOT:slide.addr - V60_BOOT + len(slide.original)] = _slide_site_bytes(True)
    else:
        for s in OWN_SITES:
            _site_value(rs, s)
            boot[s.address - V60_BOOT:s.address - V60_BOOT + s.length] = s.new_bytes()
        boot[slide.addr - V60_BOOT:slide.addr - V60_BOOT + len(slide.original)] = _slide_site_bytes(False)
    program[blk.start - V60_PROGRAM:blk.start - V60_PROGRAM + len(lay.rom)] = lay.rom
    return dataclasses.replace(rs, boot=bytes(boot), program=bytes(program), data=bytes(data))
