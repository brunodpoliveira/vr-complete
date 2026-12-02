"""Cars stage 3a: the CAR SELECT screen, after COURSE WEATHER's lock and before the course lock handler, in a normal build of the PS2
Tracks set with the cars (docs/superpowers/plans/2026-11-27-cars-stage-3a-select.md; spec S2 and its mock, S1).

The owner's choice (spec, "Why"): "CAR SELECT screen in the game (Recommended)"; "Turning 3D car (Recommended)", with the mock

                CAR SELECT              10
          <      ( car, turning )      >
                    C O U P E
      F-1   F-1 70'S   PROTOTYPE  [COUPE]  CLASSIC
            STEER TO CHOOSE   GAS TO START

THE CHAIN (`chain_of`). CAR SELECT follows the last screen before the course lock: COURSE WEATHER in a set with the weather,
COURSE DIRECTION in one built without it (`--no-weather`; fix round 1). That screen's lock writes the select entity's handler
`mov.w #FC277C, A[R25]` (once, in `wxsel` / `dirsel`): its immediate becomes `carsel` (`sites`). `carsel`'s first pass finds the
direction word's DIR_PHASE at that screen's LOCKED (the chain's `mark`: WEATHER_LOCKED or DIRECTION_LOCKED) and makes it
CARS_PHASE (past every value the two screens use; every select screen's start clears it): from then on CAR SELECT owns the entity
and its cells (CELLS, after the cars' slot cells and, stage 4, their driving cells; every one written on that first pass, so nothing else clears them). Any other
phase hands the entity to the game's course lock handler at once (never a stuck screen). It holds that screen's lock look
`ScreenTune.hold_frames` logic frames (the chain's `hold`: the weather's frame on its choice, `wxcursor`, or the direction's lock
look, `dirdone`; the countdown raised so it cannot lock meanwhile, as `wxsel` holds COURSE DIRECTION's), then opens: OPEN, the countdown `ScreenTune.timer` (the other
screens' 10 counts), the F-1 shown, the latch set, nothing in polygon RAM, the frame-end wait (`origpic.FIRST_WAIT`), then the
first drawing phase in the same pass. The phases (CS_DRAW, one a logic frame): 0xff layer 0 cleared, layer 2's checker, the
title; 0xfe the instruction line; 0xfd the names (`carshow`); then DRAWN. No car, no step and no lock while drawing.

CHOOSING. R10 = (wheel + previous) >> 1, as the other screens read it. Latched: nothing until |R10| <= BAND, which frees it.
Free: R10 > PUSH steps to the next car, R10 < -PUSH to the previous one (no wrap); a push past either sets the latch, whether or
not it stepped. A step writes CS_SHOWN, clears CS_LOADED and reprints the names (`carshow`); that pass draws no car.

THE CAR. A pass with CS_LOADED != CS_SHOWN draws no car: it copies the shown car's preview (its chase-view body and its four
wheels, two uploads to the addresses the car's whole copy gives them) into its own list with data bank 1 mapped round the copy
and the select screens' bank put back (install.SELECT_BANK), interrupts off round the bank, behind a room check (no room: tried
again next pass), then CS_LOADED := CS_SHOWN (the F-1: nothing to copy, drawn from ROM). Every pass with CS_LOADED = CS_SHOWN
draws the car (`cardraw`): the coprocessor's matrix pushed, the identity, a translation, a pitch, the yaw CS_YAW (grown by
YAW_STEP a pass), the body record through the game's object drawer 0xff84a2 in this screen's own object frame (FRAME: zoom, light,
the frame's centre), then each wheel record at its hub place (the car's cell block: the wheel records and offsets hook B copies at
a load), as the start routine draws them.

THE LOCK. A gas edge, or the countdown at or below LOCK_TIMER: CAR_BYTE := CS_SHOWN, LOCKED, the handler := the game's course lock
handler 0xfc277c (the race loads in its 198 video frames). `start` (every logic frame of those) jumps to that screen's lock look
(`wxdone` / `dirdone`, the chain's `fallback`): that jump becomes `jmp cardone`: with CARS_PHASE the car keeps turning on the locked
screen (copied first when a lock on a step's pass left none loaded: fix round 1), else the fallback.

THE LETTERING. The game's own fonts: the title and the arrows in the countdown's font (dirscreen.TITLE_PRINT), the big name
letter-spaced in the labels' font (0xffe8fb, yellow: the other screens' chosen label), the row of names and the instruction in the
game's 8 x 16 font (hudname.PRINTER: white, the highlighted name and its brackets over it in orange). The words are the mock's
(NAMES, TITLE, INSTRUCTION)."""
from __future__ import annotations

import struct
from dataclasses import dataclass

