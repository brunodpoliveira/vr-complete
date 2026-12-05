"""Linked play, stage A1: the vote's rule (vrtools/arcade/link/vote.py), the one the leader's settle routine runs: the pick most members
made wins, a tie is drawn among the tied picks only, each with the same chance (design D3 goal 3). No MAME, no game data."""
import collections
import itertools

from vrtools.arcade.link import vote


def test_the_most_picked_wins_and_a_tie_is_drawn_among_the_leaders_only():
    for n in (2, 3, 4):
        for picks in itertools.product(range(6), repeat=n):
            count = collections.Counter(picks)
            lead = tuple(sorted(p for p, c in count.items() if c == max(count.values())))
            won = [vote.settle(picks, r) for r in range(vote.DRAW_RANGE)]
            assert vote.leaders(picks) == lead
            assert all(won.count(p) == vote.DRAW_RANGE // len(lead) for p in lead)      # each tied pick the same chance; no other pick ever


def test_the_fields_and_the_range():
    assert vote.FIELDS == ("entry", "direction", "weather", "car")
    assert all(vote.DRAW_RANGE % n == 0 for n in (1, 2, 3, 4))
