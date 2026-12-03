# Study: RELODY level 2, the opponent driver in C++ (M12)

Started 2026-12-02. This study finds the routine of the arcade program that drives the other cars. It gives the plan to replace that routine with C++, step by step, so that the project can change how the other drivers race. It is the first routine of option B (`docs/OPTION-B.md`).

The addresses come from the arcade program (the boot pair, FC0000 to FFFFFF) and from `assets/games/vr/vr_map.txt`. This file describes the code in words. It has no bytes of the program.

## The result in short

- The opponent driver is the routine FEC69D. It ends with its return at FECEC4. It has about 490 instructions.
- The game calls it one time in each frame for each car that the program drives.
- The whole routine is in C++ now (`src/games/vr/opponent.cpp`, step 5): part 1 (FEC69D to FEC7A6), the link (FEC7A7 to FEC7AF, or the stub of the rain module and its code in RAM), part 2 (FEC7B0 to FECDD0) and part 3 (FECDD1 to the return at FECEC4). It gives the same reads, writes, registers and flags as the arcade code. The recompiled code does no part of the routine. The setting `relody_level = 2` (settings.ini) and the test switch `VR_TEST_RELODY2=1` turn the C++ code on. It is off by default.
- The recompiler runtime has a new hook for this: `rec::set_override` (`src/rt/rec_rt.h`). Steps 3 and 4 used splits in the map to start a part in the middle of the routine. Step 5 removed them: the map has no split now.
- `src/games/vr/car_record.h` has names for the fields of the car record and for the cells of the game that the routine reads.
- The interpreter runs the arcade code of each C++ part as one step, with no interrupt in it (`v60_device::set_atomic_parts`). So the strict lockstep test compares the C++ code with the arcade code, frame by frame.

## How the game drives a car

The cars are a linked list of records from 400D00 (0x280 bytes each). The loop at FE1C09 takes each record with bit 31 of +0 set and calls the handler at +A of the record (`jsr [A[R25]]`). Then it goes to the next record (+6 is the offset to the next record). R25 is the car record in each handler. R24 is the input port of the TGP (the coprocessor) and R23 its output port in the I/O space. The handlers use these two registers as they come.

The handlers that call FEC69D:

| Call site | Handler | What the handler is |
| --- | --- | --- |
| FEA99D | FEA945 | The race handler of another driver. It sets the speed +14 from +44 (x 115.2, a TGP product), then calls FECEC5 and FED42A, then FEC69D. |
| FEA884 | FEA810 | The handler of another driver in a phase before the race (the grid and the start). |
| FE923D | FE91B4 | A handler of the car of the player: the program drives it while the steering fades in. |
| FE955D | FE94F2 | A handler that the race handler of the player (FE8E18) calls at FE8F29. It counts +18F down and drives the car with FEC69D. |

So a change of FEC69D changes the car of the player in two cases (FE91B4, FE94F2), not only the other drivers. A behaviour change must test that R25 is not the record of the player (the cell 501320 points at it).

## What FEC69D reads and writes

### Inputs

| Where | What |
| --- | --- |
| R25 | The car record |
| R23, R24 | The TGP ports |
| +DD | The address of the line table of the car (16 bytes for each point: x at +0, z at +4, pitch at +8, roll at +C, the road point at +E, the heading word at +A) |
| +E1 | The place of the car in its line, as a byte offset into the table |
| +E3 | The count of points in the line |
| +A6 | The road point of the car |
| +0 bit 8 | A state bit. When it is set, the pace is 0. |
| +3C | The performance number of the car (RELODY level 1 changes it) |
| +1B1 | The place of the point two ahead (part 1 writes it) |
| +19C, +198 | The two neighbour cars that the pass logic looks at. When the neighbour is the player, the code uses the record at 40C900. |
| +140 | State bits. Bit 0 turns the pass logic on. Bits 0 and 5 make the steer faster. |
| +14, +1E, +26, +36, +44, +ED, +F1, +F5, +30 | Speed, position x and z, yaw, the speed in the unit of the physics, and three values of the side position (ED, F1, F5) and the lane (+30) |
| 501950 | The table of road points (8 bytes each, the road point number at +4) |
| 501320 | The car record of the player |
| 40D826, 40D827, B00002 | Linked play: the link mode, the number of the cabinet, and the byte of the link board |
| 40D826 > 1, +1AF of the neighbour | The pass logic against a linked player |

### Outputs

| Where | What |
| --- | --- |
| +E1 | The next line point when the car is at or past its line point. After the last point it goes back to the first. |
| +1B1 | The place of the point two ahead |
| +48 | The working performance of this frame (the pace). The speed of the car follows it (M9 measured this for +3C). The race handler calls FED42A before FEC69D, so the reader is probably FED42A in the next frame. This study did not read FED42A. |
| +36, +2C | The yaw. The pass logic nudges it (at most 1800 hex, a quarter of the difference to the neighbour). Then the steer turns it toward the target point by 1/N of the angle in each frame. |
| +2A, +2E | Pitch and roll, toward the values of the line point by 1/N |
| +C1, +C9 | The movement of this frame in x and z (TGP functions E8 and F0) |
| +1E, +26 | The position: the routine adds +C1 and +C9 |
| R0 to R22, R27 | Scratch registers. The callers that this study read set their registers again after the call. Part 1 keeps them the same as the arcade code all the same. |

