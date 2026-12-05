# Study: more than 16 cars in a race (stretch goal, up to 40)

Started 2026-12-02, on the word of the project owner: "Do the study now". This study changes nothing in the game. It finds each place where the arcade program and this project limit a race to 16 cars, the free RAM for more car records, and the cost of each car in frame time. The goal comes from his list of 2026-11-30: "edit how many opponents on track (to add up to 40)".

The addresses come from the arcade program (the boot pair, FC0000 to FFFFFF), disassembled with `build/bin/model1dis` from each function start in `assets/games/vr/vr_map.txt`. This file describes the code in words. It has no bytes of the program.

## The result in short

- **It is possible.** The arcade program does not count to 16 in its loops. It keeps the car count in two RAM cells: 501114 (16) and 501118 (15, the count less one). The game start writes them at FE110F, FE115F and FE118D. About 55 places read them.
- **The car records must stay one block.** The 16 records (0x280 bytes each) are at 400D00 to 4034FF. Seven routines get a car from the first car plus a step of 0x280. So the records for 40 cars must be one block of 0x6400 bytes (25 KB) in a new place.
- **Free RAM is there.** Work RAM 503100 to 51FFFF (115 KB) has no use in a race. The Extended project measured that the game does not touch 500000 to 53EFFF after the boot clear, except its own low cells. Its storm uses 520000 and up.
- **The layout is data.** A table in the program ROM (FD26E4, 197 entries, count at FD26E0) gives each object of the game its place, its size and its handler. A builder patch of this table can move the car block. No code must move.
- **About 12 fixed tables need a change.** Some tables have one entry for each car number (0 to 15): the car table, the start order, a sound table, and three tables of linked play. The full list is below.
- **Our own code reads 16 in about 110 lines in 15 files.** The championship and RELODY save formats also keep 16 drivers.
- **Measured:** the count cells work. With `VR_STUDY_CARS=4`, 8 or 12 the game races 4, 8 or 12 cars with no fault. The free RAM stayed unchanged for 15,000 frames.
- **Speed:** each car costs about 0.05 to 0.14 ms of emulation time in a frame. 24 more cars add about 1 to 3 ms. A frame has 16.7 ms. See "Measurements".

## How the game keeps its objects

The boot routine FE14BF builds a list of 197 objects from 400000, from the ROM table at FD26E4. Each table entry has 18 bytes: the flags (+0), an id byte (+4), the size of the record (+6), the handler (+A) and a RAM cell that gets the address of the record (+E). The size is also the offset to the next record. The main loop FE1BEA walks the 197 records with `add.w 6[R25], R25` and calls the handler at +A of each record with bit 31 of +0 set.

The objects (the full dump is made by the study script in the scratchpad):

| Entries | RAM | Record size | What | Cell of the first |
| --- | --- | --- | --- | --- |
| 0 to 10 | 400000 to 400CFF | 0x80 to 0x280 | Game control objects. Entry 10 (400A80) keeps a table of the car records by car number at +1E. | 501390 for entry 10 |
| 11 | 400D00 | 0x280 | Car 0, the player's car (handler FE8925) | 501320 |
| 12 to 26 | 400F80 to 4034FF | 0x280 | Cars 1 to 15 (handler FE89D2). Id byte 1 to 15. | 501324 for car 1 |
| 27 to 44 | 403500 to 404580 | 0x80 to 0x280 | Other game objects | |
| 45 to 65 | 404580 to 407780 | 0x280 | 21 records with handler FF7197 (indexed as 501350 + n x 0x280, 177 places) | 501350 |
| 66 to 193 | 407880 to 40B880 | 0x80 | A pool of 128 small records | 501358 |
| 194 to 196 | 40B880 to 40BC80 | | Other game objects | |

The objects end at 40BC80. The battery RAM from 40C000 keeps the settings and the link state. So the battery RAM has no room for 24 more car records.

## Each place that limits the race to 16 cars

### A. Loops that use the count (no change needed)

These walk the car list from 501320 or 501324 with the +6 link, for 501114 or 501118 cars. They work for any count when the records are linked.

