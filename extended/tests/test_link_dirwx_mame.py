"""Linked play, stage A2: COURSE DIRECTION and COURSE WEATHER on linked cabinets (the stage plan docs/superpowers/plans/
2026-12-02-linked-stage-A2-direction-weather.md). The screens open on every cabinet after its own course lock and show only its own
picks; the direction and the weather are voted with the vote's rule (vote.py) and raced by every cabinet; a member that never presses
votes its cursor and the group waits for it no longer than that screen's one-cabinet time; a cabinet joining during the select votes
and races with the group; WAITING FOR CHALLENGERS comes only after the last screen; a linked REVERSE RAIN race is the one-cabinet one;
the records go to the reverse table, or nowhere in RAIN; no choice reaches the next game; a group not all ours races NORMAL and DRY.
Every run that races also holds the frame limits on every cabinet (linked.frame_problems, `rain` as raced); the checker test's runs
end at the race's load (SCREENS_CUT: that test is about the screens). Needs MAME, VR_ROMDIR and
VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); linked tests run with VR_MAME_JOBS=4."""
import os
import shutil
import struct
from pathlib import Path

import pytest

from tests import linked
from tests.link_votes import CELLS, Cab, check_vote, draws, leader, node, sent
from tests.linked import Drive
from vrtools.arcade import ranking
from vrtools.arcade.link import frame, layout, screens, vote
from vrtools.mame import ring

DISC = os.environ.get("VR_PS2_DISC")
ALL = ("entry", "direction", "weather")
VIDEO_PER_LOGIC = 2              # video frames a logic frame (the stage plan, section 5: the logic runs at 30 Hz)
SLACK = 8                        # frames (the stage plan, section 5)
DIR_CHOOSING, WX_OPEN, WX_LOCKED = 1, 3, 4      # DIR_PHASE: dirscreen's choosing, weather.screen's OPEN and LOCKED
WFC_ROWS = (30, 47)              # layer 0's rows WAITING FOR CHALLENGERS changes (the stage plan, section 7)


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc, required_romset_zip
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    required_romset_zip()


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


def _rs(folder):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(Path(folder) / "vr.zip", verify=False)


def _ok(runs):
    """The frame limits on every cabinet that raced (one left in the attract, as the joiner test's solo run's second, has no race to
    measure; a linked cabinet that should have raced and did not fails check_vote's same_race)."""
    raced = [r for r in runs if r.raced is not None]
    assert raced and [linked.frame_problems(r, rain=bool(r.raced.weather)) for r in raced] == [[]] * len(raced)
    return runs


def group(set_dir, wd, cabs, seconds, **kw):
    return _ok(linked.run_group(set_dir, wd, cabs, seconds, **kw))


def _f_lines(run):
    """link_cab.lua's F lines of the first game: frame -> the fields split."""
    out = {}
    for line in open(run.wd / "link.txt"):
        p = line.split()
        if p and p[0] == "F":
            out[int(p[1])] = p
    return out


def _own(run):
    """[(frame, the own frame's bytes linked.REGION)] at each change (link_cab.lua's B lines)."""
    from tests.link_votes import byte
    out = []
    for line in open(run.wd / "link.txt"):
        p = line.split()
        if len(p) == 4 and p[0] == "B" and p[2] == "own":
            raw = bytes.fromhex(p[3])
            out.append((int(p[1]), byte(raw, frame.G_SUBSTATE), byte(raw, frame.P_DONE)))
    return out


# ---- the vote -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("picks", [((1, 1), (1, 1)), ((0, 0), (1, 1)), ((1, 0), (0, 1)), ((1, 1), (1, 1), (0, 0)),
                                   ((1, 0), (1, 0), (0, 1), (0, 1))])
def test_the_direction_and_the_weather_are_voted(std, tmp_path, picks):                         # (direction, weather) per cabinet, all on Island
    r = check_vote(group(std, tmp_path, [Cab(entry=3, direction=dr, weather=w) for dr, w in picks], 90), ALL)
    assert r.direction in vote.leaders([p[0] for p in picks]) and r.weather in vote.leaders([p[1] for p in picks])


def test_the_direction_and_the_weather_are_drawn_with_their_own_numbers(std, tmp_path):
    """The draw's source (the stage plan, section 8): each field's r is the leader's TICK (+1 a linked logic frame, modulo
    vote.DRAW_RANGE) at a moment of its own: the entry's at the settle, the direction's at the leader's direction lock (DRAW_DIR), the
    weather's at its weather lock (DRAW_WX). With every screen answered at once the harness's two locks are 24 logic frames apart (0
    modulo 12) and the two draws come out equal; here both cabinets leave COURSE WEATHER to its countdown (its cursor at rest: DRY), so
    the weather lock comes 305 logic frames after the direction's (the one-cabinet runs alone_n2: 610 video frames), 5 modulo 12: the
    two draws differ, and with both fields tied (REVERSE against NORMAL; RAIN against DRY, the RAIN cabinet leaving its cursor on RAIN)
    each is settled with its own."""
    late = (True, True, False, True)
    runs = group(std, tmp_path, [Cab(entry=3, direction=1, weather=0, press=late), Cab(entry=3, direction=0, weather=1, press=late)], 120)
    r = check_vote(runs, ALL)
    d = draws(runs)
    assert [s["weather"] for s in sent(runs)] == [0, 1] and [s["direction"] for s in sent(runs)] == [1, 0], sent(runs)
    assert (d["weather"] - d["direction"]) % vote.DRAW_RANGE != 0, d
    assert (r.direction, r.weather) == (d["direction"] % 2, d["weather"] % 2)


