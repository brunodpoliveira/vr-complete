"""The build of the 32X courses with more than one process, and the empty end of the TGP ROM (GitHub issue 16). No game data."""
import pickle
import random
from types import SimpleNamespace

import pytest

from vrtools.arcade import pack as packs
from vrtools.arcade import precompute
from vrtools.arcade.romset import COPRO_BOARD_BYTES, EXTENSION_TGP, RomSet

PLANS = [p for p in packs.ARCADE32X.slots if isinstance(p, packs.DeluxePlan)]


class _Pool:
    """A pool that runs each job in this process."""
    def __init__(self, **options):
        self.workers = options["max_workers"]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, job, *a):
        from concurrent.futures import Future
        f = Future()
        try:
            f.set_result(job(*a))
        except Exception as e:
            f.set_exception(e)
        return f


def test_one_process_leaves_the_courses_to_the_build(monkeypatch):
    monkeypatch.setenv("VR_BUILD_JOBS", "1")
    monkeypatch.setattr(precompute, "ProcessPoolExecutor", None)
    assert precompute.precompute_deluxe(None, "rom", PLANS) == {}


def test_a_pack_with_no_32x_course_starts_no_process(monkeypatch):
    monkeypatch.setenv("VR_BUILD_JOBS", "4")
    monkeypatch.setattr(precompute, "ProcessPoolExecutor", None)
    assert precompute.precompute_deluxe(None, "rom", []) == {}


def test_a_course_that_fails_ahead_is_left_to_the_build(monkeypatch, capsys):
    def job(rom, plan):
        if plan.name == "HIGHLAND":
            raise ValueError("a bad course")
        return pickle.dumps((rom, plan.name))
    monkeypatch.setenv("VR_BUILD_JOBS", "2")
    monkeypatch.setattr(precompute, "ProcessPoolExecutor", _Pool)
    monkeypatch.setattr(precompute, "_deluxe_job", job)
    assert precompute.precompute_deluxe(None, "rom", PLANS) == {"SAND PARK": ("rom", "SAND PARK")}
    assert "HIGHLAND was not converted ahead" in capsys.readouterr().err


@pytest.mark.parametrize("frame, runs", [("the frame", 0), ("another frame", 1)])
def test_the_steps_made_ahead_are_used_only_for_the_same_frame(monkeypatch, frame, runs):
    from vrtools.arcade import ps2entry

    class Stop(Exception):
        pass

    count = []

    def stop(sections):
        raise Stop
    made = ps2entry.HeavyPs2("the frame", SimpleNamespace(sections=[]), None, None, ())
    monkeypatch.setattr(ps2entry, "course_frame", lambda *a: frame)
    monkeypatch.setattr(ps2entry, "heavy_steps", lambda *a: count.append(1) or made)
    monkeypatch.setattr(ps2entry.PC, "height_fn", stop)
    with pytest.raises(Stop):
        ps2entry.convert_ps2_course(None, None, PLANS[0], 3, None, ahead=made)
    assert len(count) == runs


def test_the_empty_end_of_the_tgp_rom_goes_in_whole_words():
    import dataclasses
    empty = {f.name: b"" for f in dataclasses.fields(RomSet)}
    rng = random.Random(16)
    for _ in range(300):
        tail = bytes(rng.choice((0, 7, 255, 255)) for _ in range(4 * rng.randrange(6))) + b"\xff" * 4 * rng.randrange(5)
        want = tail
        while want.endswith(b"\xff\xff\xff\xff"):
            want = want[:-4]
        files = RomSet(**{**empty, "copro_data": bytes(COPRO_BOARD_BYTES) + tail}).to_files()
        assert files.get(EXTENSION_TGP, b"") == want
