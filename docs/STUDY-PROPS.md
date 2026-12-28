# Study: roadside details, props and the frozen birds of Pacific Coast

The project owner asked for this study on 2026-12-09: "make a study about roadside details/props; an user made a note that there are frozen birds on pacific coast track". The source is GitHub issue 3 (2026-12-02): "Extra tracks with moving animals, boats, palms or birds (I did see some frozen birds in a Saturn track)", and "change the tracks from 32X or Saturn to have more details". The project owner's picture of 2026-12-03 shows five birds in the sky above the start straight of Pacific Coast. They do not move.

This document has no game data: only file names, addresses and counts.

## 1. The answer

- **Why the birds do not move.** The builder bakes all the Saturn scenery of a course into static faces in the scenery cells of the arcade. A moving object needs code that runs each frame, and the converted course has none for the birds. So the birds stay at one place.
- **Not known yet:** if the Saturn game moves these birds. No Saturn emulator is on this PC. A run of the Saturn game on Pacific Coast gives the answer (section 6, question 1).
- **The arcade can draw moving props.** Each course has a spawn list of entities. Each entity has a routine that runs each frame and draws its object list at its own position and angles. The builder already writes spawn lists for the converted courses (the minimap, the gantries, the grid boards). So a flying bird is a new entity with a new small routine.
- **The limit for more props is the frame budget.** The game draws at most 10,500 polygon records in a frame in our packs. The scenery cells come last, so a frame over the budget loses its far cells. 40 cars use a part of the budget.
- **Recommended:** first, a survey of the 15 courses (1 day): pictures and a count of records for each frame. Then the project owner chooses: remove the birds (2 to 3 hours), or make them fly (3 to 5 days), and where to add props.

## 2. How the scenery of a converted course is made

