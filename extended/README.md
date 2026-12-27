# Virtua Racing Extended v0.7.4

Virtua Racing Extended is the 1992 Sega Model 1 arcade Virtua Racing with more courses, in two separate sets that the same
tool builds. The first set has ten courses: the arcade's own three (Big Forest, Bay Bridge, Acropolis) and the seven the 1995
Saturn port added (Alpine, Amazon Falls, Diablo Canyon, Metropolis, Pacific Coast, Surfers Oval, Surfers Road). The seven are
converted from the Saturn disc into the arcade game's own data formats and race on the arcade's engine in MAME: its
fifteen opponents, its time limits and checkpoints, its render rate. The three original courses keep
their own course data byte for byte; since v0.3 they can also be raced in reverse. Since v0.4 every
course can be raced in the rain (see "What's new in v0.4").

New in v0.5, the second set, **Virtua Racing Extended: PS2 Tracks**, has six courses: the arcade's three and the three the
PS2 release added (Island, Mountain, Beltway), converted from the PS2 disc, in both directions and in the rain too (see "The
second set: Virtua Racing Extended: PS2 Tracks"). The first set is unchanged by it.

New in v0.6, the second set also has **the PS2 release's four other cars**: after COURSE WEATHER a CAR SELECT screen offers
the F-1, the F-1 70'S, the PROTOTYPE, the COUPE and the CLASSIC, converted from the PS2 disc. The car you choose is yours in
every view and your fifteen opponents' too, and each drives in its own way (see "The cars" in the second set's section).
With the F-1 a race is v0.5's (the ranking pages gain each entry's car). The first set has no new cars.
v0.6.1 corrects how the four new cars look from behind (see "What's new in v0.6.1").

New in v0.7, the second set can be **played linked: two to four players, each on their own computer** running
MAME, race each other on any of its courses, in either direction, DRY or RAIN, in any of the five cars, each choice voted (see
"Linked play: two to four cabinets"). It has not been run by us on Windows, on Linux or over a real network yet. The first
set has no linked additions yet. v0.7.1 draws each player's car in its own cabinet's colour, and corrects how the other
cabinets' cars looked with the four new cars (see "What's new in v0.7.1").

