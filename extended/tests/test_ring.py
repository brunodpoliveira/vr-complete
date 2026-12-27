"""Linked play, stage A0: the ring's settings file, its command arguments and the MAME slots it takes (vrtools/mame/ring.py,
runner.slots). No MAME, no ROM: the settings file and its table are synthetic (nothing of the game), the MAME a stand-in process
that sleeps. Runs in the public CI on the three systems."""
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from vrtools.mame import ring, runner
from vrtools.mame.ring import LINK_ID_CELL, MASTER, SETTINGS_FILE, SLAVE, RingError

_RNG = random.Random(7)
TABLE = tuple(_RNG.randrange(0x10000) for _ in range(256))      # a synthetic table: any 256 halfwords will do


def _settings(nvram: Path, cells: bytearray) -> Path:
    """A settings file holding `cells` (the game's order) with the checksum written, as MAME saves it (the words swapped)."""
    cells[8:10] = ring.checksum(bytes(cells), TABLE).to_bytes(2, "little")
    path = nvram / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(cells[i ^ 1] for i in range(len(cells))))
    return path


def _cells() -> bytearray:
    rng = random.Random(11)
    return bytearray(rng.randrange(256) for _ in range(0x80))


def test_a_link_id_is_written_with_its_checksum_and_the_file_kept(tmp_path):
    path = _settings(tmp_path, _cells())
    before = path.read_bytes()
    old = ring.read_settings(tmp_path)
    ring.write_settings(tmp_path, {LINK_ID_CELL: SLAVE}, TABLE)
    cells = ring.read_settings(tmp_path)
    assert cells[LINK_ID_CELL] == SLAVE
    assert set(i for i in range(0x80) if cells[i] != old[i]) - {8, 9} == {LINK_ID_CELL}
    assert ring.checksum(bytes(cells), TABLE) == int.from_bytes(cells[8:10], "little")
    assert (path.parent / "ioboard_eeprom.before-link").read_bytes() == before
    ring.write_settings(tmp_path, {LINK_ID_CELL: MASTER}, TABLE)               # kept once: the first file stays the one kept
    assert ring.read_settings(tmp_path)[LINK_ID_CELL] == MASTER
    assert (path.parent / "ioboard_eeprom.before-link").read_bytes() == before


def test_a_file_with_another_checksum_is_refused_untouched(tmp_path):
    path = _settings(tmp_path, _cells())
    raw = bytearray(path.read_bytes())
    raw[8 ^ 1] ^= 0x5A                                                          # the checksum's low byte no longer the file's
    path.write_bytes(bytes(raw))
    with pytest.raises(RingError):
        ring.write_settings(tmp_path, {LINK_ID_CELL: SLAVE}, TABLE)
    assert path.read_bytes() == bytes(raw)
    assert not (path.parent / "ioboard_eeprom.before-link").exists()


def test_the_ring_arguments_point_each_cabinet_at_the_next():
    hosts, ports = ["10.0.0.1", "10.0.0.2", "10.0.0.3"], [47101, 47102, 47103]
    for k in range(3):
        j = (k + 1) % 3
        assert ring.ring_args(k, hosts, ports) == ["-comm_localhost", hosts[k], "-comm_localport", str(ports[k]), "-comm_remotehost",
                                                   hosts[j], "-comm_remoteport", str(ports[j]), "-comm_framesync"]
    with pytest.raises(RingError):
        ring.ring_args(0, ["127.0.0.1"] * 5, list(range(47100, 47105)))


SLEEPER = [sys.executable, "-c", "import time; time.sleep(0.4)"]


