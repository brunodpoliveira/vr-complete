"""Linked play with the project's additions (docs/superpowers/specs/2026-12-02-linked-play-design.md; the master plan
docs/superpowers/plans/2026-12-02-linked-play.md): two to four linked cabinets vote the course, the direction, the weather and the
car, and race the result. Every block of ROM and RAM the layer writes is named in `layout`.

The layer is the build's last writer, in the standard build of the PS2 Tracks set only (`pack.pack_set`: the PS2 pack with the
weather, the cars and no fixed car; `--no-link`, `--no-weather`, `--no-cars`, `--car` and `--tune` build sets without it, which
play linked as today). Stage A0 lays the ground: `install_link` checks the layout and writes nothing, so the standard build is still
v0.6.1's PS2 Tracks set member for member (Task A1 ends that).

Stage A1 (docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md): the course. Every cabinet sends its signature (signature.py)
and its entry pick in its link frame (frame.py); the game's leader settles the entry with the vote's rule (vote.py) and publishes the
result; every cabinet applies it from the leader's frame, or plays the arcade's own linked game when the group is not all ours
(settle.py); the result screen shows the settled entry (result.py); the loader's lap and clock tests read LAPS_GATE. Every block and site
is layout's.

Stage A2 (docs/superpowers/plans/2026-12-02-linked-stage-A2-direction-weather.md): COURSE DIRECTION and COURSE WEATHER open on linked
cabinets (screens.py), each cabinet sends its direction and weather, the leader settles both with the vote's rule and every cabinet
races them (settle.py); CAR SELECT stays shut (A3's); the result screen puts the course's look back and its line names both
(result.py).

Stage A3 (docs/superpowers/plans/2026-12-02-linked-stage-A3-car.md): CAR SELECT opens on linked cabinets, the last screen
(screens.py); each cabinet sends its car, the leader settles it with the vote's rule and every cabinet races it: the cars' hooks read
GATE for LINK ID, so from the apply of a race of ours they copy, set up, scale and mark the settled car as one cabinet does
(settle.py, layout's "car gate" sites); WAITING FOR CHALLENGERS stands over CAR SELECT's locked look with the instruction blanked; the
result line names the car, in the game's 8 x 16 font (result.py)."""
from __future__ import annotations

from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import RomSet

LAYER_VERSION = 1


class LinkError(PatchError):
    """A failure of the link layer's installation (`install_link`)."""


def code_layout(rs: RomSet, pack: str = "ps2") -> tuple[dict[str, bytes], dict[str, bytes], dict[str, int]]:
    """The link program block's code for `rs`: settle.py's routines, result.py's (laid out after them) and each routine's address,
    in two layout passes whose lengths must agree (LinkError otherwise)."""
    from vrtools.arcade import directory
    from vrtools.arcade.link import layout, result, screens, settle
    from vrtools.arcade.pack import PS2
    lay = directory.directory_layout()
    laps = settle.setup_laps(rs)
    d = directory.decode_directory(rs)
    menu = PS2.menu
    opens = screens.opens(rs)
    first = settle.routines(layout.CODE_AT, lay, laps, menu, 0)          # pass 1: the sizes (a `jsr` to `phase` at a placeholder)
    at = layout.CODE_AT + sum(len(c) for c in first.values())
    shown = result.routines(at, lay, d, menu)
    split_at = at + sum(len(c) for c in shown.values())                    # the screens' split first passes after result.py's
    split = screens.split_routines(split_at, opens)
    split_addr, pos = {}, split_at
    for name, c in split.items():
        split_addr[name] = pos
        pos += len(c)
    shown = {**shown, **split}
    code = settle.routines(layout.CODE_AT, lay, laps, menu, at,           # pass 2: the addresses pass 1 found
                           {"wxdir": opens.wxdir, "wxsel": opens.wxsel, "dopen": split_addr["dopen"], "wopen": split_addr["wopen"]})
    if [len(c) for c in code.values()] != [len(c) for c in first.values()]:  # (result.routines checks its own two assemblies)
        raise LinkError("the link layer's second layout pass did not keep the first pass's lengths: its addresses would be wrong")
    addr, pos = {}, layout.CODE_AT
    for name, c in code.items():
        addr[name] = pos
        pos += len(c)
    return code, shown, {**addr, **split_addr}


def install_link(rs: RomSet, *, pack: str = "ps2") -> RomSet:
    """The link layer on a built set of `pack` (`pack.pack_set` calls this last of all), as a new set: the layout checked against
    `rs` (`layout.check`); every in-place site's bytes checked (LinkError naming a site that does not hold the instruction expected);
    the program block written (the code of settle.py and result.py after the signature's six bytes, `code_layout`), the sites
    rewritten by their kind (layout.Site.kind: "jsr", a `jsr` to their routine, nop-padded; "laps gate", the loader's three tests
    with LAPS_GATE for LINK ID; "car gate", the cars' two `_f1_only` tests with GATE for LINK ID; "car chain", checked only; A2's
    kinds by screens.install, after its checks; LinkError naming a site of any other kind); the signature written last
    (signature.py).
    LinkError for "saturn" (the first set's layer is Task B's) or any other pack."""
    import dataclasses
    from vrtools.arcade.codepatch import patch_span
    from vrtools.arcade.link import layout, screens, signature
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    from vrtools.arcade.v60asm import asm
    if pack != "ps2":
        raise LinkError(f"the link layer is the PS2 Tracks set's until Task B: no layer for the {pack!r} pack")
    try:
        layout.check(rs, pack)
    except PatchError as e:
        raise LinkError(f"the link layer's layout: {e}") from e
    sites = layout.sites(pack)
    for s in sites:
        region, base = (rs.boot, V60_BOOT) if s.space == "boot site" else (rs.program, V60_PROGRAM)
        if region[s.address - base:s.address - base + s.length] != s.old:
            raise LinkError(f"the link block 'site: {s.name}' at {s.address:#x} does not hold the instruction the layer expects there")
    code, shown, addr = code_layout(rs, pack)
    blob = b"".join(code.values()) + b"".join(shown.values())
    if layout.CODE_AT + len(blob) > layout.PROGRAM_BLOCK.start + layout.PROGRAM_BLOCK.size:
        raise LinkError(f"the link layer's code ({len(blob)} bytes) does not fit its program block")
    off = layout.CODE_AT - V60_PROGRAM
    out = dataclasses.replace(rs, program=rs.program[:off] + blob + rs.program[off + len(blob):])
    for s in sites:
        if s.kind == "jsr" and s.routine in addr:
            new = asm("jsr abs", addr[s.routine])
        elif s.kind == "laps gate":
            new = asm("cmp.b imm,abs", 0, layout.LAPS_GATE)
        elif s.kind == "car gate":                                     # A3: the cars' two `_f1_only` tests read GATE
            new = asm("cmp.b imm,abs", 0, layout.GATE)
        elif s.kind in screens.KINDS or s.kind in layout.CHECKED_ONLY:   # (A3: the chain to CAR SELECT is checked, not written)
            continue
        else:
            raise LinkError(f"the link block 'site: {s.name}': no way to patch a site of kind {s.kind!r} (routine {s.routine!r})")
        patch_span(out, s.address, new, s.length)
    out = screens.install(out, addr)
    return signature.write(out, signature.signature_of(out, pack))
