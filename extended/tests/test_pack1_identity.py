"""Pack 1's identity, a standing gate (fix round 1, C1): `vrtools build` (the Saturn courses' set, no option) built from this tree
must give, member for member, the released v0.4.1 set's bytes. The digests below are the sha256 of each member of the three zips
of v0.4.1 as built from main (they agree with the released play set's); they are facts about built files, not game data.

A release that changes pack 1 ON PURPOSE re-pins them here, in the same commit, and names the release in RELEASE. Issue 7 re-pins
the 21 members that Alpine and Pacific Coast on the road arrows' laps change (the program, the data and the polygon ROMs); the
22 others keep v0.4.1's digests. The four collision ROMs (mpr-14898.39 to mpr-14901.42) are pinned with their rounding noise
written as zero (`collision.without_noise`), and with public pull request 13's road-hole and verge fix: built 23 Dec 2026 on macOS (Apple silicon), x86-64 Linux and ARM Linux, all 43
members the same. v0.7.3 re-pins the members its Pacific Coast changes (the lap ends on the road, not in the pit lane). After
it, seven members for Diablo Canyon (its reverse grid, the ground behind its hairpin's wall) and the program for Alpine's and
Metropolis's reverse grids. Any other
difference is a regression of pack 1 (the PS2 courses' set, pack 2, must never move it). Gated like the other build tests: the
arcade set (VR_ROMDIR) and the Saturn disc (VR_SATURN_CUE)."""
import hashlib
import zipfile

import pytest

