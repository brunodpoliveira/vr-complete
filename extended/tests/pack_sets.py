"""Phase 90 fix round 1 (I7): the two packs built FROM THE TREE once a session, shared by the gated tests that race them
(tests/test_pack_rate.py, tests/test_pack_mame.py, tests/test_pack_gates.py). Each is built at its first use into a folder of the
session's temporary directory and kept for the session; a failed build is kept too (its error raised again, not built twice).
Fix round 1b: `weather=False` builds the pack without the weather (`--no-weather`), a set of its own (the DRY identity gate).
Fix round 1c: `tunes` (a weather.tune.Tunes) with `tag` builds the pack with those weather tunes (the flash rule's stress build), a
set of its own; every build's storm layout (the carrier.Layout its weather was laid out with) is kept for `layout`.
Cars stage 0: `cars=False` builds pack 2 without the cars (--no-cars), a set of its own; `polyram_spike` (the spike's test payload by
name, cars.polyram.SPIKES) is the session's pack 2 of the same weather WITHOUT the cars (stage 2a: the cars' hooks take the spike's
site) with that payload installed by `polyram.install_spike`. Cars stage 2a: the normal pack 2 (`cars=True`) has the four cars and
the index 0; `car` (a name of ps2.car.NAMES) is the session's pack 2 without the cars with the four cars installed by
`cars.install_cars(fixed_car=...)`, the build path's last writer, so it is the set `vrtools build --pack ps2 --car NAME` makes. The
four converted cars are made once a session (`arcade_cars`). Linked play, stage A0: `link=False` builds pack 2 without the link
layer (--no-link: the v0.6.1 PS2 Tracks set), a set of its own (key suffix `_nolink`)."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path

_SETS: dict[str, Path | BaseException] = {}
_LAYOUTS: dict[str, object] = {}
_LOCK = threading.Lock()                 # one build at a time (the layout's recorder is the module's)


@contextmanager
def _layouts():
    """The carrier.Layout of each storm laid out while it is open (`carrier.lay_out` wrapped, its result unchanged)."""
    from vrtools.arcade.weather import carrier
    seen, real = [], carrier.lay_out

    def recorded(*a, **k):
        got = real(*a, **k)
        seen.append(got[0])
        return got
    carrier.lay_out = recorded
    try:
        yield seen
    finally:
        carrier.lay_out = real


def built(name: str, romset_zip: Path, tmp_path_factory, saturn_cue: Path | None = None, ps2_disc: Path | None = None,
          weather: bool = True, tunes=None, tag: str = "", cars: bool = True, polyram_spike: str | None = None,
          car: str | None = None, link: bool = True) -> Path:
    """The folder holding pack `name`'s vr.zip ("saturn": `cli.build` with the Saturn disc; "ps2": `cli.build_pack_set` with the
    PS2 disc; `weather` False: without the weather, as --no-weather; `tunes` with `tag`: with those weather tunes (pack 2 only);
    `cars` False: pack 2 without the cars, as --no-cars; `polyram_spike`: pack 2 with that test payload; `car`: pack 2 whose games
    start with that car; `link` False: pack 2 without the link layer, as --no-link; the module docstring), built at the first call
    of the session."""
    if name == "saturn" and (not cars or polyram_spike or car):
        raise ValueError("the cars are pack 2's: pack 1 is built without them whatever the switch says")
    if (polyram_spike is not None or car is not None) and (tunes is not None or not cars):
        raise ValueError("the polygon RAM spike and a fixed car are made from the session's pack 2 with the default tunes")
    if polyram_spike is not None and car is not None:
        raise ValueError("the polygon RAM spike is a set without the cars: no car can be fixed in it")
    if not link and (name == "saturn" or polyram_spike is not None or car is not None):
        raise ValueError("--no-link is pack 2's standard build's switch: the other variants carry no link layer anyway")
    if polyram_spike is not None or car is not None:
        base = built(name, romset_zip, tmp_path_factory, ps2_disc=ps2_disc, weather=weather, cars=False)
    key = _key(name, weather, tag, cars, polyram_spike, car, link)
    if tunes is not None and (not tag or name == "saturn"):
        raise ValueError("a tuned build is pack 2's and needs a tag naming it")
    with _LOCK:
        if key not in _SETS:
            if polyram_spike is not None:
                _spike(key, base, tmp_path_factory, polyram_spike)
            elif car is not None:
                _fixed(key, base, tmp_path_factory, car, ps2_disc)
            else:
                _build(key, name, romset_zip, tmp_path_factory, saturn_cue, ps2_disc, weather, tunes, cars, link)
    got = _SETS[key]
    if isinstance(got, BaseException):
        raise got
    return got


_CARS: list = []


def arcade_cars(ps2_disc):
    """The four disc cars converted (cars.convert_cars: a `cars.Cars`, with the F-1's wheel place), once a session; a new Cars each
    call."""
    if not _CARS:
        from tests.reference_sets import required_romset_zip
        from vrtools.arcade.cars import convert_cars
        from vrtools.arcade.romset import RomSet
        from vrtools.ps2.disc import Ps2Disc
        _CARS.append(convert_cars(Ps2Disc(Path(ps2_disc)), RomSet.from_zip(required_romset_zip())))   # the wheel draw: the set's
    return _CARS[0].copy_of()


def _fixed(key, base: Path, tmp_path_factory, car: str, ps2_disc) -> None:
    """Variant `key`: the set in `base` (pack 2 without the cars) with the four cars installed, `car` fixed (cars.install_cars),
    its other zips copied; `_SETS[key]` its folder or its error (raised)."""
    import shutil
    from vrtools.arcade.cars import car_index, install_cars
    from vrtools.arcade.romset import RomSet
    from vrtools.cli import EXTRA_ZIPS
    out = tmp_path_factory.mktemp(f"pack_{key}")
    try:
        # the base is the session's pack 2 with the default tunes (`built` refuses a tuned fixed car): its handling tune, passed as
        # pack.pack_set passes it (cars stage 4: the driving checks the storm image against it)
        from vrtools.arcade.pack import PS2, pack_tunes
        install_cars(RomSet.from_zip(base / "vr.zip", verify=False), arcade_cars(ps2_disc),
                     fixed_car=car_index(car), handling=pack_tunes(PS2).handling).to_zip(out / "vr.zip", source=base / "vr.zip")
        for extra in EXTRA_ZIPS:
            shutil.copy(base / extra, out / extra)
        _SETS[key] = out
    except BaseException as e:                     # kept: every later test gets the same failure
        _SETS[key] = e
        raise


def _spike(key, base: Path, tmp_path_factory, polyram_spike: str) -> None:
    """Variant `key`: the set in `base` (pack 2 without the cars) with the polygon RAM spike's payload `polyram_spike`
    (polyram.install_spike), its other zips copied; `_SETS[key]` its folder or its error (raised)."""
    import shutil
    from vrtools.arcade.cars import polyram
    from vrtools.arcade.romset import RomSet
    from vrtools.cli import EXTRA_ZIPS
    out = tmp_path_factory.mktemp(f"pack_{key}")
    try:
        polyram.install_spike(RomSet.from_zip(base / "vr.zip", verify=False), polyram_spike).to_zip(out / "vr.zip",
                                                                                                    source=base / "vr.zip")
        for extra in EXTRA_ZIPS:
            shutil.copy(base / extra, out / extra)
        _SETS[key] = out
    except BaseException as e:                     # kept: every later test gets the same failure
        _SETS[key] = e
        raise


def _build(key, name, romset_zip, tmp_path_factory, saturn_cue, ps2_disc, weather, tunes, cars=True, link=True) -> None:
    """Builds variant `key` into a new folder; `_SETS[key]` its folder or its error (raised)."""
    from vrtools import cli
    out = tmp_path_factory.mktemp(f"pack_{key}")
    try:
        with _layouts() as lays:
            rc = cli.build(romset_zip.parent, saturn_cue, out, weather=weather) if name == "saturn" else \
                cli.build_pack_set(romset_zip.parent, None, out, name, Path(ps2_disc), weather=weather, weather_tunes=tunes,
                                   cars=cars, link=link)
        _LAYOUTS[key] = lays[-1] if len(lays) == 1 else None
        if rc != 0:
            raise AssertionError(f"pack {key}: the build returned {rc} (see {out})")
        _SETS[key] = out
    except BaseException as e:                     # kept: every later test gets the same failure
        _SETS[key] = e
        raise


def _key(name: str, weather: bool = True, tag: str = "", cars: bool = True, polyram_spike: str | None = None,
         car: str | None = None, link: bool = True) -> str:
    return ((name if weather else f"{name}_dry") + (f"_{tag}" if tag else "") + ("" if cars else "_nocars")
            + ("" if link else "_nolink")
            + (f"_spike_{polyram_spike}" if polyram_spike else "")
            + (f"_car_{''.join(c for c in car.lower() if c.isalnum())}" if car else ""))


def layout(name: str, weather: bool = True, tag: str = ""):
    """The storm layout (carrier.Layout) the session's build of that variant laid its weather out with (built first by `built`);
    AssertionError when it was not laid out exactly once."""
    lay = _LAYOUTS.get(_key(name, weather, tag))
    assert lay is not None, (_key(name, weather, tag), "no single storm layout recorded for this build")
    return lay
