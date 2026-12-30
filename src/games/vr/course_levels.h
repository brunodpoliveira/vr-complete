#pragma once

#include "../../machine/model1.h"
#include "tile_patch.h"
#include <array>
#include <string>
#include <vector>

namespace game::vr {

// The course screen of a course pack by level (GitHub issue 15). The screen has three places with the fixed words BEGINNER,
// MEDIUM and EXPERT. The builder's screen (extended/vrtools/arcade/select.py) shows three neighbours of its list there, so
// the word under a course was often wrong. Here each place shows a course of its own level: Left and Right choose the level,
// and the gear lever chooses the course of that level.
//
// The change goes into the program ROM of the running machine, before the recompiler reads it. So each set that a player
// built before works with it, with no new build.
class course_levels
{
public:
	static constexpr int LEVELS = 3;
	using shown_courses = std::array<int, LEVELS>;   // by level: the course that its place shows

	// Changes the course screen of a pack: `entries` courses in its directory (pack_set_entries), `count` of them on the
	// screen (course_pack_names). False: the arcade set, or a pack with other code (its screen stays as it was).
	bool install(model1 &machine, int entries, int count);
	bool installed() const { return !m_level.empty(); }
	// Once a game frame, before the machine runs: the first courses of the screen, and the line with the help text.
	void frame(model1 &machine);

	// by course: 0 beginner, 1 medium, 2 expert (empty: not installed)
	const std::vector<int> &levels() const { return m_level; }
	shown_courses shown(model1 &machine) const;
	// The place of its level shows this course from the next frame.
	void choose(model1 &machine, int course);

private:
	std::vector<int> m_level;
	int m_course = -1, m_stable = 0;
	tile_patch m_help{ 27, 0, 62, 1, tile_patch::GREEN };
};

}
