"""The `vrtools` command (Phase 12, M7): check the user's own ROM set and Saturn disc, build the ten-course set.

    vrtools check --roms DIR --saturn CUE --out DIR
    vrtools build --roms DIR --saturn CUE --out DIR [--tune "AMAZON FALLS:pace=0.9,laps=4"] [--smoke] [--seconds 60]
    vrtools link --set DIR --cabinet HOST[:PORT][,SYSTEM[,FOLDER]] --cabinet ... [--out DIR] [--mame NAME]
    vrtools link --set DIR --off [FOLDER ...]

The three paths default to VR_ROMDIR, VR_SATURN_CUE and VR_OUT (`vrtools.config`). Nothing is read from or written
to the repository: the inputs are the user's, the output goes under --out, and the input set is never overwritten.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

import dataclasses
import shutil

from vrtools import config
from vrtools.arcade.directory import decode_directory
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import EXPECTED, OTHER_FILES, RomSet, RomSetError
from vrtools.arcade.tencourse import (BACKDROP_FOLDER, COURSES, CoursePlan, build_all, poly_budget, report_lines, ten_course_set, tgp_budget,
                                      write_backdrops)

EXTRA_ZIPS = ("model1io.zip", "m1comm.zip")          # MAME loads them beside vr.zip; the build only copies them
TUNE_KEYS = {"laps": int, "time_factor": float, "pace": float}   # the playtest knobs of a CoursePlan (spec decision 11)
MAX_LAPS = 7                                          # the time record holds 23 extensions, three per lap (Phase 9)
SMOKE_SECONDS = 60                                    # the autoplay script coins up, picks the entry and starts the race about 1600 frames (28 s) in
SMOKE_MIN_SECONDS = 40                                # the render rate is read after frame 2000 (~35 s): a shorter run measures nothing


@dataclass
class Report:
    ok: bool
    lines: list[str]


def _disc_track(cue: Path) -> Path | None:
    """The data track named by the cue's first FILE line, relative to the cue's directory; None without one."""
    m = re.search(r'FILE\s+"([^"]+)"', cue.read_text(errors="replace"))
    return cue.parent / m.group(1) if m else None


def _other_files(path: Path) -> tuple[list[str], list[str]]:
    """(missing, mismatched) among the 10 files MAME needs that the build does not read."""
    with zipfile.ZipFile(path) as z:
        infos = {Path(i.filename).name: i for i in z.infolist()}
    missing = [n for n in OTHER_FILES if n not in infos]
    bad = [f"{n}: size {infos[n].file_size:#x} crc32 {infos[n].CRC:08x}, expected {s:#x} {c:08x}"
           for n, (s, c) in OTHER_FILES.items() if n in infos and (infos[n].file_size != s or infos[n].CRC != c)]
    return missing, bad


def reads_ps2_disc(plan) -> bool:
    """vr-complete (GitHub issue 16): True when a course of the pack `plan` comes from the PS2 disc. The 32X courses and the custom
    tracks go through the PS2 course path (`pack.PlainPlan`), but they need no disc. `check` and `build` both ask here."""
    from vrtools.arcade import pack as packs
    return any(isinstance(p, packs.Ps2Plan) and not isinstance(p, packs.PlainPlan) for p in plan.slots)


def check_deluxe(plan) -> tuple[list[str], list[str]]:
    """vr-complete (GitHub issue 16): (problems, notes) for the 32X ROM, when a course of the pack `plan` comes from it."""
    from vrtools import deluxe32x
    from vrtools.arcade import pack as packs
    if not any(isinstance(p, packs.DeluxePlan) for p in plan.slots):
        return [], []
    rom = os.environ.get("VR_DELUXE_ROM")
    if not rom:
        return [f"the {plan.name} set needs the 32X ROM (--deluxe or $VR_DELUXE_ROM)"], []
    try:
        return [], [f"{rom}: Virtua Racing Deluxe ({deluxe32x.version(deluxe32x.load(rom))})"]
    except (OSError, deluxe32x.DeluxeError) as e:
        return [f"the 32X ROM cannot be read: {e}"], []


def check_inputs(roms: Path, saturn: Path | None, out: Path, plans: list[CoursePlan] = COURSES) -> Report:
    """What a build needs, in order: the ROM directory with a good `vr.zip` (the two extra zips are a warning), the
    Saturn disc with every planned course file, and an output directory that is not the ROM directory. Phase 90: a set with no
    Saturn course (the PS2 courses' set) needs no Saturn disc: with no `plans`, `saturn` may be None and is not read."""
    from vrtools.saturn.iso import Iso2352, IsoError
    problems: list[str] = []
    notes: list[str] = []
    roms, out = Path(roms), Path(out)
    saturn = Path(saturn) if saturn is not None else None
    if not roms.is_dir():
        problems.append(f"ROM directory {roms} does not exist (it must hold vr.zip, model1io.zip and m1comm.zip)")
    elif not (roms / "vr.zip").is_file():
        problems.append(f"{roms} holds no vr.zip (the MAME 0.289 `vr` set)")
    else:
        try:
            RomSet.from_zip(roms / "vr.zip")
            notes.append(f"{roms / 'vr.zip'}: {len(EXPECTED)} ROM files verified (sizes and CRCs of the MAME 0.289 set)")
            missing, bad = _other_files(roms / "vr.zip")
            if missing:
                problems.append(f"{roms / 'vr.zip'}: MAME needs these files too and they are missing: {', '.join(missing)}")
            for b in bad:
                notes.append(f"warning: {roms / 'vr.zip'}: {b} (not read by the build; MAME may refuse it)")
            if not missing and not bad:
                notes.append(f"{roms / 'vr.zip'}: the {len(OTHER_FILES)} other files of the set present (audio, I/O board, TGP tables)")
        except zipfile.BadZipFile:
            problems.append(f"{roms / 'vr.zip'} is not a zip file")
        except (RomSetError, OSError) as e:
            problems.append(str(e))
        for name in EXTRA_ZIPS:
            if (roms / name).is_file():
                notes.append(f"{roms / name}: present (copied beside the output)")
            else:
                notes.append(f"warning: {roms / name} is missing — the build does not need it, MAME does to run the set")
    if not plans:
        pass                                            # the PS2 courses' set: nothing of the Saturn disc is read
    elif saturn is None:
        problems.append("the Saturn courses' set needs the Saturn disc (--saturn or $VR_SATURN_CUE)")
    elif not saturn.is_file():
        problems.append(f"Saturn cue {saturn} does not exist (the .cue of Virtua Racing (Europe), its .bin beside it)")
    else:
        track = _disc_track(saturn)
        if track is None:
            problems.append(f"{saturn}: no FILE line — not a cue sheet")
        elif not track.is_file():
            problems.append(f"{saturn} names {track.name}, which is not beside it")
        else:
            try:
                iso = Iso2352(track)
                for plan in plans:
                    path = f"VRSRCDIR/TRACKS00/{plan.path}"
                    try:
                        iso.read(path)
                        notes.append(f"{track.name}: {path} found ({plan.name})")
                    except IsoError:
                        problems.append(f"{track.name}: no {path} — not the disc this build reads "
                                        f"(tested with Virtua Racing (Europe); another region's disc lays its files out differently)")
            except IsoError as e:
                problems.append(str(e))
            except OSError as e:
                problems.append(f"{track}: cannot be read: {e}")
    same = roms.resolve() == out.resolve() or (roms.exists() and out.exists() and os.path.samefile(roms, out))
    if same:
        problems.append(f"output directory {out} is the same directory as the ROM set: the input set is never overwritten")
    else:
        try:
            out.mkdir(parents=True, exist_ok=True)
            probe = out / ".vrtools-write-test"
            probe.write_bytes(b"")
            probe.unlink()
            notes.append(f"output directory {out}")
        except OSError as e:
            problems.append(f"output directory {out} cannot be written: {e}")
    return Report(not problems, [f"problem: {p}" for p in problems] + notes)


def parse_tune(specs: list[str]) -> dict[str, dict[str, float | int]]:
    """`"AMAZON FALLS:pace=1.1,laps=4"` → {"AMAZON FALLS": {"pace": 1.1, "laps": 4}}; the course name as in
    `CoursePlan.name` (any case); keys laps (1..MAX_LAPS), time_factor and pace (> 0). ValueError names the bad spec."""
    out: dict[str, dict[str, float | int]] = {}
    for spec in specs:
        name, sep, rest = spec.partition(":")
        if not sep or not rest.strip():
            raise ValueError(f"--tune {spec!r}: expected COURSE:KEY=VALUE[,KEY=VALUE]")
        knobs = out.setdefault(name.strip().upper(), {})
        for item in rest.split(","):
            key, eq, value = item.partition("=")
            key = key.strip()
            if not eq or key not in TUNE_KEYS:
                raise ValueError(f"--tune {spec!r}: {key!r} is not a knob (laps, time_factor, pace)")
            try:
                v = TUNE_KEYS[key](value.strip())
            except ValueError:
                raise ValueError(f"--tune {spec!r}: {key} needs a number, not {value.strip()!r}") from None
            if key == "laps" and not 1 <= v <= MAX_LAPS:
                raise ValueError(f"--tune {spec!r}: laps must be 1..{MAX_LAPS}")
            if key != "laps" and not (math.isfinite(v) and v > 0):
                raise ValueError(f"--tune {spec!r}: {key} must be a finite number above 0")
            knobs[key] = v
    return out


def apply_tune(plans: list[CoursePlan], tune: dict[str, dict[str, float | int]]) -> list[CoursePlan]:
    """The plans with the knobs replaced; ValueError lists the course names when one is unknown."""
    names = {p.name: p for p in plans}
    unknown = [n for n in tune if n not in names]
    if unknown:
        raise ValueError(f"--tune: no course named {', '.join(unknown)} (courses: {', '.join(names)})")
    return [dataclasses.replace(p, **tune[p.name]) if p.name in tune else p for p in plans]


def tune_plans(pack: str = "saturn") -> list:
    """The plans `--tune` may name for the chosen pack: pack 1's seven Saturn courses, or the other pack's visible courses (fix round
    1, I2: `--tune ISLAND:pace=1.1` reaches pack 2's Island; its hidden copies follow their course)."""
    if pack == "saturn":
        return list(COURSES)
    from vrtools.arcade import pack as packs
    return [p for p in packs.PACKS[pack].slots if not isinstance(p, packs.Hidden)]


def build(roms: Path, saturn: Path, out: Path, tune: dict[str, dict[str, float | int]] | None = None,
          smoke: bool = False, seconds: int = SMOKE_SECONDS, weather: bool = True, weather_tunes=None,
          pack: str = "saturn", ps2: Path | None = None, cars: bool = True, car: str | None = None, link: bool = True) -> int:
    """Check the inputs, convert the seven courses into the user's set, write out/vr.zip (the input set's extra
    members copied through), copy the two extra zips, write out/build-report.txt. 0 when done; 1 when the inputs
    fail the check (its lines printed); 2 when a course does not fit (PatchError names it); 3 when the smoke test
    fails. `weather` False (--no-weather): the set without the COURSE WEATHER screen, as before the weather feature.
    `weather_tunes` (a weather.tune.Tunes; the design's defaults when None: the command line sets none): the weather's tunes.
    Phase 90: `pack` "ps2" (--pack ps2) builds pack 2 (`arcade.pack`): the PS2 disc `ps2` (--ps2) checked too, the set written to
    `out` like pack 1's; pack 1 ("saturn", the default) is built exactly as before. `cars` False (--no-cars): pack 2 without the
    PS2's four other cars (`arcade.cars`), the v0.5 PS2 Tracks set; pack 1 never has them, whatever `cars` says. Linked play: `link`
    False (--no-link): pack 2 without the link layer, the v0.6.1 PS2 Tracks set; pack 1 is built as before, whatever `link` says."""
    if pack != "saturn":
        return build_pack_set(roms, saturn, out, pack, ps2, tune, weather=weather, weather_tunes=weather_tunes, cars=cars, car=car,
                              link=link)
    report = check_inputs(roms, saturn, out)
    if not report.ok:
        print("\n".join(report.lines))
        print("not ready: fix the problems above")
        return 1
    plans = apply_tune(COURSES, tune or {})
    rs = RomSet.from_zip(roms / "vr.zip")
    before = tgp_budget(rs)
    try:
        patched, converted = build_all(rs, saturn, plans)
        print("progress: writing the set", flush=True)          # vr-complete (M4)
        # vr-complete (release 0.4.0 test, 2026-12-04): the pictures keep out of the weather's blocks, as in every other pack.
        # The directory code grew after 0.3.0 (report 15), and a picture then went 16 bytes into "screen pieces 1". With the
        # blocks kept, the room is full to a few bytes: the set is made with each order of the pictures that fits on paper
        # (`tencourse.picture_orders`), the order of the names first, until one gives a set. When no order fits on paper,
        # each picture gets one character less (32 bytes), and so on.
        from vrtools.arcade.picture import PICTURE_CHARS
        tries, done = [], None
        for chars in (None, PICTURE_CHARS - 1, PICTURE_CHARS - 2, PICTURE_CHARS - 4, PICTURE_CHARS - 8):
            for k in range(8):
                try:
                    done = ten_course_set(dataclasses.replace(patched), converted, weather=weather, weather_tunes=weather_tunes,
                                          reserve_weather=weather, pictures_try=k, picture_chars=chars)
                    break
                except PatchError as e:
                    tries.append(f"{chars or PICTURE_CHARS} characters, order {k}: {e}")
                    if str(e).startswith("no picture order left"):
                        break
            if done is not None:
                break
        if done is None:
            raise PatchError(f"no order of the select pictures gives a set; the tries: {' | '.join(tries)[:3000]}")
        if tries:
            print(f"progress: the select pictures after {len(tries)} tries (" + " | ".join(t[:140] for t in tries) + ")", flush=True)
        patched = done
    except PatchError as e:
        print(f"build failed: {e}")
        return 2
    patched.to_zip(out / "vr.zip", source=roms / "vr.zip")
    for name in EXTRA_ZIPS:
        if (roms / name).is_file():
            shutil.copy(roms / name, out / name)
    pictures = write_backdrops(out, converted)                    # vr-complete (report 20)
    lines = report_lines(before, tgp_budget(patched), converted, plans, poly_left=poly_budget(patched), directory=decode_directory(patched))
    lines.append(backdrop_line(pictures))
    rc = 0
    if smoke:
        ok, line = run_smoke(out, seconds=seconds)
        lines.append(line)
        rc = 0 if ok else 3
    lines.append(f"run: mame vr -rompath {out}")
    (out / "build-report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return rc


def build_pack_set(roms: Path, saturn: Path, out: Path, name: str, ps2: Path | None, tune=None, weather: bool = True,
                   weather_tunes=None, cars: bool = True, car: str | None = None, link: bool = True) -> int:
    """Phase 90: another pack than pack 1 (`arcade.pack.PACKS`), as `build` does pack 1: 1 when an input fails its check (the PS2
    disc too), 2 when a course does not fit. `cars` goes to `pack.pack_set`; with the cars on, pack 2's four cars are read and
    converted (`cars.convert_cars`) after the courses and before anything is written: a car that does not convert stops the build
    (2, "build failed", naming the car and the object). `car` (--car, a name of `ps2.car.NAMES` but the F-1): the set's games start
    with that car (cars stage 2a, until CAR SELECT); refused (1, before anything is read) with --no-cars, on another pack, for a name
    that is no car, and for the F-1, which the normal set already offers. Every failure of the cars' conversion or installation
    (`cars.CarsError`) ends with `cars.NO_CARS`, the way to build the set without them. The report names each car's converted
    objects' digest and how the set's car is chosen (`cars.report_lines`). `link` goes to `pack.pack_set` (which installs the link
    layer on the standard build only), False with `tune`: a tuned set carries no link layer (design section 4). Linked play A1: a set
    with the link layer gets one more report line, its signature (`link.signature.text`), so two machines can compare theirs."""
    from vrtools.arcade import pack as packs
    from vrtools.convert.geometry import ConvertError
    from vrtools.ps2 import Ps2ReadError
    from vrtools.saturn.iso import IsoError
    plan = packs.PACKS[name]
    if name == "unified" and os.environ.get("VR_DELUXE_ROM"):       # vr-complete (M13): with the 32X ROM, its two courses too
        from vrtools import deluxe32x
        try:
            deluxe32x.load(os.environ["VR_DELUXE_ROM"])
            plan = packs.UNIFIED_DELUXE
        except (OSError, deluxe32x.DeluxeError) as e:
            print(f"note: the 32X ROM is not used: {e}")
            os.environ.pop("VR_DELUXE_ROM")
    with_cars = cars and name == packs.PS2.name
    fixed = None
    if car:                                             # the --car checks first: they need nothing read
        from vrtools.arcade.cars import car_index
        from vrtools.ps2.car import NAMES
        if not with_cars:
            print(f"problem: --car {car} needs the PS2 courses' set with the cars (not --no-cars)")
            return 1
        try:
            fixed = car_index(car)
        except ValueError as e:
            print(f"problem: {e}")
            return 1
        if fixed == 0:
            print(f"problem: --car {car}: the set built without --car already starts with the F-1 (CAR SELECT's first car, which "
                  f"the attract drives too); --car fixes one of the other four cars ({', '.join(NAMES[1:])})")
            return 1
    saturn_plans = [p for p in plan.slots if isinstance(p, CoursePlan)]
    report = check_inputs(roms, saturn, out, saturn_plans)
    lines = list(report.lines)
    ok = report.ok
    if not reads_ps2_disc(plan):
        pass                                                         # (vr-complete, M11: a pack with no course of the PS2 disc)
    elif ps2 is None:
        ok, lines = False, lines + ["problem: the PS2 courses' set needs the PS2 disc (--ps2 or $VR_PS2_DISC)"]
    else:
        problems, notes = packs.check_ps2(ps2, plan, cars=cars)
        ok, lines = ok and not problems, lines + [f"problem: {p}" for p in problems] + notes
    if not ok:
        print("\n".join(lines))
        print("not ready: fix the problems above")
        return 1
    if tune:
        tuned = {p.name: p for p in apply_tune(tune_plans(name), tune)}
        plan = dataclasses.replace(plan, slots=tuple(tuned.get(getattr(p, "name", None), p) for p in plan.slots))
    if os.environ.get("VR_BANK_SHIFT"):                              # vr-complete (M6b, a test: with VR_DATA_LONG=1): each PS2
        shift = int(os.environ["VR_BANK_SHIFT"])                     # course in the copy of its bank
        plan = dataclasses.replace(plan, slots=tuple(dataclasses.replace(p, bank=p.bank + shift) if isinstance(p, packs.Ps2Plan) else p
                                                     for p in plan.slots))
    from vrtools.arcade.cars import NO_CARS, CarsError
    arcade_cars = None
    cars_lines: list[str] = ["the cars: none (--no-cars: the v0.5 PS2 Tracks set)"] if name == packs.PS2.name and not cars else []
    rs = RomSet.from_zip(roms / "vr.zip")
    if plan.room:                                                    # vr-complete (M6b): the pack's own ROM room
        rs = rs.with_room(polygons=0x2000000 if "polygons" in plan.room else None, copro="copro" in plan.room,
                          program="program" in plan.room, data="data" in plan.room)
    if os.environ.get("VR_POLY_BYTES"):                              # (the tests' switches) a polygon ROM past the board's 16 MB
        rs = rs.with_room(polygons=int(os.environ["VR_POLY_BYTES"], 0))
    if os.environ.get("VR_TGP_LONG") == "1":                         # vr-complete (M6b): a TGP data ROM of 4 MB
        rs = rs.with_room(copro=True)
    if os.environ.get("VR_PROGRAM_LONG") == "1":                     # a program ROM of 2 MB (0x200000..0x3fffff)
        rs = rs.with_room(program=True)
    if os.environ.get("VR_DATA_LONG") == "1":                        # data banks 4 to 7
        rs = rs.with_room(data=True)
    from vrtools.arcade import shape
    blocks = int(os.environ["VR_BLOCKS_BASE"], 0) if os.environ.get("VR_BLOCKS_BASE") else plan.blocks_base   # (a test: with VR_PROGRAM_LONG=1)
    with shape.using(plan.entries, blocks_base=blocks):              # vr-complete (M6b): the pack's count of menu entries
        before = tgp_budget(rs)
        try:
            # vr-complete (a test switch): VR_STAGE_FILE keeps the set and the converted courses as they are after the
            # conversions, and a later run starts from that file. Use it only while the conversion code does not change.
            stage = Path(os.environ["VR_STAGE_FILE"]) if os.environ.get("VR_STAGE_FILE") else None
            if stage is not None and stage.is_file():
                import pickle
                patched, converted = pickle.loads(stage.read_bytes())
                print(f"progress: the conversions read from {stage}", flush=True)
            else:
                patched, converted = packs.build_pack(rs, plan, ps2, saturn_cue=saturn)
                if stage is not None:
                    import pickle
                    stage.write_bytes(pickle.dumps((patched, converted)))
            if with_cars:                               # the four cars converted before anything is written (cars stage 2a)
                from vrtools.arcade.cars import convert_cars
                from vrtools.ps2.disc import Ps2Disc
                arcade_cars = convert_cars(Ps2Disc(ps2), rs)              # the wheels as the user's set draws them
                from vrtools.arcade.cars import report_lines as cars_report   # stage 2b: the cockpits (CarsError before any write)
                cars_lines = cars_report(patched, arcade_cars, fixed)
            patched = packs.pack_set(patched, converted, plan, weather=weather, tunes=weather_tunes, cars=cars,
                                     arcade_cars=arcade_cars, fixed_car=fixed, link=link and not tune)
            car_lines = list(cars_lines)
            if plan.cars:                                            # vr-complete (M7): the PS2 cars, after each course writer
                from vrtools.arcade import cardir
                from vrtools.ps2.disc import Ps2Disc
                print("progress: adding the cars", flush=True)
                from vrtools.arcade.tencourse import _disc
                deluxe = None                                        # vr-complete (M13): the 32X ROM, for its Stock car
                if os.environ.get("VR_DELUXE_ROM"):
                    from vrtools import deluxe32x
                    try:
                        deluxe = deluxe32x.load(os.environ["VR_DELUXE_ROM"])
                    except (OSError, deluxe32x.DeluxeError) as e:
                        print(f"note: the 32X ROM is not used: {e}")
                patched, car_lines = cardir.install_cars(patched, Ps2Disc(ps2) if ps2 else None, _disc(saturn) if saturn is not None else None, deluxe)
            if plan.link_vote:                                       # vr-complete (M10): a linked race votes for the set's entries
                from vrtools.arcade import linkvote
                patched, vote_line = linkvote.install_link_vote(patched)
                car_lines = car_lines + [vote_line]
            if plan.more_cars and os.environ.get("VR_MORE_CARS", "1") != "0":   # vr-complete (more cars, step 1): room for 40
                from vrtools.arcade import morecars                                  # cars (VR_MORE_CARS=0: the arcade's layout,
                patched, more_line = morecars.install_more_cars(patched)            # for a test that compares the two)
                car_lines = car_lines + [more_line]
        except CarsError as e:                          # the cars' conversion or installation: the way out named, once
            print(f"build failed: {e}")
            print(NO_CARS)
            return 2
        except (PatchError, ConvertError, packs.PackError, Ps2ReadError, IsoError) as e:      # a course that does not fit, or the
            print(f"build failed: {e}")                                                     # disc's files not as this build reads
            return 2
        print("progress: writing the set", flush=True)
        patched.to_zip(out / "vr.zip", source=roms / "vr.zip")
        for extra in EXTRA_ZIPS:
            if (roms / extra).is_file():
                shutil.copy(roms / extra, out / extra)
        lines = [f"the {'PS2' if name == 'ps2' else name} courses' set (--pack {name}): a wheel of {plan.menu} entries, battery RAM "
                 f"tag {plan.magic.rstrip(bytes(1)).decode('ascii')!r}"] + report_lines(before, tgp_budget(patched), converted, list(plan.slots), poly_left=poly_budget(patched),
                                                directory=decode_directory(patched))
        lines += car_lines
        from vrtools.arcade.link import signature
        sig = signature.read(patched) if name == packs.PS2.name else None
        if sig is not None:                             # linked play A1: the set's signature, so two machines can compare theirs
            lines.append(signature.text(sig))
        lines.append(backdrop_line(write_backdrops(out, converted)))   # vr-complete (report 20)
        lines.append(run_line(out, name))
        (out / "build-report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 0


def backdrop_line(count: int) -> str:
    """vr-complete (report 20): the report's line on the band pictures (`tencourse.write_backdrops`)."""
    return f"backdrop pictures: {count} in {BACKDROP_FOLDER}/ (the runtime draws them in place of the tiles)"


def run_line(out: Path, pack: str = "saturn") -> str:
    """The report's `run:` line. Fix round 1, I3: a pack other than pack 1 runs with its own battery RAM folder (each pack's tag
    clears the other's memory at boot, and MAME's default folder is shared), so its line names `-nvram_directory <out>/nvram`;
    pack 1's line is as released. vr-complete (2026-12-04): a pack with ROM room past the board's sizes runs only in vr-native."""
    from vrtools.arcade import pack as packs
    if pack in packs.PACKS and packs.PACKS[pack].room:
        return "run: build/bin/vr-native (MAME does not run this set: it needs the extension files past the board's ROM sizes)"
    return f"run: mame vr -rompath {out}" + ("" if pack == "saturn" else f" -nvram_directory {Path(out) / 'nvram'}")


def run_smoke(out: Path, entry: int = 3, seconds: int = SMOKE_SECONDS) -> tuple[bool, str]:
    """Drive converted `entry` in MAME for `seconds` with the autoplay script and report whether the set loaded
    that entry (the collision log's course words: menu index, template) and rendered at the arcade rate (27–29
    display-list switches per 57 frames after the start). (True, "skipped ...") without `mame` on PATH."""
    from vrtools.arcade.select import WHEEL_FOR_ENTRY
    from vrtools.mame.runner import LUA_DIR, MameError, course_of, parse_rate, run_mame
    if shutil.which("mame") is None:
        return True, "smoke test skipped: mame is not on PATH (install MAME 0.289 and run `mame vr -rompath <out>` yourself)"
    plan = COURSES[entry - 3]
    wd = Path(out) / "smoke"
    shutil.rmtree(wd, ignore_errors=True)
    wd.mkdir(parents=True)
    try:
        run_mame(LUA_DIR / "autoplay.lua", seconds, wd, Path(out), env={
            "VR_COURSE": "0", "VR_WHEEL": str(WHEEL_FOR_ENTRY[entry]), "VR_COLLISION_LOG": str(wd / "c.txt"), "VR_RATE_LOG": str(wd / "rate.txt")},
            timeout=3 * seconds + 120)                      # MAME runs unthrottled (60 emulated s take ~15 s); a hung MAME is killed
    except MameError as e:
        return False, f"smoke test failed: {e}"
    loaded = course_of(wd / "c.txt") if (wd / "c.txt").exists() else None
    rates = [n for f, n in parse_rate(wd / "rate.txt") if f > 2000] if (wd / "rate.txt").exists() else []
    want = (entry, plan.template)
    if loaded != want:
        return False, f"smoke test failed: entry {entry} {plan.name} did not load (course words {loaded}, expected {want})"
    if not rates or min(rates) < 27 or max(rates) > 29:
        return False, f"smoke test failed: render rate {min(rates) if rates else '-'}–{max(rates) if rates else '-'} switches per 57 frames (expected 27–29)"
    return True, f"smoke test: entry {entry} {plan.name} loaded (course words {loaded}), render rate {min(rates)}–{max(rates)} switches per 57 frames in {seconds} s"


def _paths(args: argparse.Namespace, parser: argparse.ArgumentParser) -> tuple[Path, Path | None, Path]:
    roms = args.roms or config.rom_dir()
    saturn = args.saturn or config.saturn_cue()
    out = args.out or config._env_path("VR_OUT") or Path.cwd() / "out"
    ps2 = getattr(args, "pack", "saturn") in ("ps2", "deluxe-test", "custom", "arcade32x")   # these sets read no Saturn disc
    missing = [n for n, v in (("--roms (VR_ROMDIR)", roms),) + ((("--saturn (VR_SATURN_CUE)", saturn),) if not ps2 else ())
               if v is None]
    if missing:
        parser.error("missing " + ", ".join(missing))
    if getattr(args, "pack", "saturn") == "custom" and args.saturn:   # vr-complete (batch 8): the Saturn disc for the cars only
        return Path(roms).resolve(), Path(args.saturn).resolve(), Path(out).resolve()
    return (Path(roms).resolve(), Path(saturn).resolve() if saturn is not None and not ps2 else None,
            Path(out).resolve())   # MAME runs in a work directory: a relative rompath would not resolve


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vrtools", description="Virtua Racing Extended: the Saturn courses (or, with --pack ps2, the PS2 courses) "
                                                         "in the Model 1 arcade ROM set (stock MAME 0.289).")
    sub = p.add_subparsers(dest="command", required=True)
    for name, help_ in (("check", "verify the inputs of a set: the ROM set, the Saturn disc (the Saturn courses' set) or the "
                                  "PS2 disc (the PS2 courses' set), and the output directory"),
                        ("build", "build a set from your own vr.zip: the Saturn courses' set (with your Saturn disc, the "
                                  "default) or the PS2 courses' set (--pack ps2, with your PS2 disc)")):
        s = sub.add_parser(name, help=help_)
        s.add_argument("--roms", type=Path, help="directory with vr.zip, model1io.zip, m1comm.zip (default: $VR_ROMDIR)")
        s.add_argument("--saturn", type=Path, help="the Saturn courses' set only: the Saturn 'Virtua Racing (Europe).cue', its "
                                                   ".bin beside it (default: $VR_SATURN_CUE)")
        s.add_argument("--custom", type=Path, help="the custom pack only (--pack custom): the folder with the custom tracks, a "
                                                   "folder for each track (docs/CUSTOM-TRACKS.md)")
        s.add_argument("--pack", choices=("saturn", "ps2", "mixed", "unified", "deluxe-test", "custom", "arcade32x", "saturn-room"), default="saturn",
                       help="which set: saturn (the Saturn courses' set, the default) or ps2 (the PS2 courses' set: Island, "
                            "Mountain and Beltway with the arcade's three; needs --ps2, not --saturn)")
        s.add_argument("--ps2", type=Path, help="the PS2 courses' set only: the PS2 disc 'Sega Ages 2500 Series Vol. 8: Virtua "
                                                "Racing FlatOut' (Japan): its .cue (the .bin beside it), the .bin, or a "
                                                "plain .iso (default: $VR_PS2_DISC)")
        s.add_argument("--out", type=Path, help="output directory for the built set (default: $VR_OUT or ./out)")
        s.add_argument("--deluxe", type=Path, help="the unified, custom and arcade32x packs: the 32X ROM 'Virtua Racing Deluxe "
                       "(Japan).32x' (or USA), for its Stock car and its Prototype, and for Highland and Sand Park in the unified and "
                       "arcade32x packs (default: $VR_DELUXE_ROM; the arcade32x pack needs it)")
        if name == "build":
            s.add_argument("--tune", action="append", default=[], metavar="COURSE:KEY=VALUE,...",
                           help='per-course knobs, e.g. "AMAZON FALLS:pace=0.9,laps=4" (keys: laps 1..7, time_factor, pace)')
            s.add_argument("--smoke", action="store_true", help="the Saturn courses' set only: after the build, drive the first converted course in MAME (headless, 60 emulated seconds) to prove the set loads and renders")
            s.add_argument("--no-weather", action="store_true",
                           help="build without the COURSE WEATHER screen (the set as before the weather feature, for comparisons)")
            s.add_argument("--no-cars", action="store_true",
                           help="the PS2 courses' set only: build without the PS2's four other cars (the v0.5 PS2 Tracks set, "
                                "for comparisons)")
            s.add_argument("--no-link", action="store_true",
                           help="the PS2 courses' set only: build without the linked-play layer (the v0.6.1 PS2 Tracks set, for "
                                "comparisons; it plays linked as v0.6.1 does)")
            s.add_argument("--car", metavar="NAME",
                           help="the PS2 courses' set only: every game starts with this car (\"F-1 70'S\", PROTOTYPE, COUPE, "
                                "CLASSIC; a test option: such a set has no CAR SELECT screen); the attract stays on the F-1. The F-1 "
                                "is refused: the set built without --car already starts with it")
            s.add_argument("--seconds", type=int, default=SMOKE_SECONDS,
                           help=f"length of the smoke test in emulated seconds (default {SMOKE_SECONDS}, at least {SMOKE_MIN_SECONDS}: the race starts about 28 s in)")
    s = sub.add_parser("link", help="linked play (the PS2 courses' set): prepare two to four cabinets, each MAME on its own "
                                    "computer, from one built set; or put a folder back to one-cabinet play (--off)")
    s.add_argument("--set", type=Path, required=True, help="the built set's folder (the --out of the build), copied to every "
                                                           "cabinet: every computer must run a copy of this one set")
    s.add_argument("--cabinet", action="append", default=[], metavar="HOST[:PORT][,SYSTEM[,FOLDER]]",
                   help="a cabinet, two to four times, the first the master: HOST that computer's address on the local network, "
                        "PORT the port its MAME listens on (default 15112, MAME's own), SYSTEM windows, macos or linux (default: "
                        "this machine's), FOLDER that player's own set folder, prepared in place (its best times kept; default: "
                        "a copy of --set under --out/cabinet<n>)")
    s.add_argument("--out", type=Path, help="where the copies go (default: <set>-linked beside the set)")
    s.add_argument("--mame", default="mame", help="the MAME every cabinet's start file runs (default: mame, found on the PATH "
                                                   "of each computer); written into every start file, so leave it out for a "
                                                   "group of different systems and edit the one start file that needs it")
    s.add_argument("--off", nargs="*", type=Path, metavar="FOLDER",
                   help="write LINK ID NO LINK back into these folders (default: --set) for one-cabinet play")
    return p


def link(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """`vrtools link`: the folders prepared and every cabinet's line printed (`session.prepare`), or put back (`session.unlink`);
    0 done, 1 refused (the problem printed, nothing written)."""
    from vrtools.arcade.link import signature
    from vrtools.mame import ring, session
    if args.off is not None and args.cabinet:
        parser.error("--off and --cabinet: one or the other")
    if args.off is None and not session.MIN_CABINETS <= len(args.cabinet) <= ring.MAX_CABINETS:
        parser.error(f"--cabinet: two to four cabinets ({session.MIN_CABINETS}..{ring.MAX_CABINETS}), {len(args.cabinet)} given")
    try:
        if args.off is not None:
            folders = args.off or [args.set]
            session.unlink(args.set, folders)
            for folder in folders:
                print(f"{folder}: LINK ID NO LINK (one-cabinet play)")
            return 0
        cabs = [session.parse_cabinet(c) for c in args.cabinet]
        whole = args.set.resolve()                                  # `--set .` puts the copies beside the set, not in it
        out = args.out or whole.parent / f"{whole.name}-linked"
        folders = session.prepare(args.set, cabs, out, mame=args.mame)
    except (session.SessionError, ring.RingError, OSError) as e:
        print(f"problem: {e}")
        return 1
    sig = signature.read(RomSet.from_zip(args.set / "vr.zip", verify=False))
    print(signature.text(sig) if sig is not None else
          "this set has no link layer (built with --no-link, --no-cars, --no-weather, --car or --tune): its cabinets race the "
          "arcade's own linked game")
    colours = session.colours(folders)
    for k, (cab, folder) in enumerate(zip(cabs, folders)):
        name, _ = session.start_file(k, cabs, mame=args.mame)
        system = cab.system or session.this_system()
        print(f"cabinet {k + 1} of {len(cabs)}, {'MASTER' if k == 0 else 'SLAVE'}, {cab.host}:{cab.port}, {system}, "
              f"car colour {session.colour_name(colours[k])}: {folder / name}")
        print(f"  {session.line(session.start_command(folder), system)}")
    for c, ks in session.shared_colours(colours):
        print(f"warning: cabinets {', '.join(map(str, ks[:-1]))} and {ks[-1]} share the car colour {session.colour_name(c)}: their "
              "players' cars look the same. A settings file that already existed keeps its colour (an earlier version's folder "
              "keeps red): change CAR COLOR in the game's test menu (GAME ASSIGNMENTS) on all but one of them.")
    print("Copy each folder to its computer and start its file there. Every computer must run a copy of this one set: the "
          "signature above is the one in the set's build-report.txt.")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):          # a console or a pipe whose encoding lacks a character of a message
        if hasattr(stream, "reconfigure"):            # (Windows' legacy code pages) prints "?" for it instead of raising
            stream.reconfigure(errors="replace")
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "link":
        return link(args, parser)
    if getattr(args, "deluxe", None):                          # vr-complete (M13): the car step of the build reads it
        os.environ["VR_DELUXE_ROM"] = str(args.deluxe)
    if getattr(args, "pack", "saturn") == "custom":             # vr-complete (M11): the plan comes from the folder of tracks
        from vrtools.arcade import pack as packs
        if not args.custom:
            parser.error("--pack custom needs --custom FOLDER, the folder with the custom tracks")
        try:
            packs.PACKS["custom"] = packs.custom_pack(args.custom)
            # vr-complete (batch 8): with a disc or the 32X ROM, the custom pack gets the cars of the pack with all courses
            if getattr(args, "ps2", None) or getattr(args, "saturn", None) or os.environ.get("VR_DELUXE_ROM"):
                from dataclasses import replace
                packs.PACKS["custom"] = replace(packs.PACKS["custom"], cars=True)
        except packs.PackError as e:
            print(f"build failed: {e}")                         # (as each other reason of a build that cannot start)
            return 2
    if getattr(args, "pack", "saturn") == "arcade32x" and not os.environ.get("VR_DELUXE_ROM"):   # vr-complete (issue 3)
        parser.error("--pack arcade32x needs the 32X ROM (--deluxe FILE or $VR_DELUXE_ROM)")
    roms, saturn, out = _paths(args, parser)
    if args.command == "check" and args.pack != "saturn":
        from vrtools.arcade import pack as packs
        from vrtools.ps2.disc import ps2_disc
        plan = packs.PACKS[args.pack]
        report = check_inputs(roms, saturn, out, [p for p in plan.slots if isinstance(p, CoursePlan)])
        problems, notes = check_deluxe(plan)
        if reads_ps2_disc(plan):                                     # (GitHub issue 16: the arcade32x set has no course of the disc)
            ps2 = args.ps2 or ps2_disc()
            more, read = packs.check_ps2(ps2, plan) if ps2 else (["the PS2 courses' set needs the PS2 disc (--ps2 or $VR_PS2_DISC)"], [])
            problems, notes = problems + more, notes + read
        print("\n".join(report.lines + [f"problem: {p}" for p in problems] + notes))
        ok = report.ok and not problems
        print("ok: ready to build" if ok else "not ready: fix the problems above")
        return 0 if ok else 1
    if args.command == "check":
        report = check_inputs(roms, saturn, out)
        print("\n".join(report.lines))
        print("ok: ready to build" if report.ok else "not ready: fix the problems above")
        return 0 if report.ok else 1
    try:
        tune = parse_tune(args.tune)
        apply_tune(tune_plans(args.pack), tune)
    except ValueError as e:
        parser.error(str(e))
    if args.seconds < SMOKE_MIN_SECONDS:
        parser.error(f"--seconds {args.seconds}: at least {SMOKE_MIN_SECONDS} (the race starts about 28 s in; 0 would run MAME without end)")
    from vrtools.arcade import pack as packs
    if args.pack != "saturn" and args.saturn and not any(isinstance(p, CoursePlan) for p in packs.PACKS[args.pack].slots):
        print(f"note: --saturn is not read for the {args.pack} pack (it holds no Saturn course)")
    if args.pack == "saturn" and args.car:
        parser.error("--car is the PS2 courses' set's (--pack ps2): the Saturn courses' set has no other cars")
    if args.pack == "saturn" and args.no_cars:
        print("note: --no-cars is read only for the PS2 courses' set (the Saturn courses' set has no other cars)")
    if args.pack == "saturn" and args.no_link:
        print("note: --no-link is read only for the PS2 courses' set (the Saturn courses' set has no linked-play layer yet)")
    if args.pack != "saturn" and args.smoke:
        parser.error("--smoke drives the Saturn courses' set's first course; drive the PS2 courses' set with the project's run scripts")
    from vrtools.ps2.disc import ps2_disc
    return build(roms, saturn, out, tune, smoke=args.smoke, seconds=args.seconds, weather=not args.no_weather, pack=args.pack,
                 ps2=(args.ps2 or ps2_disc()) if args.pack not in ("saturn", "saturn-room") else None, cars=not args.no_cars, car=args.car,
                 link=not args.no_link)


if __name__ == "__main__":
    raise SystemExit(main())
