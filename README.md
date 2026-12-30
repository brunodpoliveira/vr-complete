# vr-complete

**Virtua Racing: all the courses and all the cars in one program.**

<p align="center">
  <img src="docs/media/clip-sand-park-gtp.webp" alt="The GTP car passes two cars on Sand Park, a course of the 32X version" width="640">
</p>

vr-complete runs the 1992 arcade game Virtua Racing on your computer.
It joins two projects: a runtime that runs the arcade game, and a builder that converts the courses of the home versions.
You give it your game files one time, and it then builds 15 courses and 10 new cars for one menu.

> [!IMPORTANT]
> You need your own game files. This repository has no game data: no ROM, no disc, and no file made from them.
> This is an unofficial fan project. It is not affiliated with SEGA.

## What you can do today

The state of each item comes from [docs/ROADMAP.md](docs/ROADMAP.md).
"First version" means: the tests pass, and the project owner did not accept it in a drive yet.

| What | State | Notes |
| --- | --- | --- |
| 15 courses in one list: 3 arcade, 7 Saturn, 3 PS2, Highland and Sand Park of the 32X version | Works | Each course races in the normal direction and in reverse, on a dry road and in rain. |
| The program builds the courses from your files | Works | The game runs while the build runs. A bar at the bottom of the window shows the build, and a notice tells you when the courses are ready. The program asks for the discs and the 32X ROM at the first start, and **Menu > Courses** shows what it found. |
| Course, direction, weather and transmission in the menu | Works | **Menu > Game**. The wheel screens of the game stay as a choice. |
| Time of day and saturation | First version | **Menu > Game > Time of day**: Day (the game's own colours), Dawn, Morning, Afternoon, Twilight or Night. The sky and the 3D change colour, the HUD and the menu screens do not, and the race stays the same. At Night the sky shows stars and a large full moon, the lamps of the courses keep their light, and the street lamps shine yellow. Floodlights along the road light the track. Each car has a red tail light, and a closed car has a headlight. With the ray tracer, the shadows at Night come from the moon. The lamps, the floodlights and the car lights light the road only with **Display > Quality > Ray tracing** at Half or Full. A cup can have a random time of day for each race (cup page, **Time of day: Random**). **Menu > Display > Screen filter and colours > Saturation**: 0 to 200 %, also with no change to the HUD. Each time keeps one light for the full race. |
| 10 new cars beside the arcade F-1 | Works, with estimates | 4 from the PS2 disc, 4 from the Saturn disc, 2 from the 32X ROM. Each handling value is an estimate. In the cockpit view each new car shows its own cockpit from the disc or the ROM, with the steering wheel and the hands of the arcade F-1. **Menu > Game > Other cars: Your car** gives each other driver your car, at the top speed of your car. |
| Standings in the race | Works | Five lines in the lettering of the game: the leader with the race time, the car in front, you, the car behind and the last car, each with a name of three letters and the gap to the leader. A "BATTLE FOR 7TH" line shows the gap to a near car in thousandths. |
| Championship: cups with points | Works | After each race the RESULT screen shows the cup table until you press Start. A cup in the top three ends on the podium scene of the game. The next race starts by itself, a cup can have random weather, and a race that you do not finish gives no points. |
| RELODY: the other drivers like or dislike you | Works (level 2) | Their pace and their line change. A note in the lettering of the game shows each change, and a mark after each name in the standings shows the opinion. Level 2, the default: a cold or hostile driver brakes late, goes wide, defends and attacks, and a friendly driver gives you room. Menu > Game > RELODY has a row for each change, and a Level row (1 is the first version). |
| Pit stops | Works | Big Forest and Acropolis, as in the arcade game, and Bay Bridge with a sign, a line on the road and brackets at the stop place. The pit lanes of the ten real circuits are a first version. |
| The backgrounds of the Saturn and PS2 courses | First version | Each background is one smooth picture, made from the disc. Before, it had blotches and steps (report 20). Highland and Sand Park show the sky of the 32X ROM. The picture shows at a scale above 1x and in widescreen. At 1x in the 4:3 shape, the tiles of the game stay. |
| Roadside objects that move | Works | The birds of Pacific Coast beat their wings, and the waterfalls of Amazon Falls and the two Surfers courses flow. The winged horse of Highland turns. The START and checkpoint banners and the start flags wave on all the courses that have them. The course set from the PS2 disc alone keeps its banners and flags still. |
| A start grid in two rows | First version | On each course. |
| Linked play on the new courses | Works | The tests pass with two cabinets on one computer. The project owner raced a linked race and accepted it. Play on a LAN is not tested there. |
| Custom tracks from an OBJ model | First version, low priority | The tests pass with two sample tracks. A track can have a fork and a pit lane. With the two discs, the custom pack also has the cars, a Custom Cup and RELODY. See [docs/CUSTOM-TRACKS.md](docs/CUSTOM-TRACKS.md). |
| Ten real circuits | First version | Interlagos, Monaco, Suzuka, Spa, Monza, Le Mans, COTA, Laguna Seca, Fuji Speedway and Autopolis, with grandstands, trees, boards and pit lanes. They are a course set of their own, and they need no disc. **Menu > Courses > Real circuits** builds the set. See [Real circuits](#real-circuits). |
| Time trial with a ghost car | First version | **Menu > Game > Time trial: On**. You race alone with no time limit. A ghost car drives your best flying lap (lap 2 or a later lap) on this course, direction, weather and car. It has your car and your paint, and it never touches your car. **Menu > Game > Ghost car** turns it on or off (on by default). **Menu > Game > Best times** lists your best laps and races of the course set. |
| Rankings of Normal and Grand Prix races | Works | The arcade courses have one ranking table for Normal races and one for Grand Prix races. Your old rankings become the Normal rankings. A course set keeps one table for each course, for both race types. |
| The font of the arcade game in the menus | Works | The program reads the font from your ROM set. The option `--ui-font ttf` gives the old font. |
| Race clock and race length in the menu | Works | The clock can follow your car or stand still. A race has 3 to 20 laps. |
| Packages for Windows and Linux | Works | In the [releases](https://github.com/brunodpoliveira/vr-complete/releases), with a START HERE guide. The Windows package is tested under Wine only. |
| Package for Android | Not tested on a phone | An APK in the [releases](https://github.com/brunodpoliveira/vr-complete/releases) from 0.11.0, for phones with a 64-bit ARM processor. No phone ran it yet. It cannot build the course sets: you build a set on a computer, make a zip file of its folder, and select **Import course set** in the app. To update the app, uninstall the old one first: this removes the imported files. |
| Package for the Mac (Apple silicon) | Works on the Mac of one player | In the [releases](https://github.com/brunodpoliveira/vr-complete/releases) from 0.11.0, with the course builder. A computer of GitHub builds it. One player tested it on 2026-12-29: the game, all courses, all cars and the weather (issue 13). |

The championship and RELODY work in each course set, also with the arcade courses only. The cars of the Saturn and PS2 versions come from the discs, so they need the Saturn disc and the PS2 disc. With the 32X ROM and no disc, the set **Arcade and 32X** has 5 courses (the arcade courses, Highland and Sand Park) and the two 32X cars.

Known faults: the car shows below the road in some parts of Beltway. At a scale of 1x in the 4:3 shape, the backgrounds of the Saturn and PS2 courses still have blotches. [docs/ROADMAP.md](docs/ROADMAP.md) has the full list.

The features of the runtime stay: widescreen, up to 120 frames a second, split screen, LAN rooms, a free camera and race replays (the pause menu, **Replay**; the keys are in the [runtime's README](https://github.com/svera/model1-recomps#replays)). The pause menu of a solo race also has **Restart race** and **Quit race**.
The [README of model1-recomps](https://github.com/svera/model1-recomps#readme) describes them.

### Pictures

Each picture comes from the program. A test driver of the project drives the car.

<table>
  <tr>
    <td width="50%"><img src="docs/media/clip-highland-start.webp" alt="The Stock car starts a race on Highland"><br>Highland, a course of the 32X version: a race start with the Stock car.</td>
    <td width="50%"><img src="docs/media/clip-metropolis-rain.webp" alt="The Saturn Coupe in rain on Metropolis"><br>Metropolis, a Saturn course, in rain. The car is the Saturn Coupe.</td>
  </tr>
  <tr>
    <td><img src="docs/media/clip-amazon-falls-go-kart.webp" alt="The Go Kart on Amazon Falls"><br>Amazon Falls, a Saturn course, with the Go Kart of the Saturn disc.</td>
    <td><img src="docs/media/island-rain.png" alt="The Prototype in rain on Island"><br>Island, a PS2 course, in rain. The car is the Prototype of the PS2 disc.</td>
  </tr>
  <tr>
    <td><img src="docs/media/mountain-classic.png" alt="The Classic car on Mountain"><br>Mountain, a PS2 course, with the Classic car of the PS2 disc.</td>
    <td><img src="docs/media/diablo-canyon-f160.png" alt="The F-160 on Diablo Canyon"><br>Diablo Canyon, a Saturn course, with the F-160 of the Saturn disc.</td>
  </tr>
  <tr>
    <td><img src="docs/media/acropolis-reverse.png" alt="The arcade F-1 on Acropolis in reverse"><br>Acropolis, an arcade course, in the reverse direction.</td>
    <td><img src="docs/media/custom-track.png" alt="A race on the sample custom track LONG RING 2"><br>A sample custom track. The program built it from an OBJ model.</td>
  </tr>
  <tr>
    <td colspan="2" align="center"><img src="docs/media/clip-bay-bridge-night.webp" alt="Bay Bridge at night, with the full moon, the street lamps and the red tail light of the car" width="640"><br>Bay Bridge at Night with the ray tracer: the full moon, the street lamps and the tail light of the car.</td>
  </tr>
  <tr>
    <td><img src="docs/media/course-wheel.png" alt="The course wheel with Beltway, Highland and Sand Park"><br>The course wheel of the game with three of the new courses.</td>
    <td><img src="docs/media/menu-game.png" alt="The Game page of the menu"><br><b>Menu &gt; Game</b>: the car, the weather, the championship and RELODY.</td>
  </tr>
  <tr>
    <td><img src="docs/media/clip-bay-bridge-pit.webp" alt="The car goes into the pit of Bay Bridge past the PIT sign, and the crew works"><br>The pit of Bay Bridge: the sign, the line on the road, the brackets at the stop place, and the crew.</td>
    <td><img src="docs/media/relody-notes.png" alt="A race with the standings, the battle line and a RELODY note"><br>The standings in the race, with a RELODY mark after each name ("!" Cold, "+" Friendly) and a RELODY note at the bottom.</td>
  </tr>
  <tr>
    <td><img src="docs/media/cup-table.png" alt="The cup table on the RESULT screen"><br>The cup table on the RESULT screen after a race of a cup (a test cup).</td>
    <td><img src="docs/media/podium.png" alt="The podium scene with the cup result at the top"><br>The end of a cup in the top three: the podium scene of the game, with the cup result at the top (a test cup).</td>
  </tr>
  <tr>
    <td><img src="docs/media/courses-32x-rom.png" alt="Menu Courses with the 32X ROM row"><br><b>Menu &gt; Courses</b>: each build, and the row of the 32X ROM.</td>
    <td><img src="docs/media/surfers-road.png" alt="The Coupe on Surfers Road, with the sky and the sea behind the beach"><br>Surfers Road, a Saturn course, with the Coupe of the PS2 disc. The background is one smooth picture.</td>
  </tr>
</table>

The clip at the top of this page shows the GTP of the Saturn disc on Sand Park, a course of the 32X version.

### Ten real circuits

The program comes with ten real circuits as a course set of their own, with the three arcade courses.
Each circuit has grandstands, trees, boards, buildings and a pit lane beside the road.
The line of each circuit comes from OpenStreetMap, and the heights come from the SRTM elevation model.
No game data is in them.

<p align="center">
  <img src="docs/media/real-maps.png" alt="The ten circuits from above: Interlagos, Monaco, Suzuka, Spa-Francorchamps, Monza, Le Mans, COTA, Laguna Seca, Fuji Speedway and Autopolis" width="900">
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/media/clip-real-interlagos.webp" alt="The car on Interlagos between green hills"><br>Interlagos, with its hills.</td>
    <td width="50%"><img src="docs/media/clip-real-monaco.webp" alt="The car leaves the tunnel of Monaco"><br>Monaco: the tunnel, the harbour and the houses.</td>
  </tr>
  <tr>
    <td><img src="docs/media/clip-real-suzuka.webp" alt="The car passes the grandstands of Suzuka"><br>Suzuka, with its grandstands.</td>
    <td><img src="docs/media/clip-real-spa.webp" alt="The car between the forests of Spa"><br>Spa-Francorchamps, between the forests.</td>
  </tr>
  <tr>
    <td><img src="docs/media/clip-real-lemans.webp" alt="The car drives to the bridge of Le Mans after the start"><br>Le Mans: the start and the bridge.</td>
    <td><img src="docs/media/clip-real-fuji.webp" alt="The car on Fuji Speedway with Mount Fuji behind the trees"><br>Fuji Speedway, with Mount Fuji.</td>
  </tr>
  <tr>
    <td><img src="docs/media/real-monza.png" alt="The START gate and the grandstands of Monza"><br>Monza, on the start straight.</td>
    <td><img src="docs/media/real-cota.png" alt="COTA, with its tower"><br>COTA, with its tower.</td>
  </tr>
  <tr>
    <td><img src="docs/media/real-laguna-seca.png" alt="Laguna Seca between dry hills"><br>Laguna Seca, between dry hills.</td>
    <td><img src="docs/media/real-autopolis.png" alt="Autopolis on its green hills"><br>Autopolis, on its green hills.</td>
  </tr>
</table>

To play them:

1. Open **Menu > Courses** and press Enter on the row **Real circuits**. The program builds the set while you play.
2. On the row **Course set**, choose **Arcade and real circuits** and press Enter.
3. On **Menu > Game > Race clock**, choose **No time limit**. The laps are long, and the arcade clock ends the race in the first or second lap.

> **This is a first version.**
>
> - In test races of 100 seconds, the other drivers stopped only on Monaco, for 2 seconds in total. In longer races they also stop on Suzuka.
> - The circuits have many tight corners, so they are harder to drive than the arcade courses.
> - The size of some circuits is not the real one. A lap of Le Mans is one third of the real lap. Monaco is 1.6 times its real size, because the other drivers stopped in its real hairpins.
> - No person drove this version of the ten tracks yet.

Suzuka crosses itself on a bridge, as the real circuit does.
You can also make your own track: [docs/CUSTOM-TRACKS.md](docs/CUSTOM-TRACKS.md) has the steps, the details and the known limits.
The map data is © OpenStreetMap contributors, under the [Open Database License](https://www.openstreetmap.org/copyright).

## What you need

| Your file | Necessary | What it gives |
| --- | --- | --- |
| `vr.zip` and `model1io.zip`, the arcade set of MAME 0.289, in one folder | Yes | The game and its 3 courses |
| The Saturn disc *Virtua Racing* (Europe), as a `.cue` file | No | 7 courses and 4 cars |
| The PS2 disc *Sega Ages 2500 Vol. 8: Virtua Racing FlatOut* (Japan, SLPM-62443) | No | 3 courses and 4 cars |
| The 32X ROM *Virtua Racing Deluxe* (Japan or USA), a `.32x` file in your ROM folder. The two versions have small differences on the courses. With the two ROMs in the folder, the program uses the Japan ROM. | No | 2 courses and 2 cars, also with no disc (the set Arcade and 32X) |

Leave the two arcade archives zipped.

### The course sets are for this program, not for MAME

The program builds each course set to play in this program. These sets use ROM room past the sizes of the arcade board, so MAME cannot run them:

- the Saturn courses
- the Arcade, Saturn, PS2 and 32X courses
- the Arcade and 32X courses
- the custom tracks

The extra room gives these sets 40 cars, the time trial, the course vote of a linked race, and the cars of the discs and the 32X ROM.
The Saturn set was full at the board's sizes, with no room for these features.

Only the PS2 set stays at the board's sizes.
For a Saturn set that MAME can run, use the builder on the command line: `vrtools/vrtools-builder build --saturn DISC.cue --roms ROMS --out OUT`.
That set has the Saturn courses only, with none of the features above.

## How to start

The easy way: download the package for your system from the [releases](https://github.com/brunodpoliveira/vr-complete/releases), extract it, and start `VirtuaRacing.exe` (Windows) or `VirtuaRacing.sh` (Linux). Then do the steps 5 to 8 below.

The other way: build the program from this repository.

1. Install a C++20 compiler, zlib, SDL 3 and FreeType. On macOS: `brew install sdl3 freetype`.
2. Install Python 3.12 or later with numpy. The builder needs them in a development build.
3. Build the program. Give `-j` a number, because `make -j` with no number can use all the memory.

   ```sh
   make -j4 build/bin/vr-native
   ```

   The default compiler is `clang++`. For GCC, add `CXX=g++ CC=gcc`.
4. Start the program.

   ```sh
   build/bin/vr-native
   ```

5. Select `vr.zip` when the program asks for it.
6. Select the Saturn disc, the PS2 disc and the 32X ROM when the program asks. "Not now" is also an answer.
7. Race on the arcade courses at once. The builds run in the background, and a bar at the bottom of the window shows them.
8. Open the menu with **Esc**. **Courses** shows each build and the 32X ROM, and **Game** has the course and the car.

A pack build takes 10 to 30 minutes on a slow computer. The pack with all courses comes after the two disc packs, with no question. The Arcade and 32X pack comes when the program finds the 32X ROM, with no question.

The same builds are available on the command line:

```sh
build/bin/vr-native --build-pack saturn "Virtua Racing (Europe).cue"
build/bin/vr-native --build-pack ps2 "Virtua Racing FlatOut (Japan).cue"
build/bin/vr-native --build-pack arcade32x "Virtua Racing Deluxe (Japan).32x"
build/bin/vr-native --pack arcade     # the original set only
```

### Controls

| Action | Keyboard | Gamepad |
| --- | --- | --- |
| Steer | Left / Right | Left stick |
| Accelerate | Up | Right trigger |
| Brake | Down | Left trigger |
| Shift up / down | X / Z | A / B |
| Change the camera | C | Y |
| Start | 1 | Start |
| Open the menu | Esc | View / Select |

On the course screen, Left and Right choose the level: beginner, medium or expert. Shift up and Shift down choose the course
of that level.

Change the bindings in **Esc > Controls**.

### Tests and packages

These tests need no game files:

```sh
make test-vr-profile test-vr-gameplay test-vr-championship
```

The pack tests need a built pack:

```sh
make test-vr-course-choice VR_PACK_DIR=<pack folder>
make test-vr-pack-native VR_PACK_DIR=<pack folder>
```

`tools/vr/builder/package.sh` packs the builder into one file with its own Python. Pack it again after each builder change, because the program uses the packed builder first.

The full build instructions of the runtime are in the [README of model1-recomps](https://github.com/svera/model1-recomps#build-and-test). They include the package script of each platform (`tools/mac`, `tools/win`, `tools/linux`). The instructions for the builder alone are in [extended/README.md](extended/README.md).

## Where things are

| Path | Contents |
| --- | --- |
| [docs/ROADMAP.md](docs/ROADMAP.md) | The plan, the state of each milestone, and the reports of the project owner |
| [docs/CUSTOM-TRACKS.md](docs/CUSTOM-TRACKS.md) | The guide for a custom track |
| [docs/OPTION-B.md](docs/OPTION-B.md) | The fallback plan, and notes on the routines of the arcade program |
| [docs/PULL-REQUESTS.md](docs/PULL-REQUESTS.md) | The changes that can go to the upstream projects |
| [docs/HOW-IT-WAS-MADE.md](docs/HOW-IT-WAS-MADE.md) | The notes of the runtime project: how it was made and checked |
| `docs/research/` | The studies of the unified pack and of the cars |
| `extended/` | The builder (`vrtools`, Python), with its own README |
| `src/games/vr/` | The Virtua Racing part: menu, cars, championship, RELODY |
| `src/host/`, `src/machine/`, `src/rt/` | The SDL 3 host, the Model 1 machine and the recompiler |
| `tests/games/vr/` | The tests |
| `tools/vr/` | The builder package scripts, the sample track, the real circuits and the study tools |

## Credits and thanks

This project stands on the work of other people. Thank you.

- **[model1-recomps](https://github.com/svera/model1-recomps)** by svera (Sergio Vera in its commit log). It is the runtime, and this repository is its fork. It forks the [Virtua Fighter recomp](https://github.com/mr-finster/vf1-recomp) of Mr. Finster.
- **[virtua-racing-extended](https://github.com/ppeltriaux/virtua-racing-extended)** by Pascal Peltriaux. It is the builder in `extended/`. It gives the Saturn and PS2 courses, the reverse races and the rain.
- **[sega-vr-disasm](https://github.com/matiaszanolli/sega-vr-disasm)** by matiaszanolli. This disassembly of the 32X game showed where the road data are.
- **[VirtuaRacingDeluxeEnhanced](https://github.com/PokaMilkTea/VirtuaRacingDeluxeEnhanced)** by PokaMilkTea. This renderer for the 32X game was a second reference for the same study.
- The runtime includes work from MAME, Musashi, ymfm, SLJIT, the Z80 core, RmlUi, GLM, stb_image, SDL 3, FreeType and [arcade-lan](https://github.com/cheviman/arcade-lan).

No file of the two 32X projects is in this repository.

### Licenses

- [LICENSE](LICENSE) is the MIT license of the runtime. Its copyright line names mr-finster. It says that the code from MAME stays under the BSD-3-Clause license of MAME.
- [extended/LICENSE](extended/LICENSE) is the MIT license of the builder. Its copyright line names Pascal Peltriaux.
- Each component in `third_party/` keeps its own license. `tools/release/licenses.sh` collects these notices for a package.
- sega-vr-disasm states the MIT license. VirtuaRacingDeluxeEnhanced states its own terms: non-commercial use only, the same terms as PicoDrive.
- [NOTICE.md](NOTICE.md) states the license of the changes and the new files of this project: MIT, as the two parts above. It also lists each part of the tree with its license and its copyright line.
- A package has `LICENSES.txt` with all these notices, and `vrtools-builder-LICENSES.txt` with the notices of Python and numpy in the packed builder.
- This repository has no code of sega-vr-disasm and no code of VirtuaRacingDeluxeEnhanced. This project read them to find where the data is in the 32X ROM, and its reader is new code.

## State of the project

vr-complete is a work in progress. Its releases are test releases.
Most features are first versions that wait for a drive of the project owner.
[docs/ROADMAP.md](docs/ROADMAP.md) has the plan, the state of each milestone and the open faults.

### Known faults

- The car shows below the road in some parts of Beltway.
- At a scale of 1x in the 4:3 shape, the backgrounds of the Saturn and PS2 courses still have blotches.
- No person tested a pit stop in linked play.
- Long custom tracks need **Race clock: No time limit**.
- On Pacific Coast, the pit lane starts before the START line, behind a raised island with a post at its front end.
  To go into the pit lane, keep to the left of the road and pass to the left of the post.
  A car that hits the post at speed turns over.

Tell us about a new fault in the [issues](https://github.com/brunodpoliveira/vr-complete/issues) of the repository.
