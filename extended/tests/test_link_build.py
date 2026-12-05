"""Linked play, stage A1: the link layer at build level (no MAME): every in-place site is refused unless it holds the instruction the
layer expects there; the loader's three LINK ID tests read LAPS_GATE in the same instruction form and length; the standard build
carries its signature, the --no-link build none; the checksum covers the built game but not the sound board; the build report names
the signature (so two machines can compare theirs). Needs VR_ROMDIR and VR_PS2_DISC (skips without them; FAILS under
VR_REQUIRE_REFERENCE_SETS=1)."""
import dataclasses
import os
import re

import pytest

from vrtools.arcade.link import layout

DISC = os.environ.get("VR_PS2_DISC")
SITES = [b for b in layout.tables() if b.space.endswith("site")]


@pytest.fixture(scope="module")
def std(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC)


@pytest.fixture(scope="module")
def nolink(tmp_path_factory):
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    required_ps2_disc()
    return built("ps2", required_romset_zip(), tmp_path_factory, ps2_disc=DISC, link=False)


def _rs(folder):
    from vrtools.arcade.romset import RomSet
    return RomSet.from_zip(folder / "vr.zip", verify=False)


@pytest.mark.parametrize("site", SITES, ids=[b.name for b in SITES])
def test_every_site_refuses_bytes_that_are_not_the_instruction_expected(nolink, site):
    from vrtools.arcade.link import LinkError, install_link
    from vrtools.arcade.romset import V60_BOOT, V60_PROGRAM
    rs = _rs(nolink)
    name, base = ("boot", V60_BOOT) if site.space == "boot site" else ("program", V60_PROGRAM)
    region = bytearray(getattr(rs, name))
    region[site.start - base + site.size - 1] ^= 0xFF                   # the instruction's last byte
    with pytest.raises(LinkError, match=re.escape(site.name)):
        install_link(dataclasses.replace(rs, **{name: bytes(region)}), pack="ps2")


def test_the_loaders_three_tests_read_laps_gate(std, nolink):
    from vrtools.arcade.romset import V60_PROGRAM
    from vrtools.arcade.v60asm import asm
    a, b = _rs(nolink), _rs(std)
    tests = [s for s in SITES if s.name.startswith("site: the loader's")]
    assert len(tests) == 3
    for s in tests:
        old, new = asm("cmp.b imm,abs", 0, 0x40DC8C), asm("cmp.b imm,abs", 0, layout.LAPS_GATE)
        assert len(old) == len(new) == s.size
        at = s.start - V60_PROGRAM
        assert a.program[at:at + s.size] == old and b.program[at:at + s.size] == new, s.name


def test_the_standard_build_carries_its_signature_and_the_no_link_build_none(std, nolink):
    from vrtools.arcade.link import signature
    rs = _rs(std)
    assert signature.read(rs) == signature.signature_of(rs, "ps2")
    assert signature.read(_rs(nolink)) is None


def test_the_checksum_covers_the_polygons_not_the_sound(std):
    from vrtools.arcade.link import signature
    rs = _rs(std)
    c = signature.checksum(rs)
    poly = bytearray(rs.polygons)
    poly[len(poly) // 2] ^= 1
    assert signature.checksum(dataclasses.replace(rs, polygons=bytes(poly))) != c
    pcm = bytearray(rs.sound_pcm1)
    pcm[len(pcm) // 2] ^= 1
    assert signature.checksum(dataclasses.replace(rs, sound_pcm1=bytes(pcm))) == c


def test_the_build_report_names_the_signature(std):
    from vrtools.arcade.link import signature
    assert signature.text(signature.read(_rs(std))) in (std / "build-report.txt").read_text().splitlines()


def test_a_site_of_a_kind_the_installer_does_not_know_is_refused(nolink, monkeypatch):
    """Every site says how it is patched (layout.Site.kind); a site of a kind install_link does not know is refused by name, never
    patched as another kind. The stray takes site 0's place (its address, its bytes: no overlap, so the layout's check lets it
    through and the refusal is the installer's own)."""
    from vrtools.arcade.link import LinkError, install_link
    real = layout.sites
    stray = dataclasses.replace(real()[0], name="a stray site", kind="unknown")
    monkeypatch.setattr(layout, "sites", lambda pack="ps2": (stray,) + real(pack)[1:])
    with pytest.raises(LinkError, match="'site: a stray site': no way to patch a site of kind 'unknown'"):
        install_link(_rs(nolink), pack="ps2")


def test_a_jsr_site_naming_no_routine_is_refused(nolink, monkeypatch):
    """A "jsr" site whose routine settle.py does not have is refused by name (not patched with a jump anywhere)."""
    from vrtools.arcade.link import LinkError, install_link
    real = layout.sites
    stray = dataclasses.replace(real()[0], name="a stray site", routine="nosuch")
    monkeypatch.setattr(layout, "sites", lambda pack="ps2": (stray,) + real(pack)[1:])
    with pytest.raises(LinkError, match=r"'site: a stray site': no way to patch a site of kind 'jsr' \(routine 'nosuch'\)"):
        install_link(_rs(nolink), pack="ps2")


def test_the_settle_pass_is_checked(nolink, monkeypatch):
    """install_link lays settle.py's routines out twice (the second pass with `phase`'s address the first found); a second pass whose
    lengths are not the first's is refused (LinkError), never written."""
    from vrtools.arcade.link import LinkError, install_link, settle
    real, calls = settle.routines, []

    def growing(*a, **k):
        calls.append(1)
        out = real(*a, **k)
        return {**out, "frame": out["frame"] + (b"\xcd" if len(calls) > 1 else b"")}
    monkeypatch.setattr(settle, "routines", growing)
    with pytest.raises(LinkError, match="second layout pass"):
        install_link(_rs(nolink), pack="ps2")


def test_the_phase_assembly_is_checked(nolink, monkeypatch):
    """result.routines measures `phase`, then assembles it again at its place with its table's address; a second assembly whose length
    is not the measured one is refused (LinkError)."""
    from vrtools.arcade.link import LinkError, install_link, result
    real = result._phase

    def growing(at, lay, menu, cells):
        out = real(at, lay, menu, cells)
        return out + (b"\xcd" if cells else b"")
    monkeypatch.setattr(result, "_phase", growing)
    with pytest.raises(LinkError, match="phase"):
        install_link(_rs(nolink), pack="ps2")
