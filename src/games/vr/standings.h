#pragma once

#include "../../machine/model1.h"
#include <array>
#include <string>
#include <vector>

namespace game::vr {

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
	// The names of the drivers 1 to 15 (the other car records in their order, as in championship.h). Names that the
	// player gives (the setting driver_names) come first. The names of the game's ranking table fill the rest.
	std::vector<std::string> custom_names;

	// At the end of each frame of the machine (before the screen is drawn).
	void frame(model1 &machine);

	struct line
	{
		int record = -1;     // the car record (0 to 15)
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

	static constexpr int FRAMES_PER_SECOND = 64;   // the game's clock (docs/STUDY-4B.md, 1.2)
	static constexpr int LAP_KEYS = 4096;          // a key for each road point of a lap
	static std::string format_time(int frames);    // "1'52.3"
	static std::string format_gap(int frames);     // "+4.5", "+59.9", "+1'40"

private:
	std::vector<int32_t> m_stamp;     // by key: the race frame where the first car reached it
	int m_top = -1;                   // the highest key that a car reached
	int m_frames = 0;                 // the race frames of this race
	uint8_t m_phase = 0;
	std::array<int, 16> m_key{};
	std::array<int, 16> m_place{};
	std::array<std::string, 16> m_names{};   // by record
	int m_player = -1;
	std::vector<line> m_lines;
	// The tiles of the box: the game's own words (put back when the list goes) and the words that the list wrote.
	int m_col = -1, m_row = -1;
	std::vector<uint16_t> m_game, m_written;

	void start(model1 &machine);
	void read(model1 &machine);
	void make_lines();
	void draw(model1 &machine);
	void restore(model1 &machine);
	bool find_box(model1 &machine);
};

// The names of the game's ranking table in the battery RAM (docs/STUDY-4B.md, 1.6): distinct, with no blank name.
std::vector<std::string> ranking_names(model1 &machine);

}
