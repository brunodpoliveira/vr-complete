"""The arcade's wheel draw read from the set (vrtools/arcade/cars/wheels.py; the whole-branch review's C1 and M7): the rear wheels'
scale, the opponents' wheel set's translation and its frames' turn, which the conversion authors the cars' wheels against, are read
from the user's set with every instruction's form checked, and a set that is not as the build reads stops it, naming what differs.
Needs the original set (VR_ROMDIR; skips without it, FAILS under VR_REQUIRE_REFERENCE_SETS=1); no MAME, no disc. No value of the
arcade program is in this file: the tests compare what is read with what the set holds, and change copies of the set."""
import dataclasses
import struct

import pytest


@pytest.fixture(scope="module")
def original():
    from tests.reference_sets import required_romset_zip
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(required_romset_zip())


def _poke(rs, address: int, data: bytes):
    """A copy of `rs` with `data` written at the boot ROM's V60 address."""
    from vrtools.arcade.romset import V60_BOOT
    boot = bytearray(rs.boot)
    boot[address - V60_BOOT:address - V60_BOOT + len(data)] = data
    return dataclasses.replace(rs, boot=bytes(boot))


def _f32(raw: int) -> float:
    return struct.unpack("<f", struct.pack("<I", raw))[0]


def test_the_wheel_draw_is_what_the_instructions_hold(original):
    """The values are the instructions' own immediates (each the decimal its f32 stands for: within an f32's step of the bits), the
    rear wheels scaled along x only, the eight frames one wheel set turning by one step (frame k at frame 0's turn + k steps, modulo
    a hexagon's sector)."""
    from vrtools.arcade.cars import wheels as W
    d = W.read_wheel_draw(original)
    for wheel, at in W.REAR_SCALES.items():
        x, y, z = W._command(original, at, W.SCALE, wheel)
        assert d.rear_scale == pytest.approx(_f32(x), rel=1e-7) and (y, z) == (W.ONE, W.ONE), wheel
    lift = W._command(original, W.SET_TRANSLATE, W.TRANSLATE, "lift")
    assert d.set_lift == pytest.approx(tuple(_f32(v) for v in lift), rel=1e-7, abs=1e-12)
    turns = W._frame_turns(original)
    assert len(turns) == W.WHEEL_SET_FRAMES and d.set_angle_deg == turns[0] and d.set_step_deg != 0
    assert all((turns[0] + k * d.set_step_deg - t) % W.SECTOR == 0 for k, t in enumerate(turns))


def test_a_set_that_draws_the_wheels_otherwise_stops_the_build(original):
    """Each read changed in a copy of the set: an operand's form, a rear wheel's scale unlike the other's, a scale along y, the
    translate command's word, and a wheel set frame that is another frame's object (the frames no longer one step apart): each a
    PatchError naming what it read."""
    from vrtools.arcade.cars import wheels as W
    from vrtools.arcade.patch import PatchError
    W.read_wheel_draw(original)
    rl, rr = W.REAR_SCALES["RL"], W.REAR_SCALES["RR"]
    x_rr = rr + 8                                          # the RR scale's x operand (after the 8-byte command)
    raw = original.read_v60(x_rr, 8)
    cases = [
        (_poke(original, x_rr, raw[:2] + b"\xf3" + raw[3:]), r"the RR wheel's scale, x \(0x[0-9a-f]+\) holds .* not `mov\.w #imm"),
        (_poke(original, x_rr + 3, bytes([raw[3] ^ 1])), r"the rear wheels' scales differ"),
        (_poke(original, rl + 16 + 3, b"\x00\x00\x00\x40"), r"the RL wheel's scale .* is not along x alone"),
        (_poke(original, W.SET_TRANSLATE + 3, struct.pack("<I", W.SCALE)), r"the opponents' wheel set's translation .* sends 0x9800000"),
        (_poke(original, W.WHEEL_SET_TABLE + 4, original.read_v60(W.WHEEL_SET_TABLE, 4)), r"the arcade's wheel set frames do not turn by "
                                                                                         r"one step"),
    ]
    for rs, match in cases:
        with pytest.raises(PatchError, match=match):
            W.read_wheel_draw(rs)


def test_the_conversion_takes_the_wheel_draw_it_is_given():
    """No value of the arcade's wheel draw is left typed in the conversion: `convert.ps2car` has no rear scale, wheel set lift or turn
    of its own, and `convert_car` cannot be called without a WheelDraw."""
    import inspect
    from vrtools.convert import ps2car as P
    for name in ("REAR_WHEEL_SCALE", "OPPONENT_WHEELS_DRAWN_AT", "WHEEL_SET_STEP", "WHEEL_SET_ANGLE"):
        assert not hasattr(P, name), name
    p = inspect.signature(P.convert_car).parameters["draw"]
    assert p.default is inspect.Parameter.empty
