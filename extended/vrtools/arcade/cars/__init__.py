"""The PS2's four other cars in the PS2 Tracks set (pack 2): docs/superpowers/specs/2026-11-27-ps2-cars-design.md, the master plan
docs/superpowers/plans/2026-11-27-ps2-cars.md. Every block the feature writes is named in `layout`.

Stage 0 (the polygon RAM spike): `polyram`, the spike's loader (`polyram.install_spike`, a test hook kept for stage 0's tests: it is
installed on a set without the cars when a test asks for it, through the `polyram_spike` argument of tests/pack_sets.py's `built`;
`install_cars` has no such argument). Stage 1: `convert.ps2car.convert_car` turns a disc
car into arcade objects within the F-1's caps (`slots`). Stage 2a: `install`, the four cars in the set, the chosen one (the index
`layout.CAR_BYTE`) drawn in every car slot of the whole field; `convert_cars` reads and converts the four from the disc (the
build does it before it writes anything)."""
from __future__ import annotations

from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import RomSet

# The one way out a person has when the cars do not convert or install on their machine (the whole-branch review's I3): the build
# prints it after every such failure (cli.build_pack_set, on a CarsError; pack.check_ps2 after a car that cannot be read).
NO_CARS = ("--no-cars builds the PS2 courses' set without the PS2's four other cars: the v0.5 PS2 Tracks game, which this build "
           "makes the same as before")


class CarsError(PatchError):
    """A failure of the four cars' conversion or installation (`convert_cars`, `install_cars`, `report_lines`): the build's message
    ends with NO_CARS."""


class Cars(list):
    """The four converted cars (a list of ArcadeCar) and `f1_wheel`: the F-1's (disc car 0's) steering wheel place in the arcade
    frame, the disc table stage 1 calls the eye (`ArcadeCar.eye`; stage 2b: it is the steering wheel's place, its second table,
    `ArcadeCar.look`, the instrument panel's). The cockpit of car k is the F-1's moved by car k's wheel place less this one.
    `draw`: the arcade's wheel draw the cars were converted against (`wheels.WheelDraw`, read from the user's set); the install
    checks that the set it writes into draws the wheels so."""
    f1_wheel: tuple[float, float, float]
    draw: object

    def copy_of(self, cars: list | None = None) -> "Cars":
        """A new Cars of `cars` (these when None) with this one's `f1_wheel` and `draw`."""
        out = Cars(self if cars is None else cars)
        for name in ("f1_wheel", "draw"):
            if hasattr(self, name):
                setattr(out, name, getattr(self, name))
        return out


def convert_cars(disc, rs: RomSet) -> Cars:
    """The four disc cars (indices 1..4, `ps2.car.NAMES`) converted (`convert.ps2car.convert_car`), from an open disc (anything with
    `read(path) -> bytes`), against the wheel draw of the user's set `rs` (`wheels.read_wheel_draw`: PatchError naming the
    instruction when the set is not as this build reads), with the F-1's steering wheel place (`Cars.f1_wheel`). PatchError naming
    the car (and the object, as the conversion names it) when one cannot be read or converted: the build calls this before it writes
    any member of a set."""
    import numpy as np
    from vrtools.arcade.cars.wheels import read_wheel_draw
    from vrtools.convert.ps2car import CarConvertError, convert_car, to_arcade
    from vrtools.ps2 import Ps2ReadError
    from vrtools.ps2.car import CARS, NAMES, read_car
    from vrtools.ps2.car import files_of
    out = Cars()
    try:
        out.draw = read_wheel_draw(rs)
    except PatchError as e:
        raise CarsError(str(e)) from e
    for index in range(CARS):
        try:
            car = read_car(disc, index)
            if index == 0:
                out.f1_wheel = tuple(float(v) for v in to_arcade(np.asarray(car.eye)))   # the disc's "eye" table: the wheel
            else:
                out.append(convert_car(car, out.draw))
        except (Ps2ReadError, CarConvertError) as e:                # the reader names the file, the conversion the object
            raise CarsError(f"car {index} ({NAMES[index]}) cannot be converted: {e}") from e
        except Exception as e:                                      # damaged content nothing foresaw (the review's M2)
            raise CarsError(f"car {index} ({NAMES[index]}) cannot be converted: {type(e).__name__}: {e} (its files on the "
                            f"disc: {', '.join(files_of(index))})") from e
    return out


def car_index(name: str) -> int:
    """The index of the car called `name` (`ps2.car.NAMES`, any case); ValueError naming the cars otherwise."""
    from vrtools.ps2.car import NAMES
    for k, n in enumerate(NAMES):
        if n.upper() == name.strip().upper():
            return k
    raise ValueError(f"no car {name!r} (the cars: {', '.join(NAMES)})")


def install_cars(rs: RomSet, cars: list, *, fixed_car: int | None = None, handling=None) -> RomSet:
    """The cars on a built PS2 Tracks set (`pack.pack_set` calls this last of all), as a new set: `cars` (the four ArcadeCars of
    `convert_cars`, with its `f1_wheel`) installed by `install.install_cars`; every select screen's start sets the index to `fixed_car` (1..4: the
    build's `--car`), or to 0 (the F-1: the set's races are v0.5's) when it is None or 0. Stage 3a: without a fixed car, the CAR
    SELECT screen (`screen`) chooses the index; a fixed car skips it. Stage 4: each car's driving (`driving`, `tune`); `handling`
    the build's weather handling tune (the default when None). Stage 5: the field's pace and the clock (`field`), the best times' car
(`records`)."""
    from vrtools.arcade.cars import install
    try:
        return install.install_cars(rs, cars, fixed_car=fixed_car or None, handling=handling)
    except CarsError:
        raise
    except Exception as e:                                          # every failure of the install (PatchError: what it refuses)
        raise CarsError(str(e) if isinstance(e, PatchError) else f"{type(e).__name__}: {e}") from e


def report_lines(rs: RomSet, cars: Cars, fixed_car: int | None) -> list[str]:
    """The build report's lines of the cars (cli.build_pack_set): each car's cockpit (`install.cockpit_lines`, its plan computed on
    `rs` before anything is written), each car's converted objects' digest (`install.digest_lines`, the review's I3: the same
    digests mean the same cars as the reviewed build's), and how the set's car is chosen (`fixed_car`: --car). CarsError."""
    from vrtools.arcade.cars import install
    from vrtools.ps2.car import NAMES
    try:
        lines = install.cockpit_lines(install.cockpit_plan(rs, cars), cars)
    except PatchError as e:
        raise CarsError(str(e)) from e
    lines += install.digest_lines(cars)
    if fixed_car:
        lines.append(f"the car: fixed by --car {NAMES[fixed_car]}: every game starts with car {fixed_car} {NAMES[fixed_car]} (a test "
                     "set: no CAR SELECT screen; the attract drives the F-1)")
    else:
        lines.append("the car: chosen on the CAR SELECT screen (no --car), the F-1 first; the attract drives the F-1")
    return lines
