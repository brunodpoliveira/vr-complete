#include "course_levels.h"
#include "gameplay.h"
#include <algorithm>
#include <bit>
#include <cstdio>

namespace game::vr {

namespace {
constexpr uint32_t RAM = 0x500000, PROGRAM = 0x200000, PROGRAM_END = 0x300000;   // the ROM with the builder's routines
constexpr uint32_t SELECT = 0x278d70;       // the builder's directory (romset.cpp, PACK_SELECT): 24 bytes for each course
constexpr uint32_t SELECT_SIZE = 24, LOAD_SIZE = 64, LOAD_LEVEL = 3;
constexpr uint32_t MENU = 0x501940, DRAWN = 0x501942;   // the course of the wheel, and the course of the last drawing (select.py)
constexpr uint32_t PLACES = 0x502298;       // three free bytes of work RAM, after the builder's direction word: the course of each place
constexpr std::array<float, 3> PLACE_X{ -151.0f, 1.0f, 153.0f };   // (select.py, SLOT_X)

void put32(std::vector<uint8_t> &out, uint32_t v)
{
	for (int k = 0; k < 4; k++) out.push_back(uint8_t(v >> (8 * k)));
}

void poke32(std::vector<uint8_t> &rom, uint32_t at, uint32_t v)
{
	for (int k = 0; k < 4; k++) rom[at + k] = uint8_t(v >> (8 * k));
}

// The start of select.py's `draw` and `_start` for a wheel of `count` courses: the first course of the window, the first
// place, and (the last 6 bytes, the start of the loop) the course of the place.
std::vector<uint8_t> window_code(int count)
{
	const uint8_t last = uint8_t(0xe0 + count - 3);
	return {
		0x2d, 0x4c, 0x69,         // mov.w R12, R9
		0xac, 0x29, 0xe1,         // sub.w #1, R9
		0xbc, 0x29, 0xe0,         // cmp.w #0, R9
		0x6d, 0x05,               // bge
		0x2d, 0x29, 0xe0,         // mov.w #0, R9
		0xbc, 0x29, last,         // cmp.w #count - 3, R9
		0x6e, 0x05,               // ble
		0x2d, 0x29, last,         // mov.w #count - 3, R9
		0x2d, 0x2a, 0xe0,         // mov.w #0, R10
		0x2d, 0x49, 0x68,         // the loop: mov.w R9, R8
		0x84, 0x4a, 0x68          // add.w R10, R8
	};
}

// The same 31 bytes with the course of each place from PLACES.
std::vector<uint8_t> level_code()
{
	std::vector<uint8_t> c{ 0x2d, 0x2a, 0xe0 };      // mov.w #0, R10
	const size_t read = c.size();
	c.insert(c.end(), { 0x0d, 0x68, 0xca, 0xf3 });   // movz.bw PLACES[R10], R8
	put32(c, PLACES);
	const size_t out = c.size();
	c.insert(c.end(), { 0x6a, uint8_t(31 - out) });  // br to the end of these bytes
	c.resize(25, 0xcd);                              // nop
	c.insert(c.end(), { 0x6a, uint8_t(read - 25) }); // the loop: br read
	c.resize(31, 0xcd);
	return c;
}
}

bool course_levels::install(model1 &machine, int entries, int count)
{
	m_level.clear();
	auto &rom = machine.program_rom();
	if (count < 4 || entries < count || entries > 18 || rom.size() < PROGRAM_END) return false;   // (18: count - 3 is a short number)
	const uint32_t load = SELECT + uint32_t(entries) * SELECT_SIZE;

	std::vector<int> level;
	for (uint32_t i = 0; i < uint32_t(count); i++) level.push_back(rom[load + i * LOAD_SIZE + LOAD_LEVEL]);
	const bool levels_good = std::all_of(level.begin(), level.end(), [](int l) { return l < LEVELS; }) &&
		level[0] == 0 && level[1] == 1 && level[2] == 2;   // (the arcade's three courses: no level is empty)

	const auto before = window_code(count), after = level_code();
	const auto find = [&](const std::vector<uint8_t> &code) {
		std::vector<size_t> at;
		for (auto it = rom.begin() + PROGRAM; (it = std::search(it, rom.begin() + PROGRAM_END, code.begin(), code.end())) != rom.begin() + PROGRAM_END; ++it)
			at.push_back(size_t(it - rom.begin()));
		return at;
	};
	const bool done = find(after).size() == 2;   // (this ROM has it already)
	const auto places = find(before);
	if (!levels_good || (!done && places.size() != 2)) {
		fprintf(stderr, "VR: the course screen of this set is not known; it keeps its own order\n");
		return false;
	}
	if (!done)
		for (const size_t at : places) std::copy(after.begin(), after.end(), rom.begin() + at);
	// the yellow frame of the choice stands on the place of the level (directory.py, encode_directory)
	for (uint32_t i = 0; i < uint32_t(count); i++) {
		const uint32_t record = SELECT + i * SELECT_SIZE;
		poke32(rom, record, std::bit_cast<uint32_t>(PLACE_X[size_t(level[i])]));
		poke32(rom, record + 12, uint32_t(-128 + 85 * level[i]));
		poke32(rom, record + 16, uint32_t(-128 + 85 * level[i] + 84));
	}
	m_level = std::move(level);
	return true;
}

course_levels::shown_courses course_levels::shown(model1 &machine) const
{
	shown_courses out{ 0, 1, 2 };   // (the arcade's three courses)
	for (int l = 0; l < LEVELS; l++) {
		const size_t course = machine.read8(PLACES + l);
		if (course < m_level.size() && m_level[course] == l) out[size_t(l)] = int(course);
	}
	return out;
}

void course_levels::choose(model1 &machine, int course)
{
	if (course < 0 || size_t(course) >= m_level.size()) return;
	const uint32_t place = PLACES + uint32_t(m_level[size_t(course)]);
	if (machine.read8(place) == course) return;
	auto &ram = machine.work_ram();
	ram[place - RAM] = uint8_t(course);
	ram[DRAWN - RAM] = ram[DRAWN + 1 - RAM] = 0xff;   // (the game draws the three places again)
}

void course_levels::frame(model1 &machine)
{
	if (!installed() || !machine.past_boot()) return;
	const auto now = shown(machine);
	for (int l = 0; l < LEVELS; l++) choose(machine, now[size_t(l)]);   // (at the first start the places are empty)
	if (in_course_wheel(machine)) {
		const int course = machine.read8(MENU);
		// The game takes the mean of two wheel values, so a move goes over other courses for a frame. A course counts when the
		// wheel stays on it. (The cursor of the player calls `choose` itself, with no wait.)
		m_stable = course == m_course ? m_stable + 1 : 0;
		m_course = course;
		if (m_stable >= 3) choose(machine, course);
		std::string text;
		if (size_t(course) < m_level.size()) {
			int place = 0, all = 0;
			for (size_t i = 0; i < m_level.size(); i++)
				if (m_level[i] == m_level[size_t(course)]) { all++; if (int(i) <= course) place++; }
			if (all > 1) text = "SHIFT UP / DOWN: MORE COURSES (" + std::to_string(place) + " OF " + std::to_string(all) + ")";
		}
		text.insert(0, size_t(std::max(0, (m_help.width - int(text.size())) / 2)), ' ');
		// (the free row: above the word AUTOMATIC in Japanese, below it in English, where the words are one row higher)
		if (!m_help.drawn()) m_help.row = language_value(machine) == 0 ? 27 : 29;
		m_help.draw(machine, { text }, false);
	} else {
		m_course = -1;
		if (m_help.drawn()) m_help.restore(machine);
	}
}

}
