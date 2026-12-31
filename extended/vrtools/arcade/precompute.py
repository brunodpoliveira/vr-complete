"""vr-complete (docs/ROADMAP.md, M4): a course's heavy steps, made ahead in a process per course.

One course's conversion spends nearly all its time in two steps that read nothing but the course's own files and the arcade's
unchanged tables: the collision (`convert.collision.saturn_collision`, about 87 %) and the backdrop (`convert.backdrop.
convert_panorama`, about 10 %). `precompute` runs them for every planned course at once, in as many processes as the machine has
processors, and leaves the results in `tencourse.PRECOMPUTED`; `tencourse.convert_course` then installs the courses one after the
other as before, taking each course's results from there. The set built is the same, byte for byte: the steps and their arguments
are the build's own.

A result is also kept in a cache folder ($VR_BUILD_CACHE) under a key made of the converter's code, the course's plan and the
course's own file, so that a build stopped half-way does not start from nothing. The converter's code is the source of the
modules that the heavy steps import (CONVERSION_MODULES and `source_closure`), not of the whole builder.

Environment: VR_BUILD_JOBS (the processes at a time; 1: everything in this process, as before), VR_BUILD_CACHE (the folder).
Lines starting with "progress: " on the standard output tell a program that started the build how far it is.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

MAX_JOBS = 8                 # a process holds about 300 MB: eight are 2.4 GB


class Heavy(NamedTuple):
    collision: tuple         # saturn_collision's (col, cells), for tencourse.course_collision(precomputed=)
    backdrop: tuple | None   # backdrop_for's (panorama, report); None: the plan has no backdrop


def progress(text: str) -> None:
    print(f"progress: {text}", flush=True)


def jobs_for(n: int) -> int:
    """The processes to use for `n` courses: VR_BUILD_JOBS, else the machine's processors, at most MAX_JOBS and `n`."""
    try:
        wanted = int(os.environ.get("VR_BUILD_JOBS", "") or 0)
    except ValueError:
        wanted = 0
    return max(1, min(wanted or (os.cpu_count() or 1), MAX_JOBS, n))


# The modules that the heavy steps run (heavy_saturn and its imports). The cache key hashes only these modules and the vrtools
# modules that they import, so that a change to another part of the builder keeps the converted courses.
CONVERSION_MODULES = ("vrtools.arcade.precompute", "vrtools.arcade.tencourse", "vrtools.convert.geometry")