| Address | What |
| --- | --- |
| FE1DD0, FE22C9, FE2458, FE2A23, FE42A4, FE4C32 | Each phase turns on the other cars and sets their handler. |
| FE1EF8, FE28A8, FE2BF7, FE2C7F, FE2D72, FE30A1, FE3513, FE3779, FE3BA5, FE5096, FE6526 | Each phase turns off the other cars. |
| FC0EFF | The race start calls FE8918 for each other car. |
| FEA4A0, FEA597 | The rank sort. It uses a table at 503080: 8 bytes for each car (503080 to 5030FF for 16 cars). For 40 cars the table ends at 5031BF. That RAM is free (see "Free RAM"). |
| FE8905, FE4A5E, FC2383, FF50CD, FF48CF | The place of a car (+123) against the count, and the place on the screen. The place text has two digits and handles 11 to 13 as "TH" (FC2398, FF50F1). |
| FE8C63 | The start point on a rolling grid: the line point E3 less (count - car number) x 3. It works for any count. The course must have room on its line. |
| FE7210, FEF9BF | The table of car records by car number in entry 10 (400A9E). 4 bytes each. The record has room for 152 cars and uses no other field after +1E. |
| FEFD90, FEFDE6, FFCB7C | The draw of the other cars and a camera list. They walk with +6. |

The car-to-car logic of a driver looks only at the car before it (+198) and the car after it (+19C), which the rank sort sets. So the cost of contact grows with the count, not with its square.

### B. Code that needs one block of car records

| Address | What |
| --- | --- |
| FEAD47 (FEAD50, FEADAD, FEAEF7) | The course map draws a mark for each car. It starts at the last car (the first car + count x the step - the step) and goes back by the step. |
| FEB56D (FEB5AE, FEB643, FEB68F) | A visibility test of each other car with the TGP. It steps by the size of car 1. |
| FEE2CD (FEE309), FEE36F (FEE676), FF0737 (FF071B), FF07F7 (FF07DC, FF0850), FEFF97 (FF06E4) | The cameras of the attract and of the replay: car = the first car + n x the step. Most take n from 0 to 7. FEE676 takes any n. |

With all cars in one block in the new place, these work with no change.

### C. Tables with one entry for each car number

The id byte (+4) of a car is its number: 0 for the player, 1 to 15 for the others. These tables have 16 entries.

| Table | What | Change for 40 cars |
| --- | --- | --- |
| FCD395 (and FCD195 for the player colours), read at FE8A91 | The car table: 32 bytes for each car. Five model pointers, the line, the start point, the performance number. | A new table of 40 records in a free ROM area, and the two addresses in FE8A91. The builder already writes this table for the car directory. |
| FE45E6, read at FE45D1 | The start order: a row of 16 car numbers for each cabinet. The row is chosen by 40DCA2 (the cabinet number) and `mul.w #10`. | New rows of 40 bytes, and the row size. |
| FEA7F0, read at FEA57C and FEA6A5 | A sound code for each car number (the voice when a car passes). 16 halfwords. | 40 halfwords. Repeat the 16 codes. |
| B00144, written at FE1934 | Linked play: the master writes 8 bytes for each car into the memory of the link board, from B00144 (B00000 + 0x144). For 16 cars the table ends at B001C3. The first cabinet record starts at B001D4 (table FE1AE2). | 40 cars write past B001D4 into the cabinet records. Move the table, or keep linked play at 16 cars. |
| 40D808 record + 0x144, read at FE8A2A and FEEEE7 | Linked play: the same 8 bytes for each car, read back on each cabinet. | The same as B00144. |
| 40D839, read at FEEEBC | Linked play: one byte for each car number (the cabinet of a car). | 40 bytes, in battery RAM that is not used. Or keep linked play at 16. |
| B00114, written at FE190B | Linked play: one byte for each car number in the link board memory (B00000 + 0x114). | 40 bytes end at B0013B, before B00144. Check the cells from B00124 first. |
| 40D833, read with `test1 R0` at FE19EC, FEADE7, FEAF31 and two more | A bit for each car that a person drives. `test1` reads one 32-bit word, so car numbers 32 to 39 read the bits of cars 0 to 7. The course map then shows car 32 as a person's car. | A patch of the five places, or give the 24 new cars the numbers 16 to 39 and test a second word for 32 and up. |
| FF4061, FF5A48 | A value for the player's car number only (a pit table, a per-cabinet byte). | No change. The player is always a car number below 8. |