### The three parts

1. **Line and pace (FEC69D to FEC7A6).** The car goes to its next line point when its road point reaches the road point of the line point. The target is the point two ahead. The pace is the performance number of the car on a straight. In a turn it is a corner pace from the TGP: 2.847 less the size of the turn x 6.7E-5. The turn is the change of the heading word between the target point and the point after it. The pace is never above the performance number. One special case: in the frame after the line goes back to its first point, the pace is 2.847 (the performance number of the arcade car), with no cap.
2. **Brake and pass (FEC7A7 to FECDD0).** Two passes of the same logic, the first against +19C, the second against +198. Each pass gets the distance to the neighbour from the TGP (function 2180). Near the neighbour, it chooses a lane to the left or to the right of the line (TGP function C00, 12 values for a road point), and it moves the target point to the side. In the second pass, near a neighbour that is not faster, the code changes +48 by the difference of the two paces (TGP functions 80 and 0). When the neighbour is very close (6 or less), it nudges the yaw away.
3. **Steer and move (FECDD1 to FECEC4).** The TGP gives the distance and the angle to the target point. The routine turns the yaw, the pitch and the roll toward the target, and moves the car along its new yaw by its speed.

So the behaviour that M12 asks for is in part 2 (block, defend, attack, let pass) and part 1 (pace, mistakes in a turn). Part 3 is the plain physics of an opponent.

## How C++ takes the place of a routine

Before this study, the host changed the game in two ways. It wrote RAM between frames (RELODY level 1 writes +3C, +DD, +E1 and +E3 from `relody.cpp`), and it changed values on reads (`copro_result`, `read32_value` in `gameplay.cpp`, for example the tyre wear at FE907C). Neither way can replace the logic of a routine.

The native recompiler sends each call of the game code through `rec::call` (`src/rt/rec_rt.cpp`). A `bsr` runs its own handler first (it pushes the return address and sets PC), then the native code calls `rec::call(PC)`. This study adds three calls to the runtime:

- `rec::set_override(addr, fn)`: when the game calls `addr`, `fn` runs. When `fn` returns false, the recompiled code runs as before.
- `rec::resume(entry, at)`: runs the recompiled function `entry` from its instruction `at` until its return. The native code of a function starts with a dispatch on PC, so it can start at each instruction of its body.
- `rec::tick(n)`: counts `n` instructions (8 cycles each), and then lets the slice end and an interrupt start, as after an instruction.

The game code is in each binary, but the runtime is not (for example `vr_profile_test`). So the game code reaches the three calls through pointers in `src/rt/rec_override.h`, and `rec_rt.cpp` sets them. The interpreter does not run the C++ code (see step 2 below).

The hook works only where the game code calls an address. Part 3 starts in the middle of FEC69D, so step 3 adds a split to the map. The line `split A` in a map file makes a function at A, and the body of no other function goes on into A. The recompiled code of FEC69D then calls A where it came to A before (`rec::call`, the same path as a jump out of a function). This adds no instruction and no cycle. With the setting off, the recompiled function at FECDD1 does part 3. `rec::write_map` keeps the split lines.

## Part 1 in C++ (step 1, done)

`drive_part1` in `src/games/vr/opponent.cpp` does part 1. Then it calls `rec::tick` with the count of the arcade instructions on the path that it took, and `rec::resume(FEC69D, FEC7A7)`. The recompiled code does parts 2 and 3 and the return.

What makes it the same as the arcade code:

- It does each read and write of the arcade code in the same order, through the same bus calls (`v60_device::data_read16` and the others). A 16-bit write at an odd address goes through the same path.
- It sets PC to the address of each arcade instruction before the bus access. The hooks of the host (`copro_write`, `copro_result`, `read32_value`, `work_ram_written`) read PC.
- It writes the same TGP words and reads the same results. The machine runs the program of the TGP itself (`model1_tgp_lle.cpp`) when the set has it. That TGP runs on each write until it waits for more input, so a result is there when the code reads it. If a read stalls all the same, the C++ code does what the native code does: it counts the try as an instruction and reads again.
- It keeps the same registers, with the 16-bit writes that keep the high half of a register, and the same flags (the arithmetic of the V60 core of MAME).
- It counts the same instructions, so the cycle count of the frame does not change.
- It runs only when the program has the arcade bytes of part 1 (an FNV-1a hash of FEC69D to FEC7A6). A pack with the rain module changes FEC7A7 (a jump to its stub), but not part 1.

The one difference: an interrupt that comes during part 1 starts at FEC7A7, not between two instructions of part 1. The tests below show that this does not change the cars.

## Step 2: the interpreter runs each C++ part as one step (done)

The lockstep test runs the interpreter beside the native code and compares the RAM on each frame. With the C++ code, an interrupt in a part starts after the part, but in the interpreter it can start between two instructions of the part. The interrupt pushes its return address on the stack, in the work RAM. So the two machines can differ, although the C++ code is correct.

