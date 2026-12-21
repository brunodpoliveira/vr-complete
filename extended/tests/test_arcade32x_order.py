"""vr-complete (GitHub issue 8): the arcade32x pack has the two 32X courses in the order of the 32X game, Highland before
Sand Park (deluxe32x.COURSES, the grids at 15F000 and 161000). No ROM."""
from vrtools import deluxe32x
from vrtools.arcade import pack


def test_the_32x_courses_are_in_the_order_of_the_32x_game():
    names = [e.name for e in pack.ARCADE32X.slots if getattr(e, "source", None)]
    order = [name for name, _, _ in deluxe32x.COURSES if name in names]
    assert names == order == ["HIGHLAND", "SAND PARK"]


def test_the_tgp_slots_follow_the_entries():
    slots = [e.tgp_slot for e in pack.ARCADE32X.slots if getattr(e, "source", None)]
    assert slots == [3, 4]


def test_a_new_battery_tag_clears_the_times_of_the_old_order():
    # (the best times of the old order, Sand Park as entry 3, must not show under Highland: his word "Reset")
    assert pack.ARCADE32X.magic != b"S-RAM CHECK OK DX\x00"
    others = {pack.PACK2_MAGIC, pack.MIXED_MAGIC, pack.UNIFIED_MAGIC, pack.CUSTOM_MAGIC}
    assert pack.ARCADE32X.magic not in others
