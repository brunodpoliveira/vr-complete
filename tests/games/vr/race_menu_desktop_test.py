"""The pause menu of a solo race: Restart race and Quit race (the project owner's word of 2026-12-13).

Run: python3 tests/games/vr/race_menu_desktop_test.py build/bin/vr-native REGIONS
The P key opens the menu on the race's replay: Resume race, Back to replay, Display, Sound, Controls, Restart race,
Quit race, Quit.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


binary, regions = (Path(arg).resolve() for arg in sys.argv[1:])


def run_session(events, bootstrap="10:resize,20:1,30:tab,300:1,600:up-tab"):
    with tempfile.TemporaryDirectory(prefix="vr-race-menu-") as directory:
        data = Path(directory)
        for region in regions.glob("*.bin"):
            (data / region.name).symlink_to(region)
        (data / "settings.ini").write_text(
            "renderer_3d = 0\nlive_monitor = 0\nscale = 1\nfps = 60\n", encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if not key.startswith("M1_")}
        env.update(
            M1_HIDDEN="1", M1_NO_GPU_RENDERER="1", SDL_RENDER_DRIVER="software",
            SDL_AUDIO_DRIVER="dummy", M1_QUIT_AFTER="200000", M1_EVENTS_MS=events, M1_EVENTS_AT=bootstrap)
        try:
            result = subprocess.run(
                [str(binary), str(data), "--scale", "1"],
                env=env, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired as error:
            raise AssertionError((error.stderr or b"").decode()) from error
        assert result.returncode == 0, result.stderr
        live = re.findall(r"player=1 phase=([0-9a-f]+) .*machine_frame=(\d+)", result.stderr)
        return [(phase, int(frame)) for phase, frame in live], result.stderr


def downs(count):
    return "".join(f"{3620 + 25 * i}:down," for i in range(count))


# Restart race: the sixth item. The race goes back to its grid (phase 12), then races again.
# (A status every 2 s: the countdown on the grid takes longer on a slow machine.)
later = "".join(f"{ms}:status," for ms in range(6000, 42000, 2000))
live, log = run_session("3500:status,3600:p," + downs(5) + "3800:return,4100:status," + later + "42500:close")
assert "restart race from the pause menu" in log and "restarted the solo race" in log, log
assert len(live) == 20 and live[0][0] == "14", log
assert live[1][0] == "12" and live[1][1] < live[0][1], log
assert "14" in [phase for phase, _ in live[2:]], log

# Quit race: the seventh item. The game starts again from its title screen: no grid, no race.
live, log = run_session("3500:status,3600:p," + downs(6) + "3800:return,4600:status,5100:close")
assert "quit race from the pause menu" in log, log
assert len(live) == 2 and live[0][0] == "14", log
assert live[1][0] not in ("12", "13", "14"), log

print("Race menu: Restart race puts the race back on its grid; Quit race starts the game again from its title screen")
