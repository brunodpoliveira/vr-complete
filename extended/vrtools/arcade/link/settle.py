"""The picks sent, the leader's settle, every cabinet's apply, the gates (design D6.1-D6.3, D6.6, D6.8; the stage plan
docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md sections 3-8). V60 code in the link program block, every routine entered
from code only a linked cabinet runs (layout's boot sites); nothing runs on a NO LINK cabinet, where GATE and LAPS_GATE stay 0.

- `pick` (the select handler's vote write, every logic frame while choosing): the game's own write of the template into +0x10a, then
  P_ENTRY := the cursor's menu entry. Both stop at the lock, so the leader reads P_ENTRY under the condition the game's tally reads
  +0x10a.
- `frame` (the link's per-frame routine's first instruction, which it ends with): TICK + 1 modulo vote.DRAW_RANGE; the signature into
  P_SIGNATURE; at the select's start (mode and next mode 0x10, sub-state below 2) R_SETTLED, R_OURS and P_DONE cleared, once locked
  (sub-state 2 to 4) P_DONE := 1; on every frame of the attract, the coin screens and the select before the result (not its last
  frame, whose sub-state is 0 again with the load next), the gates put back (GATE, LAPS_GATE 1,
  ACTIVE and the result screen's phase 0); in a settled race of ours with RACE MODE GRANDPRIX, from the results on (modes 0x15, 0x16,
  0x1b and above), bit 1 of 0x501174 cleared, which the race end's record test needs (GRANDPRIX records nothing); while the result
  screen draws, its next phase (result.py).
- `settle` (state 2's leader, the group locked): sub-state 3, then R_* in the own frame: not ours with the operator's fixed course
  or any roster member whose P_SIGNATURE is not this ROM's or whose P_ENTRY is off the wheel; else the entry most members picked, a
  tie drawn with r = TICK among the tied entries only (vote.settle's rule), R_DRAWS[0] = r, R_OURS = 1; always R_SETTLED = 1.
- `apply` (state 4's linked branch, the first frame of sub-state 5): sub-state 5, then from the leader's frame only (the leader cell
  +0x10e): R_SETTLED, R_OURS and the leader's P_SIGNATURE this ROM's -> ACTIVE, APPLIED, the template into the data index, the
  ranking id, GATE 0, LAPS_GATE 0 (1 with GRANDPRIX), the lap count (GRANDPRIX's linked one; else the entry's load record's, which
  the loader writes again, or for an entry whose record carries none, an original, the NO LINK set-up's: so the count is the race's
  from the result on, before the load); otherwise the arcade's own linked game: ACTIVE 0, the gates 1, the direction word (and
  with it the weather byte) and the car index cleared, the linked set-up's lap count.
- `menu` (state 5's end, in place of the game's write of the template's original into the menu entry): ACTIVE -> the menu entry, the
  data index and the select entity's course := the settled entry and its template; else the game's own write (re-encoded absolute);
  then the result screen's first phase.
- `boot` (the boot's call of the network check, reached only with LINK ID not NO LINK, after the boot's clear of the work RAM): GATE
  and LAPS_GATE := 1, then the network check: so on a linked cabinet both are nonzero before its first course load (the attract's
  included), not only from the layer's first linked logic frame (fix round 1, the review's gap).

Stage A2 (docs/superpowers/plans/2026-12-02-linked-stage-A2-direction-weather.md sections 4, 6, 8-11):
- `frame`, at the select's start (sub-state below 2): P_DONE := 1 already on the pass whose state 1 goes to sub-state 2 (the
  countdown at 0 or below: the game's own copy of the sub-state in the frame and P_DONE then change on the same pass);
  P_DIRECTION := the direction flag, P_WEATHER := the weather byte once the
  weather is locked (DIR_PHASE 4), else 0; DRAW_DIR := TICK while the direction is not locked, DRAW_WX := TICK while the weather is
  not; with the weather locked, the select entity's handler carsel (the weather lock's, screens.chain) became the game's course lock
  handler: CAR SELECT stayed shut (removed by A3).
- `settle`: after the entry, the direction and the weather, each its own vote of two picks (a pick above 1: not ours; a tie, the own
  draw cell mod 2, copied to R_DRAWS[1], [2]) into R_DIRECTION, R_WEATHER.
- `apply`: with the screens open (DIR_PHASE not 0) the result screen's restore first (result.py, PHASE := RESTORE_FIRST, NO_LINE);
  ours: the flag and the weather byte := the leader's R_DIRECTION, R_WEATHER, DIR_PHASE 0, the car byte 0; not ours: as A1 (the word
  and the car cleared). `menu` clears NO_LINE.
- `hold` (the leader's two decrements of the shared countdown, screens.py's "hold" sites): the countdown decremented unless it is 1
  or less and the game's tally (screens.TALLY) says a roster member is not locked yet.

Stage A3 (docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md sections 1, 2, 7-9):
- `frame`: no redirect (CAR SELECT opens after the weather's lock); P_WEATHER also while DIR_PHASE is CARS_PHASE; P_CAR := CS_SHOWN
  once CAR SELECT is locked (DIR_PHASE CARS_PHASE, CS_STATE LOCKED: the index itself is cleared by hook A's `_f1_only` on every pass
  before the apply), else 0; DRAW_CAR := TICK until the car lock; on the pass before WAITING FOR CHALLENGERS' (state 1, the countdown
  at 1, CAR SELECT locked) CAR SELECT's instruction blanked, which the game's drawing would leave half showing.
- `settle`: the car, its own vote among the five (a pick at or above CARS: not ours; a tie, DRAW_CAR mod the tied cars, copied to
  R_DRAWS[3]) into R_CAR.
- `apply`: ours: the car index := R_CAR (with GATE 0 the cars' hooks copy and set up that car at the load, as on one cabinet).

The lap counts are the boot's own set-ups' immediates, read from the set at the build (`setup_laps`), never typed here."""
from __future__ import annotations