v0.7.2 corrects the first set: **Alpine and Pacific Coast now run the way of their own road arrows**, the road's edges and holes are
better on the Saturn courses, and the set comes out the same on the three kinds of machine we built it on (see "What's new in
v0.7.2").

v0.7.3 corrects the first set again: **on Pacific Coast the race no longer runs through the pit lane** at the end of the lap, and the
patches that close small holes in the Saturn courses' roads now work (see "What's new in v0.7.3").

v0.7.4 corrects the first set's starting grids: **no opponent stands turned on a Saturn course's reverse starting grid any more**, and an old
hole beside the road on Diablo Canyon is filled (see "What's new in v0.7.4"). The second set is still v0.7.1's,
byte for byte.

The project page, with videos and screenshots: https://continuearcade.com/virtua-racing-extended/

This repository is a patch: one command builds the game on your machine from your own copies of the
arcade game and of the Saturn port (and, for the second set, of the PS2 release). It holds none of them (see "What is in
the patch").

> **v0.7.4 is an early release, not a finished one.** In both sets every course loads and races, with opponents,
> walls, checkpoints, the in-race map and a best-time table per course (and a pit lane wherever the course has one: all of the first set's but Bay Bridge; Big Forest, Acropolis and Island in the second), and every course can be raced in reverse and in the rain, but the tuning and the finish
> are still being worked on (the PS2 courses' pace, time limits and race lengths are not tuned yet; **the four new cars were
> measured with the test autopilot and driven by the project's owner for a few minutes only, and their driving, their
> opponents' pace and their clock are early values**). **A second set (PS2 Tracks) built on another kind of machine than ours (an
> Apple silicon Mac) differs in some files from the one we tested.** **Linked play (new in v0.7) was tested only in MAME on one
> Mac, two to four instances on that computer with the test autopilot: not on Windows or Linux, not over a real network
> and not by a person.** See "Known issues in v0.7.4" and "Planned".

## What you need

- **Your own copy of the arcade game:** MAME 0.289's `vr` ROM set, `vr.zip` with all 38 files (the
  28 the build reads are checked by size and CRC against MAME 0.289's list; the other 10 must be
  present), with `model1io.zip` and `m1comm.zip` beside it. MAME has one Virtua Racing arcade set for
  every region: the region is an operator setting in the game's test menu (COUNTRY), so there is no
  regional arcade version to choose.
- **Your own copy of the Saturn port:** *Virtua Racing* for the Saturn, **the European release**, as
  a `.cue` with its `.bin` beside it. The US and Japanese discs are not supported yet (see "Planned");
  the build refuses them and names the file it could not find.
- **For the second set, your own copy of the PS2 release** in place of the Saturn port: see "The second set: Virtua Racing
  Extended: PS2 Tracks".
- **Python 3.12 or later.**
- **MAME 0.289** to play (and, optionally, to run the build's smoke test).
- **Systems:** built and played on macOS (Apple silicon) with Homebrew's MAME 0.289. On **Windows** and Linux the
  tool installs and passes its tests that need no game data (run by GitHub Actions on Windows, macOS and Ubuntu up to v0.7.2; since
  then by us, on macOS and Linux only); a full build has not been run by us on Windows or Linux yet, and a build on another kind of machine gives
  files that differ from the tested ones (see "Known issues in v0.7.4"). If you build there, an issue saying how it went is
  welcome.

None of the game is included here, linked to, or sent on request.

## How to use it

These steps build the first set (the Saturn courses); the second set's are in its own section below.

```sh
git clone https://github.com/ppeltriaux/virtua-racing-extended.git
cd virtua-racing-extended
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/vrtools check --roms ~/roms/vr --saturn ~/saturn/"Virtua Racing (Europe).cue" --out ~/vr-extended
.venv/bin/vrtools build --roms ~/roms/vr --saturn ~/saturn/"Virtua Racing (Europe).cue" --out ~/vr-extended --smoke
mame vr -rompath ~/vr-extended
```

On **Windows** (PowerShell; Python 3.12 or later from python.org or the Microsoft Store, `mame.exe` 0.289 from
mamedev.org):

```powershell
git clone https://github.com/ppeltriaux/virtua-racing-extended.git
cd virtua-racing-extended
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\vrtools check --roms C:\roms\vr --saturn "C:\saturn\Virtua Racing (Europe).cue" --out C:\vr-extended
.venv\Scripts\vrtools build --roms C:\roms\vr --saturn "C:\saturn\Virtua Racing (Europe).cue" --out C:\vr-extended
C:\mame\mame.exe vr -rompath C:\vr-extended
```

`--smoke` needs `mame.exe` on your `PATH` (or run the game yourself as in the last line). Not yet run by us on
Windows: see "What you need".

- `--roms` is the folder holding `vr.zip`, `model1io.zip` and `m1comm.zip`; `--saturn` the disc's
  `.cue`; `--out` a new folder (it must not be the ROM folder: your files are only read, never
  overwritten). The three default to `$VR_ROMDIR`, `$VR_SATURN_CUE` and `$VR_OUT`.
- `check` names anything wrong with the inputs (a missing file, a file with another CRC than MAME
  0.289's, a disc of another region) and `build` will not start until it passes.
- `build` converts the Saturn courses side by side, in as many processes as the machine has processors (at most eight, about
  300 MB of memory each); `VR_BUILD_JOBS` sets another number. `VR_BUILD_CACHE`, a folder of your choice, keeps the converted
  courses, so that a second build does not convert them again. It writes `vr.zip` (the patched set), copies `model1io.zip` and `m1comm.zip` beside it, and
  writes `build-report.txt` (one line per course). `--smoke` then runs MAME headless for 60 emulated
  seconds on a converted course and checks that it loads and renders at the arcade's rate; without
  `mame` on your `PATH` it says so and the build still succeeds.
- MAME warns that some ROMs have the wrong checksums: they are the patched ones, that is expected.
- Exit codes: 0 done, 1 an input is wrong, 2 a patch site did not match, 3 the smoke test failed.

**In the game (the first set):** choose Practice; the course row scrolls through ten entries as you turn the wheel
(steering left/right): BIG FOREST, BAY BRIDGE, ACROPOLIS, then ALPINE, AMAZON FALLS, DIABLO CANYON,
METROPOLIS, PACIFIC COAST, SURFERS OVAL, SURFERS ROAD. Grand Prix is untouched.

**Reverse (new in v0.2; on the three original courses since v0.3):** after you pick a course, a COURSE DIRECTION
screen shows the course twice, NORMAL on the left and REVERSE on the right. It starts on NORMAL; turn the wheel right for
REVERSE (bring it to the centre or left first if it is already to the right), and press the gas to start. Doing
nothing races the normal way. In v0.2 and v0.2.1 only the seven converted courses had it; the three original courses
went straight to the race. Each course keeps its four best reverse times, apart from its normal table; they are shown in
the attract mode after the course's own table (the converted courses since v0.2.1, the three original courses since
v0.3). In v0.2 a reverse race recorded no best time.

**Weather (new in v0.4):** after COURSE DIRECTION a COURSE WEATHER screen offers DRY on the left and RAIN on the right. It
starts on DRY; turn the wheel right for RAIN and press the gas to start. Doing nothing races DRY, which is the game as
before. A RAIN race saves no best time. Lightning flashes the picture: see the photosensitivity note in "What's new in v0.4".

**Best times:** each course keeps its own ranking table in the game's battery-backed RAM. On the first
boot of the patched set the game finds its RAM laid out for three tables and initialises it for ten,
so best times saved by the original set are reset once. Keep a copy of MAME's `nvram/vr` folder if
you want them. The second set keeps its best times in a battery-RAM folder of its own (see its section).

**Tuning (optional):** `--tune "AMAZON FALLS:pace=0.9,laps=4"` scales a course's opponents' pace
(`pace`), its checkpoint time extensions (`time_factor`) and sets its race length (`laps`, 1 to 7);
repeat `--tune` per course. The defaults are 5 laps and the values the build was tested with.

## The second set: Virtua Racing Extended: PS2 Tracks

The same tool builds a second, separate set: **Virtua Racing Extended: PS2 Tracks**. It holds six courses: the arcade's three
(Big Forest, Bay Bridge, Acropolis) and the three the PS2 release added (Island, Mountain, Beltway), converted from your own
PS2 disc. The seven Saturn courses stay in the first set, which is unchanged.

Why two sets: MAME fixes the size of every ROM in the set, and the first set is full. Its polygon ROM has about 18.5 KB free,
and a course needs 440 to 860 KB. In the second set, beside the three PS2 courses at their detail, no Saturn course fits, so it
has six courses, not ten.

**What you need:**

- **Your own copy of the arcade game,** as for the first set (see "What you need").
- **Your own copy of the PS2 release:** *Sega Ages 2500 Series Vol. 8: Virtua Racing FlatOut*, **the Japanese release**
  (SLPM-62443). Give the tool the disc's `.cue` with its `.bin` beside it, the `.bin` itself, or a plain `.iso` of 2048-byte
  sectors. The tool tells the forms apart by what is in the file, not by its name. `check` refuses any other release and names
  what the disc boots.
- **No Saturn disc.** This set reads nothing from it; `--saturn` is ignored here.

**How to build and run it:** the first three lines of "How to use it" (the clone, the move into its folder, the virtual environment with the install) come first; this set needs none of that section's `--saturn` commands.

```sh
.venv/bin/vrtools check --pack ps2 --roms ~/roms/vr --ps2 ~/ps2/"Virtua Racing FlatOut (Japan).cue" --out ~/vr-ps2-tracks
.venv/bin/vrtools build --pack ps2 --roms ~/roms/vr --ps2 ~/ps2/"Virtua Racing FlatOut (Japan).cue" --out ~/vr-ps2-tracks
mame vr -rompath ~/vr-ps2-tracks -nvram_directory ~/vr-ps2-tracks/nvram
```

On **Windows** (PowerShell, after the clone, the move into its folder and the two lines of the virtual environment and the install, as there):

```powershell
.venv\Scripts\vrtools check --pack ps2 --roms C:\roms\vr --ps2 "C:\ps2\Virtua Racing FlatOut (Japan).cue" --out C:\vr-ps2-tracks
.venv\Scripts\vrtools build --pack ps2 --roms C:\roms\vr --ps2 "C:\ps2\Virtua Racing FlatOut (Japan).cue" --out C:\vr-ps2-tracks
C:\mame\mame.exe vr -rompath C:\vr-ps2-tracks -nvram_directory C:\vr-ps2-tracks\nvram
```

- `--ps2` defaults to `$VR_PS2_DISC`; `--roms` and `--out` work as for the first set.
- **Give it a folder of its own.** Both sets are written as `vr.zip`, so building one into the other's folder replaces it.
  Always pass `--out` for this set: without it both sets build into the same default folder (`$VR_OUT`, else `./out`) and the
  later build replaces the earlier `vr.zip`.
- **Run it with its own battery-RAM folder:** use the `run:` line the build prints (also in `build-report.txt`), which adds
  `-nvram_directory <out>/nvram`. Each set marks the game's battery-backed RAM as its own, and at boot the game resets
  the best-time tables it finds written by the other set: that way a best time never shows under the wrong
  course. If both sets share MAME's default `nvram` folder, each one resets the other's best times. Measured in MAME, in
  both directions: beyond the best-time tables and the mark itself, a boot on the other set's memory changes nothing that an
  ordinary boot does not.
- `--smoke` is not available for this set. `--tune` works as for the first set, with ISLAND, MOUNTAIN or BELTWAY as the course
  name.
- `build-report.txt` starts with a line naming the set: a wheel of six entries and its battery RAM tag.
- **The cars (new in v0.6)** are converted from the same disc during the build: a few minutes more on an Apple silicon
  Mac. `--no-cars` builds the set without them and without CAR SELECT: that is v0.5's PS2 Tracks set, file for file. If the
  build refuses a car while converting or installing it, it says why and names `--no-cars`; if it stops on an unexpected
  Python error instead, build with `--no-cars`.

**In the game:** choose Practice; the course row scrolls through six entries as you turn the wheel: BIG FOREST, BAY BRIDGE,
ACROPOLIS, ISLAND, MOUNTAIN, BELTWAY. The COURSE DIRECTION and COURSE WEATHER screens work as in the first set. After COURSE
WEATHER comes CAR SELECT (new in v0.6, below).

**The cars (new in v0.6):** after COURSE WEATHER (after COURSE DIRECTION in a set built with `--no-weather`), a CAR SELECT
screen shows a turning car and five names: F-1, F-1 70'S, PROTOTYPE (the PS2 disc writes PLOT TYPE), COUPE, CLASSIC.

- **Choosing:** it starts on the F-1. A full push of the wheel to the right shows the next car, to the left the one before;
  bring the wheel back to the centre between two pushes (one push, one car; the row does not wrap). Press the gas to start, or
  let the countdown run out. Doing nothing races the F-1, and with the F-1 a race is v0.5's, frame for frame in our tests.
  The choice works with a control that only reads left, centre and right (a thumbstick mapped as the wheel).
- **What a car has:** its own body in the chase views and from the cockpit, its own wheels and shadow, the PS2's default
  colours, and the same car for all fifteen opponents. In the cockpit view the steering wheel, the
  hands and the dials are the arcade's own in every car, placed where that car's steering wheel is, on the centre line.
- **How a car drives:** the arcade F-1's driving with one set of factors a car (top speed, pull, drag, weight, braking,
  lift-off, grip, slide, steering), set from how the PS2 makes that car differ from its own F-1. Measured with the test
  autopilot (F-1 / F-1 70'S / PROTOTYPE / COUPE / CLASSIC): top speed 328 / 313 / 338 / 328 / 305 km/h; 0 to 200 km/h in 3.6 /
  1.8 / 4.9 / 3.5 / 3.5 seconds. In RAIN each car loses grip as the F-1 does.
- **The opponents and the clock follow the car:** the field runs at the car's own pace and the race clock (the start time and
  every checkpoint's extension) is scaled for it, one pair of factors a car. They are first values: see "Known issues in v0.7.4".
- **Best times:** the tables are v0.5's (one per course and direction; a RAIN race saves none). An entry now remembers its car,
  and the ranking pages show two letters between the time and the view's picture: F1, 70, PR, CP, CL. Every row has them, the
  F-1's too. A battery RAM written by v0.5's PS2 Tracks set keeps its best times (they show as F1), and the new one still loads
  in v0.5's set.
- **Tested:** with the test autopilot in MAME 0.289. Each of the four cars: start straights, and races on Island,
  Mountain and Beltway, DRY and RAIN, and on Island in reverse, in the default chase view and in the cockpit view, at the
  arcade's rate with no stale picture; a crash, a pit stop and the finish drawn with the chosen car; a race to the game's own
  finish on Big Forest, Island, Mountain and Beltway (the race clock held); the clock's grants against the F-1's; a COUPE's best
  time stored and shown with its mark. With the F-1 chosen, a recorded race is v0.5's frame for frame, DRY and RAIN. Built with
  `--no-cars`, every file of the set is v0.5's. **By a person:** the project's owner drove the cars in six short sessions
  (about twelve minutes in all), found the opponents' pace a tiny bit too fast, and found it good on a trial build with the
  field 3 % slower, which is v0.6's set; not every car has been driven through a whole race by a person. v0.6.1's set
  differs from it only in the four cars' models (see "What's new in v0.6.1"); it was checked on frames taken from the
  running game, not on a drive.

**What the cars are not:**

- **Not the PS2's cockpits or hands,** and not its seat: the eye stays on the centre line (on the PS2 the COUPE and the CLASSIC
  are driven from one side). The COUPE's cockpit has no pillars or roof drawn.
- **Not the PS2's whole models:** every part is rebuilt within what the arcade draws for its own F-1 in the same place, so
  detail is lost, most from behind on the CLASSIC (its headlamps on stalks and its side exhausts are missing, its spare wheel
  has lost its rim and hub), on the PROTOTYPE (the seams of its engine cover) and on the F-1 70'S (its rear wing's end plates are stubs).
- **No brake lights:** the PS2 draws a red glow at the back of a car while it brakes; a new car here shows none (the
  small lamps of its own body are drawn as they are).
- **No visible damage** on a new car after a crash (the F-1 keeps its own).
- **No new sounds:** every car sounds as the arcade's F-1.
- **Not in the first set,** not in the attract mode and not when the operator's settings fix the course: those stay on the
  F-1. In linked play the car is voted with the other choices (see "Linked play: two to four cabinets").

**What a PS2 course has:**

- the arcade's fifteen opponents, its checkpoints with their banners and time extensions, the in-race map, its own best-time
  table, and a select picture in the PS2 course's own colours;
- both directions, with Island's pit stop in both;
- DRY and RAIN, with the storm as in the first set: no rain under Island's tunnels and Beltway's overpasses, and the lightning
  never more than three full-screen flash onsets in any second (see the photosensitivity note in "What's new in v0.4").
- **Tested:** with the test autopilot in MAME 0.289, on Island, Mountain and Beltway in both directions: DRY and RAIN at the
  arcade's rate with no stale picture; races to their end with all fifteen opponents running and the checkpoints passed in
  order; Island's pit stop both ways; an Island race to the game's own finish (the race clock held); a best time on Beltway
  shown under BELTWAY after a restart; the flash rule in RAIN on each of the three courses (normal direction, on a build with the lightning's stress tune). The first set, built by the same tool, is checked byte
  for byte against its own pinned files. The project's owner drove earlier test builds of this set in MAME and, for v0.6, a build identical to
  v0.6's for a few minutes (with the new cars; v0.6.1 changes only how those cars look); v0.5's last changes (the select pictures in colour, Island's pit
  stop in reverse) are checked by the tests (Island's reverse pit stop in MAME; the pictures' colours on the built
  pictures), not judged by a person's drive.

**What it is not:**

- **Not the PS2's whole picture.** The detail is capped by what the arcade draws in a frame. Near the road a course has the
  PS2's own one-player detail wherever the frame allows it; farther out, and where the frame is full, it has the lighter
  detail the PS2 uses for split-screen play. On three stretches of Beltway a few far buildings are left out for the rain's sake.
- **No wider drawing distance:** on these courses it gives almost nothing, and it would change every course.
- **No animals, boats, palms or birds** from the PS2: where they stand is not in the course files.
- **Not the PS2's own race tables** (they are not in the course files either): the time limits and the opponents follow this
  project's own rule.
- **Beltway's split road:** just after the start a row of pylons divides the road. The opponents all pass it on one side, the
  side the PS2's racing line takes; you can take either side.
- **The select pictures:** their colours are the PS2's own, darker and less saturated than the Saturn courses' pictures; where
  the PS2 models no land, the fill is this project's choice.
- **Linked play** is in its own section below ("Linked play: two to four cabinets"). The first set has none yet.

## Linked play: two to four cabinets

New in v0.7, in the second set (PS2 Tracks) only. Two to four players race each other, each on their own computer
running MAME 0.289, joined by a local network. MAME emulates the arcade's link board; each computer is a cabinet.

**How a linked game goes:**

- Each player coins up and goes through COURSE SELECT, COURSE DIRECTION, COURSE WEATHER and CAR SELECT on their own cabinet, at
  their own pace, as in a one-cabinet game. Nobody sees the others' picks. Then WAITING FOR CHALLENGERS.
- **The vote:** each of the four choices is settled on its own. The pick most players made wins; when picks tie, one of them is
  drawn at random. With two players any disagreement is a draw. A player who lets the time run out votes for the cursor's place.
- **One result screen,** the same on every cabinet: COURSE IS SELECTED! READY TO GO!, the course highlighted, and one line naming
  the direction, the weather and the car. Then the race.
- **The race** is the one-cabinet race of that course, direction, weather and car on every cabinet: its laps, its clock, the
  storm, the car for every player and every opponent. The arcade's rule ends it: the first cabinet across the line ends the race
  for everyone. The winner's best time goes into the raced course's table for the raced direction, with the car's mark; a RAIN
  race saves none, as alone.
- **New in v0.7.1: each player's car is drawn in its cabinet's colour,** on every screen, with the car's full model (the same on
  the first cabinet and on the others), for the whole race. The colour is the cabinet's CAR COLOR (the game's test menu, GAME
  ASSIGNMENTS) and works with all five cars. `vrtools link` gives cabinets 1 to 4 red, blue, green and yellow, prints each
  cabinet's colour and warns when two share one (a colour already chosen in a cabinet's settings is kept, so a folder prepared by
  an earlier version stays red). One-player games ignore CAR COLOR, as the arcade does.
