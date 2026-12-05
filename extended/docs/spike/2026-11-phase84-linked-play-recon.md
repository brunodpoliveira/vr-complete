# Phase 84 recon: linked ("twin") play, the course vote, and what a direction / weather vote would need

Recon only: no product code changed. Scripts are throwaway, under `spike/p84/` on branch `phase84-linked-recon`. Scratch output
(logs, snapshots, RAM dumps: never committed) is under `out/p84/` of the main checkout. ROM: the original `vr` set (`$VR_ROMDIR`)
first, then main's game code (`out/p35play2`). MAME 0.289, headless, at most two instances at a time (one linked pair).

Why: Pascal, 18 Nov: "Ok after this I want you to make the weather twin compatible like the stage select where player choose and
vote for what they want"; asked whether the direction (NORMAL or REVERSE) should be chosen and voted the same way or only the
weather: "Yes same". (`docs/follow-ups.md`, "linked (twin) play".)

Marks: **[O]** observed in a run (log named), **[R]** read in the code (address named), **[I]** inferred, **[?]** not established.

## Summary

- **What linked play does at the course select [O].** Each cabinet picks with its own wheel on its own screen, and never sees the
  other's pick. After its gas press (or its countdown) it shows WAITING FOR CHALLENGERS. When every player in the group has locked,
  both show COURSE IS SELECTED! READY TO GO! with the winner highlighted, and both race it. The winner is a **majority of the
  locked picks, and a tie goes to the easier course: Big Forest beats Bay Bridge, and Bay Bridge beats Acropolis**. The tie
  break is a fixed priority byte under each course's count, not the master's pick. So with two cabinets, any disagreement is
  settled by that priority. Which cabinet tallies (the "leader") is not the master: it is the first cabinet to enter the
  select. A cabinet that coins during the select joins that group and takes over its remaining time. A cabinet that coins
  during the race starts a group of its own and races alone.
- **Can two patched cabinets race a converted course today? No [O].** On main's build the linked select shows the ten-course row
  and both cabinets agree. But only the pick's *template* (Bay Bridge / Acropolis / Big Forest data index) travels and is voted.
  Then 0xfe3f66 sets the menu entry from that template, so the race is always an **original**: both picking Metropolis raced
  Acropolis, and Metropolis against Alpine raced Big Forest. The COURSE IS SELECTED screen also highlights the wrong slot, with
  broken palettes. Before a linked direction or weather vote is possible, the menu entry itself must travel and be settled.
