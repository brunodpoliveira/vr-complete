# Phase 95 recon A2: what makes the arcade car drive as it does, the field's pace, the times, and where a CAR SELECT fits (27 Nov 2026)

Brief: `.superpowers/sdd/2026-11-27-ps2-cars/brief-a2-arcade-driving.md` (the owner wants five cars, "Looks and driving together",
"Whole field in the player's car", a "CAR SELECT screen in the game"). Read-only recon: no ROM byte, no code and no test changed.

Marks: **[V]** measured or read by me in this recon (the address read in the original set's boot ROM disassembly, or a named
headless run); **[I]** inferred (from what is said); **[?]** not known. A claim taken from an earlier project document and not
re-read here is marked [I] with the document named.

Sources: the original arcade set (`$VR_ROMDIR/vr.zip`, MAME 0.289 `vr`); its boot ROM disassembly (unidasm listing
`out/p50/orig_boot.s`, made by Phase 50); headless runs of my own (scratch `out/p95/driving/`, §2.1); for the patch's screens
and battery RAM the v0.5 code (`vrtools/`) and the v0.5 PS2 Tracks set (`out/p90/pack2i/play/`). Addresses are V60 addresses
(boot ROM 0xfc0000.., program ROM 0x200000.., work RAM 0x400000.., battery RAM 0x40e000..0x40ffff).

Units used below: the game logic runs every other video frame; the video is 57.524 Hz [V, `mame -listxml vr`], so a **logic
frame** is 1/28.76 s. The car's speed `+0x44` is in units per logic frame; the HUD's km/h `+0x14` = `+0x44` x 115.2 [V, 0xfe8e29..0xfe8e45].
"lf" = logic frame.

## 0. In brief

- **All of the player's driving is a handful of tables and immediates in one routine** (0xfecfee..0xfed299, the gearboxes
  0xfedaca / 0xfedbdc, steering 0xfeb1d9, slide 0xfed8b0) [V]. Tables (cheap per car, read at 1-4 sites each): two torque curves
  (manual / automatic, 576 B each), the gear ratios, three shift tables, the air-drag table (2 KB). Immediates (one site each,
  rewritable to per-car RAM cells): inverse mass 1.675e-5, brake 1820 with its clamp, wheelspin 1040 / 0.5, the throttle law, the
  steering's 2.847, the yaw divisor 1152, the slide threshold 546. Already in RAM: the grip base 0x5011a8 (392). Drafting exists
  (x 0.7 drag within 30 units); walls, spins and crashes cost speed through a 1 820 "smoke" drag while the smoke runs (not 455
  as Phase 50 read); damage only on the Acropolis template; tyre wear only in linked Grand Prix (§1).
- **There is no 4-speed**: the arcade has AUTOMATIC and MANUAL 7 SPEED only (the byte 0x501936 is 0/1; the manual caps at 7th) [V].
- **Baseline** (original Big Forest, headless, deterministic) [V]: 0-100 km/h 1.70 s (auto) / 1.67 s (manual), 0-200 3.58 / 3.55 s,
  0-280 5.84 / 5.56 s; **top speed 328 km/h (auto) / 330 km/h (manual)**, set by torque against drag, not by a cap; full braking
  always at the clamp: 3.51 km/h a logic frame (101 km/h/s) at any speed (§2).
- **The field**: each opponent chases a target speed (car-table float 1.736..2.786 units/lf, min with a shared bend limit) with its
  own simpler law (a force-by-km/h table 0xfd1cbb that ends at 327 km/h, the player's drag table and inverse mass). **No rubber
  band** (identical field progress with the player standing or driving) and the difficulty level only picks the clock [V]. For a
  car K times the F-1, one factor on `+0x48` at the site 0xfec7a7 (already the weather's `opp` hook) keeps the racing distance;
  K > 1 also needs the force table's 327 km/h end lifted [I] (§3).
- **Times**: the clock is per course (start 2080..1600 by level, extensions per checkpoint); pack 2's battery RAM has about 304
  free bytes plus 2 688 reserved for its four hidden entries; per-car times fit only as 1-2 entries a car, or as one table per
  course with the car stored in each entry and shown as an icon (the page already shows a view icon from +8) (§4).
- **CAR SELECT**: the chain is course select (START held = manual), COURSE DIRECTION, COURSE WEATHER; the SHIFT MODE SELECTOR is
  only on the operator's fixed course. A third screen chains after the weather's lock as the weather chained after the direction's;
  pack 2 has about 80 KB of erased program ROM and 29 KB of bank 0; a free RAM byte for the car index is not yet surveyed. A select
  screen already draws a 3D object each frame (the cursor, through 0xff84a2), so a turning car is possible; five choices on the
  owner's three-position stick need the planned stepping selection (§5).
- **Elsewhere**: the speedometer prints km/h digits (no scale); the tachometer is a needle scaled 6 000-18 000 rpm; the engine
  sound's level is linear in rpm 2 000-18 000; the attract demos are not input tapes (§6). Patch points and risks: §7.

## 1. The player's car: the numbers

All of the player's driving is V60 code in the boot ROM; the TGP only does arithmetic for it (the code pushes operands into the
TGP FIFO `[R24]` and reads results from `[R23]`: command 0x1000000 multiplies, 0x800000 subtracts, 0x1800000 divides, 0x0
adds; read from their use and checked against the measured values below) [V]. Phase 50's recon
(`docs/spike/2026-11-phase50-handling-recon.md` on branch `phase50-handling-recon`, commit 0e17a1b) mapped the order of a logic
frame and the lateral side; this section re-reads the longitudinal side in full and adds what Phase 50 did not list. The entity
is the player's at 0x400d00 (fields `+0x..` below).

### 1.1 The longitudinal routine `0xfecfee..0xfed299` (one call a logic frame from the race handler `0xfe8e18`) [V]

In order:

1. **Pedal**: `p = curve[gas] x 1.7 - 0.7` (gas `+0x109`, 0..255; `curve` = the table at **0xfd11fb**, 256 f32, linear 0..1;
   1.7 and 0.7 are immediates at 0xfed014 and 0xfed02d). Full gas gives 1.0; a lifted pedal gives -0.7: **engine braking**.
2. **Torque**: rpm `+0x15a` clamped 0..18 000 (immediate 0x4650 at 0xfed048/0xfed052), index = rpm >> 7; the **manual's
   table 0xfd15fb** or the **automatic's 0xfd183b** (each 144 f32, 576 bytes), chosen by the shift-mode byte 0x501936 (1 =
   manual) at 0xfed062. Values: 93.75 flat to about 9 200 rpm, rising to a peak of **156.36 (manual) / 143.83 (automatic) at
   13 952 rpm**, 104.3 / 91.6 at 15 360, 25.5 / 20.8 at 16 384, the last non-zero entry at 16 640 rpm, 0 from 16 768.