`v60_device::set_atomic_parts` gives the interpreter a list of parts. When the run loop comes to the first instruction of a part, it runs the arcade instructions of the part one after the other, 8 cycles each, with no interrupt and no end of the slice between them. A part ends when PC is its end address (part 1: FEC7A7), or after the instruction at its last address (part 3: the return at FECEC4). Then the loop takes an interrupt and ends the slice as after one instruction. This is what `rec::tick` does after a C++ part. So the two machines take each interrupt at the same place, and the lockstep test compares the C++ code with the arcade code, with the same cycle count.

`set_opponent_reference` (`opponent.cpp`) gives the interpreter the parts that the C++ code does, each only when its bytes are the arcade bytes. The lockstep test uses it with `VR_TEST_RELODY2`.

One limit: when a read of the TGP stalls in a part, the C++ code lets the slice end and an interrupt start at the read (`tgp_result`). The interpreter then runs the rest of the part as normal code. The two can then differ. The TGP of the machine runs its program on each write until it waits for input, so a read does not stall in these tests.

## Part 3 in C++ (step 3, done)

`drive_part3` in `src/games/vr/opponent.cpp` does part 3: FECDD1 to the return at FECEC4, 58 to 60 instructions with 7 TGP results. It uses the method of part 1: the same bus calls in the same order, PC set before each bus access, the flags with the arithmetic of the V60 core of MAME (`cvt.sw` with the rounding mode in TKCW, `div.h`, `neg.w`), `tgp_result` for each TGP read, and a hash of the arcade bytes (FECDD1 to FECEC4, the return included). It does the return itself (`rsr`), then calls `rec::tick` with the count of the instructions on its path.

The choice: the recompiled code does part 2, and part 3 is a separate override. The split in the map makes the recompiled code call FECDD1 at the end of part 2, and `rec::call` runs `drive_part3` there. `drive_part1` did not change: it resumes the recompiled code at FEC7A7, as before. This was cleaner than a call of part 3 from `drive_part1`, because `rec::resume` runs a function until its return and has no stop address. It also works in a pack with the rain module: the stub returns to FEC7B0, and the function at FEC7B0 also calls FECDD1.

What part 3 does: the TGP gives the distance to the target point (function 2180), then the count of frames for the turn from that distance and the speed +44 (function 0180, a whole number, 1 or more). Bit 0 or bit 5 of +140 makes the count 2. The TGP gives the heading to the target point (function 0780). The yaw +36 turns toward it by the difference divided by the count, and +2C gets the new yaw. The pitch +2A and the roll +2E go toward the values of the line point in the same way. Then the TGP gives the movement of this frame along the new yaw (functions 0E80 and 0F00, to +C1 and +C9) and adds it to the position +1E and +26.

## Part 2 in C++ (step 4, done)

`drive_part2` in `src/games/vr/opponent.cpp` does part 2: FEC7B0 to FECDD0, 373 instructions with 68 TGP results. It uses the method of part 1 and part 3. It has a hash of the arcade bytes from FEC7B0 to FECDD0.

Where it starts: the split `split fec7b0` makes FEC7B0 a function of its own, and `rec::call` runs `drive_part2` there. So the recompiled code does FEC7A7 to FEC7AF: the write of the pace to +48 and the read of the car in front (+19C) to R19. In a pack with the rain module, these bytes are the jump to the stub, and the code of the stub comes back to FEC7B0. So the same C++ code runs in each pack, and it does not need the code of the stub. `drive_part1` did not change: it resumes the recompiled code at FEC7A7.

Where it ends: each path of part 2 goes to FECDD1. `drive_part2` stores the flags, calls `rec::tick` with its count, and then calls `drive_part3` itself. When part 3 has other bytes, it resumes the recompiled function at FECDD1. The interpreter part of the lockstep test goes from FEC7B0 to PC FECDD1, so an interrupt can start at FECDD1 in both machines.

The two passes are not the same code. Each pass has the same start (the distance to the neighbour and the side difference, FEC7CA and FECAD9), the same new target point (the 12 lane values, FEC95C and FECCA3) and the same end (the yaw nudge, FECA4D and FECD99). The decisions between them differ: the first pass has the limits of linked play, and the second pass has the brake (the pace +48 changes by the difference of the paces). So the C++ code has one function `pass` with the pass as a parameter. It calls three shared functions with the address offset of the pass (`pass_start`, `new_target`, `nudge_yaw`), so each instruction keeps its own PC and count. The instructions of the shared blocks are the same in the two passes, but the bytes are not: the PC-relative addresses differ.

What part 2 does, in the words of the arcade code:

1. The neighbour: the first pass takes the car in front (+19C), the second pass the car behind (+198). When the car behind the car behind is the player and at most 4 road points ahead, the second pass takes the player. When the neighbour is the player, the pass uses the record at 40C900. A pass does nothing when bit 1 of +140 is 0. The second pass does not run when the byte +4 of the neighbour of the first pass is the byte +4 of the player.
2. The start of a pass: the distance to the neighbour (TGP function 2180) as a whole number, R14. When the byte +4 of the neighbour is the byte +4 of the player, and both cars are near the middle of the road (+ED and +F1 below 5), a lane from the road points ahead, and the side difference (+F5) with 3 times the lane difference (+30). Else only the side difference.
3. The first pass: near the neighbour (R14 at most 7, or 20 against a linked player on the track), a new target point in the lane on the free side (TGP function 0C00), moved by the side difference. The pass takes it when R14 is 5 or less or the neighbour is faster, and when the side difference R17 is at most 2 (5 against a linked player).
4. The second pass: when the car behind is near (R14 5 to 23 hex), is not faster, and is at most 3 to the side (R17), and the speed is above 64 hex, the pace +48 changes by the difference of the two paces, smaller with distance. Then a new target point with other limits.
5. The end of each pass: when the neighbour is very close (R14 6 or less), the yaw turns away by a quarter of the yaw difference (at most 1800 hex).

