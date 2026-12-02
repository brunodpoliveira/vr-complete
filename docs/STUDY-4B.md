# Study: names and standings (batch 4b)

This study is for batch 4b of `docs/ROADMAP.md`. It covers these reports:

| Report | What the project owner asked |
| --- | --- |
| 7 | The standings in the race, in place of the lap times and in front of the course map. Each driver has a name of three letters. The leader shows the total race time. Each other driver shows the gap to the leader. |
| 7.1 | A "battle for [position]" line when the player comes near another car, with the gap in seconds and an arrow up or down. Example: "^0.576". |
| 2.4 | The standings after a race of a cup: who went up or down, and the RELODY scores. |
| 2.5 | The standings at the end of a cup, and a victory scene when the player is in the top three. |
| 3 | The RELODY notes as a part of the game screen, not a separate notice. |

The project owner asked for the study on 2026-12-01. No code of the game changes in this study. The only code change is a study log in the drive test.

## 1. What the game gives

### 1.1 The order of the cars (measured)

The rank sort of the game is the code at FEA597. It sorts the 16 car records on each frame. A drive test with the new log `VR_LOG_STANDINGS=30` (Big Forest, two laps with the autopilot) shows these fields of a car record (400D00 + 280 x car):

| Field | What | How it is known |
| --- | --- | --- |
| +A6 (16 bits) | The road point in the lap: 0 at the lap line, 337 at most on Big Forest. It goes back to 0 at the lap line. | Read in FEA5ED, measured |
| +70 (8 bits) | The lap count: FF before the car crosses the lap line for the first time, then 0, 1, 2. The second sort (FEA6E8) uses it. | Read, measured |
| +123 (8 bits) | The place in the race, 0 the first. The sort uses it when two cars have the same road point. | Known (M8), read |
| +198 (32 bits) | The record of the car in front. The leader's value is the last car. | Read in FEA64F, measured |
| +19C (32 bits) | The record of the car behind. | Read, measured |

So the progress of a car is (+70 + 1) x (road points of a lap) + +A6. The host can read it on each frame with no change to the game.

### 1.2 The clock of the race (measured)

A race of one lap took 3,630 race frames, and the game showed a total time of 0'56"71. So the game counts 64 frames for each second of its clock. The gaps must use the same 64 frames a second, or they do not agree with the times of the game.

### 1.3 The gap in seconds (a design, not built)

The host keeps a table: for each lap and road point, the race frame where the first car reached it. The gap of a car to the leader is then the current race frame minus the frame where the leader reached the same lap and road point.

- On Big Forest one road point is about 9 frames, or 0.14 seconds. This step is good for the standings, which show tenths.
- The battle line (7.1) shows thousandths. For it, the host uses the distance between the two cars along the road, divided by the speed of the car behind. The positions (+1E, +26) and the speed (+14) are known fields.
- The total time of the leader is the race frames divided by 64.

### 1.4 The text layer of the game (measured)

The race screen is tile map 0 of the tile chip. The drive test can now dump it (`VR_DUMP_TILES=N` and `VR_DUMP_DIR`). The tile layer is in front of the 3D picture, so text in it is in front of the course map.

- The lap time box is at tile rows 1 to 6, columns 44 to 58. The course map is a 3D object under it, at about columns 54 to 60 and rows 6 to 29.
- The game has an 8 x 8 font in which the tile code is the ASCII code. The word is 8000 plus the code. The space (8020) fills the empty parts of map 0. The small "TOTAL TIME" line after the finish uses this font.
- The lap time box uses a font of two tiles in height: the word 81A0 + 2 x n is the digit n, 818E is the minute mark, and 8184 is the seconds mark. The same sheet holds letters of this height.
- The ranking screen of the game (map 1) shows names of three letters in yellow boxes, places as "7th", and times. So the game has all the glyphs of a standings table.
- The colour of a glyph comes from its tile word, and the colour bits share the bits of the code. So each colour of a font is a separate copy in the character RAM. The game has some copies (white, yellow, red, green, blue). For a new colour, the host can write a glyph into a free part of the character RAM. The Virtua Fighter part of this program does this for its icons (`src/games/vf/gameplay.cpp`).
- The Virtua Fighter part also writes names into the tile map on each frame (`random_fighter_hud`). The same method works here: at the end of each frame, the host writes the words that differ.

### 1.5 The screens after a race (measured)

A race of one lap with the log `VR_LOG_PHASES=1` and the new dump `VR_DUMP_PHASES=1`:

| Phase | Time | What the text layer shows |
| --- | --- | --- |
| 19, then 1A | 386 frames (6 seconds) | The race screen, with the total time in small letters |
| 15, 16, 1B, then 1C | 450 frames (7 seconds) | "RESULT 13th", the total time and the best lap. Rows 22 to 39 are empty. |
| 1D, then 1E | 1,538 frames (24 seconds) | "CONGRATULATIONS!", the total time, and the name entry with "Your Ranking is 1st". Only a time in the ranking table gives this screen. |
| 02, 03 | | The demo |

The text layer shows no victory scene in a race that the player does not win.

### 1.5.1 The win scene (measured 2026-12-01, after question 5)

The project owner said that the scene shows only when the player finishes first. A race of two laps with slow rivals (`VR_TEST_RIVALS=0.4`) and the new picture dump (`VR_SHOT_AFTER=40`, the drive test now draws when it is set) shows this:

