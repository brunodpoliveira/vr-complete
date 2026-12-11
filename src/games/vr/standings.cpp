#include "standings.h"
#include "relody.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <iterator>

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
// From lap 3 the game writes each new lap time two rows under the last, in the large font of the lap time box (tile codes
// 180 to 1FF: the lap 3 time in rows 7 and 8, the lap 4 time in rows 9 and 10). A lap that is the best so far is in the red
// copy of that font (tile codes 100 to 17F: his report of 2026-12-02, a red time under the list after lap 3, measured in the
// drive test with a slow lap 2). Under its lines the list hides these words in its columns down to row 43, and keeps all
// other words of the game.
constexpr int AREA_END = 44;
constexpr uint16_t LAP_FONT_FIRST = 0x0100, LAP_FONT_END = 0x0200;
constexpr uint16_t LABEL_FIRST = 0x0f40, CODE_MASK = 0x3fff;
// The game's 8 x 8 font: the tile code is the ASCII code. 8000 plus the code: white. C000 plus the code: green on black.
constexpr uint16_t FONT = 0x8000, FONT_PLAYER = 0xc000, SPACE = 0x8020;
// The ranking table in the battery RAM (400000 to 40FFFF): tables of 24 records of 24 bytes from E000, the name at +20.
constexpr uint32_t RANKING = 0xe000, RANKING_TABLE = 0x240, RANKING_RECORD = 24, RANKING_NAME = 20;

int record_of(uint32_t pointer) { return car_record_index(pointer); }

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

namespace {
// Names for the drivers that the settings and the ranking table do not name: the ranking table has about 16 distinct
// names, and a race can have 40 cars (the project owner, 2026-12-04: "we can add more names to fill up all 40 slots").
// Three letters each, in the letters of the game's font. A name that is already in the list is not used again.
constexpr std::array<const char *, MOST_CARS - 1> EXTRA_DRIVER_NAMES{
	"ACE", "BOB", "CAT", "DAX", "EVE", "FOX", "GUY", "HAN", "IVO", "JAN", "KIM", "LEX", "MIA", "NIL", "OTO", "PIA",
	"QUI", "RIO", "SAL", "TOM", "UGO", "VAL", "WIL", "XIA", "YAN", "ZED", "ARI", "BEN", "CRU", "DON", "ELI", "FAB",
	"GIO", "HUE", "ISA", "JOY", "KAZ", "LOU", "MAX" };
}

std::vector<std::string> driver_name_list(model1 &machine, const std::vector<std::string> &custom, bool extras)
{
	std::vector<std::string> list;
	const auto add = [&list](const std::string &name) {
		if (name.size() == 3 && std::find(list.begin(), list.end(), name) == list.end()) list.push_back(name);
	};
	for (const auto &raw : custom) {
		// (custom names keep their order and can repeat: the player's list is the player's)
		const std::string name = clean_name(raw);
		if (name.size() == 3) list.push_back(name);
	}
	for (const auto &name : ranking_names(machine)) add(name);
	if (extras)
		for (const char *name : EXTRA_DRIVER_NAMES) add(name);
	return list;
}

namespace {
constexpr uint32_t CAR_SPEED = 0x14, CAR_X = 0x1e, CAR_Z = 0x26;   // docs/OPTION-B.md, "Cars and opponents"
constexpr uint32_t CAR_FRONT = 0x198, CAR_BEHIND = 0x19c;           // docs/STUDY-4B.md, 1.1

float read_float(model1 &machine, uint32_t address)
{
	const uint32_t bits = machine.read32(address);
	float value;
	memcpy(&value, &bits, sizeof value);
	return value;
}
}

std::string battle_line::format(int place, char arrow, float seconds)
{
	const int n = place + 1;
	const char *suffix = (n % 100 >= 11 && n % 100 <= 13) ? "TH" : n % 10 == 1 ? "ST" : n % 10 == 2 ? "ND" : n % 10 == 3 ? "RD" : "TH";
	const int thousandths = std::min(9999, int(std::fabs(seconds) * 1000.0f + 0.5f));
	char text[48];
	snprintf(text, sizeof text, "BATTLE FOR %d%s %c%d.%03d", n, suffix, arrow, thousandths / 1000, thousandths % 1000);
	return text;
}

