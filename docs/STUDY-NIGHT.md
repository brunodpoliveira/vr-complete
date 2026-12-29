# Study: a night race

The time of day (`docs/STUDY-SKY.md`, section 7) has Day, Dawn, Morning, Afternoon and Twilight. The project owner also asked for Night, with the words "Study night first" (2026-12-11). This study is that first step. He started it on 2026-12-12: "start the night study".

This document has no game data: only file names, addresses and counts.

## 1. The answer

- **A dark grade alone is easy, and it is a good start.** The grade path of the time of day can make the race dark blue. The HUD keeps its colours. The race does not change. Estimate: 4 to 6 hours.
- **The lamps of the game must stay bright.** A dark grade also makes the lamps dark: the yellow strips in the Bay Bridge tunnel go dark in the test pictures. A list of lamp surfaces that the grade does not touch corrects this. It works with the ray tracer off.
- **The ray tracer can light the road at night.** It already has point lights (section 2). In the test pictures with a dark grade, the tunnel lamps light the road, the walls and the cars with a warm glow. These lights work only with **Display > Quality > Ray tracing** on (Off by default).
- **Car headlights are the most work.** A light cone and a light colour other than yellow need a change to the GPU shader in three forms (Vulkan, Direct3D 12 and Metal). That needs Microsoft's DXC compiler, which this PC does not have. The arcade F-1 also has no headlights, as real Formula 1 cars do not.
- **Recommended:** a Night grade with bright lamps and a dark sky first (part 1). Then the lamps of the courses as ray-traced lights (part 2). Lights placed by the program along the road (part 3) and car lights (part 4) come later, on his word.

## 2. What exists now

| Item | Where | What it does |
| --- | --- | --- |
| The grade of the time of day | `model1::set_colour_grade` (`src/machine/model1.h`), `src/games/vr/time_of_day.h` | A 3 by 3 matrix on the backdrop pens, the 3D colours of the world and the hi-res sky, with a tint that grows to the horizon. The HUD, the 3D gauges and the foreground objects keep their colours. |
| Local lights of the ray tracer | `model1_raytrace::local_lights`, `receiver::local_illumination` (`src/machine/model1_raytrace.cpp`) | A face marked as emissive becomes a point light. Up to 64 lights in each view batch, the nearest to the camera first. Each light reaches 16 units, with a falloff of `(1 - d/16)^2` and the cosine to the surface. A ray from each pixel to each light makes a shadow. |
| The colour of a local light | `model1_raytrace::local_light_color`, `src/gpu/gpu3d.hlsl` (near line 323) | The light adds up to 100 to red, 82 to green and 8 to blue: a fixed yellow. The CPU, SDL_GPU and Metal paths add the same values. |
| The emissive faces | `src/games/vr/video.cpp`, `effect.surface` | The car backfire (strength 1) and the sparks (0.125) are clusters, so each gives one light. Material 0x363 in four track models of the Medium course (Bay Bridge) is the tunnel lamps. These came from the upstream author on 2026-12-03 (bf94610). |
| When the lights work | `sample_lighting` in `gpu3d.hlsl`, `t_rt_local_lights` in `model1_video.cpp` | Only with the ray-traced shadows and reflections on: **Ray tracing** Half or Full. |
| The shader build | `tools/gpu/shaders.sh` | The committed `src/gpu/gpu3d_shaders.h` holds the compiled shaders. A change to `gpu3d.hlsl` needs DXC (SPIR-V and DXIL) and SPIRV-Cross (Metal). Neither is on this PC. Docker is on this PC: the script can run a downloaded DXC in a container. |

## 3. Test pictures

Script: `/home/pc/vr-sets/tools/night-shots.sh`. Bay Bridge at race frames 760, 820, 880 and 940 (the tunnel), at scale 1, with the ray tracer on (`M1_RT_SHADOWS=1`, `M1_RT_REFLECTIONS=1`). The top row is Day. The bottom row uses a dark stand-in grade: Twilight at strength 1.6, with 40 % saturation. The sheet: `/home/pc/MEGA/code/vr/tod-sheets/night-study-tunnel.png`.

