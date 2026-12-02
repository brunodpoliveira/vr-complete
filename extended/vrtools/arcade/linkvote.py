"""vr-complete (docs/ROADMAP.md, M10): the course vote of a linked race, for the menu entries of a set.

The arcade game. On the course select of a linked race each cabinet sends the data index of its choice (0 Bay Bridge,
1 Acropolis, 2 Big Forest) in byte 0x10A of its link packet (0xfc273b). The master counts the bytes of the cabinets that
locked their choice, one counter for each data index at 0x5019c2 (0xfe3fc0), and the data index with the most votes
is the course (0xfe3ebb, state 3 of mode 0x10). The other cabinets take the master's data index from byte 0x10D of its
packet. Each cabinet then sets its menu entry from a table of three (0xfe3f66), and a cabinet that joins a race does not
set it at all. So a linked race on a set of this project always loads one of the three arcade courses, and two cabinets
with different menu entries can load different courses for one data index (`directory._entry`).

Here byte 0x10A is the menu entry of the choice, and after the vote the master's byte is the entry that won:
- `send` (SEND_SITE): a cabinet sends its menu entry while the select is in a state below 3 (the vote is open).
- `init` (INIT_SITE): the counters of the entries, VOTES, one word each: the votes in bits 8 and up, and below them a
  number that decides a tie. As in the arcade game, the lowest entry wins a tie (Big Forest, then Bay Bridge).
- `count` (COUNT_SITE): a vote for the entry of the byte. A byte that is no entry of the wheel is no vote.
- `decide` (DECIDE_SITE, the master): the entry with the most votes is the menu entry, its host course is the data
  index, and the master sends the entry in its byte 0x10A from then on.
- `menu` (MENU_SITE, each cabinet, after the vote) and `join` (JOIN_SITES, a cabinet that joins a race): the menu entry is
  the master's byte when the host course of that entry is the data index that the cabinet has. If not, it is the entry
  of the arcade's table, as before.

The counters are in the runtime's own battery RAM (ranking.EXTRA_RAM: the board has nothing there), so a set with this
vote is for the program of this project, as each set with more than 10 entries. The routines are in a block of the
program ROM's second megabyte. Only a pack that asks for it gets the vote (`pack.Pack.link_vote`): the released packs
stay byte for byte as they are.
"""
from __future__ import annotations

import dataclasses

from vrtools.arcade import shape
from vrtools.arcade.codepatch import patch_span
from vrtools.arcade.directory import LOAD_FIELDS, directory_layout
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM, RomSet
from vrtools.arcade.v60asm import Block

BLOCK = 0x328000                    # the routines: after the cars' code block (cars.CAR_CODE + cars.CAR_CODE_BYTES)
BLOCK_BYTES = 0x400
VOTES = 0x411F40                    # one word for each entry (15 at most: to 0x411f7c), below the cars' cells (cardir.py)
MENU_INDEX = 0x501940               # the menu entry (select.MENU_INDEX)
DATA_INDEX = 0x501934               # the data index: the host course of the entry
STATE = 0x501180                    # the state of mode 0x10 (the course select): 3 and up, the vote is closed
MASTER = 0x40D808                   # the address of the master's packet
TX = 0xB00010                       # this cabinet's packet
VOTE_BYTE = 0x10A                   # in a packet: the choice (the arcade: a data index. Here: a menu entry)
COURSE_BYTE = 0x10D                 # in a packet: the data index of the race
ARCADE_TABLE = 0xFE3FBA             # the arcade's menu entry for each data index (three halfwords: 1, 2, 0)
ARCADE_TABLE_BYTES = bytes.fromhex("010002000000")
# the game's code at each site (the arcade's bytes: a site that another patch changed stops the build)
SEND_SITE, SEND_BYTES = 0xFC2734, bytes.fromhex("403cf31000b0000980f2f9f153ff3c0a01")
INIT_SITE, INIT_BYTES = 0xFE3CD9, bytes.fromhex("588af2e8dc51ff00f2e8dc51ff070980e2f2dfdc51ff0980e1f2d3dc51ff0980e0f2cddc51ff")
COUNT_SITE, COUNT_BYTES = 0xFE3FF8, bytes.fromhex("0d203b0a01426cc00b01d80c01")
DECIDE_SITE, DECIDE_BYTES = 0xFE3EC5, bytes.fromhex(
    "1b21e00922e0402bf2f7da51ff2d29e31b608bba40616d0b1b40610922e3a84962c6a9efff403cf31000b0000902f243da51ff")
