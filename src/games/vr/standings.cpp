#include "standings.h"
#include <algorithm>
#include <cstdio>

namespace game::vr {

namespace {
// docs/OPTION-B.md, "Cars and opponents", and docs/STUDY-4B.md, 1.1
constexpr uint32_t PLAYER_POINTER = 0x501320;
constexpr uint32_t CARS = 0x400d00, CAR_BYTES = 0x280;
constexpr uint32_t CAR_LAP = 0x70, CAR_POINT = 0xa6, CAR_PLACE = 0x123;
constexpr uint32_t PHASE = 0x1138;      // in the work RAM: 0x14 the race
constexpr uint8_t PHASE_RACE = 0x14;
constexpr uint32_t LINKED = 0x40dc8c;   // not 0: a linked race
// The text layer (docs/STUDY-4B.md, 1.4): map 0 of the tile chip is the race screen, 64 words a row. The lap time box has
// the label "LAP TIME" (tile codes F40 to F48) in its first row, from column 50 on the arcade screen. The list takes 6 rows
// from the label's row, and the 18 columns that end 10 columns right of the label's start (column 60: the screen edge cuts
// column 61).
constexpr int MAP_W = 64, BOX_W = 18, BOX_H = 6, BOX_RIGHT = 10;
constexpr uint16_t LABEL_FIRST = 0x0f40, CODE_MASK = 0x3fff;
// The game's 8 x 8 font: the tile code is the ASCII code. 8000 plus the code: white. C000 plus the code: green on black.
constexpr uint16_t FONT = 0x8000, FONT_PLAYER = 0xc000, SPACE = 0x8020;
// The ranking table in the battery RAM (400000 to 40FFFF): tables of 24 records of 24 bytes from E000, the name at +20.
constexpr uint32_t RANKING = 0xe000, RANKING_TABLE = 0x240, RANKING_RECORD = 24, RANKING_NAME = 20;

int record_of(uint32_t pointer)
{
	if (pointer < CARS || pointer >= CARS + 16 * CAR_BYTES || (pointer - CARS) % CAR_BYTES) return -1;
	return int((pointer - CARS) / CAR_BYTES);
}

std::string clean_name(const std::string &raw)
{
	std::string name;
	for (char c : raw) {
		if (c >= 'a' && c <= 'z') c = char(c - 'a' + 'A');
		if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.') name += c;
	}
	return name.substr(0, 3);
}
}

std::vector<std::string> ranking_names(model1 &machine)
{
	std::vector<std::string> names;
	const auto &ram = machine.nvram();
	for (uint32_t table = RANKING; table + RANKING_TABLE <= ram.size(); table += RANKING_TABLE)
		for (uint32_t record = table; record + RANKING_RECORD <= table + RANKING_TABLE; record += RANKING_RECORD) {
			const std::string raw(reinterpret_cast<const char *>(&ram[record + RANKING_NAME]), 3);
			bool letters = true;
			for (char c : raw) letters = letters && ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == ' ');
			const std::string name = clean_name(raw);
			if (letters && name.size() == 3 && std::find(names.begin(), names.end(), name) == names.end()) names.push_back(name);
		}
	return names;
}

std::string race_standings::format_time(int frames)
{
	const int tenths = std::max(0, frames) * 10 / FRAMES_PER_SECOND;
	char text[16];
	snprintf(text, sizeof text, "%d'%02d.%d", tenths / 600 % 10, tenths / 10 % 60, tenths % 10);
	return text;
}

std::string race_standings::format_gap(int frames)
{
	const int tenths = (std::max(0, frames) * 10 + FRAMES_PER_SECOND / 2) / FRAMES_PER_SECOND;
	char text[16];
	if (tenths < 1000) snprintf(text, sizeof text, "+%d.%d", tenths / 10, tenths % 10);
	else snprintf(text, sizeof text, "+%d'%02d", tenths / 600 % 10, tenths / 10 % 60);
	return text;
}