from vrtools.arcade import directory, race, ranking
from vrtools.arcade.cars import layout as cars_layout
from vrtools.arcade.cars.install import MODE, NEXT_MODE, OPERATOR_COURSE as COURSE_SELECT     # (the game's copy of COURSE SELECT)
from vrtools.arcade.cars.screen import CARS, CARS_PHASE, CS_SHOWN, CS_STATE, INSTRUCTION, INSTRUCTION_CELL, LOCKED as CS_LOCKED
from vrtools.arcade.course import DIRECTION_RAM
from vrtools.arcade.dirgfx import BLANK_TILE
from vrtools.arcade.dirscreen import DIR_ARMED, DIR_PHASE, DIR_SHOWN, HANDLER, TIMER, tile_address
from vrtools.arcade.select import MENU_INDEX
from vrtools.arcade.link import frame, layout, result, vote
from vrtools.arcade.romset import V60_BOOT, RomSet
from vrtools.arcade.v60asm import Block
from vrtools.arcade.weather import WEATHER_BYTE

SUBSTATE = layout.SUBSTATE
RACE_MODE = 0x501105                                    # the game's copy of the operator's RACE MODE (the boot's set-up reads it)
LAP_FLAGS = 0x501174                                    # bit 1: set at each lap's completion; the race end's record test reads it
SELECT_ENTITY = 0x501318
SELECT_COURSE = 0x36                                    # the select entity's course (state 5 writes the data index there)
SELECT_TEMPLATE, SELECT_ID = 0x14, ranking.SELECT_ID_OFFSET     # a select record's template and ranking id (`id_store`'s two bytes)
SELECT_SIZE = directory.SELECT_SIZE
SELECT_MODE, RESULT_MODES, AFTER_RESULTS = 0x10, (0x15, 0x16), 0x1B
LOCKED, RESULT = 2, 5                                   # the select's sub-states: locked or countdown over; the result (linked)
SETUPS = {"alone": 0xFE10FB, "linked": 0xFE114B, "grandprix": 0xFE1178}   # the boot's lap count writes (`mov.b #n, 5011A4`)
ROUTINES = ("frame", "pick", "settle", "apply", "menu", "boot", "hold")
WEATHER_LOCKED = 4                                      # DIR_PHASE once the weather is locked (weather.screen.LOCKED)
DIRECTION_LOCKED = 2                                    # DIR_PHASE from the direction lock (dirscreen: 0 none, 1 choosing, 2 locked)
# the arcade path clears the direction word whole, which holds the weather byte (weather.WEATHER_BYTE): `routines` checks it


def setup_laps(rs: RomSet) -> dict[str, int]:
    """The lap count each of the boot's set-ups writes (NO LINK, linked, linked with GRANDPRIX), read from their instructions;
    LinkError when one is not `mov.b #n, 5011A4`."""
    from vrtools.arcade.link import LinkError
    out = {}
    for name, addr in SETUPS.items():
        raw = rs.boot[addr - V60_BOOT:addr - V60_BOOT + 9]
        tail = b"\xf3" + race.LAP_COUNT.to_bytes(4, "little")
        if raw[:2] == b"\x09\x80" and raw[2] & 0xF0 == 0xE0 and raw[3:8] == tail:
            out[name] = raw[2] & 0x0F
        elif raw[:3] == b"\x09\x80\xf4" and raw[4:9] == tail:
            out[name] = raw[3]
        else:
            raise LinkError(f"the boot's {name} set-up at {addr:#x} is not the lap count's `mov.b #n, {race.LAP_COUNT:X}`")
    return out


def _slot_of_leader(b: Block, reg: str, fail: str) -> None:
    """`reg` := the slot of the leader this cabinet follows (own frame's G_LEADER, 1..MAX_NODES), else branch to `fail`."""
    b.emit("movz.bw abs,reg", frame.OWN + frame.G_LEADER, reg)
    b.emit("cmp.w imm,reg", 1, reg)
    b.branch("blt", fail)
    b.emit("cmp.w imm,reg", frame.MAX_NODES, reg)
    b.branch("bgt", fail)
    b.emit("mul.w imm,reg", frame.FRAME, reg)
    b.emit("add.w imm,reg", frame.OWN, reg)


