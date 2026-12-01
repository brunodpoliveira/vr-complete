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

## The model

- The y axis is up. A unit is a metre. Set `scale` in `track.ini` when your model has other units.
- A face has three corners or more.
- The model has no textures. The colour of a face is the diffuse colour of its material (`Kd` in the material file).
- The model can have 14,000 triangles at most, 256 materials at most, and a size of 1,900 metres at most.
- The lap must be 2,100 metres or longer. On a shorter lap the other drivers of the arcade game do not keep their line after their first lap.

The name of a material says what a face is for the cars:

| The name starts with | The face is |
| --- | --- |
| `road`, `tarmac`, `asphalt`, `kerb`, `curb` | The road. |
| `grass`, `sand`, `verge`, `dirt`, `gravel` | Ground beside the road. It slows the car. |
| Each other name | A part of the picture only. A car does not stand on it. |

A wall goes at each edge of the ground by itself. So a car cannot leave the road and its verges, and a hole in the road is a wall around the hole.

The arcade game has one road. Do not make a pit lane or a second route in this version.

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

`tools/vr/custom/sample_track.py OUT_FOLDER` writes a complete sample track: a road over low hills, with trees, three buildings and a ring of mountains. Its first corner is a right-hand corner, which shows that a model keeps its left and right in the game.

## Real circuits

`tools/vr/custom/real_track.py` makes three real circuits as custom tracks: Interlagos, Monaco and Suzuka. The line of each circuit comes from OpenStreetMap, and the heights come from the SRTM elevation model.

1. Download the data (about 1 minute for each circuit):

   ```
   python3 tools/vr/custom/real_track.py fetch interlagos SOURCE_FOLDER
   ```

   Do this for `monaco` and `suzuka` too.

2. Make the three track folders in your tracks folder:

   ```
   python3 tools/vr/custom/real_track.py all TRACKS_FOLDER SOURCE_FOLDER
   ```

Each track has the road of the real width, kerbs in the corners, verges, a barrier at the edge, stands, a pit building, buildings and trees. Monaco has walls at the edge of the road, a tunnel and the harbour. Suzuka crosses itself on a bridge.

Two tracks have a scale in their `track.ini`:

- Suzuka is larger than 1,900 metres. Its scale of 1.086 makes the lap 5,340 metres in the game.
- Monaco is 1.6 times larger than the real circuit (scale 0.625). At its real size, the other drivers stopped in its hairpins for half of the race.

| Track | Real lap | Lap in the game | Size in the game | Triangles |
| --- | --- | --- | --- | --- |
| INTERLAGOS | 4,301 m | 4,301 m | 1,466 by 1,850 m | 9,830 |
| MONACO | 3,294 m | 5,271 m | 1,880 by 1,880 m | 8,005 |
| SUZUKA | 5,798 m | 5,340 m | 1,880 by 1,702 m | 12,868 |

Known limits:

- The laps are longer than the laps of the arcade courses, and the race clock of the arcade game is too short for them. The race ends in the first or second lap. Set the row **Race clock** to **No time limit** to drive the full race.
- Monaco and Suzuka have the host `acropolis`. In a test, four large tracks with this host fitted in one pack, and five did not. When the builder stops with "no free run of N bytes in bank 5", give some tracks another host.

The tracks contain map data from OpenStreetMap: © OpenStreetMap contributors, under the Open Database License (ODbL) 1.0, https://www.openstreetmap.org/copyright. The heights are SRTM GL1 data of NASA and USGS, in the public domain. When you share a track folder, keep the attribution line in its files. `NOTICE.md` has the details.
