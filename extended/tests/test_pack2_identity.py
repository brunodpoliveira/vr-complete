"""The identity of pack 2 (the PS2 courses' set), a standing gate for the unified pack work (vr-complete, docs/ROADMAP.md, M6b):
`vrtools build --pack ps2` built from this tree must give, member for member, the bytes of the PS2 pack of 2026-11-29 (vr-complete
commit 161423b, the build that M4 and M5 tested). The digests below are the sha256 of each member of its three zips. They are
facts about built files, not game data.

A change that moves pack 2 ON PURPOSE pins them again here, in the same commit, and names the commit in BASELINE. Each other
difference is a regression of pack 2. The gates are the same as for the other build tests: the arcade set (VR_ROMDIR) and the PS2
disc (VR_PS2_DISC).

The pins come from a Linux x86-64 computer. The TGP data of pack 1 from that computer does not match the pins of
tests/test_pack1_identity.py (four files), so the pins of a pack can depend on the computer. On another computer, compare with a
pack built there before the change (tools/vr/builder/same-pack.py of vr-complete).

A member in a folder of the player's vr.zip (the Virtua Formula files, `vformula/`) is not a pack file: the builder copies it.
Such a member must be equal to the member of the source zip, and it has no pin."""
import hashlib
import zipfile

BASELINE = "vr-complete 161423b"
PINNED = {
    ("vr.zip", "315-5571.bin"): "2d00f5418f20702c34b7e27ca8d47ac197499e010c0ae1f50e414a3025c34ae5",
    ("vr.zip", "315-5572.bin"): "94d582f2efc095acef8fb038e9abd80784fe8785f68916afd8163aa117e43c52",
    ("vr.zip", "315-5573.bin"): "21ab871d2a5440114bac1e8b90dae32025baddc8c19d1bc77797190edf4f352a",
    ("vr.zip", "93c45.bin"): "6fd5b02f29f0454b4e978d77368d02c1a860aa0d057bdc5408b1a6b7d110a5f2",
    ("vr.zip", "epr-14870a.7"): "d71ea3bce3d1a1b7145ac2727feb620b4cde60af28749d8d208f1b529e8bbea0",
    ("vr.zip", "epr-14878a.4"): "edc691ca530458985a1bc339f07f6487f8dc67fd59226882468e1c5cec546e18",
    ("vr.zip", "epr-14879a.5"): "8e66e9751cfb0522be534b8d653e8b945865cb45cf9af72ff37f86f07d5288eb",
    ("vr.zip", "epr-14882.14"): "43f60aa5bcda2bb6697f23ecc195e0d5d1d5a569f69ca435a700e3a905a98210",
    ("vr.zip", "epr-14883.15"): "056ad8e141c3ba3573a4ce337cbaf75b5772e52c129d67be36e4f72afd0c8bd2",
    ("vr.zip", "mpr-14873.32"): "f1d256375ee32ec385c736ca016f4ccd7f21ca75ab974ab9bf6829b5caba957f",
    ("vr.zip", "mpr-14876.4"): "c1dc5eadc2db0ca45a458b27c02f0509fcfc248f3a91bdb078872dd8a37a7437",
    ("vr.zip", "mpr-14880.6"): "664f2827a04ce8daca00847216381786ce9f93e34118f75e5b6e204a39435404",
    ("vr.zip", "mpr-14881.7"): "e43d203799f183426ff93c0d7215ce9ed8a9d06e21a3d8da0af5be2a6195a271",
    ("vr.zip", "mpr-14884.8"): "2954b6e53ac905afa9e86f4f15112068adfb6a09273dfa0390ed939e34e295c6",
    ("vr.zip", "mpr-14885.9"): "5b56e3891528a2577dc60c608288215d57477cfb8a803bd458443bcdd5c8dcca",
    ("vr.zip", "mpr-14886.10"): "154ff57c12dd19986476cad61d672393ffa5e08a152328df527b6438ed823a94",
    ("vr.zip", "mpr-14887.11"): "18203ce0daaa36d801aceef871a754ecafd3fd5732bd9ddf784b8673bb1d6dca",
    ("vr.zip", "mpr-14888.12"): "eeca10948a24816ac1082d5c34340d9d8ea470dee7e31ec49d313e5727ed0502",
    ("vr.zip", "mpr-14889.13"): "8b1760da43f5cbe95a100121ba5f254365f992ee7b80cdab8c95ba94063db7f7",
    ("vr.zip", "mpr-14890.26"): "ee3eceb0ef506008dce38e61bf920d9d9d66f809c4cdf683082511b1fb325aa7",
    ("vr.zip", "mpr-14891.27"): "588b201fc91de4ea9ad69507f0670490e0c4ec62e4c1e7837aabde96bfde8d02",
    ("vr.zip", "mpr-14892.28"): "b8047f07766dda448988f19746ebb1d0cff7cd8b3f6ed7cd64cf43829cdea450",
    ("vr.zip", "mpr-14893.29"): "b8bc6541d5be57b713a2db221bde65f306b346b8a097c40627e190b13d211172",
    ("vr.zip", "mpr-14894.30"): "2f904c3d8ec156efecde7400c84cb68791d000de35592e95b2cd5cb05a325e0e",
    ("vr.zip", "mpr-14895.31"): "40386cc91c87a45fc71c3fb27925b8a7ed0735b9b86a6ff474b5f2dafcafde2a",
    ("vr.zip", "mpr-14896.32"): "da54ad988686429029f2f7cd7990e44818ddf1da88335af20cda8aadc2892bb0",
    ("vr.zip", "mpr-14897.33"): "4809ded7a77d3b24842faf8b4d57c558a95e0e1abb20e9d3ae82f420782cd336",
    ("vr.zip", "mpr-14898.39"): "26ccd316d9f3fcef8aae3e3fe25995a145bff83e0e1ad4aef94f1b20e08357c6",
    ("vr.zip", "mpr-14899.40"): "96981a60e558013865e7d180aac93947bede0c7a504590817697bc9a7562da45",
    ("vr.zip", "mpr-14900.41"): "5d5494ba13d9e2b8b4059098091ce4f257e87f7e2bfb530b08dc7929ee6d0408",
    ("vr.zip", "mpr-14901.42"): "3c175fce133cc52684008ff448aecbb40368eb7af074613acd756aaafa5a6f5a",
    ("vr.zip", "opr-14744.58"): "a59d05e17f98a5bd2b2eecf5126555fad0128b90adf4a880513d6b8b8745302c",
    ("vr.zip", "opr-14745.59"): "34be268b2e6cfd75d36869e5561745ba574626c691e4bc11f03c4ebd604341ba",
    ("vr.zip", "opr-14746.62"): "f25ed5d145e6197909899a06d024570a20a61d7005dc40f1bd3fb414e1187ed8",
    ("vr.zip", "opr-14747.63"): "db7f76d2406c04a5708d775007b120a76a4c9e93c4655c8e54d9aad0a966ded4",
    ("vr.zip", "opr14742.bin"): "1dc67b5b23eb84ef77526e6589b5ecca3f972401d4c1743110273725ce02827c",
    ("vr.zip", "opr14743.bin"): "4504325a7e106cb12330a491885ebb3661e1870c5e953da2f0d30c9d7bef306b",
    ("vr.zip", "opr14748.bin"): "43314d00b5445552489be09969a9b75d4ccb420fe1e8e7e290d542d5fc424c6e",
    ("model1io.zip", "epr-14869.25"): "fe000e0e7fb85e4fac0dc8f7e477af11a698ac5f8971c66bf0c8d230a6e2749e",
    ("model1io.zip", "epr-14869b.25"): "003ed35c120a37b42e689b527afcad3cf8d96f42760fac2aa83f748e4a1a5a95",
    ("model1io.zip", "epr-14869c.25"): "e4bed0465099b513d9830cd3b4d088d7ade9406d774a7c0ead790fb4ad400e52",
    ("m1comm.zip", "epr-15112.17"): "ae5a67c8b187022d632b367058c43cdee3b871fe1fd7ca6f4e1d2099d368faff",
    ("m1comm.zip", "epr-15624.17"): "2db3f8c92ac7126b1992afeb549ca8eb8bf39032e78e98985598857e68452e08",
}


