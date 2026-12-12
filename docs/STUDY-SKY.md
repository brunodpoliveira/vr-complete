# Study: sky colours, saturation and a time of day

This study is for the last open stretch goal in `docs/ROADMAP.md`, "Sky colours and a time of day". The source is GitHub issue 3 (2026-12-02): a "fake" time of day for the sky (dawn, morning, afternoon, twilight), and a saturation change for all colours. The project owner added it on 2026-12-04 with the time trial. He started this study on 2026-12-09: "Yes, start the study".

This document has no game data: only file names, addresses and counts.

## 1. The answer

- **Saturation is a small change.** The CRT colours shader (`src/host/crt_colours.h`) already sends the full picture through a 3 by 3 matrix. A saturation setting is one more matrix in that product. No new shader, no pack build. Estimate: 2 to 3 hours.
- **A time of day can be done in the program only, with no pack build.** The program draws each colour of the race from two tables: the palette (the sky and the 2D layers) and the colour table (the 3D). The program can grade the colours that it reads from the two tables. It must not change the tables in the emulated RAM, so the race stays the same. Estimate: 2 to 3 days.
- **The hi-res skies follow the palette by themselves.** `model1::tint_sky` already fits each hi-res sky picture to the palette of the game, for the rain grey. A graded palette thus grades the hi-res sky too.
- **Recommended:** part 1 is the saturation. Part 2 is a time of day in the program: a row in the Game menu, one grade for each time, a gradient on the sky band, and the 3D graded to match. A grade made by the builder for each course is possible, but it needs pack builds and bank room (section 6).

## 2. What exists now

| Item | Where | What it does |
| --- | --- | --- |
| CRT colours, brightness, gamma | `src/host/crt_colours.h`, `src/host/main.cpp` (`crt_colours`, `brightness`, `gamma`) | One fragment shader: the picture to linear light, through a 3 by 3 matrix, out by the sRGB curve. Brightness scales the matrix. Only on the GPU renderer of SDL. The menu and the notices are drawn after it, so they do not change. The HUD is a part of the game picture, so it changes. |
| The rain grey of the sky | `extended/vrtools/arcade/weather/rain.py` (`grey_sky`, `course_sky`) | The builder makes a grey copy of the backdrop colours of each course. Game code from the builder writes it to palette RAM 0x900C00 at the start of a rain race. This block is the first palette block of each course, up to 512 colours. |
| The rain grade of the 3D | `rain.py` (`overcast_table`, `GRADE_ROWS`) | Game code writes a new colour table (palette value and light level to the shown value, for each channel) over about 32 passes. The colour table is at 0x910000. |
| The hi-res sky | `src/machine/model1_sky.cpp` (`tint_sky`, `prepare_sky`), `src/host/backgrounds.h` | Above 1x and in widescreen the program draws the backdrop picture of the builder in place of the tile layer. When the palette of the sky changes and then holds still for 6 frames, `tint_sky` fits one colour change (3 by 3 and an offset) from the builder's palette to the game's palette. Then it applies the change to the picture. |
| Palette to colours | `model1::model1_paletteram_w` (`model1_video.cpp`), `m_pens` (`model1.h`) | Each palette write makes a 24-bit colour in `m_pens`. The tile layers and the sky read `m_pens`. |
| The 3D colours | `model1_video.cpp`, the lambda `colour_of` and the direct polygon path near line 2438 | Each polygon colour goes through the colour table `m_color_xlat` (palette value and light level). A hook for each polygon (`effect.colour`) exists before it. |
| The light of the ray tracer | `model1_video.cpp` (`rt_light`, `light_override`) | The ray-traced shadows use the light vector of the game's TGP. |

## 3. Part 1: saturation

1. Add a setting `saturation` in percent (0 to 200, 100 as now) beside `brightness` and `gamma` in `src/host/main.cpp`: the config, the settings file and the Video page row.
2. In `crt::Colours::draw`, multiply the preset matrix by a saturation matrix: `S = luma + s (I - luma)`. Each row of `luma` is the Rec. 709 weights (0.2126, 0.7152, 0.0722). The matrix works in linear light, so the weights are correct there.
3. Add `saturation != 100` to the three tests that turn the shader on (`plain`, `crt_on` and the "not on this renderer" notice).

Limits:

- It changes the full game picture, the HUD too. The issue asks for "everything", so this agrees.
- It works only on the GPU renderer of SDL, as brightness and gamma.

Tests: a unit test of the matrix (s = 1 gives the preset, s = 0 gives grey with the same luminance). A picture at 0, 50, 100 and 150 percent on one course.

## 4. Part 2: a time of day in the program

### 4.1 The parts

