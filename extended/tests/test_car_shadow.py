"""cardir.shadow_outline (GitHub issue 4 of vr-complete, item 1): each car of the directory has a shadow in its own outline.
The game draws the F-1's shadow (12A822) under each car, and the runtime moves its corners onto the car's outline."""
import struct

import numpy as np
import pytest

from vrtools.arcade import polyrom as P
from vrtools.arcade.cardir import ARCADE_WHEELS, SHADOW_WIDTHS, WHEEL_TABLE, shadow_outline
from vrtools.arcade.romset import RomSet
from vrtools.convert.geometry import WorldQuad

ARCADE_SHADOW = 0x12A822            # src/games/vr/gameplay.cpp, ARCADE_SHADOW
ARCADE_BODY = 0x13B908              # the first object of the player's row (cardir.PLAYER_ROW)


def box(x0, x1, z0, z1, y=0.5):
    return WorldQuad(((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)), (255, 255, 255))


def test_a_box_car_has_the_width_of_its_wheels_at_the_axles():
    places = ((-0.6, 0.3, 1.2), (0.6, 0.3, 1.2), (-0.6, 0.3, -1.2), (0.6, 0.3, -1.2))
    low, high, halves = shadow_outline([box(-0.7, 0.7, -2.0, 2.0)], places, ((0.3, 0.2), (0.3, 0.2)))
    assert (low, high) == (-2.0, 2.0)
    assert len(halves) == SHADOW_WIDTHS
    assert halves[0] == halves[-1] == pytest.approx(0.8)                   # the wheels: 0.6 + 0.2
    assert halves[3] == halves[4] == pytest.approx(0.7)                    # the body between the axles


def test_a_wheel_past_the_body_makes_the_outline_longer():
    places = ((-0.5, 0.3, 1.9), (0.5, 0.3, 1.9), (-0.5, 0.3, -1.0), (0.5, 0.3, -1.0))
    low, high, _ = shadow_outline([box(-0.6, 0.6, -1.5, 1.5)], places, ((0.4, 0.2), (0.4, 0.2)))
    assert (low, high) == (-1.5, pytest.approx(2.3))


def test_the_f1_outline_is_the_f1_shadow(romset_zip):
    """The outline of the arcade F-1 (its near body and the arcade's wheel table) is the game's own shadow, 0.1 behind it."""
    rs = RomSet.from_zip(romset_zip)
    body = [WorldQuad(q.p, (0, 0, 0)) for q in P.quads(P.decode_object(rs.polygons, ARCADE_BODY))]
    places = [struct.unpack_from("<3f", rs.boot, WHEEL_TABLE - 0xFC0000 + 12 * k) for k in range(4)]
    low, high, halves = shadow_outline(body, places, ARCADE_WHEELS)
    shadow = np.array([p for q in P.quads(P.decode_object(rs.polygons, ARCADE_SHADOW)) for p in q.p])
    assert shadow[:, 2].min() == pytest.approx(low - 0.1, abs=0.1)
    assert shadow[:, 2].max() == pytest.approx(high - 0.1, abs=0.1)
    assert max(halves) == pytest.approx(np.abs(shadow[:, 0]).max(), abs=0.02)
