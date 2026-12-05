"""Linked play, stage A1: the link layer's fields in a cabinet's link frame (vrtools/arcade/link/frame.py): every P_ and R_ field lies
inside the bytes the game leaves free at two and at four cabinets (FREE), no two overlap, none is one of the game's own fields (G_). No
MAME, no game data."""
from vrtools.arcade.link import frame, signature, vote


def _fields():
    return {"P_SIGNATURE": (frame.P_SIGNATURE, signature.BYTES), "R_DRAWS": (frame.R_DRAWS, len(vote.FIELDS)),
            **{n: (getattr(frame, n), 1) for n in ("P_DONE", "P_ENTRY", "P_DIRECTION", "P_WEATHER", "P_CAR", "R_SETTLED", "R_OURS",
                                                   "R_ENTRY", "R_DIRECTION", "R_WEATHER", "R_CAR")}}


def _game():
    g = {n: getattr(frame, n) for n in ("G_ROSTER_COUNT", "G_VOTE", "G_RESULT", "G_LEADER", "G_SUBSTATE")}
    g.update({f"G_ROSTER+{k}": frame.G_ROSTER + k for k in range(8)})
    g.update({f"G_COUNTDOWN+{k}": frame.G_COUNTDOWN + k for k in range(2)})
    g.update({f"G_CLOCK+{k}": frame.G_CLOCK + k for k in range(4)})
    return g


def test_every_field_lies_inside_free():
    for name, (at, size) in _fields().items():
        assert any(lo <= at and at + size <= hi for lo, hi in frame.FREE), (name, hex(at), size)


def test_no_two_fields_overlap():
    taken = {}
    for name, (at, size) in _fields().items():
        for b in range(at, at + size):
            assert b not in taken, (name, taken.get(b), hex(b))
            taken[b] = name


def test_no_field_is_a_game_field():
    game = _game()
    for name, (at, size) in _fields().items():
        hit = [g for g, b in game.items() if at <= b < at + size]
        assert hit == [], (name, hit)


def test_the_slots():
    assert [frame.slot(k) for k in (1, 2, 8)] == [frame.OWN + frame.FRAME, frame.OWN + 2 * frame.FRAME, frame.OWN + 8 * frame.FRAME]
