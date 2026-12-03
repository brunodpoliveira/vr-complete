# Roadmap: Virtua Racing, all courses and cars in one program

This repository joins two projects:

- `model1-recomps` (the root): the program the player starts.
- `virtua-racing-extended` (the folder `extended/`): the builder that converts the Saturn and PS2 courses.

Decision of 2026-11-29: option A (join the two projects) is the plan. Option B (a readable decompilation) is the fallback, see `docs/OPTION-B.md`. Option C (a new engine) is discarded. The study behind this decision is `FEASIBILITY.md`, one folder above this repository.

## The target

1. The player starts one program.
2. On the first start the player selects the arcade set, the Saturn disc and the PS2 disc. Each is optional except the arcade set.
3. The program builds the courses and cars one time and keeps them.
4. From then on, each course, direction, weather and car is a choice in the menu.

## The start, as the player sees it

1. The first start asks for `vr.zip` (with `model1io.zip` beside it), as the recomp does.
2. Then it asks for the Saturn disc and for the PS2 disc. Each question has "Choose the disc" and "Not now".
3. The game starts at once with the arcade courses. The builds run in the background.
4. A notice tells the player when the new courses are ready. Menu > Courses selects them.
5. The player can add a disc later in Menu > Courses.

## The lock rule (ended 2026-12-01)

Decision of 2026-11-29 (Bruno): Championship and the other new modes stay closed until the player adds both the Saturn and the PS2 courses.

Decision of 2026-12-01 (Bruno) replaces it: "the championship mode + relody should be unlocked from the start. it makes no sense to have it locked behind the user loading the discs".

- The championship and RELODY are open in each course set: the arcade set with no disc, the Saturn pack, the PS2 pack, the pack with all courses and the custom pack. Each set has the cups whose courses it has (the Arcade Cup in each set).
- Code: `modes_open()` in `src/games/vr/host.cpp`. The host gives the arcade set its three course names, and the course chooser answers the arcade course screen.
- The cars still need the discs, because they come from the discs. `course_packs::all_built()` in `src/host/main.cpp` now only decides when the custom pack gets the cars.

## Words

| Word | Meaning |
| --- | --- |
| Set | The player's MAME files: `vr.zip` and `model1io.zip`. |
| Disc | The Saturn `.cue` (Europe) or the PS2 image (Japan, SLPM-62443). |
| Pack | A variant of the set that the builder makes from the set and one disc. It is kept in `<data folder>/packs/<name>/`. |
| Builder | `vrtools`, in `extended/`. Python for now. |

## Milestones

Each milestone ends with a test that a person or a script can run. Estimates are work days for one developer with Claude Code.

| # | Milestone | State | Estimate |
| --- | --- | --- | --- |
| M0 | The Extended sets run on the recomp machine, with no code change. | Done (the study) | |
| M1 | Packs. The program builds a pack (`--build-pack`), keeps it in the data folder, and starts with it. Saves are separate for each pack. | Done, see below | |
| M2 | The first start asks for the discs. The menu has a "Courses" page that selects the pack, adds a disc and shows the build state. | Done, see below | |
| M3 | Course, direction and weather in the game menu. The host puts the choice in the game, so the wheel screens are optional. | Done, see below | |
| M4 | The builder is faster and has no Python install. One process for each course, a cache for each course, and a packed builder. | Done for Linux and Windows, see below | |
| M5 | No interpreter fallback. A pack has a second map for the recompiler, and the strict lockstep test passes on each course. | Done, see below | |
| M6a | One course list. The Game menu offers the courses of each built pack. A course of another pack changes the pack and starts the race. | Done, see below | |
| M6b | One unified pack with all 13 courses (3 arcade, 7 Saturn, 3 PS2), built and used by the program itself. See "The unified pack". | Done 2026-11-30 | 15 to 25 |
| M7 | Cars. The five PS2 cars and the Saturn cars as models, then handling and sound for each. See "The cars". | In progress | 15 to 25 |
| M8 | Championship mode on the host side. Closed until the player adds both packs (the lock rule). It uses the unified pack of M6b, so no race needs a new start of the program. See "The championship". | In progress | 8 to 12 |
| M9 | RELODY level 1: the opponents get an opinion of the player, and it changes their pace and line. See "RELODY, level 1". | In progress | 13 to 15 |
| M10 | Linked play on the new courses (split screen and LAN). | Steps 1 to 4 have tests that pass, 2026-11-30. Open: a linked race of the project owner | 10 to 20 |
| M11 | Custom tracks: an importer from a model file and a line file. | Steps 1 to 4 have tests that pass, 2026-11-30. Open: a track of the project owner | 10 to 15 |
| M12 | RELODY level 2: the opponent routine in C++. This is the first real piece of option B. See `docs/STUDY-RELODY2.md`. | Started 2026-12-02 (branch `vr-relody2`, not pushed). Study done: the opponent driver is FEC69D. Step 1 done: part 1 of 3 (the line and the pace) in C++, behind `relody_level = 2` (off by default). Tests passed: the same car hashes on the 32 races with the C++ code, and the strict lockstep test with it off. First behaviour: late braking of a cold or hostile driver near the player, with tests. Open: parts 2 and 3, the hook in the interpreter, and a drive of the project owner. Later: steps 2 to 6 done and merged 2026-12-02. On 2026-12-03 the project owner said: "make relody v2 the standard mode for relody". Now level 2 and its four changes are on by default when RELODY is on, and the RELODY page of the menu has the rows Level, Mistakes, Defend, Attack and Give room. At the end of each race with level 2, the log has the count of each change. RELODY refined the same night (his words: "the top 7 drivers are always -100, or at least that they defend hard regardless of standing", and "i think there are too many friendly drivers"; his save had 35 of 39 drivers Friendly or Ally, 11 at +100): (1) in the player's race, the drivers in places 1 to 7 race the player at -100 for the pace, the line, defend, attack and give room, and their own opinion stays for the mistakes and the next race; (2) each driver has a temper from -60 to 30 (15 values, mean -11: 7 Cold or Hostile, 3 Friendly), and after each race its opinion goes a quarter of the way back to it; (3) a clean pass gives +4 (was +8), wheel to wheel +3 (was +6), a pass by the driver +1 (was +2); (4) the 5 drivers with a temper of -25 or less hold a grudge: half of each good step, 1.5 times each bad step. All these numbers are my defaults (`src/games/vr/relody.h`, `relody.cpp`). Test: race 1 of a hidden cup with all opinions at 0 logged 149 defends, all from the top-7 rule | 15 to 30 |
| M13 | The 32X version (Virtua Racing Deluxe): a reader for its ROM, the Stock car, and its two own courses, Highland and Sand Park. The unified pack then has 15 courses. See "The 32X version". | In progress: the Stock car is in | 15 to 25 |

### M1: what is done

- `game::vr::COURSE_PACK` (`src/games/vr/romset.cpp`): a ROM definition that finds each built file by name and size. It accepts each Extended version, with or without rain, Saturn or PS2.
- `course_pack_names()`: reads the course names from a pack's own directory.
- `game_host::load_variant()`: loads `<data folder>/packs/<name>/vr.zip`. The pack's saves go in the same folder.
- `--build-pack saturn <disc>` and `--build-pack ps2 <disc>`: call the builder and replace the pack only when the build succeeds.
- `--pack <name>` and the `course_pack` key in `settings.ini`. With no choice, the program starts with the first built pack. `arcade` selects the original set.
- From upstream's `vr-extended` branch: the variable ROM loader and the save folder for a variant.

### M2: what is done

- Menu > Courses (`courses_page` in `src/host/main.cpp`), for one player with no LAN room:
  - "Course set": Left and Right select the arcade set or a built pack. Enter saves the choice and starts the program again.
  - "Saturn courses" and "PS2 courses": Enter opens a file picker and starts the build. The row shows "Not added", "Waiting", "Building: N min" or "Added". A failed build shows its reason under the row.
- The build is a process of its own (`course_packs::start`, `poll`, `stop`). The game runs while it builds. A notice tells the player when the courses are ready. Its report is `<data folder>/packs/<name>.log`.
- The first start, with the arcade set found and no pack built, asks one time for each disc (`ask_first_discs`). The key `courses_asked` in `settings.ini` records it.
- The row "Championship and new modes" shows the state of the lock rule.
- Tests: `M1_EVENTS_AT` got the event `shot` (a picture of the window with the menu), and `VR_TEST_DISC` stands in for the file picker in a hidden run.

Not tested by a script: the two first-start dialogs and the file picker. They need a person.

### M3: what is done

- Menu > Game has three rows in a pack: "Course" (Ask, or a course name), "Direction" (Ask, Normal, Reverse) and "Weather" (Ask, Dry, Rain). "Ask" keeps the game's own screen for that choice.
- `course_chooser` (`src/games/vr/gameplay.cpp`) answers the three screens for the player with the wheel and the accelerator. It writes no game memory. The three screens then take about 8 seconds, not 27.
- The host puts the chooser's values in through `game_host::analog_override`.
- `settings.ini` keeps the choice in `course` (the course name), `course_direction` and `course_weather`.
- Test: `make test-vr-course-choice VR_PACK_DIR=<pack folder>` starts a race for each course of the pack, normal and dry, then reverse and rain, and checks the game's own course, direction and weather values.

Limits: the chooser is off for a linked cabinet, and the arcade set keeps its own "Course select" setting.

### M4: what is done

Speed, measured on a 4-core PC from 2016:

| Pack | Before | Now |
| --- | --- | --- |
| Saturn (7 courses) | 45 minutes | 25 minutes with 3 worker processes |
| PS2 (3 courses) | 13 to 16 minutes | 10 minutes |

Each build gives the same pack as before, byte for byte (all 45 files of each pack).

- Saturn: 87 % of a course's time is its collision and 10 % is its backdrop. `extended/vrtools/arcade/precompute.py` converts these for each course in a process of its own. Set `VR_BUILD_JOBS` to change the count.
- PS2: half of the time was one colour search. `assign_colours` now keeps each colour's answer.
- Cache: a converted Saturn course stays in `<data folder>/packs/cache`. A build that the player stopped does not convert that course again.
- Progress: the builder prints lines that start with `progress: `. The Courses page shows the last one under the row.
- Packed builder: `tools/vr/builder/package.sh` makes `vrtools-builder` with PyInstaller, one file with its own Python. The program uses it when it is beside the program. A development build still uses `python3` and `extended/`.
- Windows on Linux: `tools/win/package.sh` builds `VirtuaRacing.exe` with MinGW-w64. `tools/vr/builder/wine.sh` builds `vrtools-builder.exe` under Wine 11 or later.
- The package scripts for Windows, Linux and the Mac copy the packed builder into the package when it exists.

Not done in M4:

- The Mac builder. No Mac was available. Run `VR_BUILDER_OUT=build/mac tools/vr/builder/package.sh` on a Mac.
- A release builder for Windows from a real Windows system. The Wine build is a test.
- A release builder for Linux from the Steam Runtime container. A builder made on a new system does not start on an older one.
- The PS2 courses still convert one after the other. Their heavy step depends on the room that the course before left.

### M5: what is done

- Measured first: only 9 addresses ran on the interpreter, the same in both packs. Two are routines of the weather screen. Seven are storm code, which the game copies to RAM.
- `assets/games/vr/vr_pack_map.txt` is a second map for a pack. It has 24 entry points and one RAM range (522000 to 52A000).
- The recompiler compiles the storm code in RAM at its first call. It uses that code again while the bytes stay the same.
- The entry points are the places where the wet-handling code comes back into the program. They come from constants in the builder.
- `python3 tests/games/vr/pack_map_test.py` compares the map with those constants. Run it after each update of `extended/`.
- `game_host::variant_map` gives the program the map of the pack. The program reads it after `vr_map.txt`.
- Test: `make test-vr-pack-native VR_PACK_DIR=<pack folder>`. Each race runs with the interpreter beside the native code. One interpreter call or one different byte of RAM fails the test.

Limit: the test races are short (60 frames each, full throttle). The map has each wet-handling path from the constants, but no race ran all of them as native code.

### M6a: what is done

M6 has two parts. M6a gives the player one course list across two packs. M6b is the unified pack.

Decision of 2026-11-30 (Bruno): the unified pack comes now, before the cars. A change of pack between two races of a championship is a risk for the saved data. The cars go in the same unified pack.

Note: earlier versions of this file said "16 courses". The correct count is 13.

- Menu > Game > Course lists the courses of this pack first, then the courses that only another built pack has. The arcade set lists the courses of each pack.
- A course of another pack shows a note under the row. When the menu closes, the program saves, starts again with that pack, and presses Start one time (`course_autostart` in `settings.ini`).
- The program reads the course names from each pack one time and keeps them in `<pack>/courses.txt`.
- Code: `course_packs::courses_of` and `tell_variants` in `src/host/main.cpp`. `all_courses`, `set_variants` and `menu_closed` in `src/games/vr/host.cpp`. `host_context::switch_variant`.

What M6a does not give, and M6b does:

- A race on a course of the other pack needs a new start of the program (about 5 seconds).
- Split screen and LAN stay in one pack.
- Each pack keeps its own best times for the three arcade courses.

### The unified pack (M6b)

The two packs exist because MAME fixes each ROM size. This program does not have that limit:

| Region | Room |
| --- | --- |
| Polygon ROM | The address format reaches 32 MB. Now 16 MB. |
| Course data banks | The bank register has 3 bits. Banks 4 to 7 are empty. |
| Program ROM | 1 MB at 000000 and 256 KB at F80000 are mapped and empty. |
| TGP data ROM | The region size is a table entry. The runtime keeps the full base address that the TGP program writes (`data_base` in `src/machine/model1_tgp_lle.cpp`), and masks it only with the ROM size. A run must still show that the TGP program passes addresses above 19 bits. |
| TGP course slots | 16. The unified pack uses 13. |
| Best times | Keep the new tables on the host side. |

The cars (M7) need the larger polygon ROM from this list, but not the other points.

The code study of 2026-11-30 is `docs/research/unified-pack-inventory.md`. It raised the estimate from 10 to 15 days to 15 to 25 days: seven limits do not come from the ROM size (the colour table, the select screen characters, the battery RAM, the TGP address reach, the wheel band width, the attract group size, the fixed weather blocks).

Design the unified pack for 15 entries, not 13. The 32X version has two courses that no other version has (M13), and the 16 TGP course slots hold 15 courses.

The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | Larger polygon ROM: the part above 16 MB in `vrx-polygons.bin`, loaded by the program | The PS2 courses give the same race with their scenery above 16 MB | Done 2026-11-30 |
| 2 | An identity test for the PS2 pack | The test passes on the pack of today | Done 2026-11-30 |
| 3 | The counts (entries, new courses, bands, ranking ids) as a value of each pack | The two identity tests | Done 2026-11-30 |
| 4 | New regions in the ROM set class: a program extension, banks 4 to 7, a longer TGP data ROM | A course runs from each new region | Done 2026-11-30 |
| 5 | One build path for a pack with Saturn and PS2 courses. The mixed pack: 10 entries, with each new ROM region in use. | The two identity tests. The mixed pack passes the pack test, the drive test and the strict lockstep test. | Done 2026-11-30 |
| 6 | Rankings for more than 10 entries: the tables of the added entries in battery RAM that the program adds at 410000 | The game writes the default tables for entries 10 to 12, and the program saves them | Done 2026-11-30 |
| 7 | The wheel, the select pictures and panels, and the weather for 13 entries. The program reads the entry count of a pack. | The course choice test on each of the 13 courses | Done 2026-11-30 |
| 8 | The unified pack: the 7 Saturn courses and the 3 PS2 courses, 13 entries | The strict lockstep test on the unified pack | Done 2026-11-30 |
| 9 | The program builds the unified pack by itself after the two packs, and tries it first at start | A test folder with the two packs: the program builds the unified pack with no question | Done 2026-11-30 |

The test of step 1: a PS2 pack with each new polygon above 16 MB (`VR_POLY_BYTES=0x2000000 VR_POLY_ONLY_EXTENSION=1`, 3.6 MB in the extension file). The eight polygon files of the board stay equal to the arcade set. The strict lockstep test passes on its 14 races. A grid picture of each PS2 course differs from the normal pack by fewer pixels than two runs of the same pack. A normal build does not use the extension yet.

The test of step 2: `extended/tests/test_pack2_identity.py` has the sha256 of each file of the PS2 pack of 2026-11-29. A PS2 pack built after step 1 is identical to it. The Saturn pack from this computer differs from the pins of the upstream test in four TGP data files, and the cause is not proven. So the gate for the Saturn pack is `tools/vr/builder/same-pack.py`, which compares a new pack with a pack built on the same computer before the change.

The test of step 3: `extended/vrtools/arcade/shape.py` holds the count of menu entries of the pack in the build. The directory, the wheel, the rankings and the per-course blocks take their sizes from it. With the default of 10 entries, the PS2 pack and the Saturn pack are identical to their references (`/home/pc/vr-sets/tools/m6-gates.sh`, 30 minutes). With another count, the wheel bands and the directory addresses compute, and the rankings, the weather and the regions wait for steps 4 to 7. The workers of the process pool do not get the count yet.

The tests of step 4: three PS2 experiment packs, each built with test switches of the builder. Each pack passes the pack test, the strict lockstep test on 14 races, and the drive test (`vr_course_choice_test --drive 1200`: 20 seconds of each race at full throttle, then a hash of the 16 car records, compared with the normal pack).

| Experiment | Switches | Extension file | Result |
| --- | --- | --- | --- |
| TGP data above 2 MB | `VR_TGP_LONG=1 VR_TGP_ONLY_EXTENSION=1` | `vrx-tgp.bin`, 99,440 words | Car hashes equal on 14 races |
| Per-course blocks at 300000 | `VR_PROGRAM_LONG=1 VR_BLOCKS_BASE=0x300000` | `vrx-program.bin`, 53 KB | Car hashes equal on 14 races |
| PS2 courses in banks 4 and 5 | `VR_DATA_LONG=1 VR_BANK_SHIFT=3` | `vrx-data.bin`, 3.4 MB | Car hashes equal on 12 races. In 2 races, one address field of each car differs. |

The two races that differ are the reverse variants of Bay Bridge and Acropolis. Their tables are at another address in banks 1 and 2, because these banks now have more free room. The field at +DC of each car record holds that address. Each other byte is equal.

The experiments found two limits in the program, both corrected: the draw distance code accepted scenery tables only below 300000, and the pack reader accepted only banks 1 to 3. One limit stays for step 7: the pack reader assumes a directory of 10 records. With the step 4 code, the normal PS2 pack and the normal Saturn pack are identical to their references.

The test of step 5: the pack `mixed` (`vrtools build --pack mixed --saturn CUE --ps2 CUE`) has the 3 arcade courses, 4 Saturn courses (Alpine, Amazon Falls, Diablo Canyon, Metropolis) and the 3 PS2 courses. Its per-course blocks are at 300000. Island and Beltway are in bank 4 and Mountain is in bank 5, with the TGP slots 10 to 12. Its polygons use 1.9 MB above 16 MB. The strict lockstep test passes on its 22 races. The drive test gives the same car records as the normal Saturn pack and the normal PS2 pack, course by course: 18 races are equal, and the 4 other races (the reverse variants of the 3 arcade courses and of Amazon Falls) differ only in the address field at +DC of each car. In the full program, Island, Alpine and Beltway in rain draw correctly at the grid (`study/pictures/13` to `15` of the study folder).

The mixed build found two limits of the weather, both corrected. A pack with the polygon extension keeps the last 154 KB of the board polygon ROM free for the weather blocks. When the block of the storm course data in bank 3 is full, the data continue in the free end of bank 7.

The first plan had the pictures and the panels in the program extension as step 5. They stay where they are for 10 entries. They move in step 7, when the pack has more than 10 entries.

The tests of steps 6 to 8: the pack `unified` (`vrtools build --pack unified --saturn CUE --ps2 CUE`) has 13 entries. Its extension files are `vrx-polygons.bin` (3.3 MB), `vrx-data.bin` (3.5 MB), `vrx-tgp.bin` (398 KB) and `vrx-program.bin` (223 KB). The strict lockstep test passes on its 28 races. The drive test gives the same car records as the normal packs in 25 races, and the 3 other races are the reverse variants of the arcade courses (the address field at +DC). In the full program, the course wheel shows Island, Mountain and Beltway in its last window, the direction screen and the weather screen show the picture of the course, and Mountain in rain draws correctly (`study/pictures/16` to `20`). After the first start, `nvram_extra.sav` has the default tables of entries 10 to 12 and of their reverse variants.

What steps 6 to 8 changed:

- Battery RAM. The program has 8 KB of its own at 410000 (`model1::nvram_extra`), saved as `nvram_extra.sav` only when a game writes it. The rankings keep the tables and the slots of entries 10 and up there (`ranking.EXTRA_RAM`).
- Entry count. The program finds the first load record of a directory of 10 to 15 entries by the name "BIG FOREST" (`pack_entries` in `src/games/vr/romset.cpp`).
- Course choice. For a wheel of more than 10 entries, the chooser reads the entry that the game shows (501940) and moves the wheel until it is the wanted one. The value from the band formula was one band off for 7 of the 13 entries.
- Reverse records. They have a third room, in the program extension (`tencourse.ANNEX_MORE`).
- Title step. In a set of more than 10 entries it keeps out of the weather rooms.
- Lightning. The course data that do not fit the block in bank 3 go to the storm carrier, which has a second room in bank 7 (`carrier.COURSE_DATA_MORE`). The lists of the storm for each entry go to the program extension when the block in the boot ROM is full (`carrier.LISTS_MORE`).
- No fault came from the select panels, the select pictures or the wheel bands for 13 entries.