- **The recipe in five lines** (`spike/p84/linked.py` does all of it):
  1. A first headless boot of the set makes `nvram/vr/ioboard_eeprom`. The operator settings live in the I/O board EEPROM,
     copied to 0x40dc80.. at boot.
  2. Per instance, set EEPROM byte +0x0c (LINK ID: 1 MASTER, 2 SLAVE; file byte 0x0d, the words are big-endian). Then rewrite
     the CRC-16 at +0x08, computed with the boot's table at 0xfd24c0 over the 0x77 bytes from +0x0a.
  3. Instance k runs the harness's `mame vr ... -video none -sound none -window -nothrottle` plus
     `-comm_localhost 127.0.0.1 -comm_localport B+k -comm_remotehost 127.0.0.1 -comm_remoteport B+(k+1)%N -comm_framesync`
     (a ring).
  4. Both pass NETWORK CHECKING by themselves within about 4 s of both being up. The master's EEPROM says MASTER, every other
     says SLAVE.
  5. Schedule inputs from the frame the link came up (comm byte 0 reads 1), not from boot: before that the instances run free.
  With that, the pair repeats run to run (the mode timeline, the vote, the slave's RAM). The master's own car differs in float
  low bits.
- **The options** (detail in Q5):

  | | what the players see | what must travel | new V60 code | main risks |
  |---|---|---|---|---|
  | **A. One round, three fields.** Each cabinet goes through course, then COURSE DIRECTION, then COURSE WEATHER at its own pace, as in one-cabinet play. The leader tallies the three fields at the end. | Its own three screens, then WAITING FOR CHALLENGERS, then one result screen naming course, direction and weather | Per cabinet: menu entry, direction, weather and a "done" phase (4 bytes in the frame's unused run +0xc8..+0x100). From the leader: the three results (3 bytes) | Entry tally (10 counts), two 2-way tallies, hook the follower path at 0xfe3f66 / 0xfe1962, lift `dirlock`'s and the storm switch's linked tests, the result screen. Order of 0.6-1 KB [I] | The shared countdown covers three screens. Late joiners land mid-sequence. A tie rule is needed for two cabinets |
  | **B. Three rounds.** Course vote as today (entry widened). Then a direction vote on COURSE DIRECTION shown on all cabinets, then a weather vote, each settled before the next screen | The same screen on all cabinets, each round with its own countdown, WAITING and result | As A, plus a round number from the leader | The same tallies, plus two more passes through a leader/follower state machine like mode 0x10's sub-states 1-5. The largest, about 1-1.5 KB [I] | Longest pre-race (up to two more countdowns). The most new sync states to get wrong |
  | **C. The leader decides.** Each cabinet still shows the screens, but only the leader's choice counts | Its own choice, then the leader's result | The leader's 3 bytes | The smallest: copy the leader's bytes, about 0.3 KB [I] | Not a vote. Pascal asked for "vote for what they want" |

  The menu entry has to travel in all three (see above). In all three, a cabinet without the patch must never receive a vote
  value above 2 in +0x10a, because the original tally indexes a three-entry table with it (Q5).
- **Open questions for Pascal:**
  1. Two players who disagree on direction or weather. The game's own rule for courses is "the easier wins" (a fixed
     priority). Should a tie be NORMAL / DRY, REVERSE / RAIN, or a coin flip the leader makes?
  2. One vote round for all three choices (A), or a round per screen (B)?
  3. How long may the pre-race last? Today one 20-s countdown is shared by the group.
  4. With the vote fixed to carry the converted course, should the course tie break stay "easier wins" over ten courses, and
     in what order?
  5. Mixing with an unpatched cabinet: refuse to link, or fall back to an original, normal and dry race?

## Q1. Running two (or more) linked instances

**MAME's comm emulation [R]** (`build/mame/src/mame/sega/m1comm.cpp`, `m1comm.h` of the 0.289 tag):
- `M1COMM_SIMULATION` is defined: the board's Z80 and its EPR-15112 firmware are **not** run. A high-level simulation in
  `comm_tick()` runs once a video frame, from the vblank interrupt at scanline 384 (`model1.cpp` 0x951).
- The V60 sees 4 KB of shared memory at 0xb00000..0xb00fff, plus `cn` at 0xb01000 (board enable) and `fg` at 0xb01002.
- The links are TCP. `-comm_localhost:localport` is a listening socket (it accepts one connection), and
  `-comm_remotehost:remoteport` is the outgoing one (it reconnects each frame until the peer listens). So the topology is a
  **ring**: each node receives from its predecessor and sends to its successor. Two instances point at each other.
  N instances: node k listens on B+k and connects to B+(k+1) mod N.
- The game's role byte (share +1, from LINK ID) decides the node type: 1 master, 2 slave, 0 relay ("LIVE": forwards and
  sends nothing).
- Link-up: about 0xe8 frames (4 s) after both sockets are up, the master sends a 0xff token round the ring. Each slave
  takes the next id. The master then sends 0xfe with the count. After that, share +0 = 1, +2 = own id (master 1, slaves
  2..), and +3 = count.
- Each frame, a node whose ready byte (+4) is set sends its 0x1c4-byte frame (share 0x10..0x1d3). Every node stores node
  k's frame at 0x10 + k × 0x1c4. The table at 0xfe1ae2 gives the game's slot addresses, for up to 8 nodes: 0xb001d4,
  0xb00398, 0xb0055c, ...
- The master also sends share bytes 0x06..0x0f (type 0xfd) to every slave, and a vsync token (0xfc).
- **`-comm_framesync`**: a node blocks in its frame until a vsync token arrives (the master waits for its own token back
  round the ring). This locks the instances frame by frame. Without it, they run free: `out/p84/nofs` ran at 444 % and
  478 %, and the slave's race started 84 frames after the master's (counted from link-up).
- A closed socket marks the link lost: share +0 = 0xff. The game then falls back to running alone (0xfe6e7f).

**The operator settings [R][O].**
- The game's settings block at 0x40dc80 (0x80 bytes: a fixed tag and the settings layout's version word first, which the boot checks, then the CRC at +8) is a copy of the I/O board's
  93C45 EEPROM. 0xfe08dd copies it from the dual-port RAM at 0xc00200, and 0xfe0903 writes it back after a change.