## The whole routine in C++ (step 5, done)

`drive` in `src/games/vr/opponent.cpp` takes the place of the routine FEC69D. It calls part 1, the link, the two passes of part 2 and part 3, and it does the return (`rsr`). Then it calls `rec::tick` one time with the count of all the instructions on its path. So the routine runs as one step: an interrupt starts after the return, in the caller. The interpreter of the lockstep test runs the arcade code of the routine as one step too (one part, from FEC69D to the return at FECEC4). The C++ code does not use `rec::resume`.

The link is FEC7A7 to FEC7AF. In the arcade program it is two instructions: +48 := R0 (the pace) and R19 := +19C (the car in front). In a pack with the rain module (`extended/vrtools/arcade/weather/handling.py`, the site "opp"), FEC7A7 is a jump to a stub in the boot ROM. The stub goes to the code of the storm in work RAM when the weather byte (502296) is 1 and the switch of the storm (520000) is not 0. That code multiplies the pace by the factor of the module (0.97 in the tune of the builder) in the race (501138 = 14 hex), for each car that is not the player's. Then it does the two instructions and jumps to FEC7B0. Else the stub does the two instructions and jumps to FEC7B0.

The two choices for the link:

- (a) The two instructions in C++ for the arcade bytes, and a call of the stub through the runtime for a rain pack. The stub and its code in RAM do not return: they jump to FEC7B0. The runtime runs recompiled code only to a return (`rec::call`, `rec::resume`). So the rest of the routine must run inside the call of the stub: a split at FEC7B0, and part 2 as an override there. That is the structure of step 4, with `resume`.
- (b) The work of the stub in C++: the tests of the stub, the multiplication, and the two instructions, at the addresses of the stub and of the code in RAM. The factor comes from the code in RAM (the operand of `mulf.s`). Hashes check the site, the stub and the code in RAM, with the addresses that the layout of a pack sets and the factor as 0.

Step 5 uses (b). It is the only choice with no `resume` and no split, and it is short: 6 to 14 instructions with one multiplication (2 for the arcade bytes). Its cost is a dependence on the bytes of the module. The set of the setting checks the site and the stub (`routine_link`). Each call checks the code in RAM before it changes a register or the memory, when the stub goes to it (`check_wet`). These checks read the work RAM directly, so no hook of the host sees them. On a mismatch the call goes to the arcade code, and the test switch fails the race. The flags of the link are dead: the first instruction of part 2 is a compare.

`car_record.h` (new) has the names of the fields of the car record that `opponent.cpp` reads and writes (`car_field::`), of the line table (`line::`), of the table of road points (`road_point::`), and of the cells of the game (for example `PLAYER_RECORD`). The other files keep their numbers for now. The byte +4 of a car is its id (0 for the player, `docs/STUDY-MORE-CARS.md`). So the test "the byte +4 of the neighbour is the byte +4 of the player" in part 2 is "the neighbour is the player".

## The plan in steps

| Step | Work | Test | State |
| --- | --- | --- | --- |
| 1 | The hook in the runtime, and part 1 in C++ behind `relody_level = 2` | The drive test with `VR_TEST_RELODY2=1` gives the same car hashes as the reference on the 32 races of the pack r20-a, with each call in C++. With the setting off, the pack test, the drive test and the strict lockstep test pass. | Done 2026-12-02 |
| 2 | The hook in the interpreter (`src/core/v60_device.cpp`), so the lockstep test can compare the C++ code with the interpreter | The strict lockstep test passes with the setting on | Done 2026-12-02. The interpreter runs each C++ part as one step. With part 1 in C++: 32 of 32 races the same as the interpreter, 267,091 calls in C++. |
| 3 | Part 3 (steer and move) in C++ | The same as step 1 | Done 2026-12-02. The split at FECDD1 and `drive_part3`. On the pack mc-d: the 32 car hashes are the same as with the setting off, with 544,831 calls of each part in C++ and 0 to the arcade code. The strict lockstep test passes with the setting on and off. |
| 4 | Part 2 (brake and pass) in C++, the two passes as one function with the neighbour as a parameter | The same as step 1 | Done 2026-12-02. The split at FEC7B0 and `drive_part2`, which calls part 3. On the pack mc-d: the 32 car hashes are the same as with the setting off, with 544,831 calls of each part in C++ and 0 to the arcade code. The strict lockstep test passes with the setting on and off. |
| 5 | The whole routine in C++, with no `resume`. Names for the fields of the car record in one header | The same as step 1, and the strict lockstep test of step 2 | Done 2026-12-02. `drive` does the whole routine, the stub of the rain module included, and `car_record.h` has the names. No split in the map. On the pack mc-d: the 32 car hashes are the same as with the setting off, with 544,831 calls in C++ and 0 to the arcade code, and the factor of rain in C++ in each race in rain. The strict lockstep test passes with the setting on and off. |
| 6 | Behaviour changes (late braking is the first, done 2026-12-02), each behind its own setting and each driven by the opinion of RELODY level 1: defend (a hostile driver in front takes the lane in front of the player in part 2), attack (a hostile driver behind does not lift in the pass logic), mistakes (a cold driver brakes late in a turn in part 1, and sometimes goes wide), give room (a friendly driver takes the far lane) | For each change: a race with the change on and off gives other car hashes. A measure of the change (for example the frames that a driver is in front of the player, as in M9 step 4). With the change off the hashes are the same as the reference. | Done 2026-12-02 (see "Step 6" below). Each change has its own setting, all off by default. With each change on, a race of the test driver gives other car hashes and a measure. With all off: the 32 hashes of the reference, and the strict lockstep test passes. |
| 7 | A person races with the changes | The project owner feels the difference | |