Step 9, the program: it keeps the disc file of each pack that it builds (`packs/<name>.disc`). When the Saturn pack and the PS2 pack are built, it builds the unified pack in the background (`course_packs::unified_wanted`), and at start it tries the unified pack first. Menu > Courses has the row "All courses in one list". For packs from an older version, that row asks for the two disc files one time. The lock rule now reads: the new modes open when the unified pack is built.

The test of step 9: a test folder with only the two normal packs and their disc records. The program started the unified build with no question, built the pack in 41 minutes while a game ran and two other builds used the computer, put it in place, and saved `course_pack = unified`. The pack is identical to the one from the builder command. The next start used the unified pack and listed its 13 courses. With the final builder files, the normal PS2 pack and the normal Saturn pack are identical to their references.

Windows, 2026-11-30: the Windows package compiles with the M6b code. Under the Wine of Proton 11, the Windows program started the unified build by itself in a test folder with the two normal packs, and the Windows builder built the pack in 67 minutes while other jobs used the computer. The pack is identical to the Linux pack, 52 files. The next start of the Windows program loaded the unified pack and wrote its save files. No test ran on a real Windows computer.

Limits of the unified pack now:

- It has its own best-time files. The best times of the Saturn pack and of the PS2 pack do not move into it.
- MAME cannot run it, because it needs the extension files.
- The 13 bands of its wheel are narrower than the 10 of a released pack. A player who turns the wheel by hand on the course screen needs a steadier hand. The course list of the menu does not have this limit.
- The packed builder (`build/bin/vrtools-builder`) must be packed again after a builder change. The program uses it before the builder of the source tree.

### The cars (M7)

Started 2026-11-30. What the code already gives:

- The builder reads the PS2 car archives (`DATA/CAR/CAR00.PAC` to `CAR04.PAC`) with its model reader. A car has a body of 560 to 880 triangles, four wheels of 126 triangles, a driver, three lower levels of detail, and 8 colour textures.
- The builder decodes the arcade car. The player's car has 6 objects in its model record at 2E0BC0: 336 quads, 317 quads, 75 quads, 42 quads, and two objects of 3 quads.
- The polygon ROM extension of M6b gives the room for new car models.

The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | Find what each of the 6 objects of the arcade car is, and what the five model pointers of a car do | A picture with one object changed shows its role | Done for the player's car, 2026-11-30 |
| 2 | Write a PS2 car as an arcade object, with its colours | The PS2 car shows on the grid, and the strict lockstep test passes | Tests passed 2026-11-30 |
| 3 | A car directory in the pack, and a Car row in the menu that sets the player's car | Each car can start a race from the menu | Tests passed 2026-11-30 through the `car` setting. No person used the menu row yet. |
| 4 | The opponents use the new cars | A grid with more than one car type | Tests passed 2026-11-30 |
| 5 | Handling values for each car (the gears, the engine force, the grip and the brakes) | Each car has another top speed and another lap time | First version: tests passed 2026-11-30 (the top speed and the lap frames differ for each car). The numbers wait for a drive by the project owner. |
| 6 | Engine sound for each car | A person hears the difference | First version (the pitch only): tests passed 2026-11-30. No person heard it yet. |
| 7 | The Saturn cars: a reader for their models | A Saturn car shows on the grid | Tests passed 2026-11-30 for the player's car |

The Stock car of the 32X version is in M13.

First results, 2026-11-30:

- Experiment for step 2: `tools/vr/study/car_experiment.py` reads the model `lodbNN.bin` of a PS2 car (the full car with its wheels, 430 to 540 triangles), writes it as one arcade object with its colours, and puts it in the near entries of the player's model record. Each of the four other PS2 cars (F-1 70's, Prototype, Coupe, Classic) shows on the grid in place of the arcade car (`study/pictures/21`). The PS2 model has the same units as the arcade car. Its y axis and its z axis point the other way.
- The colours come from the small swatch texture of the car and the vertex colours, with the same code as the PS2 courses.
- Study for step 1: `VR_LOG_CAR_OBJECTS=1` makes the program print each object that a car draws, for each camera, and `vr_course_choice_test --view N` presses a camera button. The results are in `docs/OPTION-B.md`, "Cars and opponents".
- The wheels: the game draws the body, the four wheels and the cockpit parts as separate objects. Its code at FF10F1 takes the wheel places from a table at FD3856 (front: 0.74, 0.27, 1.40. Rear: 0.68, 0.32, -1.47), and draws the rear wheels 1.2 times wider. The F-1 of the PS2 disc has the same places.
- Steps 2 and 3: `extended/vrtools/arcade/cardir.py` (named `cars.py` until the upstream merge of 2026-12-02) writes the four other PS2 cars into the unified pack (`Pack.cars`), and a car directory at 322000 in the program extension. For each car: one object from its body model `carNN.bin` (546 to 819 triangles, no wheels), a second object for the cockpit camera (the front part of the body), two rows of six object records as the player's own, and a table of its four wheel places. The wheel places come from the lines where the full model touches the ground. For the F-1 this method gives exactly the values of the arcade table.
- The wheel routine: the pack points the game code at FF10F1 at a routine of 30 bytes (322F00). The routine takes the address of the wheel table from a cell in the extra battery RAM (411FF0), or the arcade table when no value is there. So the arcade wheel objects turn and steer at the places of the chosen car.
- The program reads the directory (`pack_cars`), the menu has a Car row (Game page), and the setting `car` keeps the choice. In the player's own race the program sets the five model pointers of the player's car record and the wheel cell on each frame. The four cars show on the grid with their bodies and with wheels at their own places (`study/pictures/23`).
- Step 7, the Saturn cars: a car file of the Saturn disc (`VRSRCDIR/CARS0000`) starts with a pointer table for a load address of 06078400: 16 wheel meshes, 4 body meshes (the levels of detail), then pictures. The builder's own Saturn mesh decoder reads them. A body has 94 to 125 faces, and each face has its own colour. The program file `VRCODELO` has the wheel places of the six cars at 18EF0, the rear pair first. The front of a Saturn car is at +z. `cardir.py` adds the Go Kart, the F-160, the Saturn Coupe and the GTP to the car directory (`study/pictures/25`). The Saturn Formula 1 is the arcade car again and is left out.
- A finding for step 5: the words before the wheel table in `VRCODELO` (from 18E9C) look like a table of gear ratios for 7 gears: 2.46, 1.64, 1.12, 0.91, 0.77, 0.68, 0.62. This needs a check. The Saturn program can be the source of the handling values of its five cars.
- Step 4, the cars of the other drivers: for each Saturn car, `cardir.py` writes two more objects: the body at the third and at the fourth level of detail of the disc, each with its four wheels at their places. They have 23 to 129 polygon records. The arcade objects for another car have 109 and 58. A row of records as the arcade's own (2E0BF0) and five model pointers go into the directory entry. The setting `other_cars = mixed` (the menu row "Other cars") gives each other driver, by its record number, the next Saturn car or the arcade car. The program sets the five pointers of each such car record on each frame and hides the arcade wheel objects for it (`study/pictures/26`). For a PS2 car, the object for another driver is the lightest model of the disc with wheels (`lodcNN.bin`, 189 triangles, 270 to 305 records), at each distance (`study/pictures/27`). So a grid with mixed cars costs more polygons than an arcade grid. The effect on the frame rate is not measured.
- Step 5, first version: the arcade program keeps the drive train of the player's car in six tables of its boot ROM (`docs/OPTION-B.md`). Eleven instructions read them. The pack changes each instruction to read the table address from a cell in the extra battery RAM. The instruction keeps its length: only the addressing mode changes. The program sets the six cells on each frame, and at each reset: the tables of the chosen car in the player's own race, else the arcade tables.
- `cardir.py` makes the six tables of a car from three values (`HANDLING`): its top speed and its engine force against the arcade car, and its gear ratios. The gear ratios of the Saturn cars come from the Saturn program. The top speeds and the forces are estimates: the Saturn manual gives top speeds, and the PS2 sources give only words. With the values 1.0, 1.0 and the arcade ratios, the function gives the arcade tables again.
- A first measure (Surfers Oval, 900 frames at full throttle, the highest speed word): F-1 296, F-1 70's 309, Prototype 335, Coupe 289, Classic 297, Go Kart 145, F-160 289, Saturn Coupe 268, GTP 317. The arcade car gives the same car records as before the change. The unified pack with these changes passes the strict lockstep test on its 28 races, and 4 more races with the Go Kart: the native code runs the changed instructions with no interpreter call.
- The lap measure: `vr_course_choice_test PACK COURSE --drive 20000 --autopilot --car N` drives the car of the player by itself until the race ends. It prints the frames of each lap. The autopilot follows the line of the other drivers (car record +DD). It brakes before each bend, and it goes to the side of a slower car.
- Bay Bridge, the second lap, in frames: GTP 2932, Prototype 2938, F-1 70's 2984, Classic 3008, F-1 3014, Coupe 3068, Saturn Coupe 3116, F-160 3284. A lap with no contact repeats within 6 frames (F-1: 3014 and 3018). The autopilot is slower than a good driver: the lap of the F-1 is about 50 seconds. It uses the same corner speeds for each car. Thus the differences come from the engine and the gears only.
- Not examined: the third lap of the GTP is 3064 frames, and the lap of the F-160 is slower than its top speed suggests.
- Wheel sizes, 2026-11-30: the wheel models of each disc give the radius and the width of a front wheel and of a rear wheel. PS2: `carNN_fl.bin` and `carNN_rl.bin`. Saturn: the first and the third wheel mesh of the car file. The wheel table of a car now has four scales after its four places.
- The pack points the eight calls of the object routine in the wheel code (FF1165 to FF13AA) at a routine at 322F40. For a car of the directory, the routine writes a TGP scale command before the wheel object. The arcade car gets no command, and its car records are the same as before.
- A wheel place is now the inner side of the wheel, at the height of its radius. Before, a Saturn car had its wheels too far out. Radius of a front wheel: Go Kart 0.21, Classic 0.26, Coupe 0.29, GTP 0.30, F-1 70's 0.31, F-160 0.32, Saturn Coupe 0.32, Prototype 0.33. The arcade F-1 has 0.27. The picture `study/pictures/29` shows each car before and after.
- Grip, 2026-11-30: the game makes the grip of a car (+164 of its record, 64 to 255) from a base value and the loads on the car. The car turns by the share grip / 255 of what the wheel asks. Each car of the directory has a grip value (`cars.GRIP`). The pack adds it to the base for the car of the player. The wet road of the weather is -16 on the same scale.
- The grip values: Go Kart +16, GTP +10, Prototype +8, F-160 -6, F-1 70's -12, Saturn Coupe -14, Coupe -16, Classic -24. They are estimates. The pack calls a routine at 322FA0 from the grip code (FEB48A), and the program sets the cell 411FE8 on each frame.
- Lap frames with the grip values (Bay Bridge, autopilot, second lap): GTP 2922, Prototype 2936, F-1 70's 2984, Classic 3012, F-1 3014, F-160 3046, Coupe 3102, Saturn Coupe 3146. The arcade car gives the same car records as before.
- Race clock, 2026-11-30: the time left of a race is the cell 50116C, and the game takes one from it on each of its steps. Its start time and its checkpoint times are made for the F-1. For a car with a top speed below 0.9 of the arcade car, the pack skips a share of the steps (`cars.clock_skip`). Only the Go Kart has such a share now: its clock runs at half speed.
- With the slow clock, the autopilot completes four laps of Bay Bridge in the Go Kart: 5458, 5680, 5220 and 5324 frames. Before, the time ended in the first lap. The time on the screen also runs at half speed for the Go Kart.
- Engine sound, 2026-11-30 (step 6, first version): the game makes a level of 1 to 127 from the engine speed of the car of the player, and sends it to the sound board. For a car of the directory, the pack changes the level to level times a factor plus a shift (`cars.ENGINE`). The Classic and the two Coupes sound lower, and the Go Kart and the F-160 sound higher. The sound itself is the F-1 engine for each car.
- A test read the sound word in a race on Bay Bridge: the arcade car gives C036 to C066, the Classic C038 to C04D, and the Go Kart up to C07F. No person heard the cars yet.
- Layout, 2026-11-30: an entry of the car directory now has 88 bytes, and the header of the directory gives the entry size. The program reads the size, so it also reads a pack with entries of 72 bytes. The wheel tables and the routines of the cars are in a new block at 326000. The directory block now has room for 10 cars.
- Brakes, 2026-11-30: the game makes the brake force from the pedal times 1820. It keeps the net force at -1820 or above. The pack changes the three instructions with that number, and each one now reads a cell. The program sets the two cells to the force of the car (`cars.BRAKE`, a share of 1820).
- The unified pack has a version (`pack-version.txt` in its folder, now 2). When the program finds a unified pack from an older version, it builds the pack again in the background, with no question. A test folder with a pack of version 1, and one with no version file, started the build. A pack of version 2 did not.
- Windows, 2026-11-30: the Windows package compiles with the M7 code. Under the Wine of Proton 11, the Windows program started a race in the Go Kart from the unified pack with the car directory of 88-byte entries. Its grid picture is identical to the Linux picture.
- A stop test at full brake gives the speed that a car loses for each frame (`VR_TEST_BRAKE=300`, Big Forest). The table has the brake share of each car and the test result.

| Car | Brake share | Speed lost for each frame |
| --- | --- | --- |
| Arcade F-1 | 1.0 | 1.75 |
| Prototype | 1.0 | not measured |
| GTP | 1.0 | 1.75 |
| F-160 | 0.95 | not measured |
| F-1 70's | 0.90 | 1.58 |
| Coupe | 0.85 | 1.49 |
| Saturn Coupe | 0.85 | not measured |
| Classic | 0.75 | 1.32 |
| Go Kart | 0.70 | 1.23 |

Limits of this version:

- The wheels are the arcade wheel objects, at the sizes of the wheels of each car. Their shape and their colours are the F-1's.
- In the cockpit camera, a new car shows the front part of its own body below the eye line (`study/pictures/24`). The steering wheel and the hands are the arcade car's. On the Prototype and the Coupe, the front wheels show through the cut wheel arches.
- Damage: the arcade program has 18 bodies of the F-1 with bent or lost wings (`docs/OPTION-B.md`). It uses them only when the cell 501934 is 1, which is not the normal race mode. A new car has no such bodies. In a test crash in the normal mode, the model of the car did not change, so a new car stays itself. An earlier note said that a crash shows the red arcade car. That note came from the code only, and the test does not confirm it.
- The wheels of the cars of the other drivers do not turn.
- Each handling value of a new car is an estimate. The wheelspin and the weight are the same as for the arcade car. The project owner must drive each car.
- A new car has 750 to 1,100 polygon records. The arcade car has 386. The effect on the frame rate is not measured.
- No person used the Car row of the menu yet. The tests set the `car` setting in the settings file.

### The championship (M8)

Started 2026-11-30. The rules of this first version are defaults. The project owner did not decide them yet.

- A cup is a list of courses: the Arcade Cup (3 races), the Saturn Cup (7), the PS2 Cup (3), and the Grand Championship (13).
- Each race is in the normal direction, on a dry road, with the car of the Car row.
- A race gives points to the 16 drivers by their places at its end: 25, 18, 15, 12, 10, 8, 6, 4, 2, 1, then 0.
- The place counts at the finish, and also when the time ends before the finish.
- A race that the player leaves before its end does not count. The player races it again.
- The cup is in the settings file (the key `championship`), so it continues after the program starts again.
- The lock rule: the Game page has the Championship row only in the pack with all courses.

The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | The logic: cups, points, standings, the settings text (`src/games/vr/championship.h`) | `vr_championship_test` | Done 2026-11-30 |
| 2 | The race result: the place of each driver at the end of a race | The drive test prints the 16 places at a finish and at an end of the time | Done 2026-11-30 |
| 3 | The program: the cup gives the course of the next race, takes the result, saves the state, and shows a notice | A hidden run races a full cup with the test driver | Tests passed 2026-11-30 |
| 4 | The menu: the Championship page with the cup, the next race and the standings | A picture of each state of the page | Tests passed 2026-11-30. No person used the page yet. |
| 5 | A person plays a cup | The project owner completes a cup | |

How it works:

- The other drivers are "Driver 2" to "Driver 16", by their places on the starting grid. Driver 16 starts at the front.
- The program reads the place of each car on the frame where the phase leaves 14 (`race_watcher`).
- The next race starts when the player presses Start, or from the button of the Championship page.
- `VR_TEST_AUTOPILOT=1` makes the program drive the car of the player (`src/games/vr/autopilot.h`). It also starts the next race of a cup. This is for tests only.

The test of step 3 (`/home/pc/vr-sets/tools/m8-cup.sh`, 15 minutes): a test folder with a new Arcade Cup in its settings. The program raced Big Forest, Bay Bridge and Acropolis one after the other with the test driver, with no person. The time ended before the finish in each race, at the places 13, 10 and 13. The saved cup has race 3 of 3, 1 point for the player, and 75 points for Driver 16.

The test of step 4: key events open the Championship page in a hidden run. The pictures show the page with no cup, with a cup in progress, and with a complete cup (`study/pictures/30`). The button "Start the championship" closed the menu, and the first race started on Big Forest.

The program now writes the settings file at once when the settings change while the menu is closed. A test killed the program 70 seconds after the first race of a cup: the settings file had the result of that race.

Windows, 2026-11-30: the Windows package compiles with the M8 code and the M9 code. It is not run yet.

Limits of this version:

- The other drivers finish in almost the same order in each race, because the arcade program gives each one a fixed speed. So the cup result depends on the places of the player only. RELODY (M9) changes this.
- The player starts each race at the last place, as in the arcade game.
- The standings show only in the menu, and a notice shows after each race. The game screens do not show the cup.
- A cup has no reverse race and no rain race yet.

### RELODY, level 1 (M9)

Started 2026-11-30. RELODY is "Racers Like Or Dislike You". The rules and the numbers of this first version are defaults. The project owner did not decide them yet.

- Each of the 15 other drivers has an opinion of the player: a number from -100 to 100, 0 at the start.
- Events in a race change the opinion. The table gives each event and its value.
- The opinion changes the pace of the driver near the player. A hostile driver in front of the player is faster by up to 18 %, and a hostile driver behind the player by up to 22 %. A friendly driver in front of the player is slower by up to 15 %, but only when it is to the side of the player: a car that slows directly in front of the player gets hit. The change starts at an opinion of 12, for or against, and is full at 40.
- From an opinion of 12, for or against, a driver near in front of the player also changes its line. A hostile driver takes the line in front of the player. A friendly driver takes the line away from it.
- The race shows RELODY: a note at the corner of the screen for each event that changes an opinion by 6 or more or changes the word of a driver (Hostile, Cold, Neutral, Friendly, Ally), and a note when a driver blocks the player or gives room. One note for each 2 seconds at most.
- The opinions are in the settings file (the key `relody_opinions`), so they stay between races and between cups.
- The Game page has the RELODY row in the pack with all courses (the lock rule). RELODY is off at the start, because it changes the races.

| Event | Value |
| --- | --- |
| The player hits the driver from behind | -30 |
| A contact side by side | -15 |
| The player passes the driver in the 4 seconds after a contact | -10 |
| The driver hits the player from behind | -2 |
| The driver passes the player | +2 |
| Two seconds side by side with no contact | +6 |
| The player passes the driver with no contact | +8 |

The values and the limits are those of refining batch 4 (2026-11-30). The first values were -12 to +3, with a pace change from 12 and a line change from 30.

The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | The observer: the events between the player and each driver, from the 16 car records (`src/games/vr/relody.h`) | The drive test prints the events of a race | Done 2026-11-30 |
| 2 | The pace: the program changes the performance number of a driver | The same race with hostile drivers and with neutral drivers gives other lap frames. The strict lockstep test passes with the pace. | Tests passed 2026-11-30 |
| 3 | The program: RELODY in a race, the opinions in the settings, the menu page | A hidden race with RELODY on changes the saved opinions | Tests passed 2026-11-30 |
| 4 | The line: a hostile driver moves in front of the player, a friendly driver moves away | A test of the car positions | Tests passed 2026-11-30 |
| 5 | A person races with RELODY | The project owner feels the difference | |

What the tests found:

- The speed of another driver follows its performance number (+3C of its car record) in proportion: 2.083 gives the speed 240, 0.81 times that number gives 194, and 1.21 times gives 290. The game sets the number at the start of a race.
- The other drivers have about 4/5 of the speed of the F-1 on a straight. A first pace change of 6 to 8 % did not change the place of the player at the end of a race.
- A race of the test driver on Bay Bridge gave 6 clean passes, 2 passes by another driver and 1 or 2 hits from behind.
- With each driver hostile (-60), the first lap of the test driver needed 3,648 frames. With each driver neutral it needed 3,326.
- A driver that slows on the line is also in the way: with each driver friendly (+60) and a first value of 15 %, the test driver hit more cars. So the value for a friendly driver is 8 % for now, and step 4 is the real answer.
- The lines (step 4): the game has 7 line tables for the 15 drivers, two drivers for each, and one more for the car of the player. A car record has the address of its table (+DD), its place in the table as a byte offset (+E1), and the count of points (+E3). On Bay Bridge the lines are up to 11 to the side of each other. On a Saturn course their averages are from 10 on one side to 5 on the other side.
- The test for the lines measures the frames in which a driver is near in front of the player (2 to 30 along, less than 9 across). Amazon Falls: 2,482 frames with neutral drivers, 3,963 with hostile drivers and the pace only, 5,511 with hostile drivers and the line change, 1,135 with friendly drivers. Bay Bridge: 1,554, 2,504, 3,672 and 1,020.
- On Amazon Falls the hostile driver in front is 2.5 to the side of the player on average with the line change, against 5.0 without it. On Bay Bridge this value does not change, because the arcade lines are near each other at most points.
- The strict lockstep test passes with the pace and the line change on Bay Bridge and on Island.
- In a hidden race of the program with RELODY on, a hostile driver (-50) passed the player again after the player passed it. The program saved the new opinions (`study/pictures/31` shows the menu page).
- Batch 4 of the refining stage (2026-11-30), a race of the test driver on Amazon Falls with the same opinion for each driver. Neutral (0): a driver near in front for 2,482 frames, no line change, place 5. Cold (-30): 4,101 frames, 3.0 to the side against 4.6, 133 line changes, place 8. Friendly (+16): 1,206 frames, 5.3 to the side, 28 line changes, 9 clean passes against 6, place 6. So a cold field costs the test driver three places, and a friendly field makes the passes easier but does not give a place.
- In the first measure of batch 4 a friendly driver lifted directly in front of the test driver: 2 hits from behind, 1 hit by a driver, and place 9. A friendly driver now lifts only when it is 2.5 or more to the side of the player. Its line moves it to the side first.
- A hidden race of the program with each driver at -30 showed the notes: "Driver 2 (Cold) blocks you" 4 seconds after the start, and "Driver 4: a clean pass, +8 (Cold, -22)" after the first pass. The log has a line for each note.

Limits of this version:

- The drivers have no names and no faces: a note names a driver by its number.
- RELODY acts only in a single race of the pack with all courses.
- A contact is two cars nearer than 4.0 along and 1.45 across. The game's own collision code is not read yet.

### The new features together: a test

2026-11-30: a hidden run of the program with the PS2 Cup, the Go Kart, mixed cars for the other drivers, and RELODY on with four hostile or friendly drivers. The test driver raced Island to the end of the time (the slow clock of the Go Kart was on). The program gave the cup its result (place 16), counted 44 RELODY events, saved the cup and the opinions, and ended with no fault (`study/pictures/33`).

A limit that the picture shows: the shadow of a new car is the shadow of the F-1.

### Linked play on the new courses (M10)

Started 2026-11-30. The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | A test with two linked cabinets on a course pack (`tests/games/vr/pack_link_test.cpp`) | It shows which course each cabinet loads | Done 2026-11-30 |
| 2 | The Left and Right cursor of the wheel screen has one position for each course of a pack | The cursor part of the test: each course selected, on the four packs | Tests passed 2026-11-30 |
| 3 | The course vote of a linked race counts the menu entries of the pack, not the three arcade courses | The linked part of the test: the two cabinets race the course that won the vote | Tests passed 2026-11-30 |
| 4 | The pack's native map has the routines of linked play | No interpreter call of linked code in a linked race on a pack | Tests passed 2026-11-30 |
| 5 | A full linked race on a new course, in rain too, and play on a LAN | The project owner plays a linked race | Not started |

Step 1, what the test shows (2026-11-30):

- In a linked race each cabinet sends the data index of its choice (0 to 2, the arcade course that hosts the choice) in byte 10A of its link packet (FC273B). The game counts these as votes in three counters at 5019C2 (FE3FC0). The data index with the most votes wins (FE3EBB), and the game then sets the menu entry from a table of three (FE3F66).
- So a linked race on a pack always loads one of the three arcade courses. With the master's wheel on Alpine and the second wheel at its centre, the two cabinets raced Bay Bridge. The two cabinets had the same course, and each one had the car of the other at the places that the other sent, in each of 600 race frames.
- A linked race on a pack makes 650 to 1,200 calls to the interpreter: the native map of a pack does not have the routines of linked play.

Step 2, the cursor (report 13 of the project owner): on the wheel screen the program changes Left and Right into a cursor, because the game reads the wheel as a place. The cursor had 3 places, for the 3 arcade courses, so a player reached only 3 courses of a pack: entries 7, 10 and 13 of 15. The cursor now has one place for each course of the wheel, at the middle of the band of that course (`menu_steering::pack_wheel` in `src/games/vr/controls.h`). The test taps Right to the last course and Left to the first course: each tap selects the next course, on the packs with 15, 13, 10 and 6 courses on the wheel. The arcade wheel is as before (`vr_profile_test` passes).

Step 3, the vote (`extended/vrtools/arcade/linkvote.py`, for a pack with `link_vote`: the unified pack in its two forms):

- Byte 10A of a link packet is now the menu entry of the choice of a cabinet. The master has one counter for each entry of the set, in the battery RAM of the program at 411F40. The entry with the most votes wins, and the lowest entry wins a tie, as Big Forest does in the arcade game.
- After the vote the master sends the entry that won in its byte 10A. Each other cabinet, and a cabinet that joins the race, takes its menu entry from there, when the host course of that entry is the data index that it has from the master. If not, it takes the arcade course of the data index, as before.
- The change is 7 places of the game code and 348 bytes of routines at 328000. The PS2 pack and the Saturn pack do not have it, so they stay byte for byte as they are.
- The test (`build/bin/vr_pack_link_test PACK ENTRY [ENTRY]`): the two cabinets raced the course that won the vote in each of four races. These were Alpine against the centre of the wheel, Highland against Sand Park, Sand Park two times, and Surfers Road against Amazon Falls. In each race each cabinet had the car of the other at a place that the other sent, in 448 to 602 of 600 race frames.
- A linked race has no direction screen and no weather screen: it is in the normal direction on a dry road, as the arcade game has it. The cars, the championship and RELODY are for a single race.
- A single cabinet is as before: the strict lockstep test passes on the 32 races of the pack with the ROM and on the 28 races of the pack without it, and the car records after 1,200 frames are equal to those of the packs before the vote (`/home/pc/vr-sets/tools/m10-all.sh`, 32 minutes).
- The version of the unified pack is 4, so the program builds a pack of version 3 again. The tag of the battery RAM is the same, so the best times stay.
- Not looked at yet: what the wheel screen shows of the votes of the other cabinets.

Step 4, the native map: the course select of a linked race has four states and six routines that a single cabinet never reaches, and the map of the arcade game does not have them. They are now in the map of a pack (`assets/games/vr/vr_pack_map.txt`). The interpreter calls of a linked race went from about 650 and 1,235 for the two cabinets to 1 for each. The one that stays is a title routine of the ranking pages in the attract mode, which is not linked code: its address changes with the set.

A first check on 2026-11-30, before the milestone started:

- Split screen works with the unified pack in a hidden run (`--split-screen`, key events for the two Start keys). The second player joined, the two cabinets went from the course selection to the grid and to the race, and each of the 4,400 link exchanges had its answer (`study/pictures/32`).
- In linked play the players choose the course with the wheel. The Course row of the menu, the cars, the championship and RELODY are for a single race only.
- Not tested: each new course in linked play, a race in rain, a full race to its end, and play on a LAN.
- A fault that is not from this project: with two cabinets in a hidden run, the program ends with a segmentation fault in the display code at its close. The unchanged upstream program (commit 557d632) does the same with the arcade set. The saves are complete before that point.

### Custom tracks (M11)

Started 2026-11-30. The guide for the player is `docs/CUSTOM-TRACKS.md`. The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | One module that makes a course from plain data: a picture, a ground, walls, a line, checkpoints (`extended/vrtools/coursekit.py`). The 32X courses use it too | The test pack of the 32X courses is byte for byte the same | Done 2026-11-30 |
| 2 | The file format of a custom track and its importer (`extended/vrtools/custom.py`) | A sample track is read, and each fault of a track gives a sentence that says what to change | Done 2026-11-30 |
| 3 | The custom pack: the arcade courses and the tracks of a folder (`pack.custom_pack`, `vrtools build --pack custom --custom FOLDER`) | The pack is built and its tests pass | Tests passed 2026-11-30 |
| 4 | The program builds the custom pack by itself from its tracks folder and offers it on the Courses page | A hidden run builds the pack, and the game starts on it | Tests passed 2026-11-30 |
| 5 | The project owner makes or imports a track of his own | He races on it | Not started |

How it works:

- A track is a folder with a model (`track.obj` with its materials), a line (`line.txt`, or an object `line` in the model) and settings (`track.ini`). The name of a material says what a face is for the cars: road, slow ground, or picture only. The colour of a face is the colour of its material.
- The importer makes the same things as for a course of the 32X ROM: the ground from the road faces, a wall at each edge of the ground, a round line, and checkpoints at parts of the lap. The PS2 course path of the builder then makes the arcade course, with its reverse direction and its rain.
- The custom pack has the three arcade courses and up to 12 tracks. A set has 10 entries or more, so a pack with few tracks has hidden entries, and its wheel has 4 courses or more. The courses are in the copies of the data banks, so the pack is for the program of this project. It has the arcade car only, and it does not need a disc.
- The program looks in the folder `tracks` of its data folder. With a track there, it builds the pack by itself at its start, and again when a file of a track is newer than the pack. The Courses page has a row "Custom tracks" with the state, the progress and the reason of a failure.
- The names of courses can now have each letter and each digit: the select panel got the letters J, Q and X and the digits.

A sample track comes from numbers only (`tools/vr/custom/sample_track.py`): a road of 12 metres over low hills, with trees, three buildings and a ring of mountains (`study/pictures/49` and `50`).

Tests (`/home/pc/vr-sets/tools/m11-tests.sh`, 6 minutes, with two sample tracks of 2,229 and 3,344 metres on the hosts Bay Bridge and Acropolis): the pack test passes, and the strict lockstep test passes on the 12 races of the pack. The test driver completes its laps on the line and 4 units to each side. The other drivers do not stand, but for 76 frames in one race. Three linked races pass, with a vote between the two tracks. The cursor selects each of the 5 courses. In a hidden run the program built the pack from its tracks folder in 3 minutes (`/home/pc/vr-sets/tools/m11-auto.sh`), and it then started on that pack and raced the two tracks.

The two identity gates pass with these changes: the PS2 pack and the Saturn pack are equal to their reference packs in each of their 50 files.

Limits found with the sample:

- The lap must be 2,100 metres or longer. With a lap of 1,810 metres or less, a driver of the arcade game completes its first lap and then drives in small circles near the start line, and its line counter runs ahead. With 2,020 metres or more this does not occur. The cause in the arcade program is not known. The importer refuses a shorter lap.
- A checkpoint must be 560 metres or more from the start line, in each direction: the builder does not keep a gate that is nearer. So a lap below 3,000 metres gets one checkpoint in its middle.
- The host course Big Forest gives a wrong view at the start of the race. The guide says not to use it. Bay Bridge and Acropolis are correct.
- Two tracks on one host course are in two copies of one data bank, and they got the same header address. A new course now does not take the header address of an earlier course (`ps2entry.convert_ps2_course`, `avoid`).
- The hidden entries of the pack must copy the last track. The program finds the end of the wheel at the first course name that comes two times.

### The 32X version (M13): sources

Not started. A first look on 2026-11-30:

- The ROM `Virtua Racing Deluxe (Japan).32x` has 3 MB and no course names or car names as text.
- A public disassembly of the 32X game is at https://github.com/matiaszanolli/sega-vr-disasm (1,986 files, with analysis notes). No person of this project checked its notes.
- Its note `analysis/TRACK_DATA_FORMAT.md` describes the road surface data: a grid of cells with a table for each course. Its notes on the 3D engine describe the structures in RAM (a vertex of 32 bytes, a polygon record of 20 bytes), not the stored models.
- So the reader needs its own study of the stored models of the cars and the courses.

The model format, decoded from the ROM itself on 2026-11-30 (`tools/vr/study/model32x.py` reads and draws a model):

- The SH2 processors see the ROM at 22000000, and the ROM has tables of pointers of that form.
- A model starts with the count of its points (two times), then the points: x, y and z as 16-bit numbers. A unit is about 1 mm.
- Then the faces follow as records, to an end word. A record has a flag word, a colour word, and 1 to 4 point numbers.
- A face is new with all its points, or it starts from an edge of the face before. The rule is the rule of the arcade polygon format, with point numbers in place of coordinates.
- The high byte of the colour word is a palette entry. Some records have three more words, which look like pairs of palette entries for a dither pattern.
- The reader stops exactly at the end word of each of the 8 models that it knows.

The models found (`study/pictures/34` shows the three cars):

| ROM offset | Model | Points | Faces |
| --- | --- | --- | --- |
| 2BDAE2 | The Formula, with its wheels | 281 | 201 |
| 2BEA72 | The Stock car, with its wheels | 212 | 188 |
| 2BF70C | The Prototype, with its wheels | 234 | 181 |
| 2B5FF2, 2B7106, 2B911E | Menu scenes: a car on a logo, a car on a turntable | 336 to 752 | 233 to 354 |
| 2BA9EC, 2BC8F0 | Menu scenes: a trophy, a game pad | 555 and 281 | 348 and 224 |

The palettes: the ROM has seven tables of 256 colour words at 03A020 and from 03A238. With the first one the three cars show in their red and white colours (`study/pictures/35`). The models have their shades in the palette entries.

The steps, each with its gate:

| Step | Work | Gate | State |
| --- | --- | --- | --- |
| 1 | The model format and the palette | A drawing of each car from the ROM | Done 2026-11-30 |
| 2 | The Stock car in the unified pack: a reader in the builder (`extended/vrtools/deluxe32x.py`), and a ninth car in the car directory | The Stock car races in the game, and the strict lockstep test passes | Tests passed 2026-11-30 |
| 3 | The program finds the 32X ROM in the ROM folder and gives it to the builder | A unified pack from before the ROM is built again | Tests passed 2026-11-30 |
| 4 | The Prototype of the 32X version as a tenth car | It races in the game | Tests passed 2026-11-30 |
| 5 | The courses Highland and Sand Park: their models and their road data | Each course races in the game | A first version of each course races in the unified pack, tests passed 2026-11-30 |
| 6 | The two courses from the real game data of the ROM: the road polygons with their heights and surface types, the timing lines, the racing line | The faults D1 to D5 of the first drive are gone, in a drive of the project owner | Passed: his second drive, 2026-12-01: "done, and much better". The faults D1 to D5 are gone. Two new faults, D6 and D7 |

Results of steps 2 and 3:

- The reader splits a car model into its connected parts. A part with tyre faces only is a wheel, and a flat part beside a wheel is its hub cap. The wheels of the 32X Formula are at the places of the wheel table of the arcade F-1 (0.75 and 0.70 against 0.74 and 0.68), which confirms the scale and the frame.
- The 32X Formula is the arcade car again and is left out. The Stock car has 110 body faces. Its wheels are 0.28 and 0.30 in radius. It races on Bay Bridge in a hidden run of the program (`study/pictures/36`), and the test driver needs 3,124 frames for the second lap. Its handling values are estimates: top speed 0.90 of the arcade car, engine force 0.82, grip -10, brake share 0.85.
- The builder takes the ROM from the option `--deluxe` or from the variable `VR_DELUXE_ROM`. Without the ROM the pack has 8 cars, as before.
- The program looks for a file of 3 MB with the ending `.32x` in the ROM folder. The version file of the unified pack records that the build had the ROM. A pack from before the ROM is built again with no question.
- Step 4: the handling tables now have room for 12 cars (323000 to 327000). The car code block is at 327000. The directory block has room for 10 cars.
- The tenth car is the Prototype of the 32X version. Its name is PROTOTYPE 32X, because the PS2 disc has a Prototype too. It shows on the grid (`study/pictures/37`). The test driver needs 2,992 frames for its second lap on Bay Bridge. The strict lockstep test passes with it.

A scan of the ROM finds 426 models in this format, with 13,500 faces in all. Four of the largest are small models of whole courses, for the course select screen. About 300 smaller models from 240000 to 2B0000 are the pieces of the courses and their scenery.

The courses, 2026-11-30: the ROM has a grid of 32 by 32 pointers for each of its five courses. The grids are at 15C000, 15D000, 15E000, 15F000 and 161000. A used cell points at one model in the car model format, with its points in world coordinates. This model is the ground and the road of that cell. The models of a grid together are the whole course, with 5,000 to 6,600 faces. The picture `study/pictures/39` shows the five courses from above. The shapes of the first three are Big Forest, Bay Bridge and Acropolis. Each course has its own palette: the tables from 03A238, in the order of the grids. With its palette, the fourth course is green with a lake and the fifth is sand. So the fourth is Highland and the fifth is Sand Park. A unit of a course is larger than a unit of a car: Bay Bridge is 54,000 units long, and about 1,270 in the units of the arcade game.

In a piece of a course, the second word of the model is not the point count again. It is a smaller number, and its meaning is not known.

Windows, 2026-11-30: the Windows builder and the Windows package compile with the M13 code, also with the two courses and the set of 15 entries. They are not run yet.

Step 5, Sand Park, 2026-11-30 (`study/pictures/40` and `41`):

- The frame and the scale: the centre lines of the 32X Big Forest and Acropolis fit the arcade racing lines with a scale of 1/31.98 and 1/32.16, no mirror, and a rotation below 1 degree. So a 32X course uses the arcade frame, with 32 units for one arcade unit. The start straight goes along +z in both courses.
- The ROM has no plain list of points for the driving line. `deluxe32x.course_source` makes the line from the tarmac faces: a follower goes along the road and stays in the middle of it. It uses the road height, so a bridge is not a part of the road below it.
- The source gives the course in the shape of a PS2 course, so the PS2 course path of the builder converts it with no change: the ground with tarmac and verge, the line, the scenery faces with a small atlas of the palette, and a sky.
- A 32X course is larger than the room around the start of its host course, so it has its own place on the arcade map: its middle is at the middle of the map. The arcade map is 2,048 units wide, and Sand Park is 1,640 by 1,603.
- The test pack `deluxe-test` is the PS2 pack with Sand Park in the place of Island (`/home/pc/vr-sets/tools/m13-pack.sh`, 5 minutes). Sand Park has a lap of 5,592 units, 547 road points and 11,456 scenery records.
- Tests: the strict lockstep test passes on Sand Park in both directions. The test driver completes a lap in 5,588 frames. Pictures of a hidden race show the grid, the dunes and the course name.

What is a guess in this first version of Sand Park, because the ROM data for it are not read yet:

- The start place: the middle of the longest straight along z. The race direction is +z there.
- The checkpoints: two gates, at one third and at two thirds of the lap.
- The route at the one fork of the course: the follower takes the straighter road.
- The sky: a plain blue.
- No walls: a car can leave the road at each place.
- The course map of the race display is too large and partly out of its place.

Highland, 2026-11-30 (`study/pictures/42` and `43`):

- The follower cannot find the line of Highland by itself: the course has a pit lane beside its start straight, side roads, and a figure-eight shape with a bridge. So Highland has 53 guide points along its route (`deluxe32x.GUIDES`), read by eye from a picture. The code moves each point to the middle of the road at the road height there.
- The first guide point is at the yellow line across the start straight, so the start of Highland is not a guess. The race direction is +z there, as on the other courses.
- In the test pack Highland is in the place of Mountain. It has a lap of 3,791 units, 358 road points and 11,468 scenery records.
- Tests: the strict lockstep test passes in both directions. The test driver completes a lap in 4,622 frames, with slides in some corners. Pictures of a hidden race show the grid, the trees, the buildings and the course name.
- The trees, the buildings and the signs of a 32X course are a part of its ground models, so they are in the game with no more work.

The two courses in the unified pack, 2026-11-30 (`study/pictures/44`):

- The unified pack now has 15 entries in each form. With the 32X ROM, Highland is entry 13 and Sand Park is entry 14, and the wheel has 15 courses. Without the ROM the two last entries are hidden copies, and the wheel has 13. The battery RAM has one layout for the two forms, so the best times stay when the player adds the ROM later.
- The version of the unified pack is 3. The program builds an older unified pack again with no question.
- A fault for later: the set with 15 entries has a new tag in the battery RAM, so the game starts new best-time tables when the program builds version 3 over version 2. The tables of entries 0 to 12 have the same places in the two versions. For the test folder of the project owner the best times moved by hand: the tag changed in the save file, and the tables of entries 13 and 14 came from a new save. The game kept his records after that (checked in a copy folder). The program does not do this move by itself.
- Highland is in data bank 5 with Mountain. Sand Park is in data bank 7, below the second room of the storm data, which now starts at 180000 of that bank.
- The championship has a 32X Cup (Highland, Sand Park) when the pack has the two courses. The Grand Championship has each course of the pack: 15 races with the ROM, 13 without it.
- The set stage of the builder stopped four times with 15 entries. Each cause is corrected in the builder:

| Stop | Cause | Correction |
| --- | --- | --- |
| The run for the reverse spawn lists of the arcade courses was not erased | With two more select pictures, one picture took that run of the program ROM | The pictures stay out of that run, and out of the fixed blocks of the second megabyte (`tencourse.ten_course_set`) |
| Two course headers at one address in two banks | Bank 5 is a copy of bank 2 with the same free runs. The reverse data of Mountain got the address of the header of Metropolis | A reverse blob does not start at a header address in use (`blob.place_blob`, `avoid`) |
| The ranking code did not fit its layout | An attract group has 16 bytes, and Bay Bridge now has 16 ranking ids on its page | A set of more than 13 entries has groups of 32 bytes (`ranking.group_bytes`) |
| The storm data found bytes of Sand Park in their room | Sand Park and the second room of the storm data were at the same place of bank 7 | The second room starts at 180000 (`carrier.COURSE_DATA_MORE`) |

- The two identity gates pass with the corrections: the PS2 pack and the Saturn pack from this tree are equal to their reference packs, in each of their 50 files (`/home/pc/vr-sets/tools/m6-gates.sh`).
- Each correction has an effect only in a set of more than 13 entries, or only where the build stopped before. The second room of the storm data is the one change that can move bytes in the mixed pack. The mixed pack is not built again with it.
- Tests of the pack with 15 courses (`/home/pc/vr-sets/tools/m13-tests.sh`, 10 minutes): the pack test passes. The strict lockstep test passes on 32 races: each course in the normal direction on a dry road and in reverse in rain, and the two mixed answers. On 27 of the 28 races of the pack before, the car records after 1,200 frames are equal to those of the pack with 13 entries. On Mountain in reverse only the address of the line table of each car differs, because the reverse data of Mountain are at a new address.
- Tests of the form without the ROM (`NAME=unified13 DELUXE= /home/pc/vr-sets/tools/m13-unified.sh`, 50 minutes with the conversions): the pack test passes, and the strict lockstep test passes on 28 races. The car records of the 28 races are equal to those of the pack with 13 entries. The wheel ends at Beltway, and the pack has 8 cars.
- The select screens show the two courses with their panels, their names and their pictures (`study/pictures/45`).
- In the program: the two courses load from the unified pack, with the Stock car on the grid. The program raced a 32X Cup by itself, hidden, with the Prototype of the 32X version: 13th on Highland and 10th on Sand Park, 1 point, 11th in the cup. The cup result is in the settings. The battery RAM file of the program has the ranking tables of entries 10 to 14.
- In the two races of that cup the time ended before the finish. The test driver is slow, and the checkpoints of the two courses are guesses, so this does not show that the time limit is too short. The drive of the project owner decides if the two courses need a time factor (`Ps2Plan.time_factor`).

The first drive of the project owner on the two courses, 2026-11-30. His words: "it is clear that these two tracks are work in progress". He plans to clone a recompilation of the 32X game, which can give the real road data. No code changed for these reports, and none of them is reproduced in a test yet. The test driver stays on the line of the course, so it does not find a fault beside the line.

