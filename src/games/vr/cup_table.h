#pragma once

#include "../../machine/model1.h"
#include <array>
#include <string>
#include <vector>

namespace game::vr {

// The names of three letters of the 16 drivers of a race (docs/STUDY-4B.md, 1.6), by the driver numbers of the championship
// (championship.h): 0 is the player ("YOU"), 1 to 15 the other car records in their order. The names that the player gives
// (the setting driver_names) come first, then the names of the game's ranking table, then "#02" to "#16".
std::array<std::string, 16> short_driver_names(model1 &machine, const std::vector<std::string> &custom);

// The lines of the cup table: a title ("ARCADE CUP  RACE 2 OF 3", "PRESS START" at the right with `press_start`), a header,
// and a line for each driver: the place in the cup, the name, the points, the points of this race, the change of place
// ("^2" up, "v1" down, "-" the same), and the RELODY word when `opinions` is not null. `before` and `after` are the
// standings of the cup (championship::standings) before and after the race. `player_line`: the player's line.
struct cup_lines
{
	std::vector<std::string> lines;
	int player_line = -1;
};
cup_lines make_cup_lines(const std::string &cup_name, int race, int races, const std::vector<std::pair<int, int>> &before,
	const std::vector<std::pair<int, int>> &after, const std::array<std::string, 16> &names, const std::array<int, 16> *opinions,
	bool press_start);

// The cup table after a race of a cup (report 2.4 of docs/ROADMAP.md, docs/STUDY-4B.md 2.4): on the RESULT screen of the game
// (phase 1C), in its empty rows 22 to 39, in the game's 8 x 8 font. With `hold`, the RESULT screen stays until the player
// presses Start, for 60 seconds at most.
class cup_table
{
public:
	bool hold = true;
	// The lines for the next RESULT screen (40 characters each, 18 lines at most). `player_line`: the line that gets a ">"
	// at its start.
	void show(std::vector<std::string> lines, int player_line);
	// At the end of each frame of the machine (before the screen is drawn).
	void frame(model1 &machine);
	const std::vector<std::string> &lines() const { return m_lines; }
	bool on_screen() const { return m_phase == PHASE_RESULT && !m_lines.empty(); }
	int held_frames() const { return m_held; }

	static constexpr int WIDTH = 40;
	static constexpr uint8_t PHASE_RESULT = 0x1c;

private:
	std::vector<std::string> m_lines;
	int m_player_line = -1;
	uint8_t m_phase = 0;
	bool m_start = false, m_released = false;
	int m_held = 0;
	std::vector<uint16_t> m_game, m_written;

	void draw(model1 &machine);
	void restore(model1 &machine);
};

}