void battle_line::reset()
{
	m_opponent = -1;
	m_hold = 0;
	m_gap = 0;
	m_arrow = ' ';
	m_trend_count = 0;
	m_quiet = 0;
	m_blank.clear();   // (a pack can change the character RAM)
	m_text.clear();
	m_game.clear();
	m_written.clear();
}

// The gap between the player and another car, in seconds: the distance between the two cars divided by the speed of the
// car behind. More than 0 when the player is behind. False when the car behind is too slow for a gap.
bool battle_line::signed_gap(model1 &machine, int player, int other, bool behind, float &gap) const
{
	const uint32_t a = CARS + uint32_t(player) * CAR_BYTES, b = CARS + uint32_t(other) * CAR_BYTES;
	const uint32_t back = behind ? a : b;   // (behind: the player is the car behind)
	const int speed = machine.read8(back + CAR_SPEED) | machine.read8(back + CAR_SPEED + 1) << 8;
	if (speed < MIN_SPEED) return false;
	const float dx = read_float(machine, a + CAR_X) - read_float(machine, b + CAR_X);
	const float dz = read_float(machine, a + CAR_Z) - read_float(machine, b + CAR_Z);
	const float seconds = std::sqrt(dx * dx + dz * dz) / (float(speed) * METRES_PER_FRAME) / 64.0f;
	if (!std::isfinite(seconds)) return false;
	gap = behind ? seconds : -seconds;
	return true;
}

void battle_line::frame(model1 &machine, int player, const std::array<int, MOST_CARS> &place, bool show)
{
	if (player < 0 || player >= MOST_CARS) { restore(machine); reset(); return; }
	const uint32_t car = CARS + uint32_t(player) * CAR_BYTES;
	const int p = place[size_t(player)];
	// the cars next to the player in the order of the race (the leader's "car in front" is the last car: not a battle)
	int front = record_of(machine.read32(car + CAR_FRONT)), behind = record_of(machine.read32(car + CAR_BEHIND));
	if (front >= 0 && place[size_t(front)] != p - 1) front = -1;
	if (behind >= 0 && place[size_t(behind)] != p + 1) behind = -1;
	float front_gap = 0, behind_gap = 0;
	const bool front_near = front >= 0 && signed_gap(machine, player, front, true, front_gap) && front_gap < FRONT_SECONDS;
	const bool behind_near = behind >= 0 && signed_gap(machine, player, behind, false, behind_gap) && -behind_gap < BEHIND_SECONDS;
	// the opponent: the current one while it is near, else the nearer of the two
	int next = -1;
	float next_gap = 0;
	if (m_opponent >= 0 && m_opponent == front && front_near) { next = front; next_gap = front_gap; }
	else if (m_opponent >= 0 && m_opponent == behind && behind_near) { next = behind; next_gap = behind_gap; }
	else if (front_near && (!behind_near || front_gap <= -behind_gap)) { next = front; next_gap = front_gap; }
	else if (behind_near) { next = behind; next_gap = behind_gap; }
	if (next >= 0) {
		if (next != m_opponent) { m_opponent = next; m_trend_count = 0; m_arrow = ' '; }
		m_gap = next_gap;
		m_hold = HOLD_FRAMES;
	} else if (m_opponent >= 0 && m_hold > 0) {   // the 2 seconds after the battle: the same two cars
		m_hold--;
		const bool player_behind = place[size_t(player)] > place[size_t(m_opponent)];
		float gap;
		if (signed_gap(machine, player, m_opponent, player_behind, gap)) m_gap = gap;
	} else {
		m_opponent = -1;
		m_text.clear();
		if (show) draw(machine); else restore(machine);
		return;
	}
	// the arrow: the signed gap now against the signed gap one second before (smaller: the player gained)
	const float before = m_trend[size_t(m_trend_count >= TREND_FRAMES ? m_trend_count % TREND_FRAMES : 0)];
	if (m_trend_count > 0) {
		if (m_gap < before - 0.0005f) m_arrow = UP;
		else if (m_gap > before + 0.0005f) m_arrow = DOWN;
	}
	m_trend[size_t(m_trend_count % TREND_FRAMES)] = m_gap;
	m_trend_count++;
	m_text = format(std::min(place[size_t(player)], place[size_t(m_opponent)]), m_arrow, m_gap);
	if (show) draw(machine); else restore(machine);
}

