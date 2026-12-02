# Option B: the readable decompilation

Option A keeps the arcade program as it is and adds features around it. Option B replaces the arcade program, routine after routine, with named C++. This file tells you when to pivot, how to do it, and where each feature of option A touches the arcade program.

## When to pivot

Pivot for one subsystem when one of these is true:

1. A feature needs behaviour that the arcade routine cannot give, and a hook on its inputs and outputs is not enough. Example: an opponent that blocks the player.
2. A feature needs more than three hooks in the same routine.
3. The unified pack or the cars need a table larger than the arcade code can address.

Do not pivot for the full program at one time. The cost is 60 to 100 work days, and option A gives the same game.

## The method

The tools for option B are in this repository now:

- `tools/recomp/` writes C++ from the V60 program (`make vr-static`). This C++ is exact but not readable. It is the start point for a routine.
- The run table is a list of `{address, C++ function}` (`src/rt/rec_rt.h`, `rec::call` in `src/rt/rec_rt.cpp`). A routine in C++ takes the place of the recompiled one when its address is in this table. Since M12 (2026-12-02), `rec::set_override` gives a simpler way: a list of `{address, C++ function}` that `rec::call` reads before the table. The C++ function can do a part of the routine, then continue the recompiled code at an instruction of the routine (`rec::resume`). `src/games/vr/opponent.cpp` is the first example, and `docs/STUDY-RELODY2.md` explains it.
- `tools/model1lock.cpp` runs the interpreter and the other code side by side. It compares the registers on each scanline, and the RAM and the picture on each frame.

Steps for one routine:

1. Find its address and its callers in `assets/games/vr/vr_map.txt` and with `build/bin/model1dis`.
2. Write the routine in C++ against the machine's RAM. Keep the same reads and writes.
3. Put it in the run table.
4. Run the lockstep test on each course. The result must be identical.
5. Only then change its behaviour, behind a setting. The lockstep test then runs with the setting off.

Missing piece: the run table and the override list accept a C++ function only in native mode. The interpreter needs the same hook (`src/core/v60_device.cpp`) before the lockstep test can cover step 4. Estimate: 1 day.

## Legal note

A readable decompilation is a derived work of Sega's program. Do not publish it. Keep it in a private branch, or make it a set of patches that the program applies to the player's own ROM.

## Size

The start-up recompiler finds 518 functions and 24,846 instructions in the arcade set, and 563 functions and 26,463 instructions in an Extended pack. All code is in FC0000 to FFFFFF (the boot pair), plus the builder's new code at 278D70, 2DF9C0, FFF120, FFFEA0 and in RAM at 522000.

## Known routines and data

These addresses come from the two projects' code and documents. They are the map for a pivot. Add a line when you learn a new one.

### Game flow

| Address | What | Used by |
| --- | --- | --- |
| FE1C7D, FE1CA7 | Phase dispatcher. The phase byte is at 501138 (03 and 07 attract, 10 course select, 12 to 14 grid and race, 19 finish, 1C results, 1E name entry). | Scripts, quick restart, each test |
| FC26C8 to FC28A7 | Course select: wheel zones, table base, course lock. | Builder (10-course wheel), M3 |
| FE48ED | Course loader. The builder replaces its body. | Builder |
| FE1D37, FE2160, FE2B07, FE2CF7, FE415B | Bank switch sites. | Builder |
| FC3B4F to FC4208 | Best-time tables: init, insert, attract pages. | Builder, M6 |
| FC68EA, table FC6924 | Coinage. | Free play |

### Cars and opponents