| Step | Where | What it does |
| --- | --- | --- |
| Read the Saturn course | `extended/vrtools/saturn/course.py` | A `TRCK*` file has meshes and placement tables in five groups. Groups 0 to 3 are ground tiles on a 16-unit lattice: the road and ground, the terrain, the road paint, and the structures (trees, fences, boats). Group 4 has free props with a rotation and a height (`extended/docs/formats/saturn-trck.md`). |
| Bake the scenery | `extended/vrtools/arcade/tencourse.py` (`course_collision`, the `cells`), `extended/vrtools/convert/geometry.py` | All the faces go into the scenery cells of the arcade, in world space. A cell is a fixed object in the polygon ROM. |
| Plant more props | `extended/vrtools/convert/props.py` (Phase 29 and 34 of Extended) | Copies of a prop go into the cells: a tree of Big Forest (read from the player's own polygon ROM), or a prop cut from the course itself (the roadside palm of Surfers Road). `plant` refuses a place where the prop floats, sinks, touches other scenery, or stands less than 10 units (`PROP_CLEAR`) from a collision quad. A prop has no collision. |
| The race furniture | `extended/vrtools/arcade/spawn.py`, `tencourse.spawn_list_for` | The spawn list of the host course, with its own props removed. The minimap, the start gantry, the checkpoint gantries and the grid boards stay, moved to the new road. |
| The budget | `extended/vrtools/arcade/budget.py` | The budget is 10,500 records (5,500 in the arcade). Sega's own courses ask for up to 9,771 records before their last list. The converted courses ask for up to 6,948 (Metropolis, at a pit stop). |

## 3. The entities of the arcade

A spawn list has 256 slots. Each slot points to a count and records of 24 bytes: the position, the yaw, a type, the handler and the object list (`spawn.py`). The loader at 0xFFA7EC makes an entity from each record.

The entities of the three arcade courses, by handler (read from the original program ROM):

| Course | Entities | Handlers |
| --- | --- | --- |
| Big Forest | 32 | 15 handlers. 0xFFC17E (10 grid boards), 0xFFAA67 (4 arrow boards), 0xFFD093 (4), 0xFFABAA (3), and 11 handlers with 1 entity each |
| Bay Bridge | 107 | 16 handlers. 0xFFCBFC (25 boards), 0xFFDBEA (21), 0xFFDF4C (21, at the origin, types 101 to 121), 0xFFAA67 (10), 0xFFCBF1 (8), 0xFFACC6 (7), 0xFFC25D (5), and others |
| Acropolis | 14 | 8 handlers. 0xFFC17E (7 grid boards), and 7 handlers with 1 entity each |

What the disassembly shows (MAME's debugger, `dasm`):

- Each handler first sets the routine for each frame (word +0x0A of the entity). That routine tests if the cell of the entity is in view, loads the camera matrix (0x501B00) into the TGP, and draws the object list at the position (+0x1E, +0x22, +0x26) and the angles of the entity.
- 0xFFDBEA (Bay Bridge, 21 entities): its routine tests the distance to each car. When a car comes near at speed, it plays sound 0xB018 and makes a child object. These are objects that react when a car hits them. 0xFFDF4C does nothing (its first instruction is `rsr`). Its 21 entities are free slots for the children.
- 0xFFB619 and 0xFFB735 (Bay Bridge) test the distance to the player's car and call 0xFFB264 when the car is near.
- Not checked: which handlers change the position or the angles each frame. A trace of the entity records in a race gives this (section 5, step 1).

The result: the engine draws an entity at a new position and new angles on each frame. A new handler for a bird can move it along a path and change its object list for the wing beats.

## 4. Options for the birds

| Option | What | Work | Risk |
| --- | --- | --- | --- |
| A. Remove them | The builder finds the bird meshes of Pacific Coast (small faces high above the ground near the start straight) and leaves them out of the cells. | 2 to 3 hours, then a Saturn pack build (25 minutes) and a unified build (55 minutes) | Low. Find the meshes by their place and size, then check with pictures. |
| B. Make them fly | The builder takes the bird faces out of the cells. It writes them as two object lists (wings up, wings down) to free polygon ROM. It adds an entity for each bird to the spawn list of Pacific Coast, with a new handler in free code room. The handler moves the bird on a loop above the sea and changes the object list every few frames. | 3 to 5 days, with the pack builds and the tests | Medium. Free code room, the entity count (`MAX_ENTITIES`), and the cell test: a bird must be drawn when its cell is not the cell of the start. |
| C. Move them in the program | The program moves the bird faces when it draws the cell. No game code. | 2 to 3 days | High. The game decides which cells it draws. A bird that flies out of its cell is not drawn at the right time. Not recommended. |

For option B, the race must not change:

- The bird uses only the frame count, not the random numbers of the game.
- The bird has no collision and no sound.
- Tests: the strict lockstep test, the car hashes and the laps of the test driver on Pacific Coast, before and after. The cars must be equal. The entity records change, so a test of the full RAM is not equal.
- Linked play: both cabinets run the same code from the same start, so the birds agree.

## 5. Roadside details in general

1. **Survey (1 day).** For each of the 15 courses: pictures at 6 points of a lap at scale 3 in 16:9, and the count of records for each frame (`M1_PERF=1` and the counter 0x5011A0) with 16 and 40 cars. Also a trace of the entity records of the arcade courses, to find which handlers move their objects. The result: a list of the bare places and the room in the budget for each course.
2. **Props that stand still.** Use `props.py` as it is: a prop from the course itself, or a tree of Big Forest. Candidates: the 32X courses Highland and Sand Park, and the custom tracks. Each new prop must pass the rules of `plant` and the budget of step 1.
3. **Props that move.** Use the entity of option B: birds, boats on the water of Pacific Coast and Bay Bridge. One handler can serve each moving prop, with a path table for each entity.
4. **Not in this study:** the closed roads of Bay Bridge (a change to the road and the collision, not a prop), and new cars.

The pack builds need the discs: the Saturn disc for the Saturn courses, the PS2 disc for the PS2 courses, and the 32X ROM for Highland and Sand Park.

## 6. Questions for the project owner

1. **The Saturn birds:** do they fly in the Saturn game? A run of the Saturn game on Pacific Coast gives the answer. If you can run it, a short clip is enough.
2. **The birds now:** remove them (option A, 2 to 3 hours), or make them fly (option B, 3 to 5 days)?
3. **The survey of section 5, step 1:** do it first (1 day)?
4. **Moving props:** birds only, or also boats on the water of Pacific Coast and Bay Bridge?
5. **Which courses look bare to you?** The survey makes a list, but your list comes first.

The answers of the project owner, 2026-12-13:

1. "they flap their wings, but stay still". In the Saturn game the birds beat their wings at one place.
2. Option B: make them fly.
3. Do the survey first.
4. "afaik there are windmills as moving props; other than the birds the waterfall in amazon falls moves as well. i don't recally if there are other moving props like this in the other games of if these are the only roadside mobile ones". So the survey also lists the props that move in the source games (the arcade, the Saturn, the PS2 and the 32X versions), and how our packs show them.
5. No list: the survey makes it.

## 7. The survey (2026-12-13)

The project owner chose the survey first. Tools (outside git): `/home/pc/vr-sets/tools/props-survey.sh` (pictures and the budget log), `props-survey-table.py` (the table below), and `props-source/` (the readers of the source data, with `NOTES.md`). Pictures and logs: `/home/pc/vr-sets/logs/props-survey/` (`sheet1.png` to `sheet3.png`: 6 pictures of each course in the first 3,600 race frames, at scale 2 in 16:9).

### 7.1 How the source games move their props

The Saturn game moves a prop by a change of mesh. The other frames of a prop are more meshes in the mesh list of group 4 (section 37 of the `TRCK` file), just after the placed mesh, with no placement of their own. The `TRCK` file has no animation table: the game code (`VRCODELO`, the switch at 0x0602839C on the course and the mesh number) gives each prop its type and its first and last frame. The builder (`geometry.course_quads`) bakes only the placed mesh, the first frame. So each of these props stands still in our packs.

| Course | Prop | In the source game | Evidence | Our pack |
| --- | --- | --- | --- | --- |
| Pacific Coast | 14 birds in 3 flocks (3, 5 and 6 birds) | Known: the wings beat through meshes 0 to 3 (down, level, up, the body alone). Some birds start on other frames, so the flock does not beat together. The birds stay at one place (the project owner's word). | Group 4 meshes 0 to 3 (15 faces), placements 0 to 13 | Still |
| Pacific Coast | 2 hot-air balloons | Likely: the type of the Big Forest wheel and windmill. How they move is not known. | Meshes 4 and 5, placements 14 and 15 | Still |
| Amazon Falls | 2 waterfalls | Known: 4 frames. All the points move, by up to 3.6 units. | Meshes 18 to 21 (12 faces) and 22 to 25 (6 faces) | Still |
| Surfers (Road and Oval) | A waterfall | Known: 4 frames | Meshes 19 to 22 | Still |
| Surfers | Brown animals (kangaroos, a guess) and small props | Known: frames 0 to 3 and 5 to 7 | Meshes 0 to 3 and 5 to 7 | Still |
| All Saturn courses | The START and C.P. banners | Known: 5 frames. The cloth moves, the posts stay. | Sets of 96 and 68 points | Still |
| Alpine, Diablo Canyon, Metropolis, Amazon Falls | Gondolas, torches and others | Not known: the switch gives a type only | The switch table | Still |
| Big Forest, Bay Bridge, Acropolis | Windmills, the large wheel, banners, flags, palms, sailboats (`docs/HOW-IT-WAS-MADE.md`) | Known | The arcade program | They move: our pack uses the arcade courses |
| PS2 Island, Mountain, Beltway | Banners, start flags | Known: animation chunks | `ps2-anime.txt` | Still, first pose |
| PS2 | Cows, ponies, palms, birds (2 poses), yachts with paths, a ship | Known as animated models. Their places are not known (not in the course files: maybe in the program). | `DATA/MAPOBJ/MAPOBJ.PAC` | Not in our pack |
| 32X Highland, Sand Park | Roadside objects | Not known. The reader gives only the ground of each cell. | `deluxe32x.py` | Not in our pack, if any |

Verified: the frame sets, their sizes and places come from the data. The switch keys and the frame ranges come from the code. A guess: what each type bit does (for example, if the birds of Bay Bridge fly away from a car), what the balloons and gondolas do, and which Surfers file is course 8.

### 7.2 The polygon budget

The budget of our packs is 10,500 records in a frame. The test driver races 6,700 frames on each course in the dry, in the normal direction.

| Entry | Course | 16 cars: largest, p95 | 40 cars: largest, p95 | Frames over the budget (16 / 40) | Room left with 40 cars |
| --- | --- | --- | --- | --- | --- |
| 0 | Big Forest | 10,432, 7,626 | 11,155, 8,377 | 0 / 1 | -655 |
| 1 | Bay Bridge | 8,989, 8,082 | 11,951, 10,206 | 0 / 43 | -1,451 |
| 2 | Acropolis | 8,938, 8,739 | 13,151, 12,417 | 0 / 144 | -2,651 |
| 3 | Alpine | 5,802, 5,723 | 7,657, 6,659 | 0 / 0 | 2,843 |
| 4 | Amazon Falls | 6,237, 5,399 | 8,802, 8,073 | 0 / 0 | 1,698 |
| 5 | Diablo Canyon | 7,109, 6,234 | 10,009, 8,740 | 0 / 0 | 491 |
| 6 | Metropolis | 8,234, 7,579 | 10,644, 9,592 | 0 / 3 | -144 |
| 7 | Pacific Coast | 6,121, 5,338 | 8,635, 7,746 | 0 / 0 | 1,865 |
| 8 | Surfers Oval | 6,379, 5,700 | 8,487, 7,873 | 0 / 0 | 2,013 |
| 9 | Surfers Road | 6,098, 5,492 | 8,353, 8,078 | 0 / 0 | 2,147 |
| 10 | Island | 8,377, 7,614 | 12,028, 11,020 | 0 / 63 | -1,528 |
| 11 | Mountain | 8,032, 8,001 | 11,295, 9,892 | 0 / 4 | -795 |
| 12 | Beltway | 8,749, 8,351 | 13,868, 10,794 | 0 / 60 | -3,368 |
| 13 | Highland | 7,084, 7,079 | 9,846, 8,287 | 0 / 0 | 654 |
| 14 | Sand Park | 5,805, 5,499 | 9,266, 8,909 | 0 / 0 | 1,234 |

- **With 16 cars, all 15 courses stay in the budget.** The Saturn courses keep 2,300 (Metropolis) to 4,700 records free at their largest frame, the PS2 courses 1,700 to 2,500, and the 32X courses 3,400 to 4,700. The arcade courses keep only 70 to 1,600.
- **With 40 cars, 7 courses go over the budget in some frames:** Acropolis (144 frames), Island (63), Beltway (60), Bay Bridge (43), Mountain (4), Metropolis (3) and Big Forest (1). In such a frame the game leaves out its far cells. This is a known limit of 40 cars, not a new fault.
- **A moving prop costs little.** The 14 birds of Pacific Coast are 210 records, and the two waterfalls of Amazon Falls are 18.

### 7.3 The bare places (from the pictures)

| Course | Bare | Note |
| --- | --- | --- |
| Diablo Canyon | Yes | Rock walls and the road, few props |
| Sand Park | Yes | Sand and dunes, almost no props |
| Surfers Oval, Surfers Road | In parts | The back straight: grass and sky |
| Pacific Coast | In parts | The banks after the start: grass only |
| Alpine | In parts | Grey rock between the trees |
| Mountain | In parts | Rock walls, a pylon |
| Island, Highland | A little | Trees in most places |
| Amazon Falls, Metropolis, Beltway | No | Palms, rocks, buildings |
| Big Forest, Bay Bridge, Acropolis | No | The arcade courses |

### 7.4 Recommendation

1. **One animation for all the Saturn frame props.** The birds, the waterfalls, the banners and the animals all use the same method: a change of mesh. So one new entity type can play the frames of the source game. The builder writes each frame as an object list and adds an entity for each placed prop. A new handler steps the frame on the frame count. Work: 4 to 6 days, with the pack builds and the tests. The race must not change (section 4).
2. **The birds as in the Saturn game:** the wings beat, and the birds stay at one place. A flight on a loop is an extra step after that (1 to 2 days).
3. **Still props for the bare courses, later:** Diablo Canyon and Sand Park first. The budget has room with 16 cars.


## 8. The Saturn frame animation: the design (2026-12-13)

The project owner's word of 2026-12-13: "Yes, start it". The method plays the frames of the source game in the program
only. The game code does not see the moving props. So the race, the polygon budget and the linked play stay the same.

| Part | Where | What it does |
| --- | --- | --- |
| The frame sets | `extended/vrtools/convert/animated.py` | The props that move, by course: the first and the last mesh of each set (from the Saturn code, section 7.1), and the time of each frame. A placement of mesh m of a set starts on frame m - first. |
| The scenery | `convert_tiles` | The cells get the course without the moving placements. Each moving placement becomes one object for each frame, in world space, in the cell of its first frame. The frames of one mesh share their colour entries. |
| The polygon ROM | `convert_course` | It writes the frame objects after the cells. |
| The table | Program ROM 0x32B000 (8 KB, 20 KB from section 11, and 18 KB from 2026-12-27, erased in the packs with program room) | Magic `VRPF`, then for each course: its tile table, its count of props, and for each prop: the cell, the first frame, the time of a frame, the count of frames, then the polygon and the colour address of each frame. `ten_course_set` writes it after all the courses. |
| The program | `src/games/vr/gameplay.cpp` (`scenery_objects`) | When the game draws its scenery cells, the program adds the current frame of each prop in a drawn cell. The frame comes from the frame count of the machine that draws. |

Only a build with program room (`shape.blocks_base`, the unified packs) uses the frame sets. Other builds bake the first frame
as before. First step: the birds of Pacific Coast, the waterfalls of Amazon Falls and Surfers. The animals and the palm leaves of Surfers stay baked: their frames move by 0.05 units at most.
Second step: the START and C.P. banners (their lettering has mirrored copies, `gates.lettered_quads`).

### 8.1 The first result (2026-12-13)

- The unified pack built with the frame sets (29 minutes) holds the table for 4 courses. Pacific Coast has 14 birds with 4
  frames each. Amazon Falls has 2 waterfalls, and each Surfers course has 1 waterfall.
- The race stays the same. Courses 7, 4, 8 and 9 give the same car hash with the table and with the table erased. On Pacific
  Coast the hash is also the hash of the old pack 29.
- The birds beat their wings. Race frames 4716-4730 and 6696-6710 of Pacific Coast show a new pose each 4 frames. The old pack
  shows one pose.
- Tools: `propframes-build.sh`, `propframes-test.sh` and `propframes-find.sh` in `/home/pc/vr-sets/tools/`. The pictures are
  in `/home/pc/vr-sets/logs/propframes/`.

### 8.2 The checks (2026-12-14)

- The waterfalls move. On Amazon Falls (2 waterfalls), Surfers Oval and Surfers Road, the stripes show a new pose each 4
  frames. The races with the new pack and with the old pack give the same car hash on these courses.
- Builder tests without the ROMs: the same 1 failure and 311 errors as the clean copy of 94310ad. The new tests need the ROMs.
  Correction of 2026-12-14: the 311 errors were a fault of the test script (the parent folder of `--basetemp` was not
  there). With the folder, 6 tests fail, and the clean copy of e01ecab fails the same 6 (section 9.3).
- Builder tests with the ROMs (the scenery code): 3 failures. The clean copy of 94310ad fails the same 3 tests with the same
  errors. They are in `docs/ROADMAP.md`, "Faults to correct after the main features".
- Program tests: the replay test, the race menu test and the strict lockstep test of Pacific Coast, Amazon Falls and Surfers
  Road pass. The full local host test on the arcade ROMs passes, with the interpreter and native.
- The packed builder (`build/bin/vrtools-builder`) holds the new modules.
- Tools: `propframes-unit.sh`, `propframes-rom2.sh`, `propframes-progtests.sh`, `propframes-lht.sh` and
  `propframes-falls.sh` in `/home/pc/vr-sets/tools/`. Logs: `/home/pc/vr-sets/logs/propframes-unit/` and
  `/home/pc/vr-sets/logs/propframes-prog/`.

## 9. The 32X roadside objects (2026-12-14)

The project owner asked about the windmills: "there's one in bay bridge and afaik one in highland". Tools (outside git):
`/home/pc/vr-sets/tools/props-32x/` (`scan.py`, `draw.py`, `topview.py`, `scene.py`). Pictures:
`shots/32x-object-models.png` and `shots/highland-32x-objects.png` in the project folder.

### 9.1 What the builder takes now

`deluxe32x.course_ground` reads one model for each grid cell. These cell models already hold the trees, the hills, the
buildings and the church of Highland. So our Highland is not bare. The objects below are separate models, and our pack
does not have them.

### 9.2 What the 32X game adds

The 68000 code at 0x3948 (Japan ROM; 0x37B6 in the USA ROM, `object_proximity_check_jump_table_dispatch` in the
disassembly) picks a handler by the course number at 0xC8A0. Its jump table (Japan 0x39D6) has handlers for course 0
(0x39F0), course 1 (0x3AEE) and course 3 (0x3C3C). The others return at once. The course numbers are in the grid order
of `deluxe32x.COURSES`. The distance of each object to the racing line of each course confirms the order.

| Course | Model (Japan ROM) | What it is | Place (logic units, x and z) | Nearest line |
| --- | --- | --- | --- | --- |
| Big Forest | 0x2A1494 and 0x2A1608 | A Ferris wheel stand and its wheel | (-2039, -12513) | 74 units |
| Big Forest | 0x2A1DBA and 0x2A1EB4 | A swing stand and its pirate ship | (-528, -11935) | 63 units |
| Bay Bridge | 0x2A218A, 21 points | A windmill tower, 24 m high, with a window | (5655, -2130) | 39 units |
| Bay Bridge | 0x2A226E, 40 points | 4 windmill sails, 9.4 m long | On the tower | - |
| Bay Bridge | 0x2A20DA, 13 points | A hill with a small house | (5497, -2230) | 28 units |
| Bay Bridge | 0x295A0A, 3 places | A striped bar (a flag or a banner) | Beside the road | 24 to 27 units |
| Highland | 0x2A2504, 50 points | A winged horse on a bar, on top of a pole of the ground models | (-3359, 10889) | 17 units |

- The windmill is on Bay Bridge, not on Highland. The first version of this section had it on Highland: that was a
  wrong guess of the course order. Sand Park has no object.
- The handler of Bay Bridge adds 0x1E to an angle at 0xC8E2 on each frame, for its sails. The handler of Highland adds
  0x3C, for the horse. Both keep the angle in 0x0000-0x1FFF, so one turn is 0x2000.
- The object models use millimetres, as the car models do. A course model unit is 31.25 mm, so 1,000 object units
  are one arcade unit.
- The second word of a place is the height, in the height units of the road data (256 for one arcade unit). The horse
  then stands on its pole: the bar is 0.9 units below the top of the pole.
- Our pack uses the arcade Big Forest and Bay Bridge, and the arcade program moves their own windmills and rides.

Verified: the models, the pointers to them, the jump table, the course order and the angle steps. A guess: the axis of
the turn of the horse (the SH2 code draws it, and the study did not read that code). The builder uses the vertical axis,
as a turning sign.

### 9.3 The turning horse in the packs

`deluxe32x.turning_props` gives the horse in 32 frames, each one turned by 1/32 of a turn about the vertical axis of its
place. `deluxe32x.course_source` keeps them on the course (`deluxe_props`). `arcade.ps2entry.convert_ps2_course` puts
them in the arcade's world as the scenery. With the program room of the unified packs, they become frame objects of the
table of section 8, 8 video frames each (one turn in about 4 seconds). In the other packs the first frame stands still
in its cell. Tests: `extended/tests/test_deluxe32x_props.py`.
- Checks (2026-12-14): the test pack (21 minutes) has the horse in the table of Highland: 1 object, 32 frames, in
  cell 198. The pictures show the horse on the pole, and its bar turns. The car hash after 6,670 race frames on
  Highland is the same with and without the horse (8cb0b8ca). Courses 7, 10, 11, 12 and 14 give the same hashes too.
- Builder tests: the 32X and PS2 tests with the ROMs pass (59 tests). Without the ROMs, 6 tests fail, and the clean
  copy of e01ecab fails the same 6. The program code does not change.

## 10. The waving gate banners (2026-12-15)

**Section 11 replaces the wave of this section.** The 5 frames of the Saturn are not in the packs any more. This section
stays as the record of the first version (commit f1e87e4).

The project owner's word of 2026-12-15: "Yes, start banners". This is the second step of section 8. The Saturn code
(0x06028842, the switch of section 7.1) plays each START and C.P. gate through its mesh and the 4 meshes after it. The
cloth and the lettering move by up to 0.26 Saturn units, and the posts stay.

| Part | Where | What it does |
| --- | --- | --- |
| The frame sets | `animated.gate_frame_sets` | A set of 5 frames for each gate that a placement draws (a mesh of 68 or 96 points). The 4 meshes after it must have the same count of points. 6 video frames for each frame: a guess, as for the other sets. |
| The far START gate | `gates.far_start_as_checkpoint` | Report 15 gives the far START gate the C.P. banner, made as wide as the START banner. The 4 next frames of that C.P. banner now follow it, each as wide. No placement draws them in the other packs. |
| The lettering | `gates.gate_quads` | Each frame gets the lettering of the cells: one-sided, with its mirrored copy. Each frame uses the lettering faces of its first frame. On one frame of the wide START banner (Metropolis and the Surfers courses), the lettering test of `gate_lettering` misses 2 flush faces. |
| The steps | `tencourse.course_frame_sets` | The gates of the course after the far START step and the hidden gates, after the sets of section 8. Only the unified packs use these sets (`shape.blocks_base`). |

The program code does not change: the table of section 8 takes any count of props and frames.

What the frames need, on the 7 Saturn courses (measured on the discs):

| Course | Moving gates | Faces in each frame | Polygon ROM |
| --- | --- | --- | --- |
| Alpine | 3 | 34 | 35,760 bytes |
| Amazon Falls | 3 | 48 | 41,160 bytes |
| Diablo Canyon | 3 | 34 | 35,360 bytes |
| Metropolis | 3 | 48 | 41,360 bytes |
| Pacific Coast | 2 | 34 | 23,640 bytes |
| Surfers Oval | 3 | 48 | 40,960 bytes |
| Surfers Road | 3 | 48 | 40,960 bytes |

- The 7 courses need 259,200 bytes of polygon ROM. The unified build has 32 MB, and the last pack used about 21 MB.
- Each course needs 5 colour entries for its gates. The colour table has 3,441 free entries.
- Pacific Coast has 2 moving gates: its far START gate has no checkpoint, so `hide_unused_gates` hides it, as before.
- The program draws a moving gate when the game draws the cell of its centre. Before, each face of the gate was in
  the cell under it. So a gate across two cells can show a little later or earlier than before. Check this in the pictures.

Tests: `extended/tests/test_moving_gates.py` (4 tests, with the discs).

Checks on the pack of 2026-12-15 (`/home/pc/vr-sets/m6/banners/unified`):

| Check | Result |
| --- | --- |
| Drive of 6,700 race frames on courses 3 to 9, with the frame table and without it | The car hashes are the same on all 7 courses. |
| Drive on Alpine, race frames 811 to 870, with the table and without it | The pictures differ only at the C.P. gate. Without the table the gate is not drawn, because the cells keep no moving gate. |
| The same 60 frames, one picture each 6 frames | The edges of the cloth change shape. The lettering stays on the cloth. |
| Builder tests with the ROM files | 112 passed, 1 skipped, 1 failed. After a correction, the failed test and `test_moving_gates.py` pass (5 passed). |
| Builder tests without the ROM files | 873 passed, 1 xfailed (the known cars block overlap) |

The correction: the old test took the last mesh as the wide banner. The wide banner is now the first of 5 new meshes.
The pictures are in `shots/banners-alpine-*` of the parent folder, outside git.

## 11. One wave for all the banners (2026-12-15)

The project owner's words of 2026-12-15: "make all banners of all tracks flap the same way; no need for multiple bespoke
solutions on this", and "arcade banners as well". His choice of the wave: the arcade's, for all.

### 11.1 What the arcade does

- The START banner and the C.P. banners each have 32 models. The game steps one model each time that it draws, so one
  wave takes 64 video frames (1.1 seconds).
- All these banners have the same motion, in proportion to their width. The ends of the ropes stay on the posts.
- The start flags also have 32 models. The edge at the pole stays.
- The arcade START banner stands at the line of the PS2, 32X and custom courses too. It already moved there.

### 11.2 The method

`extended/vrtools/convert/flap.py` is the one place for the motion. It reads the wave from the player's own ROM set when
the pack is built. No numbers of the game are in the source.

| Part | What it does |
| --- | --- |
| `BannerWave` | Measures the top and the bottom edge of the arcade cloth at each of the 32 steps. Then it takes the bend of any other cloth away and gives it the arcade bend, at its own width and its own height. |
| The ropes | Each rope moves with the side of the cloth that it holds. The motion goes to zero at the post. |
| The cloth | A panel wider than 1.9 units is cut into strips, so that it can bend. A Saturn cloth has only 3 panels. |
| The letters | They keep their distance from the cloth. The one-sided letters of the Saturn get 0.5 units more, because the game sorts whole faces. The light inside of a letter gets 0.12 units more than its block. |
| The light | A Saturn mesh stores its cloth two times, once for each side. Each copy becomes a one-sided face, so each side has the same light as the letters on it. |
| The posts | They go to the ground, so they stay still. On the Saturn courses they go back to the scenery cells. |
| `FlagWave` | A PS2 flag is an arcade flag model that is frozen at one step. Each corner follows the nearest corner of that model. |

The same code makes the frames of 20 Saturn gates, 6 PS2 C.P. banners and the 7 start flags of Mountain. The 32X courses
and the custom courses have only the arcade START banner, so they need no new frames.

The frames go to the table of section 8, with 2 video frames for each step. The table is larger now, so its block grew
from 8 KB to 20 KB (program ROM 0x32B000 to 0x330000). **The program and the pack must agree on this size.** A program
from before this change reads a table over 8 KB as empty, and then it draws no moving props.

Since 2026-12-27 the block has 18 KB (0x32B000 to 0x32F800). The last 2 KB hold the START and C.P. gates of the 32X courses
(`gantry.WIDE_BLOCK`, GitHub issue 12). The largest table is 9.4 KB (the unified pack), so older packs and programs still agree.

The first test pack had a fault: the C.P. banners of Mountain and Island were flat. That version measured the height of
the cloth at the ends of the ropes. On these two courses only one rope reaches the outermost point. The pictures showed
the fault, and the tests did not. Now the code measures only the cloth, and a test checks its height at each step.

The second test pack had a smaller fault: grey patches inside the letters of the Saturn banners. That version kept only
one of the two copies of the cloth, so the cloth and its letters had different light. The row "The light" is the
correction.

### 11.3 The checks (2026-12-15, the third test pack)

| Check | Result |
| --- | --- |
| Race, courses 3 to 14 | The autopilot drove 6,700 race frames on each course, with the table and without it. The car data has the same hash in the two runs, so the frames do not change the race. |
| Pictures | Alpine, Metropolis, Island, Mountain and Beltway: the cloth is whole, it waves, and the light of the cloth and the letters agrees. The flags of Mountain wave. |
| Builder tests of the change, with the ROMs | 166 passed, 1 skipped. |
| All builder tests, without the ROMs | 884 passed, 1 xfail (the known overlap of the cars block). |

The pictures of the other five Saturn courses are not made. The same code and the same tests cover them.

One small mark stays on the START banner of Metropolis. The light bars inside the "S" are a little lighter than the cloth,
and they go a little past the letter. An enlarged picture shows it.