What the pictures show:

- The HUD keeps its colours, and it reads well on the dark picture.
- In the tunnel, the lamps light the road, the walls and the car. The light pools show where the lamps are.
- The yellow lamp strips go dark with the grade. They must keep their colour (part 1).
- Outside the tunnel the stand-in grade is purple. A night grade must be darker and bluer, with less red.
- The road lines and the kerbs stay easy to see.

Time: the CPU ray tracer takes about 0.12 s for each frame at scale 1, and about 0.9 s at scale 2. The tests of the night thus run at scale 1, or with the ray tracer off.

## 4. The parts

### Part 1: the Night grade (no ray tracer needed)

1. Add `NIGHT` to `time_of_day.h`, with a dark blue matrix and a dark horizon. Tune it with a sheet of pictures, as for the other times.
2. A list of lamp surfaces that keep their colour: the tunnel strips (material 0x363 of the four models), and the lamp heads of other courses when part 2 finds them. In `push_object` the grade skips these faces. The car backfire and the sparks also keep their colour.
3. A dark sky: the night grade of the sky pens and of the hi-res sky. Stars on the hi-res sky are possible: the program draws small dots on the picture after the grade (only above 1x and in widescreen).
4. A Night row in **Game > Time of day**. With the ray tracer off, the help line says that the lamps do not light the road.

Estimate: 4 to 6 hours, then his choice of the grade from a sheet.

### Part 2: the lamps of the courses as lights (ray tracer on)

1. Find the lamp models of each course: the lamp posts of Bay Bridge (seen beside the road after the tunnel), and the lamps of Metropolis and the other Saturn and PS2 courses. A new test option that logs the drawn models near the camera, and pictures, give the model and the material of each lamp head.
2. Mark each lamp head as emissive in `video.cpp`, as the tunnel lamps are now.
3. At night only, give the lights more strength. The strength is a value of each light, so this needs no shader change.

Estimate: 1 to 2 days. The count of courses with lamps is not known yet. A course with no lamps stays dark: with no lamps, only the dark grade shows.

### Part 3: floodlights placed by the program

A night race of Formula 1 uses tall floodlights along the circuit, not car lights. The program can place point lights along the road: one each N points of the road line, at a height above the verge. It turns each place into the view of the camera (the camera is at 501B00) and adds it to the light list of the frame. The lights have no model, or a simple pole.

Risks: the 64 lights of a batch and the reach of 16 units limit the count of lights in view. The yellow colour stays (no shader change).

Estimate: 2 to 3 days.

### Part 4: car lights

Headlights for the closed cars (the Saturn and PS2 cars, the Prototype) and red tail lights for all cars. This needs a new light with a direction, a cone and a colour, in the CPU path and in the shader. It needs DXC (a download, or a container), a shader build for the three back ends, and a test of the Metal form with no Mac.

Estimate: 3 to 5 days. Not recommended before parts 1 and 2.

## 5. Risks

| Risk | What to do |
| --- | --- |
| Ray tracing is Off by default. With it off, the night is only dark. | Part 1 makes the night look correct without the ray tracer: the lamps keep their colour, and the road lines stay visible. |
| The CPU ray tracer is slow. | The night lights need a GPU. The menu row can say so. |
| Some courses have no lamps. | Part 1 still works there. Part 3 adds lights to each course. |
| The race must not change. | The night changes only the drawing, as the other times do. The same tests apply: strict lockstep and the car hashes. |
| Night and rain together. | The two grades add, as for the other times. A test picture checks it. |

## 6. Questions for the project owner

1. **Which parts?** Recommended: part 1, then part 2. Parts 3 and 4 later.
2. **With the ray tracer off:** show the Night row with a note that the lamps do not light the road, or hide the row? Recommended: show it with the note.
3. **The cup Random row:** can a cup race be at Night? Recommended: no, only when the player chooses Night.
4. **How dark?** A moonlit night where the road is easy to see, or a dark night where the lamps do most of the work? A sheet of pictures can show both.
5. **Stars on the sky:** yes or no?

### 6.1 His answers, 2026-12-12

