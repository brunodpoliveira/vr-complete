# Custom tracks

A custom track is a folder with three files. The builder makes an arcade course from it, and the custom pack has the three arcade courses and your tracks.

This is a first version (roadmap M11).

## The quick way: the tracks folder of the program

1. Open the menu of the program, then **Courses**. The row **Custom tracks** shows the path of your tracks folder (`tracks` in the data folder of the program). Press Enter on the row one time to make the folder.
2. Put the folder of each track in that tracks folder.
3. Start the program again. It builds the set by itself while you play, in about 2 minutes for each track. The row shows the progress, or the reason when a track cannot be a course.
4. On the row **Course set**, choose **Arcade and custom tracks** and press Enter.

When you change a file of a track, the program builds the set again at its next start.

## The files of a track

| File | What it is |
| --- | --- |
| `track.obj` and `track.mtl` | The model, as a Wavefront OBJ file with its material file. It is what the player sees, and its road is the ground for the cars. |
| `line.txt` | The line of the course. Not necessary when the model has an object with the name `line`. |
| `track.ini` | The settings. Not necessary: each setting has a default. |
| `fork.txt` | The line of a fork. Not necessary. See "A fork". |

## The model

- The y axis is up. A unit is a metre. Set `scale` in `track.ini` when your model has other units.
- A face has three corners or more.
- The game draws a face from its front only: the side from which its corners go anticlockwise, as in each OBJ file. Make sure that the front of each face is toward the driver: the road and the ground up, a wall toward the road, a building out. A face that has its back toward the driver is not drawn. If the faces of your model are not made this way, set `both sides = yes`.
- The model has no textures. The colour of a face is the diffuse colour of its material (`Kd` in the material file).
- The model can have 14,000 triangles at most, 256 materials at most, and a size of 1,900 metres at most.
- The lap must be 2,100 metres or longer. On a shorter lap the other drivers of the arcade game do not keep their line after their first lap.
- Make the road about 30 metres wide. The roads of the arcade courses have this width: Big Forest 33 metres, Acropolis 27 and Bay Bridge 25, with their kerbs. A road of a real width (10 to 15 metres) is narrow in the game: the cars do not have room to pass.

The name of a material says what a face is for the cars:

| The name starts with | The face is |
| --- | --- |
| `road`, `tarmac`, `asphalt`, `kerb`, `curb` | The road. |
| `grass`, `sand`, `verge`, `dirt`, `gravel` | Ground beside the road. It slows the car. |
| Each other name | A part of the picture only. A car does not stand on it. |

A wall goes at each edge of the ground by itself. So a car cannot leave the road and its verges, and a hole in the road is a wall around the hole.

The arcade game has one road for its drivers. A second route for the player is possible: see "A fork". A pit lane is possible: see "A pit lane".

## A fork

A fork is a second route that leaves the road and joins it again later. Only the player can take it. The other drivers keep the road of the line.

1. Make the second route in the model: faces of road material, with ground beside them, as for the road.
2. Join the route to the road at its two ends with road faces, so a car can drive in and out.
3. Give the line of the route in the file `fork.txt`: a row `x z` (or `x y z`) for each point, in the frame of the model, as in `line.txt`. Or make an object with the name `fork` in the model, made of edges, as one open line.
4. Start the line on the road where the route leaves it, and end it on the road where the route joins it. Each end must be 8 metres or less from the line of the course.

The builder finds the race direction of the fork by itself. A track can have 4 forks: `fork.txt`, `fork2.txt`, `fork3.txt` and `fork4.txt`, or objects with names that start with `fork`.

On the fork, the race counts the lap as on the road beside it. So the checkpoints and the laps count on the fork too. When the fork is shorter than the road, the player gains time on it.

The ground between the two routes can be grass: a car can drive on it from one route to the other. Or leave a gap in the ground there: then a wall stands at each edge of the gap.

`tools/vr/custom/sample_track.py OUT_FOLDER "FORK LONG" 2.4 --fork` writes a sample track with a fork of 570 metres on the right of the road, with grass between the two routes. The road of the fork is 20 metres wide.

Limits of this version:

- A fork must not go across the start line.
- The builder finds the road of the fork by its place: road faces beside the road, past its edge, and nearer to the line of the fork than to the line of the course. Keep the road of the course the same width beside the fork. Use faces of 20 metres or less where the fork leaves the road.
- Each point of the line of the fork must be over the ground. A fork that goes far from the road (more than about 40 metres) can come near another part of the course: keep 60 metres or more between them.

## A pit lane

A track can have a pit stop, as Big Forest and Acropolis have. In the pit stop the game drives the car to the pit box, the crew changes the tyres or repairs the car, and then the player drives on. A race gives two pit stops.