### D. Other limits

| What | Where | Note |
| --- | --- | --- |
| The draw budget | 5011B0, set to 157C at FE11BD. The draws at FF848A and FF84A2 take from it. | 40 cars take more of the budget, and the scenery far away can drop. Our program already returns an endless budget for these reads when the car detail setting is on (`gameplay.cpp`, `read32_value`). |
| The time table | 502800, 4 bytes for each object of the main loop (FE1C4A). | 221 objects end at 502B74. That RAM is not used (the dumps show zero to 503000). |
| The lines of the other drivers | 7 line tables, two drivers on each line. | 40 cars share the 7 lines: about 6 cars on each line. RELODY level 2 can give lines of its own. |
| The start grid | The car table gives each car a start point. | 40 cars need a grid of 20 rows. On a short start straight the last rows stand in the last turn. Our grid in pairs (report 14) computes the places. |

### E. Our own code

Each line below reads 16 cars or 15 drivers. All must read the count.

| File | Lines | What |
| --- | --- | --- |
| `gameplay.cpp`, `gameplay.h` | about 28 | The car records (0x400d00 to 0x403280), the colours and models of the other cars, the Live Monitor of linked play |
| `championship.cpp`, `.h` | about 22 | The points of 16 drivers, in the settings key `championship` |
| `relody.cpp`, `.h` | about 18 | The opinions of 15 drivers, in the settings key `relody_opinions` |
| `standings.cpp`, `.h` | about 20 | The list in the race and the battle line |
| `cup_table.cpp`, `.h` | about 7 | The cup table on the RESULT screen. 40 rows do not fit on one screen. |
| `autopilot.cpp`, `opponent.cpp`, `host.cpp`, `script.cpp`, `video.cpp` | about 12 | The test driver, the C++ opponent driver, the names |
| `tests/games/vr/*.cpp` | many | The tests read the 16 records |

The saved championship and the saved RELODY opinions need a new format that keeps up to 40 drivers. An old save must still load.

## Free RAM

