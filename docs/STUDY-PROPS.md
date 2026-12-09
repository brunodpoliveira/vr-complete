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