| Part | Where | What |
| --- | --- | --- |
| The choice | `src/games/vr/host.cpp`, beside the Weather row | A row "Time of day": Day (as now), Dawn, Morning, Afternoon, Twilight. The cup page gets "Random" or "Day", as its Weather row. |
| The grade | a new small file, for example `src/games/vr/time_of_day.h` | For each time: a 3 by 3 colour matrix with no offset (black stays black, so the fades to black stay correct), and a gradient for the sky band (a tint at the horizon and a tint at the top). |
| The sky and the 2D background | `model1_paletteram_w` | For the pens of the sky block (palette RAM 0x900C00, the block that the rain greys), the program writes the graded colour to `m_pens`. Palette RAM keeps the game's value. Then `tint_sky` fits the hi-res sky to it, as for the rain. |
| The gradient on the sky band | `model1_sky.cpp`, after `tint_sky` and `prepare_sky` | Each row of the sky picture gets the gradient tint once, when the picture is made. The top row gets the same tint as the flat colour above the band, so no line shows there. At 1x the tile layer gets the flat grade only. |
| The 3D | `colour_of` and the direct polygon path in `model1_video.cpp` | The colour after the colour table goes through the matrix of the time. Precompute it as 3 tables of 32 entries, so each polygon costs 3 additions. |
| The HUD | the same places | The HUD must not change. The rain keeps black the colour-table entries of the HUD map line (`LPROT` in `rain.py`). The implementation must find the HUD objects (by their owner or their palette line) and skip them. |

### 4.2 Why the race does not change

- The program changes only what it draws. Palette RAM and the colour table keep the values that the game writes.
- The game reads palette RAM: the rain code compares colours 1 to 3 of the sky block (`SKY_COMPARE`) to know if its grey is still there. These reads see the game's own values.
- Tests: the strict lockstep test, the car hashes and the laps of the test driver must be equal with each time of day. This is the same test set as for the 32X sky.

### 4.3 With the rain

The two grades add. Rain writes its grey to palette RAM and its table to the colour table. The time of day then grades what the program reads. "Twilight in the rain" thus is darker and greyer than each one alone. If that looks wrong, the program can use a lighter grade when it rains.

### 4.4 Risks

| Risk | What to do |
| --- | --- |
| `tint_sky` waits 6 still frames before it fits. A grade that changes during the race leaves the tiles on screen. | Keep the time of day fixed for a race. A change in the race needs a different path: grade the sky picture each frame on the GPU. |
| A fit with 3 by 3 and an offset gives a flat grade. The gradient must come after it. | Apply the gradient as a separate step on the picture that `tint_sky` makes. |
| The sky block has a different count of colours on each course (up to 512). | Read the count from the course, or use the palette lines of the sky picture (`sky_art.lines`) and the flat colour line. |
| The 3D grade must match the sky. A warm sky over a cold road looks wrong. | Tune each time on 3 courses (one arcade, one Saturn, one PS2) with pictures, then check the 15 courses. |
| The ray-traced shadows keep the game's sun. A twilight with short shadows can look odd. | No change in part 2. A sun moved for the shadows only is possible later (`light_override`). The shading of the 3D comes from the TGP, so it keeps the old sun. |

### 4.5 Steps and estimate

1. The grade file and the menu row, with the settings key. 2 hours.
2. The sky pens and the sky gradient, with pictures at 1x and at scale 3 in 16:9. 4 to 6 hours.
3. The 3D grade and the HUD exception. 4 to 6 hours.
4. Tune the 4 times: a sheet of pictures (3 courses, 4 times, 2 strengths) for the project owner to choose. 3 to 4 hours, then his choice.
5. The tests of 4.2, the cup Random row, and the README. 3 hours.

Total: 2 to 3 days of work, plus the time of his choice. No pack build. It works with each pack, the custom tracks and the older packs.

## 5. Questions for the project owner

1. **Which times?** The issue lists dawn, morning, afternoon and twilight. Day (as now) stays the default. Night needs lights on the cars and the scenery: not recommended.
2. **Where is the choice?** Recommended: a row in the Game menu beside Weather, and a Random row on the cup page.
3. **Fixed, or the light changes during a race?** Recommended: fixed for a race (section 4.4).
4. **Best times:** recommended that the time of day is not a part of the key of a best time or a ghost. The time of day changes no lap time.
5. **Saturation:** a setting for the full picture with the HUD, on the Video page, 0 to 200 percent. Is that correct?

### 5.1 His answers, 2026-12-11

| Question | His answer | What it changes |
| --- | --- | --- |
| 1. Which times? | Dawn, Morning, Afternoon, Twilight and Night. Day stays the default. His word on Night: "Study night first". | The first version has the 4 times of the issue. Night gets its own study, with estimates, before any work on it. That study looks at a dark grade, car headlights and lights of the scenery. |
| 2. Where is the choice? | A row in the Game menu beside Weather, and a Random row on the cup page (as recommended). | None. |
| 3. Fixed, or changes during a race? | "a for first version, stretch goal is b". | The first version keeps one time for each race. A light that changes during a race is a stretch goal. It needs a sky grade on the GPU for each frame (section 4.4). |
| 4. Best times | The time of day is not a part of the key of a best time or a ghost (as recommended). | None. |
| 5. Saturation | "Not the HUD". | The CRT shader cannot do this, because the HUD is a part of the game picture there. So the saturation goes into the grade of part 2: one more matrix for the pens and the 3D colours, with the same HUD exception. The setting stays on the Video page, 0 to 200 percent. Part 1 then needs the grade path of part 2 (steps 2 and 3 of section 4.5). Alone, it takes about 1 day, not 2 to 3 hours. With part 2, it adds about 2 hours. |

