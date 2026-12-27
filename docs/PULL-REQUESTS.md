# Pull request candidates

Read "The short list" at the end first. Then decide the open point of each candidate.

This is a research note of 2026-11-30 for the project owner. It answers his report 8 in `docs/ROADMAP.md`.
When this note was made, nothing was sent. The section "What went out" lists what went out after it. Each step to another project needs his word first.

## What went out (2026-11-30)

The project owner approved each text before it went out.

| Item | Where | State |
| --- | --- | --- |
| E1: `assign_colours` keeps the nearest palette entry of each colour | [ppeltriaux/virtua-racing-extended, pull request 9](https://github.com/ppeltriaux/virtua-racing-extended/pull/9) | Merged 2026-12-20 |
| R1: the job count of the Windows package script on Linux | [svera/model1-recomps, pull request 60](https://github.com/svera/model1-recomps/pull/60) | Merged 2026-12-01. His review asked that `JOBS=00` gives the fallback too: corrected in a second commit before the merge |
| A hello message to the author of the runtime, with the question for R2 | [A comment in issue 44 of svera/model1-recomps](https://github.com/svera/model1-recomps/issues/44#issuecomment-7298764555) | Posted |
| A hello message to the author of the builder | [A comment in issue 2 of ppeltriaux/virtua-racing-extended](https://github.com/ppeltriaux/virtua-racing-extended/issues/2#issuecomment-7298765005) | Posted |
| R2: the course cursor for an Extended wheel | [svera/model1-recomps, pull request 64](https://github.com/svera/model1-recomps/pull/64), on the branch `vr-extended` | Merged 2026-12-01 into `vr-extended` |
| R3: the game RAM stays the same with Full draw distance (`vr_gameplay_test` failed in `rom_draw_distance` on every PC) | [svera/model1-recomps, pull request 67](https://github.com/svera/model1-recomps/pull/67), on the branch `vr-draw-distance-ram` | Merged 2026-12-03. Sent 2026-12-01 with his word ("Write the PR"). It reverses the design of 94a8e0f: far props are drawn from saved state and do not move |
| R4 (held): the RAM code check compares work RAM in place | Branch `vr-extended-rain-speed` (e134ceb) in the local clone of the runtime, not pushed | Held 2026-12-01. On upstream it gives no gain today: its VR map has no RAM code range. It goes out with a later pull request that loads the Extended sets with rain (v0.4 and later) |
| R7: the crash when player 2 leaves a split screen session (roadmap report 21) | [svera/model1-recomps, pull request 75](https://github.com/svera/model1-recomps/pull/75), on the branch `fix-split-screen-join-gpu` | Merged 2026-12-06. Sent 2026-12-05 with his word ("Yes, open the PRs"). Upstream `main` crashed in 2 of 2 runs, the branch in 0 of 2. The review of 2026-12-06 asked for changes: a failed compositor of the joining cabinet replaced the shared renderer (confirmed, a crash in `wait_targets`). Answered 2026-12-06 with commit 269d91e: a joining cabinet never replaces the renderer, and draws on the CPU if its compositor fails. A new case in `split_screen_test.py` |
| R8: a hidden window waits for the GPU after each present | [svera/model1-recomps, pull request 76](https://github.com/svera/model1-recomps/pull/76), on the branch `hidden-window-gpu-wait` | Merged 2026-12-06. On lavapipe, a hidden run of 7200 frames peaked at 1606 MB on `main` and at 763 MB on the branch |
| R9: HUD groups in a wide view are drawn after all clears | [svera/model1-recomps, pull request 77](https://github.com/svera/model1-recomps/pull/77), on the branch `fix-hud-pin-draw-order` | Merged 2026-12-06. A new case in `hud_edge_pinning` fails on `main` and passes on the branch |
| R10: the menu cursor taken by a row under a mouse pointer at rest | [svera/model1-recomps, pull request 88](https://github.com/svera/model1-recomps/pull/88), on the branch `menu-pointer-at-rest` | Merged 2026-12-12. Sent 2026-12-10. A new case in `menu_scroll_checks` of `host_graphics_test` |
| R11: the wheel on the COURSE DIRECTION and COURSE WEATHER screens of an Extended set | [svera/model1-recomps, pull request 94](https://github.com/svera/model1-recomps/pull/94), on the branch `wheel-direction-weather-ext`, into `vr-extended` | Merged 2026-12-11. First sent 2026-12-11 as [pull request 89](https://github.com/svera/model1-recomps/pull/89) against `main`. His review asked for `vr-extended`, so pull request 94 replaced it and 89 was closed with a reply. A new case in `vr_gameplay_test` |
| R12: settings changed outside the menu are saved at once | [svera/model1-recomps, pull request 90](https://github.com/svera/model1-recomps/pull/90), on the branch `settings-saved-outside-menu` | Merged 2026-12-11. Sent 2026-12-11. His review asked that `settings_dirty` is cleared only after a save that works. Answered 2026-12-11 with commit aaa6115 |
| R13: the expected accelerator value in the replay input icon test (`vr_local_host_test` failed on `main`) | [svera/model1-recomps, pull request 98](https://github.com/svera/model1-recomps/pull/98), on the branch `fix-replay-pedal-icon-test` | Merged 2026-12-12. Sent 2026-12-11 with his word ("Yes, send it"). The assert of e7d54fb expected 103 / 207, but the calibrated range 0x38-0xc0 of 6f22c5d gives 178 / 255. Upstream CI does not run this test |
| E10: three collision test values that later phases of the converter made out of date | [ppeltriaux/virtua-racing-extended, pull request 10](https://github.com/ppeltriaux/virtua-racing-extended/pull/10), on the branch `collision-test-values` | Merged 2026-12-20. Sent 2026-12-11 with his word ("Yes, send all four"). Tests only |
| E2: a process for each Saturn course, and an optional cache (issue 4) | [ppeltriaux/virtua-racing-extended, pull request 11](https://github.com/ppeltriaux/virtua-racing-extended/pull/11), on the branch `parallel-saturn-build` | Merged 2026-12-23 (v0.7.2). Sent 2026-12-11 with his word ("Yes, send all five"). The Saturn set took 31 minutes, 14.6 minutes with 3 workers, and 1.8 minutes from the cache. The set has the same 45 members |
| E11: rain under the pits roof, each streak end inside the exit opening | [ppeltriaux/virtua-racing-extended, pull request 12](https://github.com/ppeltriaux/virtua-racing-extended/pull/12), on the branch `pits-roof-rain-leak` | Open. The author asked on 2026-12-23 for a cheaper roof, so that the rain after the roof stays as in v0.7.1. On 2026-12-26 the author asked that the branch starts from v0.7.3. Sent 2026-12-11 with his word ("Yes, send all five"). The port of 1fd9233 of this project |
| E12: fewer road holes, and no grass verge over the tarmac | [ppeltriaux/virtua-racing-extended, pull request 13](https://github.com/ppeltriaux/virtua-racing-extended/pull/13), on the branch `road-holes-verge` | Merged 2026-12-23 (v0.7.2). Sent 2026-12-11 with his word ("Yes, send all five"). The test limits for Alpine and Pacific Coast use the counts of v0.7.1 |
| E13: Alpine and Pacific Coast run the way of their road arrows (issue 7) | [ppeltriaux/virtua-racing-extended, pull request 14](https://github.com/ppeltriaux/virtua-racing-extended/pull/14), on the branch `alpine-pacific-direction` | Merged 2026-12-23 (v0.7.2). Sent 2026-12-19 with his word ("Yes, open it"). On v0.7.1: the direction fix, three faults of the new laps and a reverse pit rule (C1b). The port of 0af7e2b of this project |
| E14: MOUNTAIN's name on COURSE SELECT of the PS2 set has no black pixel (issue 7) | [ppeltriaux/virtua-racing-extended, pull request 15](https://github.com/ppeltriaux/virtua-racing-extended/pull/15), on the branch `mountain-name-pixel` | Open. Sent 2026-12-23. The author wants it in the next release that changes the PS2 set, because it changes the link signature of that set (2026-12-26). v0.7.3 gave a conflict. It is solved (60c0540, 2026-12-26) |
| A reply in issue 7, with a request for a review of pull requests 9 to 14 | [A comment in issue 7](https://github.com/ppeltriaux/virtua-racing-extended/issues/7#issuecomment-7876528519) | Posted 2026-12-19, text approved by him |
| E2 after E13: pull request 11 merged into the head of pull request 14, with their conflict in `tencourse.py` solved | [A comment in pull request 11](https://github.com/ppeltriaux/virtua-racing-extended/pull/11#issuecomment-7879834644), and the branch `parallel-saturn-build-after-14` (e384a3a) on the fork | Posted 2026-12-20 with his word ("Yes, all three"). On e39d60a the build of the 7 Saturn courses gives the same set and the same reports: 43 minutes with 1 process, 18.6 minutes with 3 workers, 1.8 minutes from the cache |

- The branches are in two forks of the project owner: `brunodpoliveira/virtua-racing-extended` and `brunodpoliveira/model1-recomps`.
- Each commit has the noreply address of his GitHub account, and a `Co-Authored-By` line for the AI coding assistant.
- Each text says that the work was made with an AI coding assistant.

## Words

| Word | Meaning |
| --- | --- |
| Runtime | `svera/model1-recomps`, the program that runs the arcade game. This repository is its fork. |
| Builder | `ppeltriaux/virtua-racing-extended`, the Python tool in `extended/`. |
| Class (a) | A correction or a small improvement that the other project can use as it is. |
| Class (b) | A feature that needs a talk with its author first. |
| Class (c) | A change for this project only. |

## What I compared

- The runtime: the commit `557d632` against `4ec9879` (the last commit of this project), outside `extended/` and `docs/`.
- `557d632` was the head of the runtime on 2026-11-29. The commit `3e6143a` after it is a copy of the branch `vr-extended` of the runtime.
- The work of this project is thus `3e6143a..4ec9879`: 37 files, 4,027 lines added and 23 removed.
- The builder: `extended/` against the local clone at `57e9bcd` (v0.5), with `diff -r`.
- The builder difference: 19 changed files in `vrtools/`, 7 new modules there, and 1 new test. Its documents and tools are equal.
- Another session had changes in the work tree that were not committed. This note does not count them.

## The public state of each repository

I read each repository through the GitHub API on 2026-11-30, with read access only.

| Repository | Branch | Last push | License in its file | Open pull requests | Open issues |
| --- | --- | --- | --- | --- | --- |
| `svera/model1-recomps` | `main` | 2026-11-30 | MIT, copyright mr-finster. MAME code stays BSD-3-Clause | 1 (number 42) | 4 |
| `ppeltriaux/virtua-racing-extended` | `main` | 2026-11-27 | MIT, copyright Pascal Peltriaux | 0 | 8 |
| `matiaszanolli/sega-vr-disasm` | `master` | 2026-09-05 | MIT, copyright "32X Playground Contributors" | 0 | 7 |
| `PokaMilkTea/VirtuaRacingDeluxeEnhanced` | `main` | 2026-11-03 | Its own terms: non-commercial, as PicoDrive | 0 | 8 |

### The runtime

- It is 2 commits ahead of our base: ray-traced reflections and shadows (pull request 58), and a text update. Its release v0.10.0 is of 2026-11-30.
- Those commits change `Makefile`, `README.md`, `src/games/vr/host.cpp`, `src/host/main.cpp` and `src/machine/model1.h`. This project changes the same files. Thus each candidate needs a new base first.
- Pull request 42, "Added support for VR extended", is a draft of the author. Its branch `vr-extended` is 1 commit ahead of `main` and 14 behind, with conflicts.
- The author wrote on 2026-11-30 that Extended support is on his list. He first wants the builder to become more stable.
- Issue 44 asks for the courses and the cars of the 32X and PS2 versions. The author answered that this is a new project of its own.
- Issue 43 and issue 44 have one user report: in the Extended release only 3 new courses can be selected. This is report 13 of our roadmap.
- Issue 37 (MAME ROM sets) and issue 59 (thanks) do not touch our changes.
- Contribution rules: the repository has no such file. Its notes say that a pull request runs eleven test targets that need no ROM, on Ubuntu 24.04.
- Each of its 47 pull requests is from the author himself. So how he handles a pull request of another person is not known.

### The builder

- It did not change after v0.5. Our subtree is at the same commit, so a patch applies with no new base.
- It has no pull request, open or closed, and no contribution rules. Its test workflow runs `pytest` on a pull request. Its `tools/pre-commit` refuses binary files.
- Issue 4: a conversion takes about 30 minutes and uses one core. Our M4 work answers this.
- Issue 5: the built set has other checksums on another processor type (x86-64, aarch64) and on Windows. The reports name two polygon files.
- Issue 8: it is hard to select one course with a gamepad. Its README plans a course selection in steps for the PS2 set.
- Issue 3 asks for a way to edit or make tracks in a 3D tool. Issue 1 asks for the 32X courses. Both are open.
- Issue 7 (Alpine goes the wrong way) and issue 6 (backdrop pictures) do not touch our changes.
- Issue 2 is from the author of the runtime. So the two authors know each other.
- Its README says that linked play is not supported. It plans the direction and the weather in linked play.

### The two 32X projects

- `sega-vr-disasm` has a `CONTRIBUTING.md`. It asks for documentation of the track data format, a track data parser and a car model extractor.
- Its one merged pull request of another person (number 6) added seven documentation files. Its last commit on `master` is of 2026-06-15.
- A code change there must keep the built ROM equal to the USA ROM, byte for byte.
- `VirtuaRacingDeluxeEnhanced` has one build guide in `docs/` and no format notes. Its eight issues are about its renderer and its ports.

### What I could not read

- The community profile of the runtime: the API gives no result for it.
- The review comments of pull request 42. I read its two issue comments only.
- GitHub Discussions, and each private channel of the authors.
- The full text of each workflow file. I read their triggers and their test commands.
- `kazuyette/vr-recomped`, another recompilation that a user named in issue 2 of the builder. I read its description only.

## Before each pull request

- This repository is private, so a pull request cannot come from it. Each pull request needs a public fork of its target, with a clean branch.
- Remove the references to this project from the patch: `docs/ROADMAP.md`, the milestone numbers, and the name `vr-complete` in comments.
- Each commit here has a `Co-Authored-By` line for Claude. The runtime, the disassembly and the 32X renderer say that they use AI tools. The builder does not say.
- Do not put game data in a patch or in a message. An address and a size are facts, and the two projects use them.

## Candidates for the runtime

### R1. The Windows package script: a job count that works on Linux (class a)

- **What it does.** `tools/win/package.sh` calls `make -j$(sysctl -n hw.ncpu)`. Linux has no `hw.ncpu`, so `make -j` gets no number. It then starts each compiler at once.
- **Why the runtime wants it.** Here that build used all the memory of the computer. The patch takes the count from `JOBS`, then `sysctl`, then `nproc`, then 2.
- **Duplicate check.** The `main` branch still has the line. The release workflow of the runtime builds on macOS, so its author does not see the fault.
- **Files and size.** `tools/win/package.sh`, 8 lines added and 3 removed (commit `087a0fc`).
- **Test here.** `JOBS=2 bash tools/win/package.sh vr` builds the Windows package on Linux.
- **To separate.** Leave out the three later lines that copy `vrtools-builder.exe` into the package.

### R2. The Left and Right cursor reaches each course of an Extended wheel (class a, on the branch of pull request 42)

- **What it does.** On the course screen the runtime changes Left and Right into a cursor with 3 places. An Extended wheel has 6 or 10 courses, so the player reaches 3 of them.
- The patch gives the cursor one place for each course, at the middle of the band of that course (`menu_steering::pack_wheel`).
- **Why the runtime wants it.** Users reported this fault in issue 43 and issue 44 of the runtime, and in issue 8 of the builder. The branch `vr-extended` still has the cursor with 3 places.
- **Files and size.** `src/games/vr/controls.h` (39 lines added, 4 removed), 3 lines in `src/games/vr/host.cpp`, 4 lines in `romset.cpp` and `romset.h` (commit `6c04cd2`).
- **Test here.** `vr_pack_link_test` taps Right to the last course and Left to the first, on wheels of 15, 13, 10 and 6 courses. `vr_profile_test` passes for the arcade wheel.
- **To separate.** The patch needs the count of entries and the count of courses on the wheel. Here they come from our pack reader (`pack_entries`, `course_pack_names`, about 60 lines).
- Our test needs a built pack. The checks of the runtime run with no ROM, so write a small test of `pack_wheel` in `tests/games/vr/profile_test.cpp`.
- **Open point.** The target is a draft branch with conflicts. Ask the author if he wants a patch on that branch now.

### R3. The linked course select in the native map (class a, after one measure)

- **What it does.** The course select of a linked race has four states and six routines that one cabinet never reaches. The map of the arcade game does not have them.
- With the 10 map lines, the interpreter calls of a linked race on a pack went from about 650 and 1,235 to 1 for each cabinet.
- **Why the runtime wants it.** Its split screen and its LAN play use a linked race, and thus these routines.
- **Duplicate check.** `assets/games/vr/vr_map.txt` on `main` has none of the 10 addresses.
- **Files and size.** 4 `edge` lines and 6 `entry` lines, now at the end of `assets/games/vr/vr_pack_map.txt`. They go into `vr_map.txt`.
- **Test here.** `vr_pack_link_test` with `REC_RUNTIME_ENTRIES`, on a pack only.
- **Not verified.** The count of interpreter calls of a linked race on the arcade set. Measure it before this goes to the author.

### R4. Each Extended version loads, by file name and size (class b)

- **What it does.** The branch `vr-extended` knows one Extended build by two checksums of its boot ROM. Our definition `game::vr::COURSE_PACK` finds each built file by name and size.
- It accepts each Extended version, with or without rain, with Saturn or PS2 courses.
- **Why the runtime wants it.** A user wrote in pull request 42 that the v0.5 PS2 set did not work in the Extended release.
- Issue 5 of the builder shows that the bytes of a set change with the computer. It does not name the boot ROM, which the branch checks.
- **Files and size.** `src/games/vr/romset.cpp` and `romset.h` (about 100 lines), `tests/games/vr/course_pack_test.cpp` (45 lines).
- **Test here.** `make test-vr-course-pack`, and each pack of this project loads through it.
- **To separate.** Our version also reads the extension files and the directory of 10 to 15 entries. Those parts stay here.
- **Open point.** The author checks a set by checksum on purpose. A check by name and size is his decision.

### R5. Native code for an Extended set with rain (class b)

- **What it does.** In a set with weather, 9 addresses ran on the interpreter: two routines of the weather screen and the storm code in RAM.
- A second map (`assets/games/vr/vr_pack_map.txt`: 24 entry points and one RAM range) and the hook `game_host::variant_map` remove each interpreter call.
- **Why the runtime wants it.** Its native path then runs a full Extended race, and the strict lockstep test can pass on it.
- **Files and size.** The map (48 lines without the linked part), about 15 lines in `src/host/game_host.h`, `src/host/main.cpp` and `src/games/vr/host.cpp`.
- **Test here.** `make test-vr-pack-native VR_PACK_DIR=<pack folder>`: one interpreter call or one different byte of RAM fails it.
- **To separate.** `tests/games/vr/pack_map_test.py` reads constants of the builder from `extended/`. The runtime has no builder in its tree.
- The test program `course_choice_test.cpp` (410 lines) has many parts of this project.
- **Open point.** It depends on pull request 42 and on Extended v0.4 or later.

### R6. Course, direction and weather from the menu (class b)

- **What it does.** Three rows in **Menu > Game** answer the three select screens of an Extended set for the player (`course_chooser`, `game_host::analog_override`).
- **Why the runtime wants it.** The select takes about 8 seconds, not 27, and a gamepad player selects a course by its name.
- **Files and size.** About 230 lines in `src/games/vr/gameplay.cpp`, and parts of `gameplay.h`, `host.cpp` and `game_host.h`.
- **Test here.** `make test-vr-course-choice VR_PACK_DIR=<pack folder>` starts a race for each course, in both directions, dry and in rain.
- **To separate.** The rows for the car, the transmission, the championship and RELODY are in the same menu code.
- **Open point.** It is a menu design of this project. The author must want it.

### R7. The program crashes when player 2 leaves split screen, or at its close (a patch exists)

- With two cabinets in a hidden run, the program ends with a segmentation fault in the display code at its close.
- The unchanged runtime at `557d632` does the same with the arcade set. The saves are complete before that point.
- A hidden run is a test path, so a player does not see this.
- **Not verified.** The same run on the `main` branch of today. A report needs the exact command and the stack trace.
- **Update 2026-12-01: a patch exists now** (commit `f594d8c` of this repository, roadmap report 21). A player sees the fault: the project owner had the crash two times when player 2 left a split screen session. The cause is in the join path of `src/host/main.cpp`, which is the same in the runtime: a joining cabinet does not call `setup_composition`, so its 3D takes a GPU device of its own. The patch is one call. It is a candidate for a pull request to the runtime, class (a). **Sent 2026-12-05** as pull request 75 (see "What went out").

### Class (c) in the runtime tree

| Change | Why it stays here |
| --- | --- |
| The Courses page, the builds in the background, the questions for the discs at the first start | They need the builder in the tree and the packs of this project. |
| The unified pack: extension files, the ROM window at 300000, the extra battery RAM at 410000 | A set that is larger than the board. The runtime follows the MAME set. |
| Cars, championship, RELODY, the autopilot of the tests | New game modes of this project. |
| The settings file written at once (`b31b8be`) | In the runtime the settings change in the menu only. |
| `tools/vr/builder/`, `tools/vr/study/`, `tools/vr/custom/`, the copy lines in the package scripts | Tools for the builder and for the studies. |

Issue 44 of the runtime asks for most of what this project does. So the larger question is not a pull request. It is: does the project owner tell the two authors that this project exists?

## Candidates for the builder

### E1. Keep the nearest palette colour of each colour (class a)

- **What it does.** `assign_colours` searched the full palette for each face. The faces of a course share some hundreds of colours. The patch keeps the answer for each colour.
- **Why the builder wants it.** The PS2 set built in 13 to 16 minutes before and in 10 minutes after, on a 4-core PC from 2016. Issue 4 asks for a faster build.
- **Files and size.** `vrtools/convert/geometry.py`, 14 lines added and 1 removed.
- **Test here.** The PS2 set is equal to the set before the change, byte for byte, in each file.
- **To separate.** Nothing. Change the comment that names this project.

### E2. One process for each Saturn course, a cache, and progress lines (class b, small)

- **What it does.** 87 % of the time of a Saturn course is its collision and 10 % is its backdrop. `precompute.py` converts these for each course in a process of its own.
- A cache keeps a converted course, and the builder prints lines that start with `progress: `.
- **Why the builder wants it.** The Saturn set built in 45 minutes before and in 25 minutes with 3 worker processes. The set is equal byte for byte. Issue 4 names the one busy core.
- **Files and size.** `vrtools/arcade/precompute.py` (171 lines), the guard in `vrtools/__main__.py` (4 lines), and hooks in `tencourse.py`, `pack.py` and `cli.py`.
- **Test here.** Each of the 45 files of the two sets is equal to the set before the change.
- **To separate.** The hooks in `tencourse.py` are between the changes for the unified pack. Make the patch again on the clean v0.5 tree.
- **Open point.** It adds a process pool and two variables (`VR_BUILD_JOBS`, `VR_BUILD_CACHE`). Ask the author in issue 4 first.

### E3. A fact for issue 5, not a patch

- The Saturn set from this computer (x86-64, Linux) differs from the pins of the test of the builder in four TGP data files. The cause is not proven.
- The Windows builder under Wine on the same computer gives a unified pack that is equal to the Linux pack, in each of 52 files.
- So the same processor gave the same bytes with two systems. This agrees with the report of the two processor types in issue 5.
- One Windows report there has a third result. Our data do not explain it.
- `tools/vr/builder/same-pack.py` (50 lines) compares two built sets file by file. It can go with the comment.
- **Open point.** A comment in an issue is a message in the name of the project owner. He must write or approve it.

### E4. An identity test for the PS2 set (class a, blocked by issue 5)

- `extended/tests/test_pack2_identity.py` (95 lines) has the SHA-256 of each file of the PS2 set. The builder has such a test for the first set only.
- The pins are from one computer. Issue 5 shows that they fail on another processor type. Wait for the answer to issue 5.

### E5. Letters and digits for the select panel (class a, small value alone)

- `vrtools/arcade/lettering.py` got the letters K, H, J, Q and X and the digits 0 to 9 (26 lines).
- The builder needs them only for a new course name. Send them with E7 or E8, not alone.

### E6. A linked race votes for each entry of the set (class b)

- **What it does.** In the arcade game each cabinet votes for one of three courses. So a linked race on an Extended set loads an arcade course. `linkvote.py` makes the vote count the entries of the set.
- **Why the builder wants it.** Its README lists linked play as not supported, and plans it.
- **Files and size.** `vrtools/arcade/linkvote.py` (194 lines): 7 places of the game code and 348 bytes of routines.
- **Test here.** `vr_pack_link_test`: two cabinets raced the course that won the vote, in each of the tested races. The test ran in our program, not in MAME.
- **To separate.** Our version keeps its counters in the extra battery RAM at 411F40 and its routines at 328000. A MAME set has neither. The author must find other room.
- **A smaller step.** The study of the vote (roadmap, M10 step 1) can go to him as a note first.

### E7. Custom tracks from an OBJ model (class b)

- **What it does.** `coursekit.py` (178 lines) makes a course from plain data. `custom.py` (270 lines) reads a model, a line and settings. Issue 3 asks for this.
- **Test here.** A custom pack with two sample tracks passes the pack test, the strict lockstep test on 12 races and three linked races.
- **To separate.** Our custom pack puts its courses in copies of the data banks, so MAME cannot run it. The author must decide where a track goes in a MAME set.
- **Open point.** The project owner did not make a track yet (M11 step 5). Wait for that.

### E8. Highland and Sand Park from the 32X ROM (class b, not ready)

- **What it does.** `deluxe32x.py` (410 lines) reads the cars, the ground, the road polygons and the racing line of the 32X ROM. Issue 1 of the builder and issue 44 of the runtime ask for these courses.
- **State.** The first drive of the project owner found the faults D1 to D5. The second version waits for his drive.
- **To separate.** The reader accepts the Japan ROM only. The two courses are entries 13 and 14 of a set that MAME cannot run.

### E9. Sets of more than 10 entries (class b, probably class c)

The roadmap names four corrections in the builder for a set of 15 entries:

| Correction | Where |
| --- | --- |
| A blob does not start at a course header address in use | `blob.place_blob` and `ps2entry.convert_ps2_course`, the argument `avoid` |
| An attract group of 32 bytes | `ranking.group_bytes` |
| The select pictures stay out of the run for the reverse spawn lists | `tencourse.ten_course_set` |
| The second room of the storm data starts at 180000 | `carrier.COURSE_DATA_MORE` |

- Each one has an effect only in a set of more than 13 entries, or with the copies of the data banks. The released sets have 10 entries and no bank copy.
- So the builder of today cannot reach these faults, and no correction can go alone.
- They belong to one feature: the entry count as a value (`shape.py`), the ROM extension files, and the rankings in the extra battery RAM.
- MAME cannot run such a set. The builder is made for MAME, and other emulators also load its sets. So its author probably does not want this.

### Class (c) in the builder tree, and reports with no patch

| Item | Why it stays here, or what is missing |
| --- | --- |
| `cardir.py` (637 lines, named `cars.py` before 2026-12-02) | The program sets cells in the extra battery RAM on each frame. MAME cannot do this. |
| The mixed pack and the unified pack in `pack.py` and `cli.py` | They need the extension files. |
| Report 14: the cars start in one line on a converted course | The notes of the builder (`docs/deviations.md`) describe its grids as a decision. Corrected in this project on 2026-12-01 (873ec7a: `pack.two_row_grid` and `TWO_ROW_GRID` in `arcade/pack.py`). Not offered upstream yet. |
| Report 15: two START arches on Alpine and Diablo Canyon | The same notes describe it as a decision. Corrected in this project on 2026-12-03 (6f51898: `gates.far_start_as_checkpoint` and `startbit` in `arcade/direction.py`). Not offered upstream yet. |
| The frame rate on Beltway in rain | Measured in our program on the unified pack only. Measure the normal PS2 set first. |
| A lap below 2,100 metres: the other drivers drive in circles | A fact about the arcade program. The cause is not known. |

## The two 32X projects

### D1. A correction and two format notes for `sega-vr-disasm` (documentation)

- **What differs.** Its note `analysis/TRACK_DATA_FORMAT.md` calls the road data a "segmented spline model" with "tile" data. It selects the table by the "game mode".
- This project reads the same two tables as a grid of 64 by 64 cells for each course. A cell holds polygons of 28 bytes.
- A polygon has four edges, a height plane, a surface type, timing bits, a road direction and a section number.
- This project also reads a second road layer, for the bridge of Highland. The second table of the note is probably its pointer table.
- **Evidence.** 796 of the 797 road polygons of Highland and 1,409 of the 1,410 of Sand Park lie on the tarmac of the ground models, at the same height.
- **What is new for it.** The stored model format of the cars and the courses, which its notes do not have. The roadmap section "The 32X version (M13)" has it.
- **Fit.** Its `CONTRIBUTING.md` asks for these three things. Its one outside pull request was documentation.
- **To do first.** Each offset here is for the Japan ROM. The disassembly is for the USA ROM, and this project has no check on that ROM.
- The note gives the road table at 742C in the USA ROM. Our reader has it at 7692 in the Japan ROM.
- `tools/vr/study/model32x.py` (140 lines) and the road reader in `deluxe32x.py` can go as tools. They need the USA offsets first.
- **Not verified.** I compared sections 3 and 8 of the note with the roadmap and with `deluxe32x.py`. I did not run a reader in this task.
- The repository had no push after 2026-09-05, so an answer can take time.

### D2. `VirtuaRacingDeluxeEnhanced`: no contribution fits

- It is a renderer on an emulator, and its documents have no data format notes. Our facts are about stored data, which it does not read from the ROM file.
- Its terms are non-commercial. A code contribution there goes under those terms.
- A credit in our README is the right step. It is there.

## The short list

Ranked by value against work. The times are estimates for one developer with Claude Code.

| Rank | Candidate | Target | Work | What the project owner must decide |
| --- | --- | --- | --- | --- |
| 1 | E1: keep the nearest colour (14 lines, same bytes, answers issue 4) | Builder | 1 hour | Send it as the first pull request to the builder: yes or no. |
| 2 | R1: the job count of the Windows package script (8 lines) | Runtime | 1 hour | Send it as the first pull request to the runtime: yes or no. |
| 3 | R2: the cursor for each course of an Extended wheel (about 110 lines with a test) | Runtime, branch `vr-extended` | Half a day | Ask the author in pull request 42 first, or send a patch on his draft branch. |
| 4 | E2: a process for each Saturn course (45 to 25 minutes, same bytes) | Builder | 1 to 2 days | Offer it in issue 4 first, and send it only if the author wants it. |
| 5 | D1: the road data and the model format as notes | `sega-vr-disasm` | 1 to 2 days | Get the USA ROM for the check, or send the notes with the Japan offsets and say so. |

Three more decisions that need no code:

1. E3: write the fact about the checksums in issue 5 of the builder, or not.
2. R3: measure a linked race on the arcade set (15 minutes), then add the 10 map lines to R1 or send them alone.
3. Tell the two authors that this project exists, or keep it private. Issue 44 of the runtime and issues 1 and 3 of the builder ask for what it does.
