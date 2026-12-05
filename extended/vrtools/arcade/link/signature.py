"""The signature of a built set (design D6.6): which set, which link layer version, and a checksum of the built game, so that the
leader can tell cabinets running copies of ONE built set apart from any other (an unpatched set, the other set, another version, or
the same version built to different files: the public repository's issue 5). Six bytes in the link program block's first bytes
(layout.SIGNATURE_AT), copied into the own frame's P_SIGNATURE on every linked logic frame; `install_link` writes it last.

The checksum is a CRC-32 of the program, boot, data, polygon, coprocessor data and TGP program regions as the set holds them, the
signature's own six bytes read as erased (0xff); the sound board's three members are left out (they make no race differ)."""
from __future__ import annotations

import dataclasses
import struct
import zlib
from dataclasses import dataclass

from vrtools.arcade.romset import V60_PROGRAM, RomSet

SET_IDS = {"saturn": 1, "ps2": 2}
BYTES = 6                                          # set id, layer version, checksum (32 bits)
_FORMAT = "<BBI"
REGIONS = ("program", "boot", "data", "polygons", "copro_data", "tgp_program")


@dataclass(frozen=True)
class Signature:
    set_id: int
    version: int
    checksum: int

    def encode(self) -> bytes:
        return struct.pack(_FORMAT, self.set_id, self.version, self.checksum)


def _at() -> int:
    from vrtools.arcade.link.layout import SIGNATURE_AT
    return SIGNATURE_AT - V60_PROGRAM


def checksum(rs: RomSet) -> int:
    """The CRC-32 of REGIONS (not the sound board's three), the signature's own bytes read as erased."""
    at = _at()
    crc = 0
    for name in REGIONS:
        region = getattr(rs, name)
        if name == "program":
            region = region[:at] + b"\xff" * BYTES + region[at + BYTES:]
        crc = zlib.crc32(region, crc)
    return crc & 0xFFFFFFFF


def signature_of(rs: RomSet, pack: str) -> Signature:
    """The signature `rs` (a set of `pack` with the layer installed but for the signature) gets."""
    from vrtools.arcade.link import LAYER_VERSION, LinkError
    if pack not in SET_IDS:
        raise LinkError(f"no signature for the {pack!r} pack")
    return Signature(SET_IDS[pack], LAYER_VERSION, checksum(rs))


def read(rs: RomSet) -> Signature | None:
    """The signature `rs` carries; None for a set without the layer (the six bytes erased)."""
    raw = rs.program[_at():_at() + BYTES]
    if raw == b"\xff" * BYTES:
        return None
    return Signature(*struct.unpack(_FORMAT, raw))


def write(rs: RomSet, sig: Signature) -> RomSet:
    """`rs` with `sig` in its six bytes (install_link's last write), as a new set."""
    at = _at()
    return dataclasses.replace(rs, program=rs.program[:at] + sig.encode() + rs.program[at + BYTES:])


def text(sig: Signature) -> str:
    """The build report's and `vrtools link`'s spelling."""
    name = next((n for n, i in SET_IDS.items() if i == sig.set_id), f"set {sig.set_id}")
    return f"link signature: {name} layer {sig.version} checksum {sig.checksum:08x}"
