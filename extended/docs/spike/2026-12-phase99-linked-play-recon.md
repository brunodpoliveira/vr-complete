# Phase 99 recon: linked play on today's PS2 Tracks set (two, three and four cabinets), before a design

Recon only: no product code changed (nothing under `vrtools/`, `tests/`, `public/`). Throwaway scripts under `spike/p99/` on branch
`phase99-linked-recon` (cut from main 2b76e0d, with the 19 Nov recon cherry-picked beside it: `docs/spike/2026-11-phase84-linked-play-recon.md`,
`spike/p84/`). Scratch (logs, snapshots, dumps, never committed) under `out/p99link/` of the main checkout. The set: v0.6.1's second
set, a copy of `out/p98lamps/release/set2/` in `out/p99link/set2/`; the original arcade set (`$VR_ROMDIR`) only for code comparisons.
MAME 0.289, headless (`-video none`), at most four instances at a time.

Why (brief, 2 Dec): two players on a twin cabinet (two MAME linked over a local network), four as a stretch, with the added courses,
reverse, rain and the car choice; one car for the whole race, voted like the course, the direction and the weather; ties settled by a
random draw among the tied picks; the PS2 Tracks set first.

Marks: **[O]** observed in a run (log named, all under `out/p99link/`), **[R]** read in the code (address named), **[I]** inferred,
**[?]** not established.

## Summary

- **Q1, the recipe still works [O].** The 19 Nov recipe (LINK ID in the I/O board EEPROM with its CRC, a `-comm_localhost /
  -comm_remotehost` ring, `-comm_framesync`) links two instances of today's set; both pass NETWORK CHECKING by themselves and link
  at frame 223-305. Each cabinet shows the six-entry course row and picks on its own; **COURSE DIRECTION, COURSE WEATHER and CAR
  SELECT never open**; the race is always the **original of the vote's template**, normal, DRY, F-1, 4 laps, and the cabinets
  always agree (Island+Island raced Bay Bridge; Mountain+Beltway Bay Bridge; Big Forest+Mountain Big Forest; Beltway+Acropolis Bay
  Bridge). COURSE IS SELECTED still highlights a slot by data index with broken palettes (19 Nov defect, unchanged).
- **Q2, three and four cabinets work [O].** Rings of 3 and 4 (one MASTER, the others SLAVE) pass NETWORK CHECKING, get ids 1..N,
  share one course select (one leader tallies, its roster lists every id), race together (POSITION "n/3", "n/4") and the majority
  and tie rules hold (4 cabinets 2-2 AC/BB raced BB; 3-1 majority AC). Lockstep speed is the host's (300-350 % at 2, 3 and 4 on
  this machine). Nothing broke at 3 or 4; the leader's per-member bytes grow into +0x116.. at 4 (Q4).
- **Q3, the frame holds at 2 and 4 [O].** With entry, direction, weather and car forced on every cabinet (a write/read-tap
  stand-in for a settled vote, Q3), Island and Mountain in RAIN, F-1 and PROTOTYPE, Island reverse RAIN PROTOTYPE and Island DRY
  F-1: **no stale display list, no overrun, no list skipped, budget 10 500 on every cabinet**; worst logic pass 17.58 ms (RAIN,
  the storm's guard, the same as one cabinet: 17.47-17.58), DRY 11.29 ms (one cabinet 10.95); worst need 9 603 (one cabinet's worst
  8 644), under 10 100. A linked rival costs about +100 records a frame at the median and no measurable time (rivals replace CPU
  cars: the grid stays 16). Rivals are drawn with the forced car's objects.