from vrtools.arcade.cars import layout
from vrtools.arcade.dirscreen import (CHECKER, CLEAR_LAYER, COURSE_LOCK, DIR_PHASE, EDGE, HANDLER, LOCK_TIMER, OBJECT_NEW, TIMER,
                                      TITLE_PRINT, WHEEL, WHEEL_PREV, tile_address)
from vrtools.arcade.hudname import ATTR as HUD_ATTR, PRINTER as HUD_PRINTER
from vrtools.arcade.origpic import FIRST_WAIT
from vrtools.arcade.patch import PatchError
from vrtools.arcade.ranking import STRING_CALL
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block, asm, float_bits
from vrtools.arcade.weather.carrier import BANKREG, IRQ_OFF, IRQ_ON, LIST_PTR
from vrtools.arcade.weather.tune import ScreenTune

# ---- the words (the owner's mock, exactly) ---------------------------------------------------------------------------------------
TITLE = "CAR SELECT"
NAMES = ("F-1", "F-1 70'S", "PROTOTYPE", "COUPE", "CLASSIC")      # index order (layout.CAR_BYTE); the disc's PLOT TYPE: the mock's word
INSTRUCTION = "STEER TO CHOOSE   GAS TO START"
CARS = len(NAMES)

# ---- the cells (after the cars' slot cells, inside "cars RAM") -------------------------------------------------------------------
CELLS = layout.CELLS + layout.COPY_SIZE         # 0x51f188 (stage 4: after the driving cells)
CS_STATE, CS_DRAW, CS_SHOWN, CS_LATCH, CS_LOADED, CS_HOLD, CS_YAW = (CELLS + k for k in (0, 1, 2, 3, 4, 5, 6))
CELLS_SIZE = 8
HOLDING, OPEN, LOCKED = 1, 2, 3                  # CS_STATE
PHASES = (0xFF, 0xFE, 0xFD)                      # CS_DRAW while drawing: the clears and the title; the instruction; the names
DRAWN = PHASES[-1] - 1
NONE = 0xFF                                      # CS_LOADED: no preview drawable
CARS_PHASE = 6                                   # DIR_PHASE once CAR SELECT owns the select entity (the weather's values are 1-5)
WEATHER_LOCKED = 4                               # DIR_PHASE after COURSE WEATHER's lock (weather.screen.LOCKED)
DIRECTION_LOCKED = 2                             # DIR_PHASE after COURSE DIRECTION's lock (dirscreen: `dirsel`'s lock)

# ---- the stepping (plan section 3) -----------------------------------------------------------------------------------------------
PUSH = 0x40                                      # a push: R10 beyond +-PUSH (more than twice the band: no double step at its edge)
BAND = 0x1C                                      # the centre band |R10| <= BAND frees the latch (dirscreen.THRESHOLD: the other screens')

# ---- the turning car (the builder's call; plan section 3) ------------------------------------------------------------------------
ZOOM = 480.0                                     # the object frame's zoom (MAME draws x / z * 4 ZOOM pixels)
LIGHT = (0.35, -0.55, 0.75)                      # the frame's light vector (MAME normalises it)
VIEW = (0.0, 92.0)                               # the frame's centre against the screen's, pixels (y up)
DISTANCE = 40.0                                  # the car's origin from the eye
LIFT = -0.45                                     # the car's origin below the frame's centre (the car's middle on it)
PITCH = 0x0A00                                   # towards the viewer (a turn = 0x10000)
YAW_STEP = 0x200                                 # a logic frame: a turn in 128 logic frames, 4.3 s
TGP_PUSH, TGP_POP, TGP_IDENT, TGP_TRANS, TGP_ROTX, TGP_ROTY = 0x2800000, 0x3000000, 0x8000000, 0x9000000, 0xA000000, 0xA800000
DRAWER = 0xFF84A2                                # the game's object drawer: R0 a record list, E[R25] the object frame
FRAME_MODE = (3, 1)                              # the list's mode word before and after the car (the select cursor's pair)

