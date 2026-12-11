#pragma once

#include "../../machine/model1.h"
#include "cars.h"
#include "tile_patch.h"
#include <array>
#include <string>
#include <unordered_map>
#include <vector>

namespace game::vr {

// The battle line (report 7.1 of docs/ROADMAP.md, docs/STUDY-4B.md 2.2): one line in the game's 8 x 8 font, for example
// "BATTLE FOR 7TH ^0.576", when the car in front of the player is less than 1.5 seconds away or the car behind is less
// than 1.0 second away. The position is the higher place of the two cars. The gap is the distance between the two cars
// (+1E and +26 of the car records) divided by the speed of the car behind (+14), in seconds of the game's clock. The arrow
// is up when the player gained in the last second, and down when the player lost. The line stays while the battle lasts
// and for 2 seconds after.
class battle_line
{
public:
	void reset();
	// On each race frame. place: the place of each car record (from 0). show: false puts the game's words back.
	void frame(model1 &machine, int player, const std::array<int, MOST_CARS> &place, bool show);
	void restore(model1 &machine);
	// A line of the program in place of the battle (the time trial): the same row, and the same rule for the game's text.
	// green: the game's green font, else the white font.
	void show(model1 &machine, const std::string &text, bool green);

	const std::string &text() const { return m_text; }   // the line on the screen now (empty: no line)
	int opponent() const { return m_text.empty() ? -1 : m_opponent; }
	float gap() const { return m_gap; }                  // in seconds: more than 0 when the player is behind

	static constexpr float FRONT_SECONDS = 1.5f, BEHIND_SECONDS = 1.0f;
	static constexpr int HOLD_FRAMES = 2 * 64, TREND_FRAMES = 64;   // (the game's clock: 64 frames a second)
	// When the game writes its own text in the row of the line (the EXTEND TIME banner flashes there each 16 frames), the
	// line goes, and it comes back 1 second after the last frame with game text.
	static constexpr int QUIET_FRAMES = 64;
	// The speed word +14 is in km/h, and the positions are in metres: on Big Forest the car moves 1 / 230.24 of its speed in
	// a frame on average (the game moves the cars on each second frame only).
	static constexpr float METRES_PER_FRAME = 1.0f / 3.6f / 64.0f;
	static constexpr int MIN_SPEED = 20;   // km/h: under it the gap is not known
	// The place in tile map 0: row 7, under the TIME counter (the game leaves rows 6 to 21 empty from column 18 to 48 in a race).
	// The line ends at column 40, 3 columns from the standings (column 43). In widescreen the picture joins text that is
	// 2 columns apart or less into one group, and a group across the middle stays in the middle (model1::pin_hud_tiles).
	static constexpr int ROW = 7, COL = 19, WIDTH = 22;
	// The text has '^' and 'v' for the arrow. On the screen they are the arrows of the game's font (codes 1E and 1F).
	static constexpr char UP = '^', DOWN = 'v';
	static constexpr uint8_t UP_GLYPH = 0x1e, DOWN_GLYPH = 0x1f;
	static std::string format(int place, char arrow, float seconds);   // "BATTLE FOR 7TH ^0.576"

private:
	int m_opponent = -1;
	int m_hold = 0;          // the frames that the line stays when the battle stopped
	float m_gap = 0;
	char m_arrow = ' ';
	std::array<float, TREND_FRAMES> m_trend{};   // the signed gaps of the last second
	int m_trend_count = 0;
	int m_quiet = 0;         // the frames that the line stays away after game text in its row
	std::unordered_map<uint16_t, bool> m_blank;   // by tile word: no pixel other than the pixels of the space
	std::string m_text;
	uint16_t m_font = 0x8000;   // (the white font; 0xC000 the green font)
	std::vector<uint16_t> m_game, m_written;   // (as race_standings: the game's words and the words of the line)

	bool signed_gap(model1 &machine, int player, int other, bool behind, float &gap) const;
	bool blank(model1 &machine, uint16_t word);
	void draw(model1 &machine);
};

// The standings in the race (report 7 of docs/ROADMAP.md, docs/STUDY-4B.md): five lines in place of the lap time box of the
// game, in the game's own 8 x 8 font. The leader, the car in front of the player, the player, the car behind and the last
// car, each with a name of three letters and the gap to the leader. The leader shows the race time, and the player's line
// also shows the gap to the car in front.
//
// The game gives each car its lap (+70 of the car record) and its road point in the lap (+A6). The standings keep the race
// frame where the first car reached each road point of each lap. The gap of a car is the race frame now minus the frame
// where the leader was at the car's road point. The game's clock counts 64 frames a second.
class race_standings
{
public:
	bool enabled = true;
	// The time trial (docs/ROADMAP.md, "A time trial"): the player races alone, so the game's own lap time box stays, with no
	// list and no battle line. A line under the TIME counter gives the best lap of this course. For 4 seconds after each lap
	// it gives the time of that lap and its gap to the best lap, in green for a new best lap. The host sets trial_best before
	// the race and keeps the times of trial_now (times in frames of the game's clock; -1: none).
	bool time_trial = false;
	struct trial_times
	{
		int lap = -1;    // the best lap
		int race = -1;   // the race time of a race to its end
	};
	trial_times trial_best, trial_now;
	int trial_laps() const { return m_trial_laps; }       // the laps of this race to their end
	int trial_last_lap() const { return m_trial_last; }   // the time of the last lap to its end (-1: none yet)
	const std::string &trial_text() const { return m_trial_text; }   // the line on the screen now (empty: none)
	static std::string format_lap(int frames);              // "0'25.31": hundredths of a second
	static std::string format_lap_gap(int frames);          // "+0.71", "-0.21"
	static constexpr int TRIAL_HOLD = 4 * 64;               // the frames that the time of a lap stays

