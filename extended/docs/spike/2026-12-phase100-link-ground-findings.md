# Phase 100 (linked play, stage A0): the ground's findings

Stage A0 of linked play (`docs/superpowers/plans/2026-12-02-linked-play.md`, Task A0; its stage plan
`docs/superpowers/plans/2026-12-02-linked-stage-A0-ground.md`). What the harness re-measured on this tree's PS2 Tracks set before
any test relied on it, the room for the link layer (design D9), the estimate of its size and the blocks proposed for A1-A3.

The set: this tree's standard build of the PS2 Tracks set (`vrtools build --pack ps2`), which at A0 is v0.6.1's set member for member
(the layer writes nothing yet; compared member for member, 43 members, none differ), and the same set built with `--no-link`
(`tests/test_link_sets_build.py`). MAME 0.289, headless, at most four instances at once, `VR_MAME_JOBS=4`. Runs under
`out/p100link/A0/` of the main checkout (scratch, never committed): `scratch/runs/<run>/i<k>/` (one folder a cabinet: `link.txt`,
`frames.txt`, `stale_list.txt`, `race.txt`, `c.txt`), each made by `tests/linked.py`'s `run_group`. Frames are each instance's own,
counted from 1 at its first frame end; "L+n" is n frames after that cabinet's link-up. Marks as the recons': [O] observed (run
named), [R] read in the code, [I] inferred.

## 1. The link-up by itself [O]

The 19 Nov recipe ([Nov] Q1: LINK ID MASTER on cabinet 0 and SLAVE on the others, written with the game's own settings check; a
loopback ring with frame sync) links this tree's set with no help: every cabinet of every run passed NETWORK CHECKING by itself.

| run | cabinets | picks | link-up frame of each instance | raced (entry, template, direction, weather, car, laps) |
|---|---|---|---|---|
| `pair1` | 2 | Island, Island | 242, 257 | 1, 0, 0, 0, 0, 4 on both |
| `pair2` | 2 | Island, Island | 243, 244 | 1, 0, 0, 0, 0, 4 on both |
| `four1` | 4 | Mountain x 2, Beltway x 2 | 243, 245, 256, 243 | 1, 0, 0, 0, 0, 4 on all four |

Two Islands race Bay Bridge (the vote carries the template; sub-state 5 writes the template's original into the menu entry,
[Dec] Q1); Mountain (template Acropolis) two against Beltway (template Bay Bridge) two is a tie that Bay Bridge's priority wins
([Nov] Q2). Every settings file was made by a first headless boot of the cabinet's own set (`ring.run_ring`, 25 emulated s).

## 2. The coin and START after the link-up [O]