// A tile word that shows no pixel other than the pixels of the space. The game clears the EXTEND TIME banner with the
// empty tiles of its large font (8400 and 8401), not with the space.
bool battle_line::blank(model1 &machine, uint16_t word)
{
	if (word == SPACE) return true;
	if (const auto it = m_blank.find(word); it != m_blank.end()) return it->second;
	uint32_t space[64], tile[64];
	const uint16_t space_word = SPACE;
	machine.render_tiles(&space_word, 1, 1, space);
	machine.render_tiles(&word, 1, 1, tile);
	const bool empty = std::equal(std::begin(tile), std::end(tile), std::begin(space));
	m_blank[word] = empty;
	return empty;
}

// The same method as race_standings::draw: the words that the game writes in the place of the line are kept, and come back
// when the line goes. When the game writes a word that is not blank there, the line gives way to it.
void battle_line::draw(model1 &machine)
{
	const bool first = m_written.empty();
	if (first) { m_game.assign(WIDTH, SPACE); m_written.assign(WIDTH, SPACE); }
	bool game_text = false;
	for (int col = 0; col < WIDTH; col++) {
		const size_t i = size_t(col);
		const uint16_t now = machine.tile_word(uint32_t(ROW * MAP_W + COL + col));
		if (first || now != m_written[i]) m_game[i] = now;
		game_text = game_text || !blank(machine, m_game[i]);
	}
	if (game_text) m_quiet = QUIET_FRAMES;
	else if (m_quiet > 0) m_quiet--;
	if (m_quiet > 0 || m_text.empty()) { restore(machine); return; }
	const int left = (WIDTH - int(m_text.size())) / 2;
	for (int col = 0; col < WIDTH; col++) {
		const size_t i = size_t(col);
		const uint32_t at = uint32_t(ROW * MAP_W + COL + col);
		const int c = col - left;
		uint8_t code = c >= 0 && c < int(m_text.size()) ? uint8_t(m_text[size_t(c)]) : ' ';
		if (code == UP) code = UP_GLYPH;
		else if (code == DOWN) code = DOWN_GLYPH;
		const uint16_t want = uint16_t(m_font | code);
		if (machine.tile_word(at) != want) machine.tile_write(at, want);
		m_written[i] = want;
	}
}

void battle_line::show(model1 &machine, const std::string &text, bool green)
{
	m_text = text;
	m_font = green ? FONT_PLAYER : FONT;
	draw(machine);
}

void battle_line::restore(model1 &machine)
{
	if (m_written.empty()) return;
	for (int col = 0; col < WIDTH; col++) {
		const size_t i = size_t(col);
		const uint32_t at = uint32_t(ROW * MAP_W + COL + col);
		if (machine.tile_word(at) == m_written[i] && m_game[i] != m_written[i]) machine.tile_write(at, m_game[i]);
	}
	m_written.clear();
	m_game.clear();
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
	if (record < 0 || record >= m_count || m_key[size_t(record)] < 0 || m_key[size_t(record)] >= int(m_stamp.size())) return -1;
	const int stamp = m_stamp[size_t(m_key[size_t(record)])];
	return stamp < 0 ? -1 : std::max(0, m_frames - stamp);
}

int race_standings::laps_behind(int record) const
{
	if (record < 0 || record >= m_count) return 0;
	const int leader = *std::max_element(m_key.begin(), m_key.begin() + m_count);
	int laps = 0;
	while (m_key[size_t(record)] + (laps + 1) * LAP_KEYS <= leader) laps++;
	return laps;
}

std::string race_standings::format_lap(int frames)
{
	const int hundredths = std::max(0, frames) * 100 / FRAMES_PER_SECOND;
	char text[16];
	snprintf(text, sizeof text, "%d'%02d.%02d", hundredths / 6000 % 10, hundredths / 100 % 60, hundredths % 100);
	return text;
}

std::string race_standings::format_lap_gap(int frames)
{
	const int hundredths = (std::abs(frames) * 100 + FRAMES_PER_SECOND / 2) / FRAMES_PER_SECOND;
	char text[16];
	snprintf(text, sizeof text, "%c%d.%02d", frames < 0 ? '-' : '+', std::min(hundredths / 100, 99), hundredths % 100);
	return text;
}