The order is part 3 before part 2 because part 3 is short (about 40 instructions) and has no branches to the neighbours. Part 2 is the largest part (about 300 instructions) and has the logic that M12 wants to change.

## Risks

| Risk | What can happen | What the plan does |
| --- | --- | --- |
| Interrupt place | An interrupt handler that reads a car record or the TGP during the routine sees another state | The car hashes of 32 races measure it. Since step 2 the interpreter takes each interrupt at the same place, and the lockstep test compares the RAM on each frame. Since step 5 an interrupt starts only after the return of the routine. |
| The rain module | A pack changes FEC7A7 to a jump to a stub, and the stub jumps back to FEC7B0. A C++ part 2 must do the work (the working performance times the rain factor). | Step 5 does the stub and its code in RAM in C++, with hashes of the site, the stub and the code in RAM (choice (b) below). Another version of the module makes the C++ code decline, and the test switch then fails the race. |
| Other patches of a pack | A future pack can change bytes in the routine | Each part has a hash of its bytes. On a mismatch the C++ code declines, and the test switch fails the race. |
| The car of the player | FE91B4 and FE94F2 drive the car of the player with the same routine | A behaviour change tests R25 against 501320. |
| Linked play | The routine reads the link board (B00002) and the link mode (40D826) | Part 1 and part 2 keep these reads. Behaviour changes are for a single race only, as RELODY level 1. The tests of step 4 did not run the limits of part 2 against a linked player (FEC924 to FEC938). A linked race with `relody_level = 2` must test them. |
| The program of the TGP itself | An output of the TGP can wait, and the arcade code then reads the port again | The C++ code reads again in the same way, with the same cycle count. The first version declined with the program of the TGP itself, and the test found that each race uses it. |
| Cost | The whole routine is about 490 instructions with 60 TGP accesses | One part at a time, each with the equality test before the next part. |
| Legal | A readable copy of a routine of Sega is a derived work (`docs/OPTION-B.md`) | The C++ code describes the logic in the words of the project. Keep the branch private, as option B says. |

## Choices made in this study

- Part 1 first, not the whole routine. It is the smallest part that ends at a clean point (FEC7A7) in each pack, and it has the pace, which is the input of RELODY level 1.
- An override list in `rec::call`, not a change of the native run table. The table belongs to the compiled program and the build of a pack makes a new one. The list stays across a new build.
- Pointers in `rec_override.h`, so the binaries without the runtime still link.
- The host compares the bytes of part 1 on each frame with `relody_level = 2`, because the program changes when the player chooses another pack.
- The setting has no row in the menu yet. Step 1 changes nothing that a player can see.
- A count of the instructions on each path, so the cycles of a frame stay the same.

## The first behaviour change: late braking

In a turn, part 1 gives each driver the same corner pace (2.847 less the turn x 6.7E-5). The performance number is only a cap. So RELODY level 1, which changes the performance number, can make a driver slower in a turn, but never faster.

Since step 6, late braking is a part of the change "mistakes" (`relody_mistakes = on`). Before step 6, `relody_level = 2` turned it on. With the setting and RELODY on, in the race of the player, a cold or hostile driver near the player brakes late. Its pace in a turn is the corner pace plus a share of the difference to its performance number. The share is 0 at an opinion of -11, and 0.6 (`LATE_BRAKE`) from -40. "Near" is the range of the pace of level 1: to 40 in front of the player, to 60 behind it, and 12 to the side at most. The change is only for the other drivers, never for the car of the player. It changes only R0 at the end of part 1. The flags after part 1 are dead (see below), so no other state changes.

The flags at FEC7A7 are dead: the arcade code at FEC7A7 has two moves and then a compare. The stub of the rain module starts with a compare.

`late_brake_share` in `src/games/vr/opponent.cpp` has the rule. `VR_TEST_RELODY2=2` turns it on in the drive test, with the opinions of `VR_TEST_RELODY` (since step 6: `VR_TEST_BEHAVIOUR` names the changes, and "mistakes" is the default).

## Test results

All on 2026-12-02, on the pack `/home/pc/vr-sets/m6/r20-a`, with the binaries of the branch `vr-relody2`. The tests ran with a copy of `/home/pc/vr-sets/tools/m13-tests.sh` that uses the binaries of the branch (logs `relody2-*` in `/home/pc/vr-sets/logs/`).

