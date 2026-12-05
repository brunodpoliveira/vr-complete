"""Linked play, stage A2: COURSE DIRECTION and COURSE WEATHER open on linked cabinets (the stage plan docs/superpowers/plans/
2026-12-02-linked-stage-A2-direction-weather.md sections 1-4, 9, 11). The sites (layout's, kinds "shut", "storm", "join", "hold"):

- "shut": olock's LINK ID test (origpic, the course lock) reads SCREENS_SHUT, a cell nothing writes: the screens open on a linked
  cabinet as on one cabinet, at the same instruction count (on NO LINK both cells read 0);
- "storm": the storm stub's LINK ID test reads GATE: the storm runs in a linked RAIN race of ours (GATE 0 from its apply), in no other
  linked race, and on NO LINK as before (GATE never written there);
- "join": state 0's joiner takes one cabinet's COURSE SELECT time (the immediate of the NO LINK path's write at NO_LINK_TIMER, read from
  the set) instead of the leader's countdown left, the same `movz.hw src, 50113C`;
- "hold": the leader's two decrements of the shared countdown call settle.py's `hold` (it stays at 1 while a member is on a screen).

A2 kept CAR SELECT shut (settle.py's `frame` handed the weather lock's carsel to the game's course lock handler). Stage A3 (the stage
plan docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md section 1): CAR SELECT opens on linked cabinets too, the last of SCREENS; `chain` checks that the weather
lock installs carsel (layout's "car chain" site names the same instruction). CHECKS: the game's instructions the layer relies on without changing them, each refused when it
is not what was measured."""
from __future__ import annotations

import struct
from dataclasses import dataclass

from vrtools.arcade.dirscreen import HANDLER, TIMER
from vrtools.arcade.link import layout
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import asm

SCREENS = ("course", "direction", "weather", "car")
KINDS = ("shut", "storm", "join", "hold")
NO_LINK_TIMER = 0xFE3D44                # state 0's NO LINK path: mov.w #n, 50113C (n: one cabinet's COURSE SELECT time)
SHARED_COUNTDOWN = 0x5011AC             # the leader's countdown (its frame's +0x112)
TALLY = 0xFE3FC0                        # state 1 and 2's tally: R0 nonzero while a roster member's sub-state is below 2
TALLY_CALL = 0xFE3DBD                   # state 1's leader: bsr FE3FC0
COURSE_DRAW = 0xFC2B8B                  # FC2B7E (state 0's course select draw): bsr FC358E (the checker); bsr FC3622 (the window)
CHECKER_AT, WINDOW = 0xFC358E, 0xFC3622
COURSE_TAIL = 0xFC2B91                  # FC2B7E after those two calls: the labels, the panel, the bar, the arrows, to its rsr
COURSE_TAIL_TEST = 0x40DC9B             # its first instruction: cmp.b #0, 40DC9B
WFC = 0xFC2DE9                          # WAITING FOR CHALLENGERS (the countdown's cells blanked, the message's maps on layer 0)
WFC_CALL = 0xFE3DD9                     # state 1's linked branch: jsr FC2DE9
LEADER = 0x40D808                       # the leader's frame pointer (the tally's first read)
LEVER_DRAW = 0xFC31D7                   # the select entity's first pass: test1 #4, 40DF80[PC]; bne FC330B; br FC320F (the transmission's
LEVER_INPUT = 0x40DF80                  # two labels under the slots, rows 27-28, by the lever's bit 4)
LABELS = (0xFC320F, 0xFC330B)           # the two labels' draws: the lever's bit 0, 1
LATCH = 0xFC31F2                        # the choosing handler's every pass (FC31E4): mov.b R0, 501936[PC], the lever's bit
TRANSMISSION = 0x501936                 # ... which stops at the course lock (the handler changes): the labels shown since
COUNTDOWN_TEST = 0xFE3DC6               # state 1: dec.w 50113C[PC]; bge FE3DE7 (sub-state 2 on the pass TIMER goes below 0: settle.py's
COUNTDOWN_KEPT = 0xFE3DE7               # `frame` sets P_DONE on the pass it finds TIMER at 0 or below in state 1)


@dataclass(frozen=True)
class Check:
    """An instruction the layer relies on without changing it: `bytes` at `address`, except the byte range `free` (an operand read)."""
    name: str
    address: int
    bytes: bytes
    free: tuple[int, int] = (0, 0)


