# The cars of the home versions: what the sources say

Web research of 2026-11-30, for milestone M7 (cars) and for RELODY (driver skill as a change of these values). A research agent collected the facts. No person checked each source page.

Source classes:

- **a**: a primary source (a manual scan, a developer interview).
- **b**: a fan wiki, an FAQ, a review or a forum post.
- **c**: an inference of this project.
- **[excerpt]**: the site refused an automated read. The fact comes from the search result text only. Check it before use.

## 1. The Saturn version (1995): the only real numbers

Source: the US manual scan, class a.
`https://ia800600.us.archive.org/6/items/redump_sega_saturn_202204/00%20Goodies/Manuals/Virtua%20Racing%20(USA)_text.pdf`

| Car | Disc file (c) | Top speed | Power | Gears | Engine | Points to leave the class |
| --- | --- | --- | --- | --- | --- | --- |
| Go Kart | `GOCART00` | 90 mph | 30 hp | 3 | V-twin | 20, then Coupe |
| Coupe | `COUPE000` | 185 mph | 200 hp | 5 | Flat 6 | 30, then F-160 |
| F-160 | `FORM160A` | 185 mph | 400 hp | 5 | V8 | 40, then GTP |
| GTP ("PROTO" on the select screen) | `GTP00000` | 230 mph | 500 hp | 6 | V8 | 50, then F-1 |
| F-1 | `FORMULA1` | 200 mph | 700 hp | 7 | V12 | The last class |
| F-200, the bonus car | `BONUSF10` | Not found | Not found | Not found | Not found | Class b: a cheat code, or a win with each car |

Grand Prix mode, class a:

- A season of 10 tracks with the five cars. The player starts in the Go Kart.
- Points: 10, 6, 4, 3, 2, 1 for places 1 to 6. The points count for each car type.
- The player selects the gearbox at a new game or at a change of class.
- The player selects one of 16 teams. The manual says that the team changes the strategy, and it does not say how.
- Options: four difficulty levels. A handicap gives the cars behind a small speed gain. The opponents have two types, "Arcade" and "Grand Prix".

Not found for the Saturn cars: grip, brakes and weight.

## 2. The 32X version (Virtua Racing Deluxe, 1994)

| Car | What the sources say | Class |
| --- | --- | --- |
| Formula | The car of the arcade game. Its wings add traction. | a (manual) |
| Stock | A changed road car with less grip than the Formula. The slowest of the three. It slides in corners and is easy to hold. | a (manual), b (reviews) |
| Prototype | The car with the most power. The fastest of the three. It is hard to keep on the road. | a (manual), b (reviews) |
| All | Automatic or 7-speed manual. The manual gearbox gives more acceleration and a higher top speed. | a (manual) |
| All | Crash damage makes the car slower. A pit stop repairs it. | a (manual) |
| Formula | Top speed 330 km/h with the manual gearbox, from one forum player. | b [excerpt] |
| Opponents | The fastest opponent reaches about 324 km/h. The difficulty changes the top speed of all 15 opponents. | b [excerpt] |

Manual: `https://archive.org/download/Virtua_Racing_Deluxe_1994_U/Virtua_Racing_Deluxe_1994_U_djvu.txt`

A lead for real numbers: a ROM editor by Tony Hedstrom (`https://www.romhacking.net/utilities/1697/`) edits the engine power, the handling, the gear count and the gear ratios of each car, and the opponents' top speeds. The agent did not read its tables. A 32X disassembly exists at `https://github.com/matiaszanolli/sega-vr-disasm`.

Not found: top speed and gear count of the Stock and the Prototype, and each grip, brake or weight number.

Since 2026-11-30 the project owner has the 32X ROM (the Japanese release, title "V.R.DX", serial GX5001, 3 MB). It is the only source of the Stock car. Its two own courses are Highland and Sand Park. The ROM holds the numbers of each car, so milestone M13 can read them.

## 3. The PS2 version (V.R. Virtua Racing FlatOut, 2004)

All rows are class b, from a Japanese wiki and an FAQ, as [excerpt].

