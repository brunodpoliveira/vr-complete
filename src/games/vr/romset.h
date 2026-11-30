// Virtua Racing's MAME set ("vr"), for the shared Model 1 loader (src/machine/model1_romset.h).
#pragma once
#include "../../machine/model1_romset.h"
#include <zlib.h>
#include <string>
#include <vector>

namespace game::vr {

extern const romset::definition ROMSET;

// A course pack built by this program from the player's own set and discs (docs/ROADMAP.md, M1):
// <data folder>/packs/<name>/vr.zip. Loaded with romset::load(COURSE_PACK, {that zip, model1io.zip}).
extern const romset::definition &COURSE_PACK;
// The courses a pack (or an Extended set) offers, in the order of its wheel; empty for the arcade set.
std::vector<std::string> course_pack_names(const model1::regions &regions);
std::vector<std::string> course_pack_names(const std::vector<uint8_t> &maincpu);   // (a running machine's program_rom())
// The menu entries of a pack's set, with its hidden entries (10 to 15); 0 for the arcade set.
size_t pack_set_entries(const std::vector<uint8_t> &maincpu);

inline constexpr uint32_t EXTENDED_BOOT_4 = 0x8678f78d, EXTENDED_BOOT_5 = 0x4aecba14;

inline bool is_extended_program(const std::vector<uint8_t> &program)
{
	return program.size() >= 0x1000000 &&
		uint32_t(crc32(0, program.data() + 0xfc0000, 0x20000)) == EXTENDED_BOOT_4 &&
		uint32_t(crc32(0, program.data() + 0xfe0000, 0x20000)) == EXTENDED_BOOT_5;
}

} // namespace game::vr