| Question | His answer | What it changes |
| --- | --- | --- |
| 1. Which parts? | All 4 parts. | The order stays 1, 2, 3, 4. Part 4 needs DXC: a download, with his word on the file and its source before it. |
| 2. With the ray tracer off | Show the Night row, with a note (as recommended). | The help line of the row says that the lamps light the road only with **Ray tracing** Half or Full. |
| 3. The cup Random row | Yes: Random can give Night. | `championship::time_of_day` picks among 6 times, not 5. The cup test checks that each of the 6 times comes up. |
| 4. How dark, and stars | A sheet with a moonlit grade and a dark grade, with stars (as recommended). | Part 1 ends with that sheet, and he picks the grade. |

Estimate for the 4 parts: about 7 to 11 days of work, plus the time of his choices.

## 7. Part 1 done (2026-12-12)

His word: "Yes, all of it". The work is on the branch `vr-night`.

### 7.1 What the program does

| Item | Where | What it does |
| --- | --- | --- |
| The Night time | `src/games/vr/time_of_day.h` (`NIGHT`) | A moonlit grade: dim and blue, with the road easy to see. **Game > Time of day** has Night, and the cup Random row can give it. |
| The sky factor | `colour_grade::sky`, `m_grade_sky_t` (`src/machine/model1.h`, `model1_sky.cpp`) | The backdrop pens get the grade times one more factor for each channel, so the night sky is darker than the ground. |
| The night skybox | `model1::grade_sky_rows` (`model1_sky.cpp`) | Each pixel of blue sky becomes a night sky: a gradient from near black to dim blue, with stars and a moon. The test is the colour before the grade (the inverse of the backdrop matrix): blue well above red and green. The clouds, hills, buildings and the sea keep the night grade. A star is one pixel of the game's sky, so it stays visible when the program scales the picture. |
| The panorama at night | `model1::night_sky`, the layer draw in `model1.cpp` | At night the race draws the sky from the panorama, also with **Background filtering** off. Before, the VR courses used the panorama only in replays or with that filter (`sky_replay_only`), and the race showed the game's tiles. |
| The lamps | `game::surface_effects::lamp`, `src/games/vr/video.cpp`, `push_object` | The tunnel lamps of the Medium course (material 0x363 of four models), the backfire and the sparks keep their colour under the grade. This works with the ray tracer off. |
| The help lines | `src/games/vr/host.cpp` | The Time of day row says that the lamps light the road only with **Ray tracing** at Half or Full. |

### 7.2 His choice

Three sheets of pictures on 2026-12-12 (`/home/pc/MEGA/code/vr/tod-sheets/night-sheet1-courses.png`, `night-sheet2.png`, `night-sheet3.png`, made with `/home/pc/vr-sets/tools/night-sheet.sh` and `night_sheet.py`). Sheet 1 showed a sky that was too light and no stars. Sheet 2 had the sky factor, and still no stars. The cause: with **Background filtering** off (his setting), the race drew the tiles, not the panorama. His word on sheet 2: "it seems we need to default to a night skybox to make it work". Sheet 3 had the night skybox. His choice on sheet 3: "Moonlit".

### 7.3 Tests

- `vr_championship_test`: a cup with a seed gives each of the 6 times more than 15 times in 240 races.
- Script `/home/pc/vr-sets/tools/night-tests.sh`: the car hashes of all races of the unified pack with the drawing on in 16:9, Day against Night, and strict lockstep with Night on Bay Bridge, and on Surfers Road with 60 % saturation.

### 7.4 Limits

- In the 4:3 shape at 1x the program drew no panorama, so the night sky had the dark grade and no stars. Section 11 corrects this.
- The skybox finds the sky by its blue colour. A sky of another colour, such as the orange sky of Metropolis, gets the dark grade with no stars.
- The moon is at one place of each panorama. Some camera angles do not show it.
- A cup that was saved before Night can give other times to its next races, because the cup now picks among 6 times.
- A sky picture that the player adds (`stage_*.png`, `src/host/backgrounds.h`) gets no grade, at any time of day. The VR courses use such a picture only in replays or with Background filtering on.

