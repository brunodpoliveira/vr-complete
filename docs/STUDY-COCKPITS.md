# Study: a cockpit for each car that is not the F-1

The project owner asked on 2026-12-02: "do we have \"custom cockpits for the other cars\" as a stretch goal?". On 2026-12-03 he put it in the overnight order: "take a look into custom cockpits for all the non-f1 cars". This study says what the program does now, what the discs give, and a plan. No game change is in this study.

## What the program does now

- The cockpit view is camera 1 (the byte 501D02, set by FF1482). The camera stands where the arcade F-1 driver sits, for each car.
- For a car of the car directory, the program hides four things in that view (`src/games/vr/gameplay.cpp`, report 16). These are the arcade wheel objects, the body, the cockpit object of the builder, and the damaged F-1 parts. So the view shows the road and the dashboard of the arcade F-1, with its steering wheel and hands.
- The builder makes a cockpit object for each car (`extended/vrtools/arcade/cardir.py`, COCKPIT_FRONT and COCKPIT_TOP): the front part of the body below the eye line of the F-1. The program does not draw it now (report 16).

So each car that is not the F-1 has the cockpit of the F-1.

## What the discs give

| Cars | Source | What it has |
| --- | --- | --- |
| PS2: F-1 70's, Prototype, Coupe, Classic | `DATA/CAR/CAR0N.PAC` on the disc, and the PS2 program | A driver-view body for each car (`car0N_Dr.bin`): the cabin and the hood as the driver sees them. The eye of the driver (EYE, 0x1ED020) and a look point (LOOK, 0x1ED070) for each car. `extended/vrtools/ps2/car.py` reads all three already (`drivers_view`, `eye`, `look`). |
| Saturn: Go Kart, F-160, Saturn Coupe, GTP | `VRSRCDIR/CARS0000` and the program `VRCODELO` | Four bodies (levels of detail) and the wheels. No driver-view model is known. Not checked: whether the Saturn program has an eye place for each car, as the PS2 has. |
| 32X: Stock car, Prototype | The 32X ROM (`extended/vrtools/deluxe32x.py`) | The bodies. No driver-view model is known. Not checked: the cockpit view of the 32X version (the public disassembly can tell). |

The builder note of M7 gives the reason that the program does not use the PS2 driver-view body now. The arcade camera is at the F-1 seat, and in a closed car the cabin of that model covers the picture. With the eye place of the car, the cabin is around the camera, as on the PS2.

## The plan

1. **Move the camera to the eye of the car.** The pack gets the eye place of each car in its directory entry. For a PS2 car it is EYE. For a Saturn or 32X car it is a place at the seat of the body model. A small routine in the pack reads the camera offset from a cell, as the wheel places do now (WHEEL_CELL). The program sets the cell for the player's car. Test: a picture in the cockpit view of each car, and the strict lockstep test.
2. **PS2 cars: the driver-view body as the cockpit.** The builder writes `car0N_Dr.bin` as the cockpit object of the car, in place of the front part of the body. The program draws it in the cockpit view, and hides the arcade dashboard (the steering wheel and the hands stay, or go: a question for the project owner).
3. **Saturn and 32X cars: a cockpit from the body.** First, look in the Saturn program and in the 32X disassembly for a cockpit model or an eye place. If there is none, the builder makes a cockpit from the body. It has the hood (the front part of the body, cut at the eye line of the car) and a simple dashboard (a dark panel).
4. **Damage.** The damaged F-1 parts stay hidden for each car. A car of the directory has no damaged model of its own.
5. **His drive.** Each car in the cockpit view on two courses.

Effort: about 2 to 3 days. Step 1 is the base for steps 2 and 3. The PS2 cars (step 2) are the quickest result, because the disc has their cockpits.

## Questions for the project owner

1. In a car with its own cockpit, keep the arcade steering wheel and hands, or hide them?
2. For the Saturn and 32X cars, is a cockpit made from the body (a hood and a simple dashboard) good enough, or only a cockpit from the game data?
3. Start with the 4 PS2 cars (step 1 and step 2), and do the 6 other cars after your drive?

## His answers (2026-12-03) and the first part