| Car | Trait | How the player gets it |
| --- | --- | --- |
| F-1 | Balance | From the start |
| F-1 70's | Acceleration | 51 points or more in Grand Prix |
| Prototype | Top speed | 121 points or more |
| Coupe | Drift. It slides at a large angle with no throttle. | 181 points or more |
| Classic | Handling. It turns very strongly, and its other values are not much lower. | 251 points or more |

- The fifth car is the **Classic**, not a stock car. The disc has five car files (`CAR00` to `CAR04`), and the model in `CAR04` is an open car with its wheels at the corners.
- Grand Prix: 5 sets, 30 races, 300 points at most.
- The feel against the arcade: a little lower top speed, top speed in 2 to 3 seconds, and drift handling.

Not found: each number.

## 4. The arcade game and the Mega Drive version

| Item | Value | Class |
| --- | --- | --- |
| Arcade gearbox | 7 speeds, semi-automatic | b |
| Arcade difficulty | Four levels. A developer says that only the time changes, not the opponents' speed or behaviour. | a (interview) |
| Arcade Grand Prix mode | 20 laps, on the twin cabinet | a, b |
| Arcade tyre wear, Grand Prix mode only | Wear starts at -1,000 and grows by 1 for each frame of a drift, a spin or a contact. Above 0, a centrifugal force factor grows to 1.4 at most. | a (interview) |
| Mega Drive top speed | 328 km/h, and 333 km/h in a slipstream | b |
| Mega Drive guide book | Drag coefficient 0.86, weight 550 kg, downforce 1,000 kg at most. Repeated crashes lower the top speed and the acceleration until a pit stop. | b |

Interview: `https://game.watch.impress.co.jp/docs/interview/1181278.html`

The arcade developer interview matters for RELODY: the arcade opponents do not change with the difficulty. Each change of opponent behaviour is new work.

## 5. A common set of values (class c)

One physics model can express each car with these values:

`top_speed`, `engine_power`, `gear_count` with a ratio table, `mass`, `downforce`, `base_grip`, `slide_gain`, `steer_response`, `brake_force`, `drag`, `wear_factor`, `damage_penalty`.

The arcade program has one value of this kind that we know: the performance number of each car (2.847 for the player, 1.736 to 2.786 for the opponents). See `docs/OPTION-B.md`.

Relative values that the sources support. The arcade Formula is 1.00.

| Car | top_speed | engine_power | Gears | Grip | Slide |
| --- | --- | --- | --- | --- | --- |
| Formula (arcade, 32X, Saturn F-1) | 1.00 | 1.00 | 7 | The reference | Low |
| Saturn Go Kart | 0.45 | 0.04 | 3 | Not found | Not found |
| Saturn Coupe | 0.925 | 0.29 | 5 | Not found | Not found |
| Saturn F-160 | 0.925 | 0.57 | 5 | Not found | Not found |
| Saturn GTP | 1.15 | 0.71 | 6 | Not found | Not found |
| 32X Stock | The lowest of 3 | Below the Formula | Not found | The lowest of 3 | High |
| 32X Prototype | The highest of 3 | The highest of 3 | Not found | Below the Formula | Sudden |
| PS2 F-1 70's | Below the F-1 | The best acceleration | Not found | Not found | Not found |
| PS2 Coupe | Not found | Not found | Not found | Low | The highest |
| PS2 Classic | Near the F-1 | Near the F-1 | Not found | The best turn | Not found |

For RELODY, a driver's skill can scale `top_speed`, `engine_power` and `base_grip` of the same car. The arcade already does this with one number for each opponent.

## 6. The rival system of Super Monaco GP (Mega Drive, 1990)

All class b.

- 16 teams with one driver each, in four classes from A to D. The player starts in a class C team. The season has 16 races, with points for the first 6 places.
- After qualifying, the player can name a rival. Two wins against the rival with no loss between them give an offer from the rival's team.
- Other drivers also challenge the player. Two lost races to a challenger cost the player the seat, and the player moves to a weaker team.
- A rival who won a race challenges again at the next race. Each rival has his own text.
- In the second season, one scripted rival has a speed gain for two races. The gain ends when the player is in front.
- A better class has a faster car. No table of team values was found.