## 8. Part 2: the lamps of the courses as lights (2026-12-12, merged as c8e9fc8)

His word: "start part 2". The work is on the branch `vr-night2`, made from `5a29610`.

### 8.1 How the lamps were found

1. Script `/home/pc/vr-sets/tools/lamp-laps.sh` takes 24 pictures along a lap of each of the 15 courses, at 1x in 4:3.
2. In each picture, a lamp head gives one pixel. `M1_PICK=x,y,frame` prints the model and the colour of each quad that writes that pixel. The shot test now prints the machine frame of each picture, for `M1_PICK`.
3. `VR_LOG_MODEL_PENS=<model>` prints each face of that model one time: its material, its palette colour, its normal and its lamp flags.

### 8.2 The lamps

| Lamp | Course | Model | Face material | What the program does |
| --- | --- | --- | --- | --- |
| The tunnel lamps (upstream) | Bay Bridge | `0a41d3`, `0a4a12`, `0a7be5`, `0a9b08` | `0x363` | A light by day and at night. At night it is 1.5 times stronger. |
| The tunnel strips | Island (a PS2 course) | `3f434b` | `0x369` | The same as the tunnel lamps of Bay Bridge. |
| The street lamps | All 15 courses of the unified pack draw this model (script `/home/pc/vr-sets/tools/lamp-models.sh`) | `1260b6` (face 0, the glass) | `0x081` | At night only: a light 4 times the strength of a tunnel lamp by day. The glass is unlit at night (colour mode 3), so it shines yellow. |

The other 13 faces of the street lamp are the grey pole (`0x06e`). The game shades the glass dark, because it faces down. So by day the glass is dark yellow, and the white that shows in the pictures is the sunlit arm of the pole.

### 8.3 Pictures

- `/home/pc/MEGA/code/vr/tod-sheets/night-part2-lamps1.png`: Bay Bridge and Island at night, with the ray tracer off and on, and Island by day with it on. The walls of the Island tunnel glow yellow at night.
- `night-part2-lamps2.png` and `night-part2-lamps3.png`: the street lamps with the glass unlit and the stronger light. At race frame 1320 (picture `shot-03020`) a warm pool of light shows on the road under the lamp that the car passes.

Script: `/home/pc/vr-sets/tools/lamp-shots.sh` (`TAG`, `BAY_FRAMES`). The CPU ray tracer takes about 1.5 minutes for each picture at 1x.

### 8.4 Tests

Script `/home/pc/vr-sets/tools/night2-tests.sh`, 2026-12-12, all pass:

- `vr_championship_test`: all checks pass.
- The car hashes of all 32 races of the unified pack, with the drawing on in 16:9, Day against Night: 0 differ.
- Strict lockstep at night on Bay Bridge, with the ray tracer off and on, and on Surfers Road with 60 % saturation: 3 of 3 races equal.

### 8.5 Limits

- The models `1260b6` and `3f434b` are addresses in the unified pack, past the arcade models. A new pack layout can move them. The banners, the backfire and the sparks in `video.cpp` use pack addresses in the same way.
- A light reaches 16 units. The street lamps stand beside the road, so their pools are small and show mostly near the road edge.
- With the ray tracer off, the lamps light nothing. The glass of the street lamps still shines at night.

## 9. Part 3: floodlights along the road (2026-12-12, merged as b18f350)

His word: "start part 3". The work is on the branch `vr-night3`, made from `c8e9fc8`.

### 9.1 What the program does

| Item | Where | What it does |
| --- | --- | --- |
| The floodlights | `src/games/vr/floodlights.cpp`, `floodlights.h` | At night with the ray tracer on, a light each 24 units along the line of the player's car (`car_field::LINE`), 5 units to the left and right in turn, 9 units above the road. Each light has strength 3. The lights within 160 units of the car go to the ray tracer. They have no model. |
| The heights | `floodlights::build` | The line has no height. The program adds up the pitch of each point (`tan(pitch)` times the distance to the next point). It spreads the closing error of the loop along the line, and it sets the height at the point nearest the car to the car's height (field `0x22`). The car's `LINE_PLACE` does not move in the race, because the player drives. |
| The hook | `gameplay_callbacks::world_lights` (`src/games/game.h`) | The game gives lights in world space. `model1::frame_lights` turns them into the view and adds them to the lights of the emissive faces. It keeps the nearest 64, for the CPU and the GPU ray tracers. |
| The camera | `model1::world_camera_now` | The camera of the still world in this picture: the blend of two lists' cameras (`blend_by_records`, `m_world_camera_blend`), or the camera when the list drew the still world (`m_list_world_camera`). This copy is not in the saved state. |