def _signed(b: Block, reg: str, fail: str) -> None:
    """Branch to `fail` unless the frame at `reg` carries this ROM's signature (its six bytes at layout.SIGNATURE_AT)."""
    b.emit("cmp.w abs,disp[reg]", layout.SIGNATURE_AT, frame.P_SIGNATURE, reg)
    b.branch("bne", fail)
    b.emit("cmp.h abs,disp[reg]", layout.SIGNATURE_AT + 4, frame.P_SIGNATURE + 4, reg)
    b.branch("bne", fail)


def _record(b: Block, entry: str, reg: str, lay: dict) -> None:
    """`reg` := the select record of menu entry `entry` (a register)."""
    b.emit("mov.w reg,reg", entry, reg)
    b.emit("mul.w imm,reg", SELECT_SIZE, reg)
    b.emit("add.w imm,reg", lay["select"], reg)


def routines(at: int, lay: dict, laps: dict[str, int], menu: int, phase_at: int, split: dict[str, int] | None = None) -> dict[str, bytes]:
    """The routines, laid out one after another from `at` (ROUTINES order); `lay` the directory's layout, `laps` setup_laps,
    `menu` the wheel's entries, `phase_at` result.py's phase routine, `split` the addresses `frame` hands the screens' first passes
    by (screens.SPLIT: "wxdir", "wxsel", "dopen", "wopen"; None when measuring: placeholders of the same encoding's length)."""
    from vrtools.arcade.link import LinkError, screens
    from vrtools.arcade.weather.screen import HOLDING as WX_HOLDING, LOCKED as WX_LOCKED, ORIGINALS as WX_ORIGINALS
    if WX_LOCKED != WEATHER_LOCKED:
        raise LinkError(f"the weather screen's locked phase is {WX_LOCKED}, not the {WEATHER_LOCKED} the layer reads")
    if not DIRECTION_RAM <= WEATHER_BYTE < DIRECTION_RAM + 4:
        raise LinkError("the direction word the arcade path clears no longer holds the weather byte (weather.WEATHER_BYTE)")
    out: dict[str, bytes] = {}

    def here() -> int:
        return at + sum(len(c) for c in out.values())
    own = frame.OWN
    # ---- frame: every linked logic frame; ends with the instruction it replaces (R20 := the own frame)
    b = Block(here())
    b.emit("pushm imm", 0b11)                                              # R0, R1
    b.emit("movz.bw abs,reg", layout.TICK, "r0")
    b.emit("add.w imm,reg", 1, "r0")
    b.emit("cmp.w imm,reg", vote.DRAW_RANGE, "r0")
    b.branch("blt", "tick")
    b.emit("mov.w imm,reg", 0, "r0")
    b.label("tick")
    b.emit("mov.b reg,abs", "r0", layout.TICK)
    b.emit("mov.w abs,abs", layout.SIGNATURE_AT, own + frame.P_SIGNATURE)
    b.emit("mov.h abs,abs", layout.SIGNATURE_AT + 4, own + frame.P_SIGNATURE + 4)
    b.emit("movz.bw abs,reg", MODE, "r0")
    b.emit("cmp.w imm,reg", SELECT_MODE, "r0")
    b.branch("blt", "putback")
    b.branch("bgt", "race")
    b.emit("cmp.b imm,abs", SELECT_MODE, NEXT_MODE)                       # the select's last frame (the load next, sub-state 0 again)
    b.branch("bne", "out")
    b.emit("movz.bw abs,reg", SUBSTATE, "r1")
    b.emit("cmp.w imm,reg", RESULT, "r1")
    b.branch("bge", "phases")
    b.emit("cmp.w imm,reg", LOCKED, "r1")
    b.branch("blt", "start")
    b.emit("mov.b imm,abs", 1, own + frame.P_DONE)                        # locked, the result not in yet
    b.branch("br", "putback")
    b.label("start")                                                       # the select's start: no pick, no result yet
    b.emit("mov.b imm,abs", 0, own + frame.R_SETTLED)
    b.emit("mov.b imm,abs", 0, own + frame.R_OURS)
    b.emit("mov.b imm,abs", 0, own + frame.P_DONE)
    b.emit("cmp.w imm,reg", 1, "r1")                                       # A2: state 1 with the countdown at 0 or below goes to
    b.branch("bne", "picks")                                               # sub-state 2 on this pass (0xfe3dc6: dec.w, bge): P_DONE
    b.emit("cmp.w imm,abs", 0, TIMER)                                      # from this pass, with the game's own sub-state (this
    b.branch("bgt", "not_done")                                            # routine runs before the select's states in a pass)
    b.emit("mov.b imm,abs", 1, own + frame.P_DONE)
    b.branch("br", "picks")
    # A3 (the stage plan, section 7): on CAR SELECT's locked look the game's WAITING FOR CHALLENGERS (drawn on the pass whose state 1
    # finds the countdown below 0) leaves the instruction's top row showing between its two halves: the instruction's cells blanked
    # on the pass before it (the countdown at 1 here), so WFC's own pass, whose drawing ends close to a frame end on a leader, is
    # not made longer
    b.label("not_done")
    b.emit("cmp.w imm,abs", 1, TIMER)
    b.branch("bne", "picks")
    b.emit("cmp.b imm,abs", CARS_PHASE, DIR_PHASE)
    b.branch("bne", "picks")
    b.emit("cmp.b imm,abs", CS_LOCKED, CS_STATE)
    b.branch("bne", "picks")
    for row in (INSTRUCTION_CELL[0], INSTRUCTION_CELL[0] + 1):               # the 8 x 16 font: two rows a letter
        b.emit("mov.w imm,reg", tile_address(0, row, INSTRUCTION_CELL[1]), "r0")
        b.emit("mov.w imm,reg", len(INSTRUCTION), "r1")
        b.label(f"blank{row}")
        b.emit("mov.h imm,[reg]", BLANK_TILE, "r0")
        b.emit("add.w imm,reg", 2, "r0")
        b.emit("sub.w imm,reg", 1, "r1")
        b.branch("bne", f"blank{row}")
    b.label("picks")
    # A2: the direction and the weather sent (the flag; the weather byte once locked), the draws; A3: the car sent (CAR SELECT's
    # shown car once locked: hook A's `_f1_only` clears the car byte on every pass before the apply), its draw
    b.emit("mov.b abs,abs", DIRECTION_RAM, own + frame.P_DIRECTION)
    b.emit("mov.b imm,abs", 0, own + frame.P_WEATHER)
    b.emit("mov.b imm,abs", 0, own + frame.P_CAR)
    b.emit("cmp.b imm,abs", CARS_PHASE, DIR_PHASE)
    b.branch("bne", "not_car")
    b.emit("mov.b abs,abs", WEATHER_BYTE, own + frame.P_WEATHER)          # CAR SELECT follows the weather's lock
    b.emit("cmp.b imm,abs", CS_LOCKED, CS_STATE)
    b.branch("be", "car_locked")
    b.emit("mov.b abs,abs", layout.TICK, layout.DRAW_CAR)
    b.branch("br", "putback")
    b.label("car_locked")
    b.emit("mov.b abs,abs", CS_SHOWN, own + frame.P_CAR)
    b.branch("br", "putback")
    b.label("not_car")
    b.emit("mov.b abs,abs", layout.TICK, layout.DRAW_CAR)
    b.emit("cmp.b imm,abs", WEATHER_LOCKED, DIR_PHASE)
    b.branch("bne", "draw_dir")
    b.emit("mov.b abs,abs", WEATHER_BYTE, own + frame.P_WEATHER)          # the weather locked, CAR SELECT not open yet (its hold)
    b.branch("br", "putback")
    b.label("draw_dir")
    b.emit("cmp.b imm,abs", DIRECTION_LOCKED, DIR_PHASE)                   # unsigned: 0 or 1, the direction not locked
    b.branch("bh", "draw_wx")
    b.branch("be", "draw_wx")
    b.emit("mov.b abs,abs", layout.TICK, layout.DRAW_DIR)
    b.label("draw_wx")
    b.emit("mov.b abs,abs", layout.TICK, layout.DRAW_WX)                   # (DIR_PHASE is neither the weather's lock nor CAR SELECT's)
    # A2 (the lead's ruling B): the screens' first passes split on a linked cabinet (screens.SPLIT): COURSE DIRECTION's on an original
    # (the handler wxdir, DIR_SHOWN 0xff) to dopen; COURSE WEATHER's (wxsel's last hold pass: HOLDING, DIR_ARMED 1) to wopen
    sp = split or {k: 0x7FFFFF00 for k in ("wxdir", "wxsel", "dopen", "wopen")}
    b.emit("cmp.b imm,abs", 1, DIR_PHASE)
    b.branch("be", "split_dir")
    b.emit("cmp.b imm,abs", WX_HOLDING, DIR_PHASE)
    b.branch("bne", "putback")
    b.emit("mov.w abs,reg", SELECT_ENTITY, "r1")
    b.emit("cmp.w imm,disp[reg]", sp["wxsel"], HANDLER, "r1")
    b.branch("bne", "putback")
    b.emit("cmp.b imm,abs", 1, DIR_ARMED)
    b.branch("bne", "putback")
    b.emit("mov.w imm,disp[reg]", sp["wopen"], HANDLER, "r1")
    b.branch("br", "putback")
    b.label("split_dir")
    b.emit("mov.w abs,reg", SELECT_ENTITY, "r1")
    b.emit("cmp.w imm,disp[reg]", sp["wxdir"], HANDLER, "r1")
    b.branch("bne", "putback")
    b.emit("cmp.b imm,abs", 0xFF, DIR_SHOWN)
    b.branch("bne", "putback")
    b.emit("cmp.b imm,abs", WX_ORIGINALS, MENU_INDEX)                       # wxdir's own test (screens.opens checks it)
    b.branch("bge", "putback")
    b.emit("mov.w imm,disp[reg]", sp["dopen"], HANDLER, "r1")
    b.label("putback")                                                   # the attract, the coin screens, the select before the result
    b.emit("mov.b imm,abs", 1, layout.GATE)
    b.emit("mov.b imm,abs", 1, layout.LAPS_GATE)
    b.emit("mov.b imm,abs", 0, layout.ACTIVE)
    b.emit("mov.b imm,abs", 0, layout.PHASE)
    b.branch("br", "out")
    b.label("race")                                                        # the load, the race, its end modes
    b.emit("cmp.b imm,abs", 0, layout.ACTIVE)
    b.branch("be", "out")
    b.emit("cmp.b imm,abs", 0, RACE_MODE)
    b.branch("be", "out")
    b.emit("cmp.w imm,reg", RESULT_MODES[0], "r0")
    b.branch("blt", "out")
    b.emit("cmp.w imm,reg", RESULT_MODES[-1], "r0")
    b.branch("ble", "norecord")
    b.emit("cmp.w imm,reg", AFTER_RESULTS, "r0")
    b.branch("blt", "out")
    b.label("norecord")                                                    # GRANDPRIX records nothing: the record test's lap bit cleared
    b.emit("movz.bw abs,reg", LAP_FLAGS, "r1")
    b.emit("and.w imm,reg", 0xFFFFFFFD, "r1")
    b.emit("mov.b reg,abs", "r1", LAP_FLAGS)
    b.branch("br", "out")
    b.label("phases")                                                      # the result: the screen's next phase while it draws
    b.emit("cmp.b imm,abs", 0, layout.PHASE)
    b.branch("be", "out")
    b.emit("jsr abs", phase_at)
    b.label("out")
    b.emit("popm imm", 0b11)
    b.emit("mov.w imm,reg", own, "r20")
    b.emit("rsr")
    out["frame"] = b.bytes()
    # ---- pick: R28 = the own frame (the instruction before the site set it)
    b = Block(here())
    b.emit("mov.b abs,disp[reg]", directory.DATA_INDEX, frame.G_VOTE, "r28")       # the game's own write: the template, 0..2
    b.emit("mov.b abs,disp[reg]", directory.MENU_INDEX, frame.P_ENTRY, "r28")
    b.emit("rsr")
    out["pick"] = b.bytes()
    # ---- settle: the leader, the group locked
    b = Block(here())
    saved = 0b11001111111                                                  # R0-R6, R9, R10
    b.emit("pushm imm", saved)
    b.emit("mov.b imm,abs", 3, SUBSTATE)
    b.emit("mov.b imm,abs", 0, own + frame.R_OURS)
    b.emit("cmp.b imm,abs", 0, COURSE_SELECT)                              # the operator's fixed course: the arcade's game
    b.branch("bne", "publish")
    for k in range(0, directory.ENTRIES, 2):
        b.emit("mov.h imm,abs", 0, layout.COUNTS + k)
    b.emit("movz.bw abs,reg", own + frame.G_ROSTER_COUNT, "r9")
    b.emit("cmp.w imm,reg", 1, "r9")
    b.branch("blt", "publish")
    b.emit("cmp.w imm,reg", frame.MAX_NODES, "r9")
    b.branch("bgt", "publish")
    b.emit("mov.w imm,reg", own + frame.G_ROSTER, "r10")
    b.label("member")
    b.emit("movz.bw [reg],reg", "r10", "r1")
    b.emit("cmp.w imm,reg", 1, "r1")
    b.branch("blt", "publish")
    b.emit("cmp.w imm,reg", frame.MAX_NODES, "r1")
    b.branch("bgt", "publish")
    b.emit("mul.w imm,reg", frame.FRAME, "r1")
    b.emit("add.w imm,reg", own, "r1")
    _signed(b, "r1", "publish")
    b.emit("movz.bw disp[reg],reg", frame.P_ENTRY, "r1", "r2")
    b.emit("cmp.w imm,reg", menu, "r2")
    b.branch("bge", "publish")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("add.w imm,reg", 1, "r3")
    b.emit("mov.b reg,abs(reg)", "r3", layout.COUNTS, "r2")
    b.emit("add.w imm,reg", 1, "r10")
    b.emit("sub.w imm,reg", 1, "r9")
    b.branch("bne", "member")
    b.emit("mov.w imm,reg", 0, "r4")                                       # R4 = the highest count
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("max")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("ble", "max_next")
    b.emit("mov.w reg,reg", "r3", "r4")
    b.label("max_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.emit("cmp.w imm,reg", menu, "r2")
    b.branch("blt", "max")
    b.emit("mov.w imm,reg", 0, "r5")                                       # R5 = how many entries have it (the leaders)
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("lead")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("bne", "lead_next")
    b.emit("add.w imm,reg", 1, "r5")
    b.label("lead_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.emit("cmp.w imm,reg", menu, "r2")
    b.branch("blt", "lead")
    b.emit("movz.bw abs,reg", layout.TICK, "r6")                           # r = TICK; R6 = r mod the leaders' count
    b.emit("mov.b reg,abs", "r6", own + frame.R_DRAWS)
    b.label("mod")
    b.emit("cmp.w reg,reg", "r5", "r6")
    b.branch("blt", "pick")
    b.emit("sub.w reg,reg", "r5", "r6")
    b.branch("br", "mod")
    b.label("pick")                                                        # the R6-th leader, ascending
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("find")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("bne", "find_next")
    b.emit("cmp.w imm,reg", 0, "r6")
    b.branch("be", "found")
    b.emit("sub.w imm,reg", 1, "r6")
    b.label("find_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.branch("br", "find")
    b.label("found")
    b.emit("mov.b reg,abs", "r2", own + frame.R_ENTRY)
    # A2: the direction and the weather, each its own vote of two picks (a pick above 1: not ours). n members, `ones` of them
    # picked 1: 2 x ones > n gives 1, below n gives 0; a tie, r mod 2 (vote.settle with the leaders (0, 1)), r the own draw cell
    for k, (sent, settled, drawn) in enumerate(((frame.P_DIRECTION, frame.R_DIRECTION, layout.DRAW_DIR),
                                               (frame.P_WEATHER, frame.R_WEATHER, layout.DRAW_WX)), start=1):
        b.emit("mov.b abs,abs", drawn, own + frame.R_DRAWS + k)
        b.emit("movz.bw abs,reg", own + frame.G_ROSTER_COUNT, "r9")       # 1..MAX_NODES: the entry's loop checked it
        b.emit("mov.w imm,reg", own + frame.G_ROSTER, "r10")
        b.emit("mov.w imm,reg", 0, "r4")
        b.label(f"two{k}")
        b.emit("movz.bw [reg],reg", "r10", "r1")                          # a member's node: the entry's loop checked it
        b.emit("mul.w imm,reg", frame.FRAME, "r1")
        b.emit("add.w imm,reg", own, "r1")
        b.emit("movz.bw disp[reg],reg", sent, "r1", "r2")
        b.emit("cmp.w imm,reg", 1, "r2")
        b.branch("bgt", "publish")
        b.emit("add.w reg,reg", "r2", "r4")
        b.emit("add.w imm,reg", 1, "r10")
        b.emit("sub.w imm,reg", 1, "r9")
        b.branch("bne", f"two{k}")
        b.emit("shl.w imm,reg", 1, "r4")
        b.emit("movz.bw abs,reg", own + frame.G_ROSTER_COUNT, "r5")
        b.emit("cmp.w reg,reg", "r5", "r4")
        b.branch("bgt", f"one{k}")
        b.branch("blt", f"zero{k}")
        b.emit("movz.bw abs,reg", drawn, "r3")
        b.emit("and.w imm,reg", 1, "r3")
        b.branch("br", f"set{k}")
        b.label(f"one{k}")
        b.emit("mov.w imm,reg", 1, "r3")
        b.branch("br", f"set{k}")
        b.label(f"zero{k}")
        b.emit("mov.w imm,reg", 0, "r3")
        b.label(f"set{k}")
        b.emit("mov.b reg,abs", "r3", own + settled)
    # A3: the car, the entry's vote over CARS picks (COUNTS reused: the entry's result is written): a pick of CARS or more makes the
    # group not ours; the most picked wins, a tie drawn with r = DRAW_CAR (the leader's TICK at its CAR SELECT lock) among the tied
    # cars only, ascending (vote.settle), R_DRAWS[3] = r
    b.emit("mov.b abs,abs", layout.DRAW_CAR, own + frame.R_DRAWS + 3)
    for k in range(0, CARS + 1, 2):
        b.emit("mov.h imm,abs", 0, layout.COUNTS + k)
    b.emit("movz.bw abs,reg", own + frame.G_ROSTER_COUNT, "r9")           # 1..MAX_NODES: the entry's loop checked it
    b.emit("mov.w imm,reg", own + frame.G_ROSTER, "r10")
    b.label("car_member")
    b.emit("movz.bw [reg],reg", "r10", "r1")                              # a member's node: the entry's loop checked it
    b.emit("mul.w imm,reg", frame.FRAME, "r1")
    b.emit("add.w imm,reg", own, "r1")
    b.emit("movz.bw disp[reg],reg", frame.P_CAR, "r1", "r2")
    b.emit("cmp.w imm,reg", CARS, "r2")
    b.branch("bge", "publish")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("add.w imm,reg", 1, "r3")
    b.emit("mov.b reg,abs(reg)", "r3", layout.COUNTS, "r2")
    b.emit("add.w imm,reg", 1, "r10")
    b.emit("sub.w imm,reg", 1, "r9")
    b.branch("bne", "car_member")
    b.emit("mov.w imm,reg", 0, "r4")                                       # R4 = the highest count
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("car_max")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("ble", "car_max_next")
    b.emit("mov.w reg,reg", "r3", "r4")
    b.label("car_max_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.emit("cmp.w imm,reg", CARS, "r2")
    b.branch("blt", "car_max")
    b.emit("mov.w imm,reg", 0, "r5")                                       # R5 = how many cars have it (the leaders)
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("car_lead")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("bne", "car_lead_next")
    b.emit("add.w imm,reg", 1, "r5")
    b.label("car_lead_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.emit("cmp.w imm,reg", CARS, "r2")
    b.branch("blt", "car_lead")
    b.emit("movz.bw abs,reg", layout.DRAW_CAR, "r6")                       # r; R6 = r mod the leaders' count
    b.label("car_mod")
    b.emit("cmp.w reg,reg", "r5", "r6")
    b.branch("blt", "car_pick")
    b.emit("sub.w reg,reg", "r5", "r6")
    b.branch("br", "car_mod")
    b.label("car_pick")                                                    # the R6-th leader, ascending
    b.emit("mov.w imm,reg", 0, "r2")
    b.label("car_find")
    b.emit("movz.bw abs(reg),reg", layout.COUNTS, "r2", "r3")
    b.emit("cmp.w reg,reg", "r4", "r3")
    b.branch("bne", "car_find_next")
    b.emit("cmp.w imm,reg", 0, "r6")
    b.branch("be", "car_found")
    b.emit("sub.w imm,reg", 1, "r6")
    b.label("car_find_next")
    b.emit("add.w imm,reg", 1, "r2")
    b.branch("br", "car_find")
    b.label("car_found")
    b.emit("mov.b reg,abs", "r2", own + frame.R_CAR)
    b.emit("mov.b imm,abs", 1, own + frame.R_OURS)
    b.label("publish")
    b.emit("mov.b imm,abs", 1, own + frame.R_SETTLED)
    b.emit("popm imm", saved)
    b.emit("rsr")
    out["settle"] = b.bytes()
    # ---- apply: every cabinet, the first frame of sub-state 5, from the leader's frame only
    b = Block(here())
    saved = 0b1111                                                         # R0-R3
    b.emit("pushm imm", saved)
    b.emit("mov.b imm,abs", RESULT, SUBSTATE)
    b.emit("cmp.b imm,abs", 0, DIR_PHASE)                                  # A2: the screens were open: the course's look put back
    b.branch("be", "shut")                                                 # first (result.py's restore phases), without the line
    b.emit("mov.b imm,abs", result.RESTORE_FIRST, layout.PHASE)
    b.emit("mov.b imm,abs", 1, layout.NO_LINE)
    b.label("shut")
    _slot_of_leader(b, "r1", "arcade")
    b.emit("cmp.b imm,disp[reg]", 0, frame.R_SETTLED, "r1")
    b.branch("be", "arcade")
    b.emit("cmp.b imm,disp[reg]", 0, frame.R_OURS, "r1")
    b.branch("be", "arcade")
    _signed(b, "r1", "arcade")
    b.emit("movz.bw disp[reg],reg", frame.R_ENTRY, "r1", "r2")
    b.emit("cmp.w imm,reg", menu, "r2")
    b.branch("bge", "arcade")
    b.emit("mov.b reg,abs", "r2", layout.APPLIED)
    b.emit("mov.b imm,abs", 1, layout.ACTIVE)
    _record(b, "r2", "r3", lay)
    b.emit("mov.b disp[reg],abs", SELECT_TEMPLATE, "r3", directory.DATA_INDEX)
    b.emit("mov.b disp[reg],abs", SELECT_ID, "r3", ranking.RANKING_INDEX)
    b.emit("mov.b imm,abs", 0, layout.GATE)
    b.emit("mov.b disp[reg],abs", frame.R_DIRECTION, "r1", DIRECTION_RAM)  # A2: the settled direction and weather; DIR_PHASE 0 (the
    b.emit("mov.b disp[reg],abs", frame.R_WEATHER, "r1", WEATHER_BYTE)     # course's look for `start`); A3: the settled car, before
    b.emit("mov.b imm,abs", 0, DIR_PHASE)                                  # hook A's lock pass (the race's load, after the result)
    b.emit("mov.b disp[reg],abs", frame.R_CAR, "r1", cars_layout.CAR_BYTE)
    b.emit("cmp.b imm,abs", 0, RACE_MODE)
    b.branch("be", "normal")
    b.emit("mov.b imm,abs", 1, layout.LAPS_GATE)
    b.emit("mov.b imm,abs", laps["grandprix"], race.LAP_COUNT)
    b.branch("br", "done")
    b.label("normal")
    b.emit("mov.b imm,abs", 0, layout.LAPS_GATE)
    b.emit("mov.w reg,reg", "r2", "r3")
    b.emit("shl.w imm,reg", 6, "r3")
    b.emit("add.w imm,reg", lay["load"], "r3")
    b.emit("movz.bw disp[reg],reg", directory.LOAD_FIELDS["laps"], "r3", "r0")
    b.emit("cmp.w imm,reg", 0, "r0")
    b.branch("bne", "own_laps")                                            # a converted entry: its own count (the loader writes it
    b.emit("mov.w imm,reg", laps["alone"], "r0")                           # again); an original: the NO LINK set-up's
    b.label("own_laps")
    b.emit("mov.b reg,abs", "r0", race.LAP_COUNT)
    b.label("done")
    b.emit("popm imm", saved)
    b.emit("rsr")
    b.label("arcade")                                                      # the arcade's own linked game
    b.emit("mov.b imm,abs", 0, layout.ACTIVE)
    b.emit("mov.b imm,abs", 1, layout.GATE)
    b.emit("mov.b imm,abs", 1, layout.LAPS_GATE)
    b.emit("mov.w imm,abs", 0, DIRECTION_RAM)                              # the flag, DIR_PHASE, the weather byte, DIR_SHOWN (checked
                                                                           # at the routines' start: WEATHER_BYTE lies inside this word)
    b.emit("mov.b imm,abs", 0, cars_layout.CAR_BYTE)
    b.emit("cmp.b imm,abs", 0, RACE_MODE)
    b.branch("be", "arcade_laps")
    b.emit("mov.b imm,abs", laps["grandprix"], race.LAP_COUNT)
    b.branch("br", "done")
    b.label("arcade_laps")
    b.emit("mov.b imm,abs", laps["linked"], race.LAP_COUNT)
    b.branch("br", "done")
    out["apply"] = b.bytes()
    # ---- menu: state 5's end; R0 = the data index (0xfe3f5f loaded it), as the game's write needs
    b = Block(here())
    saved = 0b1010                                                         # R1, R3
    b.emit("pushm imm", saved)
    b.emit("cmp.b imm,abs", 0, layout.ACTIVE)
    b.branch("be", "game")
    b.emit("movz.bw abs,reg", layout.APPLIED, "r1")
    b.emit("mov.h reg,abs", "r1", directory.MENU_INDEX)
    _record(b, "r1", "r3", lay)
    b.emit("mov.b disp[reg],abs", SELECT_TEMPLATE, "r3", directory.DATA_INDEX)
    b.emit("mov.w abs,reg", SELECT_ENTITY, "r1")
    b.emit("mov.b disp[reg],disp[reg]", SELECT_TEMPLATE, "r3", SELECT_COURSE, "r1")
    b.branch("br", "draw")
    b.label("game")
    b.emit("mov.h abs(reg),abs", layout.FALLBACK_TABLE, "r0", directory.MENU_INDEX)      # the game's own write
    b.label("draw")
    b.emit("mov.b imm,abs", 0, layout.NO_LINE)
    b.emit("mov.b imm,abs", 1, layout.PHASE)
    b.emit("popm imm", saved)
    b.emit("rsr")
    out["menu"] = b.bytes()
    # ---- boot: the boot's call of the network check (linked only): the gates up before any course load, then the network check
    # itself (a tail jump: its `rsr` returns to the boot)
    b = Block(here())
    b.emit("mov.b imm,abs", 1, layout.GATE)
    b.emit("mov.b imm,abs", 1, layout.LAPS_GATE)
    b.emit("jmp abs", layout.NETWORK_CHECK)
    out["boot"] = b.bytes()
    # ---- hold: the leader's decrement of the shared countdown (states 1 and 2, in place of `dec.h 5011AC[PC]`): not below 1 while
    # the game's tally (idempotent: each member counted once) says a roster member is not locked yet
    b = Block(here())
    saved = 0b1_1000_0000_0000_0001_1110_0000_0011                       # R0, R1, R9-R12, R27, R28: the tally's
    b.emit("pushm imm", saved)
    b.emit("cmp.h imm,abs", 1, screens.SHARED_COUNTDOWN)
    b.branch("bgt", "dec")
    b.emit("jsr abs", screens.TALLY)
    b.emit("cmp.w imm,reg", 0, "r0")
    b.branch("bne", "kept")
    b.label("dec")
    b.emit("mov.h abs,reg", screens.SHARED_COUNTDOWN, "r0")
    b.emit("sub.w imm,reg", 1, "r0")
    b.emit("mov.h reg,abs", "r0", screens.SHARED_COUNTDOWN)
    b.label("kept")
    b.emit("popm imm", saved)
    b.emit("rsr")
    out["hold"] = b.bytes()
    assert tuple(out) == ROUTINES
    return out

