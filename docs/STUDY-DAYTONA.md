# Study: Daytona USA courses as a custom pack (report 25)

This study is for row 25 of `docs/ROADMAP.md`: "add daytona usa tracks as a sample custom pack". The project owner asked for it on 2026-12-01 and started it again on 2026-12-02. On 2026-12-02 the owner also said: "i don't want a 1:1 daytona track, since they're texture mapped so it's not possible. just a port/adaption of it suffices".

**Decision (2026-12-02):** the owner does not want a Daytona USA reader, and does not want homage tracks either. The custom packs get real circuits instead, made by `tools/vr/custom/real_track.py`. This study stays as a record.

No program code changes in this study. The measurements used the `daytona.zip` of the owner and scripts outside the repository. No game data is in this document: only counts, sizes and addresses.

## 1. The answer

- **Yes, it is possible.** The arcade game is the best source. A public MIT project documents its course data in full. The documented numbers agree with the ROM set of the owner to the unit.
- **Read the arcade ROM set `daytona`** (MAME 0.289, Revision A). The owner has it. It gives the three original courses: Three Seven Speedway, Dinosaur Canyon and Sea-Side Street Galaxy.
- **All three courses need changes** to fit our limits. Three Seven Speedway is the easiest: it needs a scale of about 1.4. Dinosaur Canyon needs fewer triangles. Sea-Side Street Galaxy needs a smaller scale, far fewer triangles, and a test of the long lap.
- **The other courses** (Desert City, National Park Speedway and three Dreamcast courses) are not in the arcade game. They are on the Dreamcast disc of Daytona USA 2001, or on a Saturn disc. A second reader can follow later. The Dreamcast course data uses the tables of the arcade with z negated, so the same course path works for it.
- **The estimate** for a reader `extended/vrtools/daytona.py` with the three arcade courses: about 30 hours, or 4 working days, and a drive by the owner.

## 2. The releases and their courses

| Release | Year | Medium | Courses | Source |
| --- | --- | --- | --- | --- |
| Daytona USA, arcade (Sega Model 2) | 1993, 1994 | ROM board | Three Seven Speedway (beginner), Dinosaur Canyon (advanced), Sea-Side Street Galaxy (expert) | [1], [2] |
| Daytona USA Special Edition, arcade | 1996 | ROM board | The same three | [1], [3] |
| Daytona USA, Saturn | 1995 | CD | The same three | [2] |
| Daytona USA Championship Circuit Edition (Japan: Circuit Edition), Saturn | 1996, 1997 | CD | The three, and National Park Speedway, Desert City | [4] |
| Daytona USA, Windows | 1996 | CD | A port of the Saturn game | [5] |
| Daytona USA Deluxe, Windows | 1997 | CD | The five of the Circuit Edition, and Silver Ocean Causeway | [4], [6] |
| Daytona USA 2001, Dreamcast | 2000, 2001 | GD-ROM | Eight: the five of the Circuit Edition, and Circuit Pixie, Rin Rin Rink, Mermaid Lake. Each also in reverse, mirror, and mirror reverse. | [7], [8] |
| Daytona USA, Xbox 360 and PS3 | 2011 | Download | The three arcade courses (sources do not list them, so this is not confirmed) | [5] |
| Daytona Championship USA, arcade | 2017 | PC-based cabinet | Three new courses and three remastered courses. Not a port. | [9] |

MAME 0.289 knows nine arcade sets: `daytona` (Revision A), `daytona93`, `daytonas` (Saturn advertisements), `daytonase` (Special Edition), and the hacks `daytonat`, `daytonata`, `daytonam` and `daytonagtx` (`mame -listfull 'dayton*'`, run on 2026-12-02). Daytona USA 2 (Model 3) is a sequel with other courses, so it is not in this study.

### 2.1 The lap lengths

The product page of Sega gives the arcade laps [10]. Three Seven Speedway: 1,560 m by 8 laps. Dinosaur Canyon: 3,888 m by 4 laps. Sea-Side Street Galaxy: 7,920 by 2 laps (the page gives no unit for this one). The measured lap of the road line agrees within 4 % (section 4). So one arcade unit is about one metre, as in our builder.

The Dreamcast lines, from the format document of the MIT project [11]: Desert City 3,438, National Park Speedway 2,980, Circuit Pixie 1,612, Rin Rin Rink 2,956, Mermaid Lake 3,803 units. No other source gives a lap length for these five.

## 3. What public documentation exists

