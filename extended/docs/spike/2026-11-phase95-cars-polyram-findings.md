# Phase 95, cars stage 0: the polygon RAM spike, findings (27 Nov 2026)

**GO.** Game-side code copies a whole car's models (14 510 words, one car at the caps) from a data bank into polygon RAM at every
course load, inside one pass that already exists (the pass that locks the course), and the game draws them from there with the
same pictures and the same frame times as v0.5. Measured cost: **+0.128 ms of emulated V60 time in one load frame** (the lock pass:
2.354 ms against v0.5's 2.226 ms, the same in each run measured), **one frame used**, no race frame touched (every race pass of a taped
race to the finish measured within 0.003 ms of v0.5's at the same frame, the hook's two instructions; read from the run's logs:
the test asserts within 0.05 ms).
The lock pass's time, its deadline and its fresh list are asserted by `test_no_stale_list_and_the_frame_limits`, which records
its time against v0.5's. Under a per-word copy model (one microsecond a word, a two-instruction loop) the same copy costs **+14.6
ms in that one frame** (16.839 ms), still before the frame's vblank (17.38 ms) and the screen update's deadline (18.9 ms): that
figure is from a scratch build and one scratch run (`out/p95/stage0/probe/wordloop.py`, `runs/w_spk_full_words/frames.txt`), not
reproducible from the tree.

Where the models live was Pascal's choice: "A: polygon RAM (Recommended)" (the spec's "Why"). This spike tests that choice; nothing
else of his is decided here.

