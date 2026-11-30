# The unified pack: what the builder assumes today

A code study of 2026-11-30 for milestone M6b. A research agent read the builder (`extended/vrtools`) and listed each place that assumes 10 wheel entries, 7 new courses, banks 1 to 3, or a fixed size. This file keeps the results that the plan needs. Line numbers are from commit 2ae301c and can move.

The unified pack has 13 entries: 3 arcade courses, 7 Saturn courses and 3 PS2 courses.

## 1. The three facts that shape the plan

1. The length of the directory image depends on the entry count, the course count and the count of wheel bands. Each block after it (tile tables, race blobs, spawn lists) has its address from the end of that image. A change of one constant moves the two existing packs. So the counts must become a value of each pack.
2. Ten per-course blocks do not fit in the code area of the program ROM (inference from the sizes, see section 3).
3. The ROM set class of the builder has no region for the empty areas of the address space, no bank 4 to 7, and no longer TGP data ROM. Many writers check their address against the program ROM.

## 2. The counts

| Constant | Where | State |
| --- | --- | --- |
| `ENTRIES = 10` | `arcade/directory.py:73` | The tables use it. No routine has 10 as an immediate value. |
| `MENU = 10` | `arcade/select.py:52` | A pack can show fewer entries, not more. |
| `COURSES = 10` | `arcade/ranking.py:77` | The ranking tables and ids use it. |
| `REVERSE_ID_SHIFT = 7` | `arcade/ranking.py:143` | Fixed. With 13 normal ids, entry 3 + 7 is a normal id. It must come from the count. |
| `NEW_COURSES = 7` | `arcade/tencourse.py:312` | The block addresses use it. |
| Two tables of 10 words | `arcade/weather/screen.py:347` to `:770` | Fixed, in a fixed block at 2DF9C0. The game reads them by the menu entry with no bound. |
| `BANDS` (9 values), `WHEEL_FOR_ENTRY` (10 values) | `arcade/select.py:20-21` | `bands_for` can only make the wheel shorter. |
| Attract group of 16 bytes | `arcade/ranking.py:132`, shift at `:442` | Holds 15 ids at most. The largest group of the unified pack has 14 (inference). |

The menu entry is one byte in RAM (501940). No place keeps it in fewer than 8 bits.

## 3. Program ROM blocks for each course

- Code area: 278D70 to 28FD70, 94,208 bytes (`arcade/course.py:91`).
- Each new course takes a tile table (5,120 bytes), a race blob (1,808) and a spawn list (1,796): 8,724 bytes.
- Seven courses take 61,068 bytes. Ten take 87,240, and about 82,500 are available (inference). Ten do not fit.
- The Saturn pack has 9,428 bytes of program ROM free (measured by the upstream project).
- The PS2 pack uses the same three first slots as the first three Saturn courses.
- The colour table is the program ROM itself and cannot move (`arcade/colours.py:16-18`). Each course takes its colour words from the first free run only.

## 4. Data banks

- Banks 1 to 3 are fixed in five places through `HOST_OF_BANK` (`arcade/tencourse.py:63`), and in two checks (`arcade/directory.py:152`, `arcade/pack.py:103`).
- The bank routine of the game is general: it writes the bank number from the record.
- A host gives a converted course its race furniture, its panel frame, its grid, its time records and its music. Most of these come from the template, not from the bank.
- A course in bank 4 to 7 must carry its own backdrop. An empty bank has no original header for the fallback.
- Bank 0 holds the select panels and pictures. The Saturn pack leaves 7,536 bytes. Three more panels and pictures need about 30 KB (inference).
- The select panels also use free characters of the select screen. The count of free characters after seven panels is not known.
- The weather keeps data for each course in fixed blocks of bank 3, and one list for each entry in a block of the boot ROM that is almost full.

## 5. Battery RAM

- Only 40E000 to 40FFFF stays after power off. The free runs are 92, 144 and 68 bytes (inference).
- Three more courses need 2,040 bytes for their tables. They do not fit.
- The table addresses come from two ROM arrays of 32-bit addresses. A table can be at each address that the runtime keeps and saves.
- The unified pack needs its own mark in the battery RAM, because the reverse ids change.

## 6. Polygon ROM and TGP data

- The polygon ROM limit of 16 MB was in two checks. Since M6b stage 1 the limit is the address format (32 MB), and the part above 16 MB goes into the file `vrx-polygons.bin`.
- TGP data: the free room ends at word 80000 (`arcade/patch.py:198`). The Saturn pack leaves 7,631 words, and the three PS2 courses need about 95,000. A longer TGP data ROM is necessary. A run must show that the TGP program accepts addresses above 19 bits.
- TGP course slots: 16. The two packs use the same slots 4, 6 and 9 for different courses. Slots 10 to 15 are free.