- MAME saves the EEPROM as `nvram/vr/ioboard_eeprom`: 64 big-endian words, so the file's byte i^1 is cell 0x40dc80 + i.
- The cells shown by GAME ASSIGNMENTS (display code 0xfc5a40..):

  | cell | setting | values |
  |---|---|---|
  | 0x40dc8c | LINK ID | 0 NO LINK, 1 MASTER, 2 SLAVE, 3 LIVE |
  | 0x40dca1 | COURSE SELECT | 0 MAJORITY VOTE, 1 BEGINNER, 2 MIDDLE, 3 EXPERT |
  | 0x40dca2 | CAR COLOR | 8 colours |
  | 0x40dca3 | RACE MODE | 0 NORMAL, 1 GRANDPRIX |
  | 0x40dc9b | COUNTRY | |
  | 0x40dc8b | MONITOR | |
  | 0x40dc9a | CABINET | includes a "2P LINK" value, not investigated |
  | 0x40dca0 | DIFFICULTY | |

- The CRC is 0xfe0e62 over the 0x77 bytes from +0x0a: `crc = (crc << 8) ^ T[(crc >> 8) ^ b]`, with T the 256 halfwords at
  0xfd24c0. `linked.py` asserts that this reproduces the game's own CRC before it writes.
- On a CRC mismatch the boot resets +0x20.. to defaults. +0x0c (LINK ID) lies below that range and would survive a mismatch.
- Done here: a prepared EEPROM, built at run time from a first boot of the same set (`linked.py: first_boot`,
  `prepare_nvram`), never committed. The test menu (GAME ASSIGNMENTS, LINK ID) would also do it by scripted input; not needed.

**The network check [R][O]** (0xfe6c5f, called at boot from 0xfe1134 when LINK ID ≠ 0):
1. It disables the board (cn = 0), writes and verifies a test pattern over all 4 KB (failure: NETWORK BOARD NOT PRESENT),
   then clears it.
2. It writes the role (LINK ID, with LIVE mapped to 0) to +1, sets +0 to a "checking" status value and enables the board.
3. It shows NETWORK CHECKING with THIS IS MASTER CONTROLLER / THIS IS SLAVE MACHINE and the settings list until +0 is no longer
   that value (snapshots `out/p84/t1/sheet.png`). A status at or above a fixed limit is an error.
4. It records the link in 0x40d800 (1 up), 0x40d801 (count), 0x40d802 (id), 0x40d804 (own slot) and 0x40d808 (the
   followed slot, at first its own).

Observed: master `01 01 01 02`, slave `01 02 02 02`, link up at frame 201-288 of each instance (`out/p84/t1`, every v_* run).

**Determinism [O].** Runs repeated with the same link-relative inputs:
- `v_m_ac_s_bb_a` / `_b`: the mode, sub-state, vote and timer timelines are identical. They differ only in the attract's
  free-running counter before the coin, and for one or two ticks at the select's entry (which slot data had arrived).
