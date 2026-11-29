# Roadmap: Virtua Racing, all courses and cars in one program

This repository joins two projects:

- `model1-recomps` (the root): the program the player starts.
- `virtua-racing-extended` (the folder `extended/`): the builder that converts the Saturn and PS2 courses.

Decision of 2026-11-29: option A (join the two projects) is the plan. Option B (a readable decompilation) is the fallback, see `docs/OPTION-B.md`. Option C (a new engine) is discarded. The study behind this decision is `FEASIBILITY.md`, one folder above this repository.

## The target

1. The player starts one program.
2. On the first start the player selects the arcade set, the Saturn disc and the PS2 disc. Each is optional except the arcade set.
3. The program builds the courses and cars one time and keeps them.
4. From then on, each course, direction, weather and car is a choice in the menu.

## Words

| Word | Meaning |
| --- | --- |
| Set | The player's MAME files: `vr.zip` and `model1io.zip`. |
| Disc | The Saturn `.cue` (Europe) or the PS2 image (Japan, SLPM-62443). |
| Pack | A variant of the set that the builder makes from the set and one disc. It is kept in `<data folder>/packs/<name>/`. |
| Builder | `vrtools`, in `extended/`. Python for now. |

## Milestones

Each milestone ends with a test that a person or a script can run. Estimates are work days for one developer with Claude Code.

| # | Milestone | State | Estimate |
| --- | --- | --- | --- |
| M0 | The Extended sets run on the recomp machine, with no code change. | Done (the study) | |
| M1 | Packs. The program builds a pack (`--build-pack`), keeps it in the data folder, and starts with it. Saves are separate for each pack. | Done, see below | |
| M2 | The first-start pages. The program asks for the discs, shows the build progress, and has a "Courses" page in the menu to select the pack. | Next | 4 |
| M3 | Course, direction and weather in the game menu. The host puts the choice in the game, so the wheel screens are optional. | | 3 |
| M4 | The builder is fast and has no Python install. One process for each course, a cache for each course, and a packed builder for Windows, macOS and Linux. | | 5 |
| M5 | No interpreter fallback. The builder writes the entry points of its new code. The storm's RAM range is declared. The strict lockstep test passes on each course. | | 2 |
| M6 | One pack with all 16 courses. See "The 16-course pack". | | 10 to 15 |
| M7 | Cars. The five PS2 cars and the Saturn cars as models, then handling and sound for each. | | 15 to 25 |
| M8 | Championship mode on the host side. | | 8 to 12 |
| M9 | RELODY level 1: the opponents get an opinion of the player, and it changes their pace and line. | | 13 to 15 |
| M10 | Linked play on the new courses (split screen and LAN). | | 10 to 20 |
| M11 | Custom tracks: an importer from a model file and a line file. | | 10 to 15 |
| M12 | RELODY level 2: the opponent routine in C++. This is the first real piece of option B. | | 15 to 30 |

### M1: what is done

- `game::vr::COURSE_PACK` (`src/games/vr/romset.cpp`): a ROM definition that finds each built file by name and size. It accepts each Extended version, with or without rain, Saturn or PS2.
- `course_pack_names()`: reads the course names from a pack's own directory.
- `game_host::load_variant()`: loads `<data folder>/packs/<name>/vr.zip`. The pack's saves go in the same folder.
- `--build-pack saturn <disc>` and `--build-pack ps2 <disc>`: call the builder and replace the pack only when the build succeeds.
- `--pack <name>` and the `course_pack` key in `settings.ini`. With no choice, the program starts with the first built pack. `arcade` selects the original set.
- From upstream's `vr-extended` branch: the variable ROM loader and the save folder for a variant.

### The 16-course pack (M6)

The two packs exist because MAME fixes each ROM size. This program does not have that limit:

| Region | Room |
| --- | --- |
| Polygon ROM | The address format reaches 32 MB. Now 16 MB. |
| Course data banks | The bank register has 3 bits. Banks 4 to 7 are empty. |
| Program ROM | 1 MB at 000000 and 256 KB at F80000 are mapped and empty. |
| TGP data ROM | The region size is a table entry. The TGP's reach past 19 address bits is not verified. |
| TGP course slots | 16. Exactly enough for 3 + 13. |
| Best times | Keep the new tables on the host side. |

The fixed counts are in the builder: `ENTRIES = 10` (`directory.py`), `NEW_COURSES = 7` (`tencourse.py`), banks 1 to 3 (`directory.py`), three ROM regions (`romset.py`), and the best-time tables (`ranking.py`). A 16-entry wheel is not practical. M3 must be done first, so the menu selects the course.

## Rules for this repository

- No game data in the repository. The builder and the program read the player's own files.
- Keep the two upstream projects mergeable. Change `extended/` only where a milestone needs it, and keep each change small.
- Each feature that depends on an address of the arcade program gets a note for option B. See `docs/OPTION-B.md`.
- A long job gets a time cap and a visible status.

## Known limits now

- With two packs built, the program starts with `saturn`. Use `--pack ps2` until M2 gives the menu page.
- Linked play (split screen, LAN) races the three arcade courses only, in each pack.
- The builder needs Python 3.12 or later with numpy until M4.
- A pack build takes 16 to 45 minutes on a slow computer.