def _bound(std, tmp_path_factory, screen: int) -> int:
    """BOUND[screen]: the load after the link-up of the pair pressing everything (this session's run), + 2 x that screen's countdown
    (COURSE SELECT's one-cabinet time read from the set, dirscreen.DIR_TIMER, ScreenTune's timer) + SLACK."""
    from vrtools.arcade.dirscreen import DIR_TIMER
    from vrtools.arcade.weather.tune import ScreenTune
    both = linked.cached("dirwx both", lambda: group(std, tmp_path_factory.mktemp("both"),
                                                       [Cab(entry=4, direction=1, weather=1), Cab(entry=4, direction=1, weather=1)], 150))
    base = max(x.frame_of("load") - x.link_frame for x in both)
    countdown = (screens.course_time(_rs(std)), DIR_TIMER, ScreenTune().timer)[screen]
    return base + VIDEO_PER_LOGIC * countdown + SLACK


@pytest.mark.parametrize("screen", [0, 1, 2])                           # Review Focus 4: COURSE SELECT, COURSE DIRECTION, COURSE WEATHER
def test_a_member_that_never_presses_votes_its_cursor(std, tmp_path, tmp_path_factory, record_property, screen):
    press = tuple(k != screen for k in range(4))
    runs = group(std, tmp_path, [Cab(entry=4, direction=1, weather=1), Cab(entry=4, direction=1, weather=1, press=press)], 150)
    r = check_vote(runs, ALL)
    assert sent(runs)[1] == {"entry": 4, "direction": 1, "weather": 1, "car": 0}       # its cursor voted, not a default (a tie of
    assert (r.entry, r.direction, r.weather) == (4, 1, 1)                               # (4, 1, 1) against a default draws half the time)
    bound = _bound(std, tmp_path_factory, screen)
    record_property("load_after_link", [x.frame_of("load") - x.link_frame for x in runs])
    record_property("bound", bound)
    assert max(x.frame_of("load") - x.link_frame for x in runs) <= bound


@pytest.mark.parametrize("when", ["lock:course", "lock:direction", "lock:weather"])            # Review Focus 1: the second coins as the first locks that screen
def test_a_cabinet_that_joins_during_the_select_votes_and_races_with_the_group(std, tmp_path_factory, when):
    solo = linked.cached("solo", lambda: group(std, tmp_path_factory.mktemp("solo"), [Cab(entry=3, direction=1, weather=1), Cab()], 150))[0]
    at = solo.frame_of(when) - solo.link_frame                          # the first player's frame of `when`, the other cabinet in the attract
    from vrtools.arcade.dirscreen import TIMER
    joiner = Cab(entry=4, weather=1, coin=at + 10, writes=((TIMER, 2),))
    runs = group(std, tmp_path_factory.mktemp("join"), [Cab(entry=3, direction=1, weather=1), joiner], 150)
    r = check_vote(runs, ALL)
    assert sent(runs)[1] == {"entry": 4, "direction": 0, "weather": 1, "car": 0}                # the joiner had the time to make its picks
    assert r.weather == 1
    assert _joined_with(runs[1]) == [screens.course_time(_rs(std))], (when, "the joiner's state 0 TIMER")


def _joined_with(run) -> list[int]:
    """The values the join site (layout.JOIN_TIMER, state 0's write of the joiner's TIMER) wrote to TIMER (Cab.writes on TIMER: the
    W lines, each bus word's data shifted down to its mask's bytes)."""
    out = []
    for f, pc, addr, data, mask in linked.writes_of(run):
        if pc == layout.JOIN_TIMER:
            shift = (mask & -mask).bit_length() - 1
            out.append((data & mask) >> shift)
    return out


def _timeline(run, name: str) -> list[tuple[int, bytes]]:
    """(frame, bytes) of each B line of region `name` ("own", "s1".."s4"): the region as it stands from that frame end on."""
    return [(int(p[1]), bytes.fromhex(p[3])) for p in (line.split() for line in open(run.wd / "link.txt"))
            if len(p) == 4 and p[0] == "B" and p[2] == name]


def _held(lead) -> list[tuple[int, int, list[int]]]:
    """(frame, the leader's G_COUNTDOWN, its roster members' G_SUBSTATE) at each change of its own frame or of a slot (B lines) from
    the first frame after its coin its countdown stands above 1 to its "settled": the roster (G_ROSTER_COUNT node ids at G_ROSTER) and the
    sub-states as the leader's own frame and slots hold them."""
    from tests.link_votes import byte
    lines = {n: _timeline(lead, n) for n in ("own", "s1", "s2", "s3", "s4")}
    changes = sorted({f for tl in lines.values() for f, _ in tl if f <= lead.frame_of("settled")})
    at = {n: None for n in lines}
    idx = {n: 0 for n in lines}
    out, started = [], False
    me = byte(lines["own"][-1][1], frame.G_LEADER)
    for f in changes:
        for n, tl in lines.items():
            while idx[n] < len(tl) and tl[idx[n]][0] <= f:
                at[n] = tl[idx[n]][1]
                idx[n] += 1
        own = at["own"]
        count = struct.unpack_from("<h", own, frame.G_COUNTDOWN - linked.REGION[0])[0]
        started = started or (count > 1 and f >= lead.frame_of("coin"))
        if not started:
            continue
        assert 1 <= byte(own, frame.G_ROSTER_COUNT) <= frame.MAX_NODES, (lead.wd.name, f, "the leader's roster count",
                                                                         byte(own, frame.G_ROSTER_COUNT))
        roster = [own[frame.G_ROSTER - linked.REGION[0] + k] for k in range(byte(own, frame.G_ROSTER_COUNT))]
        subs = [byte(own if node == me else at[f"s{node}"], frame.G_SUBSTATE) for node in roster]
        out.append((f, count, subs))
    return out


