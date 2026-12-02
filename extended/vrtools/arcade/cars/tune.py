"""Cars stage 4: each car's driving as tuning constants (docs/superpowers/plans/2026-11-27-cars-stage-4-driving.md; the owner: "Yes,
tuning constants in the source (Recommended)"). A car is a block of parameters on the arcade's own driving model (spec section 5):
each factor multiplies the game's quantity, which the build reads from the set (`driving`); the F-1's are all 1.0, so index 0 reads
the game's own values. Nothing of the PS2 program's driving record is read: these are our numbers, set from the spec's targets
(the arcade F-1's measured baseline times the PS2's ratio for the car) and measured headless (tests/test_cars_driving_mame.py).

The builder's mapping of the PS2's rows with no measured arcade counterpart (for the owner's judgement on the drive; the plan §6):
lift-off (coast rate c) -> `coast`, the engine braking, so that a lift from 180 to 100 km/h takes 1/c of the F-1's time; slide
(scrub r) -> `slide` = 1/r on the slide threshold and `grip` on the grip base, its margin over the grip's ceiling divided by r;
steering/grip (S) -> `steer` = S on the steering's speed term.

Cars stage 5 (docs/superpowers/plans/2026-11-27-cars-stage-5-field.md; spec section 6, "one factor per car"): `pace`, the opponents'
working performance (the field's speed: their targets, bends and force) as a factor on the F-1's field (cars/field.py), and `clock`,
the race clock's start time and every extension. First values (the plan section 7): each car's own headless autopilot laps against
the F-1's, the clock held, from the boot with the whole field, the median of the flying laps per course (seconds; tests/
test_cars_field_mame.py's courses and lines):

    car        Big Forest   Island   Beltway   F-1 lap / car lap (BF, Island, Beltway)   pace     clock (= 1 / pace)
    F-1        47.18        39.64    76.63     1, 1, 1                                    1        1
    F-1 70'S   48.12        40.87    65.71     0.9805, 0.9698, 1.1661                     1.0388   0.9626
    PROTOTYPE  51.61        39.78    73.78     0.9141, 0.9965, 1.0386                     0.9831   1.0172
    COUPE      53.84        38.65    75.62     0.8763, 1.0256, 1.0133                     0.9718   1.0291
    CLASSIC    65.00        42.99    75.92     0.7259, 0.9220, 1.0094                     0.8857   1.1290

Tuning 1 (2 Dec, the owner's drive): "i think the pace is a tiny bit too fast on the new car" (the four new cars, "The opponents"),
so each car's pace is its first value x 0.97 and its clock 1 / pace (four decimals); after the trial set: "i think it s good"."""
from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class CarTune:
    """The factors of one car (1.0: the F-1's, the game's own).

    top_speed: the gearing: all seven ratios divided by it (the same revs at top_speed times the speed; the shift points and the
    rescale on a shift are the game's).
    torque: both torque curves (the manual and the automatic box).
    drag: the player's air drag table (1.0: the game's own table is read).
    inverse_mass: the player's inverse mass (the acceleration of a force).
    brake: the brake force and its clamp (one value in the game: full braking ends at the clamp).
    coast: the engine braking of a lifted pedal (the pedal law (1 + e) c - e, e the game's coefficient x coast; full gas stays 1).
    grip: the grip base (the understeer's margin).
    slide: the slide threshold, both signs (the lateral demand from which the slide builds).
    steer: the steering's speed term (the response falls with speed towards it) and its inverse.
    pace (stage 5): the opponents' working performance, the F-1's field's x pace (RAIN's factor on top).
    clock (stage 5): the race clock's start time and every checkpoint's extension (the pit lane's too)."""
    top_speed: float = 1.0
    torque: float = 1.0
    drag: float = 1.0
    inverse_mass: float = 1.0
    brake: float = 1.0
    coast: float = 1.0
    grip: float = 1.0
    slide: float = 1.0
    steer: float = 1.0
    pace: float = 1.0
    clock: float = 1.0

    def __post_init__(self):
        bad = [f.name for f in fields(self) if not (isinstance(getattr(self, f.name), (int, float))
                                                    and 0.25 <= getattr(self, f.name) <= 4.0)]
        if bad:
            raise ValueError(f"CarTune: out of 0.25..4: {', '.join(f'{k}={getattr(self, k)!r}' for k in bad)}")


# The plan §6, §7: the model of the plan §1, then the headless measurements (tests/test_cars_driving_mame.py); pace and clock as
# tuning 1 set them (the module docstring).
TUNES: dict[str, CarTune] = {
    "F-1": CarTune(),
    "F-1 70'S": CarTune(top_speed=0.954, torque=2.5758, drag=2.962, inverse_mass=1.0, brake=1.054, coast=0.4607, grip=0.9631,
                        slide=0.8945, steer=1.052, pace=1.0076, clock=0.9925),
    "PROTOTYPE": CarTune(top_speed=1.031, torque=1.1038, drag=1.0, inverse_mass=0.7165, brake=1.6093, coast=2.2464, grip=0.9805,
                         slide=0.9443, steer=1.045, pace=0.9536, clock=1.0487),
    "COUPE": CarTune(top_speed=1.0, torque=1.0063, drag=1.0, inverse_mass=1.0099, brake=0.9902, coast=0.9679, grip=1.2449,
                     slide=1.7007, steer=0.662, pace=0.9426, clock=1.0609),
    "CLASSIC": CarTune(top_speed=0.932, torque=0.8125, drag=1.0, inverse_mass=1.1128, brake=0.8986, coast=0.9964, grip=0.8554,
                       slide=0.5862, steer=0.968, pace=0.8591, clock=1.1640),
}