| Test | Result |
| --- | --- |
| Build (vr-native and the three tests) | Passed |
| `vr_gameplay_test` (with the new test of the switch and of `late_brake_share`) | Passed |
| Setting off: pack test | Passed, 15 courses |
| Setting off: drive test, 32 races of 1,200 race frames | Passed. The 32 car hashes are the same as the reference `m13-drive-r20-a.log`. |
| Setting off: strict lockstep test | Passed, 32 races the same as the interpreter, with 0 interpreter calls |
| `VR_TEST_RELODY2=1`: drive test, 32 races | Passed. The 32 car hashes are the same as the reference. The C++ code did 544,831 calls, and 0 calls went to the arcade code. |
| `VR_TEST_RELODY2=2` against `=1`, each driver at -60, drive test, 32 races | 4 races have other car hashes (Pacific Coast in both directions, Highland, Sand Park), with 5 to 28 late brakes. The test driver of the drive test goes straight into the walls, so it is near the other cars only at the start. |
| The same with the test driver of the program (`--autopilot`), Amazon Falls, 3,600 race frames | 181 late brakes, other car hashes (7d42d39a against e5cbbc1d). The lap of the test driver is the same (2,768 frames). |

The first run of the C++ code declined each call: it declined with the program of the TGP itself, and each race uses that program. The hashes were the same, because the arcade code ran. The test switch now fails a race when a call goes to the arcade code.

### Steps 2 and 3

All on 2026-12-02, on the pack `/home/pc/vr-sets/m6/mc-d` (the room for 40 cars, 16 cars in each race), with the binaries of the branch `vr-relody2-part3`. Logs `relody2p3-*` in `/home/pc/vr-sets/logs/`. The test switch now also fails a race when a call of part 3 goes to the arcade code, or when the count of part 3 is not the count of part 1.

| Test | Result |
| --- | --- |
| Build (vr-native, `vr_course_choice_test`, `vr_gameplay_test`) | Passed, for each step |
| `vr_gameplay_test` (step 3 adds checks of part 3 and of the parts of the interpreter) | Passed, for each step |
| Step 2 (part 1 in C++): strict lockstep test with `VR_TEST_RELODY2=1` | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. The C++ code did 267,091 calls, and 0 calls went to the arcade code. |
| Step 3, setting off: drive test, 32 races of 1,200 race frames | Passed. The 32 car hashes are the same as the drive log of the earlier code (`mc-drive-d.log`). So the split at FECDD1 does not change the cars. |
| Step 3, `VR_TEST_RELODY2=1`: drive test, 32 races | Passed. The 32 car hashes are the same as with the setting off. The C++ code did 544,831 calls of part 1 and 544,831 calls of part 3, and 0 calls went to the arcade code. This includes the 16 races in rain, where the stub of the rain module comes back to FEC7B0. |
| Step 3, setting off: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. |
| Step 3, `VR_TEST_RELODY2=1`: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. The C++ code did 267,091 calls of each part, and 0 calls went to the arcade code. |

### Step 4

All on 2026-12-02, on the pack mc-d, with the same binaries and rules as steps 2 and 3. Logs `relody2p4-*` in `/home/pc/vr-sets/logs/`. The test switch now also fails a race when a call of part 2 goes to the arcade code, or when the count of part 2 is not the count of part 1.

| Test | Result |
| --- | --- |
| Build (vr-native, `vr_course_choice_test`, `vr_gameplay_test`) | Passed |
| `vr_gameplay_test` (with a check of the hash of part 2) | Passed |
| Setting off: drive test, 32 races of 1,200 race frames | Passed. The 32 car hashes are the same as `mc-drive-d.log`. So the split at FEC7B0 does not change the cars. |
| `VR_TEST_RELODY2=1`: drive test, 32 races | Passed. The 32 car hashes are the same as with the setting off (and as `mc-drive-d.log`). The C++ code did 544,831 calls of each of the three parts, and 0 calls went to the arcade code. |
| Setting off: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. |
| `VR_TEST_RELODY2=1`: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. The C++ code did 267,091 calls of each part, and 0 calls went to the arcade code. |
| Coverage of part 2: a temporary build marked each arcade address that the C++ code of part 2 ran, in the drive test with `VR_TEST_RELODY2=1` (not in the branch) | 367 of the 373 instructions ran, the brake of the second pass included. The 32 car hashes were the same. The 6 instructions that did not run are FEC924 to FEC938: the limits against a linked player (40D826 more than 1). Each marked address is the start of an arcade instruction. |

### Step 5

All on 2026-12-02, on the pack mc-d, with the same rules as step 4. Logs `relody2p5-*` in `/home/pc/vr-sets/logs/`. The test switch now also fails a race in rain when the factor of the rain module did not apply in the C++ code.