No floodlights show in the look-back view or with a replay camera.

### 9.2 His choice

Sheet `/home/pc/MEGA/code/vr/tod-sheets/night-part3-sheet.png` (scripts `/home/pc/vr-sets/tools/flood-shots.sh`, `flood-shots2.sh`): Big Forest, Bay Bridge and Acropolis at night with the ray tracer on. A: strength 3, 24 units apart. B: strength 1.5, 40 units apart. A lights the whole road and the car in a warm light. B gives small, faint pools. His choice: "A".

### 9.3 How it was checked

- `VR_FLOOD_DEBUG=1` prints the line, the closing error of the heights, and at each 60th call the height of the line at the car. Bay Bridge: the line height stays within 0.5 units of the car along the first 50 points, with pitch sign +1. The eye is above the car, so "up" is +y.
- A probe (removed after the check) turned the car's own position into the view: it fell within 0.2 units of the car's triangles on Big Forest and Acropolis.

### 9.4 Tests

Script `/home/pc/vr-sets/tools/night3-tests.sh`, 2026-12-12, all pass:

- `vr_championship_test`: all checks pass.
- The car hashes of all 32 races of the unified pack, with the drawing on in 16:9, Day against Night: 0 differ.
- Strict lockstep at night on Bay Bridge (ray tracer off and on), on Big Forest (ray tracer on, with the floodlights), and on Surfers Road with 60 % saturation: 4 of 4 races equal.

### 9.5 Limits

- The light is the fixed warm yellow of the ray tracer's local lights. White light needs a shader change (part 4 builds the shaders).
- The lights follow the racing line, not the middle of the road. On a wide road one side gets more light.
- A light reaches 16 units. The road between two lights gets less light.
- The 64 nearest lights include the lamps of part 2. In a tunnel with many lamps, fewer floodlights reach the ray tracer.

## 10. Part 4: car lights (2026-12-12, merged as 65241ac)

His word: "start part 4, install SPIRV-Cross". The work is on the branch `vr-night4`, made from `b18f350`.

### 10.1 The shader tools