| Phase | Time | What the screen shows |
| --- | --- | --- |
| 19, then 1A | 386 frames | The race picture with large red letters "GOAL" |
| 1F, then 20 | 1,922 frames (30 seconds) | A 3D podium with three drivers, the "VIRTUA RACING" banner, grid girls and cameramen. The names of the staff show over it in the text layer. |
| 15, 16, 1B, then 1C | 450 frames | The RESULT screen, as in a race that the player does not win |

The code at FE4EDD chooses the phase after 1A. It reads the pointer at 501330 and tests bit 30 of the word at that address. When the bit is 1, the next phase is 1F (the podium). When the bit is 0, the next phase is 15. So the program can show the podium after the last race of a cup when the player is in the top three of the cup: it sets the bit in phase 1A. The text layer of phase 20 can then show the cup result in place of the staff names. Not measured yet: which record 501330 points at, and what else reads bit 30.

### 1.6 Names

- Today a driver is "Driver 2" to "Driver 16" (`driver_name` in `src/games/vr/championship.cpp`).
- The ranking table of the game has names of three letters (MIT, SHO, KUN, HOS, SIN, GOS and others). The program can read them from the game at run time, so no name goes into the repository.

## 2. A design for each report

### 2.1 Report 7: the standings in the race

1. On each frame of a race, read the progress of the 16 cars (1.1) and update the gap table (1.3).
2. Write a list in place of the lap time box, from row 1, columns 47 to 61. Each line has 13 characters in the 8 x 8 font, for example `12 GOS  +4.5`. The leader line has the total time: `1 SHO  1'52.3`.
3. Show the player's line in another colour, for example with the black box of the lap number (the C1xx words).
4. Write only the words that changed. Put the lap time box back when the list is off.

A full list has 16 lines (128 pixels) and covers the left part of the course map. A short list has 5 lines: the leader, the car in front, the player, the car behind, and the last car. Question 1 below asks which.

### 2.2 Report 7.1: the battle line

1. When the car in front (+198) is less than 1.5 seconds away, or the car behind (+19C) is less than 1.0 second away, show one line: `BATTLE FOR 7TH ^0.576`.
2. The arrow is up when the gap became smaller in the last second, and down when it became larger.
3. Put the line at a fixed place, for example row 9 under the time. Show it while the battle lasts, and for 2 seconds after.

### 2.3 Report 3: the RELODY notes in the game

1. Add a mark of one character after each name in the standings: `!` for Hostile or Cold, `+` for Friendly or Ally, nothing for Neutral.
2. Move the note text into the game lettering at a fixed place, for example row 42 above SPEED. Keep one note for each 2 seconds, as now.
3. Add a setting with three values: notes and marks, marks only, off.

### 2.4 Report 2.4: the standings after a race of a cup

1. In phase 1C (the RESULT screen), write the cup table into the empty rows 22 to 39: the place, the name, the points, the change of place (an arrow and a number), and the RELODY word.
2. Phase 1C lasts 7 seconds. That is short for 16 lines. Two choices: hold the screen until the player presses Start, or show the table on a page of the host menu (RmlUi) after the race. Question 4 below asks which.

### 2.5 Report 2.5: the end of a cup

1. After the last race of a cup, show the final table in the same place, with the heading `CHAMPION` or the place of the player.
2. For the top three of a cup, show the podium scene of the game (1.5.1). The program sets the bit of FE4EDD in phase 1A of the last race, and writes the cup result over the staff names in phase 20.

## 3. Risks and tests

- The game can read the tile map back. The strict lockstep test must pass with the list on, to show that the game logic does not change.
- A linked race has more than one player in the 16 records. The first version shows the list only in a race of one cabinet. The championship has the same limit today (`LINKED` in `championship.cpp`).
- The 32X courses and the custom tracks have their own count of road points. The design reads the count at the lap line, so it needs no table for each course.
- The tile words of the fonts are from the arcade program. A pack that changes the character RAM can move them. The program must check the words at the race start and show no list when they differ.

## 4. Estimates

| Part | Time |
| --- | --- |
| The progress, the gap table and the names (with a test) | 0.5 day |
| Report 7, the list in the race | 1 day |
| Report 7.1, the battle line | 0.5 day |
| Report 3, the marks and the notes in the game lettering | 0.5 day |
| Report 2.4, the table after a race | 0.5 to 1 day |
| Report 2.5, the end of a cup | 0.5 to 1 day |

## 5. Questions for the project owner

1. The list in the race: all 16 drivers, or 5 lines (the leader, the car in front, you, the car behind, the last car)?
2. The names: the names of three letters from the ranking table of the game, a list that you write, or both?
3. The gaps: the gap to the leader only, as you said, or also the gap to the car in front (report 7 says "the distance in seconds to the next opponent")?
4. The table after a race: on the RESULT screen until you press Start, or on a page of the menu?
5. The victory scene: the CONGRATULATIONS screen of the game, a podium page, or a study of the 3D finish scene first?

## 6. The answers of the project owner (2026-12-01)

| Question | His answer | What the work does |
| --- | --- | --- |
| 1. The list in the race | "5 lines is cleaner" | The short list: the leader, the car in front, the player, the car behind, the last car |
| 2. The names | "it can be both" | The names of the ranking table of the game, and a list that he can write in the settings |
| 3. The gaps | "gap to leader and to car in front" | Each line shows the gap to the leader. The player's line also shows the gap to the car in front. |
| 4. The table after a race | "result screen" | The cup table goes on the RESULT screen (phase 1C), which stays until he presses Start |
| 5. The victory scene | "check the 3d finish scene first, afaik it triggers only when the player finishes first" | A study of the 3D picture after the finish, with the player in first place |