| Proof | Result |
| --- | --- |
| Seven RAM dumps in a race (frames 200 to 5000, `VR_RAM_DUMP`) | Work RAM from 5030C0 to 53FFFF is zero in each dump. |
| The Extended project (`extended/vrtools/arcade/weather/carrier.py`, spike 70's RAM check) | The boot clears 500000 to 53EFFF at FE1469. Nothing else touches this range in a race, the results, the name entry, the attract or a second game. The storm uses 520000 to 53EFFF. The test menu's memory test writes over all of it (not in a race). |
| The canary test of this study (`VR_STUDY_CANARY=1`) | 503100 to 51FFFF filled with A5 after the boot. 0 bytes changed in 15,000 frames: the course choice, the grid, a race, the end of the race and the attract. |

The car block for 40 cars can go at 510000 to 5163FF. The rank table grows into 503100 to 5031BF. Both are below the storm RAM. The new block must be in `extended/vrtools/arcade/weather/layout.py` as a block, so that no later patch takes it.

## Measurements

Measured 2026-12-02 with the study switches in `gameplay.cpp` (branch `vr-more-cars-study`) and `/home/pc/vr-sets/tools/cars-study.sh`. The program drives Bay Bridge by itself, hidden, for 4000 frames. `VR_STUDY_CARS=N` writes N and N - 1 into the count cells after the game start writes 16 and 15.

### The count cells

- With N = 4, 8 and 12 the grid phase turned on N records, and the race ran with N cars to its end (the log line "active records").
- With N = 1 the boot did not end. A count of 1 makes 501118 zero, and a `dbr` loop with zero runs 2^32 times. So the smallest count is 2. The study writes the count also in the boot, where the game does not expect it. A real change writes it only at the game start.

### The cost of each car

Two rounds, in the order 16, 12, 8, 4. Another session ran builds and tests at the same time (load 11 on 4 cores), so each value has a large noise. On a quiet PC the emulation time on a dry Bay Bridge is 2.4 ms (M8 measurement).

| Cars | Emulation, round 1 (ms) | Emulation, round 2 (ms) | Mean (ms) | Render, mean (ms) |
| --- | --- | --- | --- | --- |
| 4 | 6.02 | 4.75 | 5.39 | 15.9 |
| 8 | 5.53 | 6.19 | 5.86 | 15.3 |
| 12 | 8.46 | 6.79 | 7.63 | 16.8 |
| 16 | 6.30 | 7.00 | 6.65 | 15.3 |

- A straight line through the means gives 0.14 ms for each car under this load. The load made all times about 2.7 times the quiet time. So on a quiet PC a car costs about 0.05 ms.
- 40 cars: about 1.2 ms more on a quiet PC, about 3.3 ms more under this load. The frame has 16.7 ms. Rain adds up to 12 ms on two road parts (M8). Rain with 40 cars can then miss frames on those road parts.
- The render time shows no trend with the count in this noise. The GPU draws the cars, and 24 more cars of about 100 to 300 faces each are small against the course.
- To confirm: run `cars-study.sh` again on a quiet PC, and add a rain run.

## A plan, if the project owner wants it

1. The builder moves the car block: entry 10's size jumps from 400A80 to 510000, 40 car records follow, and the last car's size jumps back to 403500. The count at FD26E0 grows by 24. The table moves to free ROM. (1 day)
2. The three count writes at FE110F, FE115F and FE118D take the count from a new setting, Cars, 16 to 40 (his answer of 2026-12-02). (2 hours)
3. The car table, the start order and the sound table get 40 entries. The 40D833 tests get a patch. (1 day)
4. Linked play stays at 16 cars (his answer of 2026-12-02). The count is always 16 in a linked race, so the four link tables and the link board memory need no change. (2 hours)
5. Our own code reads the count. The championship and RELODY get a save format for 40 drivers. The cup table gets pages. (2 to 3 days)
6. Tests: the lockstep test with 16 cars must give the same hashes as today. Races with 24, 32 and 40 cars on each course, with the autopilot. (1 to 2 days)

The total is about 1 to 2 weeks. The risk that stays: a routine that this study did not find, which keeps a table of 16 by car number and has no reference to the count cells. The search covered each reference to the count cells, the car base cells, the 0x280 step and the car number byte. A table that the code reaches only through a pointer can still hide.

## Step 1: room for 40 cars (done 2026-12-02)

The project owner's word: "Yes, start step 1". The study's plan put the whole car block in work RAM. The build uses a better layout:

- Cars 0 to 15 stay at 400D00 to 4034FF. The 24 new car records follow them, at 403500 to 4094FF (car numbers 16 to 39, handler FE89D2). So the player stays at 400D00, the rain and lightning code of Extended (which writes 400D00 in its code) needs no change, and our code that reads 16 cars still works.
- The 170 objects that were after the cars (entries 27 to 196, 403500 to 40BC7F) move to work RAM at 508000 to 51077F. The last new car's size jumps there. The game reaches each of them through its cell or the list. The boot clears work RAM (FE105C) before it builds the list (FE1071).
- `extended/vrtools/arcade/morecars.py` writes the new table of 221 entries at 329000 in the program ROM, puts 221 at FD26E0, and changes the reader at FE14C6 to `mov.w #329000, R19`. It checks each value of the arcade first. The unified packs and the custom pack have it (`Pack.more_cars`). `VR_MORE_CARS=0` builds the old layout, for a test that compares the two.
- Our code: the scenery pool (407880 in the arcade) moves with the other objects. `board_first` in `gameplay.cpp` reads its place from the cell 501358 when the ROM has 221 objects.
- The pack versions: unified 13, custom 9.

Tests (`/home/pc/vr-sets/tools/cars-pack.sh` and `cars-test.sh`):

| Test | Result |
| --- | --- |
| The drive test (32 races, 1200 frames) on the unified pack with the patch and without it | The car hashes are equal in all 32 races. |
| The lockstep test on the pack with the patch | 32 of 32 races equal to the interpreter. |
| The gameplay test (`vr_gameplay_test`) | Passed. Its machine has no arcade boot ROM, so `board_first` uses the moved pool only when the count at FD26E0 is exactly 221. |
| A race with 24 cars on the first course (`VR_STUDY_CARS=24`, 4000 frames, the autopilot) | 24 records active. 1 lap, no stop, no crash. |
| A race with 40 cars, the same test | 40 records active. 1 lap, no stop, no crash. |

The cars 16 to 39 still read the car table and the other tables past their 16 entries (step 3). So their models, lines and start places are not correct yet.

## Step 2: the Cars row (done 2026-12-02)

The project owner's word: "Yes, start step 2".

- `morecars.py` replaces the two count writes of the game start of a race of one cabinet (FE110F to FE111F, 17 bytes) with a call to a routine at 32A000 in the program ROM. The routine takes the count from the cell 411F80 (the runtime's battery RAM, free between the link vote's counters and the cars' cells). A value below 16 or above 40 gives 16. It writes the count to 501114 and the count less one to 501118. A linked race starts on another path (FE115F, FE118D) and keeps 16 cars.
- The Game page has the row **Cars**: 16 to 40 in steps of 4, 16 by default, the settings key `cars_in_race`. The row shows only in a set with room for 40 cars (`has_room_for_cars`: 221 objects at FD26E0). In a cup the count does not change, as the car. A change in a race takes effect at the next race.
- `gameplay.cpp` writes the setting to 411F80 on each frame, and the log gets the line "VR cars: the game races N cars" when the count changes.
- Test switches: `VR_TEST_CARS=N` in `vr_course_choice_test` and `vr_pack_link_test`.

Tests (`/home/pc/vr-sets/tools/cars-step2.sh`):

| Test | Result |
| --- | --- |
| The drive test with the default (32 races) | 16 cars in each race. The car hashes are equal to the pack without the patch in all 32 races. |
| A race with `VR_TEST_CARS=24`, then 40 (the first course, 4000 frames, the autopilot) | The game races 24, then 40 cars. 1 lap, no stop, no crash. |
| A linked race of two cabinets with `VR_TEST_CARS=40` | Each cabinet races 16 cars. The two cabinets race the course that won the vote. |
| The lockstep test | 32 of 32 races equal to the interpreter. |
| The gameplay test | Passed. |

## Step 3: the tables of 16 cars (done 2026-12-02)

The project owner's word: "push, start step 3".

- `morecars.py` adds three routines and a table in the block at 32A000:
  - The car record (FE8AB0): car n takes the record of the course's car table for n below 16. From 16 it takes the record of car 1 + (n - 16) mod 15: its five models, its line and its pace.
  - The start point (FE8ADB): cars 16 to 30 start 16 road points ahead of the car whose record they take, and cars 31 to 39 start 32 points ahead. The arcade tables put car n at point n (1 to 15), the grid in pairs (report 14) at 2 to 16. So no two cars of one line share a point. The player still starts last.
  - The start order (FE45D1): the loop gives the numbers of its row to 16 cars only. Cars 16 to 39 keep the numbers of the object table.
  - The pass sound (FEA57C, FEA6A5): a table of 40 halfwords, the 16 sounds of the arcade again and again.
  - The bit of a car that a person drives (FE19EC, FE8D48, FEA949, FEADE7, FEAF31): a routine gives Z = 1 (no person) for the numbers 32 to 39, else it does the arcade's `test1`.
- The program (`gameplay.cpp`): the boot writes the count one time (FE104E calls the code at FE110F), and the program reads `settings.ini` after the boot. So the program also writes the count of the Cars row into the count cells in a set of one cabinet, when no car record from 1 to 39 is on. The game turns the cars on and off by the count, so a count that changes while cars are on can leave a car on. The old study switch `VR_STUDY_CARS` is gone: `VR_TEST_CARS` takes its place.

Tests (`/home/pc/vr-sets/tools/cars-step3.sh`):

| Test | Result |
| --- | --- |
| The drive test with the default (32 races) | The car hashes are equal to the pack without the patch in all 32 races. |
| The lockstep test | 32 of 32 races equal to the interpreter. |
| 16 cars on each of the 15 entries, 4000 frames with the autopilot | No crash. The other drivers: 0 frames stopped on each entry. |
| 40 cars on each of the 15 entries, the same test | No crash. The other drivers: 0 frames stopped, except 6 frames on Pacific Coast. The test driver stops behind the traffic on Alpine (24 frames), Pacific Coast (98) and Surfers Oval (48). With 16 cars it stops on none. |
| The program (`vr-native`) with `cars_in_race = 40`, Bay Bridge, the autopilot | The game races 40 cars. The HUD shows "37TH/40". Picture: `docs/media/more-cars-40-bay-bridge.png`. |
| The gameplay test | Passed. |

Open for step 4: the standings list of the race (report 7) does not show with more than 16 cars, and the cars 16 to 39 have the colours of the car whose record they take.

## Step 4: our own code (2026-12-02)

The project owner's word: "Yes, start step 4".

- `src/games/vr/cars.h` (new): one place for the car constants (`ARCADE_CARS` 16, `MOST_CARS` 40), the record of car k, the record number of a pointer, and the count of the race now (`race_car_count`, the cell 501114).
- The standings in the race and the battle line (`standings.*`): arrays for 40 records, and the loops go to the count of the race. The list shows the leader, the cars near the player and the last car of the race.
- The championship (`championship.*`): a cup keeps its count of drivers (16 to 40, the Cars row at its start), and the program races that count until the cup has no race to come. The settings line has as many numbers as the cup has drivers: a line of 16 (each version before) still loads. The points stay 25 to 1 for the first ten.
- The cup table (`cup_table.*`): the places 1 to 16, then the player's line when the player is 17th or lower. Then the header goes, so that the table keeps its 18 lines.
- RELODY (`relody.*`): opinions for 39 drivers. The settings line keeps 15 opinions (as each version before) and grows only when a driver after the 15th has an opinion that is not 0.
- The names: the roster in `settings.ini` keeps 15 names. A driver after the 15th takes the next name of the game's ranking table, else "#17" to "#40".
- The C++ opponent driver (`opponent.*`), the test autopilot, the cars of the directory and their colours (`gameplay.cpp`): the record range of 40, and the loops go to the count of the race. Two places keep 16 on purpose: the observer of a linked race (a linked race has 16 cars) and the reflections, which are for the first 8 records.
- A fault found by a cup of 40 cars: the end screen of a race (FC2346) draws the player's place in large digits from tables for the places 1 to 19. The 40th place read a pointer past them, and the tile copy (FF9436) wrote FF over the stack and the work RAM. `morecars.py` now gives that routine the arcade's "not in the race" exit for a place of 20 or more (routine `place_routine`, site FC237E). So the end screen shows no large place for the places 20 to 40.

Tests (`/home/pc/vr-sets/tools/cars-step4.sh`, `cars-step4b.sh`):

| Test | Result |
| --- | --- |
| The championship test (new checks: a cup of 40 drivers, its line, an old line of 16, the table "top 16 plus mine", the RELODY line) | Passed. |
| The gameplay test | Passed. |
| The drive test with the default (32 races) | The car hashes are equal to the pack without the patch in all 32 races. |
| The lockstep test | 32 of 32 races equal to the interpreter. |
| An Arcade Cup of 40 cars that the program races by itself (the test driver, 40000 frames) | The three races run to their end with no fault. The test driver ends each race at the time limit, 40th, with no points. The final table shows the places 1 to 16 and "40 YOU", with no header. The settings line has 40 numbers. |
| An Arcade Cup of 16 cars, the same test | Race 1 as before: the table with its header and 16 lines. |

Two findings of these tests, for later:

- The memory of the program grew by about 1.1 GB for each race of a cup in a hidden run: 1.2 GB, 2.3 GB, 3.5 GB, then 4.9 GB in the cup of 40 cars. The build of `vr-complete` without this work did the same. So it was a fault from before, not of more cars. The memory-fix session found the cause (commit 1d2f02c): a hidden window gets no swapchain picture, so the GPU renderer did not wait for the GPU, and the frames piled up in the queue of the software Vulkan driver. It was not the restart between races. With the fix, a hidden 3-race cup stays at 836 MB.
- The cars 16 to 39 start 16 or 32 road points ahead of the arcade cars, so they lead the race from the start. In the cup of 40 cars, the drivers #31, #30 and #29 took the first three places. A start place behind the player, or a grid in rows, is a choice for the project owner after his drive.

## The start places: the player last (2026-12-02)

His word of 2026-12-02: "do the more cars study, since i want the player to start last".

A dump of the RAM at race frames 1 and 200 of a race of 40 cars on each course, in both directions (`/home/pc/vr-sets/tools/cars-grid.sh`, the test switch `VR_RAM_DUMP_AT` with a name for each direction), found a fault in the start places of step 3. The arcade tables of Bay Bridge and Acropolis in reverse put the cars on the points 2 to 30, not 1 to 15. The new cars, 16 points ahead, then stood among the arcade cars, and two cars stood on one place (0.0 m apart on Bay Bridge).

The correction (`morecars.start_routine`): car n from 16 takes the start point of its record plus (m + 1) x (the highest start point of the records 1 to 15 of the course's table, plus 2), with m = (n - 16) / 15. So each block of 15 new cars stands ahead of the whole arcade grid and of the block before it.

The result with the correction (pack `mc-e`):

| Measure | Result |
| --- | --- |
| The player's place at race frame 200 | 40th on each course in each direction, except the two below |
| The smallest distance of two cars on the grid | 2.8 m on Beltway (normal), 4.5 m or more on each other course and direction (the arcade's own grid in pairs has 4.5 to 5 m) |
| The length of the grid of 40 cars | 320 to 600 m (the arcade's 16 cars: 120 to 250 m) |
| Cars slow at frame 200 | 0, except 1 on Bay Bridge in reverse |

The two exceptions are a rule of the arcade: on Big Forest and on Alpine in the normal direction, the game puts the other cars behind the start line, by their numbers (FE8C63: the road point E3 - (count - car number) x 3), and the player near the front. With 16 cars the player starts 8th on Big Forest. With 40 cars the player is about 10th at frame 200. This study keeps the rule of the arcade. His answer of 2026-12-02: "Keep arcade rule".

## Small counts: the time trial (2026-12-04)

The time trial (docs/ROADMAP.md, "A time trial") needs a race with the player alone. Measured with `VR_TEST_CARS` on copies of
pack 22, on Big Forest, Bay Bridge and Acropolis:

| Count | Result |
| --- | --- |
| 1 | The race did not start. About 28 places read 501118 (the count less one), and a `dbr` loop with 0 runs 2^32 times. |
| 2 | The game jumped to B86140F3 and stopped ("CPU - AM1 - 1"). |
| 3 and 4 | The race runs. |

A trace of the last 256 instructions in the interpreter and a watch of the writes found the cause for 2 cars. The main loop
calls the pointer at 40DF20 (`jsr [R0]` at FFE2A8). The rank sort FEA4A0 links the cars between the first and the last
(FEA646: `mov.w 501118, R0`, `dec.w R0`, then the loop to the `dbr R0` at FEA664). With 2 cars R0 is 0, and the loop ran
2^32 times: its writes of the +198 and +19C links went over the battery RAM up to 40DF20. The builder now puts `br FEA664` in
the place of the `dec.w R0` (`morecars.py`, step 5). The loop then runs count - 2 times: the same as before for 3 cars and
more, and 0 times for 2 cars. A count of 1 needs a change at each of the 28 places. So the time trial races 2 cars and parks the
second one (`gameplay.cpp`).

The second car, tested in races of 2 cars:

- Off (bit 31 of its first word) on each frame: the game does not draw it. It stays on its grid slot, and the course map
  still shows its mark there.
- Off and at the player's x and z on each frame: the mark goes under the player's mark. But the game reacts to the car. A
  drive with fixed inputs ended with another speed and road cell, also with the car 500 units above or below the player.
- Off and at x = z = 50000: no mark on the map and nothing on the road. The lap times are the same as with the car off on
  its grid slot (Big Forest 2648 and 2520 frames, Bay Bridge 2682 and 2532 frames).

## Step 5: the drive of the project owner (a guide)

His word of 2026-12-02: "you may start on non RAM heavy tasks on step 5 in the meantime". The tests of steps 1 to 4 use the test driver. Only a person can say if a race of 40 cars is good to play. This guide is for that drive.

Before the drive:

1. The work must be in `vr-complete` (the merge of `vr-more-cars`). Then start the program as always.
2. The program sees that the unified pack has an older version (12) and builds it again (version 13). This takes about 3 minutes with the stage of the pack, or about 70 minutes from the discs.
3. Open Menu > Game. The row **Cars** shows only in the unified pack and the custom pack. Set it to 40 (steps of 4).

What to drive, in this order (about 30 minutes):

| # | Drive | What to look at |
| --- | --- | --- |
| 1 | A race of 24 cars on Bay Bridge | The grid: the 8 new cars stand ahead of the arcade cars, and you are last ("24TH/24"). The list at the right has 5 lines. |
| 2 | A race of 40 cars on Big Forest | The frames in the traffic, the pass sounds, the course map with 40 marks. Pass at least 10 cars. |
| 3 | The same race, to its end or to the time limit | The end screen: for a place of 20 or more it shows no large place number (a known limit). The RESULT screen. |
| 4 | An Arcade Cup of 40 cars | The cup table after each race: the top 16 and your line. The Cars row cannot change during the cup. |
| 5 | A race of 16 cars | All as before this work. |

What the tests already found, and what is open for his choice:

- The 24 new cars start ahead of the arcade grid, and the player starts last (his word of 2026-12-02). So the new cars lead at the start: in the test cup the new drivers #31, #30 and #29 took the first three places.
- Each new car takes the model, the line and the pace of one arcade car (car 1 + (n - 16) mod 15). So the field has "twins". The Other cars row (Mixed, Your car) gives the cars of the discs to them too.
- The names of the drivers 16 to 40 come from the game's ranking table. When that table has no more names, a driver shows as "#23" and so on. His own names (`driver_names` in `settings.ini`) can fill them.
- The memory of a hidden run grew by about 1.1 GB for each race of a cup. This is fixed (commit 1d2f02c, the GPU queue of a hidden window).
- Linked play keeps 16 cars (his answer).

## Questions for the project owner

1. Do you want linked play with more than 16 cars, or only a race of one cabinet?
2. What is the largest count that you want: 40, or a setting from 16 to 40?
3. On the RESULT screen, the cup table has 16 rows. With 40 drivers: the top 16 and your place, or pages?

## The answers of the project owner

| Question | Answer (2026-12-02) | What it changes |
| --- | --- | --- |
| 1. Linked play with more than 16 cars? | "One cabinet only" | More cars only in a race of one cabinet. A linked race keeps 16 cars. The tables at B00114, B00144, 40D808 + 0x144 and 40D839 stay as they are. The `test1` patch of 40D833 is still necessary, because a race of one cabinet also reads that mask (the course map). |
| 2. The largest count | "Setting 16 to 40" | A new row on the Game page: Cars, from 16 to 40, 16 by default. The builder always makes the block for 40 records, because the object table is fixed in the pack. The game start writes the setting into 501114 and 501118 (FE110F, FE115F, FE118D). The records after the count stay off, because each phase loop turns on only the count (measured with 4, 8 and 12). A linked race always writes 16. The championship and RELODY keep the count of a cup from its start to its end, as the car of the player. |
| 3. The cup table with 40 drivers | "Top 16 plus mine" | The table shows places 1 to 16, and the player's row after them when the player is 17th or lower. The table area of the RESULT screen has 18 rows (rows 22 to 39, `cup_table.h`): the title, the column names and 16 drivers. The player's row is a 19th row. My choice, to confirm at his drive: in that case the column names go, and the title row stays. The row of the player keeps its ">" mark. |