RELEASE = "v0.7.4"
PINNED = {
    ("vr.zip", "315-5571.bin"): "2d00f5418f20702c34b7e27ca8d47ac197499e010c0ae1f50e414a3025c34ae5",
    ("vr.zip", "315-5572.bin"): "94d582f2efc095acef8fb038e9abd80784fe8785f68916afd8163aa117e43c52",
    ("vr.zip", "315-5573.bin"): "21ab871d2a5440114bac1e8b90dae32025baddc8c19d1bc77797190edf4f352a",
    ("vr.zip", "93c45.bin"): "6fd5b02f29f0454b4e978d77368d02c1a860aa0d057bdc5408b1a6b7d110a5f2",
    ("vr.zip", "epr-14870a.7"): "d71ea3bce3d1a1b7145ac2727feb620b4cde60af28749d8d208f1b529e8bbea0",
    ("vr.zip", "epr-14878a.4"): "edc691ca530458985a1bc339f07f6487f8dc67fd59226882468e1c5cec546e18",
    ("vr.zip", "epr-14879a.5"): "434b2b9feb844c2a3db97bad64bab26c722e40df972f67bacc5e87b82228acfa",
    ("vr.zip", "epr-14882.14"): "2a8b262f32a0490f1f965c6034c5c000a00041814078ba93b8091e20397388e3",
    ("vr.zip", "epr-14883.15"): "8eaa9e4b287df7669df3b0609f38b28b145d6fa345e1288e02c0fc3d8846f158",
    ("vr.zip", "mpr-14873.32"): "f1d256375ee32ec385c736ca016f4ccd7f21ca75ab974ab9bf6829b5caba957f",
    ("vr.zip", "mpr-14876.4"): "c1dc5eadc2db0ca45a458b27c02f0509fcfc248f3a91bdb078872dd8a37a7437",
    ("vr.zip", "mpr-14880.6"): "b44a8aed044a898b6c208ba0d8cb3f6470d1358b0e2c5b828b0f286b05d621c0",
    ("vr.zip", "mpr-14881.7"): "fe24ed9d15068b9576d1547af4c9b6af44193b8128b999fe8a8a28bee33d59b9",
    ("vr.zip", "mpr-14884.8"): "4591c8d888f7cfeb77010cb4c11f946aac5f61b1b1cc3b66b5a1ed34972aeafb",
    ("vr.zip", "mpr-14885.9"): "ecdedfd88d20b43c5ca1512d487bb9579a6e83b77a86bbb14097753b7a680ae7",
    ("vr.zip", "mpr-14886.10"): "93a67dfee126edee97a58614a74954093f93011efd098f170d4855c73fcfe59d",
    ("vr.zip", "mpr-14887.11"): "0d9db7458ff48ec47c068ffd0f2b29e68bb6d8cdb166720eaf32b32fb3143316",
    ("vr.zip", "mpr-14888.12"): "7843ea9f7574bdc80169777f9f4f671d6b5583c486438e04ff2803ab534b0fbe",
    ("vr.zip", "mpr-14889.13"): "25694439b6bf15b3ccaaae28056c4ee8d9c0713d0ee221c0425ba9b850ac972c",
    ("vr.zip", "mpr-14890.26"): "0b0ab57eddaefd2f77c2c2576890dbad056a203fe19ffbda24a9b50d507b0722",
    ("vr.zip", "mpr-14891.27"): "c97b90b2c96de432889c44ff7ad5c02889c73ca5095f7de3bbf4078016435ee4",
    ("vr.zip", "mpr-14892.28"): "aa96f14e4b0ddbbcd606706f0866e10435977a0e6f0de98307b6388439d799bd",
    ("vr.zip", "mpr-14893.29"): "cf49db97a5418a40738fda696ccc3f9889b3e468699991bfbf51673168aad952",
    ("vr.zip", "mpr-14894.30"): "afa68dc99bc70d6ae7bd6f80dcd481fc9a30ce5660fcf198eac84ab145730cca",
    ("vr.zip", "mpr-14895.31"): "9e840af4249d7ef9f6b5ae73d2034edaf995fa206113955bede1e47df7ca64e2",
    ("vr.zip", "mpr-14896.32"): "7d8951a8867f4867492ad05d8ef719f21e6d0cae042e062cfeb95a23b5599a08",
    ("vr.zip", "mpr-14897.33"): "e0d67104cf5e98692f602732a40d90fd422f055f8726912d9f54d668187c4950",
    ("vr.zip", "mpr-14898.39"): "1c8a5798aa507010296f719287f139fd2b9fe6ec3e8529aaf5b879b9c2c90220",
    ("vr.zip", "mpr-14899.40"): "8fe216980d77c90c3f7ec2bf80f6faf7ec8691fef1f8a72423e8f1262c416cb4",
    ("vr.zip", "mpr-14900.41"): "6a64581f3f7d2aec5e64056e49850553e92a0d332d4c08521d43f907b570f713",
    ("vr.zip", "mpr-14901.42"): "20bbf2b87783e515f9fa371f43ae4894b1d76e27597f77e0825be25cb67df696",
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


def test_pack_one_built_from_the_tree_is_the_released_set_byte_for_byte(tmp_path_factory):
    """Its inputs (the original set, the Saturn disc) missing: skips, or FAILS under VR_REQUIRE_REFERENCE_SETS=1
    (tests/reference_sets.py's `missing_input`: a release run cannot pass this gate by skipping it)."""
    from tests.pack_sets import built
    from tests.reference_sets import required_romset_zip, required_saturn_cue
    romset_zip, saturn_cue = required_romset_zip(), required_saturn_cue()
    out = built("saturn", romset_zip, tmp_path_factory, saturn_cue=saturn_cue)      # the session's pack 1 (shared)
    got = {}
    for z in ("vr.zip", "model1io.zip", "m1comm.zip"):
        with zipfile.ZipFile(out / z) as zf:
            got.update({(z, m): hashlib.sha256(zf.read(m)).hexdigest() for m in zf.namelist()})
    assert set(got) == set(PINNED), f"members differ from {RELEASE}'s: {sorted(set(got) ^ set(PINNED))}"
    moved = sorted(f"{z}/{m}" for (z, m), d in got.items() if d != PINNED[z, m])
    assert not moved, f"pack 1 differs from the released {RELEASE} in {moved}"
