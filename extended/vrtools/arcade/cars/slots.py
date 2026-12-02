"""Where the game draws a car object, and the most records a new car's object may have there: the arcade F-1's own object in that
slot (the spec's section 3: "In every slot where the game draws a car object, the new car's object has no more records than the
F-1's object in that slot"; the numbers from the cars' arcade models recon = [M] §2, §3, §4, §5.2, §10; that document is not published).

SLOTS: each slot the game draws (its name, the F-1 object's records there, where the game names it, the converted object that fills
it). CAPS: each converted object (`convert.ps2car.convert_car` makes one of each) and its cap, the smallest of the slots it fills: the
body fills its own slot and the first damaged chase-view slot (so it is held to 374: the session lead's fix-round-3 ruling a), one
lighter body the two other damaged chase-view slots, the cockpit body the three damaged cockpit slots, one shadow the six damage
shadows (the session lead's rulings 3 and 4, cars stage 1).

Cars stage 2a re-measured every `where` on the v0.5 PS2 Tracks set (docs/superpowers/plans/2026-11-27-cars-stage-2a-install.md §1;
the sites themselves are `layout.SITES`): two completions: the shadow table's entry 0 is the shadow itself (so the shadow is
named at three places), and each player's wheel is named at three sites (all four drawn; the `+0x191` path, each by its flag bit;
the start routine), not by the draw routine alone; and one slot added, which the models recon does not name: the player's
visibly damaged chase-view bodies (a table of 16 the collision code writes into its `+0x18`; the F-1's 389-488 records), filled
with the body (visible damage is a non-goal of the spec)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    name: str
    cap: int                 # the F-1's object's records in this slot
    where: str               # how the game names the object ([M])
    fill: str                # the converted object drawn there (a CAPS name)


WHEEL_SET_FRAMES = 8
# the frames of the wheel set the game draws: its entry is (+0xb4 >> 1) & 7, and no write of +0xb4 changes bit 1 (every one subtracts
# a multiple of 4, or copies another car's), which starts clear: only 0, 2, 4, 6 are drawn (stage 3b, measured on the v0.5 set in
# every course and condition it ran, tests/test_cars_cockpit_mame.py's wheel set test). The install stores those four only and
# points the slots of 1, 3, 5, 7 at the drawn frame before each (install.ALIAS); the eight slots and their cap are unchanged.
WHEEL_SET_DRAWN = (0, 2, 4, 6)

SLOTS: tuple[Slot, ...] = (
    Slot("body", 386, "car table +0x00/+0x04 (+0xac/+0x18), [M] §2.2", "body"),
    Slot("body damaged 1", 374, "table 0xfd4a39 [0], [M] §5.2", "body"),
    Slot("body, visible damage", 389, "table 0xfd377a [16] into the player's +0x18: [+0x1ab & 0xf] at 0xfeb8e7, 0xfec102; [+0x131 & 7] at "
         "0xffb361; [0] at 0xff6394, 0xff6496; compared at 0xffb356 (389-488 records; stage 2a, not in [M])", "body"),
    Slot("body damaged 2", 342, "table 0xfd4a39 [1]", "body_damaged"),
    Slot("body damaged 3", 315, "table 0xfd4a39 [2]", "body_damaged"),
    Slot("cockpit body", 149, "car table +0x08 (+0xa2), [M] §2.3", "cockpit"),
    Slot("cockpit damaged 1", 175, "immediate 0xff0cec (0x2e1270), [M] §5.2", "cockpit"),
    Slot("cockpit damaged 2", 171, "immediate 0xff0cce (0x2e1280)", "cockpit"),
    Slot("cockpit damaged 3", 154, "immediate 0xff0cdd (0x2e1290)", "cockpit"),
    Slot("wheel FL", 47, "immediates 0xff115e, 0xff12b1 (+0x191 path), 0xfc068b (start routine); [M] §3.1, stage 2a", "wheel_fl"),
    Slot("wheel FR", 47, "immediates 0xff11a5, 0xff1309, 0xfc06d5", "wheel_fr"),
    Slot("wheel RL", 47, "immediates 0xff1201, 0xff1356, 0xfc071f", "wheel_rl"),
    Slot("wheel RR", 47, "immediates 0xff125d, 0xff13a3, 0xfc0769", "wheel_rr"),
    Slot("shadow", 25, "immediates 0xfefa93 (player), 0xfefc97 (opponents), table 0xfd4a19 [0]; [M] §2.2, §4.1, stage 2a",
         "shadow"),
    Slot("shadow, standing start", 7, "table 0xfd4a19 [1], [M] §5.1", "shadow_small"),
    Slot("shadow, damage", 14, "table 0xfd4a19 [2..7] (14-30 records; the smallest), [M] §5.2", "shadow_damage"),
    Slot("opponent near", 109, "car table +0x00/+0x04 of rows 1-15, [M] §4.1", "opponent_near"),
    *(Slot(f"opponent wheel set {k}", 67, f"table 0xff13b9 [{k}], [M] §4.1", f"opponent_wheels_{k}") for k in range(WHEEL_SET_FRAMES)),
    Slot("opponent far", 58, "car table +0x0c of rows 1-15, [M] §4.1", "opponent_far"),
)


def _caps() -> dict[str, int]:
    out: dict[str, int] = {}
    for s in SLOTS:
        out[s.fill] = min(out.get(s.fill, s.cap), s.cap)
    return out


CAPS: dict[str, int] = _caps()