def test_the_pins_cover_the_three_zips():
    assert len(PINNED) == 43 and sum(z == "vr.zip" for z, _ in PINNED) == 38
    assert {z for z, _ in PINNED} == {"vr.zip", "model1io.zip", "m1comm.zip"}


def test_pack_two_built_from_the_tree_is_the_baseline_set_byte_for_byte(tmp_path_factory):
    """Its inputs (the original set, the PS2 disc) missing: skips, or FAILS under VR_REQUIRE_REFERENCE_SETS=1
    (`missing_input` of tests/reference_sets.py: a release run cannot pass this gate by skipping it)."""
    from tests.pack_sets import built
    from tests.reference_sets import required_ps2_disc, required_romset_zip
    romset_zip, ps2_disc = required_romset_zip(), required_ps2_disc()
    out = built("ps2", romset_zip, tmp_path_factory, ps2_disc=ps2_disc)             # the session's pack 2 (shared)
    assert not differences(out, romset_zip)


def differences(out, romset_zip) -> list[str]:
    """What the pack in folder `out` has that the baseline does not: a missing member, a new member, a member with other
    bytes. Empty for an identical pack."""
    got = {}
    for z in ("vr.zip", "model1io.zip", "m1comm.zip"):
        with zipfile.ZipFile(out / z) as zf:
            got.update({(z, m): hashlib.sha256(zf.read(m)).hexdigest() for m in zf.namelist()})
    with zipfile.ZipFile(romset_zip) as zf:
        copied = {("vr.zip", m): hashlib.sha256(zf.read(m)).hexdigest() for m in zf.namelist() if "/" in m}
    want = {**PINNED, **copied}
    found = [f"missing {z}/{m}" for z, m in sorted(set(want) - set(got))]
    found += [f"new {z}/{m}" for z, m in sorted(set(got) - set(want))]
    found += [f"moved {z}/{m}" for (z, m), d in sorted(got.items()) if (z, m) in want and d != want[z, m]]
    return found
