# Phase 100 (linked play, stage A4): the gates at two and four cabinets, the arcade's other paths

Stage A4 of linked play (`docs/superpowers/plans/2026-12-02-linked-play.md`, Task A4; its stage plan
`docs/superpowers/plans/2026-12-02-linked-stage-A4-gates.md`, "the plan"). The frame measured on every cabinet of the brief's 21
rings beside the same race on one cabinet, the findings F-a..F-f the brief named, the arcade's other paths, and what Task A5's
documents may quote. The rulings, in order (all 4 Dec, the lead's): A4-R1, how the gates read these figures (section 2); A4-R2,
admitted misses per case and margin and a third reason (sections 12-14); A4-R3, applying Pascal's first decision (the cockpit skip:
ACCEPT, no product change; section 15); A4-R4 and A4-R5, margin misses admitted by a rule on the pass (sections 16-17, superseded);
A4-R6, the line's room reported on linked cabinets, applying with it Pascal's second decision (the Big Forest skip accepted in any
view; section 18); A4-R7, every cabinet must race (the plan's racing rule asserted), the lines re-chosen, the one-cabinet references
widened (section 19); A4-R8, the harness switch that gives the autopilot the player's recorded place (VR_PLAYER_RECORD, section 19).
**What the gates assert now is section 11**; statements in sections 3, 13, 15, 17 and 18 that later rulings
replaced are marked superseded where they stand.

The set: this tree's standard build of the PS2 Tracks set at A3's head (signature checksum d866e994; no product change in this
stage). MAME 0.289, headless (`SDL_VIDEODRIVER=dummy`), rings one at a time. Runs under `out/p100link/A4/scratch/runs/<run>/i<k>/`
of the main checkout (scratch, never committed), each made by `tests/linked.py`'s `run_group` through `scratch/a4.py`; a run's
`summary.json` holds its figures. Frames are each instance's own; "rp" is a road point (`cars_rules.road_points`). Marks: [O]
observed (run named), [R] read in the code, [I] inferred.

## 1. Every gate case beside the same race alone [O] `gates1.log`

200 emulated seconds, the clock held, RAIN unless named DRY; each cabinet on its own line and lookahead (the plan section 3); the
one-cabinet reference ("alone", LINK ID NO LINK, which plays as v0.6.1 frame for frame) on cabinet 0's line. Need: the least budget
that skips no list (limit 10 100, budget 10 500); records: the frame's peak (RECORDS_MAX 10 200 on the racing line in RAIN). The
logic pass's worst is 17.6 ms or less everywhere (RAIN cap 17.9). Load: the host's load average at the ring's start (other projects
shared the Mac; it moves only the drift).

Records above the budget (11 300 and 10 866 below, 11 384 in section 19) are not a break of a hard rule: the walker compares the
frame's count with the budget BEFORE each list (0xff848a / 0xff84a2, `vrtools/arcade/budget.py`'s docstring,
`docs/spike/2026-11-phase28-draw-budget-findings.md` section 4), so the list that crosses 10 500 is drawn whole and only a later list
would be skipped; records then exceed the budget by that one list (at most 973 records on every such pass measured, scenery cell
102); nothing in MAME is sized by the record count, and the gates assert no list skipped and the overrun counter still. The evidence,
and what is not established above the budget, in section 19 ("Records over the budget by one list").