The order of the work after these answers: part 2 with the saturation in it, then the night study.

## 6. Other options

- **A grade for each course by the builder.** The builder writes a sky palette for each course and each time, as the rain writes its grey. This gives the most control for each course. It needs new game code, bank room for each time (up to 1 KB for each course and each time), new pack versions and a unified build of 55 minutes. Estimate: 1 to 2 weeks. Not recommended before the program-only grade shows its limits.
- **New sky pictures for each time.** Painted or made skies for 15 courses and 4 times: 60 pictures. The art cost is high, and the art must match each course. Not recommended.
- **A moved sun.** See section 4.4.

## 7. The first version of part 2 (2026-12-11)

His word: "start the time of day". The work is on the branch `vr-time-of-day`.

### 7.1 What the program does

| Item | Where | What it does |
| --- | --- | --- |
| The grade | `model1::set_colour_grade`, `model1::set_saturation` (`src/machine/model1.h`), `rebuild_grade` (`model1_sky.cpp`) | One 3 by 3 matrix on the 8-bit channels, with no offset: the saturation matrix (Rec. 709 luma) times the grade of the time. The program keeps it as 9 tables of 256 values. With no grade and 100 % saturation, nothing is graded. |
| The backdrop pens | `palette_t::set_pen_color` (`model1.h`), `game_spec::grade_pen_first` and `grade_pen_count` (`src/games/game.h`) | The pens of the VR backdrop block (0x600 to 0x7FF, palette RAM 0x900C00) and the palette block of each pack backdrop (`add_sky`) get the grade. Palette RAM keeps the game's values. A new grade writes the marked pens again from palette RAM (`regrade_pens`), and so does a load of a saved state. |
| The 3D | `push_object` (`model1_video.cpp`) | Each colour of a world object gets the grade after the colour table. The objects of the 3D HUD (the position gauge, the course map) and the foreground objects keep their colours. |
| The hi-res sky | `tint_sky`, `prepare_sky`, `grade_sky_rows` (`model1_sky.cpp`) | `tint_sky` fits the picture to the graded pens, so the picture takes the flat grade. Then each row gets a tint that grows from none at the top row to `horizon` at the bottom row. A new grade makes a new fit (the grade count is a part of the palette key). |
| The times | `src/games/vr/time_of_day.h` | Day, Dawn, Morning, Afternoon and Twilight, with the matrix and the horizon tint of each. |
| The menu | `src/games/vr/host.cpp`, `src/host/main.cpp` | **Game > Time of day** (settings key `time_of_day`). The cup page row **Time of day**: Random or Day (key `cup_time_of_day = random`). **Display > Screen filter and colours > Saturation**, 0 to 200 % in steps of 5 (key `saturation`). Linked cabinets copy the saturation. |
| The cup | `src/games/vr/championship.cpp` | A cup with Random keeps a seed (the 7th part of its save line). Each race gets its time from the seed and the race number. A cup without the seed races at Day. |

### 7.2 His choice

The sheet of 2026-12-11 (`/home/pc/MEGA/code/vr/tod-sheets/time-of-day-sheet1.png`, made with `/home/pc/vr-sets/tools/tod-sheet.sh`) showed Bay Bridge, Surfers Road and Beltway at Day and at the 4 times, at strength 0.6 and 1.0. His answer: "Use 1.0 for all". The values of `time_of_day.h` are thus the values at strength 1.0. `VR_TIME_STRENGTH` stays for the picture tests only.

### 7.3 Tests

- `vr_championship_test`: a cup with no seed races at Day, a cup with a seed gives each of the 5 times more than 15 times in 200 races, and the save line keeps the seed with and without weather.
- Strict lockstep with the time of day and the saturation: Beltway with Twilight at 60 %, Bay Bridge with Dawn at 140 %, Surfers Road with Afternoon. The race is the same as the interpreter, with 0 interpreter calls.
- The car hashes of all the races of the unified pack, with the drawing on: Day against Twilight at 60 %. Script: `/home/pc/vr-sets/tools/tod-tests.sh`.

### 7.4 Limits

- At 1x in the 4:3 shape the sky shows the tiles of the game. They take the flat grade, with no horizon tint.
- A strong blue sky, as on Bay Bridge, changes less than a pale sky.
- The direct polygon path of `model1_video.cpp` gets no grade.
- One light for each race. A light that changes in the race is a stretch goal (section 5.1).
- Night is not in this version. It gets its own study.