- `race_bb_a` / `_b` (a full 2-player game on Bay Bridge, RAM dumps at L+1600, 2400, 3600 and 5000):
  - the slave's work RAM (0x500000..0x53ffff) is **identical** at all four dumps;
  - the master's differs by 1-10 bytes: its car's float low bits (0x501260.., 0x501b24..) and the same fields in its
    send frame from L+2400 on. 0x503000 also varies.
  - Cause not established [?] (the slave's arrival timing on the master is the likely candidate [I]).
- So a linked test can assert outcomes (the course raced, flags, modes, frame times), not byte-exact RAM.

**Frame sync [O].**
- With `-comm_framesync` the two instances run lockstep at about 420 % each.
- After link-up the slave's game is one logic frame behind the master's: the race clocks differ by 2/32 s throughout
  (`race_bb_a`, L+1700..L+6760), and the master's frame counter (comm +6) reaches the slave one tick late.
- Frames counted from boot are **not** comparable across instances: instance offsets of 20-80 frames come from start order
  and link timing.

**More than two [?].** The ring above extends to N nodes (ids 1 master, then 2 for every slave). The game handles up to
8 (the slot table, and the roster lists at +0x102..+0x109 and +0xb8..+0xbf). Not run: the two-instance limit of this job.

Reproduce: `spike/p84/linked.py` (launcher), `spike/p84/linked.lua` (inputs, logs, taps, dumps), `spike/p84/vote.py`
(two-cabinet scenarios), `spike/p84/outcome.py`, `samepair.py`, `sheet.py`. Example:
`PYTHONPATH=$PWD python spike/p84/vote.py --romdir $VR_ROMDIR --run v_m_ac_s_bf 700:800:255:1100 700:800:0:1100`
(cabinet = coin:start:wheel:gas frames after link-up).

## Q2. The linked course select as the arcade plays it

**Scenarios on the original set, two cabinets [O].** Wheel: 0 BF, 175 BB, 255 AC. Each line is `out/p84/<run>`, with an
outcome from `outcome.py` and a contact sheet `sheet.png`.

| run | master (id 1) | slave (id 2) | raced (both) |
|---|---|---|---|
| v_same_bb | BB, locked | BB, locked | BB |
| v_m_bb_s_ac | BB, locked | AC, locked | BB |
| v_m_ac_s_bb_a, _b | AC, locked | BB, locked | BB |
| v_m_ac_s_bf | AC, locked | BF, locked | BF |
| v_m_aclock_s_bbnogas | AC, locked early (L+900) | BB, no press (countdown) | BB, at the countdown's end |
| v_m_bbnogas_s_aclock | BB, no press | AC, locked early | BB |
| v_s_first | coins L+900, BB | coins L+700 (leads), AC | BB (master joined the slave's group with its remaining 0x21b) |
| v_s_only | stays in attract | AC | AC, alone, after the full countdown |
| v_late_join | BB, racing | coins during the master's race | slave raced AC in its own group, alone with 15 CPU cars ("16th/16") |

**What the player sees [O]** (`v_m_ac_s_bf/sheet.png`, `v_m_aclock_s_bbnogas/sheet.png`):
- the usual select, with its own cursor and countdown;
- after its own lock, WAITING FOR CHALLENGERS over its own pick in colour, with the others greyed. It never sees the
  other cabinet's pick;
- once the group is settled, COURSE IS SELECTED! READY TO GO! with the winner highlighted on every cabinet.

In the race, POSITION counts the linked players ("1st/2"), but there are 16 cars on the grid: the players plus CPU cars
(below).

**The mechanism [R]** (mode 0x10, the select's sub-state 0x501180, table 0xfe3cb9; the select entity's handler 0xfc26c5):
- **Choosing.** Every logic frame the handler writes the current pick's data index (0x501934: 2 BF, 0 BB, 1 AC) to its own
  frame +0x10a (0xfc273b). It stops at the lock: the gas edge, or the countdown, then handler 0xfc277c / 0xfc27be. So the
  vote is what the cabinet showed at its lock.
- **Groups.**
  - Sub-state 0 (0xfe3cce): the cabinet becomes a leader. It sets its frame +0x10e = its own id and the shared countdown
    0x5011ac to its starting value (20 s on the screen), which it sends in +0x112.
  - If it already follows someone (0x40d808 ≠ own slot), it copies that cabinet's +0x10e and countdown instead.
  - 0xfe3e69 / 0xfe3667 move a cabinet to another leader whose countdown is running, while it is in the select or the coin
    screens (modes 0x0d / 0x0e).
  - The leader lists its group in +0x101 (count), +0x102.. (ids) and +0xb8.. (each member's +0xb7, the car colour), at
    0xfe36ba.
  - Observed: the first cabinet into the select leads, and the master follows a slave leader (v_s_first). The id comparison
    at 0xfe368b reads the other way and is not understood [?].
- **Tally** (0xfe3fc0, leader only).
  - Each group member whose sub-state (+0x11c) is ≥ 2 (locked, or countdown over) is counted once (bit mask 0x5019c0).
  - Its +0x10a increments the high byte of one of three halfword counters at 0x5019c2 / c4 / c6 (BB, AC, BF).
  - The low bytes are preset (0xfe3ce7..) to a fixed rank per course, compared when the counts are equal: the **tie-break
    priority BF > BB > AC** (Big Forest ranks first, then Bay Bridge, then Acropolis).
- **Settling** (sub-states 2-4).
  - When all members have locked, the leader ends the round (sub-state 3). If some linked cabinet is in no group yet
    (+0x10e = 0, e.g. in the attract), it first waits for the shared countdown to end (0xfe3e1e..0xfe3e2b; observed in
    v_s_only).
  - Sub-state 3 (0xfe3ebb): the largest counter (count, then priority) becomes 0x501934. With COURSE SELECT ≠ MAJORITY
    VOTE (0x501103, from the master's header byte +8), the vote is skipped and the fixed course is used.
  - Followers move to sub-state 5 when the leader's +0x11c ≥ 3.
- **Result.** The leader writes 0x501934 to its +0x10d (0xfe20ab). Followers copy the leader's +0x10d into 0x501934
  (0xfe1962 / 0xfe1990). Sub-state 5 (0xfe3f50..0xfe3f66) sets the entity's course and **0x501940 := table 0xfe3fba[0x501934]**
  (2→0 BF, 0→1 BB, 1→2 AC). Mode 0x11 then loads the bank for 0x501934 (0xfe2160).
- **Where the one-cabinet path differs.** The handler's +0x10a write (0xfc272c: `test.b 40DC8C`); sub-states 0-2's leader /
  follower calls (0xfe3d2a, 0xfe3d9f, 0xfe3dce); sub-state 4 → 5 instead of 6 (0xfe3f01); the boot's linked set-up (0xfe10e5
  → 0xfe1134: 4 laps, or 20 with GRANDPRIX; 0x501a35 from share +1).

**Main's build (`out/p35play2`) in linked play [O]** (`p_same_metro`, `p_metro_alpine`, sheets):
- No crash. The ten-course row shows and scrolls, and each cabinet picks among ten.
- The vote byte is 0x501934, the template, so Metropolis counts as Acropolis and Alpine as Big Forest.
- Results:
  - Metropolis + Metropolis raced Acropolis on both;
  - Metropolis + Alpine raced Big Forest on both (a tie, Big Forest's priority).
- The menu entry is overwritten from the template at 0xfe3f66 (unpatched on main), and the loader then serves the original
  (the documented "linked play loads the originals", `docs/spike/2026-11-ten-course-select.md`).
- COURSE IS SELECTED highlights the leftmost slot of the current window, with grey and wrong palettes on the pictures:
  START's original slot logic (0xfc27d6, by data index) applied to the ten-course window.
- The two cabinets always agree. The COURSE DIRECTION screen never opens in linked play (`dirlock`'s test).

## Q3. What travels over the link

**Layout of a cabinet's frame** (0x1c4 bytes, own copy at 0xb00010; others at their slot). [R] from the writers named,
[O] from the write trace `race_bb_a/i*/log.txt` W lines (every V60 write over a whole two-player game, with its PCs):

| frame offset | written by | meaning |
|---|---|---|
| +0x000..+0x0b6 | 0xfe1669 every frame; +0 then replaced by 0x50111f (0xfe6e48) | the first 0xb7 bytes of the player's car entity ([0x501320]): position, speed, heading, road point, lap… The others' copies drive the remote cars |
| +0x0b7 | 0xfe167e | car colour (0x40dca2) |
| +0x0b8..+0x0bf | 0xfe36f8 (leader) | the group's car colours (up to 8) |
| +0x0c0..+0x0c7 | 0xfe188e..0xfe1921 (leader) | race standings: best +0x58 / +0x57 of the members, a bit mask, … |
| +0x101, +0x102..+0x109 | 0xfe370b, 0xfe36e6 (leader) | group size, member ids (up to 8) |
| +0x10a | 0xfc273b | **this cabinet's course pick** (data index), frozen at its lock |
| +0x10b | 0xfe1b5b (master) | not mapped [?] |
| +0x10c | 0xfe18a2 | the mode a follower adopts (0xfe196c) |
| +0x10d | 0xfe20ab, 0xfe1898 | **the decided course** (the leader's is authoritative; followers copy it) |
| +0x10e | 0xfe3d77, 0xfe3e58, … | the id of the leader this cabinet follows (0 = in no group) |
| +0x10f | 0xfe6e6f | the vblank counter 0x500501 |
| +0x111 | 0xfe6e51 | mode 0x501138 |
| +0x112..+0x113 | 0xfe6e65 | the shared countdown 0x5011ac |
| +0x114.. | 0xfe190b (leader) | per member: entity +0x1b0 |
| +0x11c | 0xfe6e5b | the select's sub-state 0x501180 |
| +0x144..+0x1c3 | 0xfe193b / 0xfe1941 (leader) | 16 records of 8 bytes: each car's entity +0 (u32) and +0x1b1 (u16) |

Header (share 0x00..0x0f):
- +0 status, +1 role, +2 id, +3 count, +4 ready, +5 cleared each frame.
- Bytes 0x06..0x0f go from the master to every slave: +6 a frame counter (0xfe1c77), +8 COURSE SELECT (0xfe1b60 → slaves'
  0x501103), +9 RACE MODE (0xfe1b6c → 0x501105).

**Who is authoritative for what [O][R][I].**
- Each cabinet simulates only its own car and sends it. The others' cars are copies, one tick late on the slave.
- **CPU opponents are simulated on every cabinet independently** (`race_shift`, master L+2400 against slave L+2398):
  - 10 of the 14 CPU cars are bit-identical;
  - the 4 nearest the players differ by up to 23 units;
  - so they react to the players' cars, whose copies lag [I].
  - Nothing sends opponents' positions (the +0x144 records hold entity +0 and +0x1b1, not positions [R]).
- The race clock runs on each cabinet. Both start at 60 s; the slave is one tick behind.
- The race start, the course and the group's countdown come from the group's leader. The course-select mode and the race
  mode come from the master's header.
- Standings among the players come from the leader (+0xc0.., +0x114) [R, uses not traced].
- Random numbers: no shared seed found [?].

**Unused bytes that survive the round trip [O].**
- Over a whole game, these frame bytes were written only by the network check's RAM test (pattern, then 0): +0x0c8..+0x100
  (57 bytes), +0x110, +0x116..+0x11b, +0x11d..+0x143 (39), and the high halves +6..+7 of the 16 records at +0x144.
- Master header bytes 0x07 and 0x0a..0x0f are also unused.
- `poke_bb` wrote markers once at L+800 (master frame +0xd0 = 0xa5, slave frame +0xd1 = 0x5a, master header 0x0a / 0x0f).
  At L+1600 and L+5000 they were in the other cabinet's slot (slave 0xb002a4, master 0xb00469) and in the slave's header.
  A slave's own header bytes do not travel: they are overwritten by the master's.
- Neither cabinet's game state changed beyond the run-to-run noise above (`race_bb_a` against `poke_bb`: master 0 bytes at
  L+1600; slave only 0x503000).
- Caveats:
  - +0xb9..+0xbf and +0x103..+0x109 are member lists that 3-8 cabinets fill.
  - Only the normal race mode with two cabinets was traced (not GRANDPRIX, LIVE or 3+).
  - The read tap was too noisy to prove that nothing reads a byte; the RAM comparison is the evidence.
  - On real hardware the frame travels as a block [I]: the used fields bracket the free run. Whether header bytes 0x06..0x0f
    travel on a real board is MAME's model [?].

## Q4. Where the patch excludes linked play, and what must be equal

**Main [R]:**
- `dirscreen.py`: `dirlock` (from 0xfc2788) installs the original handler when `[0x40dc8c]` ≠ 0 (constant `LINKED`, line 120;
  test at 0xfc277c's site). So COURSE DIRECTION never opens.
- `LINKED_BANK_SITES` (0xfe2b07 mode 5, 0xfe1d37 a joining cabinet) call `bankdemo`, which clears the direction flag. So a
  linked load right after a reverse race serves the normal record.
- `directory.py` (lines 388-401): the loader's variant tests (`0x40dc8c`, `0x501105`) keep the game's linked time and car
  tables. Its menu path serves a converted entry only when the entry's template equals 0x501934, which 0xfe3f66 defeats in
  linked play (Q2).
- Ranking: a reverse race records in its own table (Phase 27). In linked play the flag is always 0 (above).
- The race-end record test 0xfc40ce has no link test of its own. So a finished linked race probably records [I]. **Not
  observed:** the scripted races ran out of time, and the ranking tables 0x40e000..0x40e6bf were unchanged; 0x40d800.., the
  stack and 0x40e8xx bookkeeping were written.
- `budget.py`'s note: the 5 000-record site applies when share +1 reads 0 (LIVE or no board). Ordinary linked master / slave
  cabinets keep 5 500 on the original and 10 500 on main [O] (`race_bb_a` and `p_race_rate` F lines, budget column).

**`phase80-weather` [R]** (worktree `virtua-racing-p80` at 118268d, read only):
- `weather/carrier.py` `_stub_block`: the storm's switch is 1 only with the weather byte 1 **and `cmp.b #0, 40DC8C`** (line
  348, `LINKED`).
- `weather/screen.py` / `__init__.py`: the weather byte 0x502296 is cleared with the direction word at every select start and
  by `bankdemo` (the attract's and the linked loads). So linked play is dry by two locks, and the weather screen is chained
  behind COURSE DIRECTION, which `dirlock` bypasses.
- The storm's RAM 0x520000..0x53efff was all zero in a linked race at L+1600..L+5000 (`race_bb_a` dumps) [O].

**What must be equal on every cabinet for one race [R][I]:**
- **The menu entry.** Today only the template is.
- **The direction flag.** Each cabinet races its own road tables. The leader's standings (road point, checkpoints, laps of
  each car) and the remote cars' placement assume one road and one sense. A mix would show cars driving against the traffic
  and nonsense positions.
- **The weather byte, for the race's rules:**
  - wet handling (5.7) is applied by each cabinet to its own car only, so it is fair only if all have RAIN;
  - the opponents' ×0.97 matters because linked races do have CPU opponents, simulated per cabinet. Applied on only some
    cabinets, every opponent would diverge between screens.
  - Dry grip under cover follows the course's tunnel flags: equal once the entry and direction are.
- **Pictures and sound only, need not be equal [I]** (they act on no car in 5.3-5.6):
  - the drops, splashes, overcast grade and grey sky;
  - lightning's timing (random) and its white-out;
  - thunder and the rain bed.
  - Each cabinet's storm can run its own random numbers.

## Q5. Options for the vote (facts, not preferences)

**Common to all.**
- *The entry must travel.* Put the 0..9 menu entry in a free frame byte (e.g. +0xd0), never in +0x10a (below).
- The leader tallies it, writes the winner to another free byte, and every cabinet sets 0x501940 and 0x501934 (the
  template) from it in place of 0xfe3fba's table at 0xfe3f66.
- Lift the `[0x40dc8c]` tests in `dirlock` and in the storm's switch. Stop the linked loads from clearing the flag and the
  weather byte, or have them set both from the settled values.
- **Room** (design §3 and `phase80-weather` findings, "Space"):
  - program ROM: about 2.1 KB in erased runs of 96+ bytes, in pieces;
  - boot ROM: 6.0 KB in erased runs, plus 340 in the storm stub's block;
  - data bank 3: about 390 KB, but banked; code there must be copied to RAM, as the storm does;
  - the storm RAM image: 27.9 KB unused, loaded only for RAIN races, so not usable for select-time code.
- **Failure cases common to all [R][O][I]:**
  - **An unpatched cabinet in the group.**
    - If it leads, it tallies only +0x10a and sends only +0x10d. Patched followers then see 0 in the new bytes. Encoding 0
      as "no entry / NORMAL / DRY" makes them race the original, normal and dry, which still matches the unpatched leader.
    - If it follows, it ignores the new bytes and races the original of the winning template, while the patched cabinets
      would race the converted entry. That is a desync unless a patched leader detects a member without the patch (e.g. a
      magic byte in the frame) and falls back.
    - A value above 2 in +0x10a would index past the original's three counters (0xfe3ffd), so +0x10a must keep the template.
  - **A late joiner** in the select takes the group's remaining countdown (v_s_first). One coining during the race starts its
    own group (v_late_join).
  - **Timeout.** A pick at the countdown counts like a lock (v_m_aclock_s_bbnogas).
  - **Disagreement.** With two cabinets every disagreement is a tie: a rule is needed.
  - **Link loss mid-race.** The game falls back to standalone (0xfe6e7f).

**A. One round, three fields.**
- What players see: each cabinet runs course → COURSE DIRECTION → COURSE WEATHER locally, as in one-cabinet play. "Done"
  means its weather lock (or the countdown). Then WAITING FOR CHALLENGERS, then one result screen (course, direction,
  weather).
- What travels: per cabinet entry, direction, weather and a done flag (4 bytes in +0xc8..+0x100); from the leader the three
  winners (3 bytes).
- Code: the entry tally (10 counters, priority bytes), two 2-way tallies, the leader's "all done" test (today's sub-state
  ≥ 2 test on a new phase byte), the follower copy, and a result screen or reuse of COURSE IS SELECTED with the converted
  picture.
- Risks: the shared countdown (0x5011ac, 20 s at the start) must cover three screens, or be extended for the group. A joiner
  mid-sequence. The direction and weather screens' own countdowns run per cabinet.

**B. Three rounds.**
- What players see: the course round as today (entry widened), then COURSE DIRECTION opens on every cabinet once the course
  is settled, settled by a vote, then COURSE WEATHER the same way.
- What travels: as A, plus a round number from the leader, so that followers open the next screen when the leader does.
- Code: everything in A, plus two more sync stages modelled on sub-states 1-5. The most new states.
- Risks: up to two more countdowns before the race. Every round's lock wait has the "a linked cabinet not in any group →
  wait for the countdown" rule. A cabinet that joins between rounds.

**C. The leader decides.**
- What players see: their own screens. The result is the leader's direction and weather. No vote.
- What travels: 3 bytes from the leader (master header bytes 0x0a..0x0f would only work if the master always led, which it
  does not: v_s_first).
- Code: the smallest. Risk: it does not do what Pascal asked.

**What could desynchronise a race in any option [I]:**
- cabinets disagreeing on entry, direction or weather (above);
- a follower that reads the leader's result one tick late and has already loaded (the leader's +0x10d is copied while the
  follower's mode follows the leader's: keep the new bytes written before the leader's sub-state reaches 3);
- the opponents' rain factor not applied everywhere;
- an unpatched member.

## Q6. Risks for the standing rules

- **Frame-time deadline [O]** (`frame_rate.lua` / `stale_list.lua` through `LK_EXTRA`; F and L lines in `out/p84/race_bb_a`,
  `p_race_rate`, `single_bb`):

  | race (mode 0x14) | median | p99 | max | passes > 18.9 ms |
  |---|---|---|---|---|
  | original, Bay Bridge, linked master | 11.67 ms | 13.05 | 13.41 | 0 |
  | original, Bay Bridge, linked slave | 11.96 | 13.05 | 13.83 | 0 |
  | original, Bay Bridge, one cabinet | 11.74 | 12.72 | 13.12 | 0 |
  | main, Acropolis (the linked load), master / slave | 10.29 / 10.37 | | 13.29 / 13.03 | 0 |

  - Select (mode 0x10) median: 2.51 ms on the leader, 2.38 on the follower, 2.32 on one cabinet.
  - The only stale pictures are at load passes (the race intro's first pass 55.6 ms; the select's first pass 24.9 ms in
    both linked and one-cabinet play).
  - So linked play costs about 0.2 ms in the select and 0.3 ms at p99 in a race. The drives differed, so this is rough.
  - The rain's worst frame (17.8-18.1 ms in one-cabinet play, design §3) plus that would be about 18.4 ms, inside 18.9 but
    with half the margin [I]. Not measured with rain.
  - The storm's guard bounds its own handler time, not the frame [R: carrier docstring], so a linked rain race needs its own
    measurement.
- **Battery RAM [O][R].** A linked game writes 0x40d800.. (link state), the stack, 0x40e8xx bookkeeping and the settings
  copy. No ranking was written in the runs (no race finished). Whether a finished linked race records is read only (above).
  A rain race records nothing (design), which holds per cabinet.
- **Test reliability:**
  - TCP ports: pick fresh ones per run. TIME_WAIT and another job's ports can collide; `linked.py` derives them from its
    PID.
  - Schedule from link-up, not boot.
  - Assert outcomes, not bytes: the master's float noise; opponents near the players diverge between cabinets by design.
  - `-str` ends the instances at slightly different moments, so the end of a log shows link loss (status 0xff).
  - Without `-comm_framesync`, runs are host-speed dependent.
  - A pair is two MAME slots, and a linked test cannot run with fewer.
  - No run was killed from outside in this recon.

## Not established

- 3 or 4 cabinets (not run: two-instance limit). The 3-way split and majority behaviour are read, not seen.
- What a real comm board does that MAME's simulation does not: the firmware is not run. Examples: a status value the game
  busy-waits on at 0xfe15ed and 0xfe1606 and the simulation never produces; latency; whether header bytes 0x06..0x0f travel.
- The cause of the master's run-to-run float differences.
- Whether a finished linked race writes the ranking.
- The leader-election id comparison at 0xfe368b (observed behaviour above).
- LIVE (relay) and GRANDPRIX in linked play.
- The CABINET setting's "2P LINK" value.

## Logs (all under `out/p84/`)

| path | what |
|---|---|
| `t1`, `t2` | first link-ups, free-running inputs |
| `v_*` | the two-cabinet vote scenarios (table in Q2) |
| `p_same_metro`, `p_metro_alpine`, `p_race_rate` | main's build |
| `race_bb_a`, `race_bb_b` | determinism, write trace, frame times |
| `race_shift` | per-cabinet opponents |
| `poke_bb` | carriage of unused bytes |
| `nofs` | no frame sync |
| `single_bb` | one-cabinet reference |
| `dis/orig`, `dis/p35` | full linear listings (`spike/p84/dis_all.py`) |
| `boot/` | the first-boot battery RAM the runs copy |