- **Q4, what travels [R][O].** The boot ROM's link code is the original's byte for byte except the patch's known sites (Q4), so
  the 19 Nov frame layout holds. On this set **135 frame bytes travel unused and survive the round trip with 2 cabinets, 133 with 4**
  (the leader's +0x116/+0x117 become member data); the master's header bytes 0x07, 0x0a..0x0f reach every slave. The 57-byte run
  +0xc8..+0x100 and the 39-byte run +0x11d..+0x143 are free at 2 and 4.
- **Q5, where today's code leaves the one-cabinet path [O][R].** Five places matter: the course lock's `olock` (0x28f5d0) keeps the
  three screens closed; sub-state 5's `mov.h FE3FBA[PC](R0), 501940` (0xfe3f66) replaces the menu entry by the template's original;
  the select start's `dirclear`/`carclear` leave the direction word and the car at 0 and nothing sets them; the storm's switch tests
  LINK ID (0xfff14e); the cars' hooks test it twice (0x28b74b, 0x28b9e1). Forcing exactly those (Q3) gave a converted, reverse,
  RAIN, PROTOTYPE linked race with nothing else changed. `dirlock`'s test (0x27b0f9) is dead code on this set; the linked race loads
  through `bank` (0xfe415b, mode 0x11), not the `bankdemo` sites.
- **Q6, the end of a linked race [O].** The race ends for everyone when the first cabinet crosses the line: the others show RESULT
  n-th (and GAME OVER) at once. Only the winner gets GOAL, the record test and the name entry, and **its time goes into the table
  of the course that cabinet picked** (`0x40fc68`, set from its own wheel), not the course raced; the car mark is the F-1. **The race
  clock is one for the group**: the group's first member counts it down (0xfe4777) and sends it in +0xc4, every other cabinet copies
  it each frame (0xfe47b3); a cabinet's own clock cannot run out alone (a poked clock was replaced the next frame).
- **Q7, over a network [R][O].** `-comm_framesync` busy-waits in the vblank for the token, with no timeout. Through a delaying relay
  on the loopback: a ring round trip of 8 ms keeps 100 % speed, 16 ms gives 80 %, 32 ms 48 %, 66 ms 26 % (slower, never out of
  step); a 2-s stall froze both instances and the link survived; a closed hop dropped both to standalone; a write into a closed hop
  killed one MAME with SIGPIPE.

**What would change a design built on the decisions under "Why"** (detail in "Design notes" at the end):
1. The ranking id must be set from the settled result on every cabinet (today the winner's own pick names the table); and since only
   the winner records, a linked RAIN race or a reverse one goes through the same gates as one cabinet only if the flag and the weather
   byte are the settled ones at the race end.
2. The clock is the group leader's: the cars' clock factor (`a_scale`, once a load) acts on the clock-keeper's copy only; with one car
   for the race that is the same on every cabinet, so "one car" is not only the simplest choice, it is the one that keeps the clock fair.
3. The tally is the leader's, and the leader is not the master (the first cabinet into the select leads, `q6_end2_n2`): the random
   draw must be made once, by the leader, and sent; CPU opponents run per cabinet, so no shared random seed can be assumed.
4. The menu entry must travel (template only today); a free byte in +0xc8..+0x100 per cabinet, the leader's results beside it.
5. A stalled peer freezes every instance (framesync has no timeout); a closed peer drops the link to standalone, and on macOS a write
   to a closed socket killed a MAME (SIGPIPE, Q7). Full speed needs the ring's total latency under roughly 10 ms.

## Q1. The 19 Nov recipe on today's set

**Run [O].** `spike/p99/linked.py` (p84's launcher with the harness's own `runner.mame_command`, ports in 47000-47999 checked free,
every pid recorded) and `spike/p99/linked.lua` (p84's logger plus the direction word, the car byte, the lap count and four slots),
driven by `spike/p99/vote.py` (coin L+700, START L+800, the wheel, the gas at L+1100; frames from the link-up). Wheel values of the
six-entry wheel: `select.wheel_for(e, 6)` = 91, 106, 120, 135, 150, 165 for Big Forest, Bay Bridge, Acropolis, Island, Mountain,
Beltway. Outcomes by `spike/p99/outcome.py`, sheets by `spike/p99/sheet.py` (`<run>/sheet.png`: the select, the lock, COURSE IS
SELECTED, the race intro, the race; top row the master).

| run | master picks | slave picks | votes (+0x10a) | raced on both (0x501940 / 0x501934) | direction, weather, car, laps |
|---|---|---|---|---|---|
| `q1_isl_isl` | Island | Island | BB, BB | entry 1 Bay Bridge / 0 | 0, 0, 0, 4 |
| `q1_mtn_belt` | Mountain | Beltway | AC, BB (tie) | entry 1 Bay Bridge / 0 | 0, 0, 0, 4 |
| `q1_bf_mtn` | Big Forest | Mountain | BF, AC (tie) | entry 0 Big Forest / 2 | 0, 0, 0, 4 |
| `q1_belt_ac` | Beltway | Acropolis | BB, AC (tie) | entry 1 Bay Bridge / 0 | 0, 0, 0, 4 |

- Link-up at frames 223-305 of each instance; the race loads on both within 2-4 frames of each other counted from the link-up [O].
- What each cabinet shows [O] (sheets): the course select with the six-entry row (a window of three, the cursor its own), its own
  lock look (the yellow frame), then COURSE IS SELECTED! READY TO GO! with **the leftmost or middle slot of its current window
  highlighted with grey/garbled palettes** (by data index, the 19 Nov defect), then the race. WAITING FOR CHALLENGERS is not in the
  sheets (both locked on the same frame).
- **The direction word 0x502294..97 and the car byte 0x51f000 stay 0 from the coin to the race on both cabinets** (S lines of every
  q1 run): COURSE DIRECTION, COURSE WEATHER and CAR SELECT are bypassed (Q5 for where).
- Which course is raced: the vote is on the template (Island and Beltway count as Bay Bridge, Mountain as Acropolis) and
  sub-state 5 writes the template's original into the menu entry (0xfe3f66, Q5). The ties go BF > BB > AC as on 19 Nov.
- Both cabinets agree on everything raced [O].

## Q2. Three and four cabinets

**Runs [O].** `q2_three` (Island, Mountain, Mountain), `q2_four_tie` (Mountain, Mountain, Beltway, Beltway), `q2_four_maj`
(Island, Mountain, Mountain, Big Forest); `spike/p99/vote.py` with one cabinet spec each; at most these 3 or 4 MAME at once.

- **NETWORK CHECKING** passes by itself on all; ids 1 (master), 2, 3, 4 in the order of the ring (share byte +2), count 3 or 4 (+3)
  [O]. MAME's simulation numbers the slaves as the 0xff token passes them (`m1comm.cpp` `comm_tick`) [R].
- **One select for all**: the master (first in the select here) leads; its frame lists the roster: +0x101 = 3 / 4, +0x102.. =
  01 02 03 (04); each follower's +0x10e names leader 1 [O].
- **Tally** by the leader only (0xfe3fc0, counters 0x5019c2/c4/c6, mask 0x5019c0: the original's code, Q4) [R]: 3 cabinets,
  BB 1 / AC 2: Acropolis; 4 cabinets, AC 2 / BB 2: Bay Bridge (the tie's priority); 4 cabinets, BB 1 / AC 2 / BF 1: Acropolis [O].
- **Race together**: every cabinet raced the result, POSITION 4th/4 .. 1st/4 (sheets), and the remote players' cars are drawn
  (Q3's snapshots) [O].
- **Speed**: 60 emulated s in 20 s wall at 2, 3 and 4 cabinets, MAME's "Average speed" 323-349 % each (`q1_isl_isl` 340 %,
  `q2_three` 347-349 %, `q2_four_tie` 338-342 %); in the Q3 races 228-291 % (one cabinet 228-265 % with four singles at once). The
  lockstep costs nothing visible on the loopback; the speed is the host's [O].
- **What changes at 3-4 [O][R]**: the leader's member lists fill +0xb8.. and +0x102.. one byte per member and its per-member bytes
  at +0x114.. reach +0x117 at 4 (Q4); the 3-way tally indexes three counters whatever the cabinet count [R]. MAME's ring: each
  node forwards every other node's 0x1c5-byte message, so a hop carries (N + 2) messages a frame (N frames, 0xfd, 0xfc): about
  1.4 KB at 2 and 2.7 KB at 4, 82-160 KB/s at 60 Hz [R]. Nothing broke at 3 or 4.

## Q3. A linked race's frame, DRY and RAIN, F-1 and a new car

**Method.** `spike/p99/q3.py` runs N cabinets, each with the project's **own `autoplay.lua` unchanged** (coin at its frame 600, the
entry's wheel value, the gas floored from 1400), the autopilot on `tests/test_pack_rate.py`'s line for the course (Island and
Mountain centreline, lookahead 6; reversed for reverse), the clock held (`VR_HOLD_CLOCK`), `frame_rate.lua` and `stale_list.lua`
logging every pass; 200 emulated seconds (about 2 laps), as test_pack_rate. Figures by `spike/p99/q3sum.py` (the project's
`framerate.parse_frame_log`; stale passes as `runner.parse_stale_log` counts them), from the race's first countdown frame + 4 (the
load's pass excepted) to the run's end less 120 frames (-str ends the instances at slightly different moments). Summary of all runs:
`out/p99link/q3sum.txt`.

**The stand-in for a settled vote** (`spike/p99/force.lua`, every linked cabinet alike, armed when mode 0x10's sub-state 0x501180
reaches 5, i.e. when the leader's result is in and every cabinet runs sub-state 5, until the run's end):
- 0x501940 (menu entry): the write from 0xfe3f66 (sub-state 5's template table) replaced by the entry (3 Island, 4 Mountain). Every
  cabinet picked that entry on its wheel, so the vote's data index 0x501934 is the entry's template and the directory's menu path
  serves the entry.
- 0x502294 (direction flag) and 0x502296 (weather byte): every write replaced by the chosen value, and both poked once at the arming.
  Nothing between sub-state 5 and the load writes them in a linked game (no replaced write logged: the linked race loads through
  `bank`, not `bankdemo`; `force.txt`).
- 0x51f000 (car index): every write replaced, poked once at the arming.
- The reads of LINK ID 0x40dc8c by the storm's switch (0xfff14e) and by the cars' `_f1_only` in hook A (0x28b74b) and hook B
  (0x28b9e1) return 0 (read tap by PC; counted in `force.txt`: 0xfff14e about 4 900 a race, 0x28b74b about 5 000, 0x28b9e1 once).
  No other reader of LINK ID sees a changed value; the cell is never written.
- Why fair: a settled vote would leave exactly these cells at these values before the race load on every cabinet, and lift exactly
  these three tests (Q5); the one-cabinet path sets the same cells from its screens. Observed: entry / direction / weather / car
  read (3 or 4, d, w, k) at the race on every cabinet; the storm drew rain, the PROTOTYPE was the player's and everyone's car
  (`t_isl_rain_c2_n2/sheet.png`, `q3_isl_rain_c2_n4/sheet.png`); the reverse runs reached lap 3 on the reverse line (the variant
  was served). The one-cabinet references used the project's own path (LINK ID 0, the screens answered by autoplay:
  `VR_DIRECTION`, `VR_RAIN`, `VR_CAR_PATH=RR`).

**Results [O]** (per cabinet; busy = the V60's logic pass; need = the least budget that skips no list; records = the frame's peak
count, rain included; median / worst):

| race | cabinets | busy median ms | worst pass ms | need median / worst | records median / worst | stale, overrun, skipped |
|---|---|---|---|---|---|---|
| Island DRY F-1 | 1 | 9.61 | 10.95 | 4 196 / 7 852 | 4 419 / 7 876 | 0, 0, 0 |
| | 2 | 9.82-9.88 | 11.18 | 4 337-4 394 / 8 878 | 4 545-4 553 / 8 878 | 0, 0, 0 |
| | 4 | 9.54-9.65 | 11.29 | 4 473-4 732 / 9 142 | 4 687-4 905 / 9 142 | 0, 0, 0 |
| Island RAIN F-1 | 1 | 14.25 | 17.58 | 4 401 / 8 644 | 6 458 / 10 500 | 0, 0, 0 |
| | 2 | 14.41-14.45 | 17.55 | 4 350-4 399 / 9 310 | 6 456-6 518 / 10 499 | 0, 0, 0 |
| | 4 | 14.12-14.23 | 17.52 | 4 480-4 537 / 9 455 | 6 578-6 604 / 10 499 | 0, 0, 0 |
| Island RAIN PROTOTYPE | 1 | 14.19 | 17.53 | 4 176 / 6 904 | 6 251 / 8 878 | 0, 0, 0 |
| | 2 | 14.42-14.47 | 17.56 | 4 412-4 478 / 9 603 | 6 494-6 566 / 10 500 | 0, 0, 0 |
| | 4 | 14.02-14.18 | 17.55 | 4 075-4 381 / 8 711 | 6 179-6 417 / 10 493 | 0, 0, 0 |
| Mountain RAIN F-1 | 1 | 13.92 | 17.47 | 3 885 / 6 634 | 6 108 / 8 693 | 0, 0, 0 |
| | 2 | 13.99-14.05 | 17.51 | 3 741-3 792 / 6 716 | 5 873-6 022 / 8 813 | 0, 0, 0 |
| | 4 | 13.65-13.80 | 17.52 | 3 781-3 903 / 7 529 | 5 974-6 134 / 9 542 | 0, 0, 0 |
| Mountain RAIN PROTOTYPE | 1 | 14.03 | 17.53 | 4 090 / 6 511 | 6 332 / 8 538 | 0, 0, 0 |
| | 2 | 14.11-14.22 | 17.52 | 3 824-3 914 / 7 150 | 6 062-6 177 / 9 301 | 0, 0, 0 |
| | 4 | 13.57-13.86 | 17.54 | 3 559-4 083 / 7 133 | 5 647-6 356 / 9 420 | 0, 0, 0 |
| Island reverse RAIN PROTOTYPE | 1 | 14.18 | 17.52 | 4 538 / 7 532 | 6 658 / 9 375 | 0, 0, 0 |
| | 2 | 14.34-14.38 | 17.54 | 4 640-4 691 / 8 232 | 6 813-6 885 / 10 444 | 0, 0, 0 |
| | 4 | 14.18-14.21 | 17.58 | 4 799-4 972 / 8 460 | 6 949-7 015 / 10 262 | 0, 0, 0 |

Runs: `q3_<course>_<dry|rain>_c<car>_n<cabinets>` (`islr` = Island reverse). Budget 10 500 on every pass of every cabinet.

- **The hard rule holds at 2 and 4 [O]**: no stale display list, overrun counter still, no list skipped; every pass under 18.9 ms;
  every RAIN pass under the storm's cap 17.9 ms (worst 17.58); need at most 9 603 (rule: at most 10 100).
- **RAIN's worst pass is the storm's guard, not the link**: 17.47-17.58 ms in every RAIN run, one cabinet or linked; the guard fills
  the pass up to its bound [R: carrier.py's docstring]. The honest cost is DRY: worst 11.29 ms linked against 10.95 one cabinet.
- **Records drawn**: the 10 200 rain room is exceeded in some passes linked (up to 10 500) and also in the one-cabinet Island RAIN F-1
  reference (10 500). The worst ones seen are off the racing line: `q3_isl_rain_c2_n2/i1` 9 603 need at Island road points
  152-160 with the off-course counter running, the two autopiloted players together (the spot test_pack_rate already knows) [O].
  Whether linked passes on the racing line stay under 10 200 needs `tests/cars_rules.py`'s incident filter applied to these logs:
  not done [?].
- **Per linked rival [O][I]**: the grid stays 16 cars (players + CPU), so a rival replaces a CPU car. DRY Island medians: records
  4 419 (1) → 4 549 (2) → 4 795 (4), about +100 to +130 a rival; busy 9.61 → 9.85 → 9.58 ms, no trend beyond the drives' noise. The
  worst frames are higher linked (need 7 852 → 8 878 → 9 142 DRY) because the players run together and collide (two autopilots on
  one line) [I].
- **Rivals drawn with the chosen car [O]**: with PROTOTYPE forced on every cabinet, every car on every screen, the remote players'
  included, is the PROTOTYPE (`t_isl_rain_c2_n2/sheet.png`: the slave sees the master's red PROTOTYPE beside it; `q3_isl_rain_c2_n4`).
  The objects are each cabinet's own polygon-RAM copy (hook A/B), so a cabinet draws every car with ITS car [R: cars/install.py].

## Q4. What travels, re-measured on this set

**The code [R].** `spike/p99/bootdiff.py` (the boot ROM against the original): in the link's ranges (0xfe1000-0xfe2200,
0xfe3600-0xfe4100, 0xfe6c00-0xfe6f00, 0xfc2600-0xfc2900) the only differences are the patch's own sites: the wheel zones
(0xfc26df, 0xfc270b), the course lock 0xfc2788 (`jsr olock`), `start` 0xfc27d6, 0xfc28a3, the bank sites 0xfe1d37 / 0xfe2160 /
0xfe2b07, select state 0 0xfe3cce (`jsr dirclear`), the budgets 0xfe11c0 / 0xfe11d6, hook A 0xfe1231. So every writer of the
frame named on 19 Nov is unchanged and the layout of p84 Q3 holds as is: own frame at 0xb00010 (0x1c4 bytes), node k's at
0xb00010 + k × 0x1c4 (0xb001d4, 0xb00398, 0xb0055c, 0xb00720 for ids 1-4).

The fields this design needs (addresses on this set; all unchanged from the original):

| field | where | written by |
|---|---|---|
| the pick (template data index) | own frame +0x10a | 0xfc273b, every logic frame until the lock (gated by `test.b 40DC8C` at 0xfc272c) |
| the lock | own frame +0x11c (the select's sub-state, ≥ 2 = locked or countdown over) | 0xfe6e5b |
| the group / leader | +0x10e (the leader's id), +0x101 (count), +0x102..+0x109 (ids), +0xb8..+0xbf (colours) | 0xfe3d77 / 0xfe3e58; 0xfe370b, 0xfe36e6, 0xfe36f8 (leader) |
| the tally | 0x5019c2 / c4 / c6 (BB, AC, BF), mask 0x5019c0 (leader's RAM only) | 0xfe3fc0 |
| the result | leader's +0x10d; followers copy it into 0x501934 | 0xfe20ab; 0xfe1962 / 0xfe1990 |
| the menu entry | 0x501940 := table 0xfe3fba[0x501934] | 0xfe3f66 (sub-state 5, every cabinet) |
| the group clock | the clock-keeper's +0xc4 | Q6 |

**Which cabinet tallies [O][R]**: the leader, the first cabinet into the select: the master in most runs, a slave in `q6_end2_n2`
(its instance reached the coin first; the master followed leader 2). `q6_end3_n2`: started 3 s apart, the first started led.

**Unused bytes that survive [O]** (`spike/p99/q4poke.py`: at L+800 every cabinet writes a marker into each of the 19 Nov candidates of
its own frame, the master also into header 0x07, 0x0a..0x0f; dumps at L+1000 (select), 1600 (race intro), 3000 and 5000 (race)):
- **2 cabinets (`q4_poke_n2`)**: all 135 candidates kept in the own frame and found in the other cabinet's slot at every dump:
  +0xc8..+0x100 (57), +0x110, +0x116..+0x11b (6), +0x11d..+0x143 (39), the high halves +6/+7 of the 16 records at +0x144 (32). The
  master's 7 header bytes reach the slave and every slave's own header bytes are overwritten by the master's.
- **4 cabinets (`q4_poke_n4`)**: the same except the leader's +0x116 and +0x117, overwritten by its per-member data (+0x114.., one
  byte a member): 133 survive. With 8 cabinets +0x114..+0x11b would all be member data [I].
- The races ran as without the markers (the same course, modes and timing) [O]. A RAM-exact comparison with a marker-free twin was
  not done this time (p84 did it on the original) [?].
- So per cabinet the design has the 57-byte run +0xc8..+0x100 and the 39-byte run +0x11d..+0x143 at 2 and at 4: room for the menu
  entry, direction, weather and car picks, a phase byte and a patch signature per cabinet, and from the leader the four results
  and its signature, many times over. The header bytes travel only from the master, who is not always the leader (above).

## Q5. Where today's code leaves the one-cabinet path when linked

**Every reader of LINK ID (0x40dc8c) in this set [R]** (`spike/p99/linksites.py`): 27 `cmp.b #0, 40DC8C` and 15 `test.b 40DC8C`;
new against the original: 0x2798cf, 0x279912, 0x27999a (the directory's loader), 0x279a4f (`cars`, the car table), 0x27b0f9
(`dirlock`), 0x28b74b, 0x28b9e1 (the cars' hooks A and B), 0x28f5d0 (`olock`), 0xfff14e (the storm's switch). **Executed in a linked
game [O]** (`spike/p99/sites.lua` K lines, `q6_end2_n2`, by instruction address): the loader's three and `cars`' once a load,
`olock` once at the course lock, the original's select / race / link sites (0xfc272c, 0xfe15e2, 0xfe15fb, 0xfe1c62, 0xfe3d2a, 0xfe3d9f,
0xfe3dce, 0xfe3f01, 0xfe3f82, 0xfe403a, 0xfe4599, 0xfe4a14, 0xfe63cd, 0xfead47, 0xfeee49, 0xff4808, ...); **never `dirlock`
(0x27b0f9)**: the lock site calls `olock` on this set, `dirlock` is dead code; the storm's and the cars' tests were not reached
because the weather byte and the car byte were 0.

| step | what it does when LINK ID ≠ 0 | address | what must be equal on every cabinet |
|---|---|---|---|
| the pick | the select handler writes the template data index to frame +0x10a every frame | 0xfc272c (test), 0xfc273b | - |
| the ranking id | written from the cursor's entry at the select, linked or not | `id_store` 0x27a821 (write at 0x27a82a; site 0xfc270f) | must be the raced entry for a fair record (Q6) |
| the course lock | `olock` installs the original's 0xfc27be: COURSE DIRECTION never opens, so COURSE WEATHER (chained behind it) and CAR SELECT (chained behind the weather's lock) never open | 0x28f5d0 (`jsr olock` at 0xfc2788) | - |
| the select's start | `dirclear` (0x27b0e6) then `carclear` (0x28bb00): the direction word 0x502294..97 := 0 and the car byte 0x51f000 := the build's car (0); nothing sets them later in a linked game | 0xfe3cce | the direction flag, the weather byte, the car |
| the result | sub-state 5: 0x501940 := 0xfe3fba[0x501934], the menu entry becomes the template's original | 0xfe3f66 | the menu entry |
| the course load | mode 0x11 through `bank` (0x2799d6, from 0xfe415b) as one cabinet: the entry routine serves the menu entry only when its template equals 0x501934, the reverse record only on that path with 0x502294 set | B lines: 0x2799ea writes 0x11 in mode 0x11 | entry, direction |
| | the loader (0x279878) takes the race blob's linked time record (+16) and keeps the game's linked lap count (4; 20 in GRANDPRIX) | 0x2798cf, 0x279912, 0x27999a | the time record and laps: equal by construction |
| | `bankdemo` (clears the direction word) at the attract's loads 0xfe2160 / 0xfe2cf7; its linked sites 0xfe2b07 / 0xfe1d37 were not executed in any run (a joining cabinet's path, not run) | 0x2799f6 | - |
| the weather's load / the storm | the storm's switch needs the weather byte 1, LINK ID 0, entry < 10, a RAIN mode | 0xfff143 / 0xfff14e | the weather byte (wet handling, opponents' 0.97) |
| | the wet handling stubs need the weather byte 1 and the storm loaded (0x520000 ≠ 0): they follow the switch | 0xfffea0.. | - |
| the cars | hook A (the lock pass's polygon-RAM copy, the entity rows, `a_scale`, `a_mark`) and hook B (the cells, driving and field cells) clear the index when LINK ID ≠ 0 (`_f1_only`); `carbank` (bankdemo's tail) writes 0 | 0x28b74b, 0x28b9e1; 0x28bb11 | the car: driving factors, the clock factor (Q6), the opponents' pace factor |
| the clock's scaling | `a_scale` (hook A's load path, index ≠ 0): the opponents' performance × K and the time record and clock × C, on each cabinet | behind 0x28b74b | the car; the clock is the keeper's anyway (Q6) |
| the race clock | not the cabinet's own: the group's first member counts down (0xfe4777), the others copy its +0xc4 (0xfe47b3, capped at a fixed maximum) | 0xfe475e.. (`cmp.b #1, 40D826`) | - |
| the ranking pages | the race end's setter takes 0x40fc68 (the own pick's id) and the direction flag | `setter` 0x27a60e (from 0xfc4208), 0xfc40ce | the id and the flag at the race end |

- **What has to be equal for a fair race [R][I]**: the menu entry and the direction (each cabinet races its own road tables and the
  leader's standings assume one road and sense); the weather byte (wet handling is per own car; the opponents' 0.97 acts on the CPU
  cars every cabinet simulates for itself: applied on some only, the opponents would diverge between screens); the car (its driving
  block and wet factors on the own car, `a_scale`'s K on that cabinet's CPU opponents, C on the clock: the keeper's C is the one
  that counts). Pictures and sound of the storm need not be equal (19 Nov, unchanged).
- **The forced race worked with only these changed [O]** (Q3): entry, direction, weather, car set after sub-state 5 and the three
  LINK ID tests lifted gave a converted (Island, Mountain), reverse, RAIN, PROTOTYPE linked race, every cabinet alike, the frame
  within the rules.

## Q6. The end of a linked race

**Runs [O]**: `q6_end_n2` and `q6_end2_n2` (master Island, slave Mountain: the vote is BB; the autopilot on Bay Bridge's line;
`race_end.lua`: one lap, the clock held in mode 0x14; battery-RAM writes logged), `q6_end3_n2` (the same with the leader's autopilot
gain 0, so the follower wins), `q6_end_n1` (one cabinet, the same race), `q6_timeout_n2` (the slave's clock poked to 1 s at frame
2600), `q6_clock_n2` / `q6_clock_n1` (who writes the clock, `spike/p99/clockw.lua`). Sheets: `q6_end2_n2/sheet.png`,
`q6_end3_n2/sheet.png`.

- **The race ends for all when the first cabinet crosses the line [O]**: the winner gets GOAL (modes 0x19, 0x1a), then RESULT 1st;
  every other cabinet goes straight to RESULT n-th (mode 0x15) on that frame (`q6_end2_n2`: loser 0x15 at 6172, winner GOAL at
  6178; `q6_end3_n2` the same with the follower winning), GAME OVER over it in `q6_end2_n2`'s sheet.
- **Only the winner records [O]**: the record flag 0x5018fc becomes 1 and the name entry follows (CONGRATULATIONS, "Your Ranking
  is 1st") on the winner, leader (`q6_end2_n2`) or follower (`q6_end3_n2`) alike; the losers write no ranking table.
- **Into the wrong table [O]**: the winner's time (the Bay Bridge race, 1 lap) went into the table of the course **that cabinet picked**:
  Island's (0x40ea00..) in `q6_end_n2` (winner picked Island), Mountain's (0x40ec40..) in `q6_end2_n2` and `q6_end3_n2` (winner
  picked Mountain). The one-cabinet reference wrote Bay Bridge's table (0x40e000..). Cause [R]: the setter reads the ranking id
  0x40fc68, which `id_store` sets from the cursor's entry at the select; nothing in the linked path sets it to the result.
- **The car mark** is the F-1's (the cars' `a_mark` is behind `_f1_only`) [R]; not observed with a forced car [?].
- **One clock for the group [O][R]**: in a linked race (0x40d826 > 1) the cabinet whose id is 0x40d827 (the group's first member; the
  leader in `q6_end2_n2`, the one run where both were logged) decrements 0x50116c (0xfe4777) and takes the checkpoint extensions (0xfea426); every other cabinet copies the
  keeper's frame +0xc4 into its clock each frame (0xfe47b3), capped at a fixed maximum. `q6_timeout_n2`: the slave's clock poked to 1 s read
  1601 the next frame; neither cabinet's race ended until the run's end. So **one cabinet's time cannot run out before the other's**;
  when the keeper's runs out, all do [I: not run to a time-out].
- The attract that follows shows a converted course's ranking page (ISLAND COURSE RANKING) over Bay Bridge's scenery on both
  cabinets (`q6_end2_n2/sheet.png`) [O]; which id the attract's page took on the winner was not traced [?].

## Q7. Over a network

**MAME's comm board, 0.289 [R]** (`build/mame/src/mame/sega/m1comm.cpp`, `src/osd/modules/file/posixsocket.cpp`):
- One tick per video frame from the vblank. With `-comm_framesync` the tick loops (`do { read } while (m_linktimer == 1)`) until the
  0xfc token arrives: a busy-wait inside the emulated vblank with **no timeout**. The master sends its token at the end of its tick;
  the slaves forward it; the master consumes it in its next tick. So the token has one frame (16.7 ms at 60 Hz, less the instances'
  own emulation time) to go round the ring before the master waits.
- Reads are non-blocking (`select` with a zero timeout); a partial message is completed by spinning. Writes are non-blocking with
  no retry: an `EAGAIN` or a short write is treated as a lost link (`tx connection lost`), and a short write would desynchronise the
  stream's framing [R]. With frame sync the data in flight is about one frame's, far below a socket buffer [I].
- A read of 0 bytes (the peer closed) or a write error marks the link failed: share byte 0 := 0xff, both sockets dropped, never
  reconnected; the game then runs alone (0xfe6e7f, p84) [R].
- TCP never loses a packet; a late one is waited for. A stalled peer (no data, no close) therefore **freezes every instance of the
  ring** for as long as it stalls [R].

**Runs [O]** (`spike/p99/q7batch.sh`: a pair, each hop through `spike/p99/delayproxy.py`, a relay on the loopback that forwards every
byte D ms later; Island picked, a race; 45 emulated s):

| run | one-way delay per hop (ring round trip) | throttle | MAME speed (both) | link |
|---|---|---|---|---|
| `q7_thr_d0` | 0 (relay only) | real time | 100 % | up, kept |
| `q7_thr_d4` | 4 ms (8 ms) | real time | 100 % | up, kept |
| `q7_thr_d8` | 8 ms (16 ms) | real time | 79.8 % | up, kept |
| `q7_thr_d16` | 16 ms (32 ms) | real time | 48.1 % | up, kept |
| `q7_thr_d33` | 33 ms (66 ms) | real time | 26.2 % | up, kept |
| `q7_free_d0` | 0 | unthrottled | 280-284 % | up, kept |
| `q7_free_d4` | 4 ms (8 ms) | unthrottled | 126 % | up, kept |
| `q7_free_d16` | 16 ms (32 ms) | unthrottled | 48.7-48.9 % | up, kept |
| `q7_stall` | 2 ms on one hop, then nothing forwarded for 2 s (in the race) | real time | 96.8 % | kept (status 01 throughout) |
| `q7_close` | 2 ms on one hop, the relay closes both sockets 32 s in (in the race) | real time | 100 % | lost: status 0xff on both from frame ~2100 |

- **Delay [O]**: a frame costs about the ring's round trip plus the instances' own work once that passes one frame: 8 ms round trip
  is free at 60 Hz, 16 ms gives 80 % speed, 32 ms 48 %, 66 ms 26 % (the game runs slow, it never desynchronises: the lockstep
  holds). So for full speed the ring's total latency (the sum of every hop, two hops for a pair, four for four cabinets) must stay
  under roughly 10 ms on top of the emulation [I from the figures]; a wired LAN (well under 1 ms a hop) is far inside that; Wi-Fi
  jitter of a few ms is too, a WAN is not.
- **A late packet [O]**: the 2-s stall froze both instances for 2 s (speed 96.8 % over 59 s), then they went on, the link kept. No
  timeout ends a stall [R].
- **A lost link [O]**: when the relay closed the hop in the race, both cabinets read 0xff in share byte 0 and raced on alone to the
  run's end (mode 0x14 on, 100 % speed). The link is not re-made [R].
- **SIGPIPE [O]**: in a first batch whose relay (a bug of the relay) closed its sockets right after the link-up, the MAME writing into
  the closed hop was killed by SIGPIPE (exit status -13) in every run, its partner raced on alone. MAME's socket writes do not
  ignore SIGPIPE on macOS [I from the status]. Those runs' logs were overwritten by the corrected batch (same names); only the
  status codes were seen. On a real network a cabinet whose peer goes away can therefore crash rather than fall back.

## Not established

- Linked passes over 10 200 records ON the racing line: the incident filter of `tests/cars_rules.py` not applied to the linked logs.
- A RAM-exact comparison of a marker run against a marker-free twin on this set (p84 did it on the original).
- The car mark in a linked record with a car forced; a linked record in RAIN or reverse (the gates read the weather byte and the flag
  at the race end: not run).
- What a real comm board (its Z80 firmware) does that MAME's simulation does not (a status the game waits on, latency, header bytes) (19 Nov, still).
- The joining cabinet's paths (0xfe1d37, 0xfe2b07 → `bankdemo`): a cabinet coining during the select or the race, not run on this set.
- LIVE (relay), GRANDPRIX (20 laps), and a group clock running out.
- The leader-election id comparison at 0xfe368b (19 Nov, still).
- A real network between two machines (only the loopback with a relay).

## Design notes (facts that bear on the decisions under "Why")

1. **Ranking**: today the winner's record goes into the table of the winner's own pick. A design that votes the course must set the
   ranking id 0x40fc68 (and the direction flag, the weather byte, the car index read at the race end) from the settled result on
   every cabinet before the race end; otherwise a winner whose pick lost writes a wrong table.
2. **The clock is shared from the keeper** (the group's first member): `a_scale`'s C acts on each cabinet's clock at the load, but
   only the keeper's counts after the first frame. One car for the race makes that moot; a per-cabinet car would make the clock the
   keeper's car's.
3. **The leader tallies and is not the master**: header bytes 0x06..0x0f (master only) are not a channel for the result; the leader's
   own frame is. The random tie draw has to be the leader's, sent with the result, because every cabinet's random numbers are its own
   (CPU opponents already diverge per cabinet, p84).
4. **The menu entry has to travel**; the template must stay in +0x10a (an unpatched cabinet indexes three counters with it, p84).
   Free bytes per cabinet: +0xc8..+0x100 and +0x11d..+0x143 (Q4), at 2 and 4.
5. **Three LINK ID tests to lift and four cells to set** were enough for a fair, in-budget linked race (Q3, Q5): 0xfff14e (storm),
   0x28b74b and 0x28b9e1 (cars); 0x501940, 0x502294, 0x502296, 0x51f000 after sub-state 5. `olock` (0x28f5d0) is the gate of the
   screens; `dirlock` (0x27b0f9) is dead on this set.
6. **COURSE IS SELECTED** still highlights a slot by data index with broken palettes (Q1): a linked result screen is needed anyway.
7. **Robustness**: framesync has no timeout (a stalled peer freezes the ring); a closed peer drops to standalone for the rest of the
   game; Q7 for what delay does.

## Logs (all under `out/p99link/`)

| path | what |
|---|---|
| `set2/` | the copied v0.6.1 PS2 Tracks set |
| `boot/` | the first-boot battery RAM and EEPROM the runs copy |
| `dis/set2`, `dis/orig` | full linear listings (`spike/p84/dis_all.py`) |
| `q1_*` | Q1, two-cabinet course selects (sheets) |
| `q2_three`, `q2_four_tie`, `q2_four_maj` | Q2, rings of 3 and 4 (sheets) |
| `t_isl_rain_c2_n2` | Q3's first forced run (sheet: the rival's car) |
| `q3_*`, `q3sum.txt`, `q3batch.log` | Q3, the frame runs and their summary |
| `q4_poke_n2`, `q4_poke_n4` | Q4, the unused bytes' round trip |
| `q6_end_n2`, `q6_end2_n2`, `q6_end3_n2`, `q6_end_n1`, `q6_timeout_n2`, `q6_clock_n2`, `q6_clock_n1` | Q5's sites (sites.txt) and Q6 |
| `q7_*`, `q7batch.log` | Q7 |
| `lines/` | the autopilot's lines |