JOIN_FLOOR = 8                   # the leader's countdown at or below which a coined cabinet does not join (the game's attract, FE38EB:
                                 # cmp.h #8, 112[R28]; ble: it waits for the group's countdown to end, then plays its own game)


def test_the_countdown_holds_for_a_member_on_its_screens_and_a_late_coin_waits(std, tmp_path_factory, record_property):
    """Review Important 1 (fix round 1): the hold acts. The leader leaves COURSE SELECT and COURSE DIRECTION to their countdowns (so
    it is still on its screens when the shared countdown, started with its own, would have reached 0), the other member presses
    everything; a third cabinet coins after that frame (the pair's own run, measured first). On the leader: its G_COUNTDOWN never
    below 1 while a roster member's sub-state is below 2, and held at 1 (the hold acting) for more than one logic frame before the
    third cabinet coins. The pair races together. The third cabinet does not join: the game lets a coined cabinet join only while the
    leader's countdown is above JOIN_FLOOR (a cabinet coined in a one-cabinet select's last counts waits too), so it waits in the
    attract, never in the leader's roster, and opens its own select once the group's has ended, then races its own picks (the lead
    rules on this: the review asked for a joiner that joins; a joiner arriving while the countdown is above the floor is
    test_a_cabinet_that_joins_during_the_select_votes_and_races_with_the_group's)."""
    idle = (False, False, True, True)
    pair = group(std, tmp_path_factory.mktemp("hold_pair"), [Cab(entry=3, direction=1, weather=1, press=idle),
                                                             Cab(entry=3, direction=1, weather=1), Cab()], 150)
    lead = pair[0]
    first = next(f for f, count, subs in _held(lead) if count == 1)
    at = first - lead.link_frame + 20
    runs = group(std, tmp_path_factory.mktemp("hold_join"), [Cab(entry=3, direction=1, weather=1, press=idle),
                                                             Cab(entry=3, direction=1, weather=1),
                                                             Cab(entry=4, direction=0, weather=1, coin=at)], 180)
    lead, member, late = runs
    r = check_vote(runs[:2], ALL)
    assert node(lead) == leader(runs[:2]), "the first cabinet does not lead"
    held = _held(lead)
    record_property("held", [(f - lead.link_frame, count, subs) for f, count, subs in held if count <= 1][:40])
    low = [(f - lead.link_frame, count, subs) for f, count, subs in held if count < 1 and min(subs) < 2]
    assert low == [], ("the leader's countdown below 1 while a member is on its screens", low[:5])
    ones = [f - lead.link_frame for f, count, subs in held if count == 1]
    assert ones and ones[-1] - ones[0] > VIDEO_PER_LOGIC, ("the countdown did not hold at 1 for more than a logic frame", ones[:3])
    coin = late.frame_of("coin") - late.link_frame
    assert ones[0] < coin < ones[-1], ("the third cabinet did not coin while the countdown was held", ones[0], coin, ones[-1])
    assert max(len(subs) for f, count, subs in held) == 2, ("the leader's roster is not at most the pair", {len(s) for f, c, s in held})
    opens = min(f for f, p in _f_lines(late).items() if p[3] == "10" and f > late.frame_of("coin")) - late.link_frame
    assert opens >= lead.frame_of("settled") - lead.link_frame - SLACK, ("the third cabinet's select opened before the group's ended",
                                                                         opens, lead.frame_of("settled") - lead.link_frame)
    assert (late.raced.entry, late.raced.direction, late.raced.weather) == (4, 0, 1), late.raced
    assert member.raced == lead.raced == r


# ---- the screens on each cabinet ------------------------------------------------------------------------------------------------

def test_the_screens_open_on_every_cabinet_and_show_only_its_own_picks(std, tmp_path):
    """Each cabinet passes through COURSE DIRECTION (DIR_PHASE choosing) and COURSE WEATHER (OPEN, then LOCKED) after its own course
    lock, never before it; while choosing, the choice shown (DIR_SHOWN 0 or 1) is the wheel at rest's (0) or its own pick, never the
    other cabinet's (the two cabinets pick opposite sides on both screens)."""
    picks = ((1, 0), (0, 1))
    runs = group(std, tmp_path, [Cab(entry=3, direction=dr, weather=w) for dr, w in picks], 90)
    check_vote(runs, ALL)
    for r, (dr, w) in zip(runs, picks):
        lock = r.frame_of("lock:course")
        f = _f_lines(r)
        phase = {k: int(p[14], 16) for k, p in f.items()}
        shown = {k: int(p[16], 16) for k, p in f.items()}
        assert {phase[k] for k in phase if r.link_frame < k <= lock} == {0}, (r.wd.name, "a screen open before the course lock")
        after = [k for k in sorted(phase) if lock < k <= r.frame_of("settled")]
        seen = {phase[k] for k in after}
        assert {DIR_CHOOSING, WX_OPEN, WX_LOCKED} <= seen, (r.wd.name, sorted(seen))
        on_dir = {shown[k] for k in after if phase[k] == DIR_CHOOSING and shown[k] < 2}
        on_wx = {shown[k] for k in after if phase[k] == WX_OPEN and shown[k] < 2}
        assert on_dir and on_dir <= {0, dr}, (r.wd.name, "COURSE DIRECTION showed", on_dir)
        assert on_wx and on_wx <= {0, w}, (r.wd.name, "COURSE WEATHER showed", on_wx)