	// The names of the drivers 1 to 39 (the other car records in their order, as in championship.h). Names that the
	// player gives (the setting driver_names) come first. The names of the game's ranking table and the program's own names
	// fill the rest (driver_name_list).
	std::vector<std::string> custom_names;

	// At the end of each frame of the machine (before the screen is drawn).
	void frame(model1 &machine);

	// RELODY in the game screen (report 3 of docs/ROADMAP.md, docs/STUDY-4B.md 2.3). marks: a mark after each name of the
	// list, "!" for a driver that is Hostile or Cold and "+" for a driver that is Friendly or Ally. opinions: the RELODY
	// opinions by driver (0 the player, 1 to 39 the other car records in their order, as in championship.h).
	bool marks = false;
	std::array<int, MOST_CARS> opinions{};
	// A note in the game's white 8 x 8 font on row 47, the last row, under SPEED and the level, for 4 seconds.
	void show_note(const std::string &text);
	const std::string &note() const { return m_note; }
	// The name of three letters of a driver (championship.h numbers), "" before the race starts.
	std::string short_name(int driver) const;

	struct line
	{
		int record = -1;     // the car record (0 to 39)
		int place = 0;       // from 0
		bool player = false;
		std::string text;    // the 18 characters on the screen
	};
	// The lines on the screen now (empty: no list).
	const std::vector<line> &lines() const { return m_lines; }
	// The gap of a car record to the leader in race frames (-1: not known), and the laps that it is behind.
	int gap_frames(int record) const;
	int laps_behind(int record) const;
	int race_frames() const { return m_frames; }
	const battle_line &battle() const { return m_battle; }   // report 7.1

	static constexpr int FRAMES_PER_SECOND = 64;   // the game's clock (docs/STUDY-4B.md, 1.2)
	static constexpr int LAP_KEYS = 4096;          // a key for each road point of a lap
	static std::string format_time(int frames);    // "1'52.3"
	static std::string format_gap(int frames);     // "+4.5", "+59.9", "+1'40"

private:
	std::vector<int32_t> m_stamp;     // by key: the race frame where the first car reached it
	int m_top = -1;                   // the highest key that a car reached
	int m_frames = 0;                 // the race frames of this race
	uint8_t m_phase = 0;
	int m_count = ARCADE_CARS;        // the cars of this race (cars.h)
	std::array<int, MOST_CARS> m_key{};
	std::array<int, MOST_CARS> m_place{};
	std::array<std::string, MOST_CARS> m_names{};   // by record
	int m_player = -1;
	std::vector<line> m_lines;
	// The tiles of the box: the game's own words (put back when the list goes) and the words that the list wrote.
	int m_col = -1, m_row = -1;
	std::vector<uint16_t> m_game, m_written;
	battle_line m_battle;
	std::array<int, MOST_CARS> m_driver_of_record{};   // (championship.h numbers)
	std::array<int, MOST_CARS> m_record_of_driver{};
	std::string m_note;
	int m_note_frames = 0;
	// The note: row 47, columns 13 to 50. The race screen leaves row 47 empty. Row 44 is not free: SPEED is at columns 2 to
	// 11, the level at 51 to 58, and with the manual gearbox the gear at rows 44 to 46, columns 14 to 17 (a note on row 44
	// cut the top of the gear, found by the battle-line session on 2026-12-02).
	tile_patch m_note_patch{ 47, 13, 38, 1, tile_patch::WHITE };
	// The time trial: the line in the row of the battle line, the lap of the player's car at the last frame, the race frame
	// where the lap started, and the lap time on the screen with the frames that it stays.
	battle_line m_trial_line;
	int m_trial_lap = -1, m_trial_start = 0, m_trial_laps = 0, m_trial_hold = 0, m_trial_last = -1;
	std::string m_trial_text, m_trial_shown;
	bool m_trial_green = false;
	void trial_frame(model1 &machine);

	void start(model1 &machine);
	void read(model1 &machine);
	void make_lines();
	void draw(model1 &machine);
	void restore(model1 &machine);
	bool find_box(model1 &machine);
};

// The names of the game's ranking table in the battery RAM (docs/STUDY-4B.md, 1.6): distinct, with no blank name.
std::vector<std::string> ranking_names(model1 &machine);

// The names of the drivers 1 to 39, with no name two times: the names that the player gives (the setting driver_names),
// then the names of the ranking table, then (with `extras`) the program's own names (EXTRA_DRIVER_NAMES in standings.cpp).
// With `extras` the list has at least 39 names.
std::vector<std::string> driver_name_list(model1 &machine, const std::vector<std::string> &custom, bool extras = true);

}
