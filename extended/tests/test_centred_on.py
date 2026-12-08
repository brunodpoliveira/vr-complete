"""convert.ps2course.centred_on (a 32X course: the sections measured from the racing line of the game). The walls are
distances from the centre, both > 0. His report of 2026-12-08: the left wall moved the wrong way, and on Highland a wall
stood up to 8 units inside the drawn tarmac on the left side."""
from vrtools.convert.ps2course import Section, centred_on


def section():
    # heading +z: the right-hand lateral is +x. Tarmac from x = -10 to 10, walls at x = -12 and x = 12.
    return Section((0.0, 0.0), (0.0, 1.0), 5.0, -10.0, 10.0, 5.0, 5.0, -11.0, 11.0, 12.0, 12.0, -10.0, 10.0)


def test_a_centre_to_the_right_keeps_each_wall_in_its_place():
    s = centred_on(section(), (3.0, 0.0))
    assert (s.left, s.right) == (-13.0, 7.0)
    assert (s.wall_left, s.wall_right) == (15.0, 9.0)        # the walls stay at x = -12 and x = 12
    assert (s.ground_left, s.ground_right) == (-14.0, 8.0)
    assert (s.kerb_left, s.kerb_right) == (-13.0, 7.0)


def test_a_centre_to_the_left_keeps_each_wall_in_its_place():
    s = centred_on(section(), (-4.0, 0.0))
    assert (s.left, s.right) == (-6.0, 14.0)
    assert (s.wall_left, s.wall_right) == (8.0, 16.0)


def test_a_missing_wall_stays_missing():
    from dataclasses import replace
    s = centred_on(replace(section(), wall_left=None), (3.0, 0.0))
    assert s.wall_left is None and s.wall_right == 9.0