1. Keep the arcade steering wheel and hands.
2. For the Saturn and 32X cars, look for a cockpit in the game data first. Make a cockpit from the body only if the data has none.
3. Yes: start with the 4 PS2 cars, and do the 6 other cars after his drive.

What the work found:

- The PS2 table EYE is not the eye of the driver. It is the place of the steering wheel.
- The EYE value of the F-1 (0.39 high, 0.90 to the front) is the place of the arcade steering wheel. The LOOK value is the place of the arcade dashboard panel. Upstream found the same in cars stage 2b (`cockpit_move` in `arcade/cars/install.py`).
- So the cockpit of a PS2 car is the F-1 cockpit, moved by D. D is the steering wheel place of the car less that of the F-1 (y and z).
- The camera, the steering wheel with the hands and the needle move by D.
- The Coupe and the Classic have the driver to one side (0.30 and 0.26 from the centre line). The camera of the game has no side offset.
- So the builder moves the driver view model of these two cars to the side, by the x of the steering wheel. Then the camera on the centre line is at the seat. Only the cockpit view shows this model.

What the pack and the program do (COCKPIT_CELLS in `extended/vrtools/arcade/cardir.py`, `set_cockpit_cells` in `src/games/vr/gameplay.cpp`):

| Part | Change |
| --- | --- |
| Builder | The cockpit object of a PS2 car is `carNN_Dr.bin`, drawn from both sides. The car entry has D at +80 (two floats). The Saturn and 32X cars have 0 and 0 there and keep the arcade dashboard. |
| Game code (13 places, each at its length) | These now come from cells at 0x411E00 in the battery RAM of the program: the address of the view table, the switch of the cockpit object, the 8 places of the dashboard parts, the 3 damaged cockpit records. |
| Program | It fills the cells at the reset and on each frame, with the arcade values or with the car values moved by D. In the cockpit view of a car with its own cockpit, it hides the arcade backing and panel. It shows the cockpit object and the wheels of the car. |

After a crash, the game draws a damaged F-1 cockpit body in place of the cockpit object. For a car with its own cockpit, the three cells hold the cockpit row of the car. So its cockpit stays.

His report of 2026-12-03, after the first pictures: the F-1 70'S showed no wheels. The program hid the wheel objects in the cockpit view of each car of the directory (report 16). A car with its own cockpit now shows its wheels: the F-1 70'S shows its front wheels, and the body of each closed car covers its wheels.

His second report of 2026-12-03, with a picture of each car: the Prototype and the Coupe showed no roof, the needle went over the dial, and the dials had no yellow and red marks. Then: "Yes, mirror them", and "also paint the interior of the roof black, the grey looks out of place". The corrections:

| Fault | Cause | Correction (`cardir.py`) |
| --- | --- | --- |
| No roof | The `_Dr` model of a closed car has no roof, and the arcade eye is lower than the roof line of the car. | `CAMERA_MOVE` moves the eye of the Prototype (0.08 up, 0.30 back), the Coupe (0.25 back) and the Classic (0.20 back). The cockpit object also gets the body faces above the eye, in black (`ROOF_RGB`). The glass faces stay out (`GLASS_MAX`). |
| No dial marks | The marks are flat faces on the dial face. The game sorts by the nearest corner, so the dial face often drew last and covered them. | `lift_decals` moves each mark a little toward the eye, on the line of sight. Then the marks are always nearer. |
| Needle over the dial | The pivot of the arcade needle was at the arcade place moved by D, not at the dial centre of the car. | The car entry has the needle pivot at +88 (y and z, on the line from the eye to the dial centre). The program uses it in place of the arcade place. The entry is now 96 bytes. |
| Red line on the left | The PS2 model has its left side at +x, and the arcade car at -x. The builder kept the PS2 x, so each PS2 car was a mirror image. | `ps2_car_quads` and `ps2_wheel_places` turn x over (and y and z, from the PS2 frame), and the corners of each face go in the opposite order, so that the outer side stays outside. Each body has the same share of faces that look out as before. |

The chase view shows the mirrored body too, so the Coupe and the Classic now have the driver on the correct side.