@pytest.mark.parametrize("entry", [0, 3])          # an original (COURSE DIRECTION's first pass waits out the video frame's end) and Island
def test_the_select_holds_the_deadline_through_the_screens(std, tmp_path, entry, record_property):
    """Two cabinets on one entry through COURSE DIRECTION and COURSE WEATHER (both pressed): on each, every pass of mode 0x10 after
    the select's first under DEADLINE_MS and none stale (A1's result-screen rule, tests/test_link_course_mame.py), the screens' first
    passes included (the lead's ruling B: on a linked cabinet they are split over two passes, screens.SPLIT); both screens opened."""
    from vrtools.mame.framerate import DEADLINE_MS, parse_frame_log
    from vrtools.mame.runner import parse_stale_log
    runs = group(std, tmp_path, [Cab(entry=entry), Cab(entry=entry)], 90)
    check_vote(runs, ALL)
    worst = {}
    for r in runs:
        f = _f_lines(r)
        assert {int(p[14], 16) for p in f.values()} >= {DIR_CHOOSING, WX_OPEN}, (r.wd.name, "a screen did not open")
        modes = {k: p[3] for k, p in f.items()}
        passes = [x for x in parse_frame_log(r.wd / "frames.txt") if modes.get(x.frame) == "10" and x.frame > r.link_frame]
        stale = set(parse_stale_log(r.wd / "stale_list.txt"))
        late = [(x.frame, x.busy_us) for x in passes[1:] if x.busy_us >= DEADLINE_MS * 1000 or x.frame in stale]
        worst[r.wd.name] = max(x.busy_us for x in passes[1:])
        assert late == [], (r.wd.name, "passes of the select over the deadline or stale", late[:5])
    record_property("select_worst_us", worst)


COUNTDOWN = ((39, 42), (28, 32))  # layer 0's rows and columns (half-open) the select's countdown digits take (dirscreen's docstring: drawn
CELL = 8                          # every logic frame at row 39 or 40, columns 28-31, two rows tall); a cell is 8 x 8 pixels at (8 col,
                                  # 8 row) on the screen


def _shoot_env() -> dict:
    """link_watch.lua's VR_LW_SHOOT for the screens' openings: every frame end from the course lock (its handler) through COURSE
    DIRECTION's drawing (choosing, DIR_SHOWN 2 or more), its lock look and the hold (whole), COURSE WEATHER's drawing (OPEN, DIR_SHOWN 2
    or more)."""
    from vrtools.arcade.course import DIRECTION_RAM
    from vrtools.arcade.dirscreen import COURSE_LOCK
    from vrtools.arcade.weather import screen as ws
    return {"VR_LW_SHOOT": f"dir={DIRECTION_RAM:x},phases={DIR_CHOOSING:x}:{WX_OPEN:x},shown=2,"
                           f"whole={ws.DIRECTION_LOCKED:x}:{ws.HOLDING:x},handlers={COURSE_LOCK:x}"}


def _openings(run) -> dict[str, list[int]]:
    """{screen: frames}: every video frame from the lock of the screen before (lock:course for COURSE DIRECTION, lock:direction for
    COURSE WEATHER) to the new screen drawn (its frames of DIR_SHOWN 2 or more), each captured (link_watch.lua's P lines: one run of
    consecutive frames from the lock; AssertionError when the lock's frame was not captured or the screen never opened)."""
    shots = {int(p[1]): int(p[2], 16) for p in (line.split() for line in open(run.wd / "link_watch.txt")) if len(p) == 6 and p[0] == "P"}
    out = {}
    for screen, lock, phase in (("direction", "lock:course", DIR_CHOOSING), ("weather", "lock:direction", WX_OPEN)):
        f = run.frame_of(lock)
        assert f in shots, (run.wd.name, screen, "the lock's frame not captured", f)
        frames = []
        while f in shots:
            frames.append(f)
            f += 1
        assert shots[frames[-1]] == phase, (run.wd.name, screen, "the screen did not open in the frames captured", frames[-1])
        out[screen] = frames
    return out


def _picture(run, f: int) -> bytes:
    """Frame f's snapshot (RGB), the countdown's cells (COUNTDOWN) blacked out."""
    from PIL import Image
    im = Image.open(run.wd / "snap" / f"shoot_{f}.png").convert("RGB")
    (r0, r1), (c0, c1) = COUNTDOWN
    im.paste((0, 0, 0), (c0 * CELL, r0 * CELL, c1 * CELL, r1 * CELL))
    return im.tobytes()


