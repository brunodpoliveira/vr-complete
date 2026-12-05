"""A cabinet's link frame ([Nov] Q3's table, [Dec] Q4; re-measured by the stage plan, docs/superpowers/plans/
2026-12-02-linked-stage-A1-course.md sections 1-2): the game's own fields (G_, offsets inside a frame) and the link layer's (P_ about
the cabinet itself, R_ the leader's result, read from the leader's frame only), all inside FREE.

Every cabinet keeps its own frame at OWN and node k's frame, its own included, at `slot(k)` (the game's table of slot addresses,
k = 1..8). A cabinet without the layer leaves FREE as the network check cleared it: zero. P_DONE 0 means no pick yet (1: the cabinet's
picks are final); P_ENTRY, P_DIRECTION, P_WEATHER, P_CAR hold the raw values (a menu entry; 0 NORMAL, DRY, the F-1). R_SETTLED 1:
the leader settled this game; R_OURS 1: every member of the roster carries the leader's signature (else the arcade's own game). From
this stage's end the offsets are fixed."""
from __future__ import annotations

FRAME, OWN = 0x1C4, 0xB00010
G_ROSTER_COUNT, G_ROSTER, G_VOTE, G_RESULT, G_LEADER, G_COUNTDOWN, G_SUBSTATE, G_CLOCK = 0x101, 0x102, 0x10A, 0x10D, 0x10E, 0x112, 0x11C, 0xC4
FREE = ((0xC8, 0x101), (0x11D, 0x144))             # half-open runs free at two and at four cabinets
MAX_NODES = 8

P_SIGNATURE = 0xC8                                 # signature.BYTES bytes; all zero: a cabinet without the layer
P_DONE, P_ENTRY, P_DIRECTION, P_WEATHER, P_CAR = 0xCE, 0xCF, 0xD0, 0xD1, 0xD2
R_SETTLED, R_OURS, R_ENTRY, R_DIRECTION, R_WEATHER, R_CAR = 0xD8, 0xD9, 0xDA, 0xDB, 0xDC, 0xDD
R_DRAWS = 0xDE                                     # 4 bytes, vote.FIELDS order: each field's r


def slot(node: int) -> int:
    """Node `node`'s frame as every cabinet stores it: OWN + node * FRAME, node = 1..MAX_NODES."""
    if not 1 <= node <= MAX_NODES:
        raise ValueError(f"node {node} is not 1..{MAX_NODES}")
    return OWN + node * FRAME
