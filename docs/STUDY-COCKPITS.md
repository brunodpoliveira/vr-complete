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