The recon's schedule is kept (coin at L+700, START at L+800) and re-measured: the coin alone opens the select. On every cabinet of
`pair1`, `pair2` and `four1` the mode byte reads 0x03 at L+701, 0x0a at L+712, 0x0f at L+714 and 0x10 at L+717; the select
entity's handler is the course select's (choosing) from L+718. START at L+800 (held 10 frames) falls inside the select and is
released long before any lock, as autoplay.lua's START 120 frames after its coin is (the transmission stays automatic). The wheel is
held at 128 from the coin to 15 frames after START (the game samples the steering centre around the coin and START), then on the
pick. The course lock came at L+868 on every cabinet (the shown entry stable for 30 frames, the wheel held 50); `settled` (the
select's sub-state at 5 or more) at L+940-944; the load's last frame at L+1171-1175; the green at L+1432-1436.

One cabinet (LINK ID NO LINK, counted from the boot: `one1`, Island REVERSE RAIN COUPE, every screen pressed): the select at
frame 716, the four locks at 867, 891, 941 and 1007, `settled` (sub-state 6 there) at 1075, the load's last frame 1208.

## 3. What repeats run to run [O]

`pair1` and `pair2` are the same pair twice (two Islands, the `--no-link` build's set, 60 s). Counted from each cabinet's link-up:

- `Raced` equal on both cabinets and in both runs;
- every event frame equal (coin 700, START 800, the lock 868, `settled` 942 and 940, the load 1173 and 1171, the green 1434 and
  1432: the follower one logic frame ahead of the leader on these two, both runs);
- the whole per-frame timeline from the coin to the run's end equal on each cabinet: the next mode, the mode, the sub-state, both
  countdowns and the `Raced` cells, 2 509 frames compared on cabinet 0, 2 495 on cabinet 1, none differ.

The link-up frames differ (242 / 257 against 243 / 244): counted from the boot nothing is comparable, counted from the link-up
everything above is. So `same_race` asserts the `Raced` cells only, the game's own outcome of the select, on every linked cabinet;
event frames are asserted from the link-up only where the driver sets them (the coin). Byte-exact RAM is never asserted (the
master's car's float low bits, [Nov] Q1).

## 4. Where the load's passes fall [O]

The `load` moment is the last frame end at which the next mode reads 0x11 (the lock pass; `Raced` is read there, before anything
of the race has run: race_end.lua writes the lap count only from the next mode's 0x12). Then comes the course load's own long pass
(47-57 ms), and the list it ends on is written a second time by a later pass (the load submits twice, cars stage 0 plan §1).

**The window** (`linked._window`, the session lead's ruling: a linked cabinet is held to the one-cabinet rule of this project's rate
tests, `tests/test_frame_rate.py`'s `Run.start` / `Run.stretch` and `_stale`): it starts on the pass right after the course load's
own (that pass included) and ends, excluded, at the earlier of the race's end and 120 frames before the group's first exit as the
cabinet saw it. The stale pass excused (section 10, the session lead's second ruling): On a linked cabinet (LINK ID not NO LINK), at most one stale pass among the first two passes after the course load's own
(long) pass is excused, and only before the green (`linked.LINKED_LOAD_PASSES`); a second stale pass among the two, any stale
pass from the third pass on, and any at or after the green are reported. A one-cabinet run keeps the one-cabinet rule: only
the pass right after the course load's own, if stale. (A first version started at the mode
byte's first 0x12 + 4, the [Dec] Q3 recon's window, which excused the passes up to two after the load: replaced.)

**What the rule finds [O]:** the repeated list after the course load falls on the pass right after the long pass on every
one-cabinet race (excused): `one1` 1210 / 1212, `again1` 1210 / 1212 and its second game 6970 / 6972, the four
`test_the_driver_answers...` runs, the RAM test's one-cabinet game. On a linked cabinet it falls there on about half the
cabinets, and on the pass two after the long pass on the others, which the one-cabinet rule alone would report as **one stale display list**, on the
`--no-link` set (v0.6.1's game, the arcade's own linked load, nothing of the layer): `pair1` cabinet 0 (1417 / 1421), `pair2`
cabinet 0 (1418 / 1422), `four1` cabinets 1, 2, 3 (1424, 1435, 1422), and in the tests' own runs (the four-cabinet test's cabinet 0,
the RAM test's four cabinets 1-3). Per cabinet it is one picture, the one after the load's first race pass; nothing else is stale in
any window. Measured on the original arcade set too (section 10), it is the arcade's own linked load, excused by the rule above. Beyond it:
no overrun, no list skipped, budget 10 500 on every pass of every run; the worst logic pass 14.4 ms DRY at four cabinets
(`four1`), 17.5 ms in `one1` (RAIN, the storm's guard). The results, the attract and a next game are outside every window (`again1`
showed stale lists at 5792, the attract's load, and 6504 / 6506, the second game's select).

## 5. The fourth anti-goal [O]

Every `run_group` reads the own frame's vote byte (+0x10a) on every frame from each linked cabinet's link-up: it never read above 2
in any run of this stage.

## 6. A ring that loses an instance

Not seen in this stage (no run was killed from outside). Decided: `run_ring` runs the whole ring once more from its work directories
as they were (a MameKilledWarning), as `run_mame` does for one run; a second loss raises.

## 7. The room (D9) [O]

`link.layout.room` on the standard build: every run of 96 or more erased bytes outside every block the weather, the cars, main and
the reverse annex declare.

| ROM | total | runs (start, bytes) |
|---|---|---|
| program | 8 208 | 0x2855e0 7 232; 0x2be660 592; 0x283fb0 256; 0x2dff80 128 |
| boot | 5 498 | 0xfdf520 2 784; 0xfff6e0 1 984; 0xfe700c 512; 0xffef26 218 |

(The master plan's own read, by the same method, gave the same figures.)

**The estimate** (the stage plan, section 5, from the sizes of the comparable routines the tree assembles: `dirlock` 111, `dirsel`
160, `dirdone` 86; `wxsel` 388, `wxdir` 66, `wxdone` 22, `wxgate` 40, `wxshow` 72 and its text 28; `carsel` 446, `cardone` 44;
`start` 243): A1 about 1 060 bytes, A2 450, A3 240, 1 750 in all; with 40 % for what the comparison misses, **2 500 bytes**. The stop
rule asks a single run of 1.5 times that, 3 750 bytes: the program ROM's run at 0x2855e0 holds 7 232. No stop.

**The blocks proposed** (code and tables in the program ROM, which is always mapped; the boot ROM's runs kept in reserve):

| stage | block | space | start | bytes |
|---|---|---|---|---|
| A1 | the course: picks, signature, tally and draw, settle, apply, gate, result screen | program | 0x2855e0 | 0x1000 |
| A2 | direction and weather: the screens when linked, the countdown, the result line | program | 0x2865e0 | 0x600 |
| A3 | the car: CAR SELECT when linked, its word, the record's mark | program | 0x286be0 | 0x400 |
| A1-A3 | the cells (A1 0x51f800..0x51f87f, A2 ..0x51f8bf, A3 ..0x51f8ff) | ram | 0x51f800 | 0x100 |

They fill 0x2855e0..0x286fe0, 6 656 of the run's 7 232 bytes (576 left at its end); each stage's block is about twice its share of
the estimate.

## 8. The RAM block [O]

The block proposed, 0x51f800..0x51f8ff, under a write tap from each instance's first frame (memtrace.lua, exact addresses) through
the boot, the attract, a four-cabinet linked game (Island picked: Bay Bridge raced, one lap, race_end.lua) to the attract after its
race (link-up at 227-246, the race's end at 5565-5584, the attract's first load at 6024-6043, the winner's at 7962 after its name
entry), and a one-cabinet game in RAIN in a new car (Mountain, the PROTOTYPE, raced: entry 4, RAIN, car 2), in the same test run
(`test_the_link_ram_block_is_free`, and before it the same runs as scratch, `ram1`):

- every cabinet saw exactly 128 writes, all in its third frame, all by one instruction (0xfe1469): the boot's clear of the work RAM,
  each halfword of the block written once; not one write after it, on any cabinet, to the run's end;
- every byte of the block read 0 at every moment (`settled`, `load`, `green`, and `end` on the four).

No tap can see "no write" through the boot: the boot's clear writes every halfword of the work RAM, this block's too (the cars'
probe of 0x51f000 asked for no nonzero word for the same reason). The test asserts the clear's shape (one instruction, the first
frames, each halfword once) and nothing after it. The block is free.

## 9. The recons' values

Both recon documents passed the export guard's patterns. The values read from the game's data that they held (beyond addresses,
sizes, counts, indices and measured times) were replaced by words on this branch, on the session lead's ruling: [Nov] Q1's
settings block tag and version word and the network check's status values, [Nov] Q2's tie-break bytes and the shared countdown's
starting value, the status value the game busy-waits on, and [Dec]'s copied clock's cap. The originals stay on the recon branch.

## 10. The repeated picture after a linked load: the arcade's own set against this tree's [O]

The session lead's measurement (A0, rulings round 2). The same harness (`tests/linked.py`, the same `stale_list.lua` log) on the
ORIGINAL arcade set (no patch at all: `orig_*`, the picks by the wheel, 0 Big Forest, 175 Bay Bridge, 255 Acropolis, some coins
30-60 frames later) and on the `--no-link` set (the runs of sections 1-4 and the harness tests' own runs; `pair1`, `pair2` and
`four1` ran on the tree's pre-change build, the same files member for member), plus one cabinet alone on each set. Runs under
`out/p100link/A0/stale/` and the earlier ones. For each cabinet: the course load's own pass (the first pass at or after the
`load` moment, the long one), every stale pass from it to the race's end (or to 120 frames before the run's end), its distance in
passes from the load's own pass (+1: the pass right after it), and the green with its distance.

**The original arcade set** (8 groups, 24 linked cabinets; then one cabinet alone on each set, `orig_one` and `nolink_one`):

| run | cabinet | course load's own pass | stale passes from it to the race's end (distance in passes) | green (distance) |
|---|---|---|---|---|
| `orig_p1` | i0 | 1418 | 1422 (+2, before green) | 1677 (+130) |
| `orig_p1` | i1 | 1417 | 1419 (+1, before green) | 1676 (+130) |
| `orig_p2` | i0 | 1418 | 1420 (+1, before green) | 1677 (+130) |
| `orig_p2` | i1 | 1413 | 1415 (+1, before green) | 1672 (+130) |
| `orig_p3` | i0 | 1476 | 1478 (+1, before green) | 1735 (+130) |
| `orig_p3` | i1 | 1477 | 1479 (+1, before green) | 1736 (+130) |
| `orig_p4` | i0 | 1458 | 1462 (+2, before green) | 1717 (+130) |
| `orig_p4` | i1 | 1461 | 1463 (+1, before green) | 1720 (+130) |
| `orig_f1` | i0 | 1427 | 1431 (+2, before green) | 1686 (+130) |
| `orig_f1` | i1 | 1429 | 1431 (+1, before green) | 1688 (+130) |
| `orig_f1` | i2 | 1419 | 1421 (+1, before green) | 1678 (+130) |
| `orig_f1` | i3 | 1426 | 1428 (+1, before green) | 1685 (+130) |
| `orig_f2` | i0 | 1419 | 1421 (+1, before green) | 1678 (+130) |
| `orig_f2` | i1 | 1424 | 1426 (+1, before green) | 1683 (+130) |
| `orig_f2` | i2 | 1427 | 1429 (+1, before green) | 1686 (+130) |
| `orig_f2` | i3 | 1416 | 1418 (+1, before green) | 1675 (+130) |
| `orig_f3` | i0 | 1479 | 1481 (+1, before green) | 1738 (+130) |
| `orig_f3` | i1 | 1485 | 1487 (+1, before green) | 1744 (+130) |
| `orig_f3` | i2 | 1492 | 1494 (+1, before green) | 1751 (+130) |
| `orig_f3` | i3 | 1491 | 1493 (+1, before green) | 1750 (+130) |
| `orig_f4` | i0 | 1474 | 1476 (+1, before green) | 1733 (+130) |
| `orig_f4` | i1 | 1466 | 1468 (+1, before green) | 1725 (+130) |
| `orig_f4` | i2 | 1464 | 1466 (+1, before green) | 1723 (+130) |
| `orig_f4` | i3 | 1471 | 1473 (+1, before green) | 1730 (+130) |
| `orig_one` | i0 | 1070 | 1074 (+2, before green) | 1329 (+130) |
| `nolink_one` | i0 | 1184 | 1186 (+1, before green) | 1443 (+130) |

**The `--no-link` set** (9 groups: 5 pairs, 4 fours, 26 linked cabinets; its cabinets alone are `nolink_one` in the table
above, and `one1`, 1210 / 1212 (+1)):

| run | cabinet | course load's own pass | stale passes from it to the race's end (distance in passes) | green (distance) |
|---|---|---|---|---|
| `pair1` | i0 | 1417 | 1421 (+2, before green) | 1676 (+130) |
| `pair1` | i1 | 1430 | 1432 (+1, before green) | 1689 (+130) |
| `pair2` | i0 | 1418 | 1422 (+2, before green) | 1677 (+130) |
| `pair2` | i1 | 1417 | 1419 (+1, before green) | 1676 (+130) |
| `four1` | i0 | 1420 | 1422 (+1, before green) | 1679 (+130) |
| `four1` | i1 | 1420 | 1424 (+2, before green) | 1679 (+130) |
| `four1` | i2 | 1431 | 1435 (+2, before green) | 1690 (+130) |
| `four1` | i3 | 1418 | 1422 (+2, before green) | 1677 (+130) |
| test pair (1st session) | i0 | 1418 | 1422 (+2, before green) | 1677 (+130) |
| test pair (1st session) | i1 | 1416 | 1418 (+1, before green) | 1675 (+130) |
| test four (1st session) | i0 | 1420 | 1422 (+1, before green) | 1679 (+130) |
| test four (1st session) | i1 | 1401 | 1405 (+2, before green) | 1660 (+130) |
| test four (1st session) | i2 | 1414 | 1418 (+2, before green) | 1673 (+130) |
| test four (1st session) | i3 | 1415 | 1419 (+2, before green) | 1674 (+130) |
| test pair (final session) | i0 | 1418 | 1422 (+2, before green) | 1677 (+130) |
| test pair (final session) | i1 | 1412 | 1414 (+1, before green) | 1671 (+130) |
| test four (final session) | i0 | 1419 | 1423 (+2, before green) | 1678 (+130) |
| test four (final session) | i1 | 1424 | 1426 (+1, before green) | 1683 (+130) |
| test four (final session) | i2 | 1436 | 1438 (+1, before green) | 1695 (+130) |
| test four (final session) | i3 | 1430 | 1432 (+1, before green) | 1689 (+130) |
| test pair (rulings session) | i0 | 1417 | 1421 (+2, before green) | 1676 (+130) |
| test pair (rulings session) | i1 | 1419 | 1421 (+1, before green) | 1678 (+130) |
| test four (rulings session) | i0 | 1421 | 1425 (+2, before green) | 1680 (+130) |
| test four (rulings session) | i1 | 1417 | 1419 (+1, before green) | 1676 (+130) |
| test four (rulings session) | i2 | 1407 | 1409 (+1, before green) | 1666 (+130) |
| test four (rulings session) | i3 | 1421 | 1423 (+1, before green) | 1680 (+130) |

**What it shows.** Every linked cabinet of every run, on both sets, has exactly one stale pass, on the first or the second pass after
the course load's own, always some 128 passes before the green; nothing else is stale to the race's end. The second pass:

| set | pairs (cabinets with it on +2) | fours | all | which cabinet |
|---|---|---|---|---|
| original arcade set | 2 of 8 (`orig_p1`, `orig_p4`) | 1 of 16 (`orig_f1`) | 3 of 24 | cabinet 0 (the master) each time |
| `--no-link` set | 5 of 10 (cabinet 0 of every pair) | 8 of 16 (3, 3, 1, 1 a run) | 13 of 26 | cabinet 0 in the pairs; any in the fours |

One cabinet alone: the original set's repeats on the SECOND pass (`orig_one`: 1070 / 1074, +2); this tree's sets on the first
(`nolink_one` 1184 / 1186, `one1` 1210 / 1212, every one-cabinet run of the stage).

So the arcade's own set does repeat a picture on the second pass after a linked load, at both sizes, and even alone; but on a
smaller share of cabinets (3 of 24 against 13 of 26; at four cabinets 1 of 16 against 8 of 16) and only on the master. The picture
looked mixed to the builder; **the session lead ruled: excuse it, as the arcade's own linked load** (on both sets every linked
cabinet shows exactly one stale pass, on the first or the second pass after the load's long pass, well before the green, and nothing
else; the arcade's own set shows the second pass too). The rule (`tests/linked.py`, the stage plan, the report, the same words):
On a linked cabinet (LINK ID not NO LINK), at most one stale pass among the first two passes after the course load's own
(long) pass is excused, and only before the green (`linked.LINKED_LOAD_PASSES`); a second stale pass among the two, any stale
pass from the third pass on, and any at or after the green are reported. A one-cabinet run keeps the one-cabinet rule: only
the pass right after the course load's own, if stale.
The share of second-pass repeats is higher on this tree's set (13 of 26 against 3 of 24): noticed, not hidden.