| Address | What | Used by |
| --- | --- | --- |
| 400D00 + 280 x car | Car records, 16 cars. +00 flags, +14 speed, +1E, +22, +26 position, +34 cell, +36 yaw, +156 gear, +15A rpm. | Live Monitor, M8, M9 |
| FCD395, FCD195 | Car table: 16 records of 32 bytes. Five model pointers, a line, a start point, a performance number. | Car colour, M7 |
| FE8A91 | Car table choice. | Builder |
| FEC69D to FECEC4 | Opponent driver, one call in each frame for each car that the program drives. Part 1 (FEC69D to FEC7A6): follows a line, takes the point 2 ahead, sets the pace from the turn and the performance number. Part 1 is in C++ (`src/games/vr/opponent.cpp`). See `docs/STUDY-RELODY2.md`. | M9, M12 |
| FEC7A7 to FECDD0 | Opponent brake and pass logic, two passes: against the car at +19C, then against the car at +198. | M12 |
| FECDD1 to FECEC4 | Opponent steer and move: yaw, pitch and roll toward the target point, then the position. | M12 |
| FF7616 | Opponent line switch. Not read yet. | M12 |
| FEA597 | Rank sort by road point. | M8 |
| FECE3D | Contact routine (writes the yaw). | M9 |
| FED8BE, FED178, FED190, FEB2DF, FFA390, FEB43D, FFA46E, FEC7A7 | Handling: slide, brake, wheelspin, grip. The builder hooks these for the wet road. | Builder (rain), M7 |
| 5011A8 | Grip base. | M7 |

Read from the ROM on 2026-11-30, as the start of M7:

- The car table at FCD395 has 16 records of 32 bytes. Each has five model pointers into the program ROM (2E0BC0 and up), the line number, the start point, and the performance number (the player: 2.847, the opponents: 1.736 to 2.786). The opponents share their models in pairs.
- A model record is a list of 16-byte entries, one for each level of detail: a polygon ROM address (a word index), a colour table address, and a count. The first entries of the player's model are 13B908 (count 182 hex), 13C827 (16D hex) and 13D674 (5).
- So a car model is a polygon ROM object with colours, the same kind of object as course scenery. The builder already writes such objects.
- The third pointer (2E9630) is the same for all 16 cars. Its purpose is not known yet.
- The second table at FCD195 has the models for each car colour. The program copies five pointers from it into the player's record on each frame (`src/games/vr/gameplay.cpp`, the car colour). A new car model can use the same method.

Read from the ROM and from a draw log on 2026-11-30 (`VR_LOG_CAR_OBJECTS=1`, Bay Bridge, each of the four cameras):

- The program ROM has a table of object records from 2E0000: 16 bytes each (polygon ROM word address, colour table address, record count, 0). A model pointer of a car is the address of one record in this table, and the game reads the records that follow it.
- The player's records from 2E0BC0: 13B908 (336 quads, the near body), 13C827 (317 quads), 13D674 (3 large quads), 13D6B1 (75 quads), 13DAFE (3 large quads), 13DB3B (42 quads). The arcade car is 1.5 units wide, 0.9 high and 4.2 long.
- Each chase camera (0, 2, 3) draws 13B908 and 13D674 for the player. The other cars draw 13D6B1, 13DB3B and 13DAFE, and the same three objects of the next records (one set for each car colour).
- The wheels are objects of their own: 128794, 128975, 128B56 and 128D37 for the player (records at 2E05D0, 47 records each), 129583, 129AD5, 12A027 and 12A579 for the other cars, and 12A822 for both. The game code places them. The table or the code with the wheel places is not found yet.
- The cockpit camera (1) also draws 3A9012 (the nose, the first record of the shared pointer 2E9630), 394FDD, and 131B40, 132440, 1324C3, 132C45, 132F4B, 1376F6, 137C29.
- With the player's car, each camera also draws 16 objects from 28EB9D to 29D61B (FA2 words apart) and 101DEB, 103194, 106EC4, 1116C5, 111C2B. Their purpose is not known.
- The host sets the car colour through five pointers of the car record: +18, +AC, +A2, +A8 and +B0 (`gameplay.cpp`, the frame end hook). A car choice can use the same five pointers.
- Damage models (read on 2026-11-30, this corrects an earlier note). The list FD377A has 16 pointers: the F-1 body for each value of four damage bits (+1AB of the car record). Bits 0 and 1 are two states of a bent rear wing. Bits 2 and 3 are two states of a bent front wing. The list FD4A39 has three bodies with a lost wing.
- The code at FEC0A4 sets the damage bits and the near model (+18) after a hard contact above the speed 118 hex. It does this only when the cell 501934 is 1 and 40DC8C is 0. The routines at FF6378 and FF647A clear the bits and restore the body (probably the pit stop). Correction of 2026-12-01: 501934 is the data index of the course (Bay Bridge 0, Acropolis 1, Big Forest 2), not the race type. The race type is 501105 (see "Tyre wear" below). So the code damages the car only on the Acropolis data index in a race that is not linked. This is read from the code, not tested.
- A test in the normal mode (`VR_TEST_SWERVE=400 VR_LOG_DAMAGE=1 vr_course_choice_test`, Bay Bridge, full lock at speed into the wall): the damage bits and the five model pointers did not change.