| Test | Result |
| --- | --- |
| Build (vr-native, `vr_course_choice_test`, `vr_gameplay_test`) | Passed |
| `vr_gameplay_test` | Passed |
| Setting off: drive test, 32 races of 1,200 race frames | Passed. The 32 car hashes are the same as `mc-drive-d.log`. The map has no split again, as before step 3. |
| `VR_TEST_RELODY2=1`: drive test, 32 races | Passed. The 32 car hashes are the same as with the setting off (and as `mc-drive-d.log`). The C++ code did 544,831 calls of the whole routine, and 0 calls went to the arcade code. In the 16 races in rain, the C++ code multiplied the pace by the factor of the rain module 144,000 times (9,000 in each race). |
| Setting off: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. |
| `VR_TEST_RELODY2=1`: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. The C++ code did 267,091 calls, 0 calls went to the arcade code, and the factor of rain applied 7,200 times. The interpreter ran the arcade code of the routine, the stub and the code in RAM included, as one step. |

## Step 6: the behaviour changes (done)

The four changes are in `drive` (`src/games/vr/opponent.cpp`). Each one has its own switch in `opponent_behaviour` and its own key in settings.ini. The host reads the keys next to `relody_level` (`src/games/vr/host.cpp`). All are off by default, and no menu row has them yet. A change works only when all of these are true:

- `relody_level = 2` and `relody = on`, and the key of the change is `on`.
- The race of one cabinet: the host tests this, and the C++ code tests it again (501138 is 14 hex, 40DC8C is 0).
- The car is not the car of the player.
- The car is near the player: from 60 behind the player to 40 in front of it, and 12 to the side at most. These are the ranges of `relody_pace` and `late_brake_share`. "Ahead" and "to the side" are along and across the heading of the player.
- The opinion of RELODY level 1 about the player fits the change. Hostile and cold are -12 or less, and friendly is 12 or more. The share of a change is the size of the opinion / 40, at most 1. The driver numbers are the numbers of `relody_pacer`.

With all four off, the C++ code reads nothing more than the arcade code, and the routine stays equal to the arcade code.

| Change | Key | The rule | Where in the routine | Counter |
| --- | --- | --- | --- | --- |
| Mistakes | `relody_mistakes` | A driver at -12 or less brakes late in a turn (the rule of late braking, unchanged). In a turn, it also goes wide in some windows of 60 race frames: in a window, the yaw turns to the target point in 2 times as many frames. `wide_window` chooses 1 window in 4 for each car, from the race frame and the car record, with no random source. So a test gives the same result each time. | Part 1 (the pace), part 3 (the count of frames of the turn, R21) | `late_brakes`, `wide` |
| Defend | `relody_defend` | A driver at -12 or less, 0 to 40 in front of the player, moves its target point across to the lane of the player: by the side of the target point from the player x the share, at most 6 (`DEFEND_SHIFT`). | After part 2 (the target point R10, R11) | `defends` |
| Attack | `relody_attack` | A driver at -12 or less, 0 to 60 behind the player, does not lift in the pass logic: when the second pass of part 2 makes the pace +48 lower, the pace stays. | Part 2, the second pass (FECC69) | `no_lift` |
| Give room | `relody_give_room` | A driver at 12 or more, 0 to 25 in front of the player (the range of `relody_pace` for a friendly driver), moves its target point away from the lane of the player, to its own side: 4 (`ROOM_SHIFT`) x the share. | After part 2 (the target point) | `room` |

The test switch `VR_TEST_RELODY2=2` turns on the changes that `VR_TEST_BEHAVIOUR` names (for example `defend,attack`). The opinions come from `VR_TEST_RELODY`. The test prints the counters, and three counts of race frames: a driver near in front of the player (2 to 30 ahead, 9 to the side), a driver in the lane in front (3 to the side at most), and a driver close behind (2 to 20 behind). The test driver of the program (`--autopilot`) gives the lap of the player.

Before step 6, `relody_level = 2` turned late braking on by itself. Now it is a part of "mistakes", so `relody_level = 2` alone keeps the arcade behaviour.

### Step 6: test results

All on 2026-12-02, on the pack mc-d, with the test driver of the program (`--autopilot`), 3,600 race frames, normal direction, dry. Each pair is the same race with the change off (`VR_TEST_RELODY2=1`) and on (`VR_TEST_RELODY2=2`), with the same opinions for each of the 15 drivers. RELODY level 1 (the pace and the lines) is on in both. Logs `relody2p6-*` in `/home/pc/vr-sets/logs/`.

| Change, opinions, course | Car hashes off / on | Counters (on) | Measure off / on |
| --- | --- | --- | --- |
| Mistakes, -25, Bay Bridge | eb98cd77 / 168979ed | 7 late brakes, 112 wide | Lap of the player 3,386 / 3,378 frames. Near in front 1,634 / 1,730 frames. |
| Mistakes, -25, Amazon Falls | 98803a1e / 1099a48e | 22 late brakes, 126 wide | Lap 2,772 / 2,774 frames. Near in front 1,424 / 1,437 frames. |
| Defend, -60, Bay Bridge | 4c4a120d / 3563f44e | 1,191 defend | Lap 3,290 frames / no lap in 3,600 frames. Near in front 1,694 / 849 frames. |
| Defend, -60, Amazon Falls | e2f9ed6f / 79f0ddb6 | 3,739 defend | Lap 2,772 / 2,950 frames. Near in front 2,404 / 3,140 frames. |
| Attack, -60, Bay Bridge | 4c4a120d / 1477d666 | 86 no lift | Close behind 738 / 990 frames. Lap 3,290 / 3,262 frames. |
| Attack, -60, Amazon Falls | e2f9ed6f / ecb07949 | 255 no lift | Close behind 764 / 1,078 frames. Lap 2,772 / 2,974 frames. |
| Give room, 40, Bay Bridge | 10144a30 / f09af55b | 369 room | Lap 3,184 / 3,134 frames. In the lane in front 396 / 582 frames. |
| Give room, 40, Amazon Falls | 6b439d0f / 97502068 | 480 room | Lap 2,982 / 2,782 frames. In the lane in front 308 / 182 frames. |