def source_closure(root: Path, modules) -> list[Path]:
    """The source files of `modules` (dotted vrtools names) and of each vrtools module that they import, directly or through
    another module, in path order. The scan reads all import statements of a file, also an import inside a function. The
    __init__.py of each parent package is in the list too, because Python runs it on the import."""
    import ast
    top = root.name

    def file_of(name: str) -> Path | None:
        parts = name.split(".")[1:]
        if not parts:
            return root / "__init__.py" if (root / "__init__.py").is_file() else None
        for f in (root.joinpath(*parts).with_suffix(".py"), root.joinpath(*parts, "__init__.py")):
            if f.is_file():
                return f
        return None

    def imported(f: Path, name: str):
        package = name if f.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(f.read_bytes(), str(f))):
            if isinstance(node, ast.Import):
                yield from (a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    keep = package.split(".")[:len(package.split(".")) - node.level + 1]
                    base = ".".join(keep + ([node.module] if node.module else []))
                yield base
                yield from (f"{base}.{a.name}" for a in node.names)    # "from package import module"

    seen: dict[str, Path] = {}
    todo = list(modules)
    while todo:
        name = todo.pop()
        if name != top and not name.startswith(top + "."):
            continue
        parts = name.split(".")
        for i in range(1, len(parts) + 1):
            sub = ".".join(parts[:i])
            f = file_of(sub)
            if f is not None and sub not in seen:
                seen[sub] = f
                todo.extend(imported(f, sub))
    return sorted(set(seen.values()))


def code_id(modules=CONVERSION_MODULES) -> str:
    """What identifies the converter's code: the contents of the source files of `modules` and of the modules they import
    (`source_closure`; None: all source files) where they are on disk (a source tree), else its version and numpy's (a
    packed build, which is made from one version of the code)."""
    import numpy
    import vrtools
    root = Path(vrtools.__file__).resolve().parent
    if not root.is_dir():
        files = []
    elif modules is None:
        files = sorted(root.rglob("*.py"))
    else:
        files = source_closure(root, modules)
    h = hashlib.sha256(numpy.__version__.encode())
    if files:
        for f in files:
            h.update(str(f.relative_to(root)).encode() + b"\0" + f.read_bytes())
    else:
        from importlib.metadata import PackageNotFoundError, version
        try:
            h.update(version("vrtools").encode())
        except PackageNotFoundError:
            h.update(b"vrtools 0.5.0 (vr-complete M4)")
    return h.hexdigest()


def cache_file(cache: Path | None, kind: str, code: str, plan, source: bytes, rom: bytes = b"") -> Path | None:
    """The cache file of one course: its key holds the code, the plan, the course file and `rom` (`rom_digest` of the arcade set,
    which `course_placement` and `backdrop_for` read: the review of pull request 11)."""
    if cache is None:
        return None
    key = hashlib.sha256(b"\0".join((kind.encode(), code.encode(), repr(plan).encode(), hashlib.sha256(source).digest(),
                                      rom))).hexdigest()
    return cache / f"{kind}-{key[:32]}.pickle"


def load_cached(path: Path | None):
    if path is None or not path.is_file():
        return None
    try:
        with path.open("rb") as f:
            return pickle.load(f)
    except Exception:                                    # a cache file cut short by a stopped build: made again
        return None


def save_cached(path: Path | None, value) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with tmp.open("wb") as f:
            pickle.dump(value, f, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(path)
    except Exception:                                    # (no room, or a value that cannot be pickled) no cache: the build
        try:                                             # itself is unaffected
            path.with_suffix(".tmp").unlink(missing_ok=True)
        except OSError:
            pass


def rom_digest(rs) -> bytes:
    """A hash of each field of the set `rs` (a RomSet): its ROM bytes as they are at this step of the build. None: no set."""
    import dataclasses
    if rs is None:
        return b""
    h = hashlib.sha256()
    for f in dataclasses.fields(rs):
        value = getattr(rs, f.name)
        h.update(f.name.encode() + b"\0")
        h.update(bytes(value) if isinstance(value, (bytes, bytearray)) else repr(value).encode())
        h.update(b"\0\0")
    return h.digest()


_CODE_IDS: dict = {}                                     # modules -> code_id, once a process (the source does not change in a build)


def cached_step(kind: str, modules, rs, inputs, make):
    """`make()`, kept in $VR_BUILD_CACHE (fix 3 of the test speed: the heavy steps of a PS2 course). The key is the code of
    `modules` and of the modules they import, the set `rs` as it is now (`rom_digest`) and the pickled `inputs`, which must hold
    all else that `make` reads. Without the cache folder, or when the inputs cannot be pickled, it is `make()` alone."""
    root = os.environ.get("VR_BUILD_CACHE")
    if not root:
        return make()
    try:
        if modules not in _CODE_IDS:
            _CODE_IDS[modules] = code_id(modules)
        data = pickle.dumps(inputs, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:                                    # (an input that cannot be pickled: no cache for this step)
        return make()
    key = hashlib.sha256(b"\0".join((kind.encode(), _CODE_IDS[modules].encode(), rom_digest(rs),
                                     hashlib.sha256(data).digest()))).hexdigest()
    path = Path(root) / f"{kind}-{key[:32]}.pickle"
    got = load_cached(path)
    if isinstance(got, tuple) and len(got) == 1:
        return got[0]
    value = make()
    save_cached(path, (value,))
    return value


_RS = None                                               # a worker's own copy of the arcade set


def _start_worker(rs) -> None:
    global _RS
    _RS = rs


def heavy_saturn(rs, saturn_cue: Path, plan) -> Heavy:
    """The heavy steps of `plan`'s Saturn course, with `tencourse.convert_course`'s own calls and arguments."""
    from vrtools.arcade import tencourse as tc
    from vrtools.convert.geometry import placed
    sat = tc.load_saturn_course(saturn_cue, plan.path)
    pl = tc.course_placement(rs, sat, plan.template, min_coverage=plan.min_coverage, flag_start=plan.flag_start)
    with placed(pl.angle, pl.tx, pl.tz):
        cc = tc.course_collision(sat, pl, plan.template, min_coverage=plan.min_coverage, banking=plan.banking, camber=plan.camber,
                                 lane_points=plan.lane_points)
        backdrop = None
        if plan.backdrop:
            backdrop = tc.backdrop_for(rs, plan.bank, tc.load_saturn_backdrop(saturn_cue, plan.name),
                                       tc.column_offset_for(cc.sat, plan.min_coverage, plan.backdrop_align))
    return Heavy((cc.col, cc.cells), backdrop)


def _saturn_job(saturn_cue: str, plan) -> tuple[str, bytes]:
    # (pickled here: a result that cannot be pickled fails in the worker, with its course's name, not in the pool's pipe)
    return plan.name, pickle.dumps(heavy_saturn(_RS, Path(saturn_cue), plan), protocol=pickle.HIGHEST_PROTOCOL)


def precompute(rs, saturn_cue: Path, plans: list) -> None:
    """Fill `tencourse.PRECOMPUTED` for the Saturn courses of `plans`. A course whose steps fail here is left out: the build
    then converts it in its own process as before, and reports the failure where it always did."""
    from vrtools.arcade import tencourse as tc
    tc.PRECOMPUTED.clear()
    plans = [p for p in plans if getattr(p, "path", None)]
    if not plans:
        return
    cache = Path(os.environ["VR_BUILD_CACHE"]) if os.environ.get("VR_BUILD_CACHE") else None
    code = code_id() if cache else ""
    rom = rom_digest(rs) if cache else b""
    todo = []
    for p in plans:
        path = cache_file(cache, "saturn", code, p, tc._disc(saturn_cue).read(f"VRSRCDIR/TRACKS00/{p.path}"), rom) if cache else None
        got = load_cached(path)
        if isinstance(got, Heavy):
            tc.PRECOMPUTED[p.name] = got
        else:
            todo.append((p, path))
    done = len(plans) - len(todo)
    if done:
        progress(f"{done} of {len(plans)} courses converted (kept from an earlier build)")
    jobs = jobs_for(len(todo))
    if not todo or jobs == 1 and cache is None:
        return                                           # one process and no cache: the build converts each course itself
    progress(f"converting {len(todo)} courses, {jobs} at a time")
    if jobs == 1:
        for p, path in todo:
            tc.PRECOMPUTED[p.name] = heavy = heavy_saturn(rs, saturn_cue, p)
            save_cached(path, heavy)
            done += 1
            progress(f"{done} of {len(plans)} courses converted ({p.name})")
        return
    import multiprocessing
    with ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"),
                             initializer=_start_worker, initargs=(rs,)) as pool:
        futures = {pool.submit(_saturn_job, str(saturn_cue), p): (p, path) for p, path in todo}
        for future in as_completed(futures):
            p, path = futures[future]
            try:
                name, blob = future.result()
                tc.PRECOMPUTED[name] = heavy = pickle.loads(blob)
                save_cached(path, heavy)
                done += 1
                progress(f"{done} of {len(plans)} courses converted ({p.name})")
            except Exception as e:                       # left to the build's own conversion, which reports it properly
                print(f"note: {p.name} was not converted ahead ({type(e).__name__}: {e}); the build converts it itself", file=sys.stderr, flush=True)


def _deluxe_job(rom: str, plan) -> bytes:
    # (the course and its steps in one pickle: they share objects. `height` is a function, which pickle cannot keep)
    from vrtools import deluxe32x
    from vrtools.arcade import ps2entry
    course = deluxe32x.course_source(deluxe32x.load(rom), plan.source)
    heavy = ps2entry.heavy_steps(_RS, course, plan, ps2entry.course_frame(_RS, course, plan))
    heavy.conv.height = None
    return pickle.dumps((course, heavy), protocol=pickle.HIGHEST_PROTOCOL)


def precompute_deluxe(rs, rom: str, plans: list) -> dict:
    """vr-complete (GitHub issue 16): {plan name: (course, ps2entry.HeavyPs2)} for the 32X courses of `plans`, a process for each.
    With one process or one course it is empty, and the build converts each course itself. It also does so for a course whose
    steps fail here, and then reports the failure where it always did."""
    jobs = jobs_for(len(plans))
    if jobs < 2:
        return {}
    import multiprocessing
    progress(f"converting {len(plans)} courses, {jobs} at a time")
    made: dict = {}
    with ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"),
                             initializer=_start_worker, initargs=(rs,)) as pool:
        futures = {pool.submit(_deluxe_job, rom, p): p for p in plans}
        for future in as_completed(futures):
            p = futures[future]
            try:
                made[p.name] = pickle.loads(future.result())
                progress(f"{len(made)} of {len(plans)} courses converted ({p.name})")
            except Exception as e:                       # left to the build's own conversion, which reports it properly
                print(f"note: {p.name} was not converted ahead ({type(e).__name__}: {e}); the build converts it itself", file=sys.stderr, flush=True)
    return made