# ---- the lettering's cells (layer 0) ---------------------------------------------------------------------------------------------
TITLE_CELL = (0, 31 - len(TITLE))                # centred as COURSE WEATHER's title (2 columns a letter, column 31 the middle)
ARROW_CELLS = ((11, 4), (11, 56))                # `<`, `>` (TITLE_PRINT, 2 x 3 tiles)
BIG_WIDTH = 2 * max(len(n) for n in NAMES) - 1   # the letter-spaced names, padded to one width (the labels' font, 2 x 3 tiles)
BIG_CELL = (22, 31 - BIG_WIDTH)
ROW = " " + "   ".join(NAMES) + " "              # the mock's row with a bracket's room at each end (3 columns between names)
ROW_CELL = (27, 31 - len(ROW) // 2)              # the 8 x 16 font: one column a letter, rows 27-28
INSTRUCTION_CELL = (31, 31 - len(INSTRUCTION) // 2)
WHITE, ORANGE = 3, 0x83                          # hudname.PRINTER's colour cell: white, orange (the game's 8 x 16 font's colours)
LABEL_YELLOW = 0xC200                            # 0xffe8fb's yellow (dirscreen.LABEL_YELLOW)
ENTRY = 24                                       # a car's entry in "cartable": body record, preview rows, cell block, big name, highlight, its cell
ROUTINES = ("carsel", "carphase", "carshow", "carload", "cardraw", "cardone")
TABLES = ("cartable", "carrows", "cartext", "carframe")
SIGNATURE = asm("cmp.b imm,abs", CARS_PHASE, DIR_PHASE)[:4]      # carsel's first word: how the harness tells the screen is in
SAVE_ALL = 0x7FFF                                # R0-R14
SAVE_COPY = 0x1FFF | (3 << 27)                   # R0-R12, R27, R28 (movcu.h leaves R27 / R28 at its ends)


def big_name(name: str) -> str:
    """The name letter-spaced and centred in BIG_WIDTH characters (a space between letters; a word gap three)."""
    s = " ".join(name)
    left = (BIG_WIDTH - len(s)) // 2
    return " " * left + s + " " * (BIG_WIDTH - len(s) - left)


def highlight(k: int) -> tuple[str, int]:
    """Car k's bracketed name and its column in the row (the bracket's)."""
    at = 1 + sum(len(n) + 3 for n in NAMES[:k])
    return f"[{NAMES[k]}]", ROW_CELL[1] + at - 1


def text_items() -> list[tuple[str, bytes]]:
    """"cartext": the strings, NUL-ended, in order."""
    items = [("title", TITLE), ("instruction", INSTRUCTION), ("row", ROW), ("left", "<"), ("right", ">"), ("blank", " ")]
    items += [(f"big{k}", big_name(n)) for k, n in enumerate(NAMES)]
    items += [(f"hl{k}", highlight(k)[0]) for k in range(CARS)]
    return [(name, s.encode() + b"\0") for name, s in items]


@dataclass(frozen=True)
class Car:
    """One car's entry: its chase-view body record, its preview rows (source, polygon-RAM address, words; 0 for the F-1, drawn from
    ROM), its cell block (the wheel records and offsets at layout.C_WHEELS / C_OFFSETS)."""
    body: int
    rows: tuple[tuple[int, int, int], ...]
    cells: int


@dataclass(frozen=True)
class Chain:
    """The screen CAR SELECT follows (`chain_of`): its name, the address of its lock's `mov.w #FC277C, A[R25]`, the routine the hold
    runs every pass (its lock look), `start`'s old target (the fallback of `cardone`), its LOCKED phase (the first pass's mark), and
    the address of `start`'s jump."""
    name: str
    lock: int
    hold: int
    fallback: int
    mark: int
    start: int


@dataclass(frozen=True)
class Inputs:
    """What the routines read beyond their own block: the chain's hold, fallback and mark, each car's entry."""
    hold: int
    fallback: int
    mark: int
    cars: tuple[Car, ...]

    @staticmethod
    def placeholder() -> "Inputs":
        return Inputs(0x100000, 0x100000, WEATHER_LOCKED, (Car(0x100000, (), 0x100000),)
                      + (Car(0x100000, ((0x100000, 0x800000, 0x1000),) * 2, 0x100000),) * (CARS - 1))


def _need(inputs: Inputs) -> int:
    """The most list bytes a preview's copy writes (an upload's header and its words)."""
    return max(sum(12 + 4 * n for _, _, n in c.rows) for c in inputs.cars)


def routines(base: int, lay: dict[str, int], inputs: Inputs, tune: ScreenTune = ScreenTune()) -> dict[str, bytes]:
    """The routines and tables (ROUTINES, then TABLES) at `base`, in ROM order; `lay` this code's own addresses (`code_layout`; one not
    laid out yet reads as 0x100000, which assembles to the same length)."""
    from vrtools.arcade.cars.install import GAME_ROOM, LIST_BYTES, ROW as ROW_BYTES, SELECT_BANK, _copy
    out: dict[str, bytes] = {}
    at = lambda name: lay.get(name, 0x100000)
    here = lambda: base + sum(len(c) for c in out.values())
    texts = dict(text_items())
    offs, a = {}, 0
    for name, s in text_items():
        offs[name] = a
        a += len(s)
    txt = lambda name: at("cartext") + offs[name]

    # carsel: the select entity's handler from COURSE WEATHER's lock to CAR SELECT's -------------------------------------------
    b = Block(here())
    b.emit("cmp.b imm,abs", CARS_PHASE, DIR_PHASE)
    b.branch("be", "own")
    b.emit("cmp.b imm,abs", inputs.mark, DIR_PHASE)         # the first pass after the chained screen's lock: the hold
    b.branch("be", "first")
    b.emit("mov.w imm,disp[reg]", COURSE_LOCK, HANDLER, "r25")     # not after that lock: the game's lock handler, never stuck
    b.emit("rsr")
    b.label("first")
    b.emit("mov.b imm,abs", CARS_PHASE, DIR_PHASE)
    b.emit("mov.b imm,abs", HOLDING, CS_STATE)
    b.emit("mov.b imm,abs", tune.hold_frames, CS_HOLD)
    b.emit("cmp.w imm,abs", LOCK_TIMER + tune.hold_frames, TIMER)     # the game's countdown must not lock during the hold
    b.branch("bge", "timer_ok")
    b.emit("mov.w imm,abs", LOCK_TIMER + tune.hold_frames, TIMER)
    b.label("timer_ok")
    b.emit("jmp abs", inputs.hold)                           # the chained screen's lock look (its rsr returns from here)
    b.label("own")
    b.emit("cmp.b imm,abs", HOLDING, CS_STATE)
    b.branch("bne", "open")
    b.emit("movz.bw abs,reg", CS_HOLD, "r10")
    b.emit("sub.w imm,reg", 1, "r10")
    b.emit("mov.b reg,abs", "r10", CS_HOLD)
    b.branch("be", "opening")
    b.emit("jmp abs", inputs.hold)
    b.label("opening")                                       # the hold is over: CAR SELECT opens
    b.emit("mov.b imm,abs", OPEN, CS_STATE)
    b.emit("mov.b imm,abs", PHASES[0], CS_DRAW)
    b.emit("mov.b imm,abs", 0, CS_SHOWN)
    b.emit("mov.b imm,abs", 1, CS_LATCH)                    # a wheel held over from COURSE WEATHER moves nothing until centred
    b.emit("mov.b imm,abs", NONE, CS_LOADED)
    b.emit("mov.h imm,abs", 0, CS_YAW)
    b.emit("mov.w imm,abs", tune.timer, TIMER)
    b.emit("mov.w imm,reg", FIRST_WAIT, "r10")              # the video frame's end passes before the first clear
    b.label("wait")
    b.emit("sub.w imm,reg", 1, "r10")
    b.branch("bne", "wait")
    b.label("open")
    b.emit("cmp.b imm,abs", OPEN, CS_STATE)
    b.branch("bne", "done")
    b.emit("cmp.b imm,abs", DRAWN, CS_DRAW)
    b.branch("bnh", "drawn")
    b.emit("jsr abs", at("carphase"))                        # drawing: one phase, nothing else
    b.emit("rsr")
    b.label("drawn")
    b.emit("mov.w abs,reg", WHEEL, "r10")                   # R10: the wheel, as the other screens read it
    b.emit("add.w abs,reg", WHEEL_PREV, "r10")
    b.emit("sha.w imm,reg", -1, "r10")
    b.emit("cmp.b imm,abs", 0, CS_LATCH)
    b.branch("be", "free")
    b.emit("cmp.w imm,reg", BAND, "r10")                    # latched: freed inside the centre band
    b.branch("bgt", "car")
    b.emit("cmp.w imm,reg", -BAND, "r10")
    b.branch("blt", "car")
    b.emit("mov.b imm,abs", 0, CS_LATCH)
    b.branch("br", "car")
    b.label("free")
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("cmp.w imm,reg", PUSH, "r10")
    b.branch("ble", "left")
    b.emit("mov.b imm,abs", 1, CS_LATCH)                    # a push right: the next car, none past the last
    b.emit("cmp.w imm,reg", CARS - 1, "r11")
    b.branch("bge", "car")
    b.emit("add.w imm,reg", 1, "r11")
    b.branch("br", "step")
    b.label("left")
    b.emit("cmp.w imm,reg", -PUSH, "r10")
    b.branch("bge", "car")
    b.emit("mov.b imm,abs", 1, CS_LATCH)                    # a push left: the previous car, none before the first
    b.emit("cmp.w imm,reg", 0, "r11")
    b.branch("be", "car")
    b.emit("sub.w imm,reg", 1, "r11")
    b.label("step")
    b.emit("mov.b reg,abs", "r11", CS_SHOWN)
    b.emit("mov.b imm,abs", NONE, CS_LOADED)
    b.emit("jsr abs", at("carshow"))                         # the names; no car on this pass
    b.branch("br", "lock")
    b.label("car")
    b.emit("cmp.b abs,abs", CS_SHOWN, CS_LOADED)
    b.branch("be", "draw")
    b.emit("jsr abs", at("carload"))                         # the preview's copy; no car on this pass
    b.branch("br", "lock")
    b.label("draw")
    b.emit("jsr abs", at("cardraw"))
    b.label("lock")
    b.emit("cmp.w imm,abs", 0, EDGE)                         # the other screens' locks: a gas edge ...
    b.branch("bne", "locknow")
    b.emit("cmp.w imm,abs", LOCK_TIMER, TIMER)               # ... or the countdown at or below 0x20
    b.branch("bgt", "done")
    b.label("locknow")
    b.emit("mov.b abs,abs", CS_SHOWN, layout.CAR_BYTE)
    b.emit("mov.b imm,abs", LOCKED, CS_STATE)
    b.emit("mov.w imm,disp[reg]", COURSE_LOCK, HANDLER, "r25")
    b.label("done")
    b.emit("rsr")
    out["carsel"] = b.bytes()

    # carphase: one drawing phase (CS_DRAW), then CS_DRAW - 1 ------------------------------------------------------------------
    b = Block(here())
    b.emit("pushm imm", SAVE_ALL)
    b.emit("cmp.b imm,abs", PHASES[0], CS_DRAW)
    b.branch("bne", "p2")
    b.emit("mov.w imm,reg", tile_address(0, 0, 0), "r0")
    b.emit("jsr abs", CLEAR_LAYER)
    b.emit("jsr abs", CHECKER)
    b.emit("mov.w imm,reg", txt("title"), "r0")
    b.emit("mov.w imm,reg", tile_address(0, *TITLE_CELL), "r1")
    b.emit("jsr abs", TITLE_PRINT)
    b.branch("br", "step")
    b.label("p2")
    b.emit("cmp.b imm,abs", PHASES[1], CS_DRAW)
    b.branch("bne", "p3")
    b.emit("mov.w abs,reg", HUD_ATTR, "r9")
    b.emit("mov.w imm,abs", WHITE, HUD_ATTR)
    b.emit("mov.w imm,reg", txt("instruction"), "r0")
    b.emit("mov.w imm,reg", tile_address(0, *INSTRUCTION_CELL), "r1")
    b.emit("push reg", "r9")
    b.emit("jsr abs", HUD_PRINTER)
    b.emit("pop reg", "r9")
    b.emit("mov.w reg,abs", "r9", HUD_ATTR)
    b.branch("br", "step")
    b.label("p3")
    b.emit("jsr abs", at("carshow"))
    b.label("step")
    b.emit("movz.bw abs,reg", CS_DRAW, "r0")
    b.emit("sub.w imm,reg", 1, "r0")
    b.emit("mov.b reg,abs", "r0", CS_DRAW)
    b.emit("popm imm", SAVE_ALL)
    b.emit("rsr")
    out["carphase"] = b.bytes()

    # carshow: the arrows, the big name, the row and its highlighted name ----------------------------------------------------------
    b = Block(here())
    b.emit("pushm imm", SAVE_ALL)
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("mov.w imm,reg", txt("left"), "r0")              # `<` while a car lies to the left, else blank
    b.emit("cmp.w imm,reg", 0, "r11")
    b.branch("bne", "left")
    b.emit("mov.w imm,reg", txt("blank"), "r0")
    b.label("left")
    b.emit("mov.w imm,reg", tile_address(0, *ARROW_CELLS[0]), "r1")
    b.emit("jsr abs", TITLE_PRINT)
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("mov.w imm,reg", txt("right"), "r0")             # `>` while a car lies to the right, else blank
    b.emit("cmp.w imm,reg", CARS - 1, "r11")
    b.branch("bne", "right")
    b.emit("mov.w imm,reg", txt("blank"), "r0")
    b.label("right")
    b.emit("mov.w imm,reg", tile_address(0, *ARROW_CELLS[1]), "r1")
    b.emit("jsr abs", TITLE_PRINT)
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")              # R11: the car's entry
    b.emit("mul.w imm,reg", ENTRY, "r11")
    b.emit("add.w imm,reg", at("cartable"), "r11")
    b.emit("mov.w imm,reg", LABEL_YELLOW, "r0")             # the big name, as ranking.print_call pushes its arguments
    b.emit("mov.w imm,reg", tile_address(0, *BIG_CELL), "r12")
    b.emit("mov.w disp[reg],reg", 12, "r11", "r13")
    b.emit("push reg", "r0")
    b.emit("push reg", "r12")
    b.emit("push reg", "r13")
    b.raw(STRING_CALL)
    b.emit("mov.w abs,reg", HUD_ATTR, "r9")
    b.emit("push reg", "r9")
    b.emit("mov.w imm,abs", WHITE, HUD_ATTR)                # the row, white (no brackets)
    b.emit("mov.w imm,reg", txt("row"), "r0")
    b.emit("mov.w imm,reg", tile_address(0, *ROW_CELL), "r1")
    b.emit("jsr abs", HUD_PRINTER)
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("mul.w imm,reg", ENTRY, "r11")
    b.emit("add.w imm,reg", at("cartable"), "r11")
    b.emit("mov.w imm,abs", ORANGE, HUD_ATTR)               # the highlighted name and its brackets, orange, over it
    b.emit("mov.w disp[reg],reg", 16, "r11", "r0")
    b.emit("mov.w disp[reg],reg", 20, "r11", "r1")
    b.emit("jsr abs", HUD_PRINTER)
    b.emit("pop reg", "r9")
    b.emit("mov.w reg,abs", "r9", HUD_ATTR)
    b.emit("popm imm", SAVE_ALL)
    b.emit("rsr")
    out["carshow"] = b.bytes()

    # carload: the shown car's preview into this pass's list (the F-1: nothing), then CS_LOADED ----------------------------------
    need = _need(inputs)
    if need + GAME_ROOM + 4 > LIST_BYTES:
        raise PatchError(f"a preview of {need} bytes leaves the game less than {GAME_ROOM} bytes of a list")
    b = Block(here())
    b.emit("pushm imm", SAVE_COPY)
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("mul.w imm,reg", ENTRY, "r11")
    b.emit("add.w imm,reg", at("cartable"), "r11")
    b.emit("mov.w disp[reg],reg", 4, "r11", "r4")           # the preview rows (0: the F-1, from ROM)
    b.emit("cmp.w imm,reg", 0, "r4")
    b.branch("be", "loaded")
    b.emit("mov.w abs,reg", LIST_PTR, "r1")                 # the room: this pass's list keeps GAME_ROOM bytes after the copy
    b.emit("mov.w reg,reg", "r1", "r2")
    b.emit("and.w imm,reg", LIST_BYTES - 1, "r2")
    b.emit("cmp.w imm,reg", LIST_BYTES - 4 - need - GAME_ROOM, "r2")
    b.branch("bgt", "out")
    b.raw(IRQ_OFF)
    b.emit("mov.b imm,abs", (layout.BANK << 4) | 1, BANKREG)
    _copy(b, "copy", "r4")
    b.emit("mov.w reg,abs", "r1", LIST_PTR)
    b.emit("mov.b imm,abs", SELECT_BANK, BANKREG)
    b.raw(IRQ_ON)
    b.label("loaded")
    b.emit("mov.b abs,abs", CS_SHOWN, CS_LOADED)
    b.label("out")
    b.emit("popm imm", SAVE_COPY)
    b.emit("rsr")
    out["carload"] = b.bytes()

    # cardraw: the shown car, turning, through the game's object drawer -------------------------------------------------------------
    b = Block(here())
    b.emit("pushm imm", SAVE_ALL)
    b.emit("mov.w disp[reg],reg", 0xE, "r25", "r9")         # the entity's object frame, put back after
    b.emit("push reg", "r9")
    b.emit("movz.hw abs,reg", CS_YAW, "r10")
    b.emit("add.w imm,reg", YAW_STEP, "r10")
    b.emit("mov.h reg,abs", "r10", CS_YAW)
    b.emit("shl.w imm,reg", 16, "r10")                      # the yaw sign-extended (a turn = 0x10000)
    b.emit("sha.w imm,reg", -16, "r10")
    b.emit("movz.bw abs,reg", CS_SHOWN, "r11")
    b.emit("mul.w imm,reg", ENTRY, "r11")
    b.emit("add.w imm,reg", at("cartable"), "r11")
    b.emit("mov.w imm,reg", FRAME_MODE[0], "r0")
    b.emit("jsr abs", OBJECT_NEW)
    b.emit("mov.w imm,disp[reg]", at("carframe"), 0xE, "r25")
    f = lambda x: float_bits(float(x))
    for w in (TGP_PUSH, TGP_IDENT, TGP_TRANS, f(0.0), f(LIFT), f(DISTANCE), TGP_ROTX, PITCH, TGP_ROTY):
        b.emit("mov.w imm,[reg]", w, "r24")
    b.emit("mov.w reg,[reg]", "r10", "r24")
    b.emit("mov.w [reg],reg", "r11", "r0")                  # the body
    b.emit("jsr abs", DRAWER)
    b.emit("mov.w disp[reg],reg", 8, "r11", "r12")          # the cell block: the wheels and their hub places
    for k in range(4):
        b.emit("mov.w imm,[reg]", TGP_PUSH, "r24")
        b.emit("mov.w imm,[reg]", TGP_TRANS, "r24")
        for i in range(3):
            b.emit("mov.w disp[reg],[reg]", layout.C_OFFSETS + 12 * k + 4 * i, "r12", "r24")
        b.emit("mov.w disp[reg],reg", layout.C_WHEELS + 4 * k, "r12", "r0")
        b.emit("jsr abs", DRAWER)
        b.emit("mov.w imm,[reg]", TGP_POP, "r24")
    b.emit("mov.w imm,[reg]", TGP_POP, "r24")
    b.emit("mov.w imm,reg", FRAME_MODE[1], "r0")
    b.emit("jsr abs", OBJECT_NEW)
    b.emit("pop reg", "r9")
    b.emit("mov.w reg,disp[reg]", "r9", 0xE, "r25")
    b.emit("popm imm", SAVE_ALL)
    b.emit("rsr")
    out["cardraw"] = b.bytes()

    # cardone (from `start`, every logic frame from a lock to the race load): after CAR SELECT's lock the car (copied first if a lock
    # on a step's pass left none loaded: drawn from the next pass), else the chained screen's lock look ------------------------------
    b = Block(here())
    b.emit("cmp.b imm,abs", CARS_PHASE, DIR_PHASE)
    b.branch("be", "car")
    b.emit("jmp abs", inputs.fallback)
    b.label("car")
    b.emit("cmp.b abs,abs", CS_SHOWN, CS_LOADED)
    b.branch("bne", "load")
    b.emit("jmp abs", at("cardraw"))
    b.label("load")
    b.emit("jmp abs", at("carload"))
    out["cardone"] = b.bytes() + bytes((-(here() + len(b.bytes()))) % 4)     # the tables after it 4-aligned

    # the tables --------------------------------------------------------------------------------------------------------------------
    rows_at, rows = {}, b""
    for k, c in enumerate(inputs.cars):
        if c.rows:
            rows_at[k] = at("carrows") + len(rows)
            rows += b"".join(struct.pack("<3I", *r) for r in c.rows) + bytes(ROW_BYTES)
    table = b""
    for k, c in enumerate(inputs.cars):
        hl, col = highlight(k)
        table += struct.pack("<6I", c.body, rows_at.get(k, 0), c.cells, txt(f"big{k}"), txt(f"hl{k}"),
                             tile_address(0, ROW_CELL[0], col))
    out["cartable"] = table
    out["carrows"] = rows
    t = b"".join(s for _, s in text_items())
    out["cartext"] = t + bytes((-len(t)) % 4)
    out["carframe"] = struct.pack("<I2fI3f2f", 9, ZOOM, ZOOM, 0xA, *LIGHT, *VIEW)
    assert tuple(out) == ROUTINES + TABLES and len(texts) == len(offs)
    return out


def code_layout(base: int, inputs: Inputs, tune: ScreenTune = ScreenTune()) -> dict[str, int]:
    """Each routine's and table's address at `base`, and "end", settled (a branch's length can follow an address)."""
    mine: dict[str, int] = {}
    for _ in range(4):
        addrs, a = {}, base
        for name, code in routines(base, mine, inputs, tune).items():
            addrs[name] = a
            a += len(code)
        addrs["end"] = a
        if addrs == mine:
            return mine
        mine = addrs
    raise PatchError("CAR SELECT's code layout does not settle")


# ---- the sites (in the weather's code, changed in place) ------------------------------------------------------------------------
@dataclass(frozen=True)
class Site:
    name: str
    addr: int
    old: bytes
    new: bytes


def weather_code() -> dict[str, int]:
    """The weather screen's routines' addresses (they do not depend on what the code reads: weather.screen.code_layout)."""
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.weather import layout as wl, screen as ws
    return ws.code_layout(wl.block("screen code").start, directory_layout(), ws.Inputs.placeholder())


def chain_of(rs: RomSet) -> Chain:
    """The screen CAR SELECT follows in `rs`, told by `start`'s jump (main's `start`, the weather layout's site "start's jmp
    dirdone"): `jmp wxdone`, COURSE WEATHER (its lock in `wxsel`, its hold `wxcursor`); `jmp dirdone`, a set without the weather,
    COURSE DIRECTION (its lock in `dirsel`, its hold `dirdone`, what `start` shows after that lock). That screen's selector must hold
    exactly one `mov.w #FC277C, A[R25]`. PatchError naming the site otherwise (neither chain: both named)."""
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.weather import layout as wl
    w, d = weather_code(), directory_layout()
    handler = asm("mov.w imm,disp[reg]", COURSE_LOCK, HANDLER, "r25")
    start = next(b for b in wl.blocks() if b.name == "start's jmp dirdone").start
    have = rs.program[start - V60_PROGRAM:start - V60_PROGRAM + 6]
    if have == asm("jmp abs", w["wxdone"]):
        name, (lo, hi), hold, fallback, mark = "weather", (w["wxsel"], w["wxdraw"]), w["wxcursor"], w["wxdone"], WEATHER_LOCKED
        sel = "wxsel"
    elif have == asm("jmp abs", d["dirdone"]):
        name, (lo, hi), hold, fallback, mark = "direction", (d["dirsel"], d["dirdone"]), d["dirdone"], d["dirdone"], DIRECTION_LOCKED
        sel = "dirsel"
    else:
        raise PatchError(f"start's jmp ({start:#x}) holds {have.hex()}: neither COURSE WEATHER's `jmp wxdone` nor COURSE "
                         f"DIRECTION's `jmp dirdone`, so no screen for CAR SELECT to follow")
    code = rs.program[lo - V60_PROGRAM:hi - V60_PROGRAM]
    if code.count(handler) != 1:
        raise PatchError(f"the {name} lock's handler: `{sel}` ({lo:#x}) holds {code.count(handler)} `mov.w #FC277C, A[R25]`, not one")
    return Chain(name, lo + code.index(handler), hold, fallback, mark, start)


def sites(rs: RomSet, lay: dict[str, int] | None = None) -> list[Site]:
    """The two sites of the chain (`chain_of`, checked on `rs`): the chained screen's lock's handler and `start`'s jump to its lock
    look. `lay`: this code's addresses (placeholders when None: the bytes' lengths are the same)."""
    ch = chain_of(rs)
    lay = lay or {"carsel": 0x100000, "cardone": 0x100000}
    handler = lambda target: asm("mov.w imm,disp[reg]", target, HANDLER, "r25")
    look = "wxdone" if ch.name == "weather" else "dirdone"
    return [Site(f"the {ch.name} lock's handler", ch.lock, handler(COURSE_LOCK), handler(lay["carsel"])),
            Site(f"start's jmp {look}", ch.start, asm("jmp abs", ch.fallback), asm("jmp abs", lay["cardone"]))]


def inputs_of(rs: RomSet, inst) -> Inputs:
    """The routines' inputs on `rs` (the chain's, each car's entry)."""
    ch = chain_of(rs)
    return Inputs(ch.hold, ch.fallback, ch.mark, cars_of(rs, inst))


def cars_of(rs: RomSet, inst) -> tuple[Car, ...]:
    """Each car's entry from the install (`install.Installed`): the F-1's body record read from the set (the car table's first row),
    the four cars' from the install; each car's preview rows: its body, then its four wheels (which lie together in its copy), in
    uploads of at most carrier.CHUNK halfwords, at the addresses its whole copy gives them, from its payload."""
    from vrtools.arcade.cars.install import CAR_TABLE, STORED, pieces
    body0 = struct.unpack_from("<I", rs.boot, CAR_TABLE - V60_BOOT)[0]
    out = [Car(body0, (), inst.cells[0])]
    for k in range(1, CARS):
        img = inst.images[k]
        nxt = lambda n: img.starts[STORED[STORED.index(n) + 1]]
        wheels = ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr")
        if [img.starts[w] for w in wheels] != sorted(img.starts[w] for w in wheels) or any(
                nxt(wheels[i]) != img.starts[wheels[i + 1]] for i in range(3)):
            raise PatchError(f"car {k}: its four wheels do not lie together in its copy")
        rows = []
        for first, last in (("body", "body"), ("wheel_fl", "wheel_rr")):
            adr = img.starts[first]
            n = nxt(last) - adr
            rows += [(inst.sources[k] + 4 * off, a, m) for off, a, m in pieces(adr - layout.POLY_RAM[0], adr, n)]
        out.append(Car(inst.records[k]["body"], tuple(rows), inst.cells[k]))
    return tuple(out)


def install(rs: RomSet, inst, tune: ScreenTune = ScreenTune()) -> RomSet:
    """CAR SELECT on a set the cars are installed in (`inst`: what install._install placed), as a new set: its block (layout's "cars
    screen", checked erased) and its two sites (checked first). PatchError, nothing written, otherwise."""
    import dataclasses
    block = layout.block("cars screen")
    have = rs.program[block.start - V60_PROGRAM:block.start - V60_PROGRAM + block.size]
    if any(x != 0xFF for x in have):
        raise PatchError(f"the cars block 'cars screen' ({block.start:#x}, {block.size} bytes) is not erased")
    sites(rs)
    inputs = inputs_of(rs, inst)
    lay = code_layout(block.start, inputs, tune)
    if lay["end"] > block.start + block.size:
        raise PatchError(f"CAR SELECT's code ({lay['end'] - block.start} bytes) does not fit its block ({block.size})")
    code = b"".join(routines(block.start, lay, inputs, tune).values())
    program = bytearray(rs.program)
    program[block.start - V60_PROGRAM:block.start - V60_PROGRAM + len(code)] = code
    for s in sites(rs, lay):
        program[s.addr - V60_PROGRAM:s.addr - V60_PROGRAM + len(s.old)] = s.new
    return dataclasses.replace(rs, program=bytes(program))