| Version | What is documented | Where | License |
| --- | --- | --- | --- |
| Arcade, Model 2 | The polygon ROM objects, the texture headers and the colour path. | MAME `src/mame/sega/model2_v.cpp`, `model2rd.ipp`, `model2.cpp` | BSD-3-Clause |
| Arcade, Model 2 | All course tables: road line, AI lines, checkpoints, start grid, pit, scenery grid, the TGP ground, textures. With a decoder and an encoder. | `ppeltriaux/daytona-usa-extended`, `docs/formats/model2-*.md` and `dtools/arcade/*.py` [11] | MIT |
| Arcade, Model 2 | A static recompilation of the i960 and TGP programs, with course converters. Its offsets are for `daytona93`. | `alphanu1/daytona-arcade-recomp` [12] | BSD-3-Clause |
| Arcade, Model 2 | A viewer that exports course models as glTF. It does not read the ground. | `biggestsonicfan/noclip` [13] | No license: read for facts only |
| Saturn | A disassembly of the game program, and notes on the course data. | `AJBats/saturn-daytona-usa-re` [14] | Unlicense |
| Saturn Circuit Edition | Its ground files `CSn_COL.BIN`, its course models `COURSEn.MDL` and `COURSEn.TEX`, and the Python tools that read them. | `AJBats/saturn-daytona-cce-re`, `AJBats/daytona-cce95` [15] | Unlicense |
| Windows | Only fixes to make the game run. No course format. | `framerateuk/daytonausadeluxe-pc-fix` [16] | MIT |
| Dreamcast 2001 | All course files: `CSn_POL.BIN` (models), `CSn_TEX.BIN` (textures), `CS_DATAn.BIN` (the tables of the arcade with z negated). Lossless decoders. | `ppeltriaux/daytona-usa-extended`, `docs/formats/dreamcast-disc.md` [11] | MIT |
| Xbox 360 2011 | A static recompilation. No asset format. | `springah/daytona_recomp` [17] | BSD-3-Clause |

The MIT and BSD-3-Clause licenses permit a copy of code if the copy keeps the notice. This study recommends our own reader, written from the documented facts. The module docstring names the documents. If a function is copied, `NOTICE.md` gets the MIT or BSD notice of its source. The noclip project has no license, so we use it for facts only.

### 3.1 How the arcade stores a course

The facts below are from [11] and MAME. The column "Checked" says what this study measured on the set of the owner.

| Data | Where and how | Checked |
| --- | --- | --- |
| Course records | Data ROM `0x600020`, 32 bytes for each course id: 0 Beginner, 1 Expert, 2 Advanced. Six pointers: an upload list, the step table, the ground grid, the attribute block, the AI lines, the road line. | Yes |
| Road line | A closed loop of 164-byte records, one for each segment of about 8 units. Each record has 8 lane points 3 units apart: x, y, z as 32-bit floats, then pitch, heading, roll. | Yes |
| AI lines | Eight lines, one point for each segment, 28 bytes: x, y, z, a speed factor, angles, a lane, a step. Line 0 is the racing line. | Yes |
| Ground for the cars | In the data ROM of the TGP (`copro_data`). A pool of quads for each course: four corners as floats, a centre, a direction. A grid of 128 by 128 cells of 16 units points at lists of quads. The layout is the same as the Model 1 ground of Virtua Racing. | Yes |
| Surface | One byte for each ground quad in data ROM. Kind 1 is road, and the road quads come first. Kinds 2, 5, 8, 10 and 13 are other ground (their meaning is not decoded). | Counts only |
| Pit lane | Not a table: pit quads have the step flag `0x42`, the pit box `0x82`. Each course has a pit lane. | No |
| Checkpoints | A list of segments for each course: Beginner none (the lap line only), Expert 5, Advanced 2. | No |
| Picture | A grid of 16 by 16 cells of 128 units for each course. Each cell has a list of polygon ROM objects in world coordinates. An object is a strip: two start points, then records of an attribute word, a normal, and two points. Quads and triangles. Link mode 0 only moves the strip and is not drawn. | Yes |
| Colour | Each polygon has a texture header. Its last word holds a palette entry (the hue). The texels are 4-bit shades of that hue. | Yes |
| Frame | x, y, z in a left-handed frame with y up. The direction of travel is (-sin, cos) of the heading. The world is -1024 to 1023 on x and z. | No |

## 4. The three arcade courses against our limits

Measured on the set of the owner on 2026-12-02 with a study script. The documented numbers of [11] are the same.

