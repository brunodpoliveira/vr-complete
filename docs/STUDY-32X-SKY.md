# Study: the 32X sky of Highland and Sand Park (M13)

This study is for the open item of M13 in `docs/ROADMAP.md`: "the program does not read the 32X sky". The project owner asked on 2026-12-08: find how we can read the 32X sky for Highland and Sand Park only, and test if its resolution is good enough in this program.

No game data is in this document: only addresses, sizes and counts. The tools and the pictures are outside the repository, because the pictures come from the ROM: `/home/pc/vr-sets/tools/sky32x/` and `/home/pc/vr-sets/logs/sky32x/`.

## 1. The answer

- **The sky is readable.** The 32X game draws it on plane B of the Mega Drive VDP. The ROM has it as compressed tiles, a compressed name table and a palette. A reader of about 150 lines decodes it with no emulator. The decoded picture is equal, pixel for pixel, to plane B in the VRAM of a race on Highland and on Sand Park.
- **The data of the two courses is the same in the Japan ROM and the USA ROM.** Only its place in the ROM differs.
- **The size:** 1024 by 224 pixels for a full turn. The sky and the far land are rows 0 to 95. The colours: 29 on Highland, 27 on Sand Park, from the 512 colours of the Mega Drive. The art has much checkerboard dither.
- **The resolution:** 1024 pixels for 360 degrees, 2.8 pixels for one degree. The band of the arcade needs 2048 pixels for 360 degrees. So the sky gets 2 times larger across. The Saturn backdrops have 1280 pixels (1.6 times larger), and the PS2 skies 512 pixels (4 times larger). Thus the 32X sky is between the two, and the program already shows the PS2 skies.
- **Verdict: adequate with a filter.** Blend the dither first (the filter of the 32X renderer VirtuaRacingDeluxeEnhanced), then enlarge with blends, as the builder and the runtime do now. With no dither blend, the checkerboards show at a render scale of 2 and more. The art stays pixel art: its edges are soft steps, not the smooth art of the Saturn.
- **The in-game test passed:** an Arcade and 32X set with the two skies (`/home/pc/vr-sets/m6/sky32x-a32x`, 8.5 minutes to build) shows them in the race, at scale 3 in 16:9 and at 1x (section 7). The race is the same as before.
- **An implementation** needs 6 to 10 hours more: tests, pack versions, and a check of the room in the banks of the unified pack (section 8).

## 2. What the program shows now

- `deluxe32x.course_source` makes a 32X course in the shape of a PS2 course (`coursekit.make_course`). Its sky is a plain blue gradient: `sky0a` and `sky0b` are the same picture of 256 by 256 (`coursekit.py`, `sky=`).
- The PS2 course path makes a Saturn-shaped panorama from the two halves (`convert.ps2course.panorama`, 1280 by 256, 256 colours) and a smooth copy (`panorama_rgb`, 2560 by 512).
- `arcade.ps2entry` converts it to the arcade's tiles (`tencourse.backdrop_for`, `convert.backdrop.convert_panorama`) and to one picture (`tencourse.backdrop_picture`, `convert.backdrop.picture`).
- Report 20: the builder writes the picture as `backdrops/<SHA-1 of the tile map>.png` beside the set (`tencourse.write_backdrops`). The runtime draws it in place of the tile layer above 1x and in widescreen (`src/host/backgrounds.h`, `src/machine/model1_sky.cpp`). It finds the place of the picture from the columns of the tile map that occur only one time. A plain gradient has no such column, so today the two 32X courses show their tiles. Both courses share one picture (the same tile map), as the Arcade and 32X set `cockpit3-arcade32x` shows (one file in `backdrops/`).

### 2.1 The band of the arcade

| Item | Value | Source |
| --- | --- | --- |
| Width | 2048 pixels for 360 degrees: 5.7 pixels for one degree | `convert.backdrop.ARCADE_WIDTH` |
| Height | 192 rows (24 tile rows) | `BAND_ROWS` |
| Horizon | about band row 124 | `tencourse.BACKDROP_TOP_ROW`, comment |
| Scroll | the screen's left edge shows column heading / 32, it grows when the car turns right | `tencourse.column_offset_for` |
| Above the band | one flat colour (layer 3); the band fades in from it over 48 rows | `TOP_FADE` |
| The screen | 496 by 384 at 1x: 87 degrees of the band. 16:9: 662 pixels (83 more on each side), 116 degrees | `model1::set_aspect` |
| The picture | 2048 by 192, made by the builder with blends; the runtime enlarges it with blends to the render scale (2048 s by 192 s) | `model1::scale_sky_px`, `TAPS_AREA` |