int race_standings::gap_frames(int record) const
{
	if (record < 0 || record >= 16 || m_key[size_t(record)] < 0 || m_key[size_t(record)] >= int(m_stamp.size())) return -1;
	const int stamp = m_stamp[size_t(m_key[size_t(record)])];
	return stamp < 0 ? -1 : std::max(0, m_frames - stamp);
}

int race_standings::laps_behind(int record) const
{
	if (record < 0 || record >= 16) return 0;
	const int leader = *std::max_element(m_key.begin(), m_key.end());
	int laps = 0;
	while (m_key[size_t(record)] + (laps + 1) * LAP_KEYS <= leader) laps++;
	return laps;
}

void race_standings::start(model1 &machine)
{
	m_stamp.clear();
	m_top = -1;
	m_frames = 0;
	m_lines.clear();
	m_col = m_row = -1;
	m_game.clear();
	m_written.clear();
	// the names: the player's own, then the custom names and the ranking names for the drivers 1 to 15
	std::vector<std::string> list;
	for (const auto &raw : custom_names) {
		const std::string name = clean_name(raw);
		if (name.size() == 3) list.push_back(name);
	}
	for (const auto &name : ranking_names(machine))
		if (std::find(list.begin(), list.end(), name) == list.end()) list.push_back(name);
	m_player = record_of(machine.read32(PLAYER_POINTER));
	int driver = 1;
	for (int record = 0; record < 16; record++) {
		if (record == m_player) { m_names[size_t(record)] = "YOU"; continue; }
		char fallback[16];
		snprintf(fallback, sizeof fallback, "#%02d", driver + 1);   // (as "Driver 2" of the championship)
		m_names[size_t(record)] = size_t(driver - 1) < list.size() ? list[size_t(driver - 1)] : fallback;
		driver++;
	}
}

void race_standings::read(model1 &machine)
{
	int top = -1;
	for (uint32_t record = 0; record < 16; record++) {
		const uint32_t car = CARS + record * CAR_BYTES;
		const int lap = uint8_t(machine.read8(car + CAR_LAP) + 1);   // (FF before the first lap line: 0)
		const int point = (machine.read8(car + CAR_POINT) | machine.read8(car + CAR_POINT + 1) << 8) & (LAP_KEYS - 1);
		m_key[record] = lap * LAP_KEYS + point;
		m_place[record] = machine.read8(car + CAR_PLACE);
		top = std::max(top, m_key[record]);
	}
	if (m_top < 0) {   // the grid: each road point up to the leader's is reached at the start
		m_stamp.assign(size_t(top) + 1, 0);
		m_top = top;
	} else if (top > m_top) {
		m_stamp.resize(size_t(top) + 1, -1);
		for (int key = m_top + 1; key <= top; key++) m_stamp[size_t(key)] = m_frames;
		m_top = top;
	}
}

void race_standings::make_lines()
{
	m_lines.clear();
	if (m_player < 0) return;
	std::array<int, 16> order;
	order.fill(-1);
	for (int record = 0; record < 16; record++)
		if (m_place[size_t(record)] < 16) order[size_t(m_place[size_t(record)])] = record;
	for (int record : order) if (record < 0) return;   // (not a race of 16 places)
	const int p = m_place[size_t(m_player)];
	std::vector<int> places;
	const auto add = [&](int q) { if (q >= 0 && q < 16 && std::find(places.begin(), places.end(), q) == places.end()) places.push_back(q); };
	for (int q : { 0, p - 1, p, p + 1, 15 }) add(q);
	for (int d = 2; places.size() < 5 && d < 16; d++) { add(p - d); add(p + d); }
	std::sort(places.begin(), places.end());
	places.resize(std::min<size_t>(places.size(), 5));
	for (int q : places) {
		line l;
		l.record = order[size_t(q)];
		l.place = q;
		l.player = l.record == m_player;
		std::string gap;
		if (q == 0) gap = format_time(m_frames);
		else if (const int laps = laps_behind(l.record); laps > 0) gap = "+" + std::to_string(laps) + "L";
		else gap = format_gap(gap_frames(l.record));
		char text[40];
		snprintf(text, sizeof text, "%2d %-3s %6s", q + 1, m_names[size_t(l.record)].c_str(), gap.c_str());
		l.text = text;
		if (l.player && q > 0) {   // the gap to the car in front
			const int own = gap_frames(l.record), front = gap_frames(order[size_t(q - 1)]);
			if (own >= 0 && front >= 0 && laps_behind(l.record) == laps_behind(order[size_t(q - 1)])) {
				const int tenths = std::min(999, (std::max(0, own - front) * 10 + FRAMES_PER_SECOND / 2) / FRAMES_PER_SECOND);
				char front_gap[16];
				snprintf(front_gap, sizeof front_gap, " %2d.%d", tenths / 10, tenths % 10);
				l.text += front_gap;
			}
		}
		l.text.resize(BOX_W, ' ');
		m_lines.push_back(l);
	}
}

