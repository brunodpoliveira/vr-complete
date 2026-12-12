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