class StandIns:
    """The ring's MAME replaced (subprocess.Popen): each start runs `script(cwd)` (a Python command line; the sleeper by default)
    as a real process; `alive` names the work directories (`<ring>/<cabinet>`) of those not yet seen ended, `together` every set of
    them alive at a start."""

    def __init__(self, monkeypatch, root: Path, script=lambda cwd: SLEEPER):
        self.lock, self.alive, self.together, self.peak, self.started = threading.Lock(), set(), [], 0, []
        real_popen, outer = subprocess.Popen, self

        class StandIn:
            def __init__(self, cmd, **kw):
                self.name = Path(kw["cwd"]).relative_to(root).as_posix()
                self.p = real_popen(script(Path(kw["cwd"])), cwd=kw["cwd"])
                with outer.lock:
                    outer.alive.add(self.name)
                    outer.together.append(set(outer.alive))
                    outer.peak = max(outer.peak, len(outer.alive))
                    outer.started.append(self)
                self.pid, self.args, self.returncode, self._ended = self.p.pid, cmd, None, False

            def _end(self, r):
                if r is not None and not self._ended:
                    with outer.lock:
                        self._ended, self.returncode = True, r
                        outer.alive.discard(self.name)
                return r

            def poll(self):
                return self._end(self.p.poll())

            def wait(self, timeout=None):
                return self._end(self.p.wait(timeout=timeout))

            def kill(self):
                self.p.kill()
        monkeypatch.setattr(subprocess, "Popen", StandIn)


def _instances(root: Path, name: str, n: int):
    out = []
    for k in range(n):
        wd = root / name / f"i{k}"
        _settings(wd / "nvram", _cells())
        out.append(ring.Instance(root, wd, root / "s.lua", {}, MASTER if k == 0 else SLAVE, {}))
    return out


def test_rings_and_single_runs_share_the_slots(tmp_path, monkeypatch):
    """VR_MAME_JOBS=4: a ring of 4, two rings of 3 and six single runs started together in threads; MAME is a stand-in process
    that sleeps (the ring's Popen and run_mame's subprocess.run both start it); never more than 4 alive, and the ring of 4 had its
    4 alive together."""
    stand = StandIns(monkeypatch, tmp_path)

    def single(cmd, cwd, env, capture_output, text, timeout):
        name = Path(cwd).relative_to(tmp_path).as_posix()
        with stand.lock:
            stand.alive.add(name)
            stand.together.append(set(stand.alive))
            stand.peak = max(stand.peak, len(stand.alive))
        try:
            time.sleep(0.4)
        finally:
            with stand.lock:
                stand.alive.discard(name)
        return subprocess.CompletedProcess(cmd, 0, "Average speed: 100%", "")
    monkeypatch.setattr(subprocess, "run", single)
    monkeypatch.setattr(ring, "_table", lambda rom_dir: TABLE)
    monkeypatch.setenv("VR_MAME_JOBS", "4")
    jobs = [lambda: ring.run_ring(_instances(tmp_path, "four", 4), 1, timeout=60)]
    jobs += [lambda n=n: ring.run_ring(_instances(tmp_path, n, 3), 1, timeout=60) for n in ("three_a", "three_b")]
    jobs += [lambda k=k: runner.run_mame(runner.LUA_DIR / "autoplay.lua", 1, tmp_path / "single" / str(k), tmp_path) for k in range(6)]
    with ThreadPoolExecutor(len(jobs)) as ex:
        for f in [ex.submit(j) for j in jobs]:
            f.result()
    assert stand.peak == 4, stand.peak
    assert {f"four/i{k}" for k in range(4)} in stand.together, "the ring of 4 never had its four alive together"


def test_a_ring_that_runs_late_is_killed_alone(tmp_path, monkeypatch):
    """The timeout: every process the ring started is killed and gone, a process it did not start is still alive, and the
    MameError names the cabinets. Portable: the outside process is the real subprocess.Popen's (started before the stand-ins
    replace it), probed with poll() and ended with kill() / wait(); no pid is signalled."""
    outsider = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        stand = StandIns(monkeypatch, tmp_path, script=lambda cwd: [sys.executable, "-c", "import time; time.sleep(60)"])
        monkeypatch.setattr(ring, "_table", lambda rom_dir: TABLE)
        monkeypatch.setenv("VR_MAME_JOBS", "4")
        with pytest.raises(runner.MameError, match=r"i0, i1, i2"):
            ring.run_ring(_instances(tmp_path, "late", 3), 1, timeout=2)
        assert len(stand.started) == 3 and all(s.p.poll() is not None for s in stand.started)
        assert outsider.poll() is None, "the ring killed a process it did not start"
    finally:
        outsider.kill()
        outsider.wait()


