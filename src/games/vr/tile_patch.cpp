#include "tile_patch.h"

namespace game::vr {

void tile_patch::draw(model1 &machine, const std::vector<std::string> &lines, bool blank)
{
	const size_t cells = size_t(width) * rows;
	const bool first = m_written.empty();
	if (first) { m_game.assign(cells, SPACE); m_written.assign(cells, SPACE); }
	for (int r = 0; r < rows; r++)
		for (int c = 0; c < width; c++) {
			const size_t i = size_t(r) * width + c;
			const uint32_t at = uint32_t((row + r) * MAP_W + col + c);
			const uint16_t now = machine.tile_word(at);
			if (first || now != m_written[i]) m_game[i] = now;   // (the game wrote it: keep it for later)
			uint16_t want = blank ? SPACE : m_game[i];
			if (size_t(r) < lines.size() && size_t(c) < lines[size_t(r)].size())
				want = uint16_t(font | uint8_t(lines[size_t(r)][size_t(c)]));
			if (now != want) machine.tile_write(at, want);
			m_written[i] = want;
		}
}

void tile_patch::restore(model1 &machine)
{
	if (m_written.empty()) return;
	for (int r = 0; r < rows; r++)
		for (int c = 0; c < width; c++) {
			const size_t i = size_t(r) * width + c;
			const uint32_t at = uint32_t((row + r) * MAP_W + col + c);
			if (machine.tile_word(at) == m_written[i] && m_game[i] != m_written[i]) machine.tile_write(at, m_game[i]);
		}
	m_written.clear();
	m_game.clear();
}

}