#### Tyre wear (read and measured on 2026-12-01, report 12.1)

| Address | What | How it is known |
| --- | --- | --- |
| 501105 | The race type: 0 Normal, 1 Grand Prix. FE1B06 copies it from 40DCA3 (the Race type of the settings memory) on a cabinet that is alone or the master. A linked slave takes the master's value from the link byte B00009 (FE1BDD). | Read. Measured: with the setting at 1, the cell is 1 in a race of one cabinet, and on both cabinets of a linked race. |
| 501934 | The data index of the course: Bay Bridge 0, Acropolis 1, Big Forest 2. A pack's course has the index of its host course. | Measured in each test race |
| FE8BA5 | The race start sets the wear count +1C0 to 0 and the wear factor +1C2 to 1.0 (a float). | Read |
| FE8BD8 | The race start gives the pit stops +1BF: 0 on data index 0, 5 in a Grand Prix, else 2 (0 when 40D826 is 2 or more). A pack replaces this code with its `pitstops` routine: 0 for an entry with no pit quad, else the same values. | Read. Measured on the grid: Bay Bridge 0, Big Forest and Acropolis 5 in a Grand Prix and 2 in a Normal race |
| FE901E | The wear. The player's handler calls it on each frame (FE8EEE). With 501105 at 0 it does nothing. Else it adds 1 to +1C0 on a frame when the car slides (bit B of +0, set by FED8B0) or when +6C, +124, +56, +68 or +64 is not 0 (contact, spin and other states). Then +1C2 = 1 + count x rate, at most 1.4. The rate is 5.0E-5, or 3.0E-5 on data index 0. | Read. Measured: a count of 167 on Bay Bridge gave 1.00501 |
| FE907C | The instruction that reads the count x rate from the TGP. The program changes this value (see below). | Read |
| FEB42D | The grip code multiplies a load term by +1C2 before it subtracts the term from the grip base. More wear gives less grip in a turn. | Read. Not measured |
| FF222F, FF2569 | A pit stop takes one stop from +1BF (FF222F). The release (FF2569) sets +1C0 to -1000 and +1C2 to 1.0. New tyres are better than at the start (0.95) for 1000 frames of wear. | Read. Measured: Big Forest starts from its pit, with the count at -1000 and the factor from 0.95005 |