At render scale 3 (about 1080 lines), the screen has 17 pixels for one degree.

| Source | Pixels for 360 degrees | Larger across to the band | Larger across at scale 3 |
| --- | --- | --- | --- |
| Arcade tiles | 2048 | 1 | 3 |
| Saturn backdrop | 1280 | 1.6 | 4.8 |
| **32X sky** | **1024** | **2** | **6** |
| PS2 sky (two halves of 256) | 512 | 4 | 12 |

## 3. Where the ROM keeps the sky

The race start of the 68000 program loads plane B (USA 0xD26E, Japan 0xD91C; the public disassembly calls it `vdp_dma_config_and_display_init`). For the course index c (RAM word FFC8A0 = 4 c, FFC89C = c):

1. The tiles: the low byte of longword c of the course table gives a job. The job table gives a 68000 address in the bank window 0x900000 (bank 1, ROM 0x100000 on) and the RAM address FF1000. The data has the Kosinski format of Sega (the LZSS routine at USA 0x13B4). The program sends it by DMA to VRAM 0x0220, tile 17 on.
2. The name table: the low byte of longword 6 + c of the course table gives a job. The job table gives the 68000 address, the RAM address FF1000 and the base 0x0011. The data has the Enigma format of Sega (USA 0x1236). The base is added to each value, also to each inline value. The output is 128 by 36 words. The first 28 rows go by DMA to VRAM 0xC000, plane B.
3. The palette: four lines of 16 colours at 0x3B1DC + 0x80 c. Plane B uses lines 0 to 2. Colour 0 is transparent, and the background colour (CRAM 0, black) shows there.

| Table | Japan ROM | USA ROM |
| --- | --- | --- |
| Course table (tile jobs, then name table jobs) | DAAA | D3FC |
| Tile jobs (8 bytes each, job 1 first) | 1742 | 1610 |
| Name table jobs (10 bytes each, job 1 first) | 16B8 | 1586 |
| Palettes (0x80 bytes for each course) | 3B1DC | 3B1DC |

| Course | Tile job | Tiles in ROM | Bytes in ROM, out | Name job | Name table in ROM | Palette |
| --- | --- | --- | --- | --- | --- | --- |
| Highland, Japan | 5 | 10D30A to 10F583 | 8,825, 16,032 (501 tiles) | 4 | 102B60 to 10422F | 3B35C |
| Highland, USA | 5 | 10C30E to 10E587 | 8,825, 16,032 | 4 | 1023A4 to 103A73 | 3B35C |
| Sand Park, Japan | 4 | 10A92A to 10D303 | 10,713, 14,752 (461 tiles) | 7 | 1017E6 to 102B5F | 3B3DC |
| Sand Park, USA | 4 | 10992E to 10C307 | 10,713, 14,752 | 7 | 10102A to 1023A3 | 3B3DC |

The other jobs are the skies of Big Forest (tiles 1), Bay Bridge (tiles 2, name table 5) and Acropolis (tiles 3, name table 6). The Bay Bridge tiles are not the same in the two ROMs (9,605 and 7,492 bytes): this is the new Bay Bridge sky of the Japan ROM. This study does not use them.

