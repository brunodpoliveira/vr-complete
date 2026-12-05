"""COURSE IS SELECTED! READY TO GO! when linked (design D6.5, D8; the stage plan docs/superpowers/plans/
2026-12-02-linked-stage-A1-course.md section 10): after state 5's end has set the menu entry (settle.py's `menu`), the three-slot
window is redrawn on it, one phase a logic frame from the link's per-frame routine while the mode is the select's: phases 1, 2, 3 draw
slot 0, 1, 2 (select.draw's body for one slot: the layer-A panel by the game's blitter, the entry's picture by `picture`, or its plain
layer-B map), phase 4 prints the line, then the phase goes to 0. The game's `start` (select.py, every logic frame of the locked
handler) recolours the slots by the menu entry (its chosen palettes, the other two grey) and draws the cursor frame there, as it does
on one cabinet: once the window is the entry's, the highlight is right.

THE LINE (A1: the course's name; A2 its two words; A3 the car): `line_text`, "<NAME>   <NORMAL|REVERSE>   <DRY|RAIN>   <CAR>",
composed at run time into the RAM buffer layout.LINE from the entry's load record's name field (NUL-ended), the direction flag, the
weather byte and the car index (the words from the table "line words": NORMAL, REVERSE, DRY, the RAIN word, then cars.screen.NAMES; an
index past the five reads as the F-1, as the cars' hooks read it). A1 and A2 printed it in the countdown font (2 x 3 cells a letter);
with the car the longest line is 39 letters, 78 columns in that font, so A3 (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md section 11)
prints it in the game's 8 x 16 font (hudname.PRINTER, its colour cell ATTR := LINE_COLOUR, put back after), one column a letter, rows
LINE_ROW and LINE_ROW + 1 (READY TO GO! takes rows 36-38, the bottom bar starts at row 43), centred on column LINE_CENTRE (the title's
centre): its first column LINE_CENTRE - its length // 2.

A2's restore (the stage plan docs/superpowers/plans/2026-12-02-linked-stage-A2-direction-weather.md section 11): when the apply found
the screens open (DIR_PHASE not 0) it sets PHASE to RESTORE_FIRST and NO_LINE: the course select's look is put back before state 5's
end, one phase a logic frame: RESTORE_FIRST layer 0 cleared and layer 2's checker (the screens' own first phase), then the course
select draw's tail (screens.COURSE_TAIL: the labels, the panel, the bar, the arrows) and the transmission's labels under the slots
(screens.LABELS, as screens.TRANSMISSION latched them at the course lock), then WAITING FOR CHALLENGERS (screens.WFC), then
the slot phases 1-3 on the current menu entry, and with NO_LINE no line. `menu` (state 5's end) clears NO_LINE and starts phase 1."""
from __future__ import annotations

from vrtools.arcade import directory
from vrtools.arcade.cars import layout as cars_layout
from vrtools.arcade.cars.screen import NAMES as CAR_WORDS, WHITE
from vrtools.arcade.course import DIRECTION_RAM
from vrtools.arcade.dirscreen import CHECKER, CLEAR_LAYER, LABELS as DIRECTION_WORDS, tile_address
from vrtools.arcade.hudname import ATTR as HUD_ATTR, PRINTER as HUD_PRINTER
from vrtools.arcade.link import layout
from vrtools.arcade.select import BLIT, MENU_INDEX
from vrtools.arcade.v60asm import Block
from vrtools.arcade.weather import WEATHER_BYTE

PHASES = 4                              # slots 0, 1, 2, then the line
LINE_ROW, LINE_CENTRE = 40, 32
LINE_COLOUR = WHITE                     # A3: the line in the game's 8 x 16 font (hudname.PRINTER), white (the stage plan, section 7)
SAVED = 0x1C003FFF                      # R0-R13, R26-R28: the blitter, `picture`, the printer and FC2DE9's string moves clobber some
RESTORE_FIRST = 0x11                    # the restore's phases: 0x11, 0x12, 0x13, then the slot phases
GAP = "   "                             # between the line's words