| case | per cabinet: worst need / worst records / worst logic pass ms (i0, i1, ...) | on-line passes over 10 200 | alone (cabinet 0's line): need / records / ms, on-line over | drift (frames) | load |
|---|---|---|---|---|---|
| g2_e3_n_rain_f1_chase | 9176 / 10498 / 17.6; 7541 / 9580 / 17.6 | 0, 0 | 9019 / 10500 / 17.6, 0 | -2..4 | 13.22 |
| g2_e4_n_rain_f1_chase | 6218 / 8448 / 17.5; 6294 / 8072 / 17.5 | 0, 0 | 6634 / 8693 / 17.5, 0 | -4..2 | 9.78 |
| g2_e5_n_rain_f1_chase | 6991 / 9465 / 17.5; 7176 / 9938 / 17.6 | 0, 0 | 7025 / 9038 / 17.5, 0 | -2..4 | 8.72 |
| g2_e0_n_rain_f1_chase | 9605 / 10578 / 17.5; 8945 / 10500 / 17.5 | 1, 5 | 8867 / 10499 / 17.5, 0 | -2..4 | 8.79 |
| g4_e3_n_rain_f1_chase | 9367 / 10499 / 17.6; 8413 / 10373 / 17.5; 8400 / 10388 / 17.5; 8253 / 10199 / 17.6 | 4, 4, 1, 0 | 9019 / 10500 / 17.6, 0 | -2..4 | 11.38 |
| g4_e4_n_rain_f1_chase | 7446 / 9719 / 17.5; 6852 / 8788 / 17.5; 6969 / 9238 / 17.5; 6759 / 9046 / 17.5 | 0, 0, 0, 0 | 6634 / 8693 / 17.5, 0 | -4..4 | 10.07 |
| g4_e5_n_rain_f1_chase | 7792 / 10291 / 17.6; 7544 / 10240 / 17.5; 7401 / 9864 / 17.6; 7394 / 9653 / 17.5 | 0, 0, 0, 0 | 7025 / 9038 / 17.5, 0 | -2..4 | 9.34 |
| g4_e0_n_rain_f1_chase | 9272 / 10500 / 17.5; 9317 / 10500 / 17.0; 9334 / 10499 / 17.5; 9778 / 10751 / 17.5 | 6, 0, 0, 0 | 8867 / 10499 / 17.5, 0 | -2..4 | 10.54 |
| g4_e0_n_rain_f170_chase | 10327 / 11300 / 17.5; 8999 / 10500 / 17.5; 8900 / 10500 / 17.5; 8708 / 10500 / 17.5 | 0, 0, 0, 0 | 9029 / 10500 / 17.5, 0 | -2..4 | 9.55 |
| g4_e0_n_rain_proto_chase | 9609 / 10582 / 17.6; 9303 / 10500 / 17.5; 8287 / 10272 / 17.5; 9893 / 10866 / 17.5 | 9, 0, 4, 7 | 8594 / 10495 / 17.5, 9 | -2..4 | 10.57 |
| g4_e0_n_rain_coupe_chase | 9021 / 10500 / 17.5; 9280 / 10500 / 17.5; 8826 / 10499 / 17.5; 8767 / 10500 / 17.5 | 0, 0, 3, 0 | 8593 / 10494 / 17.5, 1 | -4..4 | 7.4 |
| g4_e0_n_rain_classic_chase | 9358 / 10500 / 17.5; 9305 / 10500 / 17.5; 8415 / 10497 / 17.5; 8749 / 10499 / 17.5 | 0, 0, 0, 0 | 8628 / 10500 / 17.5, 0 | -14..4 | 8.22 |
| g2_e0_n_rain_f170_cockpit | 9584 / 10557 / 17.5; 8893 / 10500 / 17.5 | 0, 0 | 10134 / 10500 / 17.5, 0 | -2..4 | 52.36 |
| g2_e0_n_rain_proto_cockpit | 8733 / 10500 / 17.5; 9069 / 10500 / 17.5 | 16, 0 | 9027 / 10499 / 17.6, 12 | -2..4 | 18.75 |
| g2_e0_n_rain_coupe_cockpit | 8612 / 10500 / 17.5; 9493 / 10500 / 17.5 | 1, 0 | 9050 / 10498 / 17.5, 0 | -2..4 | 9.41 |
| g2_e0_n_rain_classic_cockpit | 8840 / 10499 / 17.5; 9036 / 10500 / 17.5 | 0, 0 | 9445 / 10500 / 17.5, 10 | -2..4 | 6.29 |
| g4_e0_n_rain_f1_cockpit | 8845 / 10499 / 17.5; 9288 / 10500 / 17.5; 9117 / 10500 / 17.5; 9134 / 10499 / 17.5 | 16, 0, 0, 0 | 9234 / 10497 / 17.5, 0 | -2..4 | 6.25 |
| g2_e0_n_dry_f1_chase | 8872 / 9845 / 12.7; 9181 / 10154 / 12.7 | 0, 0 | 9269 / 10242 / 14.6, 0 | -2..4 | 7.66 |
| g4_e0_n_dry_f1_chase | 9648 / 10621 / 12.4; 9029 / 9526 / 12.4; 9545 / 10518 / 12.4; 8990 / 9846 / 12.5 | 0, 0, 1, 0 | 9269 / 10242 / 14.6, 0 | -2..4 | 6.42 |
| g2_e0_r_rain_proto_chase | 10018 / 10500 / 17.5; 9781 / 10500 / 17.5 | 13, 2 | 9664 / 10500 / 17.5, 10 | -2..4 | 8.61 |
| g4_e0_r_rain_proto_chase | 10126 / 10500 / 17.5; 9788 / 10500 / 17.5; 9832 / 10500 / 17.5; 9592 / 10500 / 17.5 | 26, 50, 16, 56 | 9664 / 10500 / 17.5, 10 | -2..4 | 6.57 |

In every ring: one race on every cabinet, the vote as cast (`check_vote`), no picture repeated or dropped (no stale list, the linked
load's excused pass aside), no list skipped, the overrun counter still, the link lost only at the run's end (`-str`: frames 11 479-11 505
of 11 505). Mountain and Beltway hold every limit at two and four cabinets; Island holds at two.

**Correction (the cockpit rows).** In the five linked cockpit rows above (`g2_e0_n_rain_*_cockpit`, `g4_e0_n_rain_f1_cockpit`) the
cockpit view was never on: the press came 30 frames after the load's mode 0x12 (the one-cabinet press), and a linked load sets the
race's camera (0x501a28 to 0) about 130 frames after it, dropping the press; those rows are the chase view. Rerun with the press 160
frames after it (`scratch/cockpit.log`, `runs/cg*`; the camera in mode 2 from 3 frames after the press on every cabinet, before the
green):

| run | per cabinet: worst need / worst records | on-line passes over 10 200 | lists skipped |
|---|---|---|---|
| cg2_e0_n_rain_f170_cockpit | 9 668 / 10 641; 10 222 / 10 500 | 1, 0 | 0 |
| cg2_e0_n_rain_proto_cockpit | 9 654 / 10 627; 10 247 / 11 220 | 0, 0 | 0 |
| cg2_e0_n_rain_coupe_cockpit | 9 786 / 10 759; 10 499 / 11 472 | 12, 0 | 0 |
| cg2_e0_n_rain_classic_cockpit | 9 562 / 10 535; 10 242 / 10 500 | 0, 0 | 0 |
| **cg4_e0_n_rain_f1_cockpit** | 10 097 / 11 070; **10 788** / 11 053; 9 831 / 10 804; 9 754 / 10 500 | 0, 0, 14, 1 | **i1: 1 (frame 4 631)** |

The four-cabinet F-1 cockpit case skipped a list on i1 (its line slot 7, lookahead 3), frame 4 631 (green + 2 831), rp 257, off the
racing line, need 10 788 over the 10 500 budget, the other three cars 113-231 units away; and again in the gate test's own run
(`bt/gates_cockpit/4cab-e0-normal-rain-F-1-cockpit0`, i1, frame 4 651, rp 261, off the line, need 10 601, the others 27-83 units
away). Alone on that line in the cockpit (`ref_e0_n_rain_f1_cockpit_s7l3`): need at most 10 037 (rp 264), nothing skipped; in the chase
view 9 527. A hard rule of ruling A4-R1 (no list skipped) does not hold on this gate case: reported to the lead.

The cockpit press in linked play: a VR button pressed in the first ~130 frames after a linked load (before the race's camera is set)
is dropped; one pressed after it holds (the one-cabinet load takes it 30 frames in). The arcade's original set, linked, sets its camera
at the same moment (`o4_cockpit_a` i0: the load at 1 418, the camera to 0 at 1 550, the press at 1 581 then mode 2; section 12).

## 2. The margins missed, and ruling A4-R1 [O]

Need over 10 100, every one off the racing line, none over the 10 500 budget:

| run | cabinet | frame | need | rp | nearest other car | alone |
|---|---|---|---|---|---|---|
| g4_e0_n_rain_f170_chase | i0 | 4 675 | 10 327 | 274 | 17 units | 9 029 on that line; ref_e0_n_rain_f170_cockpit 10 134 (rp 282) |
| g4_e0_r_rain_proto_chase | i0 | 2 408 | 10 126 | 36 | 9 units | 9 664 |
| (alone) ref_e0_n_rain_f170_cockpit | - | 3 780 | 10 134 | 282 | - | - |
| (alone) ln_e0_s6_l6, F-1 | - | 4 542 | 10 263 | 271 | - | - |

Records over 10 200 on the racing line in RAIN: the column "on-line passes" of section 1, with the nearest other car at those passes:
Island at four cabinets 4-6 units (the four in a pack at rp 130-132); Big Forest PROTOTYPE, COUPE, REVERSE PROTOTYPE where the
reference misses too; Big Forest F-1 (two cabinets: i0 1 pass, the other car 456 units away; i1 5 passes, 69 units; four cabinets i0 6
passes, 29-35 units; the four-cabinet cockpit i0 16 passes, 64-67 units) and the two-cabinet COUPE cockpit (i0 1 pass at rp 275, 46
units), where the F-1 and the COUPE cockpit alone hold the room (the F-1 on all 16 of its lines, `ln_e0_*`, and in the cockpit).

The stage's stop rules fired on these (the frame_problems need limit; a pass on the line over RECORDS_MAX). Ruling A4-R1: the hard
rules (no picture repeated or dropped beyond the linked load's excused pass, no list skipped, the link held, one race) bind every
linked pass of every gate case with no excuse; the two margins stay asserted at their design values, and a miss is admitted only by
name in `tests/test_link_gates.py`'s ADMITTED table (case, cabinet, margin, reason with its run: "alone misses too" or "four cabinets
bunched"). By that rule the Big Forest F-1 misses of the line's room (two and four cabinets, chase and cockpit) and the two-cabinet
COUPE cockpit's were not admitted: alone holds there and the cars are not in a pack. Ruling A4-R2 since: the table is keyed per case and
margin (not per cabinet), and these misses are admitted under a third reason, "linked on Big Forest: link-added, under the budget"
(section 13).

v0.6.1 alone already misses the same margins on Big Forest: need 10 263 (F-1) and 10 134 (F-1 70'S cockpit); the line's room with the
PROTOTYPE (9 passes chase, 12 cockpit), the CLASSIC cockpit (10), the COUPE (1), the REVERSE PROTOTYPE (10); and off Big Forest, alone
on other lines than the gates': Acropolis on 3 of 16 lines (up to 10 500 at rp 298-302), Beltway on 2 of 16 (up to 10 344 at rp
115-125).

## 3. F-a: Big Forest REVERSE in a pack [O] `bunch.log`, `cap.log`

A2's figure was a pair at 10 174, off the racing line, side by side at rp 36. Built on purpose:

| run | cabinets, lines | worst need per cabinet (rp, on/off the line) | on-line passes over 10 200 | lists skipped |
|---|---|---|---|---|
| bref_e0_r_dry / rain_f1_s0l6 | alone, slot 0 lookahead 6 | 9 708 / 9 909 | 0 | 0 |
| fa_g2_dry_default | 2, slots 0, 1 (A2's) | 10 174 (36, off), 10 174 (36, off) | - | 0 |
| fa_g2_dry_same | 2, slot 0 both | 9 962, 9 982 | - | 0 |
| fa_g2_rain_same | 2, slot 0 both | 9 962, 10 358 (37, off) | 11, 3 | 0 |
| fa_g4_dry_default | 4, slots 0-3 | 9 947, 10 380 (34, off), 9 916, 10 093 | - | 0 |
| fa_g4_dry_same | 4, slot 0 all | 10 123 (42), 10 149 (35), 9 965, 10 443 (33), all off | - | 0 |
| **fa_g4_rain_same** | 4, slot 0 all | 9 748, **10 253 (54, ON)**, 10 188 (42, off), **10 540 (37, off)** | 10, 29, 11, 12 | **1: i3 frame 2 376** |
| cap_fa_g4_rain_same (the same, again) | 4, slot 0 all | 9 549, 9 833, 9 819, 10 149 (off) | 13, 27, 14, 20 | 0 |
| g2 / g4_e0_r_rain_proto_chase (the gate cases) | own lines | 10 018, 9 781 / 10 126 (36, off), 9 788, 9 832, 9 592 | 13, 2 / 26, 50, 16, 56 | 0 |

The one skipped list: `fa_g4_rain_same` i3, frame 2 376 (rp 37, the pass off the line: a spin or the road's edge within two seconds),
records 10 540 over the budget 10 500 and one object list not drawn on that pass; the passes before and after need 9 070 and 9 218.
It is the only pass that skipped a list in the stage's runs: 1 of i3's 5 491 passes, none on the run's other three cabinets, none in
any other ring or reference (every `frames.txt` under `runs/`). No picture repeated.

*Owner (fix round 1):* Pascal's second decision (the Big Forest skip accepted in any view, the pack too) covers this skip; the
paragraph below is kept as measured. For Pascal (accept or fix was his decision): the pass was not captured (the runs save no pictures). A repeat of the same pack with
every frame's picture kept (`scratch/skipcap.lua`: the last twelve frames on disk, kept from 5 before to 6 after any pass whose walker
skips a list) ran three times (`cap_fa_g4_rain_same`, `cap2_`, `cap3_`): no list skipped in any of the twelve cabinets (worst need
10 149, 10 037, 10 149), so no picture of a skipped list exists. A linked run does not repeat itself frame for frame (the cabinets'
timing differs run to run), so frame 2 376 cannot be replayed; one pass in 4 runs x 4 cabinets x ~4 900 passes skipped a list. A
capture needs more repeats of this pack under skipcap.lua (about 7 minutes each at this load), if Pascal wants one.

So the design's frame limits do not hold for four cars racing in a pack on Big Forest REVERSE in RAIN: the budget is exceeded on one
pass in one run of two, by 40 records, and the need limit on the racing line (10 253). The pack is not a gate case (ruling A4-R1 item
3); `tests/test_link_gates.py`'s `test_a_pack_of_four_repeats_no_picture` holds that run's kind only to one race, the link held and no
picture repeated, and records the lists skipped. *Superseded (decision 2, A4-R7; section 11):* the pack test now holds the hard frame
rules whole (`_hard`: the link, no picture repeated or dropped, the budget, the logic pass's caps) with the scenery-cell rule, and
reports its laps and stays (four autopilots on one line do not race by the plan's rule).

## 4. F-b: Island in a pack [O] `bunch.log`

A0 once saw 10 337 with four cabinets on Island. Built on purpose (every cabinet on slot 0, lookahead 6): DRY need at most 8 953
(default lines 9 607), RAIN 9 698 (802 under 10 500); two cabinets in RAIN 9 310. A0's figure is not reproduced. The line's room at
four cabinets in RAIN is missed where the cars meet: 3-5 passes a cabinet at rp 132-133, up to 10 450 (`fb_g4_rain_same`), and 1-4 a
cabinet up to 10 495 at rp 130-132 in the gate case (`g4_e3_n_rain_f1_chase`, the four within 4-6 units); alone, none. Admitted as
"four cabinets bunched" (section 2).

## 5. F-c: a cabinet whose car list has no room [O] `fc.log`, `runs/fc_*`; [R]

Hook A's lock pass guard (`0x28b7f1`: the display list pointer's low half above 0x11D4 takes a_fail, and that cabinet keeps the F-1)
read on the lock pass of every cabinet of every car ring: 0x28 (40 bytes) every time, against 4 564. Forced on one cabinet of an Island
DRY COUPE trio (the guard's read made to return 0xfff0, that read only): the forced cabinet raced the F-1 while the other two raced the
COUPE, whether it was a slave (`fc_g3_e3_dry_coupe_forced2`) or the master (`..._forced0`); all three stayed linked, no picture
repeated, and the forced cabinet's race clock ran 236-646 frames apart (its start clock the F-1's). So the split is real if the guard
ever fails; it was not reached in any measured case. No fix (ruling A4-R1 item 4).

For A5's documents: a linked cabinet whose display list were nearly full at the race's lock pass would race the F-1 while its group
races the settled car; measured, the list holds 40 bytes then, against 4 564 of room.

## 6. F-d: each cabinet drives car node - 1 [O] `scratch/extra.py`

In all ten car rings (two and four cabinets, chase and cockpit, NORMAL and REVERSE), every cabinet's sixteen cars' model fields at the
green equal the NO LINK reference's once car node - 1 and car 0 are swapped; unswapped they differ on every cabinet but node 1. Asserted
in `test_four_cabinets_show_the_others_in_the_settled_car`.

## 7. F-e: the start clock [O] `scratch/extra.py`

On every cabinet of every car ring, the clock just before the countdown's first step equals the master's level's one-cabinet record x
the car's clock factor, rounded: F-1 70'S 1 906 (factor 0xfe14), PROTOTYPE 2 014 (0x10c78), COUPE 2 037 (0x10f97), CLASSIC 2 235
(0x129fc), at LEVEL 1 on the master and every slave (the operator's default); the NO LINK COUPE reference: level 0, 2 207. Asserted in
`test_the_start_clock_is_the_masters_record_times_the_cars_factor`.

## 8. F-f: the drift, and the link [O]

Drift: each slave's first frame of each race-clock value against the master's, counted from each cabinet's link-up: -4..+4 frames on
every slave of every ring but one (`g4_e0_n_rain_classic_chase` i2, -14..+4, the slowest ring, 151 s of wall time). The link was lost
only at each run's end (frames 11 479-11 505 of 11 505), never during a race; every ring raced one race on every cabinet.

## 9. The arcade's other paths [O] `paths.log`

Each path first observed (`scratch/paths.py`, 11:21 end, load 30-68 from other projects), then asserted in
`tests/test_link_paths_mame.py`. The pair: Island REVERSE RAIN COUPE, the second leaving its cursor on CAR SELECT (its lock comes at its
countdown, L+1 554, while the leader locked at L+1 010 and waits); the joiner picks Mountain NORMAL RAIN PROTOTYPE.

| run | what | observed |
|---|---|---|
| solo3, solo4 | the pair and one or two cabinets that never coin | the pair races Island REVERSE RAIN COUPE; the idle cabinets link and stay in the attract (their own demo loads) |
| join3_* / join4_* | the joiner coins with the leader on COURSE SELECT (L+760), DIRECTION (L+878), WEATHER (L+902), CAR SELECT (L+954), waiting (L+1 020) | all ten: the joiner joins, runs its four screens, its sent picks are its own (4, 0, 1, 2), the three race the vote (Island REVERSE RAIN COUPE, 2 against 1), the idle cabinet stays out; nothing hangs |
| late | a third cabinet coins at L+3 300, the pair racing (green L+2 490) | the pair's race goes on (no problem, link held); the late cabinet opens its own select and races its own picks (Mountain REVERSE RAIN CLASSIC) as a group of one; the bank's demo entry ran only from the attract's loads (0xfe2160 at L+1 982, 0xfe2cf7 at L+3 023 for its demo race): neither 0xfe1d37 nor 0xfe2b07 executed, and no settled value was cleared before its load (it raced its REVERSE and its CLASSIC) |
| alone | one cabinet coins, two never do | it races its own four picks (Mountain REVERSE RAIN CLASSIC) |
| gp | RACE MODE GRANDPRIX on both, the pair's picks | the vote as cast, 20 laps, no ranking table written |
| fixed2 | COURSE SELECT on fixed course 2 on both | no select screen locks (the vote never runs); both race Bay Bridge (entry 1), NORMAL, DRY, the F-1, 4 laps; GATE 1 at the load |
| clockout | the clock not held | both races end together when the keeper's clock is out (L+6 592, L+6 582), no table written; the second game (Mountain, coined in the attract) loads and races on both |
| quit1 | the slave quits 30 frames after the result (before the load) | the master loads the settled race and races it alone to the run's end (lap 1 of 5, 3 514 passes, no list skipped, need at most 7 487, the linked load's excused stale pass only); its link status goes to 0xff; no MAME dies |
| quit0 | the master quits 60 frames after the result (before the load) | the slave loads the settled race and races it alone to the run's end (lap 2, 3 514 passes, no list skipped, need at most 7 885); its race clock reads 0 from just after the green on (no keeper to copy) and its race never ends by time; no MAME dies. The arcade's own (section 14) |

Not observed: a cabinet quitting during the race itself, or after the load (the design's non-goal).

## 10. Bay Bridge alone in RAIN repeats a picture after the load [O] `bb.log`

Alone in RAIN on Bay Bridge, this tree's set repeats a picture on the second pass after the course load on all 16 lines measured
(frame 1 190; the load's own pass 1 184), which `linked.frame_problems`' one-cabinet excuse (the first pass only) reports. One run on
the released v0.6.1 set (`v061_e1_n_rain_f1_s1l3`, the line of `ln_e1_s1_l3`): the same stale pass at frame 1 190, need 7 865 and
records 9 905 as this tree's set. It is the released behaviour: for docs/follow-ups.md, not an A4 gate. *Owner:* the lead (the
entry in docs/follow-ups.md is the lead's, fix round 1).

## 11. For Task A5's documents: what the gates assert now (A4-R6, A4-R7, A4-R8, Pascal's two decisions)

This section replaces the earlier readings (A4-R1's ADMITTED table, A4-R2's third reason, A4-R3's cockpit-only skip, A4-R4/R5's rules
on the pass; sections 12-17 keep them as measured). `tests/test_link_gates.py`, every gate cabinet and one-cabinet reference driven
with VR_PLAYER_RECORD=1 (A4-R8: on a logic pass without the player's collision cluster the autopilot gets the player's own recorded
place; before it, linked on Big Forest the autopilot drove blind for up to 560 frames and cars stopped, section 19):

| | linked cabinets (21 cases) | one-cabinet references (14, RAIN) |
|---|---|---|
| the cabinet races (a lap or more, never 400 frames at one road point; A4-R7) | asserted | asserted |
| one race (check_vote), the link held | asserted | |
| no picture repeated or dropped (stale lists, the overrun counter), the budget 10 500, the logic pass's caps | asserted | |
| a cockpit view held from before the green through the measured window (the game's crash camera returns; one still away at MAME's stop only within 128 frames of the last logged pass, section 19) | asserted | asserted |
| no list skipped | asserted off Big Forest; on Big Forest only scenery cells (skip_list.lua), in any view, any car, two or four cabinets, either direction (Pascal's decisions) | |
| need at most 10 100 | asserted off Big Forest; reported on Big Forest | |
| the line's room (RECORDS_MAX on the racing line, RAIN) | reported on every course (A4-R6) | asserted, the known misses named by pass (ALONE_ROOM) |
| the swap (F-d), the start clock (F-e) | asserted on the five four-cabinet car cases only | |

Reported values are written to `<basetemp>/reported.txt` and printed with -rA (the test's docstring has the command). The pack of four
on one line (F-a) is held by the hard frame rules with the scenery rule; the racing rule is reported, not asserted, for it (four
autopilots on one line). Off the gates: the master quitting before the race leaves the survivor with a clock at 0 and a race that does
not end by time, the arcade's own behaviour (section 14); Bay Bridge alone in RAIN repeats a picture after the load, the released
behaviour (section 10; the follow-up is the lead's).

Release-note line (the lead's): "In linked races in the rain, the rain can thin for a few frames at the heaviest spots; on Big Forest
a far piece of scenery can be left out for one frame. The frame rate is not affected."

The figures behind these lines, measured on racing cabinets, are section 19.

## 12. Ruling A4-R2: four cabinets on Big Forest in the cockpit skip a list [O] `scratch/r2.log`, `q2.log`, `runs/r2*`, `o4_*`

Ruling A4-R2 item 1: the skip is not excused; accept or fix is Pascal's. In `tests/test_link_gates.py` the case
`4cab-e0-normal-rain-F-1-cockpit` keeps its own frame test, marked `xfail(strict=True)` with the reason naming the ruling and the two
first figures (i1 frame 4 631 need 10 788; i1 frame 4 651 need 10 601). No product change. Scratch only below: `scratch/skiplog.lua`
(every compare of the walker in a frame that skips or passes 10 100: its caller, the count, the scenery cell's position and index; a
check with the budget forced to 8 000 logged the skips frames.txt counts), `r2sum.py`, `r2table.py`, `r2lists.py`, `r2groups.py`,
`r2fx.py`; the lines the gates' ((1,6) (7,3) (5,3) (0,3), a group of n on the first n), the press 160 frames after the load's mode
0x12, every cockpit run in mode 2 before the green (checked on every cabinet). Load 3.6-11.1 (one ring at a time; other projects
shared the Mac).

**a. One factor at a time** (Big Forest NORMAL; worst need a cabinet, then in brackets passes over 10 100 and passes that skipped):

| factor | runs | per cabinet: worst need (over 10 100, skipped) |
|---|---|---|
| the case: 4, RAIN, cockpit, F-1 | cg4 | 10 097 (0, 0); **10 788 (3, 1)**; 9 831 (0, 0); 9 754 (0, 0) |
| | bt/gates_cockpit | 9 125 (0, 0); **10 601 (3, 1)**; 10 347 (1, 0); 9 884 (0, 0) |
| | r2c_a | **10 519 (1, 1)**; 10 396 (1, 0); 10 111 (1, 0); 10 030 (0, 0) |
| | r2c_b | **10 537 (1, 1)**; 9 711 (2, 0); 9 641 (0, 0); 9 874 (0, 0) |
| | r2c_c | 9 629 (0, 0); 9 376 (0, 0); 10 164 (1, 0); 9 692 (0, 0) |
| | r2d_1..5 (pictures, 1d) | i1 **10 681 (8, 5)** in r2d_1, i1 **10 513 (5, 1)** in r2d_3; r2d_2, 4, 5 none (worst 9 137, 10 385, 10 201) |
| DRY | r2f_dry_a, b | 9 573..9 948 (0, 0); 10 087 (0, 0); 10 254 (4, 0); 10 195 (2, 0); 10 041 (0, 0) |
| 3 cabinets | r2f_n3_a, b | 9 671; 10 073; 9 553 / 10 213 (1, 0); 10 217 (1, 0); 10 210 (1, 0): none skipped |
| 2 cabinets | r2f_n2_a, b | 9 514; 9 815 / 9 489; 10 103 (1, 0): none skipped |
| chase | r2f_chase_a, b | at most 9 917, none over 10 100 |
| F-1 70'S | r2f_car1_a, b | a: 10 407 (3, 0); **10 689 (5, 1)**; b: **10 511 (8, 1)**; 10 142 (2, 0) |
| PROTOTYPE | r2f_car2_a, b | a: **10 661 (4, 1)**; 10 344; 10 469 (5, 0); **10 916 (10, 6)**; b: 10 341; **10 840 (3, 1)** |
| COUPE | r2f_car3_a, b | a: 10 495 (14, 0); **10 731 (24, 6)**; 10 308 (3, 0); b: **10 600 (7, 2)**; **10 723 (14, 1)**; 10 284; 10 421 (8, 0) |
| CLASSIC | r2f_car4_a, b | a: at most 9 963 (two cabinets stuck early, rp 72-76); b: 10 452 (5, 0); **10 507 (4, 1)**; **10 599 (5, 2)** |
| alone, RAIN cockpit F-1 | r2a_s1l6, s7l3, s5l3, s0l3 | 9 818; 10 235 (1, 0); 9 850; 9 543: none skipped |
| alone, DRY cockpit F-1 | r2a_dry_* | 9 881; 8 583; 9 570; 9 612 |

So, in these runs: it takes four cabinets AND the cockpit (but see the gates rerun below: one skip at two cabinets with the F-1 70'S). At four cabinets in the cockpit, a pass skipped in 4 of 5 F-1 runs without pictures
(none in DRY's two, none at three or two cabinets, none in the chase view) and in 7 of 8 runs with a new car (up to 6 passes on one
cabinet); alone on the same lines, none. DRY against RAIN is not settled by two runs (DRY's worst 10 254). The rain cannot cause the
skip itself: it is drawn after every object list (rain_count.lua: its writes start from the count the last list left) and its own
guard stops it at the budget, so on a pass whose lists reach the budget it draws nothing (r2d_1 i1: no drop drawn for the 9 passes
around the skip, frames 4 736-4 752).

What the link adds (`r2groups.py`, `r2fx.py`; passes logged at rp 255-275, the cars' handler being the lists drawn with R25 =
0x403b80): the scenery cells drawn whole are the same alone and linked (own cell 754, the 8 around 3 658, the 16 outer 2 013 at rp
263), the cars are not. The effects anchored to a car (0xff1849..0xff1d18: smoke and spray behind the wheels and the car, 199-599
records each, phase 95's models recon section 5.6): alone at most 438 records a pass (2 effects), four cabinets up to 996-1 236
(4-5 effects; **corrected in section 17: they are this cabinet's own car's**); the cars' other draws: alone 1 074-1 333, four cabinets with the F-1 1 270-1 697,
with a new car up to 1 822-2 387.

**b. The arcade's original set** (`scratch/orig.py`; VR_ROMDIR's vr.zip unmodified; four cabinets linked on Big Forest, DRY, F-1, the
cockpit on every cabinet from before the green, the same lines from this tree's set; the original has no RAIN and no new car):

| run | budget read | race passes | passes that skipped | lists skipped | worst need |
|---|---|---|---|---|---|
| o4_cockpit_a | 5 500 | 4 909-4 927 a cabinet | 2 110-2 509 a cabinet (43-51 %) | 9 141-10 254 a cabinet | a lower bound (6 390-6 610): a skipped list stops the count |
| o4_cockpit_b | 5 500 | 4 913-4 920 | 2 031-2 422 | 8 427-10 208 | 6 572-6 667 (lower bound) |
| o4_raised_a (the cell held at 10 500) | 10 500 | 4 912-4 920 | **i0 3, i1 2** (rp 263-273) | 3, 4 | **10 531, 10 543**, 10 096, 10 347 |
| o4_raised_b (the same) | 10 500 | 4 901-4 911 | 0 | 0 | 9 831, 10 049, 10 089, 10 435 |
| o1_raised_s7l3 (one cabinet, not linked) | 10 500 | | 0 | 0 | 9 425 |

The skip and the budget are the arcade's own [R]: the walker's compare at 0xff848a / 0xff84a2 (`cmp.w 5011B0, 5011A0`, `bgt` past the
list) is Sega's code, unchanged; the budget is the boot's 5 500 (0xfe11bd; a linked cabinet whose comm board reads 0 would get 5 000 at
0xfe11d3: in MAME the linked original reads 5 500). This tree's 10 500 is Phase 28's (vrtools/arcade/budget.py, commit 7bb39e6,
15 Nov 2026, Pascal's "Ok"). So: linked at four in the cockpit on Big Forest, the original game with this tree's budget needs up to
10 543 and skips at the same road points (2 of 8 cabinets); with its own budget it skips a list on about half the race's passes.

**c. The failing case over its races** (passes that skipped a list, per cabinet, and the list):

| run | i0 | i1 | i2 | i3 | the list skipped |
|---|---|---|---|---|---|
| cg4 | 0 | 1 (frame 4 631, rp 257) | 0 | 0 | (not logged then) |
| bt/gates_cockpit | 0 | 1 (frame 4 651, rp 261) | 0 | 0 | (not logged then) |
| r2c_a | 1 (frame 11 271, rp 270) | 0 | 0 | 0 | scenery cell 102, outer ring position 12 |
| r2c_b | 1 (frame 5 043, rp 271) | 0 | 0 | 0 | cell 102, position 12 |
| r2c_c | 0 | 0 | 0 | 0 | - |
| r2d_1..5 (pictures) | 0 | 5 in r2d_1 (frames 4 738-4 748, rp 261), 1 in r2d_3 (frame 11 233) | 0 | 0 | cell 102, positions 11-12 |

Every list skipped in the A4-R2 runs (26 in the rings of a, the new cars' included; 6 more in r2d) is a scenery cell of the outer ring,
drawn last in the pass: cell 102 (21 of the 26, and all 6 in r2d; 973 records, the frame's last list when drawn), cell 38 (2; 489
records), cell 69 (3, rp 304-305); the others at rp 260-274.
One cell a pass: the pass loses that far cell and nothing else. Never a car.

**d. A capture** (`scratch/skipcap2.lua`, pictures only while the player's road point is 245-275; caught on the first try, r2d_1 i1):
`out/p100link/A4/scratch/cap_r2d_1_i1_4736_4738.png` of the main checkout (scratch, not committed): the pass before (frame 4 736) and
the skipped pass (4 738), then their difference. The car is off the line nosing into the bank at rp 261; the skipped cell (102) lies
behind the bank: nothing visibly missing, the difference is the car's own motion; the rain is absent from both (squeezed out by the
budget, above). The pictures may have shifted the timing; the skip came anyway.

**e. Fix options** (nothing written; bytes from sketches assembled with vrtools/arcade/v60asm.py, against the link block's 1 156
left):

| option | bytes | measured scale | a NO LINK game |
|---|---|---|---|
| 1. accept: the arcade's own behaviour (b), one far cell for a pass, nothing visible in the capture | 0 | 26 passes in the 19 rings of a | unchanged |
| 2. the link layer raises the budget cell on a linked cabinet (e.g. 11 400 at three or more cabinets) | about 22 | linked worst need 10 916 measured | unchanged (the code runs only linked); the rain then draws up to the new budget too; the margin rule restated against it (Pascal's) |
| 3. (void, section 17: the effects are the cabinet's own car's) the other players' cars' effects not drawn on a linked cabinet (a hook at the effects' draw 0xff1849: own car or GATE 0 goes on) | about 26 in the block + the displaced instructions; a 6-byte jump at the site | up to 1 236 records of effects linked against 438 alone | the same records and pictures; the site's jump runs on every effect (a few instructions) |
| 4. the other players' cars drawn with the computer cars' near model (109/111 records) at three or more cabinets | about 24 a model word pair, more to pick the model by car | the cars' other draws +200-1 050 over alone | unchanged (only the linked load's model writes); conflicts with showing the others in the settled car (`test_four_cabinets_show_the_others_in_the_settled_car`) |
| 5. lighter rain at three or more cabinets | | none: the rain draws after the lists and stops at the budget | |

**The gates rerun after ruling A4-R2** (`tests/test_link_gates.py` whole at 68747ed, one lane, `bt/gates_r2`, load 4.78 at the start,
35 min): `1 failed, 49 passed, 1 xfailed`. The xfail: the four-cabinet F-1 cockpit case skipped again, on i0 (frames 4 768 and 4 770,
rp 271, need 10 803, the other cars 68-71 units away). The failure is new and hard: the **two-cabinet F-1 70'S cockpit case** skipped
a list on i1 (its line slot 7, lookahead 3) at frame 11 082 (green + 9 277), rp 269, off the racing line, need 10 528 over the 10 500
budget; its other passes over 10 100 had the other car 7-91 units away. Alone on that line (`r2e_alone_f170_s7l3`, the press at 160):
need at most 10 274, nothing skipped; on cabinet 0's line (ref_e0_n_rain_f170_cockpit) 10 134. In the factor runs above two cabinets
never skipped (F-1 only). Not marked: ruling A4-R2 names only the four-cabinet case; reported to the lead. Every margin miss of the
rerun was admitted (no margin failure).

## 13. Ruling A4-R2: the margins on Big Forest in linked play [O]

*Superseded (A4-R4..R7; what holds now is section 11): ADMITTED is gone; a skip on Big Forest is admitted as a scenery cell
(decision 2); the line's room is reported on every linked course (A4-R6). Kept as the record of ruling A4-R2's reading.*
On Big Forest the margins are reported, not held, in linked play. ADMITTED (`tests/test_link_gates.py`) was keyed per case and margin;
the misses where alone holds and the cars are not bunched are admitted as "linked on Big Forest: link-added, under the budget" (ruling
A4-R2 item 3). Their figures (the runs named; "alone" on cabinet 0's line unless named):

| case, margin | linked | alone |
|---|---|---|
| 4cab F-1 chase, need | bt/test_link_gates i0 10 244 at rp 271, the nearest car 10-12 units | 8 867; at most 9 527 on the four lines |
| 4cab F-1 70'S chase, need | g4_e0_n_rain_f170_chase i0 10 327 at rp 274, 17 units | 9 029 |
| 4cab COUPE chase, need | bt/test_link_gates i2 10 310 at rp 258, 30-35 units | 8 593 |
| 4cab CLASSIC chase, need | i0 10 236, i1 10 382 at rp 258-270, 35-39 units | 8 628 |
| 4cab F-1 cockpit, need | bt/gates_cockpit i2 10 347 at rp 264, 44 units | 9 234; on i1's line 10 037 (press at 30), 10 235 (press at 160, r2a_s7l3) |
| 4cab DRY F-1 chase, need | i2 10 251 at rp 263, 73 units | 9 269 |
| 2cab PROTOTYPE / COUPE / CLASSIC cockpit, need | cg2_* i1 10 247 / 10 499 / 10 242 | 9 027 / 9 050 / 9 445 |
| 4cab CLASSIC chase, room | i0 11 passes up to 10 498 at rp 263-264, 27-31 units | none |
| 4cab F-1 chase, room | g4_e0_n_rain_f1_chase i0 6 passes, 29-35 units; bt i3 1 (10 246, 11 units) | none on all 16 lines |
| 2cab F-1 chase, room | bt i0 6 passes up to 10 496, i1 5 up to 10 500, rp 264-275, 62-225 units | none |
| 4cab F-1 cockpit, room | cg4 i2 14 passes, i3 1; bt/gates_cockpit i3 2 (10 499, rp 264, 37 units) | none |
| 2cab F-1 70'S cockpit, room | bt/gates_cockpit i1 8 passes up to 10 250 at rp 257-258, 86-100 units | none |
| 2cab COUPE cockpit, room | cg2 i0 12 passes; bt/gates_cockpit i1 5 up to 10 493, 120 units | none |

Still under "alone misses too": the 2cab F-1 70'S cockpit's need, the PROTOTYPE's room (four cabinets chase, two cockpit, both
REVERSE), the COUPE chase's room, the CLASSIC cockpit's room; under "four cabinets bunched": Island's room at four cabinets, Big Forest
REVERSE PROTOTYPE's need. None of these is over the budget; a skip was never admitted then (section 12; superseded by decisions 1
and 2).

## 14. Ruling A4-R2: the master quitting, on the arcade's set and on the --no-link set [O] `q2.log`, `runs/q0_*`

The same quit (two cabinets on Big Forest NORMAL DRY F-1, the master leaving 60 frames after `settled`, before the load; the clock not
held; 150 s):

| set | the survivor | its race clock from the green | its race's end |
|---|---|---|---|
| the arcade's original (q0_orig) | loads and races | 1 920, 1 920, then 0 on every frame after (6 957 of 6 959) | none in the run (no end, no attract) |
| this tree's set built --no-link (q0_nolink) | loads and races | 1 920, 1 920, then 0 (6 948 of 6 950) | none |
| this tree's standard set (q0_std) | loads and races | 1 920, 1 920, then 0 (6 843 of 6 845) | none |

The arcade does the same: the slave's clock is the master's copy, and with no master it reads 0 and the race does not end by time. For
A5's documents (section 11), no fix.

## 15. Pascal's decision on the cockpit skip, ruling A4-R3 (4 Dec) [O]

Pascal, asked by the lead with section 12's evidence: **ACCEPT, no product change.** Ruling A4-R3 applies it in
`tests/test_link_gates.py`: SKIP_ADMITTED names the Big Forest cockpit linked cases (two cabinets with each new car, four with the
F-1). On those cases only, a pass that skips lists is admitted when (a) every list it skipped is a scenery cell, asserted from the run's
own record (`vrtools/mame/lua/skip_list.lua`, loaded on those cases: one line per skipped list with the walker's caller, its
return address at [SP]; a scenery cell's is 0xff846f, the cells' loop; the pass's lines must number its frames.txt count, all from
that loop; checked on a one-cabinet run with the budget forced to 8 000: 20 passes, 44 lists, all matched), and (b) no picture is
repeated or dropped (frame_problems' stale lists and overrun counter, unchanged); the budget stays 10 500; no count ceiling. The
xfail is removed. Everywhere else a skipped list fails as before (*superseded by Pascal's second decision, section 18: on Big Forest
in any view, the pack too; off Big Forest a skip still fails*). The four-cabinet pack of F-a stays findings-only (section 3). The
two-cabinet cockpit need admissions rest on scratch runs only (`cg2_*`), said in their reasons.

The gates rerun with it (`tests/test_link_gates.py` whole at 00bfc7c, one lane, `bt/gates_r3`, load 3.57 at the start, 36 min):
`1 failed, 50 passed`. The four-cabinet F-1 cockpit case skipped 2 lists on i3, both scenery cell 102 (skip_list.lua), admitted; no
other cockpit case skipped. The failure is a margin, off Big Forest: Beltway at four cabinets (F-1, chase), i0 (line slot 6, lookahead
6) drew 10 305 records on one pass on the racing line (frame 7 802, rp 115), the nearest other car 10.6 units away; alone on i0's line
(`ln_e5_s6_l6`) no pass over 10 200; alone on i3's line (`ln_e5_s3_l3`) 3 passes up to 10 344 at rp 115-116. The table's first run of
this case had none (section 1). Not admitted (no table change after seeing a run): reported to the lead.

## 16. Ruling A4-R4 (4 Dec): margin misses admitted by a rule on the pass, not by name [O], [R]

Linked runs differ run to run, so a margin miss admitted by case (or cabinet) and run figures cannot stay stable: the final A4-R3 run
missed the line's room on a case the table never saw (Beltway at four cabinets, section 15). Ruling A4-R4 (the lead's) replaces the
table with a rule read on the pass: a margin miss on a linked cabinet is admitted only if (a) the course is Big Forest (alone misses
too, or link-added and under the budget), or (b) it is a line-room miss with another player's car within 20 units of this cabinet's
car on that pass (bunched), from the group's own race logs matched on the race clock (`tests/test_link_gates.py`'s `_nearest`: each
other cabinet's first frame of the same race-clock value). The need margin (10 100) has no (b): off Big Forest it stays hard. Margin
values, hard rules and SKIP_ADMITTED (Pascal's decision, by name) unchanged. Read on the earlier runs' records: Beltway's pass (frame
7 802, rp 115) has the nearest other car 17.7 units away on the race clock (10.6 by frames from the green, section 15); Island's two
passes at rp 133 (`bt/gates_r3`), 8.7-8.8 units: both admitted by (b).

The by-name table as it stood at 00bfc7c (its measured figures; no longer test data):

| case | margin | reason and figures (as the table held them at 00bfc7c) |
|---|---|---|
| 4cab-e0-normal-rain-F-1-chase | need | linked on Big Forest: link-added, under the budget: bt/test_link_gates i0 10 244 at rp 271, the nearest car 10-12 units; alone 8 867, 9 527 at most on the four lines |
| 4cab-e0-normal-rain-F-1 70'S-chase | need | linked on Big Forest: link-added, under the budget: g4_e0_n_rain_f170_chase i0 10 327 at rp 274, 17 units, off the line; alone 9 029 |
| 4cab-e0-normal-rain-COUPE-chase | need | linked on Big Forest: link-added, under the budget: bt/test_link_gates i2 10 310 at rp 258, 30-35 units; alone 8 593 |
| 4cab-e0-normal-rain-CLASSIC-chase | need | linked on Big Forest: link-added, under the budget: bt/test_link_gates i0 10 236, i1 10 382 at rp 258-270, 35-39 units; alone 8 628 |
| 4cab-e0-normal-rain-F-1-cockpit | need | linked on Big Forest: link-added, under the budget: bt/gates_cockpit i2 10 347 at rp 264, 44 units; alone 9 234 (cabinet 0's line), 10 037 (i1's, s7l3) |
| 4cab-e0-normal-dry-F-1-chase | need | linked on Big Forest: link-added, under the budget: bt/test_link_gates i2 10 251 at rp 263, 73 units; alone 9 269 |
| 4cab-e0-reverse-rain-PROTOTYPE-chase | need | four cabinets bunched: g4_e0_r_rain_proto_chase i0 10 126 at rp 36 (F-a's place), the nearest car 9 units, off the line |
| 2cab-e0-normal-rain-F-1 70'S-cockpit | need | alone misses too: ref_e0_n_rain_f170_cockpit 10 134 (rp 282); here cg2_e0_n_rain_f170_cockpit i1 10 222 (a scratch run only) |
| 2cab-e0-normal-rain-PROTOTYPE-cockpit | need | linked on Big Forest: link-added, under the budget: cg2_e0_n_rain_proto_cockpit i1 10 247; alone 9 027 (a scratch run only) |
| 2cab-e0-normal-rain-COUPE-cockpit | need | linked on Big Forest: link-added, under the budget: cg2_e0_n_rain_coupe_cockpit i1 10 499; alone 9 050 (a scratch run only) |
| 2cab-e0-normal-rain-CLASSIC-cockpit | need | linked on Big Forest: link-added, under the budget: cg2_e0_n_rain_classic_cockpit i1 10 242; alone 9 445 (a scratch run only) |
| 4cab-e3-normal-rain-F-1-chase | room | four cabinets bunched: g4_e3_n_rain_f1_chase, 1-4 passes a cabinet up to 10 495 at rp 130-132, the nearest car 4-6 units |
| 4cab-e0-normal-rain-PROTOTYPE-chase | room | alone misses too: ref_e0_n_rain_proto_chase 9 passes up to 10 495 (rp 14, 274, 275); here up to 10 500 at rp 263-266 |
| 4cab-e0-normal-rain-COUPE-chase | room | alone misses too: ref_e0_n_rain_coupe_chase 1 pass 10 494 (rp 275); here g4_e0_n_rain_coupe_chase 3 up to 10 497 (rp 274-275) |
| 4cab-e0-normal-rain-CLASSIC-chase | room | linked on Big Forest: link-added, under the budget: bt/test_link_gates i0 11 passes up to 10 498 at rp 263-264, 27-31 units; alone none |
| 4cab-e0-normal-rain-F-1-chase | room | linked on Big Forest: link-added, under the budget: g4_e0_n_rain_f1_chase i0 6 passes, 29-35 units; bt/test_link_gates i3 1 (10 246, rp 276, 11 units); alone none on all 16 lines |
| 2cab-e0-normal-rain-F-1-chase | room | linked on Big Forest: link-added, under the budget: bt/test_link_gates i0 6 passes up to 10 496, i1 5 up to 10 500, rp 264-275, 62-225 units; alone none |
| 4cab-e0-normal-rain-F-1-cockpit | room | linked on Big Forest: link-added, under the budget: cg4_e0_n_rain_f1_cockpit i2 14 passes, i3 1; bt/gates_cockpit i3 2 (10 499, rp 264, 37 units); alone none |
| 2cab-e0-normal-rain-F-1 70'S-cockpit | room | linked on Big Forest: link-added, under the budget: bt/gates_cockpit i1 8 passes up to 10 250 at rp 257-258, 86-100 units; alone none |
| 2cab-e0-normal-rain-PROTOTYPE-cockpit | room | alone misses too: ref_e0_n_rain_proto_cockpit 12 passes up to 10 493; here bt/gates_cockpit 16 and 26 up to 10 500 |
| 2cab-e0-normal-rain-COUPE-cockpit | room | linked on Big Forest: link-added, under the budget: cg2_e0_n_rain_coupe_cockpit i0 12 passes; bt/gates_cockpit i1 5 up to 10 493 at rp 273-274, 120 units; alone none |
| 2cab-e0-normal-rain-CLASSIC-cockpit | room | alone misses too: ref_e0_n_rain_classic_cockpit 10 passes; here bt/gates_cockpit i1 10 up to 10 491 |
| 2cab-e0-reverse-rain-PROTOTYPE-chase | room | alone misses too: ref_e0_r_rain_proto_chase 10 passes up to 10 498 (rp 0, 42); here g2_e0_r_rain_proto_chase |
| 4cab-e0-reverse-rain-PROTOTYPE-chase | room | alone misses too: ref_e0_r_rain_proto_chase 10 passes up to 10 498 (rp 0, 42); here g4_e0_r_rain_proto_chase 16-56 a cabinet |

The gates rerun under ruling A4-R4 (`tests/test_link_gates.py` whole at 777a091, one lane, `bt/gates_r4`, load 2.97 at the start,
36 min): `2 failed, 49 passed`. Both failures are Beltway's line room, which the rule does not admit:
- two cabinets (F-1, chase), i1 (line slot 0, lookahead 3): 11 passes on the racing line up to 10 497 at rp 121-125, the other car
  39-42 units away on the race clock; alone on that line (`ln_e5_s0_l3`) no pass over 10 200;
- four cabinets (F-1, chase), i2 (line slot 2, lookahead 3): 20 passes up to 10 500 at rp 115-121, the nearest other car 6.5-35.4
  units (some passes bunched, some not); alone on that line (`ln_e5_s2_l3`) none.
Alone, Beltway misses the room only on other lines (`ln_e5_s3_l3`: 3 passes up to 10 344 at rp 115-116). The cockpit cases skipped no
list in this run. The earlier runs of these two cases (section 1, `bt/gates_r2`, `bt/gates_r3`) had at most one such pass. Reported.

## 17. Ruling A4-R5 (4 Dec): the line's room admitted when the pass holds without the other players' cars [O], [R]

A4-R5 replaces A4-R4's condition (b): a line-room miss on a linked cabinet off Big Forest is admitted when the pass's records less
the records of the other players' cars on that pass are at most RECORDS_MAX; with no other player's car drawn it fails. Read per pass
by `vrtools/mame/lua/rival_records.lua` (loaded on the linked RAIN gate cases): the cars' handler draws a computer-driven car or
another player's through the walker with R25 = 0x403b80 and the car's entity in R19 (measured `scratch/runs/r5_r22_e5*`: R19 =
0x400f80 + 0x280 k on the opponents' shadow, body and model lists), its own car through a copy at 0x40c000; the other players are
entities 1..n-1 (node - 1's swap stays within 0..n-1; seen: entities 1-3 at four cabinets); each list's records are the count at the
next compare less its own. Its per-pass line matches frames.txt's pass by frame and peak (every pass of `r5_g2_e5`, `r5_g4_e5`,
`r5_g4_e3`). The fallback (the game's draw distance) was not needed.

**Correction to section 12.** The effects anchored to a car (0xff1849..0xff1d18: 0xff19c9, 0xff1c1b, 0xff1c61, 0xff1c8b...) are drawn
right after this cabinet's own car (the copy at 0x40c000), never after another player's: every effect of the logged passes followed
the own car's body and wheels. The extra effects measured linked (up to 1 236 records against 438 alone) are the cabinet's own car's,
not the other players'; fix option 3 ("the other players' effects off") is void. The other players' F-1s are drawn as a computer car
is (209 records near: shadow 25, model 117, 67; 56 far), the new cars heavier (section 12's "the cars' other draws").

**Checked before the whole run** (the last whole run, `bt/gates_r4`, has no per-pass record of the other players' cars, so the rule
was checked on three fresh scratch rings of the cases it reads, `r5_g2_e5`, `r5_g4_e5`, `r5_g4_e3`, load 3.4-7.8): none had an
on-line pass over 10 200 this time; over every pass above 10 200 (on or off the line) the rule would still fail 7 of 11 (two
cabinets, Beltway, i1), 16 of 35 and 20 of 36 (four cabinets, Beltway, i1, i2), 14 of 32 (Island, i0). Those passes sit at the
budget: the count before the rain is 8 600-9 100 and the rain fills to 10 491-10 497 (rain_count.lua); the other players' cars there
are 0-627 records, so the subtraction rarely reaches 10 200. Beltway's on-line misses of `bt/gates_r4` (up to 10 500 at rp 115-125)
are of that kind.

*Superseded (A4-R6; the release-note line is section 11's):* for A5's release notes (the lead's line then): in linked RAIN races the
rain can thin or be absent for some frames when other players' cars are in view at heavy spots (Beltway rp 115-125 measured: 11 and
20 passes in a 200 s race). The fix option the lead listed
("rivals' effects off, about 32 bytes") rests on the attribution corrected above and would not change these passes; the options that
remain are section 12's 2 (a linked budget) and 4 (the other players at a computer car's detail: no saving for the F-1).

The gates rerun under ruling A4-R5 (`tests/test_link_gates.py` whole at b036f88, one lane, `bt/gates_r5`, load 3.43 at the start,
36 min): `1 failed, 50 passed`. No margin failure (Beltway and Island had no on-line pass the rule did not admit). The failure is a
hard rule outside SKIP_ADMITTED: **four cabinets on Big Forest in RAIN with the CLASSIC, chase view**, i2 (line slot 5, lookahead 3)
skipped a list at frame 8 356 (green + 6 521), rp 270, off the racing line, need 10 616 over the 10 500 budget; the other players'
cars drew 582 records on that pass. Which list is not recorded (skip_list.lua runs on the SKIP_ADMITTED cases only); at rp 270 every
recorded skip was scenery cell 102 (section 12), not asserted here. Also in this run: the two-cabinet CLASSIC cockpit case skipped
one list on i1, a scenery cell, admitted (SKIP_ADMITTED); the pack of four (F-a, findings only) skipped one on i3 (its test records
skips, passed). Reported.

## 18. Pascal's second decision and ruling A4-R6 (4 Dec): what linked play asserts, and what it reports

Pascal's second decision (asked by the lead): accept the Big Forest skip in any view. Ruling A4-R6 (the lead's), replacing A4-R4/R5
for the line's room only: three rules failed on run-to-run variation, because at heavy spots the rain fills to the budget whatever the
other players' cars add (section 17), so on linked cabinets the line's room is measured and reported, not asserted.
`tests/test_link_gates.py` now holds:

| | linked cabinets | one-cabinet references |
|---|---|---|
| one race, the link held | asserted | |
| the swap (F-d), the start clock (F-e) | asserted on the five four-cabinet car cases only | |
| no picture repeated or dropped (stale lists, the overrun counter), the budget 10 500, the logic pass's time | asserted | |
| no list skipped | asserted off Big Forest; on Big Forest a skipped list admitted only when skip_list.lua proves it a scenery cell (any view, any car, two or four cabinets, either direction; the pack too) | |
| need at most 10 100 | asserted off Big Forest; reported on Big Forest | |
| the line's room (RECORDS_MAX on the racing line, RAIN) | reported: per case and cabinet the passes over and the worst count, with the other players' cars' records on them (rival_records.lua), in line_room.txt in the basetemp and printed (now reported.txt, section 19) | asserted, Big Forest's known misses named by pass (ALONE_ROOM: COUPE 1 pass, PROTOTYPE 9, REVERSE PROTOTYPE 10, F-1 70'S and CLASSIC none; five references then, fourteen since A4-R7, section 19) |

The one-cabinet references are deterministic: the same passes over RECORDS_MAX, frame for frame, in the five whole runs of this stage
(`bt/test_link_gates`, `gates_r2`..`r5`) and the scratch references `ref_e0_*_chase`.

Release-note line (the lead's): "In linked races in the rain, the rain can thin for a few frames at the heaviest spots; on Big Forest
a far piece of scenery can be left out for one frame. The frame rate is not affected."

### The gates run under A4-R6 and Pascal's second decision

`tests/test_link_gates.py` whole at 7f40a0f, one lane, load 2.62 at the start and 4.98 at the end: `56 passed in 2141.20s (0:35:41)`.

- Skipped lists: one pass in the run, 4cab Big Forest PROTOTYPE chase, cabinet i1, frame 7482: one scenery cell (caller 0xff846f, cell
  index 102, count 10 519 against the budget 10 500), admitted under Pascal's second decision. No skip in the cockpit cases or the pack
  this run; none off Big Forest.
- Need over 10 100: only on Big Forest (reported), worst 10 519 (the skipped pass above); every case off Big Forest under 10 100.
- The line's room on linked cabinets (reported; line_room.txt): off Big Forest, Island 4cab i0 1 pass (10 273) and i2 2 (10 224),
  Beltway 4cab i0 21 and i3 18 (worst 10 500); the two-cabinet cases off Big Forest none. On Big Forest up to 326 passes on one
  cabinet (4cab F-1 70'S chase i0, one road point, 273), worst 10 500. Some passes over carry no other player's car (0 in the column).
  **Corrected (fix round 1, review I1):** the 326 passes are a PARKED car, not line-room data: 4cab F-1 70'S chase i0 stood at road
  point 273 for 6 544 frames (frame 4 839 to the run's end, lap 0, x/z frozen), beside i2 (2 409 frames there) and i3. Fourteen
  cabinets of this run stood over 400 frames at one road point, all on Big Forest NORMAL (section 19); this run's figures on those
  cabinets measure one parked view, and the run does not count as the gates' evidence (ruling A4-R7).
- The one-cabinet references: the same passes as ALONE_ROOM, asserted.

## 19. Fix round 1 (rulings A4-R7 and A4-R8, 4-5 Dec): every cabinet races [O] `scratch/r7`

**The parked cars (review I1).** In the 56-passed run of section 18 (`bt/gates_r6`) fourteen cabinets stood over 400 frames at one
road point, all on Big Forest NORMAL (4cab F-1 70'S chase i0 6 544 frames at rp 273, lap 0; 2cab PROTOTYPE cockpit i1 7 906 at rp
108; 4cab DRY F-1 i2 6 545 at rp 257; ...), and 8-16 a run in every kept gate run (`gates_r2`..`r5`, `test_link_gates`); off Big
Forest only Beltway i0 (rp 60, 417-801 frames, 3 runs of 7) and Mountain i3 once (423). No one-cabinet reference stood. Ruling A4-R7
makes the plan's racing rule an assertion (a lap or more, never 400 frames at one road point, green to the last measured pass) on
every gate cabinet and every one-cabinet reference.

**The cause: the autopilot drove blind.** `vrtools/mame/lua/collision_log.lua` gives the autopilot the player's place only on a
logic pass whose first five TGP collision calls are the player's cluster. Linked on Big Forest that fails on long stretches: the
longest gap while the car moves 100-560 frames (alone at most 62, linked off Big Forest at most 118); the autopilot steers on the
last place it had, runs off and stops (e.g. `runs/A` 4cab PROTOTYPE i0: a 108-frame gap at 237 km/h, off the road at rp 102, gas 0 at
0 km/h from frame 7 123 to the end). Every park checked followed gaps of 74-220 frames; most parked cars had no other car within 100
units (not jams); the places given were never another car's (0 of about 13 000 over 15 units from the car's own record). Lines alone
did not cure it: on the 13 Big Forest NORMAL cases (40 cabinets) 7:3,4:3,2:3,5:3 left 7 cabinets not racing, 4:3,0:3,6:3,2:3 10,
7:4,4:4,2:4,5:4 4. Ruling A4-R8: with VR_PLAYER_RECORD=1 (set by the gates only) such a pass gives the autopilot the player's own
recorded place (entity 0x400d00 +0x1e/+0x26); unset, the lua runs as before (the diff only adds lines under the switch). The racing
rule of 76ace58 on the gate's lines: without the switch `7 failed, 6 passed` (`bt/red_r8`, all on the racing rule), with it `3
failed, 10 passed` (`bt/green_r8`: two a fault of the new cockpit check, fixed; one a real stop, the line below).

**The lines, re-chosen by racing only** (linked, RAIN, the switch; plan section 3): Big Forest NORMAL cabinet 0's (1, 6) ran off at
the hairpin near rp 108 in DRY and stood against the wall 1 069 frames with its place known; 5:3,7:3,4:3,0:3 raced on all 40 cabinets
of the 13 cases. Mountain's (0, 6) stood 425 frames at rp 74; 7:3,5:3,2:3,3:3 raced in 2 x 2 rings. Beltway's table put two pairs on
one lane (slots 6 and 0, 2 and 3) and its cars stood 400-800 frames against the walls at lookaheads 3-6, with or without the switch;
6:2,5:2,2:2,4:2 (four lanes, lookahead 2) raced in 4 x 2 rings. Island and Big Forest REVERSE unchanged (REVERSE raced 6 of 6 with
the switch). The switch stops nothing that raced before: a Bay Bridge pair (1:3, 4:3) raced with and without it; Beltway's stops
occur without it too.

**The one-cabinet references** (review I3): fourteen, every RAIN case's course, direction, car and view on cabinet 0's line, with the
switch. All race; their passes on the line over RECORDS_MAX (ALONE_ROOM) are the same, frame for frame, in two runs (`scratch/r7`
alone1, alone2, four at a time): PROTOTYPE chase 4, COUPE chase 3, PROTOTYPE cockpit 14, COUPE cockpit 16, REVERSE PROTOTYPE 10, the
rest none (Island, Mountain, Beltway and Big Forest with the F-1, the F-1 70'S and the CLASSIC in both views).

**The earlier skips** (rp 257-273 and others, 47 passes in the kept runs): none was on a parked cabinet (the car's stretch at that
road point at most 162 frames).

**The gates run with everything above** (`tests/test_link_gates.py` whole at 7089e21, one lane, `bt/gates_r8`, load 4.49 at the
start, 6.08 at the end): `65 passed in 2703.04s (0:45:03)`. Every cabinet of every case races (laps 2-4, the longest stay on a
gate cabinet 341 frames, Mountain 4cab i1), every one-cabinet reference races and keeps its ALONE_ROOM passes.

**What changed against the figures told so far** (re-measured on racing cabinets: `bt/gates_r8` and the three Big Forest NORMAL
sweeps with the switch, `bt/green_r8`, `runs/P`, `runs/D`: 188 linked Big Forest cabinet-races; earlier = the kept runs, parked cars
included, `gates_r2`..`r6` and `test_link_gates`):

| figure | earlier | now, on racing cabinets |
|---|---|---|
| Big Forest skips | 0-3 cabinets a whole run, in the cockpit (4cab F-1, 2cab CLASSIC) and in the chase (4cab CLASSIC, 4cab PROTOTYPE, the pack): one scenery cell a pass, 1-2 passes a cabinet | in the cockpit only: 4cab F-1 cockpit 1-5 passes on 1-3 of its cabinets in three of the four runs (rp 263-264), 2cab F-1 70'S and PROTOTYPE cockpit one pass each in one run (rp 263, 272); none in the chase view, none in the pack; `bt/gates_r8` none at all. Every one a scenery cell (cells 102 and 38, skip_list.lua) |
| need over 10 100 | Big Forest only, worst 10 519 (`gates_r6`) | Big Forest only: `gates_r8` 28 passes on 8 gate cabinets (29 before fix round 2: miscounted; reported.txt and `scratch/r9/eval_gates_r8.txt` both give 28) (cockpit cases and 4cab REVERSE PROTOTYPE i0), worst 10 411; in the sweeps worst 10 528-10 957, each over 10 500 a skipped scenery pass; off Big Forest none |
| line's room, Big Forest | "up to 326 passes on one cabinet" | that was a parked car (section 18, corrected); racing, `gates_r8`: up to 59 passes on one cabinet (4cab REVERSE PROTOTYPE i2), 27-30 in the cockpit cases (2cab PROTOTYPE cockpit i1, 4cab F-1 cockpit i2), worst count 11 384 (a cockpit pass whose last list entered at 10 411 and added 973 records: records pass the budget by one list, as before, section 1; why that is no hard-rule break: "Records over the budget by one list" below) |
| line's room, Beltway | 4cab i0 21 and i3 18 passes, worst 10 500 | `gates_r8` (new lines): 4cab i3 3 passes, 2cab i1 3, worst 10 331 |
| line's room, Island | 4cab i0 1 pass, i2 2, worst 10 273 | 4cab 1-4 passes on every cabinet, worst 10 491 (lines unchanged; run-to-run) |
| one-cabinet references' misses (ALONE_ROOM) | five references: COUPE chase 1, PROTOTYPE chase 9, REVERSE PROTOTYPE 10 | fourteen with the switch and the new cabinet 0 lines: COUPE chase 3, PROTOTYPE chase 4, PROTOTYPE cockpit 14, COUPE cockpit 16, REVERSE PROTOTYPE 10, the other nine none |
| parked cabinets | 8-16 a whole run | none in `gates_r8` (gate cases and references) |

The pack of four (one line, not a gate case) in `bt/gates_r8`: one race, the hard rules and no skip; need over 10 100 on 2 cabinets (8 passes, worst 10 174); its i3 stood 495 frames at rp 239 (the racing rule reported, not asserted, for the pack: reported.txt).

**Records over the budget by one list** (re-review N1) [R], [O] `scratch/r9/eval.py` over the kept `bt/gates_r8` and
`bt/green_r8` (no MAME; its output `scratch/r9/eval_gates_r8.txt`, `eval_green_r8.txt`):

1. *Why a frame passes the budget.* The walker's compare (0xff848a / 0xff84a2: `cmp.w 5011B0, 5011A0; bgt` to its return) reads
   the frame's record count against the budget before each list, never after: a list entered with the count at or under 10 500 is
   drawn whole, whatever it adds; only a list entered above it is skipped, and frames.txt counts that (lists skipped). Sources: the
   ROM sites and the byte search in `docs/spike/2026-11-phase28-draw-budget-findings.md` section 4, the docstring of
   `vrtools/arcade/budget.py`, the walker's compare in the recon's section 2.2 (`docs/spike/2026-11-phase28-polygons-recon.md`),
   frame_rate.lua's need (the highest count the walker compared). So a pass's records exceed the budget by at most what is drawn
   after its last compare: the last list.
2. *The bound, measured.* Passes with records over 10 500: `gates_r8` 125 (117 on linked Big Forest cabinets, 8 on its one-cabinet
   references; none on Island, Mountain or Beltway), `green_r8` 54 (Big Forest). On every one, records minus need is at most 973, and
   973 on the worst: the records of scenery cell 102, the frame's last list when drawn (section 12c). So records stay under 10 500 +
   973 on these passes; the worst seen are 11 384 (`gates_r8`, 2cab PROTOTYPE cockpit i1, frame 4 815: need 10 411 + 973) and 11 455
   (`green_r8`, 4cab F-1 cockpit i0). The largest cell of the original courses is 1 566 records (Phase 28 findings section 4; the
   converter caps a cell at 5 500, `polyrom.MAX_RECORDS`): no larger list than 973 crossed the budget in these runs, and no bound
   above that is measured.
3. *What lies above the budget.* For MAME, Phase 28 established that nothing is sized by the record count (findings section 4,
   recon section 2.2): the display list (64 KB, 32 768 entries a list, double-buffered) grows by 8 entries and a 26-entry matrix an
   object whatever its records, and peaked at 11 800 bytes of 65 536 (18 %) with every list drawn (Big Forest's heaviest race frame
   10 400 bytes, 142 objects); MAME's quad buffers hold 1 000 000 quads (`model1_v.cpp:1728`); each object's size word (the budget)
   caps only that object's records in `push_object`, and no object reaches 5 500; with the budget at 30 000 every list was drawn and
   every run held its rate (findings section 3). The first fixed capacity in MAME is therefore the display list, filled by objects,
   not records; its use in linked play (more cars) was not logged in A4 (frame_rate.lua does not read it). For a real board the
   capacity is **not established**: Phase 28 (findings sections 9 and 13.8) says Sega's 5 500 may match the renderer's capacity per picture and
   the raised budget is untested on a board; the set is for MAME.
4. *The signals asserted.* `_hard` (tests/test_link_gates.py) keeps every message of `linked.frame_problems` but the need margin's:
   "frame N: K lists skipped, budget B" (lists skipped 0 and budget 10 500 on every pass; on Big Forest a skip admitted only when
   skip_list.lua proves every list a scenery cell) is the signal that no list was dropped; "frame N: the overrun counter moved"
   (0x501148, the game's count of passes whose work took over two vblanks: a time signal, not a count of records dropped) holds the
   rate. `gates_r8`: over 405 558 passes on 82 cabinet runs the counter moved on none and no list was skipped, the 125 passes over the
   budget among them; `green_r8`: the counter moved on none of 196 576 passes, 2 passes skipped a list (4cab F-1 cockpit i0, frames
   7 558-7 560, the admitted scenery cells above).

So a frame over the budget by one list breaks none of ruling A4-R1's hard rules (need at most the budget, no list skipped off Big
Forest, the overrun counter still, the logic pass's caps); its records count only against the line's room (RECORDS_MAX 10 200),
reported on linked cabinets (A4-R6) and asserted on the references (ALONE_ROOM).

**The cockpit check, tightened (fix round 2)** [O] `scratch/r9`: every departure from the cockpit that begins in the measured window
must come back to mode 2 later in the log, whether or not it is the last change logged. The only allowance: one that begins less than
CRASH_CAMERA (128) frames before the cabinet's last logged pass may still be on the game's crash camera when MAME stops (recorded,
not failed); a departure after the window's last pass is not the window's. 128: every return in the kept cockpit logs, 7 departures
on 17 cockpit cabinet runs of `bt/gates_r8` and 12 on 12 of `bt/green_r8`, each back in mode 2 after 128 frames. The departures and
the whole need-over-10 100 list are in reported.txt.

The other two files at 7089e21, one lane: `tests/test_link_paths_mame.py` (load 4.94) `15 passed in 1422.08s (0:23:42)`;
`tests/test_link_one_cabinet.py` (load 5.34) `8 passed in 430.47s (0:07:10)`.
