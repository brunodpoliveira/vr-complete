# Notice

vr-complete has four parts. Each part keeps its own license.

| Part | Where | License | Copyright line |
| --- | --- | --- | --- |
| The runtime, from [model1-recomps](https://github.com/svera/model1-recomps) | Each file that is not in `extended/` or `third_party/` | MIT: [LICENSE](LICENSE). The code from MAME in it stays under the BSD-3-Clause license of MAME. | Copyright (c) 2026 mr-finster |
| The course builder, from [Virtua Racing Extended](https://github.com/ppeltriaux/virtua-racing-extended) | `extended/` | MIT: [extended/LICENSE](extended/LICENSE) | Copyright (c) 2026 Pascal Peltriaux |
| The changes and the new files of this project | In the two parts above, and in `docs/` and `tools/` | MIT: the text below | Copyright (c) 2026 Bruno Daniel |
| Other software | `third_party/` | The license in the folder of each component | The line in that license |

The two MIT licenses above stay in the tree with no change. A copy of this project, or of a package of it, must keep the three copyright lines and the license text.

A package has the file `LICENSES.txt` with all these notices. `tools/release/licenses.sh` writes it.

## No game data

This repository and its packages have no game program, no ROM data and no disc data. The player gives their own copies. This project has no connection to Sega.

## Map data of the real circuits

The script `tools/vr/custom/real_track.py` makes tracks of ten real circuits from open data. The folder `tools/games/vr/circuits` has the ten finished tracks, and the packages have a copy of it. The downloaded data is not in the repository. A track folder contains data from these sources:

| Data | Source | License | Attribution |
| --- | --- | --- | --- |
| The line, the width, the bridges and the tunnels of each circuit, and the places of the buildings, the grandstands, the woods and the gravel beside it | [OpenStreetMap](https://www.openstreetmap.org), through the Overpass API | [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | Map data © OpenStreetMap contributors, https://www.openstreetmap.org/copyright |
| The heights of the road and of the land | SRTM GL1 (NASA and USGS), through the [OpenTopoData](https://www.opentopodata.org) API | Public domain | None necessary. The track files name it. |

A track folder is a produced work of the OpenStreetMap database. When you share a track folder, keep the attribution line in its files (`track.ini`, `track.obj`, `track.mtl` and `line.txt` have it). The file `line.txt` holds the line of the circuit as points. If you share it apart from the model, share it under the ODbL 1.0. The names of the circuits say which place a track shows. This project has no connection to the circuits or to their owners.

The names of the tracks are the names of the places: a district of São Paulo, a country and a city. They do not use the name of a race or of a company.

## The license of the changes and the new files of this project

MIT License

Copyright (c) 2026 Bruno Daniel

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
