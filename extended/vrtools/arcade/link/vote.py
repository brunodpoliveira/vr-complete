"""The vote's rule (design D3 goal 3), in Python: the rule the leader's settle routine runs in V60 code (settle.py) and the tests check
it against. Each field is settled on its own: the pick most members made wins; when several picks lead equally, one of them is drawn,
each with the same chance, with r, a number below DRAW_RANGE the leader takes from its draw counter (the stage plan, section 4)."""
from __future__ import annotations

from collections import Counter
from typing import Sequence

FIELDS = ("entry", "direction", "weather", "car")
DRAW_RANGE = 12                         # 2, 3 and 4 divide it: every tie of up to four leaders is exact


def leaders(picks: Sequence[int]) -> tuple[int, ...]:
    """The picks most members made, ascending."""
    count = Counter(picks)
    top = max(count.values())
    return tuple(sorted(p for p, c in count.items() if c == top))


def settle(picks: Sequence[int], r: int) -> int:
    """leaders(picks)[r % len(leaders(picks))], 0 <= r < DRAW_RANGE."""
    if not 0 <= r < DRAW_RANGE:
        raise ValueError(f"r = {r} is not in 0..{DRAW_RANGE - 1}")
    lead = leaders(picks)
    return lead[r % len(lead)]