// The time trial: the lap of the player's car (+70) goes up by one when it crosses the line. The first lap starts one frame
// before the first race frame: so the lap times are the times of the game's lap time box (measured on Big Forest,
// 2026-12-04: lap 1 0'41"87, 2680 frames).
void race_standings::trial_frame(model1 &machine)
{
	const int lap = machine.read8(CARS + uint32_t(m_player) * CAR_BYTES + CAR_LAP);
	if (m_trial_lap < 0) { m_trial_lap = lap; m_trial_start = m_frames - 2; }
	else if (lap == m_trial_lap + 1) {
		const int frames = m_frames - m_trial_start;
		m_trial_start = m_frames;
		m_trial_lap = lap;
		m_trial_laps++;
		m_trial_last = frames;
		const int best = trial_now.lap >= 0 && (trial_best.lap < 0 || trial_now.lap < trial_best.lap) ? trial_now.lap : trial_best.lap;
		m_trial_green = best < 0 || frames < best;
		if (m_trial_green) trial_now.lap = frames;
		m_trial_shown = (m_trial_green ? "NEW BEST " : "LAP ") + format_lap(frames) + (best >= 0 ? " " + format_lap_gap(frames - best) : "");
		m_trial_hold = TRIAL_HOLD;
		fprintf(stderr, "time trial: lap %d in %s (%d frames)%s\n", m_trial_laps, format_lap(frames).c_str(), frames,
			m_trial_green ? ", a new best lap" : "");
	} else if (lap != m_trial_lap) m_trial_lap = lap;   // (not a lap of the race: the game set the lap)
	if (m_trial_hold > 0) {
		m_trial_hold--;
		m_trial_text = m_trial_shown;
	} else {
		const int best = trial_now.lap >= 0 && (trial_best.lap < 0 || trial_now.lap < trial_best.lap) ? trial_now.lap : trial_best.lap;
		m_trial_text = best >= 0 ? "BEST LAP " + format_lap(best) : "TIME TRIAL";
		m_trial_green = false;
	}
	m_trial_line.show(machine, m_trial_text, m_trial_green);
}

void race_standings::start(model1 &machine)
{
	m_trial_lap = -1;
	m_trial_start = m_trial_laps = m_trial_hold = 0;
	m_trial_last = -1;
	m_trial_text.clear();
	m_trial_green = false;
	trial_now = {};
	m_stamp.clear();
	m_top = -1;
	m_frames = 0;
	m_lines.clear();
	m_col = m_row = -1;
	m_game.clear();
	m_written.clear();
	m_battle.reset();
	// the names: the player's own, then the names of the drivers 1 to 39 (driver_name_list)
	const std::vector<std::string> list = driver_name_list(machine, custom_names);
	m_count = race_car_count(machine);
	m_key.fill(-1);
	m_place.fill(MOST_CARS);
	m_player = record_of(machine.read32(PLAYER_POINTER));
	if (m_player >= m_count) m_player = -1;
	int driver = 1;
	m_driver_of_record.fill(-1);
	m_record_of_driver.fill(-1);
	for (int record = 0; record < m_count; record++) {
		if (record == m_player) {
			m_names[size_t(record)] = "YOU";
			m_driver_of_record[size_t(record)] = 0;
			m_record_of_driver[0] = record;
			continue;
		}
		m_driver_of_record[size_t(record)] = driver;
		m_record_of_driver[size_t(driver)] = record;
		char fallback[16];
		snprintf(fallback, sizeof fallback, "#%02d", driver + 1);   // (as "Driver 2" of the championship)
		m_names[size_t(record)] = size_t(driver - 1) < list.size() ? list[size_t(driver - 1)] : fallback;
		driver++;
	}
}