Stage plan `docs/superpowers/plans/2026-11-27-cars-stage-0-polyram.md`; spec S4 and S1; recon [M]
(the cars' arcade models recon, not published) §7. Code `vrtools/arcade/cars/` (`layout.py`, `polyram.py`, `__init__.py`),
`vrtools/mame/lua/polyram_log.lua` with `runner.parse_polyram_log` / `parse_polyram_marks`, the switch in `pack.pack_set(cars=)`,
`vrtools build --no-cars` and `tests/pack_sets.built(cars=, polyram_spike=)`; tests `tests/test_cars_polyram.py` (the `--no-cars`
identity: `tests/test_cars_sets_build.py`). Marks: **[V]**
measured (how, how many runs), **[I]** inferred (from what), **[?]** not known. Scratch (git-ignored): `out/p95/stage0/`. No ROM
bytes are in this document.

## 1. What was re-measured before building

- **[M] §7.3 holds on the v0.5 PS2 Tracks set** [V, three runs, one each; `out/p95/stage0/probe/probe3.lua`, rewritten]: Island
  DRY, VR2; the player's body (3 876 words) carried by command 0x05 in the lists of frames 1610-1640, then the player's `+0x18` and
  `+0xac` pointed at a RAM record `(0x800000, the body's colour list, 386, 0)` from frame 1700: the six snapshots (frames
  1800-2300) are byte-identical to the untouched run's; the same record without the upload: all six differ (no body).
- **The recon's "no output through `run_mame`"** [V, one run]: the recon's own `polyram.lua`, run through this tree's `run_mame`
  on the original set for 40 s, wrote its log (8 uploads, the record line) and its snapshot. Not reproduced: the runner is not the
  cause [I: the difference was in the recon's wrapper `run_lua.py`, not kept]. Every run of this stage goes through `run_mame`.

## 2. How the game hands a list to the renderer, and the course load

- [V, code read with the repository's disassembler; the timeline probe `probe2.lua`, one run] The list control 0x680000 runs with
  auto-flip off (bit 2 clear). The submit `0xff96d0`, called once a pass by the main loop at `0xfe122f` at the pass's end, writes
  the end marker 0xF at `[0x5017f4]`, toggles bit 3 of the shadow 0x500510 and writes it to 0x680000. MAME latches bit 3 into bit 6
  at its next screen update (`set_current_render_list`) and renders that list, executing its uploads (command 0x05), at every update
  until the next submit. The pick `0xff96f7` at each pass's start writes into the list bit 6 does not name.
- [V, probes `probe.lua`, `probe2.lua`, `probe4.lua`; four loads, one run each: Island DRY, Island RAIN reverse, then Beltway RAIN
  and Mountain DRY as second games after the attract] The pass in which the select screen sets the next-mode byte 0x501139 to 0x11
  (the **lock pass**) is short: 2 218-2 227 us busy, 44 bytes of list, the bank register last written with 0x01 (bank 0, the select
  screens'). The next pass is the **load** (47 ms: the course's bank, FIFO 0x0680 <slot>, mode 0x12, the car setup `0xfe8de9`); it
  submits twice (an empty list at its re-sync `0xfe1449`, then a list holding no object). The pass after the load is the race's
  first logic frame, and its list (rendered at frame 1607 on Island) is the first holding a car object.
- [V, `probe4.lua`, two sessions] The attract's course loads (FIFO 0x0680 in modes 0x02 / 0x03) pass through no mode 0x11.

## 3. What was built

- **Where the copy runs**: the main loop's submit call `0xfe122f` (`jsr FF96D0`, checked before writing) becomes `jsr loader`. The
  loader tests the next-mode byte: not 0x11 → `jmp FF96D0` (two instructions; every pass but the lock pass). 0x11 → interrupts
  masked (the carrier's pair: the vblank handler reads the bank window), data bank 1 mapped, one upload a payload piece written at
  `[0x5017f4]` with `movcu.h` (the carrier's copy; at most `carrier.CHUNK` halfwords a piece), bank 0 back (0x01), interrupts on,
  `jmp FF96D0`. A room check skips the copy if the list could not hold it (never reached: the lock pass's list holds 44 bytes).
- **How it is spread**: not at all: one pass. A list holds 0x4000 words; a whole car's 14 510 words with 17 headers take 58 244
  bytes, the game's own entries 44: 1 812 words left [V: the lock pass's list pointer ended at 0x60e3b0].
- **When MAME executes it** [V, polyram_log.lua, every run of the tests]: at the screen updates of frames L+1, L+2, L+3, L+5 and
  L+6 (L the lock pass's frame), the first car list at L+7: on Island and Beltway, first game and second game after the attract.
- **Blocks** (`cars/layout.py`, checked against every block of the weather's layout and its sites, main's reserved blocks and the
  reverse annex, and for erased bytes, before the install): the hook site `0xfe122f` (6 bytes); "polyram loader", program ROM
  0x28a340, 0x400 bytes (the full spike: 17 table rows, one record, 161 bytes of code: 417 bytes used); "polyram payload", data bank 1 at
  window 0x1a0000, 0x40000 bytes; "polyram copies", polygon-RAM words 0x800000..0x840000. **RAM cells: none** (the records live in
  program ROM, their `poly_adr` fixed at the build). The first placement of the program block (0x288460) fell inside main's
  spawn-list slots (0x287220..0x28a33c); the layout check refused it and the block moved past them.
- **The redirect**: `install_loader(rs, payload, redirect={cell: index})` points a program-ROM cell that holds an object record's
  address at a record naming the copy, with the colour list of the record the cell named. The spike points Island's (and in
  `f1_full` Beltway's) car table row 0, +0x00 and +0x04 (the player's `+0xac` and `+0x18`, copied by `0xfe8de9` at the load), at the
  body's copy.
- **The switch** (the session lead's rulings 1 and 2): `cars=True` is the default of `pack.pack_set`, `cli.build` /
  `build_pack_set` and `pack_sets.built`; `--no-cars` turns it off; pack 1 never reads it. In this stage `cars=True` installs
  nothing unless a test asks for a test payload by name (`polyram_spike="f1_bodies"` / `"f1_full"`, `polyram.SPIKES`), so a normal
  `cars=True` build is v0.5's PS2 Tracks set too. `pack_sets.built(polyram_spike=...)` makes the variant from the session's pack 2
  (install_cars is the build path's last writer). The payloads are the F-1's objects read from the built set's polygon ROM at
  build time; nothing of them is in the repository.

## 4. The measures

| measure | v0.5 | spike (`movcu.h`) | spike (word loop, scratch) | how |
|---|---|---|---|---|
| lock pass busy (Island DRY, full payload) | 2.226 ms | 2.354 ms | 16.839 ms (scratch) | movcu.h: test 3 asserts it under DEADLINE_MS, records it (three runs, the same); the word loop: frame_rate.lua, one scratch run |
| lock pass busy (Island DRY, body and cockpit body) | 2.226 ms | 2.249 ms | | test 1's run's frames.txt [V, read, not asserted] |
| frames used by the copy | | 1 (the lock pass) | 1 | stale_list.lua / polyram_log.lua [V] |
| race passes' busy against v0.5's, same frames | | -0.003..+0.002 ms | the same at frames 1605-1609, four pictures v0.5's (scratch, one run) | the taped run to the finish: test 3 asserts every pass within 0.05 ms of v0.5's (BUSY_SLACK_US); the range is read from its logs [V, read, not asserted] |
| the load's frame, the race's first logic frame | 1602, 1606 | the same | the same | race_log.lua [V] |

- [V, `test_f1_body_from_ram_is_the_same_picture`] Island DRY, the body (`+0x18`, `+0xac`) and the cockpit body (`+0xa2`, which
  the cockpit view draws) from polygon RAM: six pictures in VR2 and six in VR1 (frames 100-400 and 640-940 after the race start)
  byte-identical to v0.5's; every pass's record count from the race's first logic frame identical; at each VR2 frame the rendered
  list drew the body's copy (0x800000), at each VR1 frame the cockpit body's (0x800f24) (polyram_log.lua's M lines).
- [V, `test_full_car_copy_fits_the_load`] the uploads seen in the rendered lists cover the payload exactly (17 pieces: address,
  length, 32-bit sum) before the first car frame of each game, none after it; the loader found bank 0 mapped and put it back.
- [V, `test_no_stale_list_and_the_frame_limits`] Island DRY, the clock held, v0.5's autopilot tape replayed to the finish (frame
  14 076). Asserted: the run's own uploads are the payload's exactly, all before the first car frame (1607), none to the run's end,
  the body drawn from polygon RAM from that frame; the lock pass (frame 1601) under DEADLINE_MS and not stale (its time recorded:
  2 354 us against v0.5's 2 226 us); the load's pass (1605: 47 ms, v0.5's too) within 0.05 ms of v0.5's, its records and stale status
  v0.5's; from the race's first logic frame (1606), 6 235 passes: no stale list (the pass after the load excused, as on v0.5), the
  overrun counter v0.5's and constant at every pass (0), every pass under DEADLINE_MS and within 0.05 ms of v0.5's, every pass's
  record count v0.5's, no pass needing more than 10 100 records (need at most 7 852) or skipping a list. Read from the run's
  logs, not asserted: the worst pass 10.941 ms (v0.5's 10.939 ms, frame 3167); the drift -0.003..+0.002 ms (3 119 passes +2 us,
  3 115 +1 us, one -3 us: the hook's test).
- [V, `test_polygon_ram_stays_in_the_first_megabyte`] every piece and record below word 0x840000; every upload seen likewise.
- [V, `test_cars_false_is_v05_member_for_member`] the tree's `--no-cars` pack 2 is VR_V05_PS2_SET member for member (three zips).

## 5. What the cost means

- MAME 0.289 counts **8 cycles for every V60 instruction**, a `movcu.h` of any length included (`v60.cpp`: `m_icount -= 8`, "just
  an average"), so the emulated cost of the string move is per piece, not per word [V source]. The word-loop build (scratch, not
  reproducible from the tree) gives the cost a real per-word copy would have in MAME's model, 1.007 us a word [V, one scratch run]; the real board's string-move timing is [?] (the
  project targets MAME only).
- Either way the copy sits in a pass whose own work is 2.2 ms. What makes a pass late is its submit coming after MAME's screen
  update, 18.9 ms after the pass began (a stale list: framerate.DEADLINE_MS); under the word model the lock pass with a whole car
  at the caps ends at 16.84 ms, 2.06 ms before it (and 0.54 ms before the vblank at 17.38 ms) [V, one scratch run]. A larger payload in the
  word model would need a second pass [I]; nothing planned needs one.

## 6. What later stages must know

- **The attract** loads courses without mode 0x11, so the loader never runs there. The spike's redirects are static (ROM cells), so
  an attract demo on a redirected course before any game would draw from an empty polygon RAM [I: from §2 and pr_neg]. The design
  avoids it: the attract runs index 0 (S1), whose slots name the ROM objects; Task 2 must make the redirect follow the index (the
  car setup hook) rather than ROM cells.
- **CAR SELECT** (Task 3) comes before the course lock: the lock pass becomes CAR SELECT's last pass. Its list holds a few
  commands a 3D object, so the 1 812 spare words are not at risk [I]; its busy time adds to the copy's.
- **The copy runs at every game load**, index 0 included in this spike. S1 says index 0 copies nothing: Task 2 adds the index test.
- MAME executes the uploads five times (each update while the lock pass's list is current); harmless, the same words.