His third report of 2026-12-03: "prototype cockpit roof needs pillars and to be slightly larger to fully cover the top". The sky showed in a strip above the Prototype's roof. The top of its canopy is dark (0, 0, 0) like its glass, and the roof rule left out each face of a glass colour. The canopy has no frame faces between the windshield and the side windows, so the model has no pillars. A test with the camera lower did not work: the canopy is so low that the roof then leaves the picture. The corrections (`cardir.py`):

| Fault | Correction |
| --- | --- |
| Sky above the roof | The roof takes each body face above the eye line, dark or not (all closed cars). |
| No pillars | `a_pillars`: a black strip of 0.06 on each edge that a side window shares with the windshield, in front of the eye and up to the roof (`PILLAR_CARS`: the Prototype only). The two A-pillars of the model run from the roof's front corners (x ±0.32, at the eye's height) to the cowl (x ±0.34, y 0.56), so they show as two slanted bands at the sides. |

His answer to the preview: "Keep model pillars" (no upright pillars that the model does not have).

The preview renderer in `/home/pc/vr-sets/tools/cockpit` now uses the game's view, measured in a picture of the Prototype: a focal length of 280 pixels and the view centre at row 222.

## Part 2: the Saturn and the 32X cars (2026-12-03)

His answer for these cars: "check the cockpit from game data option first, if that's not feasible then cockpit from body". The study read the Saturn disc and the 32X ROM first.

### What the Saturn disc gives

Each car file of `VRSRCDIR/CARS0000` starts with a table of pointers (76 to 82). The pointers after the pictures point at meshes between the bodies and the wheels. The study decoded them with `saturn.course._decode_mesh`:

| Pointer | Mesh | In the files |
| --- | --- | --- |
| 73 | The shadow: flat faces at y 0 | All cars |
| 74 | The cockpit model: the hood and the dashboard with dials, as the driver sees them | All cars |
| 75 | The steering wheel with the hands, at the origin (118 points, 65 faces) | All cars |
| 76, 77 | The two front wheels of the cockpit view | The open cars only (Formula, F-160, Go Kart) |

The cockpit model of a closed car (Coupe, GTP) has no roof and no pillars. The Saturn game shows the sky above the dashboard. The project owner asked for a roof on these two cars (2026-12-03).

The program `VRSRCDIR/VRCODELO` has three tables of 6 rows, in the order of the wheel table at 18EF0 (Formula, F-160, Go Kart, Coupe, GTP, the second Formula). Each row is x, y, z in 16.16 fixed point, in Saturn units (times 11.7 for arcade units):

| Table | Formula | F-160 | Go Kart | Coupe | GTP |
| --- | --- | --- | --- | --- | --- |
| 1D454: the eye | 0, 0.0762, -0.0313 | 0, 0.0625, -0.0312 | 0, 0.0703, -0.0234 | 0, 0.0977, -0.0312 | 0, 0.0781, -0.0156 |
| 1D7D8: the steering wheel (75) | 0, 0.0412, 0.0059 | 0, 0.0285, 0.0089 | 0, 0.0397, 0.0114 | -0.0173, 0.0691, -0.0002 | 0.0108, 0.0442, 0.0244 |
| 1D820: the left front wheel (76) of the cockpit view, in arcade units | -0.71, 0.28, 0.45 | -0.64, 0.32, 0.73 | -0.55, 0.21, 0.47 | 0, 0, 0 | 0, 0, 0 |

The table 1D820 has a row of zeros for the closed cars, which have no meshes 76 and 77. The mesh 76 has its side face at +x, so it is the left wheel (its side face is toward the driver), and 77 is the right wheel at +x.

How the study found the tables: a search of the program for 6-row tables whose first and last rows are equal, as in the wheel table. Three facts confirm them:

- For all five cars the eye is about 0.033 above and 0.037 behind the steering wheel.
- The steering wheel of the Coupe is to the left and that of the GTP is to the right. The dials of their cockpit models are on the same side.
- A picture from each eye shows the cockpit model with the steering wheel and the hands at their place, as in the Saturn game.

### What the 32X ROM gives

Correction of 2026-12-04: the ROM has a cockpit model for each car. See "The 32X cockpit models" below. The first search, as written on 2026-12-03:

The ROM has no cockpit model. A search of the whole ROM for models in the car format found the three cars, the pit crew figures (82 or 94 points, before the cars) and the pieces of the courses. No model near the cars has the size of a dashboard. The public disassembly has a cockpit camera mode (0x80AE in the USA ROM), but its notes are not reliable, and the study did not find an eye place for each car in it. So the 32X cars get a cockpit from the body.

### What the builder does (`extended/vrtools/arcade/cardir.py`)

D has the meaning of part 1: the move of the camera, of the arcade steering wheel with the hands, and of the needle from the F-1 places. For these cars D is the eye of the car less the eye of the arcade F-1 (y 0.61, z 0.62, from the view table: `eye_of_row` in `arcade/cars/install.py`). So the arcade steering wheel and hands keep their F-1 place against the eye of the driver.

- **Saturn cars** (`saturn_cockpit`): the cockpit object is the cockpit model (74). D comes from the eye table 1D454. The builder moves the model by the x of the steering wheel (table 1D7D8), as for the PS2 Coupe. So the camera on the centre line is at the seat, and the arcade steering wheel is at the place of the Saturn steering wheel. The GTP is not moved (SATURN_ON_CENTRE): its canopy is only 0.28 wide at the roof, and at the seat the camera was at the edge of the canopy (his report of 2026-12-03). Its camera stays on the centre line, as in the Saturn game. For the two closed cars (Coupe, GTP) the camera moves back by 0.30 and 0.25 (SATURN_CAMERA_BACK), with the arcade steering wheel, and the roof of the body is added (`roof_from_body`). The Saturn bodies have no pillar faces: the windscreen glass goes on into the side glass. So each side gets a black strip 0.06 wide along the edge between them (SATURN_PILLARS, his request of 2026-12-03). The GTP strip starts at the back of its roof, along the edge of the roof and the side glass (the roof rail). Without the rail, the side glass showed sky between the roof and the top of the pillar (his report of 2026-12-03). The rail and the pillar are one strip, so they have no gap at the top of the pillar. Each point of a strip goes to the nearest corner of the body (`pillar_strips`). A strip with rounded values was 0.004 off the roof, and that showed a line of sky beside the eye. The Go Kart gets the two front wheels of the Saturn cockpit view (meshes 76 and 77 at the place of table 1D820, SATURN_WHEEL_MODELS). Its own wheels are beside the driver, out of the picture. The Saturn draws the two meshes 0.46 farther to the front, where the driver sees them (his question of 2026-12-03). They do not turn or steer. At the Saturn eye the roof is above the picture. The closed PS2 cars do the same (CAMERA_MOVE in the main tree).
- **32X cars** (`deluxe_cockpit`): the cockpit object has the hood (the body faces in front of the dashboard and below the eye), the roof and the pillars (seen from inside, dark), and a dark dashboard panel. The panel has a back face just in front of the arcade needle and a top face to the foot of the windscreen. The eye is a seat place from the body (DELUXE_SEATS). The Prototype canopy has no pillar faces, so it gets a black strip on each side, as the GTP: along the edge of the roof and then down the edge of the windscreen (DELUXE_PILLARS, his requests of 2026-12-03). The Stock car has its own pillar faces, but it is 1.4 wide at its windscreen. From the centre line its pillars are at the corners of the picture or out of it (his report: no pillar at all). So its seat is 0.30 to the left, as in a stock car (DELUXE_SEAT_X), and the cockpit moves to the right, as the Saturn Coupe does. The left pillar then goes from the roof to the hood in the picture. The ROM gives no seat place: the 0.30 is a choice.
- `roof_from_body`: the body faces in front of the eye that are not glass, and that are above the eye line less 0.05 (the rule of the PS2 roofs) or cross the eye line (the pillars). They are black, as the project owner said for the PS2 roofs. A body face is glass when its largest colour channel is below 100 (the windows of the 32X and the Saturn cars are dark).

