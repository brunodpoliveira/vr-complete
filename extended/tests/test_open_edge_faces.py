"""cardir.open_edge_faces (GitHub issue 4 of vr-complete): a face with an edge that no other face shares is a plate, and the
GO KART draws it from both sides. The faces of a closed part share each edge, and they stay one-sided."""
from vrtools.arcade.cardir import SATURN_CARS, SATURN_OPEN_FRAME, open_edge_faces
from vrtools.convert.geometry import WorldQuad


def quad(*p):
    return WorldQuad(tuple(tuple(float(v) for v in c) for c in p), (255, 255, 255))


def cube():
    """The 6 faces of a unit cube: each edge has two faces."""
    v = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return [quad(*(v[i] for i in s)) for s in sides]


def test_a_closed_part_has_no_open_faces():
    assert open_edge_faces(cube()) == set()


def test_a_plate_beside_a_closed_part_is_open():
    plate = quad((3, 0, 0), (4, 0, 0), (4, 1, 0), (3, 1, 0))
    assert open_edge_faces(cube() + [plate]) == {6}


def test_two_plates_that_share_one_edge_are_both_open():
    a = quad((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))
    b = quad((1, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0))
    assert open_edge_faces([a, b]) == {0, 1}


def test_a_triangle_with_a_repeated_corner_counts_three_edges():
    tri = quad((0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 0))
    assert open_edge_faces([tri]) == {0}


def test_only_the_go_kart_is_an_open_frame():
    assert SATURN_OPEN_FRAME == tuple(f"Saturn {file}" for file, _, name in SATURN_CARS if name == "GO KART")