MENU_SITE, MENU_BYTES = 0xFE3F5F, bytes.fromhex("0d20f2d5d951ff1bc0c0f254000000f2dad951ff")
JOIN_SITES = ((0xFF0BDE, bytes.fromhex("0980330d01f2560d51ff")), (0xFF0C32, bytes.fromhex("0980330d01f2020d51ff")))


def routines(base: int = BLOCK) -> dict[str, bytes]:
    """The routines for the set in the build (`shape.entries()`), in the order of the block: {name: its bytes}."""
    n = shape.entries()
    template = directory_layout()["load"] + LOAD_FIELDS["template"]     # + 64 x entry: the host course of the entry
    code: dict[str, bytes] = {}

    def start() -> Block:
        return Block(base + sum(len(c) for c in code.values()))

    b = start()                                             # send: (R28 = this cabinet's packet, as the arcade's code)
    b.emit("mov.w imm,reg", TX, "r28")
    b.emit("cmp.b imm,abs", 3, STATE)
    b.branch("bge", "closed")
    b.emit("mov.b abs,abs", MENU_INDEX, TX + VOTE_BYTE)
    b.label("closed")
    b.emit("rsr")
    code["send"] = b.bytes()

    b = start()                                             # init: no vote yet (R27, R28: the arcade's code changes them too)
    b.emit("mov.b imm,abs", 0, 0x5019C1)                    # (the count of the cabinets that voted, and the arcade's
    b.emit("mov.h imm,abs", 1, 0x5019C2)                    # own three counters as it makes them)
    b.emit("mov.h imm,abs", 0, 0x5019C4)
    b.emit("mov.h imm,abs", 2, 0x5019C6)
    b.emit("mov.w imm,reg", n - 1, "r27")
    b.label("next")
    b.emit("mov.w imm,reg", n - 1, "r28")
    b.emit("sub.w reg,reg", "r27", "r28")                   # entry k: n - 1 - k, so the lowest entry wins a tie
    b.emit("mov.w reg,abs(reg)", "r28", VOTES, "r27")
    b.emit("sub.w imm,reg", 1, "r27")
    b.emit("cmp.w imm,reg", 0, "r27")
    b.branch("bge", "next")
    b.emit("rsr")
    code["init"] = b.bytes()

    b = start()                                             # count: R27 = the packet of a cabinet that locked its choice
    b.emit("movz.bw disp[reg],reg", VOTE_BYTE, "r27", "r0")
    b.emit("cmp.w imm,reg", n, "r0")
    b.branch("bge", "none")
    b.emit("add.w imm,abs(reg)", 0x100, VOTES, "r0")
    b.label("none")
    b.emit("rsr")
    code["count"] = b.bytes()

    b = start()                                             # decide (the master): the entry with the highest counter
    b.emit("mov.w imm,reg", 0, "r2")
    b.emit("mov.w abs,reg", VOTES, "r1")
    b.emit("mov.w imm,reg", 1, "r9")
    b.label("each")
    b.emit("mov.w abs(reg),reg", VOTES, "r9", "r0")
    b.emit("cmp.w reg,reg", "r1", "r0")
    b.branch("ble", "lower")
    b.emit("mov.w reg,reg", "r0", "r1")
    b.emit("mov.w reg,reg", "r9", "r2")
    b.label("lower")
    b.emit("add.w imm,reg", 1, "r9")
    b.emit("cmp.w imm,reg", n, "r9")
    b.branch("blt", "each")
    b.emit("mov.h reg,abs", "r2", MENU_INDEX)
    b.emit("mov.w reg,reg", "r2", "r0")
    b.emit("shl.w imm,reg", 6, "r0")
    b.emit("mov.b abs(reg),abs", template, "r0", DATA_INDEX)
    b.emit("mov.b reg,abs", "r2", TX + VOTE_BYTE)           # (the other cabinets take the entry from here)
    b.emit("mov.w imm,reg", TX, "r28")                      # (as the arcade's code leaves R28)
    b.emit("rsr")
    code["decide"] = b.bytes()

    def take(name: str, packet: str | None) -> None:
        """The menu entry from the master's packet (its address in register `packet`, or MASTER when None)."""
        b = start()
        b.emit("push reg", "r0")
        b.emit("push reg", "r1")
        if packet is None:
            b.emit("mov.w abs,reg", MASTER, "r0")
            b.emit("movz.bw disp[reg],reg", VOTE_BYTE, "r0", "r0")
        else:                                               # (a cabinet that joins: the arcade's code takes the data index here)
            b.emit("mov.b disp[reg],abs", COURSE_BYTE, packet, DATA_INDEX)
            b.emit("movz.bw disp[reg],reg", VOTE_BYTE, packet, "r0")
        b.emit("cmp.w imm,reg", n, "r0")
        b.branch("bge", "arcade")
        b.emit("mov.w reg,reg", "r0", "r1")
        b.emit("shl.w imm,reg", 6, "r1")
        b.emit("cmp.b abs(reg),abs", template, "r1", DATA_INDEX)
        b.branch("bne", "arcade")
        b.emit("mov.h reg,abs", "r0", MENU_INDEX)
        b.branch("br", "done")
        b.label("arcade")                                   # (no entry, or an entry of another host course: as the arcade)
        b.emit("movz.bw abs,reg", DATA_INDEX, "r0")
        b.emit("mov.h abs(reg),abs", ARCADE_TABLE, "r0", MENU_INDEX)
        b.label("done")
        b.emit("pop reg", "r1")
        b.emit("pop reg", "r0")
        b.emit("rsr")
        code[name] = b.bytes()

    take("menu", None)
    take("join", "r19")
    return code