What the measures show:

- Each change gives other car hashes, and its counter shows how often it acted.
- Defend makes the race of the player slower: 178 frames more on the lap of Amazon Falls. On Bay Bridge the player did not finish the lap in 3,600 frames (3,290 with the change off). On Amazon Falls the hostile drivers stayed near in front of the player for 31 % more frames. On Bay Bridge the player fell back, so fewer drivers were near.
- Attack keeps the hostile drivers close behind the player: 34 % and 41 % more frames.
- Give room makes the lap of the player faster: 50 and 200 frames. The count of frames with a driver in the lane in front goes down on Amazon Falls, but up on Bay Bridge. That count is not a clean measure for this change: a friendly driver that gives room is also a car that the player reaches sooner.
- Mistakes are small changes: 7 to 22 late brakes and 112 to 126 calls with a wide turn in 3,600 race frames. The lap of the player changes by 2 to 8 frames.

The test driver is not a person. These numbers show that each change acts and in which direction, not how a race feels. Step 7 is the drive of the project owner.

### Step 6: equality with all changes off

The same tests as step 5, on the pack mc-d, with the binaries of step 6 and all four changes off.

| Test | Result |
| --- | --- |
| Build, `vr_gameplay_test` (with checks of `wide_window`: the same answer in each frame of a window, about 1 window in 4) | Passed |
| Setting off: drive test, 32 races of 1,200 race frames | Passed. The 32 car hashes are the same as `mc-drive-d.log`. |
| `VR_TEST_RELODY2=1`: drive test, 32 races | Passed. The same 32 hashes, with 544,831 calls in C++ and 0 to the arcade code. |
| Setting off: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls. |
| `VR_TEST_RELODY2=1`: strict lockstep test | Passed. 32 of 32 races the same as the interpreter, with 0 interpreter calls, and 267,091 calls in C++. |

### What the project owner can try

Since 2026-12-03, level 2 and the four changes are the default (the project owner's word: "make relody v2 the standard mode for relody"). The RELODY page of the menu has a Level row and an On/Off row for each change. In settings.ini, `relody_level = 1` gives the first version, and `relody_mistakes = off` (and the same for the other three keys) turns one change off. The program writes a key only when it is not the default.

1. Turn RELODY on (Menu > Game > RELODY).
2. Keep the four changes on, or turn off the ones that you do not want to see.
3. To see a change at once, set strong opinions, for example `relody_opinions = -60,-60,-60,-60,-60,-60,-60,-60,-60,-60,-60,-60,-60,-60,-60` (all hostile) for defend and attack, or all at 40 for give room. Else the opinions come from the races.
4. Race a single race. Watch the cars near you: a hostile car in front moves into your lane, a hostile car behind stays close, a cold car brakes late and runs wide in some turns, a friendly car in front moves to the side.

## What comes next

- Step 7: the project owner races with the changes.
- The limits of part 2 against a linked player (FEC924 to FEC938): tested 2026-12-02, see "The linked test" below.
- Other files can move to the names of `car_record.h`.
- The `split` line of the map stays in the recompiler (`rec::hints::splits`) for a later routine that needs it. No map uses it now.

## The linked test (2026-12-02)

The C++ code of part 2 has the limits against a player of a linked race (FEC919 to FEC938). The drive test and the lockstep test race one cabinet, so this code did not run in them. The linked test (`vr_pack_link_test`) now has the switch `VR_TEST_RELODY2=1`: the C++ driver runs on cabinet 1 (it drives one machine at a time, so cabinet 2 keeps the arcade code). At the end the test prints a hash of the 16 car records of each cabinet, and the counts of the C++ driver. Two new counts show the linked code: `linked_checks` (the check of the link mode at FEC924) and `linked_limits` (the limits at FEC92E to FEC938).

Test (`/home/pc/vr-sets/tools/m12-linked.sh`, pack mc-m): a linked race of two cabinets on five entries, with the switch off and on.

| Entry | Car hashes off / on (cabinet 1, cabinet 2) | Calls in C++ | Linked checks | Linked limits |
| --- | --- | --- | --- | --- |
| 0 | equal, equal | 12,356 | 116 | 116 |
| 1 | equal, equal | 12,356 | 152 | 152 |
| 2 | equal, equal | 12,356 | 69 | 0 |
| 4 | equal, equal | 12,356 | 287 | 136 |
| 7 | equal, equal | 12,461 | 166 | 166 |

So the C++ code gives the same cars as the arcade code in a linked race too, with the linked code run. The "calls to the arcade code" of the test (about 12,370) are the calls of cabinet 2.