## 7. The two packs in one pack: the collisions

| Collision | Courses |
| --- | --- |
| TGP slot 4, 6, 9 | Amazon Falls and Island, Metropolis and Mountain, Surfers Road and Beltway |
| Block index 0, 1, 2 | Alpine, Amazon Falls, Diablo Canyon against Island, Mountain, Beltway |
| Bank 1 | Island and Beltway need about 180 KB and 200 KB. The Saturn pack leaves 1,752 bytes. |
| Bank 2 | Mountain needs about 218 KB. The Saturn pack leaves 206,908 bytes. |

The two packs also have separate build paths. No path takes a Saturn plan and a PS2 plan in one pack.

## 8. Limits that a larger ROM does not remove

1. The colour table (the program ROM).
2. The free characters of the select screen.
3. The attract group size.
4. The battery RAM.
5. The TGP address reach.
6. The width of a wheel band: 19.5 units for 13 entries against 25.6 now.
7. The fixed weather blocks in bank 3, in the boot ROM and at the end of the polygon ROM.

## 9. Tests that fix the layout of today

- `tests/test_pack1_identity.py` has the sha256 of each file of the Saturn pack. The PS2 pack has no such test.
- About 20 test files have asserts on 10 entries, 7 courses, the band values or the battery RAM spans. Each needs a variant for 13 entries. The asserts for 10 must stay true for the two existing packs.

## 10. Order of work

1. Add an identity test for the PS2 pack. It is the gate for each later step.
2. Make the counts a value of each pack, with the values of today as the default. No change of the output. Gate: the two identity tests.
3. Add the new regions to the ROM set class: a program extension, banks 4 to 7, a longer TGP data ROM, each with its own file.
4. Place the per-course blocks, the reverse blocks, the pictures and the panel maps in the program extension. Take the host from the template. Give the PS2 courses the slots 10 to 12.
5. Rankings for 13 entries, with new battery RAM or tables on the host side, and a new mark.
6. The wheel for 13 entries, or the menu sets the entry.
7. The weather: its two tables, its boot ROM block, its bank 3 blocks.
8. One build path for a mixed pack, then the unified pack and the test variants.

The three largest risks:

1. Byte identity of the two existing packs during step 2.
2. The limits of section 8.
3. Data that the game reads from places that were never ROM: an empty bank has no header, address 0 means "none" in four table fields, and the boot reads complete ROMs.

## 11. Where the program has room (read on 2026-11-30 for step 4)

These facts come from `src/machine/model1.cpp` and `src/machine/model1_tgp_lle.cpp`. They show where the new regions can go.

- The V60 addresses 000000 to 0FFFFF (the board calls it ROMA) are empty on the board. The program reads them from the same region as the program ROM. This 1 MB is the candidate for the program extension. Address 0 means "none" in four table fields, so the extension must not start at 0.
- The bank register has 3 bits. The program maps bank N to the region offset 1000000 + 100000 x N. Banks 4 to 7 need only a longer region and their files.
- The TGP reads its data ROM through a 32-bit base register, and the program masks the address with the size of the region. A data ROM of 4 MB gives an address of 20 bits. Not known: if the TGP program of the game keeps each bit of a longer address.
- The start-up recompiler reads code from the program ROM region. Code in the extension needs its addresses in the pack map (`assets/games/vr/vr_pack_map.txt`).

## 12. What the experiments of step 4 showed (2026-11-30)

| Question | Answer |
| --- | --- |
| Does the TGP program accept a data address above 19 bits? | Yes. The collision of the three PS2 courses works from word 80000 and up. A TGP data ROM of 4 MB has 524,288 free words. |
| Can the per-course blocks go out of the code area? | Yes. They work at 300000, the second megabyte of the program ROM. The game reads them through 32-bit addresses. |
| Can a course be in a bank above 3? | Yes, when the new bank starts as a copy of an original bank (4 from 1, 5 from 2, 6 from 3, 7 from 1). The course finds the backdrop and the other host data at the same addresses. |
| Does the weather work for a course in a new bank? | The rain races run and give the same car records. No person looked at the rain picture yet. |

Limits from section 8 that stay: the colour table, the free characters of the select screen, the attract group size, the battery RAM, the wheel band width, and the fixed weather blocks.

The address 000000 to 0FFFFF (section 11) is not necessary now. The program ROM extension is at 300000, so an address in it keeps the rule "address minus 200000 is the offset in the program ROM".