void race_standings::read(model1 &machine)
{
	int top = -1;
	for (uint32_t record = 0; record < uint32_t(m_count); record++) {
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
	std::array<int, MOST_CARS> order;
	order.fill(-1);
	for (int record = 0; record < m_count; record++)
		if (m_place[size_t(record)] < m_count) order[size_t(m_place[size_t(record)])] = record;
	for (int q = 0; q < m_count; q++) if (order[size_t(q)] < 0) return;   // (not a race with a place for each car)
	const int p = m_place[size_t(m_player)];
	std::vector<int> places;
	const auto add = [&](int q) { if (q >= 0 && q < m_count && std::find(places.begin(), places.end(), q) == places.end()) places.push_back(q); };
	for (int q : { 0, p - 1, p, p + 1, m_count - 1 }) add(q);
	for (int d = 2; places.size() < 5 && d < m_count; d++) { add(p - d); add(p + d); }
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
		char mark = ' ';   // (report 3: the RELODY word of the driver as one mark)
		if (const int driver = m_driver_of_record[size_t(l.record)]; marks && driver > 0) {
			const std::string word = relody_opinions::word(opinions[size_t(driver)]);
			mark = word == "Hostile" || word == "Cold" ? '!' : word == "Friendly" || word == "Ally" ? '+' : ' ';
		}
		char text[40];
		snprintf(text, sizeof text, "%2d %-3s%c%6s", q + 1, m_names[size_t(l.record)].c_str(), mark, gap.c_str());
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
	const int rows = std::max(BOX_H, AREA_END - m_row);
	const size_t cells = size_t(BOX_W) * size_t(rows);
	const bool first = m_written.empty();
	if (first) { m_game.assign(cells, SPACE); m_written.assign(cells, SPACE); }
	for (int row = 0; row < rows; row++)
		for (int col = 0; col < BOX_W; col++) {
			const size_t i = size_t(row) * BOX_W + col;
			const uint32_t at = uint32_t((m_row + row) * MAP_W + m_col + col);
			const uint16_t now = machine.tile_word(at);
			if (first || now != m_written[i]) m_game[i] = now;   // (the game wrote it: keep it for later)
			uint16_t want = SPACE;
			if (row >= BOX_H) {   // (under the list: only the lap times of the game go)
				const uint16_t code = m_game[i] & CODE_MASK;
				want = code >= LAP_FONT_FIRST && code < LAP_FONT_END ? SPACE : m_game[i];
			} else if (size_t(row) < m_lines.size()) {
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
	const int rows = int(m_written.size() / BOX_W);
	for (int row = 0; row < rows; row++)
		for (int col = 0; col < BOX_W; col++) {
			const size_t i = size_t(row) * BOX_W + col;
			const uint32_t at = uint32_t((m_row + row) * MAP_W + m_col + col);
			if (machine.tile_word(at) == m_written[i] && m_game[i] != m_written[i]) machine.tile_write(at, m_game[i]);
		}
	m_written.clear();
	m_game.clear();
}

std::string race_standings::short_name(int driver) const
{
	if (driver < 0 || driver >= MOST_CARS || m_record_of_driver[size_t(driver)] < 0) return "";
	return m_names[size_t(m_record_of_driver[size_t(driver)])];
}

void race_standings::show_note(const std::string &text)
{
	m_note = text.substr(0, size_t(m_note_patch.width));
	m_note = std::string((size_t(m_note_patch.width) - m_note.size()) / 2, ' ') + m_note;
	m_note_frames = 4 * 60;
}

void race_standings::frame(model1 &machine)
{
	const uint8_t phase = machine.work_ram()[PHASE];
	const bool race = phase == PHASE_RACE && !machine.read8(LINKED);
	// the note of report 3: 4 seconds in the race, then the game's own words come back
	if (race && enabled && m_note_frames > 0) {
		m_note_frames--;
		m_note_patch.draw(machine, { m_note }, true);
	} else {
		m_note_patch.restore(machine);
		m_note.clear();
		m_note_frames = 0;
	}
	if (!race) {
		restore(machine);
		m_battle.restore(machine);
		m_battle.reset();
		m_trial_line.restore(machine);
		m_trial_line.reset();
		m_trial_text.clear();
		m_lines.clear();
		// the race time of a time trial that reached its end (0x19: the finish, championship.cpp)
		if (time_trial && m_phase == PHASE_RACE && phase == 0x19 && m_player >= 0) {
			trial_now.race = m_frames + 1;   // (the game's clock starts one frame before the first race frame: trial_frame)
			fprintf(stderr, "time trial: the race ends in %s (%d frames)\n", format_lap(trial_now.race).c_str(), trial_now.race);
		}
		m_phase = phase;
		return;
	}
	if (m_phase != PHASE_RACE) start(machine);
	m_phase = phase;
	if (m_player < 0) return;
	m_frames++;
	if (time_trial) {
		restore(machine);
		m_battle.restore(machine);
		trial_frame(machine);
		return;
	}
	m_trial_line.restore(machine);
	read(machine);
	make_lines();
	if (enabled) draw(machine);
	else restore(machine);
	m_battle.frame(machine, m_player, m_place, enabled);
}

}