| Tool | Where | Check |
| --- | --- | --- |
| DXC 1.10.2611 (SPIR-V and DXIL) | `/home/pc/vr-sets/tools/dxc/v1.10.2611/root`, from the release on GitHub (`linux_dxc_2026_11_25.x86_x64.tar.gz`, sha256 the same as the release's) | Its output is the same, byte for byte, as the committed `src/gpu/gpu3d_shaders.h`. |
| SPIRV-Cross (Metal) | `/home/pc/vr-sets/tools/spirv-cross/build/spirv-cross`, built from the tag `vulkan-sdk-1.4.363.0` of the KhronosGroup repository | Its Metal output is the same, byte for byte, as the committed header. The Ubuntu package (2021.01.15) gives a different Metal output, so the project does not use it. |

The command: `DXC=…/root/bin/dxc LD_LIBRARY_PATH=…/root/lib SPIRV_CROSS=…/build/spirv-cross tools/gpu/shaders.sh` (2 s).

### 10.2 What the program does

| Item | Where | What it does |
| --- | --- | --- |
| Coloured lights with a cone | `model1_raytrace::local_light`, `gpu3d_rt_local_light`, `gpu3d.hlsl`, `gpu3d_metal.mm` | A local light now has a colour, a direction with a cone, and a reach. A light with colour 0 is the warm light of the lamps, with the same result as before. A coloured light adds at most its colour to the pixel. A cone gives full light on its axis and none at its edge. |
| The half-size cache | `gpu3d.hlsl`, `gpu3d_metal.mm`, `gpu3d_sdlgpu.cpp` | Three words for each sample: the flags, the warm light, and the colour of the coloured lights. |
| Lights on an object | `object_effects::lights`, `model1::add_object_lights` | The game gives lights in the space of an object. The program turns them into the view with the object's own matrix, also when the object is hidden. So the lights follow the car as it is drawn, between two game frames and in a replay. |
| The car lights | `add_car_lights` (`src/games/vr/gameplay.cpp`) | At night with the ray tracer on, each car has a red tail light behind it (reach 6). A closed car also has a white headlight in front, with a cone of 22 degrees (reach 40, strength 8). An open car (the arcade F-1, the F-1 70'S, the F-160, the GO KART) has no headlight. The lights ride on the car's shadow object, from the front and the back of the car's outline. `VR_CAR_LIGHTS=0` turns them off. `VR_CAR_HEAD_*` and `VR_CAR_TAIL_*` change them (a study). |

### 10.3 Pictures

Sheet `/home/pc/MEGA/code/vr/tod-sheets/night-part4-sheet.png` (script `/home/pc/vr-sets/tools/car-shots.sh`): Big Forest with the PROTOTYPE, car lights off and on, and Bay Bridge with the COUPE. The headlight lights the road in front of the car. The tail light gives a red glow on the road behind it. A closed car behind the player lights the back of the player's car.

The CPU race of the sheet took 7 minutes with the car lights, against 5 minutes without them.

### 10.4 Tests

Script `/home/pc/vr-sets/tools/night4-tests.sh`, 2026-12-12, all pass:

- The video unit tests (`model1_video_test`, also `--raytrace-switch` and `--raytrace-bvh`), with new checks for a coloured light, a cone and a reach.
- `gpu_raytrace_test` on the GTX 1050 (Vulkan): it reads the new cache of three words, with the same new checks. It needs the PC's own video driver: with `SDL_VIDEODRIVER=dummy` it finds no GPU.
- `vr_championship_test`: all checks pass.
- The car hashes of all 32 races of the unified pack, Day against Night: 0 differ.
- Strict lockstep at night: Bay Bridge (ray tracer off, and on with the COUPE), Big Forest (ray tracer on, with the PROTOTYPE and its lights), Surfers Road with 60 % saturation: 4 of 4 races equal.

The pictures and the tests use the CPU ray tracer. The GPU ray tracer of a race is not checked in a picture here.

### 10.5 Limits

- The Metal shader of `gpu3d_metal.mm` has the same change, but this PC cannot compile it. A Mac build must check it.
- One headlight for each car, on its middle line, not two. Two would double the cost.
- The 64 nearest lights include all lamps, floodlights and car lights. With 40 cars, the far ones get no light.

## 11. Stars in 4:3 (2026-12-12, merged as f3bfe24)

His question on the sheet of part 4 (4:3 at 1x): "what about the stars on the background plate? are they there?" They were not. His word: "Yes, add 4:3 stars". The work is on the branch `vr-night5`, made from `65241ac`.

| Item | Where | What it does |
| --- | --- | --- |
| The cause | `model1::draw_tiles` (`src/machine/model1.cpp`) | At 1x in 4:3 a short path draws the tile layers straight to the picture. That path skipped the panorama, and the night skybox (its stars and moon) is in the panorama only. Above 1x, and in widescreen, the stars were already there. |
| The correction | the same function | At night the sky layer does not take the short path. So the panorama with the night skybox draws at each scale and shape. By day nothing changes. |

Sheet `/home/pc/MEGA/code/vr/tod-sheets/night-stars-4x3.png` (script `/home/pc/vr-sets/tools/stars43-shots.sh`): Big Forest, Bay Bridge and Acropolis at night, at 1x in 4:3, with stars.

Tests (script `/home/pc/vr-sets/tools/night5-tests.sh`), 2026-12-12, all pass: the cup test, and strict lockstep at night on Bay Bridge (16:9, and 4:3 with the ray tracer and the COUPE), Big Forest (4:3, the ray tracer and the PROTOTYPE), and Surfers Road (16:9 with 60 % saturation, and 4:3): 5 of 5 races equal.

## 12. The menu screens keep their colours (2026-12-13)

His report, with a picture of the course screen at Night: "main menu gets affected by color grading". Confirmed. The work is on the branch `vr-cars17`, made from `f3bfe24`.

| Item | Where | What it does |
| --- | --- | --- |
| The cause | `model1::grade_pen` (`src/machine/model1.h`) | The grade changes the backdrop pens 600 to 7FF in each game phase. The course screen (phase 10) and the name entry (phase 1E) use these pens for their own art, so they went dark blue at Night. The saturation changed them too. |
| The switch | `model1::set_grade_scene` (`src/machine/model1.h`) | With the switch off, the grade does not act on the pens, the 3D, the hi-res sky and the stars. A change of the switch grades the pens again from palette RAM. |
| The game | `callbacks.frame_end` (`src/games/vr/gameplay.cpp`) | Each frame, the switch is off in phases 10 and 1E, and on in all other phases. |

The phases of one race (`VR_LOG_PHASES`): 03 attract, 10 course screen, 12 grid, 14 race, 1A goal camera, 1C result, 1E name entry, then 03 again. Pictures at Night (`/home/pc/vr-sets/tools/menu-shots.sh`): the goal camera, the result and the attract race show the 3D course, and the grade is correct on them. The name entry had the same fault as the course screen.

Sheet `/home/pc/MEGA/code/vr/tod-sheets/night-menu-colours.png`: the name entry before and after the fix, the course screen, the grid, three attract pictures and the result, all at Night.

Tests (script `/home/pc/vr-sets/tools/menu-fix-tests2.sh`), 2026-12-13, all pass:

- Pictures at 13 frames of one test run, Night against Day (the test option `VR_SHOT_FRAMES`). The course screen (3 pictures) and the name entry (2 pictures) are the same as Day, pixel for pixel. The attract race (5 pictures), the grid, the goal camera and the result differ from Day, so they keep the Night grade.
- `model1_video_test` and `vr_championship_test`.
- Strict lockstep at Night on Bay Bridge in 16:9, and with 20 cars: 2 of 2 races equal.

Not tested: the attract screens other than the ranking over the race (the title, the SEGA logo), and the cup podium (phase 20). These keep the grade if they use the backdrop pens.

## 13. A large moon that makes the shadows (2026-12-28)

GitHub issue 7 (Disonantemus): "put a big full moon in the sky, that can make shadows". The work is in the worktree `wt-open`, on the branch `vr-open-issues`.

| Item | Where | What it does |
| --- | --- | --- |
| The moon | `model1::grade_sky_rows` (`src/machine/model1_sky.cpp`) | One full moon with a radius of 15 columns of the panorama (before: 5), with dark areas and a halo. |
| Clouds and land | the same function | The moon shines through a cloud, and not through land that is part of the backdrop picture. A cloud has sky below it in its column. The hills and objects of the 3D cover the moon. |
| The shape | `sky_grade_key` (`src/machine/model1.h`) | In widescreen the program stretches the backdrops of the arcade. The moon is narrower on the panorama then, so it is round on the screen. A new screen shape builds the picture again. |
| The shadows | `model1::moon_light` (`src/machine/model1_video.cpp`) | At night the light of the ray tracer comes from the column of the moon, at a height of 35 degrees. The shadows need **Display > Quality > Ray tracing**. A replay gets the same direction. |

Pictures (`/home/pc/vr-sets/tools/moon-shots.sh`, and `logs/moon/`): Bay Bridge and Pacific Coast at Night, in 16:9 and 4:3. On Bay Bridge with the ray tracer, the shadow of a lamp post points away from the moon. The line of one shadow, made longer, meets the horizon at column 386 of the enlarged picture, and the centre of the moon is at column 385.

Limits:

- The moon does not move during a race. Each step would build the sky picture again, and the blocky tiles would show for about 10 frames.
- The moon is drawn lower than 35 degrees, so that it shows above the road. The shadows are thus shorter than the picture of the moon says.
- With the ray tracer off, the moon makes no shadows.