def _bsr(own: int, target: int) -> bytes:
    return b"\x48" + struct.pack("<h", target - own)


def _pcrel(own: int, target: int) -> bytes:
    return struct.pack("<i", target - own)


CHECKS = (
    Check("the NO LINK path's course time", NO_LINK_TIMER, asm("mov.w imm,abs", 0x7FFF, TIMER), (3, 7)),   # (a 4-byte immediate)
    Check("the course select draw's two calls", COURSE_DRAW, _bsr(COURSE_DRAW, CHECKER_AT) + _bsr(COURSE_DRAW + 3, WINDOW)),
    Check("the course select draw's tail", COURSE_TAIL, asm("cmp.b imm,abs", 0, COURSE_TAIL_TEST)),
    Check("state 1's call of WAITING FOR CHALLENGERS", WFC_CALL, asm("jsr abs", WFC)),
    Check("the tally's first instruction", TALLY, asm("mov.w abs,reg", LEADER, "r28")),
    Check("state 1's call of the tally", TALLY_CALL, _bsr(TALLY_CALL, TALLY)),
    Check("the transmission labels' draw", LEVER_DRAW, b"\x87\x80\xe4\xf2" + _pcrel(LEVER_DRAW, LEVER_INPUT)          # test1 #4, abs
          + b"\x75" + struct.pack("<h", LABELS[1] - (LEVER_DRAW + 8)) + b"\x6a" + struct.pack("<b", LABELS[0] - (LEVER_DRAW + 11))),
    Check("the transmission's latch", LATCH, b"\x09\x00\xf2" + _pcrel(LATCH, TRANSMISSION)),                     # mov.b R0, abs[PC]
    Check("state 1's countdown test", COUNTDOWN_TEST, b"\xd4\xf2" + _pcrel(COUNTDOWN_TEST, TIMER)                    # dec.w abs[PC]
          + b"\x6d" + struct.pack("<b", COUNTDOWN_KEPT - (COUNTDOWN_TEST + 6))),                                    # bge
)


def _at(rs: RomSet, address: int, n: int) -> bytes:
    region, base = (rs.boot, V60_BOOT) if address >= V60_BOOT else (rs.program, V60_PROGRAM)
    return region[address - base:address - base + n]


def check(rs: RomSet) -> None:
    """LinkError naming the first of CHECKS that `rs` does not hold."""
    from vrtools.arcade.link import LinkError
    for c in CHECKS:
        have = bytearray(_at(rs, c.address, len(c.bytes)))
        want = bytearray(c.bytes)
        lo, hi = c.free
        have[lo:hi] = want[lo:hi] = bytes(hi - lo)
        if have != want:
            raise LinkError(f"the link layer's check '{c.name}' at {c.address:#x}: not the instruction measured there")


def course_time(rs: RomSet) -> int:
    """One cabinet's COURSE SELECT time: the immediate of the NO LINK path's `mov.w #n, 50113C` (LinkError when it is not that
    instruction, or n is not a positive halfword)."""
    from vrtools.arcade.link import LinkError
    check(rs)
    n = struct.unpack("<I", _at(rs, NO_LINK_TIMER, 12)[3:7])[0]
    if not 0 < n < 0x8000:
        raise LinkError(f"the link layer's check 'the NO LINK path's course time': {n:#x} is not a positive halfword")
    return n


def carsel() -> int:
    """CAR SELECT's selector: the cars' block "cars screen"'s start."""
    from vrtools.arcade.cars import layout as cars_layout
    return next(b for b in cars_layout.tables() if b.name == "cars screen").start


def chain(rs: RomSet) -> int:
    """The address of the weather lock's handler write, `mov.w #carsel, A[R25]`, the one such instruction inside wxsel (LinkError
    naming "the weather lock's handler" otherwise): the instruction the redirect in settle.py's `frame` relies on."""
    from vrtools.arcade.cars.screen import weather_code
    from vrtools.arcade.link import LinkError
    w = weather_code()
    lo, hi = w["wxsel"], w["wxdraw"]
    want = asm("mov.w imm,disp[reg]", carsel(), HANDLER, "r25")
    code = _at(rs, lo, hi - lo)
    found = [i for i in range(len(code)) if code.startswith(want, i)]
    if len(found) != 1:
        raise LinkError(f"the weather lock's handler: wxsel ({lo:#x}..{hi:#x}) holds {len(found)} `mov.w #{carsel():X}, A[R25]`, "
                        "not one")
    return lo + found[0]