def weather_words() -> tuple[str, str]:
    """DRY and the RAIN word of the weather screen's labels (weather.screen's "wxtext": DRY, then ScreenTune's rain_word)."""
    from vrtools.arcade.weather.tune import ScreenTune
    return ("DRY", ScreenTune().rain_word)


def line_text(name: str, direction: int, weather: int, car: int) -> str:
    """The result screen's line for a race of entry `name`, the direction flag, the weather byte and the car index as raced."""
    return GAP.join((name, DIRECTION_WORDS[direction], weather_words()[weather], CAR_WORDS[car]))


def line_cell(text: str) -> int:
    """The tile RAM address of the line's first cell for a line of len(text) letters (one cell each, the 8 x 16 font), centred on
    LINE_CENTRE (its first cell LINE_CENTRE - len // 2)."""
    return tile_address(0, LINE_ROW, LINE_CENTRE - len(text) // 2)


def words() -> bytes:
    """The table "line words": NORMAL, REVERSE, DRY, the RAIN word and the five cars' names (cars.screen.NAMES), each NUL-ended, in
    that order."""
    return b"".join(w.encode() + b"\0" for w in DIRECTION_WORDS + weather_words() + CAR_WORDS)


def routines(at: int, lay: dict, d, menu: int) -> dict[str, bytes]:
    """"phase" (one drawing phase, the one layout.PHASE names, then the next; called by settle.py's `frame` while PHASE is not 0)
    and its table "line words", laid out from `at`. LinkError when the longest line does not fit the buffer or the screen."""
    from vrtools.arcade.link import LinkError
    longest = max(len(line_text(e.name, k, w, c)) for e in d for k in (0, 1) for w in (0, 1) for c in range(len(CAR_WORDS)))
    if longest + 1 > layout.LINE_BYTES or longest > 2 * LINE_CENTRE:
        raise LinkError(f"the result screen's longest line ({longest} letters) does not fit its buffer or the screen")
    out: dict[str, bytes] = {}
    size = len(_phase(at, lay, menu, 0))                     # measured with a placeholder for its table's address
    out["phase"] = _phase(at, lay, menu, at + size)          # assembled at its place, the table right after it
    if len(out["phase"]) != size:
        raise LinkError(f"the result screen's phase routine took {len(out['phase'])} bytes at its place, not the {size} measured: "
                        "its table's address would be wrong")
    out["line words"] = words()
    assert len(d) == directory.ENTRIES
    return out


def _copy(b: Block, k: int) -> None:
    """Copy the NUL-ended string at R0 to R1 (both advanced; R1 left on the NUL's place)."""
    b.label(f"copy{k}")
    b.emit("movz.bw [reg],reg", "r0", "r2")
    b.emit("cmp.w imm,reg", 0, "r2")
    b.branch("be", f"copied{k}")
    b.emit("mov.b reg,[reg]", "r2", "r1")
    b.emit("add.w imm,reg", 1, "r0")
    b.emit("add.w imm,reg", 1, "r1")
    b.branch("br", f"copy{k}")
    b.label(f"copied{k}")


def _gap(b: Block) -> None:
    for _ in GAP:
        b.emit("mov.b imm,[reg]", ord(" "), "r1")
        b.emit("add.w imm,reg", 1, "r1")


def _phase(at: int, lay: dict, menu: int, table: int) -> bytes:
    """The phase routine at `at`, its table "line words" at `table` (0 when measuring: a placeholder of the same encoding's length)."""
    from vrtools.arcade.link import screens
    table = table or 0x7FFFFF00
    b = Block(at)
    b.emit("pushm imm", SAVED)
    b.emit("movz.bw abs,reg", layout.PHASE, "r10")
    b.emit("cmp.w imm,reg", RESTORE_FIRST, "r10")
    b.branch("bge", "restore")
    b.emit("cmp.w imm,reg", PHASES, "r10")
    b.branch("be", "line")
    b.branch("bgt", "done")
    b.emit("sub.w imm,reg", 1, "r10")                                    # R10 = the slot
    b.emit("movz.bw abs,reg", MENU_INDEX, "r9")                          # R9 = the window's first entry, as `draw` computes it
    b.emit("sub.w imm,reg", 1, "r9")
    b.emit("cmp.w imm,reg", 0, "r9")
    b.branch("bge", "lo")
    b.emit("mov.w imm,reg", 0, "r9")
    b.label("lo")
    b.emit("cmp.w imm,reg", menu - 3, "r9")
    b.branch("ble", "hi")
    b.emit("mov.w imm,reg", menu - 3, "r9")
    b.label("hi")
    b.emit("mov.w reg,reg", "r9", "r8")
    b.emit("add.w reg,reg", "r10", "r8")                                 # R8 = the slot's entry
    b.emit("mov.w reg,reg", "r8", "r11")
    b.emit("mul.w imm,reg", directory.SELECT_SIZE, "r11")
    b.emit("add.w imm,reg", lay["select"], "r11")
    b.emit("mov.w disp[reg],reg", 8, "r11", "r0")                        # the layer-A map
    b.emit("mov.w abs(reg),reg", lay["slot_a"], "r10", "r1")
    b.emit("jsr abs", BLIT)
    b.emit("mov.w abs(reg),reg", lay["pictures"], "r8", "r11")           # the entry's picture record
    b.emit("cmp.w imm,reg", 0, "r11")
    b.branch("be", "plain")
    b.emit("mov.w abs(reg),reg", lay["slot_b"], "r10", "r12")
    b.emit("mov.w abs(reg),reg", lay["slot_tile"], "r10", "r13")
    b.emit("jsr abs", lay["picture"])
    b.branch("br", "next")
    b.label("plain")
    b.emit("mov.w reg,reg", "r8", "r11")
    b.emit("shl.w imm,reg", 6, "r11")
    b.emit("add.w imm,reg", lay["load"], "r11")
    b.emit("mov.w disp[reg],reg", directory.LOAD_FIELDS["panel_b"], "r11", "r0")
    b.emit("mov.w abs(reg),reg", lay["slot_b"], "r10", "r1")
    b.emit("jsr abs", BLIT)
    b.label("next")
    b.emit("movz.bw abs,reg", layout.PHASE, "r10")
    b.emit("add.w imm,reg", 1, "r10")
    b.emit("cmp.w imm,reg", PHASES, "r10")
    b.branch("bne", "step")
    b.emit("cmp.b imm,abs", 0, layout.NO_LINE)                          # the restore's slots: no line (state 5's end draws it)
    b.branch("bne", "done")
    b.label("step")
    b.emit("mov.b reg,abs", "r10", layout.PHASE)
    b.branch("br", "out")
    b.label("restore")                                                   # A2: the course select's look put back
    b.branch("bne", "restore2")
    b.emit("mov.w imm,reg", tile_address(0, 0, 0), "r0")
    b.emit("jsr abs", CLEAR_LAYER)
    b.emit("jsr abs", CHECKER)
    b.branch("br", "restored")
    b.label("restore2")
    b.emit("cmp.w imm,reg", RESTORE_FIRST + 1, "r10")
    b.branch("bne", "restore3")
    b.emit("jsr abs", screens.COURSE_TAIL)
    b.emit("cmp.b imm,abs", 0, screens.TRANSMISSION)                     # the transmission's labels, as latched at the course lock
    b.branch("be", "labels0")
    b.emit("jsr abs", screens.LABELS[1])
    b.branch("br", "restored")
    b.label("labels0")
    b.emit("jsr abs", screens.LABELS[0])
    b.branch("br", "restored")
    b.label("restore3")
    b.emit("cmp.w imm,reg", RESTORE_FIRST + 2, "r10")
    b.branch("bne", "done")
    b.emit("jsr abs", screens.WFC)
    b.emit("mov.b imm,abs", 1, layout.PHASE)                             # then the slots
    b.branch("br", "out")
    b.label("restored")
    b.emit("movz.bw abs,reg", layout.PHASE, "r10")
    b.emit("add.w imm,reg", 1, "r10")
    b.emit("mov.b reg,abs", "r10", layout.PHASE)
    b.branch("br", "out")
    b.label("line")                                                      # the line under READY TO GO!
    b.emit("movz.bw abs,reg", MENU_INDEX, "r0")                          # the name
    b.emit("shl.w imm,reg", 6, "r0")
    b.emit("add.w imm,reg", lay["load"] + directory.LOAD_FIELDS["name"], "r0")
    b.emit("mov.w imm,reg", layout.LINE, "r1")
    _copy(b, 0)
    _gap(b)
    b.emit("mov.w imm,reg", table, "r0")                                 # NORMAL or REVERSE
    b.emit("cmp.b imm,abs", 0, DIRECTION_RAM)
    b.branch("be", "normal")
    b.emit("mov.w imm,reg", table + len(DIRECTION_WORDS[0]) + 1, "r0")
    b.label("normal")
    _copy(b, 1)
    _gap(b)
    dry = table + sum(len(w) + 1 for w in DIRECTION_WORDS)
    b.emit("mov.w imm,reg", dry, "r0")                                   # DRY or RAIN
    b.emit("cmp.b imm,abs", 0, WEATHER_BYTE)
    b.branch("be", "dry")
    b.emit("mov.w imm,reg", dry + len(weather_words()[0]) + 1, "r0")
    b.label("dry")
    _copy(b, 2)
    _gap(b)                                                              # A3: the car's name
    cars = dry + sum(len(w) + 1 for w in weather_words())
    b.emit("mov.w imm,reg", cars, "r0")
    b.emit("movz.bw abs,reg", cars_layout.CAR_BYTE, "r3")
    b.emit("cmp.w imm,reg", len(CAR_WORDS) - 1, "r3")
    b.branch("bnh", "skip")                                              # (an index no car has reads as the F-1, as the hooks do)
    b.emit("mov.w imm,reg", 0, "r3")
    b.label("skip")                                                      # past R3 names
    b.emit("cmp.w imm,reg", 0, "r3")
    b.branch("be", "car")
    b.label("nul")
    b.emit("movz.bw [reg],reg", "r0", "r2")
    b.emit("add.w imm,reg", 1, "r0")
    b.emit("cmp.w imm,reg", 0, "r2")
    b.branch("bne", "nul")
    b.emit("sub.w imm,reg", 1, "r3")
    b.branch("br", "skip")
    b.label("car")
    _copy(b, 3)
    b.emit("mov.b imm,[reg]", 0, "r1")
    b.emit("sub.w imm,reg", layout.LINE, "r1")                           # R1 = the length; the first cell LINE_CENTRE - it // 2
    b.emit("shl.w imm,reg", -1, "r1")
    b.emit("shl.w imm,reg", 1, "r1")
    b.emit("mov.w imm,reg", tile_address(0, LINE_ROW, LINE_CENTRE), "r0")
    b.emit("sub.w reg,reg", "r1", "r0")
    b.emit("mov.w reg,reg", "r0", "r1")
    b.emit("mov.w imm,reg", layout.LINE, "r0")
    b.emit("mov.w abs,reg", HUD_ATTR, "r9")                             # the printer's colour cell, put back after
    b.emit("mov.w imm,abs", LINE_COLOUR, HUD_ATTR)
    b.emit("jsr abs", HUD_PRINTER)
    b.emit("mov.w reg,abs", "r9", HUD_ATTR)
    b.label("done")
    b.emit("mov.b imm,abs", 0, layout.PHASE)
    b.label("out")
    b.emit("popm imm", SAVED)
    b.emit("rsr")
    return b.bytes()