def _layers(run, f: int) -> list[list[int]]:
    """Frame f's tile layers (link_watch.lua's dump of the tile RAM), each its cells, the countdown's cells of layer 0 as -1."""
    from vrtools.arcade.dirscreen import LAYER_BYTES, TILE_ROW
    raw = (run.wd / f"shoot_{f}_tile.bin").read_bytes()
    out = [[int.from_bytes(raw[a:a + 2], "little") for a in range(k, k + LAYER_BYTES, 2)] for k in range(0, len(raw), LAYER_BYTES)]
    (r0, r1), (c0, c1) = COUNTDOWN
    for r in range(r0, r1):
        for c in range(c0, c1):
            out[0][r * TILE_ROW // 2 + c] = -1
    return out


def _cell_values(frames: list[list[list[int]]]) -> list[list[set[int]]]:
    """Per layer, per cell: the values the given frames' layers (`_layers`) hold there."""
    return [[{fr[k][i] for fr in frames} for i in range(len(frames[0][k]))] for k in range(len(frames[0]))]


def _cells_never_held(lay: list[list[int]], held: list[list[set[int]]]) -> list[tuple[int, int]]:
    """(layer, cell) of every cell of the frame `lay` whose value no frame of `held` holds at that place (the countdown's cells, -1,
    left out)."""
    return [(k, i) for k, cells in enumerate(lay) for i, v in enumerate(cells) if v != -1 and v not in held[k][i]]


SCREENS_CUT = ("load", 30)       # the checker test's runs end 30 video frames after the race's load on each cabinet (the screens are
                                 # over by then; the cabinets' loads end up to 3 video frames apart, so neither quits while the other
                                 # still loads): the test does not gate on the race, whose frame limits the racing tests hold (the lead's
                                 # ruling on fix round 1: the Big Forest REVERSE pair's need of 10 174 is finding A2-F1, for stage A4)


def test_the_screens_open_with_the_checker_alone_between(std, tmp_path, record_property):
    """The lead's ruling (a) of fix round 1: on a linked pair (entries 0 and 3, NORMAL and REVERSE, leader and follower), every video
    frame from the lock of the screen before to COURSE DIRECTION, and to COURSE WEATHER, drawn is either a frame a one-cabinet game of
    the same picks shows at that transition (two one-cabinet runs, their coins two logic frames apart: the game's cursor frame blinks
    on a period of four logic frames, so between them they show it both ways at every step) or the checker alone: layer 0 cleared (but
    the cells every one-cabinet frame of the transition holds alike), every other layer as a one-cabinet frame of the transition has
    them (layer 2, the checker the screens draw their panels' grounds into phase by phase: as one cabinet's after its first pass), and
    one and the same picture on every such frame of every capture (so no piece of a screen before and no cursor frame). The countdown's digits are left out of every comparison (COUNTDOWN: the linked select's countdown runs on its own
    timing). The split's openings (an original's COURSE DIRECTION; COURSE WEATHER) show the checker alone at least once. A screen that
    is NOT split (COURSE DIRECTION on a converted course, entry ORIGINALS or above: dirsel) is held to a rule cell by cell instead (the
    lead's ruling on fix round 1's rulings): every cell of every layer of every frame of the transition is one some one-cabinet frame
    of that same transition holds at that place. The game's own first pass of that screen straddles a frame end on one cabinet too, so
    one cabinet shows a half-drawn frame (the released game's, v0.6.1); on a linked cabinet, whose pass is longer, the cut of that
    half-drawn frame falls elsewhere, so the whole frame is not one cabinet's, but nothing is shown that one cabinet never shows
    there. Every run
    ends at its race's load (SCREENS_CUT) and is not held to the race's frame limits (`group`'s): this test is about the screens."""
    from vrtools.arcade.weather import screen as ws
    env = _shoot_env()
    checker, seen = set(), {}
    for e in (0, 3):
        for dr in (0, 1):
            pair = linked.run_group(std, tmp_path / f"pair_e{e}_d{dr}", [Cab(entry=e, direction=dr, env=env, quit_at=SCREENS_CUT)
                                                                         for _ in range(2)], 60)
            assert [(x.raced.entry, x.raced.direction) for x in pair] == [(e, dr)] * 2
            ones = [linked.run_group(std, tmp_path / f"one_e{e}_d{dr}_{c}", [Cab(entry=e, direction=dr, env=env, link_id=ring.NO_LINK,
                                                                                 coin=c, quit_at=SCREENS_CUT)], 40)[0] for c in (700, 704)]
            assert [(one.raced.entry, one.raced.direction) for one in ones] == [(e, dr)] * 2
            assert [x.frame_of("quit") - x.frame_of("load") for x in pair + ones] == [SCREENS_CUT[1]] * 4    # ended at the load
            for screen in ("direction", "weather"):
                windows = [(one, _openings(one)[screen]) for one in ones]
                if screen == "direction" and e >= ws.ORIGINALS:                 # not split: the cell rule (docstring)
                    held = _cell_values([_layers(one, f) for one, w in windows for f in w])
                    for x in pair:
                        for f in _openings(x)[screen]:
                            never = _cells_never_held(_layers(x, f), held)
                            assert never == [], (x.wd.name, e, dr, screen, f, "cells no one-cabinet frame of the transition holds",
                                                 len(never), never[:5])
                    continue
                ref = {_picture(one, f) for one, w in windows for f in w}
                drawn = _layers(windows[0][0], windows[0][1][-1])
                others = {tuple(map(tuple, _layers(one, f)[1:])) for one, w in windows for f in w}
                frames0 = [_layers(one, f)[0] for one, w in windows for f in w]
                alike = {i for i in range(len(drawn[0])) if len({l0[i] for l0 in frames0}) == 1}
                cleared = max(set(drawn[0]), key=drawn[0].count)
                for x in pair:
                    alone = []
                    for f in _openings(x)[screen]:
                        pic = _picture(x, f)
                        if pic in ref:
                            continue
                        lay = _layers(x, f)
                        off = [i for i, v in enumerate(lay[0]) if v not in (cleared, -1) and not (i in alike and v == frames0[0][i])]
                        assert off == [] and tuple(map(tuple, lay[1:])) in others, (x.wd.name, e, dr, screen, f, "neither a one-"
                                                                                    "cabinet frame nor the checker alone", len(off))
                        checker.add(pic)
                        alone.append(f)
                    seen[f"{x.wd.parent.name}/{x.wd.name} {screen}"] = alone
                    assert alone, (x.wd.name, e, dr, screen, "the split's opening showed no checker-alone frame")
    record_property("checker_alone_frames", seen)
    assert len(checker) == 1, ("the checker-alone frames are not one picture", len(checker))


def test_waiting_for_challengers_after_the_last_screen_only(std, tmp_path, record_property):
    """The own frame's sub-state byte under 2 and P_DONE clear on every frame before the lock of the last screen (SCREENS[-1]); both
    set on the pass the game's own hold after that lock ends (P_DONE by `frame`, which runs before the select's states in a pass, the
    sub-state's copy by the game later in the same pass: the two B lines at most one video frame apart); WAITING FOR
    CHALLENGERS' cells in layer 0 (rows WFC_ROWS, link_watch.lua) drawn from that pass to the result, and not whole on any frame before
    that pass (the hold's frames after the lock included). The hold is the one a one-cabinet game holds after its last lock (the stage
    plan, section 6: the game's course lock handler, the select countdown 0x20 logic frames; measured 68 video frames from the lock to
    the sub-state's change on the one-cabinet runs
    alone_n0, alone_n1, alone_rr and on every linked cabinet of proto_all, proto_n2, proto_rr): here the linked gap equals the gap of a
    one-cabinet game of the same picks from its last lock (CAR SELECT's) to its sub-state's change from 1, within a logic pass (the
    lock and the sub-state are seen at video frame ends: 68 or 69 frames on the linked cabinets of the first run of this test)."""
    from vrtools.arcade.dirscreen import tile_address
    band = tile_address(0, WFC_ROWS[0], 0)
    size = tile_address(0, WFC_ROWS[1], 0) - band
    env = {"VR_LW_CELLS": ",".join(f"{a:x}:{n}" for a, n in CELLS + ((band, size),))}
    runs = group(std, tmp_path, [Cab(entry=3, env=env), Cab(entry=3, env=env)], 90)
    check_vote(runs, ALL)
    assert screens.SCREENS[-1] == "car"                 # A3: CAR SELECT the last screen (A2: the weather)
    (alone,) = group(std, tmp_path / "alone", [Cab(entry=3, link_id=ring.NO_LINK)], 60)
    car = alone.frame_of("lock:car")
    fa = _f_lines(alone)
    alone_gap = min(k for k, p in fa.items() if k > car and int(p[4]) != 1) - car
    gaps = []
    for r in runs:
        lock = r.frame_of(f"lock:{screens.SCREENS[-1]}")
        f = _f_lines(r)
        select = min(k for k, p in f.items() if k > r.frame_of("coin") and p[3] == "10")     # the select's first frame (the sub-state
        own = [(k, s, d) for k, s, d in _own(r) if k >= select]                            # byte before it is other modes')
        assert [(k, s, d) for k, s, d in own if k < lock and (s >= 2 or d)] == [], (r.wd.name, "locked before the last screen's lock")
        first = next(k for k, s, d in own if s >= 2)
        done = next(k for k, s, d in own if d)
        assert first > lock and done > lock and abs(done - first) < VIDEO_PER_LOGIC, (r.wd.name, first, done, lock)   # one pass
        assert all(d for k, s, d in own if k >= max(first, done) and k < r.frame_of("settled")), (r.wd.name, "P_DONE dropped")
        assert abs(first - lock - alone_gap) < VIDEO_PER_LOGIC, (r.wd.name, first - lock, "the one-cabinet game's hold", alone_gap)
        gaps.append(first - lock)
        tiles = [(int(p[1]), bytes.fromhex(p[3])) for p in (line.split() for line in open(r.wd / "link_watch.txt"))
                 if len(p) == 4 and p[0] == "C" and int(p[2], 16) == band]

        def at(k):
            return [t for f, t in tiles if f <= k][-1]
        pas = min(first, done)                          # the pass's first video frame (the game draws WFC on it: 0xfe3dd9)
        before, drawn = at(pas - 1), at(pas)
        cells = [i for i in range(0, size, 2) if before[i:i + 2] != drawn[i:i + 2]]
        assert cells, (r.wd.name, "nothing drawn on rows", WFC_ROWS, "at the lock's pass")
        wfc = {i: drawn[i:i + 2] for i in cells}
        assert all(any(t[i:i + 2] != v for i, v in wfc.items()) for f, t in tiles if f < pas), (r.wd.name, "WFC drawn before the pass",
                                                                                                "(the lock's or the hold's frames)")
        settled = r.frame_of("settled")
        assert all(all(t[i:i + 2] == v for i, v in wfc.items()) for f, t in tiles if pas <= f < settled), \
            (r.wd.name, "WFC not held to the result")
    record_property("lock_to_substate_2", gaps)
    record_property("one_cabinet_hold", alone_gap)


# ---- the race -------------------------------------------------------------------------------------------------------------------

TILE_TABLE, SPAWN_LIST, CHECKPOINTS = 0x501948, 0x50197C, 0x50195C      # the loader's pointer writes (directory._routines' "loader")


def _rr_cab(lay, **kw):
    """A cabinet of Island REVERSE RAIN with the race's loggers: storm_log (the storm's passes), rain_records (what the rain draws),
    handling_log (the player's handling), sound_log (the sound latch), and the pointers watched at "green"."""
    from tests.test_weather_cover import CoverSession
    from vrtools.arcade.course import DIRECTION_RAM
    from vrtools.arcade.weather import WEATHER_BYTE, cover
    from vrtools.mame.runner import LUA_DIR
    env = {"VR_STORM_LOG": "storm.txt", "VR_STORM_RAIN": f"{lay.cell('rain', 'state'):x}",
           "VR_RECS_LOG": "records.txt", "VR_RECS_MODE": f"{cover.cell(lay, 'MODE'):x}:0,1", **CoverSession.recs_poly(),
           "VR_HANDLING_LOG": "handling.txt", "VR_HANDLING_CELLS": f"{lay.cell('handling', 'state'):x}", "VR_SOUND_LOG": "sound.txt"}
    from tests.test_link_records_mame import LEVEL
    watch = ((TILE_TABLE, 4), (SPAWN_LIST, 4), (CHECKPOINTS, 4), (DIRECTION_RAM, 1), (WEATHER_BYTE, 1), (LEVEL, 1))
    return Cab(entry=3, direction=1, weather=1, env=env, watch=watch,
               extra_lua=(LUA_DIR / "rain_records.lua", LUA_DIR / "handling_log.lua"), **kw)


HANDLING_CELLS = [30, 31, 32, 33, 34, 36, 37, 38, 39, 40]    # handling_log.lua's F line: the switch 0x520000, the lock, the cool-down,
                                                            # the slip, the lock count, the spins, locks, locked and slip frames,
                                                            # the steering skips (the engine note left out: the start's revs)
OPPONENTS, OPPONENT_BASES = 41, 43                          # the 15 cars after the player: working performance (+0x48), base (+0x3c)


def _handling(run):
    """handling_log.lua's F lines from the green: [(frames after the green, the line split)]."""
    green = run.frame_of("green")
    return [(int(p[1]) - green, p) for p in (line.split() for line in open(run.wd / "handling.txt"))
            if p and p[0] == "F" and int(p[1]) >= green]


def _factors(p) -> list:
    """Each of the 15 cars' working performance over its base (floats), rounded to 3 places (None for a car with no base)."""
    def fl(h):
        return struct.unpack("<f", struct.pack("<I", int(h, 16)))[0]
    return [round(fl(a) / fl(b), 3) if fl(b) else None for a, b in zip(p[OPPONENTS].split(","), p[OPPONENT_BASES].split(","))]


def _opponents_factor(alone, x, players: int):
    """The opponents' factor (weather.handling's `opp`: every car but the player x HandlingTune.opponents in RAIN): at the first
    handling line after the green at which the one-cabinet reference's 15 opponents all carry one factor other than 1 (the stub has
    run), on the linked cabinet `x` at the same distance from its green the cars the other players drive (the first players - 1 after
    the player: their performance comes over the link, unscaled, 1.0) and the reference's factor on every other car. The game's own
    changes of a car's working performance during the race move single cars off the factor later on every set (seen on the reference
    and the linked cabinets alike): the comparison is at that first moment."""
    ref = _handling(alone)
    at, factor = next((k, f[0]) for k, p in ref for f in [_factors(p)] if len(set(f)) == 1 and f[0] not in (None, 1.0))
    line = next(p for k, p in _handling(x) if k >= at)
    return factor, _factors(line), [1.0] * (players - 1) + [factor] * (16 - players)


def test_a_linked_reverse_rain_race_is_the_one_cabinet_one_on_every_cabinet(std, tmp_path):
    """Two cabinets, Island REVERSE RAIN, against a one-cabinet run of the same picks: at "green" on every cabinet the tile table,
    the spawn list, the checkpoint record, the lap count, the direction flag and the weather byte are the reference's, and the time
    record's words are the reverse entry's one-cabinet variant at the cabinet's level (the variant the reference races; the linked
    game's level is the arcade's linked one, A1's ruling, which on this set is not the one-cabinet game's: the reference's initial time
    differs, so the words are taken from the set's own tables as tests/test_link_records_mame.py does); the storm is loaded and its
    switch reads 1 on every pass from the green to the run's end (storm_log.lua); rain is drawn (rain_records.lua); the wet
    handling's cells at the green and the opponents' factor are the reference's (handling_log.lua, `_opponents_factor`); the rain's
    sound command (B077) is sent (sound_log.lua). The lightning's moments are each cabinet's own: not compared (D8). The flag and the weather byte hold the settled values on every frame from the result (sub-state 5) to the load
    (nothing between the apply and the load clears them)."""
    from tests.pack_sets import layout as storm_layout
    from vrtools.arcade.course import DIRECTION_RAM
    from vrtools.arcade.weather import WEATHER_BYTE
    from vrtools.mame.runner import parse_storm_log
    from tests.test_link_records_mame import LEVEL, ONE_CABINET, _record
    from vrtools.arcade.directory import decode_directory
    lay = storm_layout("ps2")
    rs = _rs(std)
    d = decode_directory(rs)
    (alone,) = group(std, tmp_path / "one", [_rr_cab(lay, link_id=ring.NO_LINK)], 90)
    runs = group(std, tmp_path / "two", [_rr_cab(lay), _rr_cab(lay)], 90)
    r = check_vote(runs, ALL)
    assert (r.entry, r.direction, r.weather) == (3, 1, 1) and alone.raced == r
    cells = (TILE_TABLE, SPAWN_LIST, CHECKPOINTS)
    want = [alone.cell("green", a, 4) for a in cells] + [alone.cell("green", DIRECTION_RAM), alone.cell("green", WEATHER_BYTE)]
    assert want[-2:] == [1, 1]
    green_cells = [p for k, p in _handling(alone)][0]
    for x in runs:
        factor, got, want_f = _opponents_factor(alone, x, len(runs))
        assert got == want_f, (x.wd.name, "the opponents' factor", factor, got)
    for x in [alone] + runs:
        got = [x.cell("green", a, 4) for a in cells] + [x.cell("green", DIRECTION_RAM), x.cell("green", WEATHER_BYTE)]
        assert got == want, (x.wd.name, [hex(v) for v in got], [hex(v) for v in want])
        level = x.cell("load", LEVEL)                   # the clock's level: the linked game's is the arcade's linked one (A1's ruling),
        want_record = _record(rs, d[3].reverse.entry, ONE_CABINET, level)       # the one-cabinet game's its own; the record is the
        assert x.time_record() == want_record and x.raced.laps == alone.raced.laps, (x.wd.name, level)   # reverse entry's one-cabinet
                                                                                                         # variant at that level
        storm = [s for s in parse_storm_log(x.wd / "storm.txt").passes if s.frame >= x.frame_of("green")]   # to the run's end
        assert storm and {s.switch for s in storm} == {1} and storm[0].loads >= 1, (x.wd.name, "the storm", storm[:1])
        recs = [line.split() for line in open(x.wd / "records.txt") if line.startswith("R ")]
        assert any(int(p[14]) > 0 for p in recs), (x.wd.name, "no rain drawn")
        line = [p for k, p in _handling(x)][0]
        assert [line[k] for k in HANDLING_CELLS] == [green_cells[k] for k in HANDLING_CELLS], (x.wd.name, "the wet handling's cells")
        latch = [p for p in (line.split() for line in open(x.wd / "sound.txt")) if p and p[0] == "S"]
        words = {(latch[i][2] + latch[i + 1][2]).upper() for i in range(len(latch) - 1)}
        assert "B077" in words, (x.wd.name, "the rain's sound command not sent")
    for x in runs:
        f = _f_lines(x)
        result = min(k for k, p in f.items() if p[3] == "10" and int(p[4]) >= 5 and k > x.link_frame)
        held = {(int(p[10]), int(p[11])) for k, p in f.items() if result <= k <= x.frame_of("load")}
        assert held == {(1, 1)}, (x.wd.name, "the direction or the weather changed between the apply and the load", held)


def test_a_linked_reverse_record_goes_to_the_reverse_table(std, tmp_path):
    runs = group(std, tmp_path, [Cab(entry=3, direction=1), Cab(entry=3, direction=1)], 300, drive=Drive(one_lap=True, winner=0))
    r = check_vote(runs, ALL)
    assert (r.entry, r.direction, r.weather) == (3, 1, 0)
    table = ranking.REVERSE_TABLES[3 - 3]
    assert runs[0].table_writes() and all(table <= a < table + ranking.TABLE_BYTES for a in runs[0].table_writes())


def test_a_linked_rain_race_records_nothing(std, tmp_path):
    from vrtools.arcade.weather import WEATHER_BYTE
    watch = ((WEATHER_BYTE, 1),)
    runs = group(std, tmp_path, [Cab(entry=3, weather=1, watch=watch), Cab(entry=3, weather=1, watch=watch)], 300,
                 drive=Drive(one_lap=True, winner=0))
    r = check_vote(runs, ALL)
    assert (r.entry, r.direction, r.weather) == (3, 0, 1)
    assert [x.table_writes() for x in runs] == [[], []]
    assert runs[0].cell("end", WEATHER_BYTE) == 1


def test_no_choice_reaches_the_next_game(std, tmp_path):
    """After Island REVERSE RAIN a second linked game whose players steer nothing races NORMAL, DRY; in the attract between them (the
    last frame before the second game's coin: the game's attract entry clears the word two video frames after link_cab.lua's
    "attract" event, and GATE turns nonzero after it, measured on this test's first run) the direction word (the flag, DIR_PHASE, the
    weather byte, DIR_SHOWN) reads 0 and GATE is nonzero on every cabinet."""
    from tests.link_votes import cells
    cabs = [Cab(entry=3, direction=1, weather=1, again=Cab(entry=3)) for _ in range(2)]
    runs = group(std, tmp_path, cabs, 240, drive=Drive(one_lap=True, winner=0))
    r = check_vote(runs, ALL)
    assert (r.direction, r.weather) == (1, 1)
    for x in runs:
        assert x.second is not None and x.second.raced is not None, (x.wd.name, "no second game")
        assert (x.second.raced.direction, x.second.raced.weather) == (0, 0), (x.wd.name, x.second.raced)
        at = x.second.frame_of("coin")
        assert x.frame_of("attract") < at, x.wd.name
        f = _f_lines(x)
        p = f[max(k for k in f if k < at)]
        assert [int(p[10]), int(p[14], 16), int(p[11]), int(p[16], 16)] == [0, 0, 0, 0], (x.wd.name, p)
        gate = [c for k, c in cells(x) if k < at][-1]
        assert gate[0] != 0, (x.wd.name, "GATE is 0 in the attract")


def test_a_group_that_is_not_all_ours_races_normal_and_dry(std, nolink, tmp_path):
    """A std cabinet that picked REVERSE and RAIN beside a --no-link one: on it the template's original, direction 0, weather 0,
    the arcade's lap count."""
    from vrtools.arcade.directory import FALLBACK, decode_directory
    d = decode_directory(_rs(std))
    ours, them = runs = linked.run_group(std, tmp_path, [Cab(entry=3, direction=1, weather=1), linked.Cab(entry=3, rom_dir=nolink)], 90)
    _ok(runs)
    assert (ours.raced.template, ours.raced.direction, ours.raced.weather, ours.raced.laps) == (d[3].template, 0, 0, linked.ARCADE_LAPS)
    assert ours.raced.entry == FALLBACK[d[3].template]