3. **Drive** = p x torque x **ratio[gear]** (gear `+0x156` = 0..6; ratios **0xfd37ba**, 7 f32, shared by both boxes:
   from 22.6 in 1st to 5.66 in 7th, each step the ratio held in the rescale table below; a build reads them from the player's ROM).
4. **Drag** = `drag[km/h]` (**0xfcf1fb**, 512 f32 indexed by km/h, 2 KB: 6.5 at 0, 55.5 at 100, 202.6 at 200, 457.0 at 300,
   521.5 at 320, 548.7 at 328, 555.6 at 330, 827.8 at 400) x **damage[+0x131]** (**0xfed3aa**, f32 1.0, 1.1 .. 2.0) x **0.7 in a
   slipstream** (`+0x1b3` > 0; immediate at 0xfed0ee); stored at `+0x11f`. F = drive - drag.
5. **Smoke drag**: F -= `+0x11b`, which 0xfecec5 sets each lf from the table at 0xfecee7 (f32 0, 455, 910, 1 365, 1 820) with
   index 0, or 4 while the smoke counter `+0x1aa` runs (set by wall hits, spin-outs and crashes): **1 820 while smoking**, as
   large as the full brake. The V60's indexed operand scales the index by the operand size, so the four `inc.w` (R0 = 4) select
   the fifth entry, not the second (Phase 50 read 455) [V: run `auto_wait` frame 1034, smoke 47, 2nd gear at 12 161 rpm: the logged
   deceleration -0.010127 gives F = -604, which the formulas give with 1 820 and not with 455].
6. **Off-road drag** (0xfed29a): the four wheel surface words `+0x142..+0x148` are tested for bits 0x10c; 3-4 wheels off:
   `grass4[km/h]` (**0xfcf9fb**, 512 f32 = 0.0625 x km/h^2: 625 at 100, 2 500 at 200, 5 625 at 300); 1-2 wheels: `grass2[km/h]`
   (**0xfd01fb**, half of it). At 200 km/h four wheels on grass cost 12 times the air drag.
7. **Brake**: F -= `curve[brake] x 1820.0` (brake `+0x105`; 1820.0 immediate at 0xfed153). Then **F is clamped at -1820**
   (0xfed178/0xfed183): below it the brake-lock routine 0xfed303 runs (lock timer `+0x64`, sound 0xb01d, smoke). Full braking
   always ends at the clamp, so **the deceleration under full braking is one constant** (§2.3).
8. **Traction** (wheelspin): if F > **1040.0** (0xfed190, 0xfed1a6): traction `+0x5c` = max(**0.5**, 1 - (F - 1040)/1040)
   (slope 1/1040 as an f32 at 0xfed1b9, floor 0.5 at 0xfed1da/0xfed1e5), F x traction; the smoke timer `+0x65` (0xfed2f6).
9. **Acceleration** `+0x40` = traction x F x **1.675e-5** (f32 0x378c86dc at 0xfed20e): in effect 1/mass, one immediate.
   Speed `+0x44` += it, never below 0 (0xfed22f).
10. **rpm** `+0x15a` = `+0x44` x ratio[gear] x **954.93** (f32 0x446ebb85 at 0xfed266), clamped 0..18 000 (0xfed283/0xfed28d).

The whole routine is skipped while any of bits 0x14100028 of the game flags word 0x501120 is set (0xfecff5).

### 1.2 The gearboxes [V]

- **There are two shift modes, not three**: the byte 0x501936 is 0 (automatic) or 1 (manual) and nothing else; the manual box caps
  the gear at index 6 (0xfedc20): **seven speeds**. The SHIFT MODE SELECTOR's two pictures are AUTOMATIC and MANUAL 7 SPEED
  (maps 0x1e239d, 0x1e2619: Phase 26 recon §5.2 [I]); the screen writes 0 or 1 (0xfc29ca/0xfc29dc) and, in normal play, the course
  select writes it from START held (0xfc31e4). **No 4-speed exists in the arcade program.**
- **Automatic** (0xfedaca): shifts up when rpm > `up[gear]` (**0xfd37f2**, 7 s32: 15 000 for gears 1-6, 50 000 for 7th), down
  when rpm < `down[gear]` (**0xfd37d6**: from 7 500 in 2nd rising to about 12 200 in 7th; 1st's is negative); on a shift the rpm is rescaled by
  `step[gear]` (**0xfd380e**, f32 = ratio[g+1]/ratio[g]: 0.667 .. 0.875). No shift while the car stands (0xfedae3).
- **Manual** (0xfedbdc): shift-up / shift-down edges (bits 13 / 12 of the input edge word 0x501058); above **18 000 rpm** the
  limiter writes the brake `+0x105` = 255 and plays 0xb015 (0xfedcaf..0xfedce2); a down-shift sets a blip `+0x1a2` = rpm + 2 000
  (0xfedc96) that the next lfs read back into the rpm, falling 250 a lf (0xfedbf0).
- The race handler forces the automatic box while a spin-out or a crash runs (0xfe8efd..0xfe8f0e), whatever the mode.
- An engine-speed smoother `+0x15e` follows the rpm by at most 512 a lf (0xfedba7, 0xfedcee); the tachometer reads it (§6).

### 1.3 Steering, grip, slide (Phase 50 §3; the addresses re-read here)

- **Steering response** (0xfeb1d9): `+0x162` = (steer >> 4) x (1 + (2.847 - v)/2.847): **2.847 and 1/2.847 are immediates**
  (0x403638da at 0xfeb1f1, 0x3eb3d31c at 0xfeb21a) [V]; a boost below **128 km/h** (0x80 at 0xfeb239) through the TGP's sine [V];
  yaw rate = `+0x162` x km/h / **1152** (0x480 at 0xfeb2a0), the yaw `+0x6a` turned by rate x grip / 255 (0xfeb2aa..0xfeb2af)
  [V]. Steering input filter at 0xfe934e (half-way each lf) [I, Phase 50].
- **Grip** `+0x164` (understeer, 0xfeb339..0xfeb4e6): target = **base [0x5011a8]** + banking - demand (2.18e-5 x |`+0x162`| x
  (32 v)^2 x `+0x1c2`) + an acceleration term, clamped 64..255, falling at most 12 a lf [I, Phase 50 §3.2]. The base is written
  **392** at 0xfe1103 (single cabinet), 360 at 0xfe1153 (linked), 392 at 0xfe1181 (linked Grand Prix), and read once, at 0xfeb43d
  [V]. **This is the one handling number already held in RAM**, written once per game.
- **Slide threshold**: lateral demand L `+0x154` = -(steer >> 8) x km/h / 32 (0xfed7e0..0xfed7f4) [V]; while |L| > **546**
  (0x222 at 0xfed8be, -546 at 0xfed8c9) the slide S `+0x14e` += L/20 (`div.h #14` at 0xfed8d9), else S x 7/8 [V]. Full lock passes
  546 from 138 km/h [I, Phase 50].
- **Squeal** from |L| > **364** (`sub.w #16c` at 0xffa46e) [V].
- **Spin-out on grass** (0xfebf00): all four wheels on surface bits 0xc, above **200 km/h** (0xc8 at 0xfebf0c), |S| >= **0x600**
  (0xfebf1d/0xfebf25): flag bit 15/16, sound 0xb012 [V].

### 1.4 Grass, walls, damage, wear [V unless marked]

- **Grass**: the off-road drag of 1.1 step 6 (km/h-squared tables), the spin-out above; the put-back after about 4.3 s off the
  tarmac [I, Phase 22a].
- **Speed halved** (`+0x44` x 0.5, 0xfebf4a) when all four wheels' surface words share bit 0 or bit 5 (0xfebdec..0xfebdf5, in the
  shared wall routine 0xfebdbe). Which surfaces carry those bits was not established [?].
- **Wall hit** (0xfec003, from 0xfebdbe): the wall-spin timer `+0x124` = 16 lf (the yaw kicked towards the wall's direction), the
  smoke `+0x1aa` = 0x30 (48 lf of the 1 820 smoke drag), and above **280 km/h** (0x118 at 0xfec112) the crash (table 0xfd3946,
  `+0x56`, sound 0xb01b). There is **no write of the speed** in that path: **a wall costs speed through the smoke drag**.
  Measured [V, run `auto_wait`, frames 1040-1800 after the race start]: scraping the left wall of Big Forest's grid lane with the
  gas floored held the car at 119 km/h in 2nd (14 840 rpm, just under the automatic's 15 000 up-shift) for 13 s, the smoke
  refreshed by the contact every few lf: drive about 1 930 - drag 76 - smoke 1 820 leaves almost nothing, which is what the
  logged accelerations (+0.0005 / -0.001) show.
- **Car contact**: a closing speed above 280 km/h crashes the hit car (0xfebc2c..0xfebc6b); below it the hit car's speed is set
  (0xfebc74) and it spins (flag bit 15, 0xb012).
- **Damage** `+0x131`: incremented by a wall hit above 280 km/h **only on data index 1 (the Acropolis template: Acropolis,
  Metropolis, Diablo Canyon) in the normal mode** (0xfec0a4..0xfec0c3); it multiplies the drag (step 4); reset by the pit stop
  (0xff25a5) and the car setup (0xfe8c1c). Opponents count it too, on their own off-road spin (0xfea9c0).
- **Tyre wear** `+0x1c2`: linked Grand Prix only (0xfe901e), 1.0 otherwise (it multiplies the grip demand) [I, Phase 50 §3.2].
- **Drafting**: yes. 0xfecf60: when the car is within **30.0 units** (0x41f00000 at 0xfecf8e) of its ranking neighbour `+0x198`,
  their speeds `+0xf5` differ by at most **2.5** (0x40200000 at 0xfecfb7) and they share a lane group or a road point
  (0xfecfc2..0xfecfe3), `+0x1b3` = 16 lf; while it runs the drag is x 0.7. Whether `+0x198` is the car ahead or behind for the
  player was not checked (formats §16 names `+0x198` "behind") [?].

### 1.5 The table "what makes the car's driving"

"Site" = a place in the code that reads it (a per-car patch must change each). Cost: ROM bytes per extra car if it is a table,
otherwise the sites. The switch options are in 1.6.

| quantity | address | form | value (game units / HUD) | sites | how a per-car patch would switch it | cost per extra car |
|---|---|---|---|---|---|---|
| pedal curve | 0xfd11fb | table 256 f32 | linear 0..1 (also the brake's) | 2 (0xfed004, 0xfed14a) | keep shared | 0 |
| throttle law | 0xfed014, 0xfed02d | immediates f32 | 1.7 x c - 0.7 (engine braking -0.7) | 2 | immediate -> RAM operand | 0 (RAM 8 B) |
| torque, manual | 0xfd15fb | table 144 f32 (576 B) | peak 156.4 at 13 952 rpm | 1 (0xfed073) | table pointer | 576 B |
| torque, automatic | 0xfd183b | table 144 f32 (576 B) | peak 143.8 at 13 952 rpm | 1 (0xfed092) | table pointer | 576 B |
| gear ratios (both boxes) | 0xfd37ba | table 7 f32 | 22.6 (1st) .. 5.66 (7th) | 3 (0xfed07c, 0xfed09b, 0xfed252) | table pointer | 28 B |
| auto shift-up rpm | 0xfd37f2 | table 7 s32 | 15 000 (7th: 50 000) | 1 (0xfedae9) | table pointer | 28 B |
| auto shift-down rpm | 0xfd37d6 | table 7 s32 | 7 500 (2nd) .. about 12 200 (7th) | 1 (0xfedaf7) | table pointer | 28 B |
| rpm rescale on a shift | 0xfd380e | table 7 f32 | ratio[g+1]/ratio[g] | 4 (0xfedb29, 0xfedb95, 0xfedc3c, 0xfedc84) | table pointer (must follow the ratios) | 28 B |
| rpm law | 0xfed266 | immediate f32 | rpm = v x ratio x 954.93 | 1 | keep (scale the ratios instead) | 0 |
| rpm limit | 0xfed048/52, 0xfed283/8d, 0xfedcaf/e2 | immediates s32 | 18 000 (manual limiter, brake forced) | 6 | keep shared, or each immediate | 0 |
| air drag | 0xfcf1fb | table 512 f32 by km/h (2 KB) | 457 at 300, 556 at 330 km/h | 2: the player's 0xfed0bc and **the opponents' 0xfed499** (§3.1) | table pointer, or keep and scale | 2 KB (or 0) |
| damage factor | 0xfed3aa | table f32 by `+0x131` | 1.0 .. 2.0 | 1 | keep shared | 0 |
| slipstream drag | 0xfed0ee | immediate f32 | x 0.7 | 1 | keep shared | 0 |
| smoke drag (walls, spins, crashes) | 0xfecee7 | table 5 f32, entry 4 used | 1 820 while `+0x1aa` runs | 1 | keep shared | 0 |
| grass drag | 0xfcf9fb, 0xfd01fb | tables 512 f32 each | 0.0625 / 0.03125 x km/h^2 | 2 | keep shared | 0 |
| brake force and clamp | 0xfed153; 0xfed178, 0xfed183 | immediates f32 | 1820 (decel 3.51 km/h a lf) | 3 (+ the wet build's stub) | immediate -> RAM operand | 0 (RAM 4 B) |
| wheelspin threshold, slope, floor | 0xfed190, 0xfed1a6, 0xfed1b9, 0xfed1da/e5 | immediates f32 | 1040, 1/1040, 0.5 | 5 (+ the wet build's stub) | immediates -> RAM operands | 0 |
| inverse mass | 0xfed20e | immediate f32 | 1.675e-5 | 2: the player's 0xfed20e and **the opponents' 0xfed4c1** | immediate -> RAM operand | 0 (RAM 4 B) |
| km/h law | 0xfe8e36 | immediate f32 | 115.2 | 1 | never (HUD, sound, every km/h test) | - |
| steering speed term | 0xfeb1f1, 0xfeb21a | immediates f32 | 2.847, 1/2.847 | 2 here; the same two f32 appear as immediates at 13 sites in all (0xfe9abf..0xfea052 the put-back/glide paths [?], 0xfec742, 0xfec78d, 0xfed46c the opponents') | immediates -> RAM operands | 0 |
| steering low-speed boost | 0xfeb239.. | immediate | below 128 km/h | 1+ | keep shared | 0 |
| yaw rate divisor | 0xfeb2a0 | immediate s32 | 1152 | 1 | immediate -> RAM operand | 0 |
| grip base | 0x5011a8 (RAM), written 0xfe1103 | RAM word | 392 (360 linked) | 1 read (0xfeb43d; the wet build hooks it) | **already RAM**: write it per car at race start | 0 |
| grip demand, clamp, fall | 0xfeb339..0xfeb4e6 | immediates | 2.18e-5, 64..255, 12 a lf [I, Phase 50] | several | immediates -> RAM operands | 0 |
| slide threshold, build | 0xfed8be/c9, 0xfed8d9 | immediates s16 | 546, L/20 | 3 (+ the wet build's stub) | immediates -> RAM operands, or a hook | 0 |
| squeal start | 0xffa46e | immediate | 364 | 1 (+ the wet build's stub) | keep shared | 0 |
| grass spin-out | 0xfebf0c, 0xfebf1d/25 | immediates | > 200 km/h, \|S\| >= 0x600 | 3 | keep shared | 0 |
| crash speed | 0xfec112, 0xfebc34 | immediates | 280 km/h | 2+ | keep shared | 0 |
| drafting | 0xfecf8e, 0xfecfb7 | immediates f32 | 30 units, 2.5 | 2 | keep shared | 0 |
| the player's "performance" | car table +0x1c (0xfcd395) -> `+0x3c` | f32 | 2.847 (sent to the TGP, 0xfe8b11) | car setup | per car if the TGP's use matters [?] | 0 |

### 1.6 Single tables or constants spread through code [V for the reading sites; I for the switch]

- **Tables, each read at one to four sites through a PC-relative indexed operand** (`table[PC](Rn)`): the torque tables, the
  ratios, the three shift tables, the drag table. A per-car switch: rewrite each site's operand in place to an indexed form
  that reads through a RAM pointer to the chosen car's table (V60 has deferred indexed modes with a 32-bit displacement, the same
  length as the PC-relative form [I, from the V60 operand formats; `vrtools/arcade/v60asm.py` would need the form]), or copy the
  car's tables into one RAM block at race start and point the sites at it. **Cheap: about 1.3 KB of ROM a car without its own drag
  table** (torque x 2 = 1 152 B, ratios and the three shift tables 112 B), **3.3 KB with one**.
- **Immediates in the code** (inverse mass, brake force and clamp, wheelspin threshold, throttle law, slide threshold, the
  steering's 2.847, the yaw divisor, the grip's coefficients): each is one operand of one instruction; an f32 immediate and an
  absolute RAM operand have the same length on the V60 [I], so each can be rewritten in place to read a per-car cell (the RAM
  cost is 4 bytes each). Four of these sites (brake, wheelspin, slide, squeal) and the grip read are **already the weather
  build's hook sites** (`vrtools/arcade/weather/handling.py`: their stubs run the original instructions on the dry path): a
  per-car value there must go into the stub's dry path, not the site.
- **Already in RAM**: the grip base 0x5011a8, written once per game (0xfe1103); a per-car write after it costs one store.
- **What decides top speed is not one number**: it is where torque(rpm) x ratio[7th] meets drag(km/h) (manual 330 km/h at
  15 489 rpm, automatic 328 km/h at 15 358 rpm, §2.2). A faster car needs its torque table (or top ratio) and its drag together.
  The rpm limit 18 000 and the torque table's end at 16 640 rpm bound it: with the arcade's ratios no car can exceed about 355
  km/h (16 640 rpm in 7th: v = 16 640 / (5.655 x 954.93) = 3.08 units/lf) without longer gearing [I, computed].

## 2. The measured baseline (original set, Big Forest, headless MAME 0.289)

### 2.1 The runs [V]

Driver: `autoplay.lua` (coin, Big Forest, gas floored; `VR_MANUAL=1` holds START on the course select: the manual box) with a
scratch logger `out/p95/driving/scripts/drive_log.lua` (one line per logic pass, read at the game's own pass end as
`handling_log.lua` does: gas, brake, gear, rpm, km/h, `+0x44`, `+0x40`, traction, drag `+0x11f`, slipstream, smoke, the four wheel
surface words, L, S, position, road point) and, for the manual box, a scripted shift-up tap whenever the rpm reaches 15 000 (the
automatic's own up-shift point, so the two boxes differ only by their torque tables). Runner `scripts/run.py`; logs
`out/p95/driving/runs/<name>/log.txt`. To keep the field out of the way the gas was held at 0 for the first 900 video frames
after the race start (15.6 s: the field leaves the grid), then floored.

| run | what |
|---|---|
| `auto_str`, `man_str` | standing start, wheel centred (no autopilot), down Big Forest's start straight until the car leaves the tarmac (rel. frame 1274 / 1270, at 291 / 299 km/h) |
| `auto_wait`, `man_wait` | the same start with the autopilot, then laps: the top speed on the clean straights of the second lap |
| `brake_auto` | standing start, at 249 km/h gas 0 and brake 255 to a stop |
| `coast_auto` | standing start, at 249 km/h gas 0 (lift), no brake |
| `auto_bf`, `auto_wait` (first lap), `auto_w2` | the autopilot from the grid lane steers into the lane's walls and the field at the start (§1.4); not used for the curves |
| `field_stand`, `field_drive` | §3.2 |

Each figure below rests on one run (the game is deterministic for the same inputs: `auto_str`, `brake_auto` and `coast_auto`
share their first 590 logged passes, to rel. frame 1180, byte for byte).

### 2.2 Standing start to top speed [V]

Time from the first frame with the gas floored; km/h as the game's `+0x14` (the HUD's figure, §6); gear 1-7.

| t (s) | automatic km/h (gear, rpm) | manual, shift at 15 000 (gear, rpm) |
|---|---|---|
| 0.5 | 31 (1, 6 115) | 31 (1, 6 114) |
| 1.0 | 59 (1, 11 494) | 59 (1, 11 488) |
| 1.5 | 92 (2, 11 731) | 93 (2, 11 849) |
| 2.0 | 117 (2, 14 905) | 120 (3, 11 449) |
| 2.5 | 144 (3, 13 626) | 145 (3, 13 770) |
| 3.0 | 170 (4, 12 857) | 171 (4, 12 955) |
| 3.5 | 197 (4, 14 938) | 198 (4, 15 015) |
| 4.0 | 220 (5, 13 878) | 223 (5, 14 073) |
| 4.5 | 241 (6, 12 956) | 245 (6, 13 173) |
| 5.0 | 256 (6, 13 784) | 262 (6, 14 127) |
| 5.5 | 273 (6, 14 649) | 279 (6, 15 016) |
| 6.0 | 284 (7, 13 327) | 291 (7, 13 689) |

| mark | automatic | manual |
|---|---|---|
| 0-50 / 0-100 km/h | 0.87 s / 1.70 s | 0.87 s / 1.67 s |
| 0-150 / 0-200 km/h | 2.64 s / 3.58 s | 2.61 s / 3.55 s |
| 0-250 / 0-280 km/h | 4.83 s / 5.84 s | 4.66 s / 5.56 s |
| up-shifts (to gear at km/h) | 2@80, 3@121, 4@161, 5@201, 6@241, 7@280 | 2@81, 3@120, 4@161, 5@200, 6@241, 7@280 |
| traction | 0.50 (wheelspin, the floor) through gears 1-2, 0.58 at 2.5 s, 1.0 from 170 km/h | the same, 0.95-0.97 just after the 2-3 and 3-4 shifts |

From 280 km/h on the second lap's straights (`auto_wait`, `man_wait`), 0.5 s steps:
automatic 280, 290, 300, 310, 316, 321, 324, 325, 326, 327, 327, 328 (from 5.6 s on); manual 280, 292, 304, 314, 321, 326, 328,
329, 330 (from 4.0 s on).

**Top speed: automatic 328 km/h (`+0x44` 2.8443 units/lf, 7th, 15 358 rpm); manual 330 km/h (2.868, 7th, 15 489 rpm)**, held
for 7 s and more on each run. Both exceed the car table's "performance" 2.847 (328.0 km/h) only slightly (the manual): the top
speed comes from the torque/drag balance of §1.1, not from a cap [V: no clamp of `+0x44` on the player's path except at 0].

### 2.3 Braking and lifting [V]

- **Full brake** (`brake_auto`, from 249 km/h): `+0x40` = -0.030489 on every logic frame to the stop: the clamp of §1.1 step 7
  (-1820 x 1.675e-5). **3.51 km/h a logic frame = 101 km/h a second, independent of speed and gear; 249 -> 0 km/h in 2.47 s and
  78 units.** The automatic changed down on the way (5 at 241, 4 at 206 .. 1 at 48 km/h).
- **Lift** (`coast_auto`, gas 0 from 249 km/h, automatic): engine braking (-0.7 x torque x ratio) plus drag: -0.0154 units/lf a lf
  at 306 km/h in 6th (1.8 km/h a lf), -0.0135 at 196 km/h in 5th, -0.0161 just after each down-shift; 250 -> 148 km/h in 2.2 s.

### 2.4 What a per-car change will be checked against

The curves above are deterministic: a per-car build can be run with the same script (`scripts/run.py`, the same waits and the same
shift point) and compared frame for frame; the F1 build must reproduce these numbers to the km/h.

## 3. The opponents' pace

### 3.1 What is known, in ten lines (and re-read here)

1. Opponents run the handler 0xfea810; they never run the player's longitudinal, steering, grip or slide code; they are
   positioned by the TGP along their road line [I, Phase 50 §7; formats §15].
2. Each car has a **base performance** `+0x3c`, from the car table (`0xfcd395`, `0xfcd195` with the operator flag; 16 x 0x20,
   `+0x1c` f32), copied at the car setup (0xfe8aee) [V]: **the player 2.847; opponents rising with the car number from 1.736 (car 1) to 2.786 (car 15)**, two pairs equal (read from
   the original set) [V]. It is a target
   speed in units/lf: x 115.2 gives 200 .. 321 km/h (2.847 = 328 km/h, the player's automatic top speed).
3. Each logic frame the **working performance** `+0x48` = min(base, bend limit), the bend limit = 2.847 - 6.7e-5 x (4|dheading| -
   0x1000) when the heading 8 points past the target differs by more than a quarter of 0x1000 (0xfec74c..0xfec7a7) [V]; 2.847 when
   the target is more than 3 points past the cursor (0xfec730..0xfec742: only at the line's wrap in a single-cabinet race, since
   the target is rewritten as cursor + 2 points every lf at 0xfec6c1..0xfec6c9) [V].
4. Then the pass / brake logic (0xfec7ab..0xfeca85, formats §16): for the car ranked ahead (the player through the pointer
   0x40c900) within 7 units, a lane change or a reduction of `+0x48` towards that car's speed (0xfecc38..0xfecc69) [V for the
   write; I for the conditions, formats §16].
5. **The opponents' speed law** (0xfed42a..0xfed52a, new here) [V]: accel = min( (F_opp[km/h] x `+0x48`/2.847 - **drag[km/h]**
   - smoke `+0x11b`) x **1.675e-5**, `+0x48` - v ), not below -0.030489 (the player's brake clamp). F_opp is a table at
   **0xfd1cbb** (512 f32 by km/h: a saw-tooth that imitates gear changes, 3 365 at 0 km/h, about 600-1 000 at 250-320, **0 from
   327 km/h**). The drag table and the inverse mass are the player's own (the same immediates, §1.5).
6. **No rubber band towards the player** [V, measured, §3.2], and **the difficulty level does not touch the field**: the level
   byte 0x501110 is read only by the time-record loader (0xfe48f4) and a debug print (0xfe12a9) [V].
7. Per course: the three originals share the boot ROM's car table [V]; every converted course of v0.5 (Saturn and PS2) has its own
   car table in its race blob, the opponents' floats x `pace` (1.0 on every course today, clamped 1.0..2.847), and its own time
   records x `time_factor` (`race.py`, `tencourse.race_blob_for`, `ps2entry.py`) [V, read in the code].
8. In RAIN the weather build multiplies `+0x48` by 0.97 for every car but the player, at the hook site 0xfec7a7, the store of
   item 3's result (`weather/handling.py` site `opp`, `tune.HandlingTune.opponents`) [V, read in the code].
9. Grids: car i starts 3 road points x (16 - i) behind the table's start point; the player on the left of row 8 (Big Forest
   template) or single file behind the field (Bay Bridge / Acropolis templates) [I, M6 recon §4, Phase 10].
10. On the converted courses the field runs at a third to two thirds of the originals' pace because of the generated AI lines
    and lanes, not because of these numbers [I, Phase 10/11 documents].

### 3.2 Rubber banding, measured [V]

Two headless races on the original Big Forest, identical but for the player: `field_stand` (the player never touches the gas) and
`field_drive` (the autopilot drives; it reached road point 217 by frame 5500 where the median opponent was at 377). The field
trace (`fieldtrace.lua`, every 25 frames) gives each opponent's progress in road points from the start:

| frame | player standing: opponents min / median / max (sum of 15) | player driving: min / median / max (sum) |
|---|---|---|
| 2500 | 8 / 49 / 83 (707) | 8 / 49 / 83 (709) |
| 3500 | 93 / 162 / 225 (2 403) | 93 / 162 / 225 (2 403) |
| 4500 | 180 / 273 / 343 (4 020-4 021) | 180 / 273 / 343 (4 020) |
| 5500 | 264 / 376 / 481 (5 591) | 264 / 377 / 481 (5 592) |

The field does not care where the player is: within one road point after 65 s. The working performances logged (car 1 1.740,
car 8 2.26 / 2.10 in bends, car 15 2.79 / 2.75) are the base floats and the bend limit. Limits: one course, one pair of runs, and
the driving player never caught the field (the brake-for-the-car-ahead rule does react to the player when he is within 7 units).

### 3.3 If the chosen car is 15 % slower or faster: the smallest change that keeps today's racing distance [I unless marked]

- The field's pace is a property of the 15 base floats (and the shared bend limit 2.847, the force table F_opp, the drag table).
  Today the player's car tops out at 2.844-2.868 units/lf and the fastest opponent targets 2.786: the racing distance is the ratio
  of those.
- **One factor at one site does it for a slower car**: scale the working performance `+0x48` of every car but the player by the
  chosen car's factor K at the store 0xfec7a7 (it already carries the weather's x 0.97 hook: K x 0.97 in rain). Because the store
  comes after the min with the bend limit, straights and bends scale together; because F_opp is multiplied by `+0x48`/2.847 at
  0xfed46c, the field's acceleration scales with it. Cost: one f32 per car (or a per-car K cell written at race start) and a
  multiply that the weather build's stub already performs [V, the site and the stub exist; I, the effect].
- **A faster car (K > 1) needs more than the factor**: F_opp is 0 from 327 km/h [V], so no opponent can pass about 326 km/h
  whatever its target; at K = 1.15 the fastest opponent would target 369 km/h. The F_opp read (0xfed47f, indexed by km/h) must
  then read a longer table or `km/h / K` (one site), and the drag at those speeds (the shared drag table, 512 entries to 511 km/h)
  must allow it. The bend limit's 2.847 (0xfec742, 0xfec78d) is scaled by K already when the factor is applied after the min.
- **Better than per-course tables**: per-course car tables exist only for the converted courses (the originals read the boot
  ROM's), so per-car car tables would mean 64 bytes x every race blob (pack 2: 3 courses x 2 directions, plus the originals' reverse
  blobs) x 4 extra cars and a new path for the originals' normal races; the one factor is 5 floats.
- **What else must follow K**: the clock (a car 15 % slower needs extensions about 1/0.85 = 1.18 times longer, §4.1), the
  steering's speed term (the player's 2.847 immediates, §1.3: a faster car steers differently above 328 km/h), the HUD and sound
  scales (§6). The opponents' own speed law shares the drag table and the inverse mass with the player (§1.5): a per-car change of
  those two by patching them in place would change the whole field too, which is in fact what "the whole field in the player's
  car" asks for, if their F_opp is changed with them.
- **"Whole field in the player's car" does not mean the field drives like the player**: the opponents' physics is a separate,
  simpler law (target speed, a force table by km/h, no gears, no grip, no slide). Giving them the chosen car's character means
  choosing their K (and F_opp) per car, not running the player's model for them [V for the two laws; I for the conclusion].

## 4. The times

### 4.1 The clock, the start time and the checkpoint extensions

- The race clock `0x50116c` (s32) counts **logic frames**, shown on the HUD as seconds of 32 (2080 shows "65" and lasts 72 real
  seconds); it is decremented once a logic frame; below 0 the game is over (0xfe487b) [I, M6 recon §1; the unit agrees with the
  measured 28.76 lf/s].
- The start time and the extensions are one **time record** of 24 u32 (`initial, ext[1..23]`), the k-th checkpoint of the race
  (across laps) adding `ext[k]` (0xfea418..0xfea426); the record is chosen by the loader from `[variant][data index]` and the level
  `[0x501110]` (the operator's difficulty) and kept at `0x501968` (formats §14, `race.py`) [V, read in the code; values read from
  the sets by `out/p95/driving/scripts/times.py`]:

| course (PS2 Tracks set) | start time, levels 0-3 | extensions (level 0) | checkpoints (road points) |
|---|---|---|---|
| Big Forest (original) | 2080 / 1920 / 1760 / 1600 | 331 every checkpoint (levels 2-3: 342, 354) | 0, 120, 230 |
| Bay Bridge (original) | the same | 331 (342, 354) | 0, 112, 221 |
| Acropolis (original) | the same | 457 (468, 468) | 0, 210, 423 |
| Island | the same | 306, 200, 240 by sector (scaled from the template by sector length) | 0, 129, 208 |
| Mountain | the same | 377, 280, 208 | 0, 163, 284 |
| Beltway (and its four hidden copies) | the same | 335, 359, 273 | 0, 141, 292 |

  The three PS2 courses' records sit in their race blobs (program ROM, one blob per course and direction: `race_blob_layout`,
  12 records of 96 bytes each); the originals' in the boot ROM (`0xfcd5b9` normal, `0xfcd5c5` operator variant, `0xfcd5d1`
  linked) [V].
- A car with another pace needs other extensions: the clock is per course, not per car. The cheapest per-car change is a factor
  on the extension where it is added (one site, 0xfea418..0xfea426) or on the start time where the loader writes it (0xfe4013 /
  0xfe401a); five cars x 13 records per course would otherwise multiply the race blobs [I].

### 4.2 The best-time tables in battery RAM (v0.5 PS2 Tracks set, tag "S-RAM CHECK OK P2")

Measured on a copy of the set, 40 s of boot and attract on an empty battery RAM, the saved file decoded (`runs/ps2_boot`) [V]:

| address | bytes | what |
|---|---|---|
| 0x40e000, 0x40e240, 0x40e480 | 3 x 576 | the originals' tables (ids 0-2: Bay Bridge, Acropolis, Big Forest), 24 entries of 24 bytes |
| 0x40e6c0..0x40e6cf | 16 | their slot words |
| 0x40e6d0 | 18 | the magic `S-RAM CHECK OK P2` |
| 0x40e6e4, 0x40e744; 0x40f010 | 3 x 96 | the originals' reverse tables (ids 17-19), 4 entries |
| 0x40e800..0x40e9ff | 512 | the game's bookkeeping |
| 0x40ea00, 0x40ec40, 0x40f100 | 3 x 576 | Island, Mountain, Beltway (ids 3-5) |
| **0x40f340, 0x40f580, 0x40f7c0, 0x40fa00** | **4 x 576** | **ids 6-9: the four hidden copies of Beltway, initialised, never raced** |
| 0x40ee80, 0x40eee0, 0x40ef40 | 3 x 96 | the reverse tables of Island, Mountain, Beltway (ids 10-12) |
| **0x40efa0, 0x40fc70, 0x40fcd0, 0x40fd30** | **4 x 96** | **ids 13-16: the hidden entries' reverse tables** |
| 0x40fc40..0x40fc6c | 45 | slot words, the selected id, the shown id, the attract counters |
| 0x40fd90..0x40fdbb | 44 | reverse slots, tag `REV4`, two cells, tag `ORG4` |
| 0x40fe00..0x40fecf | 208 | the stack's margin (Phase 35) |

- **Free (0xff, never written in that run): 0x40e7a4 (92 bytes), 0x40f070 (144), 0x40fdbc..0x40fdff (68): about 304 bytes**,
  plus a few bytes in small gaps. **Reserved but unused in this pack: the hidden entries' 4 tables and 4 reverse tables, 2 688
  bytes** (they belong to entries the wheel cannot reach; reusing them means changing the initialiser's and the setter's arrays)
  [V for the layout; I for "never raced": the entries are past the wheel's last band].
- An entry: rank, the race time (`0x501168`, logic frames) at +4 and +0x10, at **+8 the camera view used most** (0..3, from the
  counters 0x501d04..0x501d10, written at 0xfc4111..0xfc4153), at +0xc the player's `+0x171` (a road point, 0xfc4158), at +0x14
  the three letters [V]. **The ranking page prints the name, the time and a picture chosen by +8** (four maps 0x2f267f, 0x2f26a9,
  0x2f26d3, 0x2f26fd blitted by 0xff9436 at 0xfc3e5c..0xfc3e91) [V]. Lap times are kept in work RAM (`0x501b7c[lap]`) for the
  race, not in battery RAM [I, M6 recon §2].
- **What five cars would need** (pack 2: 6 courses x 2 directions = 12 tables a car) [I, arithmetic]:

| scheme | new battery RAM | fits pack 2? |
|---|---|---|
| A: one table per course and direction as today, the car stored in the entry (+0xc, unread by the page) and shown as a fifth icon beside the view's | 0 | yes (records then compare cars) |
| B1: each extra car its own best time only (1 entry) per course and direction | 4 x 12 x 24 = 1 152 | yes, in the hidden entries' room |
| B2: each extra car 2 entries | 2 304 | yes, in the hidden entries' room |
| B3: each extra car 4 entries (as the reverse tables) | 4 608 | **no** (about 2 990 bytes are free or reusable) |
| B4: full copies (24 normal + 4 reverse) | 16 128 | **no** (the persistent part is 8 KB in all) |

- **Where a record and the name entry would have to know the car** [V for the sites]: the race end's record test 0xfc40ce (the
  weather build's `wxgate` already sits there and skips the record in RAIN), the qualify test and insert 0xfc40eb..0xfc4207, the
  setter 0xfc4208 (the project's: it picks the table by ranking id, + 7 / + 17 in reverse), the name entry's setter call
  (0xfc4226 / 0xfc422d), and the attract's ranking page (0xfc3c33, the title 0xfc3cff, the row printer 0xfc3e26..0xfc3e91). Scheme
  A changes only the insert (one store) and the row printer (one blit); scheme B adds car ids to the setter's arrays (ids 20+).

## 5. Where a CAR SELECT screen fits (v0.5 PS2 Tracks set)

### 5.1 The screens between the coin and the green light, in order

| mode `[0x501139]` | screen | timer `[0x50113c]` (one count a logic frame, shown as timer >> 5) | source |
|---|---|---|---|
| 0x0a, 0x0f | game start; the select set-up (layers cleared, bank 0 mapped, the select screens' characters and palettes uploaded) | - | Phase 26 recon §5.1 [I] |
| 0x10 | **course select** (the wheel; **START held here is the manual box**: 0xfc31e4 writes 0x501936 from START every lf up to the course lock) | 0x280 at state 0 (20 counts); lock on a gas edge or at <= 0x20 | [V 0xfc31e4; I timer, Phase 26] |
| 0x10 | **COURSE DIRECTION** (`dirsel`, entries with a reverse variant) | 0x140 (10 counts) | `dirscreen.DIR_TIMER` [V code] |
| 0x10 | the direction's lock look held `hold_frames`, then **COURSE WEATHER** (`wxsel`) | `ScreenTune.timer` (10 counts) | `weather/screen.py` [V code] |
| 0x10 | the lock handler 0xfc277c, then 0xfc27be: 198 video frames to the load | 0x20 | Phase 26 / weather findings [I] |
| 0x11, 0x12, 0x13/0x14 | race load, grid and READY (timer 0x80), race | - | [I, Phase 26 §5.1] |

**The SHIFT MODE SELECTOR is not in this chain**: it runs only instead of the course select when the operator fixes the course
(`[0x501103]` != 0) [V, 0xfc267e's branch as Phase 26 read it; the screen's code 0xfc2974..0xfc2b7d]. In normal play the transmission
is START held at the course lock, and nothing after the course lock touches 0x501936 (`dirscreen.py`: `dirsel` never writes it).
All the screens are the select entity's handler (one entity at `[0x501318]`), chained by rewriting its handler word `+0xa`.

### 5.2 How the two added screens were inserted, and what each costs [V, read in the code and the weather findings]

- **Chaining**: the course lock's handler 0xfc277c is entered next lf; its `mov.w #FC27BE, A[R25]` (LOCK_SITE) became `jsr dirlock`,
  which hands the entity to `dirsel`; `dirsel`'s lock writes `mov.w #FC277C, A[R25]`, whose immediate the weather build changed to
  `wxsel` (same length); `wxsel` holds the direction's look, opens COURSE WEATHER, and its lock hands the entity back to 0xfc277c,
  which installs 0xfc27be: the race loads in the course lock's 198 frames after the last lock. State 0 of mode 0x10 calls `dirclear`
  (the direction word cleared whenever a select screen starts); `bankdemo` clears it on the attract's and linked play's loads.
- **Drawing**: a screen draws in phases, one per logic frame (layer 0 cleared, the checker, the title and labels, the pictures into
  the slots' character blocks, the badge), because doing it all in one pass overran the frame (Phase 26 stage 3); the first pass
  waits for the video frame's end (`origpic.FIRST_WAIT`). Its busiest pass (the first, the frame-end wait) is **18.83 ms against
  the display list's 18.9 ms deadline** (weather findings, stage 1): no 3D is drawn on that pass.
- **Costs**:

| | program ROM | data bank 0 (graphics) | RAM |
|---|---|---|---|
| COURSE DIRECTION | routines in the directory image (0x278d70.., shared, 10 045 bytes reserved) + "direction screen's block" 0x2be8b0, 5 968 bytes (dirgfx: arrows, caption, draw rows) | none of its own (the slot blocks' characters are rewritten at run time) | the direction word 0x502294..0x502297 (flag, phase, armed, shown) |
| COURSE WEATHER | screen code 1 432 (block 1 472) + pieces 644 + 492 + 1 012 = 3 580 | 2 472 + 1 212 = 3 684 | nothing new (the direction word's third byte holds the weather byte from the lock on) |

- **Room left for a third screen in the PS2 Tracks set** (`scripts/room.py` on the copy: erased 0xff runs outside the weather's
  blocks, pack 1's reserved blocks and the spawn-list slots) [V for the runs; I that the pack's layout reserves none of them]:
  - program ROM: **79 882 bytes** in runs of 96+ bytes (0x2b3ad6 42 634, 0x28a33c 20 452, 0x2823b0 7 424, 0x2855e0 7 232,
    0x27f240 1 420, 0x2be660 592, 0x2dff80 128). Pack 2 has far more than pack 1 (about 2.1 KB) because its three PS2 courses and
    four hidden copies leave the Saturn courses' blobs unused. The directory image's own bound (7 300 bytes of routines) is the
    tighter limit for routines that must sit there; a new screen's code need not.
  - data bank 0 (graphics, mapped on the select screens): **29 080 bytes** in runs of 256+ (0x1f9bb0 24 416, 0x1de418 3 624,
    0x1dfbf0 1 040).
  - boot ROM: 5 498 bytes in runs of 96+ (0xfdf520 2 784, 0xfff6e0 1 984, 0xfe700c 512, 0xffef26 218).
  - RAM: the direction word is full (four bytes, four meanings). A car index (one byte, plus one for a stepping latch) needs a cell
    that survives the race load and the race and is cleared with the word: **no free work-RAM byte has been surveyed** [?]. The
    bytes 0x502298..0x50229f are not named in the original boot or program ROM listing as absolute operands [V], but they lie
    0x148 past the select entity's object buffer 0x502150 [V, 0xfc2897], so a write tap through a game is needed before using them.
    The storm's RAM 0x520000..0x53efff is untouched in a DRY game but zeroed by the carrier at every storm load [I, weather findings].

### 5.3 Can a selection screen draw a 3D car? [V for the mechanism; I for a car]

- The select screens' pictures are **tiles**, not polygons: three 128-character slot blocks rewritten per wheel step (`select.py`,
  Phase 26 §5.3). The brief's "course pictures as polygon objects" does not match the code.
- But the select screens already draw one **3D object every logic frame**: the yellow cursor frame. 0xfc2880: push the TGP matrix
  (command 0x2800000), the view (0x8000000), translate (0x9000000) by (0, 22, 0) and by the entity's position, rotate (0xa000000) by
  0x4000, scale (0x9800000: 0.77, 1.0, 0.81), then `jsr 0xff84a2` with the object list 0x2e04b0, and pop (0x3000000)
  (0xfc28ab..0xfc296c). 0xff84a2 is the game's generic object drawer (the start gantry's and the props' too, formats §7, §14).
- So a car model can stand on a selection screen and turn: the same sequence with the car's object list (the car table's model
  pointers, program ROM 0x2e0bc0..) and a yaw that grows each lf [I]. Its records (the arcade car: 386 + 4 x 47) are far under the
  10 500 a frame; its time cost on a select pass was not measured, and the first pass of a screen must stay free of it (18.83 ms
  of 18.9) [?]. Whether the select screen's view and lighting suit a model seen from close was not checked [?].

### 5.4 Reading the steering, and choosing among five with a digital stick

- **The threshold scheme** (`dirscreen.py`, `weather/screen.py`) [V, code]: R10 = (wheel `[0x501060]` + previous `[0x50106c]`) >> 1,
  -127..127 (R10 is about 1.72 x (port - 128), clamped near ports 54 and 202: Phase 90 recon §14.3). Armed once R10 <= 0x1c on one
  lf; the right-hand choice while armed and R10 > 0x1c (COURSE WEATHER adds a hysteresis of 4). Doing nothing keeps the left choice.
  The lock: a gas **edge** (`[0x501078]` = 0xffff for one lf when the pedal crosses half travel upward) or the countdown.
- **Two choices fit the stick's three positions; five do not.** The owner's thumbstick sits at 0, 128 or 255 almost always and
  jumps between them in 1-3 frames (Phase 90 §14.2, the recordings replayed) [I from that document].
- **A stepping selection for five** (Phase 90 §14.3 option 2, planned for the course wheel, not built): a push past +T moves the
  index up one, past -T down one, and nothing more happens until the stick has come back inside a smaller band (a latch). Needs:
  the index byte and the latch (1-2 RAM bytes, §5.2's open question), a routine of the size of `dirsel` (a few hundred bytes), the
  redraw on each change (the picture or the 3D car, the label), and a start position (the F-1, so doing nothing keeps today's car).
  Five entries are at most four pushes; at the 1-3 frames a push the 10-count timer is ample [I]. If the course wheel gets the same
  stepping routine, the two can share it.

## 6. What else knows the car's pace

- **Speedometer** (0xff533b..0xff5375) [V]: the HUD prints `+0x14` (km/h) as three digits (printer 0xff8f88, tile row 0x701604)
  and the string at 0xfd3faa after it. A number, not a dial: any car's speed up to 999 shows correctly.
- **Gear display** (0xff5307..0xff5334) [V]: in the manual mode only, `+0x156` + 1 as one digit. A car with fewer gears shows its
  own count; the manual box's cap at 7 is the immediate `cmp.w #6` at 0xfedc20 (per car if a car has another count).
- **Tachometer** (0xff51e7..0xff5272) [V]: a 3D needle (object list 0x2e0080 through 0xff84a2) turned by (`+0x15e` - 6 000) x 1.365
  + 0x8000 (immediates 0x1770 at 0xff521b, f32 at 0xff5237; command 0xb000000): a quarter turn from 6 000 to 18 000 rpm, the
  smoothed rpm `+0x15e` (§1.2). A second routine at 0xff5273 reads `+0x15e` the same way (another view's gauge) [I]. A car with
  another rev range needs its rpm mapped onto this scale, or the dial's art and these immediates changed.
- **Engine sound** (0xffa389..0xffa3f0) [V]: level = (rpm `+0x15a` clamped 2 000..18 000 - 2 000) x 127 / 16 000, 1..127, written
  each frame as 0xc000 | level to the sound channel 0x503004. The pitch follows the physics rpm linearly; a car with other ratios
  or another redline sounds different only through its rpm (the weather build's `engine` hook adds its wheelspin note here). The
  squeal (0xffa443..) follows L (§1.3).
- **Attract mode**: the demo car runs the opponents' handler, not the player's physics [I, Phase 50 §1, measured there]; between
  demos the player handler runs with the car standing. The demo's engine sound comes from an rpm the attract synthesises
  (0xfc0f85..0xfc0fe4: `+0x15a` stepped and clamped 500..16 000, copied to `+0x15e`) [V]. **The attract runs are not input
  tapes**: no recorded inputs drive the player's model, so a different car cannot break them [I].
- **Linked play** [I, Phase 50 §3.2, §8; M6 recon]: grip base 360 (0xfe1153), 20 laps, the linked time records (`0xfcd5d1`), a
  position handicap on the grip demand (0xfeb527, more than one cabinet) and tyre wear in linked Grand Prix (0xfe901e). The car
  table's operator variant (`0xfcd195`, `[0x40dc8c]`) has other bodies, and the test menu has a car colour setting (Phase 35
  recon's runs: "orange car") [I]. A car choice would have to be the same on every linked cabinet: keep linked play on the F-1
  (the weather and direction screens are skipped there for the same reason).
- **Other readers of 2.847**: the f32 2.847 is an immediate at 9 sites and 1/2.847 at 4 [V]: the player's steering (2), the
  opponents' bend limit and force scale (3), and a routine that writes a car's `+0x48` capped at 2.847 (0xfe9abf..0xfea052; the
  post-goal AI drive of the player's car or the put-back glide: not identified) [?]. A car faster than 328 km/h would meet that
  cap there.
- **The player's "performance" 2.847** in the car table goes to `+0x3c` and to the TGP (command 0x0180 at 0xfe8b11, and `+0x38` =
  2.847 / 80) [V]; what the TGP does with the player's value was not found [?].
- **Tests and tools**: the project's MAME tests drive with fixed frame numbers and the autopilot (which lifts by steering angle,
  not by speed); a faster or slower car moves every race-driving test's frames (the weather findings show how a 2 us change moved
  the autopilot's line) [I].

## 7. What five cars with their own driving need from the program

### 7.1 The patch points

| # | point | where | what | mark |
|---|---|---|---|---|
| 1 | the car index | a RAM byte (and a latch for stepping) | written by CAR SELECT, 0 = the F-1; cleared by `dirclear` and `bankdemo` so the attract, the operator's fixed course and linked play keep the F-1 | [I]; the byte's address [?] (§5.2) |
| 2 | race-start setup | after the grip base write (0xfe1103) and the car setup (0xfe8a91) | copy the chosen car's parameter block into RAM cells (or point the table pointers), write the grip base 0x5011a8 | [I] |
| 3 | torque | 0xfed073, 0xfed092 | two table reads through a per-car pointer (576 B a table a car) | [V sites] |
| 4 | gearing | 0xfed07c, 0xfed09b, 0xfed252; 0xfedae9, 0xfedaf7; 0xfedb29, 0xfedb95, 0xfedc3c, 0xfedc84; the gear cap 0xfedc20 | ratios, shift points, rescale, gear count | [V sites] |
| 5 | mass, drag | 0xfed20e (+ 0xfed4c1 the opponents'), 0xfed0bc (+ 0xfed499) | inverse mass and air drag; shared with the field's law unless split | [V sites] |
| 6 | brake, traction, throttle law | 0xfed153, 0xfed178/83; 0xfed190, 0xfed1a6, 0xfed1b9, 0xfed1da/e5; 0xfed014, 0xfed02d | immediates to RAM operands; the brake and wheelspin sites are also the wet build's hook sites (the per-car value in the stub's dry path and in the wet routine) | [V sites; I the rewrite] |
| 7 | steering, grip, slide | 0xfeb1f1, 0xfeb21a, 0xfeb2a0; 0x5011a8 (RAM); the grip demand's constants in 0xfeb339..0xfeb4e6; 0xfed8be/c9 | steering speed term, yaw rate, understeer, slide threshold | [V sites, except the grip demand's: I, Phase 50] |
| 8 | the field | 0xfec7a7 (the wet build's `opp` stub) | `+0x48` x K_car for every car but the player; for K > 1 also the F_opp read 0xfed47f (index km/h / K or a longer table) | [V site; I effect] |
| 9 | the clock | 0xfea418..0xfea426 (extension added) or 0xfe4013/0xfe401a (start time) | a per-car factor | [V sites (M6 recon); I factor] |
| 10 | records | 0xfc4158 (the insert's store of +0xc) and the row printer 0xfc3e5c..0xfc3e91 | the car in the entry and a car icon (scheme A), or more tables in the hidden entries' 2 688 bytes (B1/B2) | [V sites; I schemes] |
| 11 | HUD and sound | 0xff521b/0xff5237 (tach scale), 0xffa395.. (sound range) | only if a car's rev range differs from 6 000-18 000 | [V sites] |
| 12 | CAR SELECT | the select entity's chain after COURSE WEATHER's lock (`wxsel`'s hand-back to 0xfc277c) | a third screen as the weather's: phases, a stepping chooser, optionally a turning 3D car through 0xff84a2 | [V mechanism; I fit] |

A per-car parameter block (the scalars of 1.5 and the three small tables) is about 100 bytes plus 1.2 KB of torque tables, plus 2 KB
if a car has its own drag table; five cars about 7-17 KB of program ROM, well inside pack 2's 80 KB of erased runs [I, arithmetic].

### 7.2 Open risks

- **[?] The TGP's use of the player's 2.847** (command 0x0180, `+0x38`): if it bounds the player's motion, a faster car needs it
  changed in the car table's player entry (one float, per course for the converted courses' blobs).
- **[?] The 2.847 cap at 0xfe9abf..0xfea052** (the post-goal drive or the glide) for a car above 328 km/h.
- **[?] The wall scrape's speed rule** (0xfec152..0xfec268): it ate almost all of the drive at 119 km/h; how it scales with a
  heavier or more powerful car is unknown.
- **[I] Immediates rewritten to RAM operands**: same length is expected from the V60 operand formats, but `v60asm` has not been
  checked for the deferred/indexed absolute forms; the fallback is a jump-stub per site (as the weather build does), costing a few
  cycles a site.
- **[I] The field's law is not the player's**: "the whole field in the player's car" can only be the field's K (and F_opp, drag)
  per car; their cornering is the shared bend limit, not grip.
- **[I] Frame time**: the changes add a few instructions a logic frame; the select screen's first pass is 0.07 ms under the
  deadline and must not draw the 3D car.
- **[V] The weather build hooks eight sites in this code, five of them on these numbers** (brake, wheelspin, slide, grip, the field's `+0x48`): every per-car value there must be applied in both the dry path and
  the wet routine (whose rain values are absolute: e.g. the rain brake clamp -1583 is the F-1's -1820 / 1.15).
- **[I] Balance**: today's racing distance comes from 15 floats tuned for the F-1; a slower car with K applied keeps the distance,
  a faster one also needs F_opp; the clock per car; all of it needs the owner's driving.