| Car | Cockpit | D (y, z) | Eye (y, z) |
| --- | --- | --- | --- |
| GO KART | Saturn model 74 and the wheel models 76, 77 | +0.21, -0.34 | 0.82, 0.28 |
| F-160 | Saturn model 74 | +0.12, -0.51 | 0.73, 0.11 |
| SATURN COUPE | Saturn model 74, steering wheel 0.20 to the left, roof and pillars | +0.53, -0.90 | 1.14, -0.28 |
| GTP | Saturn model 74 on the centre line, roof, roof rails and pillars | +0.30, -0.48 | 0.91, 0.14 |
| STOCK | From the body, seat 0.30 to the left | +0.35, -1.02 | 0.96, -0.40 |
| PROTOTYPE 32X | From the body, roof rails and pillars | +0.17, -0.37 | 0.78, 0.25 |

The 32X seats, from the body profile at x 0: the Stock car has its roof 1.03 high from z -0.8 to 0.1, and its windscreen goes down to 0.67 at z 0.74. The Prototype has its canopy 0.86 high from z -0.2 to 0.2, and its windscreen goes down to 0.57 at z 1.10. The first eyes (Stock 0.90, -0.45 and Prototype 0.75, -0.05) showed only a narrow band of road above the hood and the dashboard (his report of 2026-12-03). The hood is the limit, not the panel: below the foot of the windscreen the driver looks into the car. So the Prototype eye moved 0.30 to the front and 0.03 up. The Stock eye moved 0.06 up and 0.05 to the front. Farther to the front, its pillars are out of the picture. The hood and the dashboard are lower in the picture. Higher eyes bring the roof down into the picture. The Stock car gains only about 10 lines of road: its fenders are 0.70 high as far as z 1.5, and they hide the road from each eye under its roof.

The runtime needs no change: a car with D not 0 and 0 has its own cockpit (`own_cockpit` in `src/games/vr/gameplay.cpp`). The open cars (Go Kart, F-160) show their wheels, as the F-1 70'S does.

Limits of part 2:

- The GTP steering wheel is 0.13 to the right of the arcade steering wheel, because the GTP camera stays on the centre line. So its dials are to the right of the arcade steering wheel, as in the Saturn game.
- The 32X dashboard is a plain dark panel with no dial. The arcade needle stays on it, at the place of the hidden arcade dial.
- The Saturn steering wheel model (75) is not used: the arcade steering wheel and hands stay. The F-160 shows its own wheels (the arcade wheel objects), at the place of its meshes 76 and 77. The Go Kart shows the meshes 76 and 77, which do not turn.
- The study did not run the Saturn game (no Saturn emulator on this PC). The Go Kart wheels come from the Saturn data, not from a picture of the game.

## The cockpit after a crash (2026-12-03)

His order: "do the crash test next". The tool is `/home/pc/vr-sets/tools/crash-drive.sh PACK NAME COURSE CAR [VIEW]`. It makes a swerve at race frame 900 (`VR_TEST_SWERVE`) and logs the damage bits (`VR_LOG_DAMAGE`). The pictures are in `/home/pc/vr-sets/logs/crash`.

- The game damages a car only on the Acropolis data index (`docs/OPTION-B.md`), so the test races on Acropolis. Nine of the 10 cars got damage in the race. The F-160 got none.
- The damaged F-1 parts stay hidden. Each car keeps its own cockpit after a change of the damage bits.
- A big crash moves the camera out of the car and back, also in the cockpit view. From the crash to the return the game draws the body of the car, not the cockpit object. A log of the drawn objects shows this from race frame 938 to 1136 (CLASSIC). So the flip shows the body from outside. This is correct.
- Fault: on the way back the camera goes through the body. The CLASSIC is tall and closed, and the view was black for about 20 frames. The COUPE showed the inside of its body.

The correction is in `src/games/vr/gameplay.cpp` (`camera_inside_model`). In the cockpit view, the program does not draw the body of the player while the camera is inside the box of the body. It also hides the wheel objects of the car on that frame and the next. The box comes from the vertices of the model. The camera position comes from the object matrix of the renderer.

Pictures after the correction: the CLASSIC shows the road and the arcade steering wheel from race frame 1110 to 1130, and its cockpit at 1140. The COUPE shows the road from 1120 to 1140, with no wheels in the air.

## His reports in the wide view (2026-12-04)

