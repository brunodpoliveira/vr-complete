"""vr-complete (docs/ROADMAP.md, M6b step 3): the count of menu entries of the set in the build, as one value.

The released packs have 10 entries: the 3 original courses and 7 new ones. The directory, the wheel, the rankings and the
per-course blocks all took their sizes from constants with that value (directory.ENTRIES, select.MENU, ranking.COURSES,
tencourse.NEW_COURSES, ranking.REVERSE_ID_SHIFT). They now take it from here, so a pack can have another count. The constants
stay, with the value of the released packs.

The value is one for the process: a build sets it for its pack (`using`) before it computes an address. With no `using`, each
function gives the value of the released packs, so their bytes do not change. A process pool does not get the value of its
parent: give it to each worker (`using` in the worker) when a worker computes an address."""
from __future__ import annotations

from contextlib import contextmanager

ORIGINALS = 3                   # the arcade's own courses: entries 0..2
RELEASED = 10                   # the entries of the released packs
MOST = 15                       # the TGP has 16 course slots, and the game uses slot 0..2 for the originals and 3..15 for new ones

_entries = RELEASED
_blocks_base: int | None = None


def entries() -> int:
    """The menu entries of the set in the build: the directory's records, and the ranking ids of the normal direction."""
    return _entries


def new_courses() -> int:
    """The entries after the originals. Also the shift from an entry to the ranking id of its reverse table."""
    return _entries - ORIGINALS


def released() -> bool:
    return _entries == RELEASED


def blocks_base() -> int | None:
    """Where the per-course blocks of the program ROM start (each new course's tile table, race blob and spawn list), when
    they are not in the code area after the directory image: an address in the program ROM's second megabyte
    (`RomSet.with_room(program=True)`). None: in the code area, as in the released packs."""
    return _blocks_base


@contextmanager
def using(count: int, blocks_base: int | None = None):
    """The build of a set with `count` entries (at least the released packs' wheel minimum of 6, at most MOST), its per-course
    blocks at `blocks_base` (see `blocks_base`)."""
    global _entries, _blocks_base
    if not 6 <= count <= MOST:
        raise ValueError(f"a set of {count} menu entries (6..{MOST})")
    if blocks_base is not None and not (0x300000 <= blocks_base < 0x400000 and blocks_base % 16 == 0):
        raise ValueError(f"per-course blocks at {blocks_base:#x} (0x300000..0x3fffff, 16-aligned)")
    before, _entries, _blocks_base = (_entries, _blocks_base), count, blocks_base
    try:
        yield
    finally:
        _entries, _blocks_base = before