- A search of the disassembled code from FC0000 to FFFFFF found no other reader of +1C0 or +1C2. So the wear changes the grip only, with no tyre picture and no tyre sound. A read through a pointer that the search cannot see is possible. FE90A5 puts +1C2 x 1000 in R10, and no use of that value was found.
- Measured in a Grand Prix race of one cabinet, 9,000 race frames at full throttle with the wheel at the centre (the car hits the walls), on the arcade set: Bay Bridge 1.0 to 1.12156, Acropolis 1.0 to 1.13555, Big Forest 0.95005 to 1.03235. In a Normal race the factor stays 1.0 on the three courses. The tests on a pack and on two linked cabinets are in `docs/ROADMAP.md`, report 12.1.
- The program (report 12.1, `gameplay.cpp`): on the grid it reads the pit stops of the player's car. In a Grand Prix the count is 0 only for a course with no pit entry. Then the hook on FE907C returns 0, so +1C2 stays 1.0 for that race. `VR_TYRE_WEAR_ARCADE=1` turns the hook off for a study.
- Not proved: that 40DCA3 is byte 23 of the settings memory. The test sets the setting with `set_machine_setting` and reads 501105, so the chain from the setting to 501105 is measured, but not each step.
- Grip (read on 2026-11-30). The code from FEB425 makes a grip value for a car. It takes the base in the cell 5011A8, adds and subtracts load terms, and keeps the result between 64 and 255. It stores the result at +164 of the car record. The game sets the base to 392 (FE1106) or to 360 (FE1153). A fall of the grip is at most 12 for each step.
- The steering code at FEB29C makes the turn that the wheel asks (wheel times speed / 1152). The car turns by the share grip / 255 of it, and the rest goes to +168.
- The upstream weather module lowers the grip base by 16 on a wet road (`weather/handling.py`). Its notes also give the brake force limit (FED178, -1820) and the wheelspin limit (FED190, 1040).
- Race clock (read on 2026-11-30). The cell 50116C holds the time left, and the screen shows it divided by 32. The code at FE4013 sets it from the first word of the table that 501968 points at. The code at FEA41C adds the word of a checkpoint from the same table. In a single race the code at FE47C1 takes one from it on each step, and the race ends when it is below 0. The code at FE4777 does the same for linked cabinets.
- The pace of another driver (a test on 2026-11-30, `VR_TEST_RIVALS=F vr_course_choice_test`). The performance number at +3C of its car record sets its speed in proportion. The game writes the number at the start of the race, and +48 follows it. A change of +3C on each frame changes the speed in about 200 frames.
- Race end (read on 2026-11-30). The phase byte (501138) is 14 in a race. At the finish it goes to 19, then 1A (386 frames), 15, 16, 1B, 1C (450 frames), 1D, 1E (the initials, 1,538 frames), then 02 and 03 (the demo). When the time ends before the finish it goes from 14 to 15, then 16, 1B, 1C, 1D, 02 and 03.
- The place of a car in the race is the byte at +123 of its record: 0 is the first place. The player starts at 15. In a test on Bay Bridge the autopilot was at place 9 after 5 laps.
- Engine sound (read on 2026-11-30). The code at FFA389 takes the engine speed of the car of the player (+15A), keeps it between 2,000 and 18,000, and makes a level: (speed - 2,000) times 127 / 16,000, at least 1. It writes C000 plus the level to the cell 503004, which goes to the sound board. The code at FFA3F8 sends C300 or C301 when the accelerator (+109) passes the value C0.
- Brakes (read on 2026-11-30). The code at FED13D takes the brake pedal (+105) and reads a share from the table FD11FB. It multiplies the share by 1820 (the number is in the instruction at FED153), and subtracts the result from the net force. The code at FED178 keeps the net force at -1820 or above. At that limit it calls FED303, which starts the wheel lock.
- Most of the pedal travel is above the limit at speed: a pedal value of 160 stops the arcade car as quickly as 255.
- FE8A91 fills a car record from the car table. The performance number (table +1C) goes to +3C and +48 of the record.
- A test on 2026-11-30 changed this number for the player (`vr_course_choice_test --performance X`, Surfers Oval, 900 frames at full throttle). The top speed word was 0128 for 2.0, for 2.847 and for 3.5. So the number does not set the player's speed. It is for the other cars.
- The wheel code of the player's car is at FF10F1. It takes the table of wheel places (FD3856). For each wheel it writes a translation, the steer and spin rotations, and the object record. The front records are 2E05D0 and 2E05F0. The rear records are 2E05C0 and 2E05E0, with a scale of 1.2 in x.
- The words that the wheel code writes to the TGP for one wheel: 2800000 first and 3000000 last (probably the save and the restore of the matrix). Between them: 9000000 with three floats (the translation), A800000 and A000000 with an angle each (the steer and the spin), 9800000 with three floats (a scale).
- The routine at FF84A2 draws the object record in R0. The wheel code calls it at eight places: four for a whole car, and four for a car that lost wheels.
- The arcade wheel objects: a front wheel has a radius of 0.27 and a width of 0.30. A rear wheel has 0.324 and 0.358. Each wheel starts at its place and extends to the outer side.
- The drive train of the player's car (read on 2026-11-30). The physics code from FED038 reads six tables by the gear (+156 of the car record, 0 to 6) or by the engine speed (+15A, 0 to 18,000) divided by 128:

| Table | Address | Content |
| --- | --- | --- |
| Engine force | FD15FB, and FD183B for the other transmission setting | 144 floats. 93.75 up to about 10,000, a peak of 152 near 14,300, then down to 0 at 17,400. |
| Gear | FD37BA | 7 floats: 22.62, 15.08, 11.31, 9.05, 7.54, 6.46, 5.65. The engine speed for a unit of road speed, and the factor of the force. |
| Shift down | FD37D6 | 7 integers: -5000, 7500, 9375, 10500, 11250, 11785, 12187 |
| Shift up | FD37F2 | 7 integers: 15000 six times, then 50000 |
| Shift factor | FD380E | 6 floats: 0.667, 0.75, 0.8, 0.833, 0.857, 0.875 (the gear of the next gear divided by the gear of this one) |

- The eleven instructions that read these tables: FED073, FED092 (engine force), FED07C, FED09B, FED252 (gear), FEDAE9 (shift up), FEDAF7 (shift down), FEDB29, FEDB95, FEDC3C, FEDC84 (shift factor). FCF1FB (by the speed) and FED3AA (by the byte +131) are two more tables of the same code. Their purpose is not known.
- The table of wheel places FD3856 has a second reader at FED6B9, in the physics code. So the wheel places also have a part in the handling. A car of the directory changes only the drawn wheel places for now.

Not known: torque in real units, mass, the grip and brake values. No document has them. M7 needs this reverse engineering, and it is a good first routine set for option B.

### Drawing

| Address | What | Used by |
| --- | --- | --- |
| FF7C1E, FF7DC5 | Scenery culling on a 16 by 16 cell grid. | Draw distance |
| FF8500, FF85D8 | Matrix writer. The host reads who called it. | Interpolation, look back, draw distance |
| FF848A, FF84A2, FF5E33 | Polygon budget test. 5011A0 is the cost, 5011B0 the budget. | LOD off, builder (budget 10,500 at FE11C0 and FE11D6) |
| FEFBF5, FF0D3B | LOD choice. | LOD off |
| 501B00 | Camera matrix. 5017F0 is the camera pointer. | Widescreen, tests |
| 5017F4 | Display list write pointer. The storm appends its drops here. | Builder (rain) |

### Coprocessor and sound

| What | Where | Note |
| --- | --- | --- |
| TGP collision | Function 1B01 on the FIFO at D80010 | Runs the real TGP program. Not a target for option B. |
| TGP course slot | Command 0680 | Slots 3 to 15 are the new courses. |
| Sound commands | FFA246 queues a command to the sound board | The storm uses B074 to B078. |

## Annotations in the code

Write `// OPTION-B:` in a comment where host code depends on an address of the arcade program. Give the routine's address and what a C++ version would let you remove. Search for the tag to list each point where the two options meet:

```sh
grep -rn "OPTION-B:" src extended/vrtools
```
