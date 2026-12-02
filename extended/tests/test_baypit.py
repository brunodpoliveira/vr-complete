"""vr-complete (docs/ROADMAP.md, report 12): the pit stop on Bay Bridge (`vrtools.arcade.baypit`) and the pit setting of a
custom track (`vrtools.custom.pit_lane`)."""
import subprocess
import sys
from pathlib import Path

import pytest

from vrtools import custom
from vrtools.arcade import baypit, baypitsign, pack
from vrtools.arcade.course import collision_map, course_table, segments
from vrtools.arcade.patch import PatchError
from vrtools.arcade.romset import RomSet
from vrtools.arcade.tgp import decode_collision, slot_table

SAMPLE = Path(__file__).resolve().parents[2] / "tools" / "vr" / "custom" / "sample_track.py"


def test_only_the_packs_of_this_project_have_the_bay_bridge_pit():
    assert not pack.SATURN.bay_bridge_pit and not pack.PS2.bay_bridge_pit and not pack.MIXED.bay_bridge_pit
    assert pack.UNIFIED.bay_bridge_pit and pack.UNIFIED_DELUXE.bay_bridge_pit


def test_the_pit_pair_is_the_left_part_of_the_wide_quads_before_the_line(romset_zip):
    rs = RomSet.from_zip(romset_zip)
    assert baypit.check(rs)                                      # the stock set has no pit pair
    out, quad, box = baypit.install(rs)
    assert (quad, box) == (baypit.PAIR[0], baypit.BOX)
    assert baypit.check(out) == []
    before, after = decode_collision(rs, baypit.BAY_BRIDGE), decode_collision(out, baypit.BAY_BRIDGE)
    assert len(after.quads) == len(before.quads)
    assert [i for i in range(len(before.quads)) if before.quads[i] != after.quads[i]] == [542, 543, 544, 660, 661, 662, 663]
    assert slot_table(out)[baypit.SLOT] != slot_table(rs)[baypit.SLOT]
    entry = course_table(out)[baypit.BAY_BRIDGE]
    old, new = segments(rs, entry), segments(out, entry)
    assert [(a.index, b.road_point, b.flag) for a, b in zip(old, new) if a != b] == [(542, 405, 66), (543, 407, 66)]
    # each cell lists the same quads as before but for the seven, and the box lies on tarmac that is not the pair
    cells0, cells1 = collision_map(rs, entry), collision_map(out, entry)
    for cell in range(len(cells0)):
        a = set(before.lists.get(cells0[cell], [])) - {542, 543, 544, 660, 661, 662, 663}
        b = set(after.lists.get(cells1[cell], [])) - {542, 543, 544, 660, 661, 662, 663}
        assert a == b, cell
    x, _, z, heading = box
    assert heading == 0 and not any(_inside(after.quads[i], x, z) for i in baypit.PAIR)
    assert any(_inside(after.quads[i], x, z) for i in range(len(segments(out, entry))))
    with pytest.raises(PatchError):
        baypit.install(out)                                       # the quads are not the stock ones any more


def _inside(q, x, z):
    xs, zs = [c[0] for c in q.corners], [c[2] for c in q.corners]
    return min(xs) <= x <= max(xs) and min(zs) <= z <= max(zs)


def test_the_pit_setting_of_a_custom_track(tmp_path):
    folder = tmp_path / "t"
    folder.mkdir()
    (folder / "track.ini").write_text("pit = 0.92, 0.05 left\n")
    assert custom.read_settings(folder).pit == (0.92, 0.05, -1)
    (folder / "track.ini").write_text("pit = none\n")
    assert custom.read_settings(folder).pit is None
    for wrong in ("pit = 0.9 left", "pit = 0.2 0.2 left", "pit = 0.1 0.2 up", "pit = 1.2 0.2 right"):
        (folder / "track.ini").write_text(wrong + "\n")
        with pytest.raises(custom.CustomError, match="pit"):
            custom.read_settings(folder)


def test_the_sample_track_with_a_pit_lane(tmp_path):
    subprocess.run([sys.executable, str(SAMPLE), str(tmp_path / "pit"), "PIT RING", "1.6", "--pit"], check=True, capture_output=True)
    course = custom.course_source(tmp_path / "pit")
    assert set(course.paths) == {"NORMAL", "PIT01", "PIT00"}
    assert course.custom_report["pit_lane_points"] >= 40          # 3 metres a point: 120 metres or more
    # the same model with the lane on the other side of the setting has no lane there
    ini = tmp_path / "pit" / "track.ini"
    ini.write_text(ini.read_text().replace(" left", " right"))
    with pytest.raises(custom.CustomError, match="no pit lane"):
        custom.course_source(tmp_path / "pit")


def test_the_pit_sign_stands_before_the_pit_in_a_spawn_list_of_its_own(romset_zip):
    """Report 26: the sign's object, its colour words and Bay Bridge's new spawn list (the game's entities, then the sign)."""
    import struct
    from vrtools.arcade.colours import colour_table
    from vrtools.arcade.polyrom import decode_object, quads
    from vrtools.arcade.spawn import decode_spawn_list
    from vrtools.arcade.tencourse import ORIGINALS
    rs = RomSet.from_zip(romset_zip).with_room(program=True)
    game = decode_spawn_list(rs, ORIGINALS[baypit.BAY_BRIDGE].spawn_table)
    table = baypitsign.install(rs, ORIGINALS[baypit.BAY_BRIDGE].spawn_table)
    assert baypitsign.check(rs, table) == []
    ents = decode_spawn_list(rs, table)
    assert ents[:-2] == game and ents[-2].handler == ents[-1].handler == baypitsign.LAMP   # (the sign, then the marks)
    assert decode_spawn_list(rs, ORIGINALS[baypit.BAY_BRIDGE].spawn_table) == game          # the game's list stays
    word, tex, size, _ = struct.unpack("<4I", rs.read_v60(baypitsign.BLOCK[0], 16))
    words = [colour_table(rs).entry(q.tex_adr) for q in quads(decode_object(rs.polygons, word, size), tex)]
    assert set(words) == {baypitsign.WHITE, baypitsign.RED, baypitsign.GREY}
    word, tex, size, _ = struct.unpack("<4I", rs.read_v60(baypitsign.BLOCK[0] + 16, 16))
    words = [colour_table(rs).entry(q.tex_adr) for q in quads(decode_object(rs.polygons, word, size), tex)]
    assert set(words) == {baypitsign.WHITE, baypitsign.YELLOW}                            # (the marks: the line, the brackets)
    assert ents[-2].z < min(c[2] for i in baypit.PAIR for c in baypit.pit_quads(decode_collision(rs, baypit.BAY_BRIDGE))[i].corners)
    with pytest.raises(PatchError):                                                       # one sign: its block is written
        baypitsign.install(rs, ORIGINALS[baypit.BAY_BRIDGE].spawn_table)