def hold_address(rs: RomSet) -> int:
    """settle.py's `hold` in the link program block as install_link lays it out for `rs`."""
    from vrtools.arcade.link import code_layout
    return code_layout(rs)[2]["hold"]


def install(rs: RomSet, lay: dict[str, int]) -> RomSet:
    """The stage's sites on `rs` (their `old` bytes already checked by install_link), after CHECKS and the chain: "shut" and "storm"
    the same `cmp.b #0, abs` with SCREENS_SHUT and GATE; "join" the same `movz.hw` with one cabinet's course time; "hold" a `jsr` to
    `lay["hold"]` (lay: the routines' addresses)."""
    import dataclasses
    from vrtools.arcade.codepatch import patch_span
    from vrtools.arcade.link import LinkError
    check(rs)
    chain(rs)
    new = {"shut": asm("cmp.b imm,abs", 0, layout.SCREENS_SHUT), "storm": asm("cmp.b imm,abs", 0, layout.GATE),
           "join": asm("movz.hw imm,abs", course_time(rs), TIMER), "hold": asm("jsr abs", lay["hold"])}
    out = dataclasses.replace(rs)
    for s in layout.sites():
        if s.kind not in KINDS:
            continue
        if len(new[s.kind]) != s.length:
            raise LinkError(f"the link block 'site: {s.name}': {len(new[s.kind])} bytes for its {s.length}")
        patch_span(out, s.address, new[s.kind], s.length)
    return out


# ---- the screens' first passes split on a linked cabinet (the lead's ruling B) ----------------------------------------------------
# COURSE DIRECTION on an original (the handler olock installs, `wxdir`, calls origpic's `osel`) and COURSE WEATHER (`wxsel`) draw
# their first phase in the pass that opens them: the
# frame-end wait (origpic.FIRST_WAIT passes of a two-instruction loop), layer 0 cleared, layer 2's checker, the title, the labels and
# the phase's rows. One cabinet holds that pass under the select's deadline; a linked cabinet, with the game's own link work in every
# pass, does not. On a linked cabinet only, settle.py's `frame` hands that pass to `dopen` / `wopen` (the screen's own instructions up
# to its wait's end, copied from the set, then the clears), and the next pass to `ddraw` / `wdraw` (the screen's own wait for the
# frame's end, copied from the set, then its drawing routine entered after its clears: the title, the labels, the rows,
# DIR_SHOWN - 1), which give the handler back. The wait keeps every frame end out of the drawing, as the screen's own first pass
# does (fix round 1: without it a frame end fell inside the drawing and showed the new screen half drawn). Neither makes the hold
# pass's cursor call (jsr dircursor, the 3D cursor frame at the direction's pick): in `wopen` it would draw the cursor over the
# checker, and in `wdraw`, after the open has re-aimed the cursor, it draws it half way to the weather's side (measured on REVERSE,
# out/p100link/A2/fix1/montage_e0_rev_wx.png). One cabinet shows that stale cursor on its first look only when its blink is on
# (two video frames); a linked cabinet shows the first look as one cabinet does with the blink off, and the frames between the
# checker alone. Nothing on a one-cabinet path changes.
# SPLIT: the four routines, laid out after result.py's in the link program block.
SPLIT = ("dopen", "ddraw", "wopen", "wdraw")