He played pack 21 at 16:9 and sent three pictures. The test driver makes the same pictures with `VR_SHOT_ASPECT=1.7778`. Before each fix, wide drives on a copy of his pack showed each fault. The tool is `/home/pc/vr-sets/tools/cockpits3-repro.sh`.

| Report | What the pictures and the data show | Fix |
| --- | --- | --- |
| The Prototype 32X shows the road on both sides | The dark panel went 0.45 to each side. A 16:9 picture shows more to the sides than 4:3, so the road showed beside the panel. | The 32X cars now use the cockpit models of the ROM (below). The panel of the cockpit from the body goes `DASHBOARD_HALF` (1.5) to each side of the eye, for a ROM with no cockpit model. |
| The GTP shows the road at the bottom of the cockpit | Rays through the grey points of the picture hit no face of the cockpit model. The model has no floor between the side pods and the dashboard. | `SATURN_FOOTWELL`: a dark wall across the car, 0.85 in front of the eye, from 0.05 up to 0.45 below the eye. All faces of the cockpit are nearer, so they draw over it. |
| The PS2 Prototype roof gives too little view | Its eye was 0.08 up, at the height of the front edge of the canopy. The roof came down to the horizon. | `CAMERA_MOVE` of the Prototype: 0.0 up, 0.30 back. The roof covers the top quarter of the picture. |
| The needle goes in and out | `M1_PICK` on a needle pixel: the needle of the rev counter is object 103194, a face 0.30 in front of the camera. The roof faces go past the camera, so their nearest corner is nearer (-0.40), and they drew over the needle on some frames. The needle went away for the GTP, the Stock and the Prototype 32X, and it never showed for the PS2 Prototype. | `src/games/vr/video.cpp`: the needle is a foreground object, as the SEGA logo. A foreground object draws after all other faces. |

The preview tools take a picture width: `PW=683` gives a 16:9 picture of 384 lines.

### The 32X cockpit models (2026-12-04)

His message with two pictures of the 32X game: "the 32x stock and prototype DO HAVE cockpit views". The first search looked for models near the cars with the size of a dashboard, and so it did not find them. The cockpit models are whole front parts of the cars.

How the game finds them:

- In the cockpit view the SH2 processors draw the record of the player's car with the flag 2, relative to the camera, with two wheel records and one more record that turns with the steering (the routine at 06001C96, as the public 32X renderer project `VirtuaRacingDeluxeEnhanced` reads it).
- Each car has a block of models in the ROM: its body for the other drivers, its wheels, its shadow and its cockpit model. The SH2 processors copy a block to 0x0603C000.
- The car tables of the 68000 program (from 0x16C36) point at the models in that copy. The wheel models confirm the place: 0x0603D450 is the Formula wheel at ROM 0x281450, and 0x0603D214 is the Stock car wheel at ROM 0x284FAA.
- The model after the shadow in each table is the cockpit model: 0x281BA6 (Formula, 68 points), 0x285524 (Stock car, 77 points) and 0x288738 (Prototype, 43 points). The steering wheel with the arms is 0x28211A.

The models of a block have the front of the car at +z. The large bodies of `deluxe32x.CARS` have it at -z. So a block is in the frame of the arcade car with no turn, and a move along z: the front of the block body goes to the front of the large body. `deluxe32x.cockpit` reads a cockpit model, and it checks the point count. A ROM with another count keeps the cockpit from the body.

The eye (`DELUXE_EYES`, in the frame of the body before the move of `deluxe_car`) makes the picture of the arcade camera look as his pictures. The tool is `/home/pc/vr-sets/tools/cockpit3/fit32x.py`. The HUD covers the top 50 lines of the picture with black. With the Stock eye at 0.90, the roof was under that band, so the eye went up to 0.95.

| Car | Eye (y, z) | His picture | The picture of the arcade camera |
| --- | --- | --- | --- |
| STOCK | 0.95, 0.0 | A dark roof band at the top, the hood in the middle, a large grey dashboard | A dark roof band below the black band of the HUD, the hood at the middle |
| PROTOTYPE 32X | 0.70, 0.60 | No roof, the hood edges at the sides, a grey dashboard | The same |

The 32X camera is on the centre line, and its steering wheel is at the right. The arcade steering wheel and hands stay in the middle, as for the other cars.