def install_link_vote(rs: RomSet) -> tuple[RomSet, str]:
    """A new RomSet with the vote for the entries of the set, and a line for the build report. PatchError when a site
    is not the arcade's code, or the block is not erased."""
    code = routines()
    image = b"".join(code.values())
    if len(image) > BLOCK_BYTES:
        raise PatchError(f"the link vote's routines ({len(image)} bytes) do not fit their block ({BLOCK_BYTES})")
    off = BLOCK - V60_PROGRAM
    if len(rs.program) < off + BLOCK_BYTES:
        raise PatchError("the link vote needs the program ROM's second megabyte (RomSet.with_room(program=True))")
    if any(x != 0xFF for x in rs.program[off:off + BLOCK_BYTES]):
        raise PatchError(f"the link vote's block at {BLOCK:#x} is not erased")
    if VOTES + 4 * shape.entries() > 0x411FBC:
        raise PatchError(f"the vote counters of {shape.entries()} entries reach the cars' cells")
    sites = [(SEND_SITE, SEND_BYTES, "send"), (INIT_SITE, INIT_BYTES, "init"), (COUNT_SITE, COUNT_BYTES, "count"),
             (DECIDE_SITE, DECIDE_BYTES, "decide"), (MENU_SITE, MENU_BYTES, "menu")] + [(at, was, "join") for at, was in JOIN_SITES]
    boot = rs.boot
    for at, was, name in sites:
        if boot[at - V60_BOOT:at - V60_BOOT + len(was)] != was:
            raise PatchError(f"the link vote's site {name} at {at:#x} is not the arcade's code")
    if boot[ARCADE_TABLE - V60_BOOT:ARCADE_TABLE - V60_BOOT + len(ARCADE_TABLE_BYTES)] != ARCADE_TABLE_BYTES:
        raise PatchError(f"the arcade's table of menu entries at {ARCADE_TABLE:#x} is not the arcade's")
    out = dataclasses.replace(rs)
    program = bytearray(out.program)
    program[off:off + len(image)] = image
    object.__setattr__(out, "program", bytes(program))
    at_of, at = {}, BLOCK
    for name, blob in code.items():
        at_of[name] = at
        at += len(blob)
    for site, was, name in sites:
        call = Block(site)
        call.emit("jsr abs", at_of[name])
        patch_span(out, site, call.bytes(), len(was))
    return out, (f"link vote: the course vote of a linked race counts the {shape.entries()} menu entries (routines at {BLOCK:#x}, "
                 f"{len(image)} bytes; counters at {VOTES:#x})")