- Each cabinet runs its own computer-driven cars, as the arcade does: the traffic differs from screen to screen.

**What you need:**

- MAME 0.289 on every computer (Windows, macOS or Linux, in any mix). Each start file runs `mame` from that computer's `PATH`.
  If MAME is not on the `PATH` there (usual on Windows), edit one line of that cabinet's start file (see `--mame` below).
- **One built set, copied to every computer.** Build the second set once, on one machine. Do not build it again on the other
  computer: a set built on another kind of machine differs in some files (issue #5), and cabinets whose sets differ do not get
  linked play: they race the arcade's own linked game (one of its three original courses, NORMAL, DRY, the F-1, four laps).
- **A wired local network.** Each cabinet waits for the others every frame.
- This repository's tool on the machine that built the set (it prepares the folders). The other computers need no Python.

**Step by step** (macOS or Linux shown; on Windows use `.venv\Scripts\vrtools` as in "How to use it"):

1. Build the second set (see "How to build and run it" above). Say it is in `~/vr-ps2-tracks`.
2. Find each computer's address on your network (for example `192.168.1.10` and `192.168.1.11`). Run, on the machine that built
   the set, one `--cabinet` per computer, the first one the master:

   ```sh
   .venv/bin/vrtools link --set ~/vr-ps2-tracks --cabinet 192.168.1.10,macos --cabinet 192.168.1.11,windows
   ```

   It writes `~/vr-ps2-tracks-linked/cabinet1` and `cabinet2`: each a copy of the set with its link role written into its
   settings and a start file for its system. It prints the set's link signature and each cabinet's MAME command. If the set
   has never been run, the command runs it once in MAME, headless (MAME must be on that machine's `PATH`), to make its settings.
3. Copy each folder to its computer (any place: the start file finds its own folder).
4. Start each cabinet with its start file. Each shows NETWORK CHECKING until all the cabinets are up. We always started the
   cabinets within a few seconds of each other; one started long after the other was not run by us.
   - **Windows:** double-click `start-linked.bat`. If it says MAME is not recognized, edit its MAME line (see `--mame` below).
     Keep the folder on that computer's own disk: opened from a network share, the file cannot enter its folder (cmd does not
     take a share as its folder) and MAME does not find the set. MAME starts in the cabinet's
     folder, so on Windows it reads `mame.ini` and the controls (`cfg`) there, not from MAME's own folder: set the controls
     once in that cabinet, or copy your `mame.ini` into the folder (from MAME's source; not run by us).
   - **macOS:** double-click `start-linked.command`. If macOS refuses it, right-click it and choose Open, or run
     `chmod +x start-linked.command` in Terminal (the copy may have lost the file's execute bit).
   - **Linux:** run `sh start-linked.sh` in its folder (or `chmod +x start-linked.sh` once, then run it).
5. **Everyone coins together:** coin up on every cabinet within about 20 seconds of the first one's COURSE SELECT appearing
   (see "When a cabinet coins late"). Then each player chooses on their own cabinet.

**The command's options:**

- `--cabinet HOST[:PORT][,SYSTEM[,FOLDER]]`, two to four times. `PORT`: the port that cabinet's MAME listens on (default
  15112, MAME's own). `SYSTEM`: `windows`, `macos` or `linux` (default: the system the command runs on). `FOLDER`: that
  player's own set folder, used in place of a copy: its best times stay, only its link role is written, and its earlier
  settings file is kept beside the new one (`nvram/vr/ioboard_eeprom.before-link`). The folder must hold the same `vr.zip` as
  `--set`; the command refuses it otherwise.
- `--out DIR`: where the copies go (default: beside the set, `<set>-linked`).
- `--mame PATH`: the MAME the start files run, in place of `mame`. It is written into **every** cabinet's start file, so use it
  only when every computer has MAME at that same path, quoted so the shell keeps it whole: `--mame '/opt/mame/mame'`. For a
  group of different systems (a Mac and a Windows PC), leave `--mame` out and edit the start file of the computer where MAME
  is not on the `PATH`. On Windows, open `start-linked.bat` in Notepad and change the first word of line 4, the MAME line.
  Before:

  ```bat
  mame vr -rompath . -nvram_directory nvram -comm_localhost 192.168.1.11 -comm_localport 15112 -comm_remotehost 192.168.1.10 -comm_remoteport 15112 -comm_framesync
  ```

  After (MAME in `C:\mame`):

  ```bat
  "C:\mame\mame.exe" vr -rompath . -nvram_directory nvram -comm_localhost 192.168.1.11 -comm_localport 15112 -comm_remotehost 192.168.1.10 -comm_remoteport 15112 -comm_framesync
  ```

  On macOS or Linux, the same word after `exec` in the last line. A MAME path for Windows must be plain ASCII (cmd reads the
  file in the computer's own code page): the command refuses another.
- **Back to one cabinet:**
  - On the machine with this tool: `vrtools link --set ~/vr-ps2-tracks --off FOLDER ...` writes the link role "NO LINK" back
    into those folders (without `FOLDER`, into the set's own folder). Run it before you copy a folder to its computer, or
    copy the folder back first.
  - On a computer without the tool: in the cabinet's folder, copy `nvram/vr/ioboard_eeprom.before-link` over
    `nvram/vr/ioboard_eeprom`. That is the settings file as it was before the folder was first linked: LINK ID "NO LINK", and
    any setting changed since then goes back too. Your best times are in another file and stay.
  - Or in the game's own test mode (MAME's service mode key, F2 by default): set LINK ID to NO LINK on the page with CAR
    COLOR, COURSE SELECT and RACE MODE. Read from the game's code; not run by us.

  Then run the set as usual.

**The network and the firewall:** each cabinet listens on its port (TCP 15112 by default) and connects to the next cabinet's.
Allow MAME to accept incoming connections on that port on every computer. Windows asks the first time MAME listens: allow it on
private networks. macOS asks if its firewall is on.

**A slow link makes the game slower, never out of step.** Every cabinet waits for the others each frame. Measured on one
computer through a relay that delays the link: a round trip of 8 ms runs at full speed, 16 ms at 80 % speed, 32 ms at 48 %,
66 ms at 26 %. A wired local network is far under 8 ms. Not for play over the internet.

**When a cabinet quits** (what we measured, with two cabinets on one Mac):

- **One of two quits after the result screen, before the race loads:** the other loads the race and races on alone for the rest
  of our 150 s test run. Its MAME stays up. The link is not made again.
- **If that one was the master,** the other's race clock reads 0 and its race does not end by time. The arcade's own linked
  game does the same (measured on its unmodified set).
- **The connection lost during a race** (closed between two cabinets, neither MAME quitting; measured on the v0.6.1 set): both
  raced on alone.
- **Not tested:** a cabinet quitting during the select or during the race; any quit with three or four cabinets. With four, one
  cabinet is not next to the one that quit; each cabinet waits for the link every frame, with no time limit. What it does then
  has not been seen.
- **On macOS and Linux, start each cabinet with its start file.** It tells MAME to ignore the signal a broken connection sends,
  as in our tests. In an early test on macOS, a MAME that did not ignore it was closed by that signal when the connection it
  sent to closed.

Quit every cabinet and start again.

**When a cabinet coins late:** coin on every cabinet within about 20 seconds of the first cabinet's COURSE SELECT appearing.
That is COURSE SELECT's own countdown, fixed in the game's code, and it keeps running while the first player goes through the
other screens. A cabinet that coins later does not join, even while the others are still choosing: it waits until their
select is over, then plays its own game. A cabinet that coins during the others' race plays its own game too. To race together
again, let every game end and coin together.

**Every computer must run a copy of ONE built set.** To check: each set's `build-report.txt` has a line
`link signature: ps2 layer 1 checksum ...`, also printed by `vrtools link`. The lines must be equal on every computer. If they
differ, the group races the arcade's own linked game. A set built with `--no-link`, `--no-cars`, `--no-weather`, `--car` or
`--tune` has no link layer: it plays linked as v0.6.1 does (the arcade's own linked game).

**What stays the arcade's in a linked game:**

- The race clock's starting time follows the master's DIFFICULTY setting, as in the arcade's linked game. Alone, the game picks
  its level by itself, so the same race can start with a different time.
- On the three original courses the computer-driven cars use the arcade's table for linked races, not the one-cabinet table.
- With RACE MODE on GRANDPRIX a linked race has the arcade's twenty laps and saves no best time; the four choices still apply.
- With the operator's settings fixing the course, the group races the arcade's own linked game.

**Tested by us:** in MAME 0.289 on one Mac, two to four cabinets on that computer's own loopback network (no real network). The
vote, its draws and ties at two, three and four cabinets; every choice applied on every cabinet; a cabinet joining during the
select (coined within the window), one coining during the race, one of two cabinets quitting before the race, GRANDPRIX, a fixed
course, a group clock running out; mixed groups (another build, the arcade's own set); the frame rate at two and four cabinets
on the heaviest courses, DRY and RAIN, the F-1 and each new car, in the chase view and the cockpit; the one-cabinet game (LINK
ID "NO LINK") frame for frame as v0.6.1's; each human's car in its cabinet's colour on every cabinet (two to four cabinets, the
four new cars, through a car-to-car contact, a change of view and a linked GRANDPRIX pit stop); folders prepared by `vrtools link`
linking and racing. **Not run by us:** the link on
Windows, on Linux, or over a real network between two computers; cabinets started long apart. MAME's link emulation lets the
cabinets run a few frames apart (measured -4 to +4, once -14 on a heavily loaded test machine; the arcade's own set does the
same).

## Sharper 3D: a high-resolution patch for MAME (experimental)

Not part of the game patch, and optional. Stock MAME draws Virtua Racing at the arcade board's own resolution, 496x384,
and scales that picture to your screen. `tools/mame-hires/model1-hires-mame0289.patch` is a small change to MAME 0.289's
Model 1 driver (three files, about 130 lines) that draws the 3D at two, three or four times that resolution. It changes
the emulator only: the ROM sets this project builds are the same, and they play the same on stock MAME.

**What changes in the picture:**

- The polygons (road, kerbs, scenery, cars, the tachometer needle, the course map) have clean edges, and thin far-away
  lines hold together.
- The 2D layers (the text, the timer, the sky and sea backdrops) are the board's bitmaps: they are enlarged, not redrawn.
- The board's see-through effect, a checkerboard of pixels (shadows, puddles), keeps its original grain. Most of the
  rain's streaks, one pixel wide on the board, keep that width; some come out finer, so RAIN is a little lighter than on
  stock MAME (on Mountain, about nine tenths of stock's streaks by a rough count).
- At 1x, the default, the picture is the same as stock MAME 0.289's, pixel for pixel.
- The view is not wider: the game decides what is on screen, the patch only draws it finer.

**Build it** (macOS with Homebrew; it downloads MAME's source, about 1 GB, and compiles the Model 1 driver, which takes
a while):

```sh
brew install sdl3 pkgconf
tools/build-mame-hires.sh
```

The result is `build/mame-hires/model1`: a MAME that runs the Model 1 games only. On another system, or by hand: get
MAME's source at the tag `mame0289`, apply the patch, and build as MAME's own documentation says for your system
(https://docs.mamedev.org/initialsetup/compilingmame.html):

```sh
git clone --depth 1 --branch mame0289 https://github.com/mamedev/mame.git
cd mame
git apply /path/to/virtua-racing-extended/tools/mame-hires/model1-hires-mame0289.patch
make SUBTARGET=model1 SOURCES=src/mame/sega/model1.cpp TOOLS=0 -j8
```

**Use it:**

1. Start the game with the new program in place of `mame`, with the same options, for example
   `build/mame-hires/model1 vr -rompath /path/to/your/built/set -window`.
2. Press Tab, open **Machine Configuration**, and set **3D resolution** to 2x (992x768), 3x (1488x1152) or 4x (1984x1536).
3. Reset the game (F3). The setting is applied at a reset and MAME remembers it for the next start.

For a start without the menu, the environment variable `MODEL1_HIRES` (1 to 8) takes the setting's place:
`MODEL1_HIRES=4 build/mame-hires/model1 vr -rompath ...`. In linked play, use the same program on every cabinet's computer;
each cabinet's resolution is its own choice.

**How far it is tested.** On one Mac, with Virtua Racing only: the original ROM set's attract mode (at 1x identical to stock
MAME 0.289 on six frames compared; 2x and 4x looked at), and this project's v0.7 PS2 Tracks set, in a window at 4x by a person
and in two linked cabinets driven by the test autopilot (Mountain in the RAIN, Beltway from the cockpit). Speed measured
without a window, four runs sharing the machine: stock MAME 350% of full speed, 2x 266%, 4x 141%, so 4x leaves the least
room on a slow computer. **Not tested:** the first set (Saturn tracks) at a higher resolution; changing the setting from the
menu rather than from a settings file; Windows and Linux; and MAME's other Model 1 games (Virtua Fighter, Star Wars Arcade,
Wing War), which share the changed code.

The patch is a change to MAME's own files and carries their licence (BSD-3-Clause), not this repository's. It is not part of
MAME and was not submitted to it. No program built from it is offered here.

**Another way: Supermodel.** Supermodel (https://github.com/trzy/Supermodel), the emulator known for Sega's Model 3, runs the
Model 1 games since late 2026, linked Virtua Racing included, and draws the 3D at the resolution you choose (`-res=1984,1536`,
for example). Its game list checks each file's CRC32, and a set built here changes most of them (27 of the 36 files the list
names, in v0.7.1's second set), so give it a copy of the list without the checksums, where Supermodel finds the files by name:

```sh
sed -E 's/ crc32="0x[0-9A-Fa-f]+"//' /path/to/Supermodel/Config/Games.xml > Games-by-name.xml
supermodel /path/to/your/built/set/vr.zip -game-xml-file=Games-by-name.xml -res=1984,1536
```

For linked play, each cabinet runs Supermodel with `-net`, the port it listens on and the next cabinet's address and port (two
cabinets on one computer: `-net -port-in=1970 -port-out=1971 -address-out=127.0.0.1` and `-net -port-in=1971 -port-out=1970
-address-out=127.0.0.1`, each started in its own folder so that each keeps its own settings). `vrtools link` writes MAME's
settings files, which Supermodel does not read: on each cabinet, set LINK ID (MASTER on one, SLAVE on the others) and CAR COLOR
(one colour per cabinet) in the test menu (Supermodel's key 6), on the GAME ASSIGNMENTS page (in our test we wrote both into
Supermodel's settings file instead, `NVRAM/vr.nv`). We also set Supermodel's `Model1CommFrameSync = 1` (its
`Supermodel.ini`, section `[ vr ]`), MAME's `-comm_framesync`; we did not try without it.

**How far it is tested with Supermodel** (a build of its source of 8 December 2026, on one Mac): v0.7.1's second set, two linked
cabinets on that Mac at 992x768, raced by a person: the link made, each car in its cabinet's colour on both screens. The first
set loads but was not played; a single cabinet at 4x, Windows and Linux were not tried.

## What's new in v0.7.4

Corrections to the first set (the Saturn courses). **The second set (PS2 Tracks) is v0.7.1's, byte for byte**, and so is its link
signature: if you play only that one, there is nothing to update.

- **The reverse starting grids of Alpine, Diablo Canyon and Metropolis:** several opponents stood turned, up to 64 degrees. The game
  turns a waiting car when the one just ahead stands almost on the same line. The opponents now start in another order, with room to
  the side, and all fifteen stand straight. With this, none stands turned on the reverse grid of any of the seven Saturn courses.
- **The hole beside the road on Diablo Canyon** (an old one): there was no ground behind the rock wall of the hairpin about halfway
  round, and a car that got through the wall fell for a moment. There is ground there now. The wall itself has not moved.

**How it was tested:** in MAME 0.289 with the test autopilot, on one Mac: the first set's own tests (the roads and walls, the races,
the reverse direction and the pit stops of the seven Saturn courses). **The whole test suite, which takes most of a day, was not run for this
version**, because only the cars' starting order and the ground at that one hairpin change; the PS2 Tracks set was compared with v0.7.1's instead. The
project's owner drove the start of the race in reverse on Alpine, Diablo Canyon and Metropolis. **Nobody has driven past Diablo
Canyon's hairpin on the new ground**, and this version was not tried on Windows.

## What's new in v0.7.3

Corrections to the first set (the Saturn courses). **The second set (PS2 Tracks) is v0.7.1's, byte for byte**, and so is its link
signature: if you play only that one, there is nothing to update.

- **Pacific Coast's start** (a fault of v0.7.2): the course's racing line ran down the pit lane for its last hundred units. The
  opponents drove through the pit lane on every lap, most of them started in it in reverse, and your car started turned about 30
  degrees from the road. The lap now ends on the road, and the cars start on it.
- **The road patches work now.** The converter has laid small patches over the gaps in the converted roads for a while, but they were
  turned the wrong way round, so the game never saw them and the gaps stayed. They are turned the right way now, on all seven
  Saturn courses (140 of them on Diablo Canyon, 23 on Metropolis).

**How it was tested:** the whole test suite in MAME 0.289 with the test autopilot, on one Mac; the tests that the corrected roads
made out of date were then updated and run again. The project's owner drove Pacific Coast: about a lap in the normal direction, and
about a lap in reverse with a pit stop. **The other Saturn courses were not driven by a person in this version.** (Alpine
was, in v0.7.2 after its direction changed: a lap in the normal direction and most of a lap in reverse.)

## What's new in v0.7.2

Corrections to the first set (the Saturn courses), nearly all by [@brunodpoliveira](https://github.com/brunodpoliveira). **The
second set (PS2 Tracks) is v0.7.1's, byte for byte**, and so is its link signature.

- **Alpine and Pacific Coast run the way of their road arrows** (issue #7, pull request #14): until now NORMAL ran both courses against the arrows
  painted on the road. NORMAL and REVERSE have changed places on these two; the pit lanes, the checkpoints, the start and the
  opponents follow. **Best times already saved on these two courses were driven in the other direction**, and stay in the table
  they were saved in.
- **Fewer holes in the road, and no grass over the tarmac** (pull request #13): on the Saturn courses a strip of grass could lie over the road's edge, and
  small gaps in the ground could catch a wheel. The driving surface now follows the Saturn's own road more closely. On Diablo
  Canyon the road's outer edge has moved by half a unit to a unit in places: part of what drove as road there is grass now.
- **The same first set on every machine we tried:** an Apple silicon Mac, x86-64 Linux and ARM Linux now build the same files, byte for
  byte (rounding noise in the collision data differed before). Not tried on Windows. The second set still differs (issue #5).
- **Faster builds** (issue #4, pull request #11): each Saturn course is converted in a process of its own. On the contributor's four-core PC, with three
  processes, the seven courses took 18 min 37 s in place of 43 min, and 1 min 46 s again from the optional cache.
- **A faster PS2 Tracks build** (pull request #9): 9 min 29 s in place of 15 min 51 s on the contributor's PC, every file the same.
- **`vrtools link`** no longer shows a MAME window for a moment while it prepares the folders.
- Tests brought up to date (pull request #10).

**How it was tested:** the whole test suite in MAME 0.289 with the test autopilot, on one Mac; the tests that a corrected road or
direction made out of date were then updated and run again. The project's owner drove Diablo Canyon for a few minutes: part of
a lap in the normal direction, and a whole lap in reverse with a pit stop. **Alpine, Pacific Coast and the other corrected
courses have not been driven by a person in this version.** On Diablo Canyon in the normal direction the test autopilot is slower than before (it runs
along the edge that has become grass).

## What's new in v0.7.1

A correction and an addition to linked play, in the second set only. With LINK ID "NO LINK" (one cabinet) the second set still
plays as v0.6.1's, frame for frame in our tests. The first set is byte for byte v0.4.1's.

- **Each player's car in its cabinet's colour** (see "Linked play: two to four cabinets"): on every screen, for the whole race,
  with any of the five cars. The colour is each cabinet's CAR COLOR (the test menu, GAME ASSIGNMENTS); `vrtools link` gives
  cabinets 1 to 4 red, blue, green and yellow, prints them and warns when two cabinets share one. A folder prepared by v0.7's
  `vrtools link` keeps its colour (red on every cabinet): set CAR COLOR in the test menu, or prepare the folders again.
- **Corrected: the other cabinets' cars with the four new cars.** In v0.7, in a linked race in the F-1 70'S, the PROTOTYPE, the
  COUPE or the CLASSIC, a cabinet other than the first drew its own player's car with the opponents' simpler model, and its
  cockpit and body in two different colours. Every player's car now has the car's full model, the same on every cabinet. With
  the F-1 it was always right.
- **What changed in the built set:** the program files that hold the cars' code and their colour lists. The courses and the four
  cars' models are v0.7's (the same digests). A set built with `--no-link` differs from v0.6.1's in those places only (the cars'
  code moved); every other byte is v0.6.1's.
- **Update every computer:** the link signature changed (`b71b8e31`), so a cabinet running v0.7's set and one running v0.7.1's
  do not get linked play together: they race the arcade's own linked game. Build v0.7.1's set once and copy it to every
  computer, as before.

## What's new in v0.7

An early release. Everything new is in the second set; with LINK ID "NO LINK" (one cabinet) the second set plays as
v0.6.1's, frame for frame in our tests. The first set is byte for byte v0.4.1's and has no linked additions yet.

- **Linked play, two to four cabinets** (see "Linked play: two to four cabinets"): every course of the set in either
  direction, DRY or RAIN, in any of the five cars. Each player chooses on their own cabinet; each of the four choices is voted,
  a tie drawn at random; one result screen; the course's own laps and clock; the winner's best time filed under the raced
  course and direction.
- **`vrtools link`:** prepares a folder for each computer (the link role and a start file for Windows, macOS or Linux) from one
  built set, and puts a folder back to one-cabinet play (`--off`).
- **`--no-link`** builds v0.6.1's PS2 Tracks set, file for file (in v0.7; see v0.7.1 above).
- **Not run by us on Windows, on Linux or over a real network, and not yet driven by a person.** See "Known issues in v0.7.4",
  linked play.

## What's new in v0.6.1

One correction, in the second set only. Upgrading from v0.6 keeps every best time already saved. The first set is byte for
byte v0.4.1's and a set built with `--no-cars` is file for file v0.5's, as before.

- **The red plates at the back of the four new cars are gone.** In v0.6 each new car carried one or two solid red panels
  over its rear: largest on the COUPE, where they hid the ends of its rear wing, smaller on the CLASSIC, the PROTOTYPE and
  the F-1 70'S. They were the PS2's brake glow, a soft light the PS2 fades in only while a car brakes, converted by mistake
  as part of the body. v0.6.1 leaves the glow out: each car looks as the PS2 shows it when it is not braking, with the
  small lamps of its own body. There is no brake light on a new car (see "What the cars are not").
- **Nothing else changes.** Compared with v0.6's set built on the same machine, only the four files that hold the cars'
  models and their colours differ; the driving, the opponents' pace, the clock, CAR SELECT and the courses are v0.6's. The
  opponents' models never had the plates.
- **Tested as v0.6's cars were:** each car's races in MAME with the test autopilot, DRY and RAIN, in the default chase view
  and in the cockpit view, at the arcade's rate with no stale picture; with the F-1 chosen a recorded race is still v0.5's
  frame for frame. The new look was checked on frames taken from the running game, not on a drive.
- **The cars' digests changed** with their models: the tested ones are in "Known issues in v0.7.4".

## What's new in v0.6

The first set is byte for byte v0.4.1's, as in v0.5. Everything new is in the second set, **Virtua Racing Extended: PS2
Tracks**, and with the F-1 chosen a race in that set is v0.5's.

- **CAR SELECT and four more cars:** the PS2 release's F-1 70'S, PROTOTYPE, COUPE and CLASSIC beside the F-1, converted from
  your own PS2 disc when the set is built. The chosen car is yours and your fifteen opponents'.
- **Each car drives in its own way,** and the opponents' pace and the race clock follow the car.
- **Best times remember their car:** two letters on the ranking pages (F1, 70, PR, CP, CL). v0.5's battery RAM keeps its
  best times.
- **A selection by steps,** for CAR SELECT only: one push of the wheel, one car, so a control that reads only left, centre
  and right reaches all five. The course wheel is as before.
- **`--no-cars`** builds v0.5's PS2 Tracks set, file for file.
- **An early release of the cars:** they were measured with the test autopilot and driven by a person for a few minutes only.
  What that means for the driving, the pace and the clock is in "Known issues in v0.7.4".

## What's new in v0.5

The first set is byte for byte v0.4.1's (a test compares each of its 43 files with the v0.4.1 build's): nothing changes for
it, best times included. Everything new is the second set.

- **A second set, Virtua Racing Extended: PS2 Tracks:** the arcade's three courses and the PS2 release's Island, Mountain and
  Beltway on a six-entry course wheel, built from your own PS2 disc (*Sega Ages 2500 Series Vol. 8: Virtua Racing FlatOut*,
  the Japanese release, SLPM-62443) with `vrtools build --pack ps2 --ps2 <disc>`. No Saturn disc is needed for it.
- **Each PS2 course** has the arcade's fifteen opponents, checkpoints, the in-race map and its own best-time table, both
  directions (Island's pit stop in both), and DRY or RAIN with the storm as in the first set. What it has, what it is not and
  how it was tested: "The second set: Virtua Racing Extended: PS2 Tracks"; its known issues: "Known issues in v0.7.4".
- **The PS2 disc in three forms:** its `.cue` with the `.bin` beside it, the `.bin` itself, or a plain `.iso` of 2048-byte
  sectors. The tool tells them apart by what is in the file.
- **Each set its own battery-RAM folder:** build the second set into a folder of its own and run it with the `run:` line the
  build prints (`-nvram_directory <out>/nvram`); on the other set's memory the game resets the best times (measured: the
  best-time tables and the set's mark only).

## What's new in v0.4.1

Upgrading from v0.4 keeps every best time already saved: the tables are unchanged. The rain's new look was tuned by play over
several test builds; the release build was then driven by hand briefly.

- **The rain streams with your speed:** at rest it falls as before; as you speed up the drops lean toward you (about 30 degrees at
  100 km/h, 45 at 170, never more than 60, never flat) and stretch into long thin streaks with a brighter head, white near the car
  and greyer in the distance. A lightning flash lights every streak bright white for a moment. The road splashes stay, as many as
  before. The screens, the lightning, the sound and the handling are as in v0.4.
- **Known issue (new in this update):** at three tunnel exits (Metropolis's roof by the pits, Alpine, and Bay Bridge in reverse)
  a long streak or two can reach into the opening just before the exit, more than in v0.4; the other three exits show fewer stray
  drops than before.
- **Tested:** all twenty races in the rain with the test autopilot in MAME 0.289 (the arcade's rate, never a stale picture; the
  rain's pixels on screen at speed compared with v0.4's on the same race; the splashes a second within 10 % of v0.4's on every
  course); the lightning's flash rule read from the picture itself, the lit rain in it. A DRY race is unchanged.

## What's new in v0.4

Each item says how it was tested. Upgrading from v0.3 keeps every best time already saved: the tables are unchanged.

- **COURSE WEATHER:** after COURSE DIRECTION a second screen offers DRY or RAIN (steer to choose, press to lock, or let its
  countdown choose DRY). DRY is the game as before. RAIN races in a storm: solid 3D rain and splashes, an overcast grade and a grey
  sky, no rain under the tunnels and roofs, lightning with re-strikes, a sky flash and a brief white-out, a rain bed and thunder,
  and a wetter handling (wheelspin, slides, brake lock; the opponents a little slower). A RAIN race saves no best time. On all
  ten courses, in both directions.
- **Tested:** all twenty races (ten courses, both directions) in the rain with the test autopilot in MAME 0.289: the game keeps
  the arcade's rate and never shows a stale picture, and the rain changes nothing of the race but the handling. A DRY race and
  the attract mode were compared with the game built without the weather: the same on every logic pass, in the pictures and in
  what the sound board plays. Driven by hand in MAME: Big Forest, Metropolis, Alpine and Bay Bridge (in reverse) in the rain,
  and a DRY race. The other courses in the rain were tested with the autopilot only.
- **Photosensitivity:** lightning flashes the sky and, on a strike's first stroke, whitens the whole picture for one frame. The game
  never shows more than three full-screen flash onsets in any second (tested on all ten courses). Choose DRY to race without them.
- **All the storm's audio is generated** by the project's code at build time (no recording, no third-party audio).
- **The build now reads 28 of the set's 38 files** (three more: the sound program and both sample ROMs) and patches them too, so
  MAME's checksum warning also names the sound ROMs: that is expected.
- **`--no-weather`** builds the set without the COURSE WEATHER screen: the game exactly as v0.3, for anyone who wants it without
  the storm.

## What's new in v0.3

Each item says how it was tested. The release build itself was tested in MAME with the test autopilot and has not
been played by hand (see "Known issues in v0.7.4"). Upgrading from v0.2 or v0.2.1 keeps every best time already saved.

- **The table you just raced comes first:** after a race you finish, the attract mode's first ranking page now shows
  the best-time table of the course and direction you just raced (normal or reverse, with or without a new best time),
  and the rotation goes on from there. Before, it showed the next table in the rotation, so a new time could take many loops
  (up to about 18 minutes) to come round. Tested with the test autopilot in one-lap races in MAME; not yet played by hand.
- **No more far pop-in on busy frames:** the game's limit on polygons drawn in a frame is raised from 5 500 to 10 500, so the
  far scenery no longer drops out for a frame where the arcade ran out of budget: on the three original courses (where the
  real arcade did it on many frames) and at the starts of Diablo Canyon, Metropolis and Pacific Coast. The game keeps its
  rate (the arcade's own rate, about 29 pictures a second); tested in MAME with the test autopilot, and the project's owner
  ran a test build of it in MAME. MAME does not model the time the arcade's graphics board takes to draw, and the original limit may
  match what that board can draw in a picture, so on real hardware this change is untested and might cost pictures.
- **Trees on Alpine:** 21 of Big Forest's trees (taken from your own arcade ROMs at build time) stand beside one stretch of
  Alpine. The Saturn course has no such trees. Scenery only: the walls and the race are unchanged.
- **Metropolis's far buildings appear earlier:** the two buildings at the far end of the long straight are drawn from further
  away, so the one at the end of the street no longer appears half-way down it. One place only. In reverse, part of one
  building's front is one shade of grey lighter for a few seconds as you pass it.
- **REVERSE in the race HUD:** in a reverse race on one of the seven converted courses, the word REVERSE is shown in red under
  the course's name. Tested in MAME with the test autopilot; the project's owner ran a test build with it in MAME.
- **More palms on Surfers Road:** 13 more of the course's own palm stand inside the long bend (the Saturn course has none
  there). Scenery only: the walls and the race are unchanged.
- **Tunnel sound on the converted courses:** the arcade's own in-tunnel engine sound (the one in Bay Bridge's tunnel) now
  plays in Alpine's mountain tunnel, Metropolis's long tunnel and Metropolis's roofed road by the pits, in both directions.
  Tested in MAME with the test autopilot; the project's owner drove a test build with it in MAME.
- **The three arcade courses in reverse:** Big Forest, Bay Bridge and Acropolis can now be raced the other way round too,
  chosen on the COURSE DIRECTION screen, which now also appears after you pick one of them (for a normal race: one more press
  of the gas, or wait). START and checkpoint banners read the right way, pit stops work in reverse on Big Forest and
  Acropolis, and the HUD shows REVERSE under the level word. On Bay Bridge the opponents all share one racing line in reverse.
  Tested in MAME with the test autopilot; the project's owner drove test builds of it in MAME.
- **Best times for reverse races on the three arcade courses:** Big Forest, Bay Bridge and Acropolis now keep their four
  best reverse times too, as the seven converted courses do: a reverse race that finishes at or under the fourth time asks
  for your name. Each table starts with the course's own first four default times (Big Forest and Bay Bridge 4'00 to 4'15,
  Acropolis 5'00 to 5'15) and is shown in the attract mode right after the course's own table, titled with its level word
  ("BEGINNER REVERSE RANKING", "MEDIUM REVERSE RANKING", "EXPERT REVERSE RANKING"). Upgrading from v0.2 or v0.2.1 keeps every best time already
  saved (the three tables are added in battery-backed RAM no other table uses), and the test mode's BACKUP RAM CLEAR resets
  them with the others. Tested in MAME with the test autopilot; not yet played by hand.

The trees, the far buildings and the palms were tested in MAME with the test autopilot; the project's owner ran a test build of each in MAME.

## What's new in v0.2.1

Built and tested with the test autopilot in MAME; not yet played by hand (see "Known issues in v0.7.4").

- **Best times for reverse races:** each of the seven converted courses keeps its four best reverse times, apart from
  its normal table. A reverse race that finishes at or under the fourth time asks for your name, as a normal race does,
  and the time is kept in the game's battery-backed RAM. Each table starts with the same four default times as the
  course's normal table.
- **In the attract mode:** each reverse table is shown in the ranking pages right after its course's own table, one
  table a loop, as one screen of four rows titled with the course's name and REVERSE ("AMAZON FALLS REVERSE RANKING").
- **Saved times kept:** upgrading from v0.2 keeps every best time already saved; the reverse tables are added on the
  first boot. The test menu's backup RAM clear resets them with the others.
- **Windows:** the tool's tests that need no game data now run on Windows, macOS and Ubuntu on each release, the
  README has the Windows steps, and a missing MAME is reported by name instead of a system error. A full build has
  not been run by us on Windows yet (see "What you need").

## What's new in v0.2

- **Every converted course in reverse:** the seven Saturn courses can be raced the other way round, chosen
  on a new COURSE DIRECTION screen after the course select (see "In the game"). The opponents, the
  checkpoints and time extensions, the in-race map, the start grid and the pit stop all run in reverse;
  the pit lane is entered where a normal race leaves it. A reverse race records no best time (in v0.2: see
  "What's new in v0.2.1"). The attract mode and linked play stay in the normal direction.
- **The course's name in the race:** on a converted course the bottom-right label of the race screen reads
  the course's name (ALPINE, AMAZON FALLS, ...) where it showed its host's BEGINNER / MEDIUM / EXPERT.
- **The road's look:** dark wedges on the road are gone (about a sixth to nearly half of the road faces of a
  course were lit as if facing away), and the road's greys are matched to the arcade courses'.
- **Driving feel:** the car no longer leans when one side runs onto the grass or snow beside the road; a hump
  just after Metropolis's start line and a lean on the grass at one of Alpine's bends are gone.
- **The opponents stay on the road more:** the point each opponent steers at sat too far ahead on the
  converted courses; counted over a 150-second race, their off-road moments fell on every course
  (Pacific Coast 100 to 89, Diablo Canyon 90 to 74, Metropolis 76 to 57, Surfers Road 56 to 40, Surfers Oval
  30 to 19, Amazon Falls 20 to 14, Alpine 148 to 78).
- **The in-race map:** the cars' markers no longer vanish on the lower parts of a course.
- **The sky:** the hard line where a cloudy backdrop met the flat sky colour above it is faded out.
- **Diablo Canyon's pit lane:** a wall that stood in the lane's west side is trimmed off it (this changes the
  normal race there too).

## What's new in v0.1.5

- **The rankings name their course:** after a race on a converted course, its best-time table is titled with its
  name ("AMAZON FALLS COURSE RANKING"); before, it showed its host course's BEGINNER / MEDIUM / EXPERT. In the
  attract mode, each original course's ranking page now shows the converted courses in its slot by name on later
  loops, one per loop.
- **Fixed:** since v0.1, the attract mode's three ranking pages all showed the table of the last course chosen
  (Bay Bridge's on a fresh boot): each original's page shows its own table again (EXPERT: Acropolis's 5'00 times).
  Best times already saved are kept.

## What's new in v0.1.4

- **The title says so:** the attract mode's V.R. / Virtua Racing logo now reads "Extended" under "Racing",
  in the logo's own red with its black shadow, in bold italic. Nothing else in the game changes.

## What's new in v0.1.3

- **The opponents stay on the road:** on the converted courses they ran off into the scenery far more often
  than on the originals, about half as often now. The game tracks each car's progress by the road piece under it
  and steers it at a point just ahead; our long road pieces made that point jump far ahead. Long pieces are now cut
  (measured over a 150-second race per course: off-road moments 98 -> 43 over the seven courses).

## What's new in v0.1.2

- **Surfers Road's pit stop** now always triggers: the lane shares open tarmac with the race road for its
  first 140 units, and a car coming in from the race side could cross into the lane past the trigger.
- **Amazon Falls' pit exit:** the wall now stands at the drawn rock on the right; a car leaving the pit
  could drive into the rock and out of the course.
- **Pacific Coast:** the Saturn's first C.P. flag, which stood 400 units after the start line and was
  not a checkpoint, is no longer drawn.
- **Metropolis:** the pit stop parks the car inside the tunnel, not just past its exit.

The game the patch builds changes on those four courses only. v0.1.1 changed the tests only.

## Known issues in v0.7.4

**The first set** (corrected in v0.7.2, v0.7.3 and v0.7.4):

- **Alpine in reverse** starts just before a bend, so your car looks turned at the start; it stands along the road.

- **Weather:** at three tunnel exits (Metropolis's roof by the pits, Alpine, and Bay Bridge in reverse) a long streak of rain or
  two can reach into the opening just before the exit (more than in v0.4, since the streaks are long now); the other exits show
  fewer stray drops than v0.4. On Metropolis the buildings still hide much of the lightning bolt on about half the strikes (the
  sky flash and the thunder still come). The rain's look, sound and handling were tuned by play on a few courses, not on all ten.
- **Linked play (two cabinets):** not supported yet in the first set (the second set has it: see "Linked play: two to four
  cabinets"). A linked game of the first set cannot race a converted course, and has no COURSE WEATHER screen.
- **Not yet played by hand:** the reverse best times (the seven converted courses' since
  v0.2.1, the three original courses' new in v0.3) and the table-you-just-raced page were tested with the test autopilot
  in one-lap races; a full five-lap reverse race to a record and a typed name were not run.
- **The three original courses in reverse (new in v0.3):** on Bay Bridge the opponents all share one racing line in
  reverse (its ROM bank has room for one). A car that does not steer after being put back at Bay Bridge's reverse fork
  still meets the divider and is put back again.
- **Polygon budget (new in v0.3):** raised in MAME, where the game keeps its rate; untested on real hardware, where it
  might cost pictures (see "What's new in v0.3"). Nothing has been tried on a real Model 1 board.

- **Reverse on the seven converted courses:** the reverse pit stops and Diablo Canyon's trimmed pit lane were measured with the test
  autopilot on all seven courses, not yet driven through by hand on each. On Amazon Falls, Pacific Coast, Surfers Oval
  and Surfers Road the opponents share three racing lines in reverse (eight in the normal direction). On
  Alpine a reverse car that runs along the very edge of the road on the pit side, just past the pit exit,
  is taken for a pit stop.

- **Music:** races on the seven converted courses play the select screen's track, not the Saturn
  course's music.
- **Walls:** the collision wall follows the drawn scenery closely on most of each course, but not
  everywhere: on a few corners (Amazon Falls' second corner, Diablo Canyon's rocks at its middle and
  end sections) the wall stands a little off the drawn rock, and at Diablo Canyon's end the car can
  slip under a rock.
- **Opponents:** they still leave the road now and then, most on Diablo Canyon.
- **Difficulty:** the opponents' pace and the time limits on the converted courses are first values,
  not yet balanced by play.
- **Diablo Canyon:** its colours are not yet the Saturn's, the cars start the race slightly slanted,
  and the camera can bounce on some sections.
- **Original program bytes:** the patch finds and checks its sites in the arcade program by short
  instruction patterns (the instructions being replaced or next to them: 15 patterns, 286 bytes in all, up to
  v0.1.5; the reverse direction since v0.2 adds more, not recounted for this release). A later
  release will check them by checksum instead, so the patch holds no bytes of the program.
- How the converted courses differ from the Saturn's, measured: `docs/deviations.md`.

**The second set, Virtua Racing Extended: PS2 Tracks** (since v0.5):

- **The built files differ from one machine to another, and only ours were tested** (issue #5 of this repository, known
  since v0.5 and not fixed yet). The conversion of the PS2 courses uses floating-point arithmetic whose last digits
  depend on the processor and the system's libraries, and the rounding that follows turns that into different bytes.
  People who built v0.5's PS2 Tracks set on x86-64 Linux, on ARM Linux and on Windows each got a different pair of files
  for `mpr-14894.30` and `mpr-14896.32`, and none got our pair (built on an Apple silicon Mac; our CRCs, for v0.5's set,
  v0.6's, v0.6.1's, v0.7's, v0.7.1's, v0.7.2's, v0.7.3's and v0.7.4's: `10b3ac58` and `b7134b3a`; the Windows build's first file is ours, its second is not). Every test and every
  drive this README reports was made on our files. Whether the other machines' files differ in anything a player can see
  is not known. A soft-lock on Island was reported with a set built on x86-64 Linux and run in another emulator (FBNeo);
  it has been neither reproduced nor ruled out in MAME 0.289. The same holds for the four new cars (below); the first
  set is the same on the three systems we compared since v0.7.2. Making the build give the same files on every machine is
  planned. If your CRCs differ from ours, saying so on issue #5 with your system and Python version helps.
- **Not tuned yet:** the opponents' pace, the time limits and the race lengths on Island, Mountain and Beltway follow this
  project's rule (the arcade's tables scaled to each course's length), not play. `--tune ISLAND:pace=0.9` (and `time_factor`,
  `laps`) changes them per course.
- **Choosing a course with a control that jumps to its ends:** a thumbstick or pad mapped as the wheel's absolute axis reads
  mostly left, centre and right, so only some of the six entries can be held long enough to choose. A wheel, or an analogue control
  that can be held part-way, reaches all six (the first set's ten-entry wheel has the same limit with such a control). Details: `docs/spike/2026-11-phase90-ps2-disc-recon.md`, §14.
  A stepping selection is planned.
- **Not the PS2's whole picture:** the detail is capped by what the arcade draws in a frame; no animals, boats, palms or birds;
  the PS2's own race tables are not used; where the PS2 models no land, the select pictures' fill is this project's choice. See
  "What it is not" in the second set's section.
- **Driven by a person only briefly in its last form:** the project's owner drove earlier test builds of this set and, for
  v0.6, a build identical to v0.6's for a few minutes (with the new cars; v0.6.1 changes only how those cars look). v0.5's last changes (the select pictures
  in colour, Island's pit stop in reverse) are checked by the tests (Island's reverse pit stop in MAME; the pictures'
  colours on the built pictures), not judged by a person's drive. Linked play (v0.7) has not been driven by a person.

**The four new cars** (new in v0.6, the second set):

- **Hardly driven by a person.** Every measure of the four cars in a running game was made with the test autopilot or
  scripted inputs; the
  project's owner drove them in a few short sessions (about twelve minutes in all). How each car feels over a whole race
  (its launch, its steering at speed, how soon it slides) has not been judged. Measured: the F-1 70'S reaches 200 km/h in
  1.8 seconds (the F-1 in 3.6). Worked out from the car's factors, not measured in a run: the COUPE answers the wheel about
  half as much as the F-1 at top speed; the CLASSIC starts to slide from about 81 km/h at full lock.
- **The opponents' pace and the clock are early values,** one pair a car: taken from the autopilot's laps on three courses,
  then the opponents slowed by 3 % after the owner's drive (and the clock lengthened to match). By the autopilot's own laps
  they do not fit every course. The F-1 70'S still gets a slightly faster field and a slightly shorter clock than the F-1,
  from its laps on Beltway: on Big Forest and Island its laps are slower than the F-1's. The CLASSIC gets 16 % more time,
  and its lap on Big Forest is 38 % longer than the F-1's. Expect some car and course pairs to be much harder or easier
  than the F-1's race. In traffic the autopilot spins far more in the PROTOTYPE on Big Forest and in the CLASSIC on
  Island than in the F-1; whether that is its line or the cars' handling is not known.
- **In RAIN the rain can thin for a moment** when a car has spun or left the road at a course's heaviest view (the frame is
  full, and the rain is what gives way; v0.5 does the same with the F-1). On the racing line (more than two seconds after
  any spin, crash or excursion) the rain was drawn whole in every test. Off it, in the default chase view, the fullest
  frame measured with a new car held 10 497 records of the frame's budget of 10 500 (the F-1 70'S; the CLASSIC 10 494). In
  the cockpit view a frame filled the budget off the racing line with the PROTOTYPE and with the COUPE, as v0.5's does with
  the F-1 (v0.6's notes gave the chase view's figure only). The game's rate held in every test.
- **Two of the four views were not measured with a new car:** the frame limits were run in the default chase view and in the
  cockpit view.
- **The conversion was run on one machine** (an Apple silicon Mac). It uses floating-point linear algebra, so on another
  system, or with another numpy, a converted car may differ in small ways from the ones tested, or the build may stop while
  converting or installing a car. The car objects always stay within the arcade's own sizes, so the frame's budget holds
  anywhere. `build-report.txt` gives a SHA-256 digest of each converted car; if yours match the tested ones below, your
  cars are the tested cars. If the build refuses a car it says why and names `--no-cars`, which builds the set without the
  cars (v0.5's PS2 Tracks game); if it stops on an unexpected Python error instead, build with `--no-cars`.

  ```
  car 1 F-1 70'S: converted objects SHA-256 52a4abec0c77be80c0f9fadb13fd15cfcb4f7f917eb0c5fb9ff6a8799bb09b8c
  car 2 PROTOTYPE: converted objects SHA-256 e52c3956e31732b9cb866504a29352e0abb7edd119ba0716d763c2efaba1f42f
  car 3 COUPE: converted objects SHA-256 0b54059116ed32a02a54b415a4ee1ec92fc0050b324475428d0accae7fbb30f7
  car 4 CLASSIC: converted objects SHA-256 6b8e313cbd548af1dfedf374b51f7ee4e259d8d022d4f91ccc120edfe2ea5467
  ```
- **Best times with the cars** were tested on a few sequences (a COUPE's best time and an F-1's on Beltway's table, the
  F-1's ranking above it and below it, each entry keeping its car after the set is restarted; a COUPE's best time in
  Beltway's reverse table; a game ended by time over in a COUPE, which marks nothing), not on every car and table.
- **If the game finds no room to load a car** at the course load it races the F-1 without saying so. Every test run had
  room; the fall-back to the F-1 was checked in the code of a build made to force it, not seen in a run.
- **The looks:** see "What the cars are not". On CAR SELECT the row has no arrows at its ends.

**Linked play** (new in v0.7, the second set):

- **Not run by us on Windows, on Linux or over a real network, and not driven by a person.** Every linked test ran on one
  Mac, two to four MAME instances on its loopback network, driven by the test autopilot. How MAME's link behaves through a
  Windows or Linux firewall, or over Wi-Fi or a switch, is not known yet. Cabinets started long apart were not run by us.
- **A cabinet quitting** was tested with two cabinets, one quitting before the race: the other races alone. A quit during the
  select or the race, and any quit with three or four cabinets, were not tested.
- **The cabinets drift a little.** MAME's link emulation lets them run a few frames apart during a race (measured -4 to +4,
  once -14 on a heavily loaded test machine; the arcade's own set, unmodified, the same).
- In linked races in the rain, the rain can thin for a few frames at the heaviest spots; on Big Forest a
  far piece of scenery can be left out for one frame. The frame rate is not affected.
- **When the master of two quits before the race,** the other cabinet's race clock reads 0 and its race does not end by time.
  The original arcade game does the same (measured on the unmodified set too).
- **Start each cabinet with its start file** on macOS and Linux: started another way, a MAME may close when the connection it
  sends to closes.
- **Coin on every cabinet within about 20 seconds of the first one's COURSE SELECT appearing.** A cabinet that coins later
  does not join, even while the others are still choosing: it waits until their select is over and plays its own game. The
  arcade's own rule.
- **Three cabinets with a new car can overrun a frame (new in v0.7.1):** on Island with three cabinets in the CLASSIC, in two
  of the six runs of that test, one cabinet's frames needed more than the arcade's frame budget for a fraction of a second, and
  one of them left out one object. The other four runs stayed within it. Suspected, not yet measured: since v0.7.1 every player's car is drawn
  with the car's full model, a few hundred more of the frame's records when two are close in view.
- **If one cabinet had no room to load the voted car,** it would race the F-1 while the others race the voted car. Never
  reached in our runs: the car list uses 40 bytes then, against 4 564 of room.
- **Every computer must run a copy of one built set** (issue #5): cabinets whose sets differ race the arcade's own linked
  game. Compare the `link signature:` lines of the sets' `build-report.txt`.
- **At the load of a linked race** each cabinet repeats one picture, about two seconds before the green, as the arcade's own
  linked game does.
- **The race clock's starting time** follows the master's DIFFICULTY setting (the arcade's linked rule), so it can differ
  from the same race alone. On the three original courses the computer-driven cars use the arcade's linked table, not the
  one-cabinet one.

## Planned

- **The same built files on every machine** (issue #5; done for the first set in v0.7.2): the PS2 courses' and the cars' conversion made independent of the
  processor and the system's libraries. This comes first.
- **The Saturn port's other releases:** the **US** and **Japanese** discs (they lay their files out
  differently from the European one). The arcade side needs nothing: its one ROM set covers every region.
- Linked play in the first set: the course, the direction and the weather voted, as in the second set.
- The Saturn's music on each converted course.
- The remaining wall spots, and the difficulty per course from playtesting.
- Diablo Canyon's colours.
- The patch-site checks by checksum (see above).
- The PS2 Tracks set: a stepping course selection (so that a control that jumps to its ends reaches every entry), and the
  opponents' pace, time limits and race lengths on Island, Mountain and Beltway tuned by play.
- The four cars: their driving, their opponents' pace and their clock tuned by play; the conversion made the same on every
  machine; the two other views measured; then, perhaps, the cars in the first set.

## What is in the patch

- the converter (`vrtools/`, Python): it reads the Saturn course files from your disc (for the second set, the PS2 course files) and writes the
  arcade's road, collision, scenery, opponents' lines, race tables, select panels, map and backdrop
  for each new course into free space of your ROM set, then patches the program to offer ten courses (six in the second set) and
  (in the second set, since v0.6) converts the PS2 release's four other cars into the arcade's car objects and adds CAR SELECT; it
  adds "Extended" to the attract logo; since v0.4 it also writes the weather: its code for the main CPU and the sound
  board, its 3D objects, and the rain and thunder sounds, which it generates;
- the session tool for linked play (`vrtools link`, new in v0.7): it writes each cabinet's link role into a copy of
  your built set and a start file beside it (the settings' checksum table is read from your own set);
- the MAME Lua scripts the tests drive the game with (`vrtools/mame/lua/`);
- the tests (`tests/`): most need your ROM set and disc (`VR_ROMDIR`, `VR_SATURN_CUE`, and `VR_PS2_DISC` for the second set, see
  `local.env.example`) and skip without them; the race tests need MAME 0.289;
- the notes on the arcade's and the Saturn's data formats (`docs/formats/`), the research notes
  behind each step (`docs/spike/`), and the measured differences (`docs/deviations.md`);
- facts about the original program: addresses, sizes, CRCs, and the patch-site patterns above.

None of the game: every course's road, collision, scenery and race tables, and every car, are computed from your own
disc and ROM set when the build runs, and every picture and letter the select screen shows is drawn from your own
ROM set or by the converter.

## Development

```sh
.venv/bin/pip install -e '.[dev]'
cp local.env.example local.env   # set the paths (VR_PS2_DISC for the second set), then: source local.env
.venv/bin/pytest
```

The tests that disassemble the game's code need MAME's `unidasm`, which `tools/build-mame.sh` builds into
`build/mame/` (macOS with Homebrew; it compiles MAME's Model 1 driver, which takes a while); without it they
skip and say so. Eleven tests written for earlier rounds are known to fail in v0.7.4 and are being restated: the thinning test, two
profile tests, a pinned size of the direction screen's routines, one comparison of a reverse race with an older set, the hard
steer into Diablo Canyon's first right turn (two), three of the first autopilot drives, and the smoothness of the car's pitch on
Diablo Canyon.
The linked tests need `VR_MAME_JOBS=4`: with fewer, the ones with three or four cabinets fail.
`tools/pre-commit` refuses binaries and large files (link it into `.git/hooks/`).

## Legal

This is a personal, non-commercial technical study; nothing is sold.

- Virtua Racing, its code, art, sound and courses belong to Sega; the Saturn port and its courses to
  Sega and Time Warner Interactive; the PS2 release (*Sega Ages 2500 Series Vol. 8: Virtua Racing
  FlatOut*) and its courses to Sega. This project is not affiliated with or endorsed by any of them;
  the names are used only to say which games it concerns.
- No ROM set, disc image, patched set or extracted game data is offered here or anywhere else, none
  is linked to, and nothing will be sent on request. Build it from your own lawfully obtained copies.
- The code and documents in this repository are under the MIT licence (`LICENSE`), which covers them
  only.
- `tools/mame-hires/model1-hires-mame0289.patch` is a change to files of MAME (https://www.mamedev.org), which
  belong to their authors; it is offered under those files' own licence, BSD-3-Clause. No MAME program is
  distributed here.
- If you hold rights in the games and object to anything here, open an issue and it will be taken
  down promptly.