@dataclass(frozen=True)
class Opens:
    """What the split copies from the set and where it re-enters it (`opens`)."""
    wxdir: int                # the handler olock installs (the weather's): osel on an original (menu entry below ORIGINALS), else dirsel
    originals: bytes          # wxdir's first instruction: cmp.b #ORIGINALS, MENU_INDEX (frame tells an original by it)
    wxsel: int                # the weather's handler from the direction lock to the weather lock
    d_wait: bytes             # osel's first logic frame: its frame-end wait (the loop), up to its `jmp dirsel`
    d_resume: int             # dirdraw after its first phase's clears: the title, the labels, the rows, DIR_SHOWN - 1, popm, rsr
    w_hold: bytes             # wxsel from its hold pass's test (HOLDING) to the label "weather": the hold, the open, the wait
    w_resume: int             # wxdraw after its first phase's clears
    cursor: bytes             # w_hold's cursor call (jsr dircursor: the game's cursor frame), after its hold test (not copied)
    w_rest: bytes             # w_hold after that call: the hold's countdown, the open, the frame-end wait
    w_wait: bytes             # w_hold's (and w_rest's) last instructions: the frame-end wait (the loop)
    clear: bytes              # the first phase's clears, in both routines: mov.w #layer 0, R0; jsr CLEAR_LAYER; jsr CHECKER
    push: bytes               # both routines' first instruction (pushm DRAW_SAVED) ...
    pop: bytes                # ... and their popm
    d_wait_at: int            # where d_wait is in osel
    w_hold_at: int            # where w_hold is in wxsel


def _short(op: str) -> int:
    """The opcode byte of the short form of branch `op`, as v60asm assembles it."""
    from vrtools.arcade.v60asm import Block
    b = Block(0)
    b.branch(op, "x")
    b.label("x")
    return b.bytes()[0]


def _once(rs: RomSet, lo: int, hi: int, want: bytes, what: str) -> int:
    from vrtools.arcade.link import LinkError
    code = _at(rs, lo, hi - lo)
    found = [i for i in range(len(code)) if code.startswith(want, i)]
    if len(found) != 1:
        raise LinkError(f"the split of the screens' first passes: {what} found {len(found)} times in {lo:#x}..{hi:#x}, not once")
    return lo + found[0]


def opens(rs: RomSet) -> Opens:
    """The split's copies and re-entries, read from `rs`; LinkError naming what is not the instruction measured there."""
    from vrtools.arcade.cars.screen import weather_code
    from vrtools.arcade.directory import directory_layout
    from vrtools.arcade.dirscreen import CHECKER, CLEAR_LAYER, DIR_PHASE, DIR_SHOWN, DRAW_SAVED, tile_address
    from vrtools.arcade.link import LinkError
    from vrtools.arcade.origpic import FIRST_WAIT, origpic_layout
    from vrtools.arcade.select import MENU_INDEX
    from vrtools.arcade.weather import screen as ws
    d, w = directory_layout(), weather_code()
    o = origpic_layout(layout.OLOCK_TEST, d)
    wxdir = w["wxdir"]
    lock = _at(rs, o["olock"], o["orows"] - o["olock"])
    if lock.count(asm("mov.w imm,disp[reg]", wxdir, HANDLER, "r25")) != 2:
        raise LinkError(f"the split of the screens' first passes: olock ({o['olock']:#x}) does not install wxdir on both its paths")
    originals = asm("cmp.b imm,abs", ws.ORIGINALS, MENU_INDEX)
    head = _at(rs, wxdir, len(originals) + 2)
    if head[:-2] != originals or head[-2] != _short("bge") or _at(rs, wxdir + len(head), 6) != asm("jsr abs", o["osel"]):
        raise LinkError(f"the split of the screens' first passes: wxdir ({wxdir:#x}) is not cmp ORIGINALS; bge; jsr osel")
    wait = asm("mov.w imm,reg", FIRST_WAIT, "r10") + asm("sub.w imm,reg", 1, "r10")
    at = _once(rs, o["osel"], o["end"], wait, "osel's frame-end wait")
    jmp = asm("jmp abs", d["dirsel"])
    tail = _at(rs, at + len(wait), 2 + len(jmp))
    if tail[0] != _short("bne") or tail[2:] != jmp:                         # bne (short) back to the loop's sub, then jmp dirsel
        raise LinkError(f"the split of the screens' first passes: osel's wait at {at:#x} is not the loop and `jmp dirsel` measured")
    d_wait = _at(rs, at, len(wait) + 2)
    clear = asm("mov.w imm,reg", tile_address(0, 0, 0), "r0") + asm("jsr abs", CLEAR_LAYER) + asm("jsr abs", CHECKER)
    push, pop = asm("pushm imm", DRAW_SAVED), asm("popm imm", DRAW_SAVED)
    for name, lo, hi in (("dirdraw", d["dirdraw"], d["dirshow"]), ("wxdraw", w["wxdraw"], w["wxshow"])):
        if _at(rs, lo, len(push)) != push:
            raise LinkError(f"the split of the screens' first passes: {name} ({lo:#x}) does not begin with pushm DRAW_SAVED")
        _once(rs, lo, hi, pop, f"{name}'s popm DRAW_SAVED")
    d_resume = _once(rs, d["dirdraw"], d["dirshow"], clear, "dirdraw's clears") + len(clear)
    w_resume = _once(rs, w["wxdraw"], w["wxshow"], clear, "wxdraw's clears") + len(clear)
    s = _once(rs, w["wxsel"], w["wxdraw"], asm("cmp.b imm,abs", ws.HOLDING, DIR_PHASE), "wxsel's hold test")   # (the label "hold")
    e = _once(rs, w["wxsel"], w["wxdraw"], asm("cmp.b imm,abs", ws.DRAWN, DIR_SHOWN), "wxsel's drawing test (the label weather)")
    w_hold = _at(rs, s, e - s)
    from vrtools.arcade.weather import layout as wl
    own = ws.routines(wl.block("screen code").start, {**d, **w}, ws.Inputs.placeholder())["wxsel"]   # the weather's own assembly
    hold_test, draw_test = asm("cmp.b imm,abs", ws.HOLDING, DIR_PHASE), asm("cmp.b imm,abs", ws.DRAWN, DIR_SHOWN)
    if not (s < e and own.find(hold_test) >= 0 and w_hold == own[own.find(hold_test):own.find(draw_test)]):
        raise LinkError(f"the split of the screens' first passes: wxsel {s:#x}..{e:#x} is not the hold, the open and the wait the "
                        "weather screen assembles")
    cursor = asm("jsr abs", d["dircursor"])
    head = hold_test + bytes([_short("bne")])
    if not (w_hold.startswith(head) and w_hold[len(head) + 1:].startswith(cursor)):
        raise LinkError(f"the split of the screens' first passes: wxsel's hold at {s:#x} does not call dircursor after its test")
    w_rest = w_hold[len(head) + 1 + len(cursor):]
    w_wait = w_rest[-(len(wait) + 2):]
    back = -len(asm("sub.w imm,reg", 1, "r10")) & 0xFF                 # bne (short) back to the loop's sub
    if not (w_wait[:len(wait)] == wait and w_wait[-2:] == bytes([_short("bne"), back]) and d_wait[-2:] == w_wait[-2:]):
        raise LinkError(f"the split of the screens' first passes: wxsel's hold at {s:#x} does not end in the frame-end wait measured")
    return Opens(wxdir, originals, w["wxsel"], d_wait, d_resume, w_hold, w_resume, cursor, w_rest, w_wait, clear, push, pop, at, s)