POSIX_KILL = pytest.mark.skipif(not hasattr(__import__("signal"), "SIGKILL"),
                                reason="POSIX only: an outside kill is told by exit status -SIGKILL, which Windows has not (run_ring "
                                       "tells no status apart there, as run_mame)")


@POSIX_KILL
def test_a_ring_that_loses_an_instance_is_run_once_more_whole(tmp_path, monkeypatch):
    """One instance killed (SIGKILL) from outside on the first attempt: the whole ring runs once more, every work directory put back
    as it was before the first attempt (the first attempt's files gone), with a MameKilledWarning."""
    def script(cwd):
        n = 1 if len(stand.started) < 3 else 2
        mark = f"open('attempt-{n}', 'w').close()"
        if n == 1 and cwd.name == "i1":
            return [sys.executable, "-c", f"{mark}; import os, signal; os.kill(os.getpid(), signal.SIGKILL)"]
        return [sys.executable, "-c", f"{mark}; import time; time.sleep(0.3)"]
    stand = StandIns(monkeypatch, tmp_path, script=script)
    monkeypatch.setattr(ring, "_table", lambda rom_dir: TABLE)
    monkeypatch.setenv("VR_MAME_JOBS", "4")
    with pytest.warns(runner.MameKilledWarning):
        done = ring.run_ring(_instances(tmp_path, "lost", 3), 1, timeout=60)
    assert len(stand.started) == 6 and [p.returncode for p in done] == [0, 0, 0]
    for k in range(3):
        files = sorted(p.name for p in (tmp_path / "lost" / f"i{k}").iterdir() if p.name.startswith("attempt-"))
        assert files == ["attempt-2"], (k, files)


def test_a_ring_larger_than_the_slots_is_refused(monkeypatch):
    monkeypatch.setenv("VR_MAME_JOBS", "2")
    with pytest.raises(runner.MameError):
        with runner.slots(4):
            pass


def test_a_waiter_given_up_does_not_stall_the_queue():
    """A waiter that raises while it waits (after taking its ticket) gives its ticket up: two later waiters both get through."""
    pool = runner._Slots(1)
    real_wait = pool.cond.wait_for

    def wait_for(pred, timeout=None):
        if threading.current_thread().name == "interrupted":
            raise KeyboardInterrupt("a waiter stopped while waiting")
        return real_wait(pred, timeout)
    pool.cond.wait_for = wait_for
    got, errors = [], []

    def waiter(name):
        try:
            with pool.take(1):
                got.append(name)
        except KeyboardInterrupt as e:
            errors.append(str(e))
    with pool.take(1):
        a = threading.Thread(target=waiter, args=("a",), name="interrupted", daemon=True)   # daemons: a stalled queue fails the
                                                                                           # test, never hangs the session
        a.start()
        a.join(5)
        later = [threading.Thread(target=waiter, args=(n,), daemon=True) for n in ("b", "c")]
        for t in later:
            t.start()
    for t in later:
        t.join(5)
    assert errors == ["a waiter stopped while waiting"] and sorted(got) == ["b", "c"], (errors, got)


def test_two_rings_never_take_the_same_ports(monkeypatch):
    """The ports of a live ring are reserved in this process: a second ring picks others even when its random start falls on
    them, until the first ring gives them back."""
    class Same:
        def __init__(self, seed):
            pass

        def randrange(self, lo, hi):
            return 47100
    monkeypatch.setattr(ring, "_free", lambda port: True)
    monkeypatch.setattr(ring.random, "Random", Same)
    first = ring.free_ports(4)
    try:
        with pytest.raises(ring.RingError):                            # every try starts on the held run: refused, not shared
            ring.release_ports(ring.free_ports(4))                     # (given back at once, should it wrongly succeed)
    finally:
        ring.release_ports(first)
    again = ring.free_ports(4)
    try:
        assert again == first
    finally:
        ring.release_ports(again)