1. Make the lane in the model: faces of road material beside the road of the race.
2. Keep the lane apart from the road for 120 metres or more, with a pit wall between them. The pit wall is a gap with no ground: the builder puts a wall at the edge of the ground, as at each other edge. To see a wall there, fill the gap with faces of a material that is a part of the picture only, for example `pit_wall`.
3. Put the near edge of the lane 13 metres or more from the line. Make the lane 4 metres wide or more.
4. Join the lane to the road at its two ends with road faces, so a car can drive in and out.
5. Add the setting `pit` to `track.ini`: the start and the end of the stretch that holds the lane, as parts of the lap, and the side of the lane. For example `pit = 0.92 0.05 left` for a lane from 92 % of the lap, through the start line, to 5 % of the lap.

The builder finds the lane in that stretch. The pit box is at the middle of the part of the lane that is apart from the road. When the car drives onto the start of that part, the pit stop starts. The builder stops with a message when the stretch has no such lane.

`tools/vr/custom/sample_track.py OUT_FOLDER "PIT LONG" 2.4 --pit` writes a sample track with a pit lane on the left of the start straight, and a lap of 3,358 metres. A test race on it made a pit stop.

Do not put grass between the road and the lane in the place of the gap. The builder gives the road of the race a verge out to the end of the ground beside it. Over the lane, that verge takes the car, and the pit stop does not start.

Limits of this version:

- The ground beside the lane, on its other side, is not a part of the collision of the course. A car that leaves the lane there goes off the course, and the game puts it back on the road.
- The reverse race of the track has a pit stop only when the builder finds a second pair of lane pieces for it. If not, the reverse race has no pit stop. No test race made a pit stop in a reverse race.
- A lane that starts near the start line is in the way of the cars that start on the grid. In a test, the test driver passed other cars on the left at the start, drove into the lane and got a pit stop.
- On a sample with a lap of 2,243 metres and a lane, one other driver stood still before the start line after its first lap. On the same sample with a lap of 3,358 metres, no driver stood. The cause is not known. Make a track with a lane 3,000 metres long or longer.
- The game puts the crew round a car that points in the direction of the start line. On a lane in another direction, the crew stands turned about the car. A lane beside the start straight is correct.

## The line

The line says where the course goes. The builder puts the start and finish line at its first point, and the race goes along the order of its points.

- `line.txt` has a row for each point: `x z`, or `x y z`, in the frame of the model.
- Or the model has an object with the name `line`, made of edges (`l` rows in the OBJ file), as one closed line.
- The line is closed: the last point connects to the first one.
- Each point must be over a face of the road or of the ground beside it.
- 8 points are the least. A point for each 15 to 25 metres is sufficient: the builder makes a smooth curve through the points and makes the tight corners round.
- When the race goes the wrong way, set `reverse line = yes`.

## The settings

`track.ini` has a row `key = value` for each setting. A `#` starts a comment.

| Setting | Default | What it is |
| --- | --- | --- |
| `name` | The folder name | The name on the wheel and in the race: capital letters, digits and spaces, 13 at most. |
| `host` | `bay bridge` | `bay bridge`, `acropolis` or `big forest`: the arcade course that gives its sounds and its race times. Do not use `big forest` in this version: the view at the start of the race is wrong with it. |
| `level` | `medium` | `beginner`, `medium` or `expert`: the word of the course in the rankings. |
| `laps` | `5` | The laps of a race, 1 to 20. |
| `scale` | `1` | The units of the model for one metre. |
| `checkpoints` | `0.33, 0.66`, or `0.5` for a lap below 3,000 metres | The places of the checkpoints, as parts of the lap. 1 to 4 checkpoints. Each one must be 560 metres or more from the start line, along the lap, in each direction. |
| `round` | `26` | The length of line, in metres, that makes one point of the rounded line. 0 keeps the line as it is. |
| `reverse line` | `no` | `yes` when the points of the line go against the race direction. |
| `sky` | `70 120 200 220 230 250` | The colour of the sky at the horizon and at the top: six numbers, red, green and blue two times. |
| `pit` | `none` | The pit lane: the start and the end of its stretch as parts of the lap, and its side (`left` or `right`), for example `0.92 0.05 left`. See "A pit lane". |
| `both sides` | `no` | `yes`: the game draws each face from both sides. Use it only for a model whose faces do not all have their front toward the driver. Then a face seen from its back can come in front of nearer faces, for example a wall of a tunnel seen from outside. |

## Build the pack with the builder

This is the way without the program, for a test.

1. Put each track in its own folder, all in one folder. The pack has the tracks in the order of the folder names, 12 at most.
2. Run the builder from the folder `extended`:

   ```
   python3 -m vrtools build --roms ROM_FOLDER --pack custom --custom TRACKS_FOLDER --out OUT_FOLDER
   ```

3. The builder stops with a message when a track cannot be a course. The message names the file and says what to change.

The custom pack does not need the Saturn disc or the PS2 disc. With `--ps2` and `--saturn` (and `--deluxe` for the 32X ROM), it also gets the cars of the pack with all courses. The program gives the discs by itself when it has both disc packs. Then the custom pack also has the championship, with a Custom Cup of its tracks, and RELODY.

## A sample

`tools/vr/custom/sample_track.py OUT_FOLDER` writes a complete sample track: a road of 30 metres over low hills, with trees, three buildings and a ring of mountains. Its first corner is a right-hand corner, which shows that a model keeps its left and right in the game.