| | Three Seven Speedway | Dinosaur Canyon | Sea-Side Street Galaxy |
| --- | --- | --- | --- |
| Road segments | 196 | 487 | 991 |
| Lap of the road centre line | 1,555 | 3,783 | 7,670 |
| Lap of AI line 0 | 1,563 | 3,798 | 7,548 |
| Figure of Sega [10] | 1,560 m | 3,888 m | 7,920 |
| Ground quads (road quads) | 1,184 (503) | 2,986 (818) | 7,239 (1,064) |
| Ground size, x by z | 678 by 389 | 832 by 1,244 | 2,029 by 1,976 |
| Heights | 0 to 19.5 | 0 to 138.9 | 0 to 60.6 |
| Picture size, x by z | 736 by 466 | 903 by 1,276 | 2,113 by 2,187 |
| Drawn picture triangles (a quad is two) | 9,822 | 24,767 | 46,263 |
| Palette entries used | 114 | 79 | 195 |
| Pit lane | Yes | Yes | Yes |
| Other | An oval | A tunnel | A road over a road, a long lap |

Our limits (`extended/vrtools/custom.py`, `docs/CUSTOM-TRACKS.md`): 14,000 triangles, 256 colours, a size of 1,900 at most, a lap of 2,100 or more, one route.

| Course | Fits? | What must change |
| --- | --- | --- |
| Three Seven Speedway | No: the lap is too short | Scale by 1.4: a lap of 2,177 and a size of 1,030 by 652. The triangles (9,822) and the colours fit. Remove the pit quads. |
| Dinosaur Canyon | No: too many triangles | Remove 44 % of the picture triangles (section 5, step 6), or raise the limit after a test. The size and the lap fit. Remove the pit quads. |
| Sea-Side Street Galaxy | No: size, triangles, long lap | Scale by about 0.86: a picture of about 1,820 by 1,880, a lap of about 6,600. Remove 70 % of the picture triangles. Test the race clock and the other drivers on a lap this long. Keep the road over the road as two grounds, as on the 32X Highland. Remove the pit quads. |

The colours fit on all three courses: one colour for each palette entry gives at most 195 colours. A colour with a shade for each polygon gives more, so the reader merges the colours to 256 at most.

## 5. How the data fits our course path

`coursekit.make_course` takes these inputs. The arcade has each of them.

| Input of `make_course` | From the arcade | Notes |
| --- | --- | --- |
| `scenery`, `colour_of`, `colours` | The polygon ROM objects of the scenery grid. A quad becomes two triangles. The colour is the palette entry of the texture header, at the mean shade of the texture. | Textures go. This is the "adaptation" the owner asked for. |
| `ground`, `tarmac` | The TGP ground quads, two triangles each. Kind 1 is tarmac. The other kinds are slow ground. | The pit quads stay out, as the pit lanes of the 32X do. |
| `line` | AI line 0, through `coursekit.round_line`. | AI line 0 is the racing line of the arcade. The road centre line is the other choice. |
| `gates` | The checkpoint segments of the arcade, 4 at most. Beginner has none, so use 0.5 of the lap. | Each gate must be 560 or more from the start line. |
| `start_height` | The road line at segment 0. | Needed on Sea-Side Street Galaxy only if its start is near the road over the road. |

`extended/vrtools/deluxe32x.py` is the model for the new reader. It has the same parts. A `load` refuses a file that it does not know. One reader gets the picture, and one gets the ground of the game with its surface types. Two more get the racing line and the checkpoints of the game. A `course_source` calls `make_course`. The Daytona ground is simpler than the 32X ground: the corners are floats in world units, not edge tests in a cell.

### 5.1 Plan for `extended/vrtools/daytona.py`

| Step | Work | Gate | Hours |
| --- | --- | --- | --- |
| 1 | `load`: read `daytona.zip`, make sure of the size and CRC32 of the 22 files that hold the program, the data, `copro_data`, the polygons and the textures. Join each pair of files into its region. | The three course records decode, with 196, 991 and 487 segments. | 2 |
| 2 | `ground`: the TGP pool and the surface bytes. Remove the pit quads (step flags). | Each point of AI line 0 is over a road quad. One route only. | 3 |
| 3 | `line` and `gates`: AI line 0 and the checkpoint segments. Find the frame: the arcade frame is left-handed, as ours is, so no mirror is expected. | Three Seven Speedway turns left on each corner. The report of `make_course` gives 0 line points off the ground. | 3 |
| 4 | `picture`: the objects of the scenery grid, as triangles. | 9,822 triangles on Three Seven Speedway, 24,767 on Dinosaur Canyon, 46,263 on Sea-Side Street Galaxy. | 4 |
| 5 | `colours`: the palette (data ROM `0x84f4ec`), the mean shade of each texture, the merge to 256 colours. | A top view of each course that the owner recognizes. 256 colours at most. | 5 |
| 6 | `adapt`: the scale of each course, and fewer triangles. First keep the picture near the road and remove small far objects. Then merge coplanar faces if still needed. | Each course passes the limits of section 4. | 5 |
| 7 | The builder: a `--daytona` option and a pack, as for the 32X ROM. Tests with a small fake set, never with game data. | The builder makes the pack. The tests pass. | 4 |
| 8 | A drive test in MAME with the autopilot: three courses, two laps each. | The other drivers keep their line. The race clock does not end the race early. | 4 |
| | **Total** | | **30** |