| No. | Course | Report (his words, shortened) | Probable cause in this version, not proved |
| --- | --- | --- | --- |
| D1 | Highland | At a spot in the first 90 degree turn "the car goes below the track and the game takes several seconds to reset" | A hole or a wrong height in the collision ground there. The collision ground comes from the ground faces of the ROM, with the tarmac found by its palette entries. |
| D2 | Highland | "the turn at the church makes several ai cars spin out of control around their own axis" | The lines of the other drivers there. Each of the 8 lines is the one line of the course moved to the side, and Highland has guide points read by eye. |
| D3 | Sand Park | "taking the right hand turn at the start of the race makes you fall below the track" | As D1. This turn is also near the one fork of the course, where the route is a guess. |
| D4 | Both | "several instances of asphalt that the game treats me as off-track and will reduce my speed" | The road kind of a face comes from its palette entry: entries 5 to 15 are tarmac, each other entry is verge. Some asphalt faces can have another entry. |
| D5 | Sand Park | "an ai car stuck in place" (in rain, at the right side of the road in his picture) | Not known. A driver that leaves the road has no wall to stop it and no road data to come back to. |
| D6 | Highland | Second drive, 2026-12-01: "this grass divider that is incorrectly tagged as a hard barrier/wall; sliding on it makes the car crash as if hitting a wall" (his picture: the green strip between the road and the lane beside it) | Confirmed by the code: a lane outside the ground made a wall at each edge of its grass. Corrected 2026-12-01 (`deluxe32x._near_lanes`): the grass and sand of a lane join the ground when each polygon of the lane is within 60 metres of the racing line. On Highland 56 grass polygons join, and 20 wall pieces (about 40 metres) on the divider go away. The road of the lane stays out: a first version with the whole lane gave the other drivers 1,500 frames of fast turns on Highland, not 107, because the builder makes their lines from the width of the road band. Test on the small 32X pack, with the test driver in the middle and 6 units to each side: Highland 114, 113 and 111 frames of fast turns (before: 107, 108, 108), Sand Park no change. The other route of the fork of Sand Park goes farther than 60 metres, so it stays out. The pack with all courses, built again: Highland 114 and Sand Park 49 frames of fast turns, the other 13 courses with the same data, and a linked race on Highland and Sand Park passes. His try-it folder has this pack. His drive, 2026-12-01: "this grass divider on my right-hand side is still a hard barrier" (his picture: Highland, lap 2 at 0'31"). The pack that he drove has the change (its Highland data is the same as the D6 pack). The cause: the first change joined only the grass of the lane. The lane's road stayed out of the ground, so a wall stood where the grass met it. A car that slid over the grass crashed there. Second change, 2026-12-01 (`deluxe32x.course_source`): the lane's road joins the ground too, as a verge that slows the car as grass does. So no wall stands between the grass and the lane. As a verge, the lane does not widen the road band, so the lines of the other drivers do not change. On Highland this removes the walls at 0.48 to 0.50 of the lap, 5 to 10 units from the racing line (his place), and at the pit lane near the start. Tests: the small 32X pack, test driver in the middle and 6 units to each side: Highland 106, 106 and 107 frames of fast turns (before: 114, 111 and 113). The pack with all courses (version 8): only Highland and Sand Park change. The 32 races drive the same, and the strict lockstep test on Highland passes. His play folder has this pack. Open: his drive His drive of 2026-12-02: "divider issue fixed". Done. Fixed: his word of 2026-12-02, "i've driven on it before and it is now fixed". Done |
| D7 | Highland | Second drive, 2026-12-01: "floating turn signs" (his picture: three signs on poles in the air above the hills). He saw the same on Acropolis (report 19). | Reproduced and corrected 2026-12-01, with his pictures of the place (0'26" and 0'28" of the lap). The signs float only with Menu > Display > Draw distance: Extended, the default. The extended draw distance of the runtime draws the breakable boards (handler FFCC7D, the records from 407900) from their saved poses in the cells that the arcade game does not show. A Highland race has the board records of its host course, Bay Bridge, at the Bay Bridge positions, but not active (bit 31 of the first word is 0). The arcade game does not draw them. Correction (`src/games/vr/gameplay.cpp`): the extended draw distance skips a board record that is not active, as it does for the far cars. A recorded lap shows no floating signs, and the arrow boards of the 32X picture stay. Test switch: `VR_LOG_BOARDS=N` in `vr_course_choice_test` lists the board records on race frame N. His drive, 2026-12-01: "no floaters". Done |

His picture of D5 also shows the race map of Sand Park, too large and partly out of its place, as noted above.

The game data of the 32X game, found 2026-11-30. The project owner cloned two public projects for the 32X game: a disassembly (`sega-vr-disasm`) and a renderer on an emulator (`VirtuaRacingDeluxeEnhanced`). Both are for the USA ROM. A study of their code gave the tables below, and each offset is for the Japan ROM that this project reads. The first block is checked on the ROM by this project. The other blocks are not checked yet.

Checked on the Japan ROM (the cells of each course read with no error):

- The road data of the game logic. A table at 7692 has two pointers for each of the five courses: a grid and its data. The grids are at 14C000, 14E000, 150000, 154000 and 158000, and the data at 170000, 188000, 1A0000, 1B8000 and 1D0000. Highland has a second layer for its bridge (grid 156000, data 1C4110).
- A grid has 64 by 64 words, and a cell is 512 world units. The rows go the other way than the rows of the model grids: each road cell is inside a model cell only with the rows reversed (95 of 95 for Highland, 192 of 194 for Sand Park).
- A cell is a count and then polygons of 28 bytes: four edges, a height plane, a surface type, flags, a road direction and a road section number. Highland has 1,747 polygons and 228 sections. Sand Park has 2,993 polygons and 240 sections.
- The surface types: 1, 4 and 13 are road, and 2, 3 and 8 slow the car. Sand Park has 1,382 polygons of type 1 and 1,366 of type 8, so type 8 is sand. A place with no polygon is a wall for the car.
- Two bits of the surface byte are timing lines: the start and finish line and two split lines. Each course has the three.

From the study, not checked yet:

- The height of a polygon is a plane: three words, with a result in 1/16 of a world unit.
- The driving lines: a table at 19A04 has five pointers for each course. They give the centre point of each road section, a map from the sections of a pit lane or a fork to the main sections, and the lines of the computer drivers as records of x, z and a speed. Highland has 5 lines of 205 records, and Sand Park has 3 lines of 200.
- The fork of Sand Park and the pit lanes are polygons with a flag and their own section numbers (198 to 239 on Sand Park), with a line of their own.
- The start grids: a table at 1402BA gives, for each car and each course, 16 records of x, height, z and heading.
- The values of the three cars: three blocks of 48 bytes from 19824, with 7 gear ratios, a drag scale, a traction limit and a brake limit. Which block is the Formula, the Stock car or the Prototype is not stated.
- Not found: a time limit, the time that a checkpoint adds, and the course names.

So the faults D1 to D5 have a known way to a correction: make the collision ground, the road kinds, the checkpoints and the line of the two courses from these tables, in place of the guesses. This is step 6.

Step 6, the two courses from the real data, 2026-11-30 (`study/pictures/46` to `48`):

- The reader (`deluxe32x.road_polygons`). The edge rules and the height rule are from the game code (the routines at 748C and 75C8 of the USA ROM). A polygon has 3 to 8 corners in its cell. A unit of the game logic is two model units, and a height unit of a polygon is 1/8 of a model unit. Check: 796 of the 797 road polygons of Highland and 1,409 of the 1,410 of Sand Park have their middle on the tarmac of the ground models, at the same height (the median difference is 0.5 and 0.2 model units). So the reader is right, and the tarmac that the first version found by its palette entries was right too.
- The cause of the faults of the first version was a different one. Its ground for the cars was each face of the ground models, with the hills, the trees and the buildings. Its line came from a road follower or from guide points. Its checkpoints and its start were guesses, and it had no walls.
- The ground for the cars is now the road polygons of the main route, with their heights. Types 1, 4 and 13 are tarmac, and types 2, 3 and 8 are verge. A pit lane and the other route of a fork are not in the ground, because the arcade game has one road. A second route stays in the ground where the racing line of the game goes over it: Highland has such a lane beside its long straight.
- Walls: in the 32X game a car cannot go where no polygon is. So a wall now stands at each edge of the ground (1,090 pieces on Highland, 1,004 on Sand Park). A wall closes the mouth of each pit lane and of the fork of Sand Park.
- The line is the racing line of the game (`deluxe32x.racing_line`, one point for each of the 203 or 198 main sections), from the start and finish line of the game. The centres of the road sections are not a line to drive: where a pit lane joins, a centre is in the middle of the two roads, and the other drivers turned fast about their own axis there. The line is made round (each point is the mean of 26 units of line), because a curve through points that are 25 units apart turns up to 12 degrees for each unit in a tight corner. It now turns 4.3 degrees at most, and each point of it is on the tarmac.
- The checkpoints are the two split lines of the game: sections 46 and 124 of Highland, and 65 and 135 of Sand Park.
- Highland has a lap of 3,611 units and 354 road points. Sand Park has 5,484 units and 545 road points.
- Tests, in the test pack: the strict lockstep test passes on both courses in both directions. The test driver now has a side offset (`VR_PILOT_SIDE`), and the test reports the frames that the car stands, the height range of the car, and the frames that the other drivers stand or turn fast. The test driver completes its lap on the line and 4 units to each side of it, in 4,078 frames on Highland (4,622 before) and 5,304 on Sand Park (5,588 before).
- The measure for the fault D2 (the other drivers turn more than 7 degrees in a frame): Sand Park had 5,276 such frames in a race of the first version, and has 49 now. Highland had 855, and has 107. Mountain, as a reference, has 9. No driver stood in these races.
- In the unified pack (version 5, `/home/pc/vr-sets/tools/m13-step6.sh`): the strict lockstep test passes on the 32 races, three linked races pass, and the two drives give the same numbers as in the test pack. The car records of the races on the other 13 courses are equal to those of the pack before, but for Mountain in reverse: its data are in the same bank as Highland and have a new address.
- Not proved by a test: the faults D1, D3 and D4. The test driver stays near the line, and the places of the faults were beside it or in a pit lane. The drive of the project owner is the gate.
- Not used yet from the ROM: the start grid in two rows (his report 14), the other lines of the computer drivers, the speed of each line point, and the values of the cars. The fork of Sand Park and the pit lanes are closed.


Not known yet for a course: its exact scale, its scenery objects, the road data for the physics, the lines of the other drivers, the start places and the checkpoints. Not known for the cars: the real handling values.

## Stretch goals from the project owner (2026-11-30, not for now)

The project owner gave this list on 2026-11-30 and said: "none of that is for now". No work starts on these before he says so.

| Goal | His words | What exists today |
| --- | --- | --- |
| More opponents | "edit how many opponents on track (to add up to 40)" | Study done 2026-12-02 (his word: "Do the study now"): `docs/STUDY-MORE-CARS.md`. Possible: the arcade keeps the count in RAM (501114), the car block can move to free work RAM, and about 12 tables and our own code need a change. About 1 to 2 weeks. His answer of 2026-12-02: one cabinet only (a linked race keeps 16 cars), a setting from 16 to 40 cars, and a cup table with the top 16 and the player's row. Step 1 done 2026-12-02 (his word "Yes, start step 1"): room for 40 cars in the unified and custom packs (`morecars.py`), tests in the study. Step 2 done 2026-12-02: the Cars row (16 to 40, a race of one cabinet). Step 3 done 2026-12-02: the tables of 16 cars (records, start places, start order, pass sound, driver bit), and the program applies the Cars row after the boot. Step 4 done 2026-12-02: our own code (standings, championship, cup table, RELODY, names) for up to 40 drivers, and the end screen of a race for a place of 20 or more. A cup of 40 cars runs to its end. Next: step 5, the tests on each course, and his drive |
| Full racing rules | "full racing rules (yellow flags, etc)", and on 2026-12-02: "one of the stretch goals is to optionaly run add rules and shit like yellow flags etc." | Nothing. The rules are optional: a setting turns them on, and the arcade race stays as it is when it is off. |
| Championship saves | "champioship saves (points, relody, team etc stays when you choose to resume)" | Done 2026-12-03 (his overnight order: "champioship saves i can resume"). The Championship page of a running cup has **Save and stop**: the cup with its points and places, the RELODY opinions and the car go to one of 5 save places (settings keys `championship_save_1` to `_5`), and the player can race freely or start another cup. With no cup running, the page lists each saved cup as **Resume: NAME** (the race, the player's place and the car), and **Delete a saved cup** opens a page to delete one. A resume puts back the cup, the car and the opinions of the save (the opinions of now are replaced), and frees the save place. A cup whose courses are not in the course set of now says so and does not resume. There are no teams in the game. Tests: `vr_championship_test` (the save line and back), and in the program through the menu keys: Save and stop, Resume (cup, car and opinions back) and Delete |
| Names for the opponents | "names for the opponents that'll appear in..." (the message ends there) | The drivers are "Driver 2" to "Driver 16". His later answer is report 7 below. |
| On-screen timings | "on-screen timings" | The arcade lap time and total time only. See reports 7 and 7.1 below. |
| Custom cockpits | His question of 2026-12-02: "do we have \"custom cockpits for the other cars\" as a stretch goal?" | Part 1 done 2026-12-03 (his answers in docs/STUDY-COCKPITS.md): the 4 PS2 cars have the cockpit model of the disc, with the camera, the arcade steering wheel, the hands and the needle moved to the car's places. The F-1 70'S shows its front wheels (his report of that day). Unified pack 15, custom pack 10. Tests: strict lockstep 32/32 with the Coupe and with the F-1 70'S in the cockpit view, car hashes of 32 races equal to pack 14, pictures in /home/pc/vr-sets/logs/cockpit. Not tested with a picture: the cockpit after a crash (no damage in the test races). Part 2, after his drive: the 4 Saturn cars and the 2 32X cars (game data first, else a cockpit from the body). |

## The refining stage (from 2026-11-30)

The project owner decided on 2026-11-30: refine first, and M12 (RELODY level 2) after it. His reports are in the two tables below and in the M13 section (D1 to D5). The order of the work, by what breaks play first:

| Batch | Reports | State |
| --- | --- | --- |
| 1. Faults in a race | 1 (car change), 2.1 (manual transmission), 13 (course wheel), 15 (second start arch) | 1, 2.1 and 13 corrected. 15 is a known limit of the upstream builder |
| 2. The two 32X courses | D1 to D7 | His second drive, 2026-12-01: "done, and much better". D1 to D5 are gone. D7 (floating signs) done, his drive of 2026-12-01. D6 (a grass divider was a wall) is fixed: his word of 2026-12-02. He also said: "there are spots where the in track/out track are iffy, but that's on every track" |
| 3. Championship rules | 2 (next race by itself), 2.2 (random weather), 2.3 (DNF), 5 and 9 (time limits and timer), 11 (race length) | First versions, 2026-11-30. His play of a cup, 2026-12-01: "done, and works" |
| 4. RELODY in the race | 3 and 10 (RELODY visible and stronger) | First versions, 2026-11-30. His race with RELODY on, 2026-12-01: "done, and works" |
| 4b. Names and standings | 7 and 7.1 (names and gaps of the drivers), 2.4 and 2.5 (the screens after a race and after a cup), 3 (the RELODY notes as a part of the screen of the game) | Study done 2026-12-01: `docs/STUDY-4B.md`. First versions of all five reports, 2026-12-01 and 2026-12-02: 7 (the list in the race), 7.1 (the battle line), 2.4 (the cup table on the RESULT screen), 2.5 (the podium for the top three of a cup) and 3 (the RELODY notes and marks in the game font, and one fixed list of names). His drive, 2026-12-03: "they all look and behave properly". Done |
| 5. Pictures | 4 (wheels of the other cars), 16 (cockpit views), 18 and 19 (a billboard and a sign on Acropolis, both done), 20 (the background art of the Saturn and PS2 courses, fixed 2026-12-02), the car below the road on Beltway, the frame time in rain (corrected 2026-12-01) | 16 corrected 2026-12-01 (a clean cockpit view for the other cars). The others not started. Low priority, his word of 2026-12-01: "smaller priority since it is graphics glitch only" (the wheels and the cockpit views) His drive of 2026-12-02: Beltway in rain has "stable fps". Report 4 done, his word of 2026-12-03. |
| 6. Starts and levels | 14 (grid in two rows), 6 (same car for all), 13.1 (jingle by level), 12 (pit stop on Bay Bridge) | 14 and 13.1 corrected 2026-12-01 (a grid in pairs, the jingle by level). 6 done in batch 9. 12 done 2026-12-01: a pit stop on Bay Bridge, and a pit lane for a custom track. His drive, 2026-12-03: "all work properly". Done |
| 6b. Split screen | 21 (a crash when player 2 leaves) | Corrected 2026-12-01 (report 21). His test, 2026-12-01: no crash. Done |
| 7. For other people | 8 (README and pull requests) | The README has clips and pictures. Sent 2026-11-30 with his word: two pull requests and two hello messages (`docs/PULL-REQUESTS.md`, "What went out"). The answers of the two authors are open |
| 7b. The first release | His word of 2026-12-01: "do the first release" | Published 2026-12-01 as a pre-release: [vr-complete-v0.1.0](https://github.com/brunodpoliveira/vr-complete/releases/tag/vr-complete-v0.1.0), with the Windows and Linux packages and the real circuits. Both packaged builders built the 32X test pack (the same 50 files), and both programs raced Highland. `docs/RELEASE.md` has the steps. Release 0.1.1: [vr-complete-v0.1.1](https://github.com/brunodpoliveira/vr-complete/releases/tag/vr-complete-v0.1.1). His word: "Release 0.1.1 after pr". It has pack version 8: the upstream merge, the pit stops, the rain speed, the D6 verges, and reports 18 and 19. The package tests passed. The packaged Linux program built the Saturn, PS2 and full packs from the discs. The full pack is the same as the version 8 reference. The test does not compare `m1comm.zip`, because its ROM folder has none |
| 7c. A release for everyone | His word of 2026-12-02: "a binary release for the \"normies\" to use this game to be added to the docket", and before he slept: "do a release for the normies" | Published 2026-12-02 as a normal release (not a pre-release): [vr-complete-v0.2.0](https://github.com/brunodpoliveira/vr-complete/releases/tag/vr-complete-v0.2.0), with the Windows and Linux packages and the real circuits. For a new player: a START HERE guide in each package, the first start asks for the ROM files, the discs and the 32X ROM, a bar in the window shows the build, and Menu > Courses says what is missing. It has pack version 12 (custom 8): batch 4b, reports 3, 4, 7, 16, 20, 24, 26, 27 and 28. Tests: no game data in the packages, both packaged builders built the same 32X test pack (50 members), both programs raced Highland, and the packaged Linux program built the Saturn, PS2 and full packs from the discs. The full pack is the same as the reference `r20-a`, with the same 11 background pictures. Not done: an installer, a Steam Deck test, a test on real Windows (Wine only) Release 0.3.0, his overnight order of 2026-12-03 ("new release"): [vr-complete-v0.3.0](https://github.com/brunodpoliveira/vr-complete/releases/tag/vr-complete-v0.3.0), a normal release, version string "vr-complete-v0.3.0 2312ad0". It has races of 16 to 40 cars, RELODY level 2 as the default with the top-7 rule and the tempers, the colours of the other cars, and the upstream merges. The first package build had no builder in the Windows package: the upstream merge took three lines out of `tools/win/package.sh` (commit 64c57dc restores them). Tests: no game data in the packages, both packaged builders built the same 32X test pack (50 members), and both programs raced Highland |
| 8. Custom tracks | 22 (custom tracks in the pack with all courses), 23 (the other cars in the custom pack), 24 (a pit lane and a fork) | 22 and 23: first versions with tests, 2026-12-01 (the custom pack gets the cars, a Custom Cup and RELODY). 24: first version with tests, 2026-12-02 (a fork for the player, and a pit lane on each real circuit) |
| 9. The other drivers | 6 (the same car as the player for all, and if possible the same performance) | First version with a test, 2026-12-01. His race, 2026-12-01: works. Stretch goal: the other cars in distinct colours. First version with tests, 2026-12-02 (branch vr-car-colours, see "The other cars in distinct colours" below). His drive, 2026-12-03: "all work properly". Done |

### The other cars in distinct colours (batch 9, stretch goal)

The study of 2026-12-02. How the arcade gives each F-1 its colours (read from the program ROM):

- The car table at FCD395 has five model pointers for each of the 16 cars. Two cars share one set of pointers. Cars 13 to 15 share one set. So the 15 other cars have 7 schemes: red and black, white with red, blue with yellow, and others.
- Each scheme is a row of object records (2E0BF0, 2E0C20, 2E0C50, 2E0C80, 2E0CB0, 2E0CE0, 2E0D10). A record has a polygon ROM word address, a colour table address and a count.
- Five of the seven rows point to copies of one polygon object (109 records, with the same points and flags). Two rows have a variant of 111 records. Each copy has its own block of colour table entries, one entry for each face (75 or 77 entries).
- A polygon record has no colour address. It has only a flag for "go to the next entry". The first entry is the colour table address of the object record. So one polygon object can get other colours from another colour table address. The arcade does not use this. It copies the object.
- The 8 colours of the player car (the table at FCD195) are rows of the same kind (from 2E0D40).

The cars of a pack (pack `r20-a`): each car of the directory has two objects for another driver, one for the middle distance and one for far away. Each object has its own block of colour entries. All 10 cars have red paint in 4 to 10 shades. Some cars also have yellow parts (F-160, GTP) or white parts.

The options:

1. In the builder, as the arcade does it. For each car and each scheme, the builder writes a second block of colour entries and a row of records for it. For 15 schemes and 10 cars, this is about 5,000 colour entries. An object has 6 to 28 entries, and each car has two objects. Below program offset E0000 only 3,847 colour entries are free (the largest run is 3,452 entries, from 9E334). The car directory has 320 free bytes, but 150 rows need 14,400 bytes. So this option needs fewer schemes, a new block, a new entry field and a new build of each pack.
2. In the runtime. The renderer lets the game code change the colour pen of each face of an object (`object_effects::material`). The runtime already uses this for the colour of the standalone F-1 models. For a car of the directory that another driver drives, a map from pen to pen changes the red paint and the white parts to the colours of a scheme. The game data and the race do not change. Each pack that has cars for other drivers gets the colours with no new build.

The choice: option 2. It is smaller, it needs no new pack, and it keeps the last free colour entries for other work. Choices made with no person to ask:

- 15 schemes, one for each other car. The arcade has 7. With 15 schemes, the player can tell each car from all the other cars. The schemes (`LIVERY_SCHEMES` in `src/games/vr/gameplay.cpp`): blue, yellow, green, white with red parts, orange, light blue, pink, black with yellow parts, blue with yellow parts, purple, white with blue parts, green with yellow parts, cyan, white with green parts, dark blue.
- The car record (0 to 15) gives the scheme. The player car keeps its own paint. The car in record 0 gets the scheme of the player record. So no other car has the paint of the player car.
- The paint is each red pen of the polygon palette: a hue of at most about 25 degrees from red, a saturation of 0.5 or more and a brightness of 0.1 or more. The white parts are the pens with a saturation below 0.12 and a brightness of 0.8 or more. Black, grey, yellow and the other colours do not change. Each changed pen becomes the nearest pen of the palette to the scheme colour at the brightness of the source pen. So the shades of the paint stay.
- The runtime reads the palette from the program ROM (2EC980), not from the palette RAM. The rain and a fade change the palette RAM.
- The schemes apply with Other cars: Your car and with Other cars: Mixed. With Mixed, two drivers with the same car have different schemes (their records are 11 apart in a pack with 10 cars). The arcade F-1 cars of Mixed keep the arcade schemes. With Other cars: F-1 (the default), nothing changes.
- Only the drawing in the race changes (the game phases 12 and 14). The code that hides the arcade wheels for these cars has the same limit.
- The markers of the other cars on the course map of the HUD also get the colours of their schemes. The game draws a marker with the car record as its owner. This shows which marker is which car, so it stays.

Tests (2026-12-02):

- `vr_gameplay_test` passes. Its new part `rival_liveries` checks the schemes on a test palette: scheme 0 changes no pen, each other scheme changes the red pens, black, grey, yellow and orange do not change, and the 15 schemes are all different. It also checks that each record gets a different scheme and that only the player car keeps its own paint.
- The M13 tests on the pack `r20-a` with the binaries of this branch (`/home/pc/vr-sets/tools/m13-tests-colours.sh`, 4 minutes): the pack test passes. The car hashes of the 32 races are the same as in `m13-drive-r20-a.log`. The strict lockstep test passes on the 32 races with 0 interpreter calls. These tests use the default Other cars: F-1, so the schemes do not apply in them.
- Pictures (Bay Bridge, the Coupe, the grid and two places in the race, at scale 2 and 16:9): `/home/pc/vr-sets/colours-pictures`. `before-*` is the binary of `vr-complete` (026ae19). `after-*` is the binary of this branch. `compare-yours-grid.png` and `compare-mixed-grid.png` show the grid before (top) and after (bottom). Before, the cars in front are all red. After, they are blue, yellow, green and other colours. The race is the same: the car hashes after 1,010 race frames are the same before and after, in each mode (Your car `bb1cd022`, Mixed `da1e64ee`).

Open: his drive with Other cars: Your car and Mixed, and his opinion of the schemes.

## Reports from the first play of the project owner (2026-11-30, for later)

The project owner played an Arcade Cup on 2026-11-30 and gave this list. His instruction: "again, annotate, for later". No code changed for these reports. The column "What the code says" is a check of each report against the code of that day. It is not a test in the game.

| No. | Report (his words, shortened) | What the code says | State |
| --- | --- | --- | --- |
| 1 | "you can change cars mid-race; shouldn't be able to do that" | Confirmed in the code. The Car row applies the car at once (`apply_car` in `src/games/vr/host.cpp`), and the program sets the model pointers and the handling cells on each frame of a race.  Reproduced in a hidden run: the car changed its model in the middle of the race. Now a choice in a race waits for the next race, and a note says so. A later rule of the project owner (2026-11-30): in a championship the car stays the same from the start of the cup to its end or its stop. The Car row now refuses a change while a cup runs: in a hidden race of a cup, the row kept its car after the key Right. | Corrected 2026-11-30 |
| 2 | After the first championship race, the next one does not start by itself. The player must press Start. | This is how the first version works: the roadmap says that the next race starts on Start. He wants it automatic. The test switch `VR_TEST_AUTOPILOT` already starts the next race. Now the program presses Start for the next race of a cup when the game shows its demo again. A hidden cup with no person raced its three races one after the other. | Changed 2026-11-30 |
| 2.1 | "it won't let me pick manual transmission" | Probable cause, not tested: the program answers the course screen for the player with the accelerator, and that press is the choice of the automatic gears in the arcade game. A cup always answers that screen.  Proved in a test: with Start held at the moment that the program presses the accelerator on the course screen, the car has the manual transmission (it stays in gear 1 at 90 km/h with no shift). The player has no time to do this when the program answers the screen. This is so in a cup and also with a course from the menu. The Game page now has a row Transmission (setting `transmission`): with Manual the program holds Start for the player. A hidden race shows the gear display and gear 1. | Corrected 2026-11-30 |
| 2.2 | "it should randomize weather (some races dry, others rain)" | Each cup race is dry. This was a default. The cup page has a row Weather before the start: Random or Dry. With Random, the cup gets a seed, and about one race of three is in the rain (35 %). The seed is in the settings, so the weather of a race is the same after a new start of the program. The cup page shows the weather of the next race. | Added 2026-11-30 |
| 2.3 | "if the player fails to finish the race, it should tag him as DNF and get no points" | Today the place at the end of the time counts and gives points. This was a default. The race result already says if the player completed the race. Now a race that ends by the clock gives the player no points and the place DNF. The player is last in that race, and each driver that was behind them is one place better. In the hidden cup with no person, each race was DNF with 0 points, and the 15 other drivers got the 101 points of each race. | Changed 2026-11-30 |
| 2.4 | "end-race championship standings (who moved up or down the standings, relody score, etc)" | First version 2026-12-01 (`src/games/vr/cup_table.cpp`, `docs/STUDY-4B.md` 2.4). His answer: "result screen". After each race of a cup, the RESULT screen of the game shows the cup table in its empty rows, in the green 8 x 8 font of the game: the cup and the race, then for each driver the place, the name, the points, the points of this race, the change of place ("^2" up, "v1" down) and the RELODY word (when RELODY is on). The player's line starts with ">". The screen stays until Start, for 60 seconds at most (the program keeps the counter 50113C above 0). A test with the program's own driver (VR_TEST_AUTOPILOT) does not wait. The notice of some seconds stays too. Tests: the championship test checks the lines. A hidden cup race showed the table on the RESULT screen and held it for 60 seconds. In the drive test a Start press after 1,500 frames ended the screen 6 frames later. The car hash and the strict lockstep test do not change. | Done. His drive of 2026-12-02: "all good from my testing afaik". |
| 2.5 | "end-championship standings, and trigger the victory cutscene if player ends in top three" | First version 2026-12-02 (`src/games/vr/cup_table.cpp`, `docs/STUDY-4B.md` 1.5.1). His word: "check the 3d finish scene first, afaik it triggers only when the player finishes first". He was right: the game shows "GOAL", then a podium scene of 30 seconds (phases 1F and 20) only after a win. The code at FE4EDD chooses it by bit 30 of the record at 501330, which the finish code sets for a win. After the last race of a cup with the player in the top three, the program sets that bit in phase 1A, so the podium comes. At the top of the podium scene it shows the cup result: "ARCADE CUP  CHAMPION" (or 2ND PLACE, 3RD PLACE) and the top three with their points. The staff names of the game stay. Then the RESULT screen shows the final cup table (report 2.4, "FINAL"). Limit: the podium comes only after a race that the player finishes, because a race that ends by the clock has no phase 1A. Tests: in the drive test the podium came after a race in 13th place, with the lines at the top. The car hash and the strict lockstep test do not change. | Done. His drive of 2026-12-02: "all good from my testing afaik". |
| 3 | "there should be a way for me to see the RELODY scores in-game" | First version 2026-11-30 (batch 4). The race shows a note at the corner of the screen when an event changes an opinion by 6 or more, or changes the word of a driver: "Driver 4: a clean pass, +8 (Cold, -22)". A second note shows what a driver does: "Driver 2 (Cold) blocks you" or "gives you room". The scores of all drivers stay on the page Game > RELODY and in the cup standings. Not done: a list of the scores on the race screen, and names for the drivers (batch 4b). His word after his first race with the notes, 2026-11-30: "RELODY notes are very distracting. they stay, for now. for later: find a way to integrate it more seamlessly with the game ux/ui". Ideas to try then: the notes in the lettering of the game and at a fixed place of its screen, a small mark at the driver in the position list, and a switch for the notes. Second version 2026-12-02 (batch 4b, `docs/STUDY-4B.md` 2.3): the notes show in the white 8 x 8 font of the game on row 47 (the last row, under SPEED and the level), for 4 seconds: "RNS: you hit it from behind, -30 (Cold, -30)". Each name in the standings list has a mark: "!" Hostile or Cold, "+" Friendly or Ally. The row Game > RELODY > In the race has three values: Notes and marks, Marks only, Off. With Game > Standings off, the notes show at the corner of the window as before. His word of 2026-12-02: "ensure both names are identical and ensure RELODY data is consistent". The program takes the names of the ranking table one time and keeps them in settings.ini (`driver_names`), so a new name in the ranking table does not move the names. The race list, the cup table, the notes, the RELODY page and the Championship page all use these names. RELODY, the championship and the standings all number the drivers in the same way (driver N is the Nth car record after the player's), so the opinions belong to the same cars as the names. Corrected 2026-12-02: the note was on row 44 first and cut the top row of the gear of the manual gearbox (his picture, found by the battle-line session). | Done. His drive of 2026-12-02: "all good from my testing afaik". |
| 4 | "visual glitches with the other imported cars (mostly z-fighting on the wheels)" | Not confirmed by a picture yet. A cause to check first: a car of another driver has its wheels in its model, and a hub cap is a flat part on the same plane as the side of the tyre. Not reproduced 2026-12-01: a recording of the grid of Bay Bridge with Other cars: Mixed, 24 frames in a row of one car at 20 frames a second, shows no flicker on its wheels. Needs his check: a close picture or a short clip of the flicker, with the name of the car and the camera. His word of 2026-12-02: "clip-metropolis-rain.webp island-rain.png clip-sand-park-gtp.webp show the wheels borked up" (the files in `docs/media`). In `island-rain.png` the wheels of two other cars are wrong: the red car on the left has a flat grey wheel beside its body, and the car on the right has flat grey blocks in place of its wheels. Study and fix of 2026-12-02. His word after the first pictures: "the wheels are above the grey covers of the prototype". Verdict: confirmed. The cause is in the builder, not in the wheel code. The game sorts the faces of an object one by one, with one depth for each face. `cars.py` wrote each face of a new car as the ground has them: drawn from the two sides, and sorted at its farthest corner (`Z_MODE_MAX`). So a large face, such as a wheel cover of the PS2 Prototype, sorted as far away. Then the wheel objects and the inner faces of the body painted over it. The arcade cars sort at their nearest corner. The fault was on each car of the directory, for the player and for the other drivers. The fix: each face of a new car draws only from its outer side (`one_sided`). The source winding gives that side, and it is the same for the PS2, the Saturn and the 32X cars. Each face also sorts at its nearest corner (`Z_MODE_NEAR`, a new argument of `encode_object`). The nearest sort alone did not fix the Saturn GTP: its deck then covered the rear pods. His video of the Saturn game shows the pods in full. A car object now has about 2 records for each face (the PS2 Prototype: 1638, before 967, the cap is 4000). UNIFIED_VERSION 10 and CUSTOM_VERSION 5 make the program build the packs again. | Fixed in the builder, 2026-12-02 (branch vr-report4). Tests passed: the polygon encoder tests, and the M13 tests on the pack `r4-unified-b` (32 races, the car hashes are the same as on `unified17`). Pictures of the 10 cars before and after went to him. Needs his check in a race with Other cars: Mixed. His word, 2026-12-03: fixed, and the new pictures are done. Done |
| 5 | "checkpoint timers are based on the f1 car", so another car makes a course easier or harder | Confirmed in the code. The time tables of a course are the arcade tables. Only a car with a top speed below 0.9 of the F-1 gets a slower clock (the Go Kart). The Game page has a row Race clock. For your car (the default): the clock is slower by the share that the top speed of the car is below the F-1. Arcade: the clock of the arcade game. Measured after 600 frames: the F-1 uses 299 steps of the clock, the Stock car 269 (90 %), the Go Kart 135 (45 %). A car that is faster than the F-1 keeps the arcade clock. The top speed is not the full pace of a car, so this is a first rule. | Added 2026-11-30, as a setting |
| 6 | "there should be an option for everyone to have the same car as the player" | The Other cars row has two values: F-1 and Mixed. | First version 2026-12-01 (batch 9): the Other cars row has a third value, Your car (setting `other_cars = yours`). Each other driver gets the model of the player's car, and races at the top speed share of that car against the arcade F-1, from the top gear of the gear tables (`gameplay.player_car_speed_share`: Go Kart 0.45, PS2 Classic 1.15, 32X Prototype 1.05). The share goes through the pace code of RELODY, so one code writes the performance numbers. With RELODY off it runs with neutral opinions and no line changes. Test: a hidden race on Bay Bridge with the Go Kart: the other drivers are karts, and the test driver is 9th at 0'29" (with the arcade cars a kart is last). His drive, 2026-12-01: "other cars: your car works properly". Done. His stretch goal: the other cars in distinct colours. First version 2026-12-02: each other car of the directory gets one of 15 colour schemes (see "The other cars in distinct colours" above). His drive is open |
| 7 | The opponent names and timings appear "instead of the laptimes", in front of the map. It also shows the distance in seconds to the next opponent. His addition, 2026-12-01: "it should be studied if on the standings the other drivers three letter acronyms and pace (delta to 1st place, and first place has total time elapsed). A \"battle for nth\" graphic etc" (the second part is report 7.1). So the standings show a name of three letters for each driver, the leader with the total race time, and each other driver with the gap to the leader. | First version 2026-12-01 (`src/games/vr/standings.cpp`, `docs/STUDY-4B.md`). His answers: "5 lines is cleaner", names "can be both", "gap to leader and to car in front". In a race of one cabinet, five lines take the place of the lap time box, in the 8 x 8 font of the game: the leader with the race time, the car in front, the player (green), the car behind and the last car, each with the gap to the leader. The player's line also has the gap to the car in front. The names come from the ranking table of the game, and the setting `driver_names = ABC,DEF` puts his own names first. The menu row Game > Standings turns the list off. From lap 3 the game writes each new lap time two rows under the last. The list now also hides these lap times under its lines. This fixes his report of 2026-12-01: "after lap 3 the normal time also reappears". Known limit: in the first seconds the cars behind the leader's grid place show the race time as their gap, because the leader started in front of them. Tests: the car hashes after 1,200 frames are the same with the list on and off, and the strict lockstep test passes. | Done. His drive of 2026-12-02: "all good from my testing afaik". Corrected 2026-12-02, his report: a red lap time stayed under the list when a lap after lap 2 was the best. The game writes a best lap in the red copy of the lap font (tile codes 100 to 17F), and the list hid only the white copy (180 to 1FF). Now it hides both. Test: a race with a slow lap 2, so that lap 3 is the best: rows 7 and 8 under the list are empty. |
| 7.1 | When the player slowly comes near an opponent: a line as "battle for [position]", with the gap of the two drivers in seconds, and an arrow up (the player gains) or down (the player loses). Example: "^0.576". | First version 2026-12-01 (`battle_line` in `src/games/vr/standings.cpp`, `docs/STUDY-4B.md` 2.2). It works in a race of one cabinet. One line shows under the TIME counter, in the 8 x 8 font of the game: `BATTLE FOR 15TH ↑0.172`. The line shows when the car in front is less than 1.5 s away. It also shows when the car behind is less than 1.0 s away. It stays for 2 s after the battle. The position is the higher place of the two cars. So the position stays the same when one car passes the other. The gap is the distance between the two cars divided by the speed of the car behind. The speed (+14) is in km/h and the positions (+1E, +26) are in metres (measured on Big Forest). The arrow is up when the player gained in the last second, and down when the player lost. It is the arrow of the game font (codes 1E and 1F). When the game writes its own text in the place of the line, the line goes. For example, the EXTEND TIME banner flashes in that row. The line comes back 1 s after the banner. A tile with no pixels, as the empty tiles 8400 and 8401 that the game writes after the banner, is not text. This fixes his report of 2026-12-01: "the battle line dissapears for good after a time extension". Widescreen, fixed 2026-12-02 after his pictures: the picture moves each group of HUD tiles to an edge (`model1::pin_hud_tiles`). It moved the list first, and then the gap to the car in front cleared its own place on top of the moved list. So "YOU" showed as "Y( J". Now the picture clears the places of all groups before it draws any group. The 8 x 8 font (codes 1E to 7F) is now a separate group (`src/games/vr/video.cpp`). So the EXTEND TIME banner does not pull the list into the middle when it flashes. Also, a RELODY note (report 3) does not pull SPEED and GEAR into the middle. The battle line now starts at column 19, 3 columns from the list, so it does not pull the list into the middle. The switch `VR_SHOT_ASPECT=1.7778` of the drive test makes the pictures wide. The menu row Game > Standings turns off the line and the list. Known point: on Big Forest the autopilot stays in a group of cars, so the line shows for almost all of the race. Tests: the drive test log `VR_LOG_BATTLE=N` shows the lines, and a picture shows the line at race frame 832. With the line on and off, the car hashes after 1,200 frames are the same on all 32 races. The strict lockstep test passes on all 32 races. | Done. His drive of 2026-12-02: "all good from my testing afaik". |
| 8 | "we should start thinking about those PRs to the other virtua racing repositories soon", and "a cute little README.md for our repository as well" | His word of 2026-11-30: tell the two authors, and open the pull requests. Sent that day: pull request 9 to the builder (a faster colour search), pull request 60 to the runtime (the job count of the Windows package script), and a hello message to each author. The cursor patch for the Extended branch of the runtime waits for the answer of its author. The README is new, with clips and pictures. | Sent. The answers are open |
| 9 | "have a way to freeze the timer (mostly so that slower cars can actually finish the race)" | The pack already has a routine that skips a share of the clock steps (`cars.clock_skip`, the cell 411FEC). The share is 0 to 255 of 256 today, so the clock cannot stop fully, and no menu row sets it. The row Race clock has the value No time limit: the clock stands still, and the race ends at its last lap. Measured: the clock stays at its start value. | Added 2026-11-30 |
| 10 | "driver behavior doesn't change that much with RELODY, at least i didn't felt that much difference". Refine it and make it obvious in the game. | Confirmed with his saved opinions: 1 of 15 drivers was at the old limit. Corrected 2026-11-30 (batch 4): the event values are about three times the first ones, the line change starts at 12 (30 before), the strength is full at 40, and a friendly driver lifts 15 % (8 % before) when it is beside the player. The numbers are in "RELODY, level 1" and in "What the tests found". | First version. His race with RELODY on is open |
| 11 | "options screen need option to add Grand Prix length to the game" | The menu has the row Race type (Normal or Grand Prix), but only for linked races: its help text says that solo races do not change. The Game page has a row Race length: 3, 5, 8, 10, 15 or 20 laps. The program writes the lap count of the game on the grid. A test race of 2 laps and one of 7 laps ended at the right lap. A length that is not 5 laps has no time limit, because the time tables of the game are for 5 laps. This is the length only: the tyre wear and the pit stops of the arcade Grand Prix mode are report 12. Found 2026-12-01 (report 12.1): the menu shows the row Race type for linked play only. But the arcade game reads the setting in a race of one cabinet too (FE1B06 copies it to 501105). In a test race of one cabinet with the setting at Grand Prix, Big Forest and Acropolis had 5 pit stops and tyre wear. So a player who set Grand Prix for a linked race probably gets it alone too. No row shows it then. Not tested in the program with a person. A Grand Prix race of one cabinet on Big Forest starts in the pit, with new tyres. | Added 2026-11-30, the laps only |
| 12 | Stretch goal: "finally add a pitstop to bay bridge, so that it'll work properly on gp mode". His reason: "which will be useful so we can add pit stops to the custom tracks as well" | The arcade Bay Bridge has no pit stop (the build report of each pack says "no pit" for it), so the race gives it no pit stops. The game starts a pit stop when the lap-position quad of the player is the pit quad q or q + 1 of the entry, and drives the car to the box of the entry. The crew comes from the code of the game, not from the spawn list. So a course needs two tarmac quads that a car touches only when it goes to the pit, and a box. Bay Bridge has walls on each side of its start straight. Before the line the road is wide (the quads 660 to 673): the closed side arm of the fork joins it there, and the racing line keeps to the right. | Done 2026-12-01, in the packs of this project only (`Pack.bay_bridge_pit`, `extended/vrtools/arcade/baypit.py`). The Saturn and PS2 packs do not change. See "The pit stop on Bay Bridge (report 12)" below. His drive, 2026-12-01: he found the pit and made a stop ("oh i got into it now"). He did not see the pit before that: see report 26 |
| 12.1 | "or disable tire wear in tracks with no pitstop" | Found 2026-12-01 (`docs/OPTION-B.md`, "Tyre wear"). The arcade game has tyre wear in the Grand Prix race type only (the cell 501105). This is so in a linked race and in a race of one cabinet. When the car slides or hits something, FE901E adds 1 to a wear count (+1C0 of the car record). It makes a wear factor (+1C2) from 1.0 up to 1.4. The grip code multiplies a load term by this factor, so worn tyres give less grip in a turn. No tyre picture and no tyre sound use it: a search of the code found no other reader. A pit stop puts new tyres on (factor 0.95, then the wear starts again). The arcade's Bay Bridge has no pit stop (0 stops at the start). But its tyres wear, at 3/5 of the rate of the two other courses. The damage of the car (+1AB) is a different thing: the code allows it only on the Acropolis data index. | Corrected 2026-12-01 (`src/games/vr/gameplay.cpp`, no pack build). On the grid the program reads the pit stops that the game gave the player's car. In a Grand Prix that count is 0 only for a course with no pit entry. Then the wear count gives no wear for that race, and the factor stays 1.0. A course that gets a pit stop (report 12) has pit stops on the grid, so its tyres wear again. Tests in a Grand Prix, at full throttle with the wheel at the centre: see the table below. His drive is open |
| 13 | On the course wheel, "it's impossible to select the tracks on either side". The first track and the last track of the list cannot be selected. His guess: the tracks are destroyed and built again as he scrolls. | Confirmed in the code, with a different cause and a larger effect. On the course screen the program changes Left and Right into a cursor with 3 positions, the 3 courses of the arcade wheel (`menu_steering` in `src/games/vr/controls.h`). A small program with that class prints 3 wheel values: 128, 168 and 190. The wheel of a pack has one band for each entry. With 13 entries those values are entries 6, 9 and 11 (Metropolis, Surfers Road, Mountain). With 15 entries they are entries 7, 10 and 13. So the player can select only 3 courses by hand on that screen, and no course to the left of the middle. The Course row of the menu can select each course, because the program then holds the wheel on the band of that course. Not tested in the game itself: the test switch for keys cannot hold a steering key. | Corrected 2026-11-30 (see M10): the cursor has one position for each course of the wheel |
| 13.1 | His question: because the middle slot is always the selected one, are all tracks tagged as the medium track, with the medium jingle at the start? | No, the slot does not decide it. Each directory entry has its own start jingle (`CourseEntry10.music`), and the builder takes it from the host course of the entry. In the pack with 15 courses, 8 courses have the jingle of Bay Bridge (Medium): Bay Bridge, Amazon Falls, Pacific Coast, Surfers Oval, Surfers Road, Island, Beltway, Sand Park. 5 have the jingle of Acropolis (Expert): Acropolis, Diablo Canyon, Metropolis, Mountain, Highland. 2 have the jingle of Big Forest (Beginner): Big Forest, Alpine. So he hears the Medium jingle on most courses, and the cause is the host course. The words BEGINNER, MEDIUM and EXPERT below the wheel belong to the three slots of the screen, not to the courses. Read from the directory data, not heard in the game. | Corrected 2026-12-01 (`Pack.music_by_level`, in the packs of this project only: the Saturn and PS2 packs stay equal to Extended v0.5). The jingle of an entry is now the one of the arcade course of its level: Surfers Oval, Island and Sand Park take the Beginner jingle, Metropolis, Mountain and Highland the Medium jingle, Surfers Road and Beltway the Expert jingle. Pack version 6, so the program builds the pack again. Not heard yet |
| 14 | "in all non arcade tracks the cars are lined up in their racing lines, not on a grid pattern" | This is how the builder places the cars today. On a converted course each car starts on a point of its own line, one behind the other (`tencourse.py`: the start grids are lists of road points, and the lines share points). The arcade courses have the grid of the arcade game, in two rows. The 32X ROM has a real start grid for each of its courses (16 records of x, height, z and heading). | Corrected 2026-12-01 (`pack.two_row_grid`, in the packs of this project only). The cars start in pairs: two cars of lines on the two sides share a road point, at 20, 40 ... 140 units, and the last car is alone at 160. Measured with `VR_LOG_GRID=1`: before, one car each 10 units in a snake from -8 to +8 across the road. A course whose race table has other car lines (Alpine) keeps its grid. Test on nine converted courses: the other drivers never stopped, and their fast turns stayed about the same. The test driver loses some time in the first lap (Island 2,844 to 3,030 frames) in the traffic of the grid. His drive is open |
| 15 | On Alpine and on Diablo Canyon: two start banners, at two different places of the course. The second banner is also a checkpoint: "when you pass under them they extend time". On Alpine also: "the player starts on the middle of the road with wheels being put in with no crew". "the normal pit entry plays the animation correctly". For later, "once all feature work is done". | Works as the upstream builder designed it, and its notes say so (`extended/docs/deviations.md`). A Saturn course has its own START arch in its picture, at the start of the Saturn game. The arcade map is too small to start Alpine and Pacific Coast there, and Diablo Canyon starts at its pit lane. So these three courses start at another place, the builder puts the START arch of the arcade game at the new start, and the Saturn arch stays where it was. Each Saturn gate is a checkpoint, so the Saturn arch adds time. On Alpine the race starts with the pit start of its host Big Forest: the game puts the crew at a fixed place of the map, which is the pit of Big Forest and not the car. A possible correction: draw the arch of a checkpoint in place of the far START arch, and give Alpine a start on the grid. This is work in the Saturn course path. | Corrected 2026-12-03 (his overnight order: "refine whatever errors, glitches, are known"; branch vr-report15). (1) On Alpine, Diablo Canyon and Pacific Coast the far Saturn START gate now shows the C.P. banner of its course, made as wide as the START banner, at the same place (`extended/vrtools/convert/gates.py`, `far_start_as_checkpoint`). The checkpoints do not move. One START arch shows on each course. (2) Alpine starts on its grid with the READY lights, as the six other converted courses: `startbit` keeps the pit start (the crew) for the arcade's Big Forest only (`extended/vrtools/arcade/direction.py`). The unified pack is version 14, so the program builds it again. Tests: four gate tests and a new test of the banner (`tests/test_tencourse.py`), the lettering tests, 9 directory tests (the others need MAME's unidasm, not on this PC). Drives on the new pack: Alpine reaches the green 258 frames after the course screens (320 with the pit start), the player 16th of 16 on the grid (40th of 40 with 40 cars). Big Forest keeps its pit start (the same frames as before). Pictures before and after: `/home/pc/vr-sets/logs/r15` (before-banner.png, after-banner.png, after-start.png). The strict lockstep test: 32 races, 0 interpreter calls. His drive is open. The prior state: Not a fault of this project. A correction is possible, not started. Checked 2026-12-02 in the pack data (the spawn list of each entry): Alpine, Pacific Coast and Diablo Canyon have the arcade START arch and the Saturn START gate. Amazon Falls, Metropolis and both Surfers courses have the Saturn gate only. His word of 2026-12-02: keep it for after the feature work |
| 16 | "the non f1 cars often have weird/broken cockpit views" (his picture: four cars on the grid of Bay Bridge, with large dark shapes of the body and the wheels in front of the driver) | Confirmed 2026-12-01 with a cockpit picture of each car (`VR_TEST_CAMERA_PRESSES=3`, camera index 1 is the cockpit view): each car of the directory showed two very large dark wheels in front of the driver, and the Classic and the Saturn Coupe a large black part of their body. The cause: the camera stands where the arcade F-1 has it, and the car draws the arcade's wheel objects at its own wheel places, and the cockpit object that the builder makes from its body. Correction (`src/games/vr/gameplay.cpp`): in the cockpit view a car of the directory does not draw these two. The view shows the road and the arcade's dashboard for each car. The arcade F-1 does not change. Not done: a dashboard and a hood for each car. | Corrected 2026-12-01. His drive of 2026-12-02: "the car colliders seem to be on the visible steering wheel only", then "disregard the collider issue: it's just an illusion, it is still colliding correctly" (the contact box of each car is the arcade F-1's, and the picture of the cockpit does not change it). His second point: "if damaged the damaged f1 part appear visible". Confirmed 2026-12-02: in the cockpit view the game draws the F-1 body by the damage bits (+1AB, the list at FD377A), and a crash on Acropolis showed a bent F-1 wing and the F-1 nose in the cockpit of a car of the directory. Corrected: the objects of the damaged records that are not in the record with no damage are not drawn for a car of the directory. The cockpit after a crash is now the same as before it: the road and the dashboard. Test: pictures in the cockpit view before and after a crash (car 3 of the directory, Acropolis), and the strict lockstep test in that view. Seen on the way: the chase view and the cockpit view give different car hashes after 3,000 frames on Bay Bridge, so the camera changes the race a little. Not studied. |
| 17 | "some high-score screens show the wrong track (i.e shows acropolis yet displays diablo canyon's time)" (his picture: the title DIABLO CANYON COURSE RANKING over the demo race of Acropolis) | Works as the upstream builder designed it. The demo of the arcade game runs on the three arcade courses only. The ranking page of each arcade course shows its own table, and then, in turn, the table of each new course that it hosts (`attract_groups` in `extended/vrtools/arcade/ranking.py`). Acropolis hosts Diablo Canyon, Metropolis, Mountain and Highland. The title and the times on the page are those of the named course. | Not a fault. To refine: a demo on the course of the table, or a clearer page |
| 18 | "the acropolis' 7 seas billboards wobble" His place, 2026-12-01: "the 7 seas Acropolis billboard right before getting into the horseshoe turn" | His MAME session of 2026-12-01: "the billboard stays put as it should". So the runtime has the fault. My first note (the look of the arcade game) was wrong. LOD on, the arcade draw distance and the frame blend off do not stop it. svera found the cause upstream (commit fcbf6ac, PR 61). The game draws this board through its routine at FFB607. The runtime did not know that caller. So the board took the camera blend of the last car that the game checked. Then it moved when the camera turned. Fix: the caller FFB607 in the scenery list of `src/games/vr/video.cpp`, with the upstream merge of 2026-12-01. Upstream's test `model1_video_test REGIONS --expert-billboard` passes.  His drive, 2026-12-01: "7 seas billboard is displaying correctly". | Fixed (upstream). Done |
| 19 | "a stray right-hand turn sign floating in mid-air in the straightway of the horseshoe turn" (Acropolis) | Not checked. The arcade game has arrow boards before a bend as objects of the course (`spawn.ARROW_BOARD`), and the builder changes the object lists of an arcade course only for its reverse race. To check first: the direction of the race, and the same place in the arcade set alone. | Probably corrected with D7, 2026-12-01: an Acropolis race has 25 board records that are not active (Big Forest 12, Bay Bridge 0), and the extended draw distance drew them. His drive, 2026-12-01: "I also saw no floaters anywhere". Done |
| 20 | The background art of the Saturn courses. Surfers Road: "the background in surfers' road has this weird tiling, blotchy property; i'm not sure if it's like that or if the bg is glitching out on this one" (his picture: the rock island behind the beach, in coarse blocks with vertical stripes). Amazon Falls: "also has this jagged edges on its background. we should take a look into the background art import later" (his picture: the top edge of the forest behind the hills is a row of steps). The PS2 courses show it too (issue 6 of the upstream Extended project, "Background images scrambled?"). | Cause: the background conversion of the builder (`extended/vrtools/convert/backdrop.py`, the upstream design). The Saturn picture (1280 by 256) becomes 8 by 8 tiles in palettes of 15 colours. A palette owns 128 tile codes (0x3000 to 0x3FFF, 32 palettes). The builder merges similar tiles until the course has at most 2,600 tiles (`MAX_TILES`). A band of 2048 by 192 pixels has about 6,100 tiles. Thus more than half of them are copies of other tiles: the blotches and the steps. A higher limit cannot fix it. A PS2 course has the same conversion, and its sky also became larger by the nearest pixel. The correction: the builder writes the band of each converted course as one picture beside `vr.zip` (`backdrops/<SHA-1 of the tile map>.png`, `tencourse.write_backdrops`). The picture has the samples of the tiles before the limits of colour and tiles (`convert.backdrop.picture`, 2048 by 192). A PS2 sky becomes larger with blends (`ps2course.panorama_rgb`). The runtime finds each converted panorama in the program by its `VRBG` tag. It calculates the SHA-1 of the tile map and loads the picture of that name (`src/host/backgrounds.h`, `pack_backdrops`). It draws the picture in place of the tile layer with the code of the Virtua Fighter skies (`model1::add_sky`, `src/machine/model1_sky.cpp`). The columns that the game streams into tile map 2 give the place of the picture. Thus the picture follows the scroll of the layer, also between the game frames. The arcade courses keep their own skies. | Fixed 2026-12-02 (branch vr-report20, merged in 1c98b3e and pushed). Choices made with no person to ask: (1) The picture shows above 1x and in widescreen, as the Virtua Fighter skies do. At 1x the arcade tiles stay. (2) The picture is the band at 1x (2048 by 192). The disc picture has fewer pixels (1280 across). The runtime makes the picture larger smoothly. (3) The rain and a fade change the palette of the game. When the palette holds for 6 frames, the picture gets one colour change (3 by 3 and an offset, least squares) from its palette to the palette of the game. While the palette changes, the tiles show. (4) A plain gradient sky (the two 32X courses, a custom track) has no column that shows its place. Its tiles stay. They have no blotches. (5) The scene hold (`sky_identity`) does not use the pictures. It works as before. (6) The program builds the unified pack (version 12) and the custom pack (version 8) again, with the pictures. The Saturn and PS2 packs have no version. They keep the tiles until the player builds them again. Tests passed: the builder tests (`extended/tests/test_convert_backdrop.py`). The M13 tests on the pack `r20-a`: 32 races, the car hashes are the same as on `unified19`, and the set is the same (54 members). At 1x the test pictures are the same as before. Bay Bridge at 2x is the same as before. The identity gates: the PS2 and Saturn sets are the same (50 members each), and each build wrote its pictures, the same files as in `r20-a`. Pictures before and after at 2x (Surfers Road, Amazon Falls, the PS2 Island, Surfers Road in rain at 16:9): `/home/pc/vr-sets/r20-pictures/r20-a`. After the merge: the program with the GPU renderer at scale 2 shows smooth pictures on Amazon Falls and Surfers Road (`parts_sky`, the code of the Virtua Fighter skies). The 32 races have the same car hashes, and the gameplay tests pass. The packed builder is made again. His play folder has pack version 12. His check in a race is open.
| 21 | "removing player 2 after a local split screen race crashes the game" (a segmentation fault in his terminal) | Confirmed in part, 2026-11-30. A hidden run under the debugger: a test pad joined as player 2 (`--split-screen`), and the menu row "Remove Player 2" returned to one cabinet with no fault. Then the program had a segmentation fault at its close, in `local_display::~local_display` (`src/host/main.cpp`, `SDL_DestroyRenderer`), inside the OpenGL library of the NVIDIA driver. The removal destroys the display of player 2 with the same code, so his crash is probably the same fault at an earlier moment. Not reproduced: the crash at the removal itself, and a run with a race before it. This code is from the runtime with no change of this project, and the unchanged upstream program has the fault at the close too (M10). To check first: the order in which the textures, the GPU parts and the renderer of a cabinet go away, and a run with the software renderer. His second report, 2026-12-01 00:47: "removing player 2 still crashes the game". The kernel log has the same fault: `vr-native segfault at 0 ip 0000000000000000` (a call to an empty function address). The upstream runtime has no newer commit for it (`upstream/main`, 2026-12-01). The NVIDIA library in the backtrace also holds the Vulkan driver, so the fault can be in the order in which the 3D renderer and the SDL renderer of one GPU device go away. Cause found 2026-12-01: the join path gave player 2 the shared display but did not set up its compositor (`setup_composition`), so the 3D of player 2 took a GPU device of its own. Each run with a second GPU device crashed when the GPU renderer was destroyed, also one player alone with `M1_G3_OWN_DEVICE=1`. With SDL's usual renderer (`M1_NO_GPU_RENDERER=1`) the same steps ended clean. Correction: the join path calls `setup_composition`, as the Live Monitor on the shared display does. Test (`/home/pc/vr-sets/tools/p2-crash.sh`): join, removal and close, join and close, and a second join after the removal end clean. A split screen race shows the 3D of both players. Still open: a GPU renderer with a 3D device of its own crashes at the close. That happens only when the 3D fails its check on the shared device. | Corrected 2026-12-01. His drive, 2026-12-01: "no crash after removing p2". Done |
| 22 | "custom tracks in the pack" (2026-12-01) | Not possible as asked: the pack with all courses has 15 entries, and the game has 16 course slots of the TGP (`shape.MOST`). The way of 2026-12-01 (batch 8): the custom pack gets the modes of that pack. With the cars (item 23), the custom pack has the championship, with a Custom Cup of its tracks, and RELODY. The Custom Cup is the courses of a pack that are in no other cup (`championship.cups`), when there are 2 or more. | First version 2026-12-01. His drive, 2026-12-01: the custom pack "ran with no issues" |
| 23 | "other cars in the custom pack" (2026-12-01) | Corrected 2026-12-01 (batch 8): with `--ps2`, `--saturn` and `--deluxe`, the custom pack gets the 10 cars of the pack with all courses. The program gives the discs and the 32X ROM to the custom build when both disc packs are there, and builds an older custom pack again (version file `2 cars`). Test: the custom pack with the two sample tracks and the 10 cars built in 4.5 minutes, and a hidden race on LONG RING 2 with the Stock car, Other cars: Your car and RELODY on. | First version 2026-12-01. His drive, 2026-12-01: the custom pack "ran with no issues" |
| 24 | "No pit lane and no fork. can they be added in (for later ofc)?" (2026-12-01). His word to start it: 2026-12-02 | Found 2026-12-02. His tracks folder has the three real circuits, and none of them had a pit lane: `real_track.py` made a pit building only. The track format had no fork: the builder makes the collision again from road pieces along the line, so road far from the line was not ground for a car. His choice of 2026-12-02 for the format of a fork: a line of points (`fork.txt`, or a model object `fork`), not a setting. | First version 2026-12-02 (branch vr-report24). See "The fork and the real pit lanes (report 24)" below. His drive is open |
| 25 | "add daytona usa tracks as a sample custom pack" (2026-12-01) | The repository and the packages hold no game data. So a pack with Daytona USA courses cannot go in a release. The form that fits the project: a reader for the player's own copy of Daytona USA, as for the Saturn disc, the PS2 disc and the 32X ROM. The first step is a study of its data. | Not to be done: his decision (2026-12-02), "Daytona USA as a sample custom pack has already been decided to not go ahead, we'll use real world tracks for the sample custom pack as it is rn". The sample custom pack stays the real circuits (`tools/vr/custom/real_track.py`). The study stays in `docs/STUDY-DAYTONA.md` |
| 26 | "where is the pit stop? oh i got into it now; to be added later: at least a sign or that the pit stop is there so a player can use it" (2026-12-01, his drive of Bay Bridge) | The pit of report 12 is two flat tarmac quads at the left of the wide road before the start line, with no mark on them. The arcade courses show their pit lanes with a lane and a wall. Possible marks: an arrow board at the mouth of the pit (the game's own board model). Or a colour on the two quads, or a box line. A custom track's lane needs the same. First version 2026-12-02 (`extended/vrtools/arcade/baypitsign.py`). His choice: "3D sign in the course". His note: "to get into the pit in bay bridge you need to take a very hard left turn". The cause: before the pit, the race road (x -185 to -155) and the closed side arm of the fork (x -211 to -191) run side by side. A raised median is between them. They join at the pit, and the pit is on the side arm. The sign stands on the median, 31 units before the junction, 3 to 6 units above the road. It is a white board with a red arrow to the left and the red letters "PIT". The new object has 30 quads and three colour words from the game: white and red from the start gantry, grey from the lamp posts. The lamp handler (0xffaa67) of the game draws it. The normal race of Bay Bridge gets its own spawn list for it: the 107 entities of the game, then the sign. The reverse race has no pit and no sign. The lamp handler also tests its entities as obstacles (TGP command 0x17). The car hash after a lap past the sign is the same as without the sign. Not seen yet: a car that drives into the median at the sign. Pack versions: 9 for the pack with all courses, 4 for the custom pack. | Done. His drive of 2026-12-02: the sign is "visible". For later, his word: "since the turn is sharp it needs more signalling like a line on the road + brackets indicating where the car will stop". Second part 2026-12-02 (his "for later", which he started the same day): the marks on the road. A white line, 0.3 units wide, is the right edge of the way into the pit: from the end of the median on a slant to x -198, then along x -198 past the box. Yellow brackets mark the corners of the place where the car stops (3.2 by 6 units round the box). They are one flat object 0.04 units above the road, drawn by the lamp handler from a point outside the left wall, where no car goes. Tests: a pit stop with the test driver is the same with the marks and without them (the car parks at race frame 6994, the same car hash, the strict lockstep test passes). The car hashes of the 32 races are the same as in the pack without the marks. Pack versions: 10 for the pack with all courses, 5 for the custom pack. |
| 27 | "it doesn't register my wheel turns to pick the dry/rain nor the reverse/normal" (2026-12-02, his picture: the COURSE WEATHER screen of Beltway) | Confirmed 2026-12-02. The host turns the wheel into a cursor on the course wheel (`menu_steering`, report 13): each turn moves one band, and the host sends the wheel value of that band. The test of that screen (`in_course_selection`: phase 10 and the select camera) was also true on the direction and weather screens: a log of the drive test showed the camera 502150 with the sub-screen byte 502295 at 1 (direction) and 3 (weather). So on those screens the wheel stayed on the band of the course (Beltway is far right), one narrow band of 15 for each turn. The game takes the right choice only after the wheel was at the centre on that screen, so the choice did not change. | Corrected 2026-12-02: the cursor is for the course wheel only (`in_course_wheel`, sub-screen 0). On the direction and weather screens the wheel goes to the game as it is, with no steering smoothing, as in the arcade game. Tests: the gameplay test checks the sub-screens, and the drive test races each course in reverse and in rain with raw wheel values on these screens. His drive is open His drive of 2026-12-02: "wheel works now on both screens". Done. |
| 28 | GitHub issue 2 (a player, 2026-12-02): "It hasn't given me a prompt to give it the 32X version so it can build the extra 2 tracks and the extra cars. It only asks for the Saturn and PS2 versions." | Works as designed, with a gap: the program takes the 32X ROM from the ROM folder (a `.32x` file of 3 MB, the Japan or the USA ROM) and asks for nothing. No screen said so, and a file of another version was named only in `log.txt`. His word: "post it and do the fix after 26". The answer to the issue went out the same day. | Corrected 2026-12-02. The first start asks for the 32X ROM after the two discs and copies the chosen file into the ROM folder. Menu > Courses has a row "32X ROM": "Found (Japan)", "Found (USA)", "Not in the ROM folder" or "Not a known version: FILE", with the ROM folder in its help. Enter chooses the file, copies it, and starts the build of the list of all courses. A wrong file gives a line under the row ("Not the 32X ROM: choose the .32x file of 3 MB, not a .zip."). Tests in hidden runs (`VR_TEST_DISC` in place of the file picker): the three states of the row, a copy of the Japan ROM, and a .zip refused. Not tested: the question at the first start (a hidden run shows no dialog) |
| 29 | GitHub issue 3 (a player with release 0.2.0, 2026-12-02), "Some feedback". It has two faults, questions and ideas. The project owner added a third point on 2026-12-03. The set name "All courses" can make a player think that the set has the custom tracks too. | Fault 1, "32X Rom is found, why can't I use the 32X extras": not reproduced. The two 32X cars and the two 32X courses are only in two sets. These are the set of all versions and the custom set, and both need the Saturn and the PS2 discs. The menu did not say this. The "32X ROM" row said "Found", and the set name "All courses" had no count. We need the answer of the player: which set, and the states on the Courses page. Fault 2, "hiccups (audio/games skips)" during a build: confirmed in the code. The builder ran at the priority of the game. It also had one worker process for each core (`precompute.jobs_for`). Fault 3: Enter on "Custom tracks" built the set again with no question. This is confirmed in the code. Answers: the program does not use a `vr.zip` from Virtua Racing Extended. It builds its own sets from the discs. The command line builds are `--build-pack saturn DISC`, `ps2 DISC`, `unified SATURN-DISC` and `custom FOLDER`. Ideas for later, not started: faster builds, arcade-style pictures for the other courses, moving animals and boats, custom songs, replays, a time of day for the sky, a time trial with no other cars. Also: more detail on the 32X courses and cars, and the closed roads of Bay Bridge. The "frozen birds" are on Pacific Coast: the project owner's picture of 2026-12-03 shows five birds in the sky above the start straight. They do not move. | Corrected 2026-12-03, not in a release yet. The set name now gives its versions: "Arcade, Saturn and PS2 (13 courses)". With the 32X ROM in its build, the name is "Arcade, Saturn, PS2 and 32X (15 courses)" (`course_packs::unified_has_deluxe`). Its row is "Arcade, Saturn, PS2 and 32X in one set". Its help says that custom tracks are not in it. The other texts that said "all courses" now give the set name. A set that is built and current needs a second Enter within 8 seconds to build again. This applies to the rows of the unified set and the custom set. The builder runs at a low priority: nice 15, or "below normal" on Windows. Its worker processes get the same priority. It leaves one core to the game (`VR_BUILD_JOBS` = cores - 1, when not set). Not measured: the frame times of a race during a build on a slow computer. |
| 30 | "is there a way we can do just a arcade + 32x tracks/cars pack?" (the project owner, 2026-12-03, after issue 3). His word: "Yes, start it". | The 32X courses go through the course kit, as custom tracks do, and the car step takes the 32X ROM alone (`cardir.install_cars`). So a set with no disc is possible. | First version 2026-12-03 (branch `vr-arcade32x`). The builder has the pack `arcade32x` (`pack.ARCADE32X`): the 3 arcade courses, Sand Park in bank 4 and Highland in bank 5 (the copies of their host banks), TGP slots 3 and 4, and the Stock car and the 32X Prototype. It needs `--deluxe` and no disc. The program builds it by itself when it finds the 32X ROM (`course_packs::arcade32x_wanted`, version file 1). It also builds it after the "32X ROM" row copies a ROM. Its set name is "Arcade and 32X (5 courses)", and Menu > Courses has the row "Arcade and 32X in one set". The command line: `--build-pack arcade32x FILE.32x`. A build failure is not tried again in the same run. Tests: the set built from the Japan ROM alone in 3 minutes 44 seconds. The pack test lists the 5 courses. The drive test runs 12 races, and the strict lockstep test passes on all 12 with 0 interpreter calls. A picture of the Courses page shows the set name, the row and "Found (Japan)". A hidden 32X Cup in this set runs both races and ends complete, with the Stock car and with the 32X Prototype. The test driver did not finish either race: the time ended first. The same cup in the 15-course set (r15-unified) with the same program gives the same result, so the cause is not this set. On 2026-11-30 the same test driver finished 13th and 10th in that set. This is a new fault: see "The test driver runs out of time on the 32X courses" in "Faults to correct after the main features". A hidden run on a folder with only the 32X ROM built the set by itself in 10 minutes (at low priority, with the game running), with version file 1. Not tested: the USA ROM. |

The tests of report 12.1, 2026-12-01. Each race is a Grand Prix at full throttle with the wheel at the centre. So the car hits the walls. "Arcade" is the same race with the hook off (`VR_TYRE_WEAR_ARCADE=1`). The value is the wear factor of the player's car in the race. 1.0 is new tyres, more is worn tyres.

| Set and test | Course | Pit stops at the start | Program | Arcade |
| --- | --- | --- | --- | --- |
| Arcade set, one cabinet, 9,000 race frames | Bay Bridge | 0 | 1.0 | 1.0 to 1.12156 |
| Arcade set, one cabinet, 9,000 race frames | Big Forest | 5 | 0.95005 to 1.03235 | the same |
| Arcade set, one cabinet, 9,000 race frames | Acropolis | 5 | 1.0 to 1.13555 | the same |
| Pack with 15 courses, one cabinet, 5,000 race frames | Bay Bridge, normal and reverse | 0 | 1.0 | 1.0 to 1.06522 (normal), 1.05424 (reverse) |
| Pack with 15 courses, one cabinet, 5,000 race frames | Big Forest, normal and reverse | 5 | 1.03200 (normal), 1.08870 (reverse) | not run |
| Pack with 15 courses, one cabinet, 5,000 race frames | Island, normal and reverse | 5 | 1.05313, 1.05340 | not run |
| Pack with 15 courses, one cabinet, 5,000 race frames | Mountain, normal and reverse | 0 | 1.0 | not run |
| Pack with 15 courses, two linked cabinets, 4,000 race frames | Bay Bridge | 0 | 1.0 on both cabinets | 1.03939 and 1.03534 |
| Pack with 15 courses, two linked cabinets, 4,000 race frames | Big Forest | 5 | 1.06020 and 1.07195 | the same |

In a Normal race the factor stayed 1.0 on the three courses of the arcade set. The tests: `VR_TEST_RACE_TYPE=1 VR_LOG_TYRES=N` with `vr_course_choice_test` (a folder with `maincpu.bin` is the arcade set) and `vr_pack_link_test`. Not measured: how much grip and lap time the wear takes from a driver.

### The pit stop on Bay Bridge (report 12)

How it works (`extended/vrtools/arcade/baypit.py`):

- The pit pair is the left part of the wide quads 660 to 663, left of x = -198, from z = -113.6 to z = -81.6. The racing line is 13 to 19 units to its right there. The two new quads take the numbers 542 and 543 of the two quads at the closed end of the side arm, and quad 544 becomes longer to cover the end of the arm. So the count of quads, the surface table and the segment array keep their sizes. The segments of the pair get the road points beside them and the flag 66 of the arcade's pit lanes.
- The box is at (-206.5, 29.9, -60.0), 60 units before the line, facing the line as the arcade's boxes do. The crew of the game stands round the car. The other drivers' lines pass 12 units or more to its right.
- The builder writes the new lists and quads to free TGP ROM and the new collision map to the bank of Bay Bridge. The reverse race uses the same collision map and has no pit stop.
- The directory entry of Bay Bridge gets the pit quad 542 and the box, so the race gives two pit stops, as on Big Forest and Acropolis.
- Pack versions: the pack with all courses 7, the custom pack 3. So the program builds them again.

A custom track gets a pit stop from the setting `pit` of `track.ini` (`docs/CUSTOM-TRACKS.md`, "A pit lane"). The model has the lane: road beside the road of the race, with a gap in the ground between them for the pit wall. The importer finds the lane in the stretch of the setting and gives its path and the box to the PS2 course path, as the PS2 disc does for Island (`custom.pit_lane`). Three changes of the builder hold only for such a lane, so Island does not change: the height of the lane comes from the road beside it, the path of the lane goes on into its mouth and its exit, and no verge or wall of the road lies over the lane. `tools/vr/custom/sample_track.py OUT NAME SIZE --pit` writes a sample with a lane on the left of the start straight.

The test driver has a switch for a pit stop: `VR_PILOT_VIA="x z x z ..."` gives points that the car drives through after `VR_PILOT_VIA_LAP` laps, at `VR_PILOT_VIA_SPEED` or slower. `VR_LOG_PIT=1` prints each change of the pit stops left, the handler and the sub-state of the player's car. The last line of a drive gives "pit stops N of M".

The tests (2026-12-01):

| Test | Result |
| --- | --- |
| The pack with all courses (`/home/pc/vr-sets/tools/pit-unified.sh`, from the stage file, 4 minutes) | The pack test lists the 15 courses |
| Bay Bridge, the test driver into the pit on lap 2 | The stop starts at race frame 6340 on quad 543 at 157 km/h. The car parks on the box at 6552. The crew works for 440 frames, and the car is free at 6994. The stops left go from 2 to 1, and the clock gets 384 (12 seconds) at the release. These are the numbers of a stop on the arcade's own courses |
| Bay Bridge, the strict lockstep test through the stop | 0 interpreter calls, the RAM the same as the interpreter's |
| Bay Bridge, the test driver on its line, 9,000 frames | No stop. The laps (3,344 and 3,014 frames) and the other drivers (0 frames stopped, 7 frames in a fast turn) are the same as in a pack without the pit stop |
| The drive test (`--drive 1200`, 32 races) against a pack from the same stage file without the pit stop | 30 races give the same car records. The two races of Bay Bridge differ, as they must: the player's record holds its pit stops (2, before 0), and cars of the grid stand on the new quads |
| The identity gates (`/home/pc/vr-sets/tools/pit-gates.sh`) | The PS2 pack and the Saturn pack are identical to their references, 50 files each |
| The custom pack with the sample PIT LONG (lap 3,344 metres, `pit = 0.003 0.069 left`) and SAMPLE RING (`/home/pc/vr-sets/tools/pit-custom.sh`, 5 minutes) | The pack test lists the 5 courses. Bay Bridge in this pack gives the same stop as above |
| PIT LONG, the test driver into the lane on lap 2 | The stop starts at race frame 3816, the car parks at 4082 and is free at 4524, the stops left go from 2 to 1. The strict lockstep test through the stop: 0 interpreter calls |
| PIT LONG, the other drivers | 0 frames stopped and 144 frames in a fast turn, with the stop and without it |
| The builder tests of `extended/tests/test_baypit.py` | 4 pass |

Pictures in the program, hidden, with `VR_TEST_AUTOPILOT` and the same switch (`/home/pc/vr-sets/tools/pit-shot.sh`): `study/pictures/51-bay-bridge-pit-work.png` (PIT WORK on Bay Bridge, the crew round the car, the START gantry ahead), `52-custom-track-in-its-pit-lane.png` and `53-custom-track-pit-work.png`.

Found on the way: the code map of the program (`assets/games/vr/vr_map.txt`) did not have 17 entries of the game's pit code. A pit stop with no damage ran 327 to 354 calls on the interpreter (ff250a, ff2520, ff2531, ff254f), and the stop with damage that the drive test makes on Metropolis 426 calls (ff276c to ff6526). Big Forest and Acropolis use the same code. The entries are in the map now, and the strict lockstep test passes through these stops with 0 interpreter calls. The lockstep test also wrote the clock of `VR_TEST_TIME` on the native machine only: now on both.

Not proved, or limits:

- The project owner's drive, and a stop by a person in the program.
- A stop in linked play (5 stops): each cabinet's car parks on the same box.
- The pit pair is 13 units wide. A player who cuts the bend before the line far to the left can touch it and get a stop that he did not want, while stops are left. The test driver on its line never touched it.
- The game puts its spare tyres (the object at `[0x50138c]`) at the box of the host template. For Bay Bridge that is the origin of the map (stage 4 findings, section 9). It was not seen in the pictures.
- A custom lane: the ground on the outer side of the lane is not a part of the collision. A car that leaves the lane there falls for some frames and the game puts it back (seen one time in a test, at the mouth).
- A custom lane near the start line: the test driver, 4 units left of its line, passed other cars on the left at the start, drove into the lane and got a pit stop.
- On the short sample with a lane (PIT RING, 2,243 metres), one other driver stood still before the start line after its first lap, in two runs. With the same sample and the lane clearing off (a test build), no driver stood. On the long sample, no driver stood in four runs. The cause is not known. The guide asks for a lap of 3,000 metres or more with a lane.
- No test race made a stop in the reverse race of a custom track.

Seen in his screenshot of the result screen on Bay Bridge, and not in his list: large brown letters lie across the picture. This is not a fault. The letters are the words GAME OVER of the arcade game, in the middle of their animation: the project owner said so on 2026-11-30.

### The fork and the real pit lanes (report 24)

His words of 2026-12-01: "No pit lane and no fork". What it meant on 2026-12-02: the three tracks in his tracks folder (Interlagos, Monaco and Suzuka) had a pit building and no pit lane. The track format had no fork: the builder makes the collision again from road pieces along the line, so road far from the line was not ground for a car.

How the fork works:

- The format (his choice of 2026-12-02): the line of the second route in `fork.txt` (`fork2.txt` to `fork4.txt` for more), or a model object of edges with a name that starts with `fork`. The line goes from the road to the road. The builder finds its race direction (`custom.fork_lines`). See `docs/CUSTOM-TRACKS.md`, "A fork".
- The road of the fork: road faces beside the road, past its edge, and nearer to the line of the fork (`custom.fork_road`). They get a kind of their own (`ps2course.FORK_KIND`). So the road band of the course stays as wide as the road, and its verge stops at each road.
- The pieces: along the fork, every 6 units, the road band across it (`ps2course.fork_pieces`). Where the fork leaves the road, this band is the road and the mouth together, so no hole is between them. The tarmac quads, the verges and the walls are as the lap's. A wall farther than the end of the ground beside a band is not a wall of that band (`ps2course.open_to_road`): the verge ends at the other road there.
- The lap: each tarmac quad of a fork gets the road point at the same part of the lap from the split to the join (`ForkPieces.credits`, `road.road_tables` with `credits`). The walk of the other quads does not see them, and no link of a road point names them. The reverse race gets its own credits. The tarmac of the forks follows the lap's, before the pit lane.
- The other drivers keep the line. The HUD map outline gets each fork, as it gets the pit lane (not seen in a picture).
- A track with no fork converts as before: the sample ring and the pit sample give the same collision, segments and lines with the old code and the new code.
- Pack version: the custom pack 5.

How the real pit lanes work (`tools/vr/custom/real_track.py`, `pit` of `CIRCUITS`): a lane of 11 metres beside the start straight, on the side of the real lane of the map data, 2.5 metres outside the barrier of the road. The barrier is the pit wall, and the gap gives the wall of the builder. In the mouth and the exit the road widens out to the lane. The pit building stands behind the lane. The real lanes of the map data do not keep to the rules of a lane for the builder: the lane of Interlagos is 1,430 metres long and goes across the start line, and the lane of Suzuka is 14 metres from the middle of the road.

The tests (2026-12-02):

| Test | Result |
| --- | --- |
| The builder tests of `extended/tests/test_fork.py` | 6 pass (one of them makes the three real circuits). The tests of the PS2 course path, the road tables and the reverse tables give the same results as before the change |
| The custom pack with FORK LONG (`sample_track.py --fork --pit`: a lap of 3,358 metres, a fork of 570 metres with grass between the routes, and the pit lane) | Built in 6.5 minutes. 95 tarmac quads on the fork (quads 213 to 307), credited the road points 84 to 139 of 334. Each point of the road of the fork is over a quad. The road of the course stays 12 units wide beside the fork |
| FORK LONG, the test driver on the line, 11,000 frames | 3 laps (3,622, 3,072 and 3,282 frames). The other drivers: 0 frames stopped, 187 frames in a fast turn. The car touches fork quad 213 only, at the split, where the band of the fork covers the road too |
| FORK LONG, the test driver through the fork on lap 2 (`VR_PILOT_VIA`, 150 km/h or slower) | The car drives 92 of the 95 fork quads in their order. 3 laps (3,622, 3,530 and 3,066 frames). The first checkpoint is in the part of the fork: the clock gets its time at fork quad 260, and the second checkpoint and the line count after the fork. The other drivers: 0 frames stopped, 184 frames in a fast turn |
| FORK LONG, the strict lockstep test through the fork, 6,000 frames | 0 interpreter calls, the RAM the same as the interpreter's, 91 fork quads driven |
| The pack with the three real circuits and their lanes (`real_track.py all`, then the custom pack) | Built in 15 minutes. The importer finds each lane: Interlagos 121 points, Monaco 160, Suzuka 114 (3 metres a point) |
| Interlagos, the test driver into the lane on lap 2 | The stop starts at race frame 9,454, the car parks on the box at 9,854, the crew works for 440 frames, and the car is free at 10,296 with 384 more on the clock. The strict lockstep test through the stop (10,500 frames): 0 interpreter calls, the RAM the same as the interpreter's |
| Monaco and Suzuka, the test driver into the lane | 1 stop of 2 on each |
| The three circuits on the line, 12,000 frames, against the pack of 2026-12-01 with no lane (`/home/pc/vr-sets/m11/real-pack`) | Interlagos: 0 frames of stopped drivers on both. Suzuka: 7,736 against 7,690. Monaco: 20,484 against 4,156, at the same place (about 450, 650, the hairpin of open point 3 of the real circuits): two drivers stand there from race frame 1,800, and one in the older pack. The place is 1,300 units from the lane, and the player does not change the count. This is the fault that was there before, not a fault of the lane |
Not proved, or limits:

- His drive.
- No test race went through a fork in the reverse race.
- The builder finds the road of a fork by its place. A road of the course that changes its width beside the fork, or large faces at the split, can give road of the course to the fork. The guide asks for the same width and faces of 20 metres or less.
- The road tables give the pitch and the roll of the road of the course at each road point. A fork at another height or slope than the road beside it was not tested.
- The lanes of the real circuits: no picture in the program, and no stop in a reverse race.

## Upstream merges

### 2026-12-02: model1-recomps 88d38bf and Extended v0.6.1

The project owner asked: "merge the extended and recomp repos into ours and solve any conflicts".

- `svera/model1-recomps` 88d38bf: reflections on the rival cars in the ray-tracing mode, the car body in the rear view, no scenery leak between courses, and the job count of the Windows package script (our pull request 60). One conflict: `tools/win/package.sh`. Upstream took our change with a shorter comment. The merge keeps the upstream text.
- `ppeltriaux/virtua-racing-extended` 3b56151 (v0.6.1), as a subtree merge into `extended/`: the CAR SELECT screen and the four other PS2 cars in pack 2 (`--pack ps2`). The builder converts the cars from the PS2 disc and writes them into the ROM program. `--no-cars` builds the PS2 pack of v0.5.
- The upstream cars use the new package `extended/vrtools/arcade/cars/`. A package and a module with the same name cannot be in one folder, so our module `cars.py` (M7, the car directory of the unified pack) is now `cardir.py`.
- Two conflicts in the builder: `pack.pack_set` and `cli.build_pack_set`. The merge keeps both car systems. Pack 2 gets the upstream cars. The unified and custom packs get our car directory (`Pack.cars`). `cli.py` calls `RomSet.with_room` only when the pack asks for room. `tests/test_cars_cli.py` replaces `write_backdrops` in its stand-ins.

The rival liveries of batch 9 and the upstream reflections do not overlap. Our liveries apply only to the cars of our directory. The upstream reflections find only the body models of the arcade car table.

Tests of the merge:

| Test | Result |
| --- | --- |
| The unified pack from the merged builder (the conversions from the stage file of `r20-a`) | Identical to `r20-a`: 54 members and the same 11 backdrop pictures. So `UNIFIED_VERSION` stays 12 |
| The PS2 pack with `--no-cars` | Identical to the reference PS2 pack: 50 members |
| The PS2 pack with the upstream cars | Built in 32 minutes on this PC. The program ROM changes, as expected |
| The M13 tests on the new unified pack | 32 races, 0 car hashes differ from `r20-a`. Lockstep: 32 races equal to the interpreter, with 0 interpreter calls |
| RELODY level 2 in C++ (`VR_TEST_RELODY2=1`) | 32 races, 0 car hashes differ |
| `vr_gameplay_test` (unit tests) and `model1_video_test` (unit tests, part order, the ray-tracing tests, the rival livery reflections on the ROM, the full ROM set) | Pass |
| The builder tests (2553) | 8 fail. The same 8 fail before the merge: old stand-ins that do not know the arguments of vr-complete (for example `saturn_cue`), and `test_slice_quads_overlap_along_the_road` |
| The PS2 pack with the upstream cars in this program | The drive test passes (14 races). The strict lockstep test fails: in each race, 305 to 434 calls of the new car code (the first at 28C340) run in the interpreter, not as native code |

Decision: the program builds the PS2 pack with `--no-cars` (`src/host/main.cpp`). So the PS2 pack stays the same as before the merge. The upstream cars stay in the builder for MAME. To use them here, the native code must cover their code first (a later step).

Open: a drive of the project owner with the rival reflections in the ray-tracing mode.

The 8 builder test failures, corrected after the merge:

- Four stand-ins of `build_pack` did not take `saturn_cue` (M13). They take it now.
- `bands_for(5)` is valid since M11 (a wheel of 4 entries). The test uses 3.
- The polygon address 0x400000 is valid since the 32 MB extension (M6b). The test accepts it.
- `RomSet.to_files` split a small test set at the board size. It now uses the length of the set when the set is shorter. A real set is never shorter, so its files do not change.
- `test_slice_quads_overlap_along_the_road` also fails in upstream. Upstream set `OVERLAP` to 0 and kept the old test. The test now checks the length only.

The 8 tests and the 16 test files that write sets pass.

## Rules for this repository

- No game data in the repository. The builder and the program read the player's own files.
- Keep the two upstream projects mergeable. Change `extended/` only where a milestone needs it, and keep each change small.
- Each feature that depends on an address of the arcade program gets a note for option B. See `docs/OPTION-B.md`.
- A long job gets a time cap and a visible status.
- Order of work (the project owner, 2026-11-30): put each main feature in place first, then make the program faster. Write a speed fault or a picture fault in "Faults to correct after the main features", and do not stop a milestone for it.

## Faults to correct after the main features

The project owner drove the mixed pack on 2026-11-30 (Beltway in rain, cockpit view, more than one lap) and found these faults.

| Fault | Where | What is known |
| --- | --- | --- |
| The frame rate falls from about 60 to about 12 to 15 frames a second, and stays there until the car leaves the part. On each lap. | Beltway in rain, the city part with the overpass. Other parts too, less. | Found and corrected 2026-12-01. In rain the game runs code from its work RAM, about 18 calls a frame. For each call, the runtime read the whole RAM code range (32 KB) byte by byte through the bus. It did this to find the compiled copy. Each instruction of that code also checked its bytes through the bus. Correction (`src/rt/native.cpp`, with `v60_bus::direct` in `src/core/mame_shim.h` and `model1::direct`): both checks compare the work RAM in place. The same race, measured in the same hour: before, rain needed 14.3 ms of emulation a frame (worst 32 ms). The program fell to 27 frames a second. After, rain needs 4.7 ms (worst 7.4 ms), as dry weather does. The program stays at 56 frames a second or more. The strict lockstep test on Beltway passes. The 32 races of the 15 courses give the same car hashes. A faster emulated CPU (a study) did not help: that CPU was not the limit. Found later the same day, on upstream `vr-extended`: there, rain is not slow. Its map has no RAM code range, so the rain code runs on the interpreter, at about 1 ms a frame more than dry. The slow path came from our own line `ram 522000 52a000` in `assets/games/vr/vr_pack_map.txt`. So the fix repairs a cost of this project. The same fix for upstream waits on the branch `vr-extended-rain-speed` (e134ceb) of the fork, for a later pull request with the newer Extended sets. His drive is open |
| The test driver runs out of time on the 32X courses | Highland and Sand Park, in the Arcade and 32X set and in the 15-course set. By the cause, each kit course on the host Bay Bridge or Acropolis | Found 2026-12-03 in the cup tests of row 30. The project owner: "it may be that the test driver simply sucks at driving". The study found two causes. (1) The time limits. `time_records_for` in `convert/race.py` scales each time extension by the road points of its sector. A kit course has about 10.0 units for each road point. Big Forest has 10.18, Bay Bridge 7.96 and Acropolis 7.36. So a kit course on Bay Bridge got about 79% of the time for its length, and on Acropolis about 72%. Sand Park has 1.30 times the points of Bay Bridge, but 1.65 times its length. A player got the same short time. (2) The test driver was too careful. It stayed within 10 units of the line. A sweep of `VR_PILOT_CAUTION` and `VR_PILOT_BRAKE` made a lap 17% shorter on Highland, 13% on Sand Park and 7% on Bay Bridge. At a caution of 0.3 the car went 28 units off the line. The cup test of 2026-11-30 ran before M13 step 6 changed the two courses, so it is not a fair base. A clue for the other drivers: they count their line in road points too, and kit points are 25% to 38% longer. This can cause their faults on custom tracks. Not tested yet. Correction, 2026-12-03 (the project owner: "Yes, all kit courses"): `ps2entry.distance_factor` multiplies the time of each kit course by its units for each road point over those of its host. `VR_TIME_BY_POINTS=1` gives the old rule. The test driver now has a caution of 0.5 and a brake of 8 (0.7 and 5 before). Set versions: unified 17, custom 12, Arcade and 32X 2. A PS2 set gets the new times only when the player builds it again. Tests, 2026-12-03: the Arcade and 32X set built with time factors 1.255 (Sand Park) and 1.357 (Highland). The pack, drive and lockstep tests pass. A lap now adds 51 s on Sand Park and 35 s on Highland (40 s and 26 s before). The arcade courses ask for 104 to 107 units each second, and the two 32X courses now 107 and 103 (137 and 139 before). The test driver's race lasted 47% longer on Highland and 27% longer on Sand Park. It still did not finish the 32X Cup, with each of the two 32X cars. On the arcade Bay Bridge it also runs out of time, in lap 4. Its lap there is about 48 s, and the game gives about 42 s for each lap. So what is left is the pace of the test driver, on all courses. The pace study, 2026-12-03 (the project owner: "Yes, start it"). The test driver now measures its bends and its braking distance in units, not in road points (`by_distance`). It steers at a point 0.2 units ahead for each unit of speed, from 24 to 64 units (`look`). A bend that turns less than 0.06 radians over 24 units does not slow it (`dead`). It keeps the accelerator at 0x80 when it is faster than its target (0x30 before, and the car lost speed). Its caution is now 0.35. With 4 cars, the mean lap is 7.1% shorter than with the values of the time correction. On Big Forest, Sand Park and Highland it is at or near the lap of the winner. It is still slower on Bay Bridge (2726 frames against 2500) and on Acropolis (3592 against 3240). A chord rule that steers at the end of a straight part of the line was worse, and is not in the code. `VR_TEST_CARS` gives the count of cars for a test. 1 car does not start a race, 2 cars stop the game with a CPU fault, and 4 cars work. Tests: the drive and lockstep tests pass on the Arcade and 32X set (12 races, 0 interpreter calls). The two pit stop tests pass (1 pit stop of 2, lockstep). In a timed race with 16 cars, the test driver still runs out of time on all 5 courses: Big Forest in lap 5 (about 3 s short), Bay Bridge and Acropolis in lap 4, Sand Park in lap 3, Highland in lap 5. In the 32X Cup with the Stock car, it finished Highland 6th and ended the cup 8th with 8 points (16th with 0 points before). With the 32X Prototype it finished no race. Sand Park: its lap is near that of the winner, but the time ends in lap 3. So the time for its slow bends is too short, also for the game's drivers. Time by length does not count the bends. Open: the clue of the road points for the game's drivers, and the time of Sand Park. The clue of the road points, 2026-12-03 (the project owner: "Step 4 first"). `VR_ROAD_SPACING` in `convert/lap.py` gives the distance between two road points of a converted course. It is for a study only, and the default is 10 units. A second Arcade and 32X set has road points every 8 units (`/home/pc/vr-sets/m6/a32x-pack-sp8`). Sand Park has 681 points in it (545 before), and Highland 443 (354). The time is the same, because the time factor follows the length. 16 cars raced 3 laps with no time limit (`/home/pc/vr-sets/tools/road-spacing.sh`). Bay Bridge is the control: 8786 frames and 9 spin frames on both sets. So the races repeat exactly. On Sand Park the spin frames of the game's drivers fell from 116 to 59. At the end the winner was about 600 units further on. On Highland the spin frames rose from 172 to 4346. Drivers 8 and 7 caused 4128 of them. Driver 8 turned on its grid place at (-313, 62) for the full race. Driver 7 stopped at the same place from frame 866. The other drivers had 218 spin frames (95 with 10 units). So the test does not confirm the clue. The game's drivers act on the point spacing, but not in one direction. Also, the test is not clean. The grid of the game puts car k on road point k. The converter also has values in points: `LANE_TAPER`, `SHIFT_TAPER`, `FACE_GAP`, `BARRIER_SPREAD` and `GRID_CLEAR_OF_COURSE`. A clean test must first scale these values with the spacing. The clean test, 2026-12-03 (the project owner: "Clean test first"). The converter values that count road points now scale with `VR_ROAD_SPACING` (`lap.road_points` and `lap.per_road_point`). These are `FACE_GAP`, `BARRIER_SPREAD`, `MEDIAN_MIN_RUN`, `LANE_REACH`, `LANE_START_CLEAR`, `LANE_TAPER`, `SHIFT_MIN_RUN`, `SHIFT_TAPER`, `SHIFT_GRID_CLEAR`, `BAND_LAP_WINDOW`, `GRID_CLEAR_OF_COURSE`, `START_GATE_NEAR`, `SEGMENT_WINDOW`, `SEGMENT_BACK` and `GRID_POINTS`. At 10 units they keep their values. A build with the default has the same 30 files, byte for byte, as the set before. A correction to the first test: on a kit course `pack.two_row_grid` sets the grid, not the car table of the game (TWO_ROW_GRID, report 14). It puts two cars of one line 2 points apart. Results with 16 cars and 3 laps (`/home/pc/vr-sets/tools/road-spacing-clean.sh`): Sand Park gives the same race as without the scaled values (116 and 59 spin frames). Highland with 8 units gives 2402 spin frames (4346 before the scaled values, 172 with 10 units). Drivers 7 and 8 (both on line 4) spin first at (-210, 536) near frame 830. Then they stay at (-314, 63), point 23 of line 4, to the end. This place is the main spin place of Highland with 10 units too: 81 of the 95 spin frames of the other drivers. Probably it is the church bend of report D2. Away from it the spins went from 14 to 50. The winner of Highland was about 175 units further on at the end with 8 units. Result: the distance between the road points is not the main cause of the faults of the game's drivers. On Sand Park shorter points help. On Highland one place causes most spins with each spacing. Next for D2: the line and the walls at (-314, 63). |
| The car shows below the road | Some parts of Beltway | The car does not fall and the race continues, so the collision is correct. Only the picture is wrong. The cause is not known. Not reproduced 2026-12-01: a recorded lap of Beltway with the test driver in the chase view (dry, the pack with all courses) shows the car on the road in each frame of a sheet of one frame each 2 seconds. His first report came from the mixed pack and the cockpit view. Needs his check: the lap time where it happens, and the camera. |

To do before a correction: measure the frame time and the count of scenery records for each road point, in the normal PS2 pack and in the mixed pack, dry and in rain.

A first measure, 2026-11-30 (`/home/pc/vr-sets/tools/m8-frame-time.sh BELTWAY rain NAME`): the program drives a race by itself in a hidden run (`VR_TEST_AUTOPILOT=1`). It prints its timing for each 120 frames (`M1_PERF=1`), with the road point of the driver. The test used the unified pack on Beltway for 9,000 frames. No other heavy job ran on the computer.

| Road | Emulation time of a frame, average | Slowest 120 frames: average, 95 % and longest frame | Drawing time, average |
| --- | --- | --- | --- |
| Dry | 2.4 ms | 3.5 ms, 8.3 ms, 11 ms | 5.5 ms |
| Rain | 5.8 ms | 12.3 ms, 20 ms, 68 ms | 5.9 ms |

- The slow parts in rain are the road points 58 to 71 and 270 to 312 of 407. They are slow on each lap.
- The time is emulation time: the program runs the game code and the TGP. The drawing time is almost the same on a dry road and in rain.
- A frame has 16.7 ms. In the slow parts, 5 % of the frames need more than 20 ms for the emulation only, and single frames need 64 to 68 ms.
- The project owner saw 12 to 15 frames a second. During that drive a build used 3 of the 4 cores. So the loss on a free computer is not known.
- Not measured yet: which code uses the time. It can be the rain code of the weather module, the TGP, or the scenery records. The same race in the normal PS2 pack is also not measured.

## Memory of a long cup

Measured 2026-12-03 (`/home/pc/vr-sets/tools/leak-cup.sh`, the GTX 1050): a hidden Grand Championship of 15 races, 40 cars, RELODY level 2 with its four changes, on the pack `mc-m`. The memory of the program was 777 MB after race 1, 803 MB after race 5, and 803 MB after race 15. So it does not grow from race to race. On the way, an older test pack (before more cars, step 4) stopped the cup when the player ended a race in place 20 or lower: the end screen of that pack had no digits for those places. The packs of today have the fix, so the program has no fault there.

## Known limits now

- The build progress is the elapsed time only. The builder reports nothing until it ends (M4 changes this).
- A build stops when the player closes the program. It starts from zero the next time.
- Linked play (split screen, LAN) races the three arcade courses only, in each pack.
- A development build needs Python 3.12 or later with numpy for the builder. A package with the packed builder does not.
- A pack build takes 10 to 25 minutes on a slow computer.
- Found by the release test of the Linux package, 2026-11-30: the packed builder failed on Highland and Sand Park. `deluxe32x.py` used the cross product of numpy for vectors of two dimensions, and numpy 2.5 does not have it. The tests of M13 step 6 ran with the Python of the system (numpy 2.3, which only warns), and each packed builder has numpy 2.5. The line is now a formula, and the two courses give the same ground, walls and line on the two numpy versions. A rule from this: run a builder test with the Python of the packed builder too.
- The 32X ROM can be the Japan version (CRC32 0908E888) or the USA version (CRC32 7896B62E), since 2026-12-01. With the two ROMs in the ROM folder, the program uses the Japan ROM. Another 32X ROM gets a log line and is not used.
  - Only three tables are at other places in the USA ROM (`deluxe32x.SHIFTS`): the car models (+4 bytes), the line tables (-0x1000) and the start grids (-0x8000). The course grids, the palettes, the road grids and the road cells are at the same places. A search of each Japan table in the USA ROM found them.
  - The data in the tables differs, as The Cutting Room Floor says for the Japan version: cows on Acropolis (92 faces only in the Japan ROM), a tractor on Highland, a more complex and narrow turn near the end of Sand Park (240 road sections in the Japan ROM, 230 in the USA ROM), and a new sky for Bay Bridge (this project does not read the 32X sky yet). The start grids of Bay Bridge, Acropolis, Highland and Sand Park also differ. The three cars are equal.
  - Test of 2026-12-01: the unified pack with the USA ROM (`/home/pc/vr-sets/m6/unified15usa`, 84 minutes beside another job) has 15 courses and 10 cars, and the pack test passes. `/home/pc/vr-sets/tools/usa-drives.sh`: the autopilot drives a lap of Highland and of Sand Park on lines 0, 6 to the left and 6 to the right, on the Japan pack and on the USA pack. Highland: the same frames on the two packs. Sand Park USA: a full lap on each line, 5,330 to 5,588 frames, the other drivers never stop.
  - Open (USA Sand Park): on a line 6 to 8 units to the right of the racing line, the height of the player's car is -0.1 for two frames, two times in a lap: at (-485.9, -105.4) and at (390.0, 283.3) in the frame of the drive test (`VR_LOG_LOW=1`). The speed stays at 188 km/h. The Japan pack has no such frames. The ground of the course has triangles at the two places, and the split lines are far from them. The cause is not known yet. It needs a drive by a person to see if it shows on the screen.
- Seen one time, 2026-11-30: 2 seconds after the program closed during a build, a process of the packed builder was still there. Not checked: if it ends by itself. The packed builder is two processes (a start program and Python), and the program stops the first one.
