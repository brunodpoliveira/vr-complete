#include "cup_table.h"
#include "relody.h"
#include "standings.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>

namespace game::vr {

namespace {
constexpr uint32_t PHASE = 0x1138;       // in the work RAM
// The counter of the RESULT screen (32 bits): phase 1B sets it to E0, the handler of phase 1C (FE4CA1) takes 1 from it
// on each of its calls, and phase 1D starts when it is below 0 (FE4CAA). docs/STUDY-4B.md, 2.4.
constexpr uint32_t RESULT_COUNTER = 0x50113c;
constexpr int HOLD_FRAMES = 60 * 60;     // the longest hold: 60 seconds
constexpr uint8_t START = 0x10;          // in input port 0, 0 when pressed
// The RESULT screen leaves the rows 21 to 39 of tile map 0 empty. The table starts at row 22, in the middle columns.
constexpr int MAP_W = 64, ROW = 22, ROWS = 18, COL = (62 - cup_table::WIDTH) / 2;
// The green font on black boxes (C000 plus the ASCII code): the 3D picture of the RESULT screen is behind the table, and
// white letters on it are hard to read. The player's line has a ">" at its start.
constexpr uint16_t FONT_BOXED = 0xc000, SPACE = 0x8020;
}

std::array<std::string, 16> short_driver_names(model1 &machine, const std::vector<std::string> &custom)
{
	std::vector<std::string> list;
	for (const auto &raw : custom) {
		std::string name;
		for (char c : raw) {
			if (c >= 'a' && c <= 'z') c = char(c - 'a' + 'A');
			if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.') name += c;
		}
		if (name.size() >= 3) list.push_back(name.substr(0, 3));
	}
	for (const auto &name : ranking_names(machine))
		if (std::find(list.begin(), list.end(), name) == list.end()) list.push_back(name);
	std::array<std::string, 16> names;
	names[0] = "YOU";
	for (int driver = 1; driver < 16; driver++) {
		char fallback[16];
		snprintf(fallback, sizeof fallback, "#%02d", driver + 1);   // (as "Driver 2" of the championship)
		names[size_t(driver)] = size_t(driver - 1) < list.size() ? list[size_t(driver - 1)] : fallback;
	}
	return names;
}

cup_lines make_cup_lines(const std::string &cup_name, int race, int races, const std::vector<std::pair<int, int>> &before,
	const std::vector<std::pair<int, int>> &after, const std::array<std::string, 16> &names, const std::array<int, 16> *opinions,
	bool press_start)
{
	cup_lines out;
	std::string title;
	for (char c : cup_name) title += c >= 'a' && c <= 'z' ? char(c - 'a' + 'A') : c;
	title += race >= races ? "  FINAL" : "  RACE " + std::to_string(race) + " OF " + std::to_string(races);
	if (press_start) {
		const std::string start = "PRESS START";
		title.resize(std::max(title.size() + 2, size_t(cup_table::WIDTH) - start.size()), ' ');
		title += start;
	}
	out.lines.push_back(title.substr(0, size_t(cup_table::WIDTH)));
	char text[96];
	snprintf(text, sizeof text, "%3s  %-4s %3s  %4s  %-4s  %s", "POS", "NAME", "PTS", "RACE", "MOVE", opinions ? "RELODY" : "");
	out.lines.push_back(text);
	const auto points_before = [&](int driver) {
		for (const auto &[d, p] : before) if (d == driver) return p;
		return 0;
	};
	const auto rank_before = [&](int driver) {
		for (size_t i = 0; i < before.size(); i++) if (before[i].first == driver) return int(i);
		return -1;
	};
	for (size_t i = 0; i < after.size(); i++) {
		const auto [driver, points] = after[i];
		if (driver < 0 || driver >= 16) continue;
		const int gained = points - points_before(driver);
		const std::string got = gained > 0 ? "+" + std::to_string(gained) : "-";
		std::string move = "-";
		if (const int was = rank_before(driver); race > 1 && was >= 0 && was != int(i))
			move = (was > int(i) ? "^" : "v") + std::to_string(std::abs(was - int(i)));
		snprintf(text, sizeof text, "%3d  %-4s %3d  %4s  %-4s  %s", int(i) + 1, names[size_t(driver)].c_str(), points, got.c_str(),
			move.c_str(), opinions && driver > 0 ? relody_opinions::word((*opinions)[size_t(driver)]) : "");
		if (driver == 0) out.player_line = int(out.lines.size());
		out.lines.push_back(text);
	}
	return out;
}

void cup_table::show(std::vector<std::string> lines, int player_line)
{
	if (lines.size() > size_t(ROWS)) lines.resize(size_t(ROWS));
	for (auto &line : lines) line.resize(size_t(WIDTH), ' ');
	if (player_line >= 0 && size_t(player_line) < lines.size()) lines[size_t(player_line)][0] = '>';
	m_lines = std::move(lines);
	m_player_line = player_line;
}

void cup_table::draw(model1 &machine)
{
	const size_t cells = size_t(WIDTH) * ROWS;
	const bool first = m_written.empty();
	if (first) { m_game.assign(cells, SPACE); m_written.assign(cells, SPACE); }
	for (int row = 0; row < ROWS; row++)
		for (int col = 0; col < WIDTH; col++) {
			const size_t i = size_t(row) * WIDTH + col;
			const uint32_t at = uint32_t((ROW + row) * MAP_W + COL + col);
			const uint16_t now = machine.tile_word(at);
			if (first || now != m_written[i]) m_game[i] = now;   // (the game wrote it: keep it for later)
			uint16_t want = m_game[i];
			if (size_t(row) < m_lines.size())
				want = uint16_t(FONT_BOXED | uint8_t(m_lines[size_t(row)][size_t(col)]));
			if (now != want) machine.tile_write(at, want);
			m_written[i] = want;
		}
}

void cup_table::restore(model1 &machine)
{
	if (m_written.empty()) return;
	for (int row = 0; row < ROWS; row++)
		for (int col = 0; col < WIDTH; col++) {
			const size_t i = size_t(row) * WIDTH + col;
			const uint32_t at = uint32_t((ROW + row) * MAP_W + COL + col);
			if (machine.tile_word(at) == m_written[i] && m_game[i] != m_written[i]) machine.tile_write(at, m_game[i]);
		}
	m_written.clear();
	m_game.clear();
}

void cup_table::frame(model1 &machine)
{
	const uint8_t phase = machine.work_ram()[PHASE];
	const uint8_t before = m_phase;
	m_phase = phase;
	if (m_lines.empty()) return;
	if (phase != before)
		fprintf(stderr, "cup table: frame %llu: phase %02x to %02x, counter %d, held %d frames\n", (unsigned long long)machine.frame_number(),
			before, phase, int(int32_t(machine.read32(RESULT_COUNTER))), m_held);
	if (phase == 0x12) { restore(machine); m_lines.clear(); return; }   // (the grid of a new race: an old table goes)
	if (phase != PHASE_RESULT) {
		if (before == PHASE_RESULT) { restore(machine); m_lines.clear(); }   // (the RESULT screen ended)
		return;
	}
	const bool start = !(machine.m_inputs[0] & START);
	if (before != PHASE_RESULT) {   // (a Start that is held from before does not count)
		m_start = start;
		m_released = !hold;
		m_held = 0;
	}
	if (start && !m_start) m_released = true;
	m_start = start;
	if (!m_released && m_held < HOLD_FRAMES) {
		m_held++;
		if (int32_t(machine.read32(RESULT_COUNTER)) < 2) machine.write32(RESULT_COUNTER, 2);
	}
	draw(machine);
}

}
