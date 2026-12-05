"""Linked play, stage A5: folders prepared by `vrtools link` (vrtools/mame/session.py) link and race in MAME (the stage plan
docs/superpowers/plans/2026-12-02-linked-stage-A5-session.md, sections 2 and 5). Two cabinets on the loopback, each started from its
prepared folder as its start file starts it (its own command, from its own folder, with its own settings file), with only the
headless arguments and the test driver added (tests/linked.py's `run_group(..., prepared=...)`). Needs MAME, VR_ROMDIR and
VR_PS2_DISC (skips without them; FAILS under VR_REQUIRE_REFERENCE_SETS=1); runs with VR_MAME_JOBS of 2 or more."""
import os
import shutil

import pytest

from tests import linked
from tests.link_votes import WATCH, check_vote
from vrtools.arcade.link import vote
from vrtools.mame import ring, session

DISC = os.environ.get("VR_PS2_DISC")


@pytest.fixture(autouse=True)
def _inputs():
    from tests.reference_sets import missing_input, required_ps2_disc, required_romset_zip
    if shutil.which("mame") is None:
        missing_input("needs MAME")
    required_ps2_disc()
    required_romset_zip()


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


def test_prepared_folders_link_and_race(std, tmp_path):
    ports = ring.free_ports(2)                                  # two free ports on the loopback, held until the ring has ended
    try:
        cabs = [session.Cabinet(ring.LOOPBACK, port) for port in ports]
        folders = session.prepare(std, cabs, tmp_path / "folders")      # std has never been run: its settings from a first boot
        picks = [linked.Cab(entry=3, direction=1, weather=1, car=3, watch=WATCH),      # every field differs: four draws
                 linked.Cab(entry=4, direction=0, weather=0, car=0, watch=WATCH)]
        runs = linked.run_group(std, tmp_path / "run", picks, 90, prepared=folders)
    finally:
        ring.release_ports(ports)
    assert [r.rom_dir for r in runs] == folders
    assert [r.link_id for r in runs] == [ring.MASTER, ring.SLAVE], "the roles prepare wrote, read from each folder"
    assert all(r.link_frame is not None for r in runs), "both cabinets linked"
    check_vote(runs, vote.FIELDS)
