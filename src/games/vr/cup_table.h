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

// A part of tile map 0 that the program writes in the game's green 8 x 8 font (C000 plus the ASCII code), and gives back to
// the game later: the game's own words are kept while the program writes over them.
struct tile_patch
{
	int row = 0, col = 0, width = 0, rows = 0;
	tile_patch(int row, int col, int width, int rows) : row(row), col(col), width(width), rows(rows) {}
	// The lines from the first row and column. blank: the cells with no text are spaces, else the game's own words.
	void draw(model1 &machine, const std::vector<std::string> &lines, bool blank);
	void restore(model1 &machine);

private:
	std::vector<uint16_t> m_game, m_written;
};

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
	// The end of a cup with the player in the top three (report 2.5): the podium scene of the game (phases 1F and 20, which
	// the game shows only after a race that the player wins) comes after the last race, and these lines show above the
	// staff names of phase 20. Only after a race that the player finishes (the podium comes after phase 1A).
	void show_podium(std::vector<std::string> lines);
	const std::vector<std::string> &podium() const { return m_podium; }
	// At the end of each frame of the machine (before the screen is drawn).
	void frame(model1 &machine);
	const std::vector<std::string> &lines() const { return m_lines; }
	bool on_screen() const { return m_phase == PHASE_RESULT && !m_lines.empty(); }
	int held_frames() const { return m_held; }

	static constexpr int WIDTH = 40;
	static constexpr uint8_t PHASE_RESULT = 0x1c, PHASE_GOAL = 0x1a, PHASE_PODIUM = 0x20;
	// The podium lines: at the top of the screen, across it. The staff names of phase 20 use rows 32 to 46, and the game
	// leaves rows 0 to 31 empty.
	static constexpr int PODIUM_ROW = 2, PODIUM_ROWS = 6, PODIUM_WIDTH = 62;

private:
	std::vector<std::string> m_lines;
	int m_player_line = -1;
	uint8_t m_phase = 0;
	bool m_start = false, m_released = false;
	int m_held = 0;
	tile_patch m_patch{ 22, (62 - WIDTH) / 2, WIDTH, 18 };
	std::vector<std::string> m_podium;
	tile_patch m_podium_patch{ PODIUM_ROW, 0, PODIUM_WIDTH, PODIUM_ROWS };

	void podium_frame(model1 &machine, uint8_t phase, uint8_t before);
};

}
