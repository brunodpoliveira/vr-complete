"""vr-complete (GitHub issue 8): `colours.nearest` picks only the palette entries that the boot loads and the game keeps.

The boot copies the entries 0 to 0x380 of the polygon palette. In a race the palette RAM of the entries from 0x381 is 0, so
a face of such an entry is black: the lighter water of Highland (24, 57, 172) got entry 0x3a1. The game changes the entries
40 and 41 at run time. No ROM: a made-up palette."""
from vrtools.arcade import colours as C


def _palette(exact: dict[int, tuple[int, int, int]]) -> C.Palette:
    words = [C.rgb555_word(255, 255, 255)] * C.PALETTE_SIZE
    for i, (r, g, b) in exact.items():
        words[i] = C.rgb555_word(r, g, b)
    return C.Palette(words)


def test_the_boot_loads_entries_0_to_0x380():
    assert C.LOADED_ENTRIES == 0x381


def test_an_entry_that_the_boot_does_not_load_is_not_picked():
    water = (16, 64, 168)
    pal = _palette({0x3A1: water, 0x25B: (0, 40, 160)})
    assert C.nearest(pal, water) == C.PALETTE_BASE + 0x25B


def test_an_entry_that_the_game_changes_is_not_picked():
    red = (200, 0, 0)
    pal = _palette({40: red, 41: red, 300: (192, 8, 8)})
    assert C.nearest(pal, red) == C.PALETTE_BASE + 300


def test_a_loaded_entry_is_picked_as_before():
    pal = _palette({0x380: (8, 200, 8), 0x10: (40, 160, 40)})
    assert C.nearest(pal, (8, 200, 8)) == C.PALETTE_BASE + 0x380