def split_routines(at: int, o: Opens) -> dict[str, bytes]:
    """SPLIT laid out from `at`: `dopen` (osel's wait, then the clears; the handler := ddraw), `ddraw` (the handler := wxdir; osel's
    wait; dirdraw entered after its clears), `wopen` (wxsel's hold pass after its cursor call, its open to the wait's end, then the
    clears; the handler := wdraw; `frame` enters it only on the hold's last pass, DIR_ARMED 1, so the hold test is known and the
    countdown opens), `wdraw` (the handler := wxsel; wxsel's wait; wxdraw entered after its clears)."""
    def build(addr: dict[str, int]) -> dict[str, bytes]:
        def handler(target: int) -> bytes:
            return asm("mov.w imm,disp[reg]", target, HANDLER, "r25")
        return {"dopen": o.d_wait + o.push + o.clear + o.pop + handler(addr["ddraw"]) + asm("rsr"),
                "ddraw": handler(o.wxdir) + o.d_wait + o.push + asm("jmp abs", o.d_resume),
                "wopen": o.w_rest + o.push + o.clear + o.pop + handler(addr["wdraw"]) + asm("rsr"),
                "wdraw": handler(o.wxsel) + o.w_wait + o.push + asm("jmp abs", o.w_resume)}
    first = build({k: 0x7FFFFF00 for k in SPLIT})
    addr, pos = {}, at
    for k in SPLIT:
        addr[k] = pos
        pos += len(first[k])
    out = build(addr)
    assert [len(c) for c in out.values()] == [len(c) for c in first.values()] and tuple(out) == SPLIT
    return out