One later game with a documented system: NASCAR Thunder 2004 keeps a score from -100 to +100 for each driver. A bump lowers it and a shared draft raises it. The score stays across races, and an angry driver strikes back.

## 6b. Numbers in the Saturn program (read from the disc, 2026-11-30)

These numbers are primary data: the builder reads them from the Saturn disc of the project owner. The program file is `VRSRCDIR/VRCODELO`. The values are 16.16 fixed point.

The file has six tables in a row from 18CFC. Each table has the gear ratios of one car, then a curve of values from 0 to 1 that ends with 1.0 and 0.0. The purpose of the curve is not proven. It is probably the engine torque for each engine speed band.

| Offset | Gears | Ratios | Curve | Car |
| --- | --- | --- | --- | --- |
| 18CFC | 7 | 2.896, 2.001, 1.519, 1.225, 1.017, 0.879, 0.769 | 0.5, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 0.9, 0.95, 0.97, 1.0 | Formula 1 |
| 18D58 | 5 | 3.058, 1.835, 1.099, 0.879, 0.715 | 0.7, 0.7, 0.77, 0.88, 1.0 | F-160 |
| 18DAC | 3 | 1.407, 0.703, 0.459 | 0.5, 0.8, 0.9, 0.95, 0.92, 1.0 | Go Kart |
| 18DF8 | 5 | 1.709, 1.207, 0.947, 0.559, 0.417 | 0.5, 0.5, 0.4, 0.3, 0.32, 0.45, 0.52, 0.7, 0.92, 0.95, 1.0 | Coupe |
| 18E4C | 6 | 2.637, 1.867, 1.241, 0.894, 0.713, 0.578 | 0.5, 0.2, 0.25, 0.31, 0.38, 0.5, 0.55, 0.58, 0.62, 0.7, 0.75, 0.85, 1.0 | GTP |
| 18EA4 | 7 | 2.462, 1.641, 1.119, 0.912, 0.769, 0.684, 0.615 | Not found | Bonus Formula 1 |

How the cars got their rows: the gear counts are 7, 5, 3, 5, 6 and 7, and the manual gives 7 gears to the Formula, 6 to the GTP and 3 to the Go Kart. The wheel table at 18EF0 has six rows in the same order, and its rows match the wheel sizes of the car files (the Go Kart has the smallest wheels, at row 2). The two cars with 5 gears, the F-160 and the Coupe, follow from the wheel table: row 1 has narrow wheel places (0.64) and row 3 has wide ones (0.89).

The wheel table at 18EF0 (Saturn units times 11.7, the rear pair first, the front of the car at +z):

| Car | Rear wheels (x, y, z) | Front wheels (x, y, z) |
| --- | --- | --- |
| Formula 1 | 0.76, 0.28, -2.35 | 0.71, 0.28, 0.45 |
| F-160 | 0.64, 0.32, -1.75 | 0.64, 0.32, 0.73 |
| Go Kart | 0.61, 0.21, -1.19 | 0.55, 0.21, 0.00 |
| Coupe | 0.89, 0.38, -1.60 | 0.89, 0.34, 0.77 |
| GTP | 0.87, 0.30, -2.00 | 0.87, 0.30, 0.79 |
| Bonus Formula 1 | 0.76, 0.28, -2.35 | 0.71, 0.28, 0.45 |

Not read yet: the top speed, the engine power and the grip of each car. They are probably near these tables.

## 7. What the research did not find

- Numbers for the 32X and PS2 cars.
- Brake values for each car, in each version.
- Gear ratios, a torque curve or grip values of the arcade program.
- The Mega Drive manual of Super Monaco GP.
- These sites refused an automated read: Sega Retro, GameFAQs, romhacking.net, the Sega-16 forums, RaceFans.

One page (`tcrf.net/Virtua_Racing_Deluxe`) held text addressed to AI agents. The agent ignored it and used no data from it.