def test_a_waiter_behind_others_that_gives_up_is_skipped():
    """The `given_up` branch: with the slot held, A waits, then B (behind A) gives up while waiting, then C and D wait. Once the
    slot frees they are served A, C, D (B's ticket skipped), one at a time, and nothing is left given up."""
    pool = runner._Slots(1)
    real_wait = pool.cond.wait_for
    order, waiting, lock, inside, peak = [], [], threading.Lock(), [0], [0]

    def wait_for(pred, timeout=None):
        name = threading.current_thread().name
        waiting.append(name)
        if name == "B":
            raise KeyboardInterrupt("B stopped while waiting")
        return real_wait(pred, timeout)
    pool.cond.wait_for = wait_for

    def waiter():
        name = threading.current_thread().name
        try:
            with pool.take(1):
                with lock:
                    inside[0] += 1
                    peak[0] = max(peak[0], inside[0])
                    order.append(name)
                time.sleep(0.02)
                with lock:
                    inside[0] -= 1
        except KeyboardInterrupt:
            order.append(name + "!")

    def started(name):
        t = threading.Thread(target=waiter, name=name, daemon=True)     # daemons: a stalled queue fails, never hangs
        t.start()
        deadline = time.monotonic() + 5
        while name not in waiting and time.monotonic() < deadline:     # its ticket taken before the next one starts
            time.sleep(0.005)
        return t
    with pool.take(1):
        threads = [started(n) for n in "ABCD"]
        threads[1].join(5)
    for t in threads:
        t.join(5)
    assert order == ["B!", "A", "C", "D"], order
    assert peak[0] == 1 and pool.given_up == set() and pool.free == 1, (peak, pool.given_up, pool.free)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals and a POSIX shell: Windows has no SIGPIPE to inherit")
def test_a_cabinet_writing_to_a_peer_that_has_exited_is_not_killed_by_the_signal(tmp_path):
    """Linked play, stage A2, fix round 1 (the SIGPIPE at a run's end in tests/test_link_course_mame.py): `ring._popen` starts an
    instance with SIGPIPE ignored as this process has it (Python ignores it), so a write to a peer that has gone returns its error
    (EPIPE) instead of ending the instance with the signal (exit status -13: MAME's comm board writing to a cabinet that ended first).
    The child here is a shell (a shell keeps a signal ignored at its entry ignored; Python would reset it): `yes` writes into a pipe
    whose reader has exited and reports how it ended (141, 128 + SIGPIPE, when the signal ends it; 1 when its write fails)."""
    p = ring._popen(["/bin/sh", "-c", "(yes; echo \"yes exited $?\" >&2) | true"], tmp_path, dict(os.environ))
    assert p.wait(timeout=30) == 0
    err = (tmp_path / ring.OUT_FILES[1]).read_text()
    assert "yes exited 1" in err and "Broken pipe" in err, err


def test_a_cabinets_first_boot_is_never_an_app_on_the_screen(tmp_path, monkeypatch):
    """The first boots start past `script_env` (no script needs its words): they came to the front on macOS after the runs no longer
    did (23 Dec 2026)."""
    seen = []

    def fake(cmd, wd, env, cwd=None):
        seen.append(env)
        settings = wd / "nvram" / ring.SETTINGS_FILE
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_bytes(b"x")
        return type("Ended", (), {"returncode": 0, "wait": lambda self, timeout=None: 0, "poll": lambda self: 0})()
    for name in ("SDL_VIDEO_DRIVER", "SDL_VIDEODRIVER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ring, "_popen", fake)
    ring._first_boots([type("Cabinet", (), {"workdir": tmp_path / "c1", "rom_dir": tmp_path})()], time.monotonic() + 5)
    assert len(seen) == 1 and seen[0]["SDL_VIDEO_DRIVER"] == seen[0]["SDL_VIDEODRIVER"] == "dummy"