The scroll: the program writes the heading >> 6 to the horizontal scroll of plane B (USA 0x9040 and 0x9064, from the camera's heading). The 10-bit scroll and the 1024 pixels of the plane wrap together. Thus 1024 pixels are one full turn. A trace confirms it: the scroll is 0 on the grid of both courses, and it goes down when the car turns right, so the column at the screen's middle goes up. The arcade also has the larger column to the right. Thus the picture is not mirrored.

How it was found: a headless PicoDrive trace of the USA ROM (`vrdetrace` of VirtuaRacingDeluxeEnhanced, built in `/home/pc/vr-sets/tools/sky32x/vrde`) dumped the VDP at a race start on each course. The VDP registers gave plane B: name table 0xC000, 128 by 32 cells, one scroll for the whole screen. Then the disassembly gave the loader, and the decoders were checked against the VRAM.

## 4. The decoded skies

Tool: `/home/pc/vr-sets/tools/sky32x/sky32x.py ROM OUTDIR`. Pictures: `/home/pc/vr-sets/logs/sky32x/decoded/`.

| Item | Highland | Sand Park |
| --- | --- | --- |
| Plane B as the race shows it | 1024 by 224 | 1024 by 224 |
| Distinct tiles | 501 | 461 |
| Colours, all rows | 29 | 27 |
| Colours, rows 0 to 95 | 24 | 27 |
| Top of the land (first row of land in a column: lowest, 10th percentile, median) | 6, 18, 36 | 1, 20, 52 |
| Far land strip | rows 88 to 95 (a lake and grass) | rows 80 to 95 (sand and bushes) |
| Ground texture (the 3D ground covers it) | rows 96 to 223 | rows 96 to 223 |
| On the 32X screen | plane row = screen line - 8; the 3D view starts at line 16, so about 88 rows of sky and land show above the horizon | the same |
| Japan and USA | the same pixels | the same pixels |

## 5. The placement in the band

The width is fixed: 2 band pixels for one 32X pixel. The height is a choice:

- If the height keeps the shape that the 32X player sees (the 32X pixel is 0.93 as wide as high, the arcade pixel 1.03), each 32X row becomes 2.2 band rows. Then the land above the far strip needs about 190 band rows, and the band has 124 above its horizon. The tops of the mountains go out of the band.
- The study first used 1.45 band rows for one 32X row (the Saturn backdrops use 1.46), with plane row 88 at band row 124. Then plane rows 0 to 7 go into the band's first tile row, which has one flat colour, and the top of the tall rock of Sand Park (from plane row 1, columns 487 to 515) goes away.
- **The choice of the project owner (2026-12-08): fit all the land.** Plane row 1 goes to band row 8, under the flat tile row, and plane row 88 stays at band row 124: 116 / 87 = 1.33 band rows for one 32X row (`deluxe32x_sky.V_SCALE`). The far land strip goes just below the horizon. The mountains are about 39 % lower than on the 32X screen.
- The band's top fade (48 rows) would fade the mountain tops into the flat colour. The 32X skies have the flat colour in their first row, so the study uses no fade: only the first tile row has the flat colour, as before.
- The column at the middle of the 32X screen at the start (160) goes to the Saturn-shaped column 160. That is where `column_offset_for` puts the middle of the screen when the camera faces the start.

## 6. The resolution test

Tool: `/home/pc/vr-sets/tools/sky32x/compare.py`. Pictures in `/home/pc/vr-sets/logs/sky32x/compare/`:

| File | What it shows |
| --- | --- |
| `band-<course>-nearest.png`, `-blend.png`, `-undither-blend.png` | the band at 1x (2048 by 192), by the nearest pixel, by blends, and with the dither blended first |
| `view16x9-scale3-<course>.png` | a 16:9 view (662 by 192 band pixels) enlarged 3 times as the runtime does: the three 32X forms, then the Saturn Amazon Falls band and the PS2 Island band of report 20 |
| `detail-scale3-<course>.png` | a part of 700 by 300 of each, pixel for pixel |
| `builder-band-<course>.png` | the band picture that the changed builder makes (section 7) |
| `<course>-planeB-undithered.png` | the 32X sky with its dither blended |

Results:

- **Nearest pixel:** blocks of 2 by 1.45, and at scale 3 blocks of 6 by 4. The checkerboard dither shows as a grid. Not adequate.
- **Blends with no dither filter:** the blocks go, but the dither shows as a fine grid in the sky gradients and on the snow. Adequate at 1x, weak at scale 2 and more.
- **Dither blend, then blends:** the gradients of the sky are smooth, the snow and the rocks keep their shape. The edges of the mountains are soft steps. At scale 3 the picture is as soft as the Saturn backdrop, and sharper than the PS2 sky across. **Adequate.**
- The colours: the band picture has 26,000 to 34,000 colours after the blends, so the 3-bit colour steps of the Mega Drive do not show as bands.
- The tiles at 1x: the converter makes 2,359 tiles (Highland) and 1,889 tiles (Sand Park) in 32 palettes, under `MAX_TILES` 2,600. The mean error is 2.7 (of 31), as for the Saturn backdrops. 1x shows the tiles, as for the other converted courses.

## 7. The in-game test

The builder change of this study is in the worktree `/home/pc/vr-sets/wt-sky32x` (branch `vr-sky32x`, not committed):

| File | Change |
| --- | --- |
| `extended/vrtools/deluxe32x_sky.py` (new) | `kosinski`, `enigma`, `plane` (the reader), `undither` (the dither blend), `saturn_shaped` and `saturn_panorama` (the placement of section 5) |
| `extended/vrtools/deluxe32x.py` | `course_source` puts the sky with its dither blended on the course (`course.deluxe_sky`) |
| `extended/vrtools/convert/ps2course.py` | `panorama` and `panorama_rgb` use `deluxe_sky` when the course has it. New: `top_fade` (0 for a 32X sky) |
| `extended/vrtools/convert/backdrop.py` | `_top_fade`, `picture` and `convert_panorama` take the fade as a parameter (default 48, as before) |
| `extended/vrtools/arcade/tencourse.py` | `backdrop_for` and `backdrop_picture` pass the fade |
| `extended/vrtools/arcade/ps2entry.py` | passes the fade of the course |

The test set: the Arcade and 32X set from the Japan ROM, `/home/pc/vr-sets/m6/sky32x-a32x` (`/home/pc/vr-sets/tools/sky32x/build-a32x.sh`, a capped unit under the heavy lock, 8.5 minutes with `VR_BUILD_JOBS=2`). The build passed. It wrote two backdrop pictures (before: one, shared by the two courses).

| Item | Gradient (before) | Highland | Sand Park |
| --- | --- | --- | --- |
| Tiles of the band | 20 | 2,359 | 1,889 |
| Panorama blob in the bank | 14,328 bytes | 89,272 bytes | 74,268 bytes |

The pictures: the test driver of the program (`vr_course_choice_test`, `--autopilot`, `VR_SHOT_RACE`) at render scale 3 in 16:9, and at 1x in 4:3 (`/home/pc/vr-sets/tools/sky32x/shots.sh`). Folder: `/home/pc/vr-sets/logs/sky32x/ingame/`.

| Folder or file | What it shows |
| --- | --- |
| `after-highland-s3w/`, `after-sandpark-s3w/` | race frames 60, 400, 800 and 1200 with the 32X sky, scale 3, 16:9 |
| `before-highland-s3w/`, `before-sandpark-s3w/` | race frames 400 and 800 on the earlier set `cockpit3-arcade32x` (the gradient) |
| `after-highland-s1/` | 1x, 4:3: the tiles of the band |
| `highland-before-after.png`, `sandpark-before-after.png` | race frame 800: before, after at scale 3, and (Highland) after at 1x |

Results:

- The runtime finds the place of the two pictures and draws them above 1x (the smooth picture in the shots at scale 3). At 1x it draws the tiles, as on the other converted courses.
- The sky turns with the course in the right direction. On Highland the snow mountains and the green hills meet the 3D ground. On Sand Park the rocks stand on the horizon of the sand.
- The flat colour above the band is the first row of the 32X sky, so the top of the screen shows no line.
- The autopilot drives the same race before and after (the same place, speed and position in the pictures of race frame 800): the sky does not change the game.
- Not checked: the direction of the sky against the 32X game in each place of the lap (only the start column is matched), rain and fades on these two skies, the Saturn-shaped placement in the unified pack and the custom pack.

## 8. What an implementation needs

1. Keep the reader `deluxe32x_sky.py` and the changes of section 7. The height is decided: 1.33, all the land fits (section 5). The dither blend stays.
2. Unit tests: the decoders on a small made-up stream, and with the ROM (skipped with no ROM): the plane is 1024 by 224, the tile and name table jobs end at their next job, and the two ROMs give the same pixels. Run the backdrop tests again (`tests/test_convert_backdrop.py` and the others). This study did not run them: on 2026-12-08 at 17:05 a unified pack build of another session held the heavy lock.
3. The pack versions: `ARCADE32X_VERSION`, `UNIFIED_VERSION`, and `CUSTOM_VERSION` if the custom pack has the two courses (`src/host/main.cpp`), so that the program builds these packs again.
4. The risk: the room in the banks. The two blobs grow by 75 KB and 60 KB. The Arcade and 32X set has the room (banks 4 and 5). The unified pack has Highland in bank 5 with Mountain and Sand Park in bank 7 under the second room of the storm data (`carrier.COURSE_DATA_MORE`). Build the unified pack (55 minutes) to check. If a bank is short, a smaller tile budget for these two courses (`MAX_TILES`) makes the blob smaller, because the runtime draws the picture above 1x.
5. The pack tests of M13 (`m13-tests.sh`): the pack test, the car hashes and the strict lockstep test. The sky must not change them.
6. Pack the builder again (`tools/vr/builder/package.sh`), and the drive of the project owner on the two courses.

Estimate: 6 to 10 hours, with the unified pack build and its tests. The reader itself is done.

Other options, if the project owner does not like the pixel art:

- Option B: the backdrop of an arcade course (Bay Bridge or Acropolis), recoloured. A recolour cannot give the snow mountains of Highland or the red rocks of Sand Park, and the same art then shows on two courses. Not recommended: the 32X sky is better.
- Option C: a stronger filter for pixel art (xBR or ScaleFX, 2 times, before the band). It makes the edges of the mountains smooth. It adds code to the builder (no library for it in the packed builder). Possible later, on the same reader.

## 9. The implementation (2026-12-08)

The project owner chose to fit all the land (section 5). The implementation is the reader of section 7 with these results:

| Item | Result |
| --- | --- |
| Height | 1.33 band rows for one 32X row (`deluxe32x_sky.V_SCALE`): plane row 1 at band row 8, plane row 88 at band row 124 |
| Unit tests | `extended/tests/test_deluxe32x_sky.py`: the two decoders on made-up streams, the dither blend, the placement, and the two ROMs (with `VR_32X_DIR`). They pass with the backdrop tests: 28 passed, 5 skipped (the skips are in the older backdrop files) |
| Pack versions | unified 29, arcade32x 10 (`src/host/main.cpp`). The custom pack and the Saturn pack do not have the two courses |
| Unified pack | Built in 72 minutes, exit 0: the two larger skies fit in banks 5 and 7. 12 backdrop pictures (11 before: the two courses shared one) |
| The race | Against unified 28: the laps of the test driver are equal frame for frame on both courses (Highland 3316, 2890, 2692; Sand Park 4826, 4094). The strict lockstep test passes on both. The car hashes differ on Highland, Sand Park and Mountain reverse in rain (bank 5 and 7) in one word only: +0xDC of each car record, an address in the course data, 0x11F40 bytes higher on each car. The course data after the larger sky moved. The speeds, the road cells and the top speeds are equal |
| Pictures | `/home/pc/vr-sets/logs/sky32x/ingame/impl-highland-s3w/` and `impl-sandpark-s3w/`, scale 3, 16:9 |
| Drive folder | `/home/pc/vr-sets/m6/data-sky32x` (a copy of the play folder with the unified pack 29) |

## 10. The shape of the 32X screen (2026-12-25, GitHub issue 9)

A player showed that the two backgrounds are too wide and too low. The project owner then chose the shape of the 32X screen in place of "fit all the land" (section 5). The picture beside the set does not need to fit the band, because the program draws it and not the tiles.

| Item | Result |
| --- | --- |
| Size of one 32X pixel before (16:9) | 1.72 times as wide and 0.78 times as high as on the 32X screen |
| Size now | 1.29 times as wide and 1.28 times as high, in 16:9 and in 4:3 |
| The picture | `deluxe32x_sky.tall_picture`: 2048 by 264, 2.2 rows for one 32X row (`SHAPE_SCALE`), 72 rows above the band (`ROWS_ABOVE`), the horizon at band row 124 |
| The program | `model1::add_sky` counts the rows above the band (`sky_art::above`). Such a picture is not stretched in 16:9. All other pictures are drawn as before |
| The start of a scene | The program needs about 13 frames to enlarge a picture. Before, it drew the tiles in that time, and they have the old height. Now it draws the small picture itself (`sky_small`) |
| The tiles | Not changed (`V_SCALE` 1.33). The program draws them only when the set has no pictures |
| The replay | The viewer of a replay is a second machine, and it had no pictures: a replay showed the tiles at each render scale. Now it takes the pictures of the race (`model1::take_pack_skies`), for all converted courses |
| 1x in 4:3 | The program copied the tiles directly in this mode. Now a picture with rows above the band is drawn there too (`has_tall_sky`) |
| The set | The game program of the 32X set is identical to that of version 22. Only the two pictures differ |
| Set versions | unified 43, arcade32x 23 |