bool race_standings::find_box(model1 &machine)
{
	for (int row = 0; row < 4; row++)
		for (int col = 0; col + 1 < MAP_W; col++)
			if ((machine.tile_word(uint32_t(row * MAP_W + col)) & CODE_MASK) == LABEL_FIRST &&
				(machine.tile_word(uint32_t(row * MAP_W + col + 1)) & CODE_MASK) == LABEL_FIRST + 1 &&
				col + BOX_RIGHT + 1 - BOX_W >= 0 && col + BOX_RIGHT < MAP_W) {
				m_col = col + BOX_RIGHT + 1 - BOX_W;
				m_row = row;
				return true;
			}
	return false;
}

void race_standings::draw(model1 &machine)
{
	if (m_col < 0 && (m_frames % 30 != 1 || !find_box(machine))) return;
	const size_t cells = size_t(BOX_W) * BOX_H;
	const bool first = m_written.empty();
	if (first) { m_game.assign(cells, SPACE); m_written.assign(cells, SPACE); }
	for (int row = 0; row < BOX_H; row++)
		for (int col = 0; col < BOX_W; col++) {
			const size_t i = size_t(row) * BOX_W + col;
			const uint32_t at = uint32_t((m_row + row) * MAP_W + m_col + col);
			const uint16_t now = machine.tile_word(at);
			if (first || now != m_written[i]) m_game[i] = now;   // (the game wrote it: keep it for later)
			uint16_t want = SPACE;
			if (size_t(row) < m_lines.size()) {
				const auto &l = m_lines[size_t(row)];
				want = uint16_t((l.player ? FONT_PLAYER : FONT) | uint8_t(l.text[size_t(col)]));
			}
			if (now != want) machine.tile_write(at, want);
			m_written[i] = want;
		}
}

void race_standings::restore(model1 &machine)
{
	if (m_written.empty() || m_col < 0) return;
	for (int row = 0; row < BOX_H; row++)
		for (int col = 0; col < BOX_W; col++) {
			const size_t i = size_t(row) * BOX_W + col;
			const uint32_t at = uint32_t((m_row + row) * MAP_W + m_col + col);
			if (machine.tile_word(at) == m_written[i] && m_game[i] != m_written[i]) machine.tile_write(at, m_game[i]);
		}
	m_written.clear();
	m_game.clear();
}

void race_standings::frame(model1 &machine)
{
	const uint8_t phase = machine.work_ram()[PHASE];
	const bool race = phase == PHASE_RACE && !machine.read8(LINKED);
	if (!race) {
		restore(machine);
		m_lines.clear();
		m_phase = phase;
		return;
	}
	if (m_phase != PHASE_RACE) start(machine);
	m_phase = phase;
	if (m_player < 0) return;
	m_frames++;
	read(machine);
	make_lines();
	if (enabled) draw(machine);
	else restore(machine);
}

}
