#pragma once

#include "../../machine/model1.h"
#include <string>
#include <vector>

namespace game::vr {

// A part of tile map 0 (the text layer of the race screen and of the screens after a race) that the program writes in an
// 8 x 8 font of the game, and gives back to the game later: the game's own words are kept while the program writes over
// them. docs/STUDY-4B.md, 1.4.
struct tile_patch
{
	// The fonts: the tile code is the ASCII code. 8000 plus the code: white. C000 plus the code: green, with a dark edge.
	static constexpr uint16_t WHITE = 0x8000, GREEN = 0xc000, SPACE = 0x8020;
	static constexpr int MAP_W = 64;

	int row = 0, col = 0, width = 0, rows = 0;
	uint16_t font = GREEN;
	tile_patch(int row, int col, int width, int rows, uint16_t font = GREEN) : row(row), col(col), width(width), rows(rows), font(font) {}
	// The lines from the first row and column. blank: the cells with no text are spaces, else the game's own words.
	void draw(model1 &machine, const std::vector<std::string> &lines, bool blank);
	void restore(model1 &machine);
	bool drawn() const { return !m_written.empty(); }

private:
	std::vector<uint16_t> m_game, m_written;
};

}