The owner then drives each course. A second reader for the Dreamcast disc (Desert City, National Park Speedway, Circuit Pixie, Rin Rin Rink, Mermaid Lake) is about 20 hours more. Its tables are those of the arcade. Its models are in another format (`CSn_POL.BIN`, triangle strips).

### 5.2 The first step

Step 1: `load` and the three course records. It takes about 2 hours, and it needs only the `daytona.zip` of the owner.

## 6. Open questions

1. **The triangle limit.** 14,000 is the most that a test covers (a 32X course has 9,400). Is the real limit higher? A test with 25,000 triangles answers it before step 6.
2. **The long lap of Sea-Side Street Galaxy.** The race clock of the arcade Virtua Racing is short for long laps. On the real circuits (Suzuka, 5.8 km), the race ends in lap 1 or 2. The cause: `convert.race.time_records_for` clamps each extension at `EXTENSION_MAX` (1,200). A lap of about 6,600 needs that fix, or a smaller scale.
3. **The surface kinds 2, 5, 8, 10 and 13.** Are they grass, sand, kerb, or wall? A top view with a colour for each kind answers it in step 2.
4. **The host.** Which Virtua Racing course gives its sounds and times to each Daytona course? The proposal: Bay Bridge for Three Seven Speedway, Acropolis for the other two.
5. **The other ROM sets.** The reader knows `daytona` Revision A of MAME 0.289. `daytona93` and `daytonase` have other program ROMs and other addresses [12]. Support for them is for later.
6. **Two files are not in the owner's zip:** `epr-16726.bin` (the link board program) and `epr-16488a.ic12` (the drive board). The reader does not need them. MAME needs them to run Daytona USA itself, but this plan does not run it.
7. **A Daytona USA port on the 32X engine.** In September 2026, a news site reported a fan port of Daytona USA. It uses the engine of Virtua Racing Deluxe [12]. This study could not read the article (the site refused the fetch).

## 7. Sources

All read on 2026-12-01 and 2026-12-02. Web pages and repositories were read as data only.

1. MAME 0.289, `src/mame/sega/model2.cpp` (BSD-3-Clause): https://github.com/mamedev/mame/blob/master/src/mame/sega/model2.cpp
2. Wikipedia, Daytona USA (video game): https://en.wikipedia.org/wiki/Daytona_USA_(video_game)
3. Japanese Wikipedia, Daytona USA: https://ja.wikipedia.org/wiki/デイトナUSA
4. Wikipedia, Daytona USA: Championship Circuit Edition: https://en.wikipedia.org/wiki/Daytona_USA:_Championship_Circuit_Edition
5. Japanese Wikipedia, as in 3 (the Windows ports and the 2011 release).
6. Sega Retro, Daytona USA Deluxe: https://segaretro.org/Daytona_USA_Deluxe
7. Daytona USA 2001 US manual: https://dreamcastlive.net/files/manuals/daytona_usa_manual.pdf
8. Amusement Vision, Daytona USA 2001 (archived): https://backup.segakore.fr/amusementvision/products/daytona_usa2001/Index.htm
9. Sega Arcade, Daytona Championship USA: https://segaarcade.com/game/daytona-championship-usa-dlx
10. Amusement Vision, Daytona USA (archived): https://backup.segakore.fr/amusementvision/products/daytona_usa/Index.htm
11. Daytona USA Extended (MIT): https://github.com/ppeltriaux/daytona-usa-extended, files `docs/formats/model2-course-tables.md`, `model2-tgp-ground.md`, `model2-polygon-rom.md`, `model2-textures.md`, `dreamcast-disc.md`
12. Daytona arcade recompilation (BSD-3-Clause): https://github.com/alphanu1/daytona-arcade-recomp. The 32X port report came from a search result for Time Extension, not read.
13. Sega Model 2 3D Explorer (no license): https://github.com/biggestsonicfan/noclip
14. Saturn Daytona USA disassembly (Unlicense): https://github.com/AJBats/saturn-daytona-usa-re
15. Saturn Circuit Edition work (Unlicense): https://github.com/AJBats/saturn-daytona-cce-re and https://github.com/AJBats/daytona-cce95
16. Daytona USA Deluxe PC fix (MIT): https://github.com/framerateuk/daytonausadeluxe-pc-fix
17. Daytona USA XBLA recompilation (BSD-3-Clause): https://github.com/springah/daytona_recomp