## Real circuits

The program comes with ten real circuits as finished tracks, in the folder `circuits` beside the program (`tools/games/vr/circuits` in the repository). They make a course set of their own, apart from your custom tracks. The set has the three arcade courses and the ten circuits, and it needs no disc.

1. Open **Menu > Courses** and press Enter on the row **Real circuits**. The build runs while you play. Ten tracks take much longer than the other sets.
2. On the row **Course set**, choose **Arcade and real circuits** and press Enter.
3. On **Menu > Game > Race clock**, choose **No time limit**. The laps are longer than the laps of the arcade courses, and the arcade clock ends the race in the first or second lap.

| Track | Real lap | Lap in the game | Pit lane | Known by |
| --- | --- | --- | --- | --- |
| INTERLAGOS | 4,308 m | 4,301 m | Left | The hills, the grandstands of the start straight |
| MONACO | 3,332 m | 5,271 m | Right | The harbour, the tunnel, the walls |
| SUZUKA | 5,807 m | 5,210 m | Right | The bridge of the figure of eight, the big wheel |
| SPA | 6,995 m | 5,989 m | Right | The climb after the first corner, the woods |
| MONZA | 5,794 m | 4,735 m | Right | The gravel traps, the grandstands, the park |
| LE MANS | 13,612 m | 4,489 m | Right | The tyre bridge, the long straights |
| COTA | 5,502 m | 5,299 m | Left | The climb to the first corner, the tower |
| LAGUNA SECA | 3,601 m | 3,593 m | Left | The drop of the corkscrew, the dry hills |
| FUJI SPEEDWAY | 4,554 m | 4,545 m | Right | The long straight, the volcano |
| AUTOPOLIS | 4,633 m | 4,623 m | Left | The gravel traps, the hills |

The line of each circuit comes from OpenStreetMap, and the heights come from the SRTM elevation model. The objects beside the road come from OpenStreetMap too: the grandstands, the buildings, the woods and the gravel traps stand at their real places. The road of the game is wider than the real road, so an object near the road stands farther out. The distance boards, the arrow boards, the marshal posts and the billboards have no real places: the script puts them where a circuit has them. No object has a name or a mark of a company.

Each track has a road of 28 to 30 metres (Monaco: 24 metres), kerbs in the corners, verges and a barrier at the edge. The real roads are 9 to 15 metres wide: in the game the cars did not have room to pass on them. Where two parts of a circuit come near each other, first the verge and then the road get narrower, down to the real width. Monaco has walls at the edge of the road, a tunnel and the harbour. Suzuka crosses itself on a bridge.

Each track has a pit lane beside its start straight, on the side of the real pit lane, with the pit building behind it. A race gives two pit stops. The lane is not the real lane of the map data: the real lanes do not keep to the rules in "A pit lane".

The map of the arcade game is 2,048 units wide, so a large circuit is smaller in the game:

- Suzuka, Spa, Monza and COTA have a scale in their `track.ini`.
- Le Mans has a real lap of 13.6 kilometres. The script keeps each corner, its direction and its order, and makes the straights shorter than the corners. So the shape on the map is not the exact shape of the circuit. The start straight keeps its length, so the pit lane has room. The tight corners are wider than the real ones, and the hills have half their height.
- Monaco is 1.6 times larger than the real circuit (scale 0.625). At its real size, the other drivers stopped in its hairpins for half of the race.

The maps of Laguna Seca, Fuji Speedway and Autopolis have no start line. The script puts it beside the middle of the pit lane.

### Make the circuits again

`tools/vr/custom/real_track.py` makes the ten folders. The names of the circuits are `interlagos`, `monaco`, `suzuka`, `spa`, `monza`, `le-mans`, `cota`, `laguna-seca`, `fuji` and `autopolis`.

1. Download the data (about 1 minute for each circuit):

   ```
   python3 tools/vr/custom/real_track.py fetch spa SOURCE_FOLDER
   ```

2. Make one track, or all ten:

   ```
   python3 tools/vr/custom/real_track.py make spa OUT_FOLDER SOURCE_FOLDER
   python3 tools/vr/custom/real_track.py all OUT_FOLDER SOURCE_FOLDER
   ```

A folder that the script makes is also a normal custom track: you can put it in your tracks folder and change it.

A set has room for 12 tracks. The builder has two bank copies for the host `bay bridge` (4 and 7) and one for `acropolis` (5). In a test, four large tracks fitted in one bank copy, and five did not. Bank 7 takes two tracks at most, because the rain keeps its data in the upper half. So six large tracks fit on `bay bridge` and four on `acropolis`. When the builder stops with "no free run of N bytes in bank 5", give some tracks another host.

The tracks contain map data from OpenStreetMap: © OpenStreetMap contributors, under the Open Database License (ODbL) 1.0, https://www.openstreetmap.org/copyright. The heights are SRTM GL1 data of NASA and USGS, in the public domain. When you share a track folder, keep the attribution line in its files. `NOTICE.md` has the details.
