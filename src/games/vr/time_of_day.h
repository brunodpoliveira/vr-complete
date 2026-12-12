#pragma once

// A time of day for a race (docs/STUDY-SKY.md, part 2): the colour grade of each time. The program grades only what it
// draws (model1::set_colour_grade): the 3D colours and the backdrop pens. The game's palette RAM and colour table keep
// their values, so a race with each time of day is the same race.

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdlib>
#include <string>
#include "../../machine/model1.h"

namespace game::vr {

enum day_time : int { DAY = 0, DAWN, MORNING, AFTERNOON, TWILIGHT, NIGHT, TIMES_OF_DAY };

inline const char *time_of_day_name(int t)
{
	static constexpr const char *NAMES[TIMES_OF_DAY] = { "Day", "Dawn", "Morning", "Afternoon", "Twilight", "Night" };
	return t >= 0 && t < TIMES_OF_DAY ? NAMES[t] : NAMES[0];
}

// The settings key value of a time ("day", "dawn", ...); -1 for a text that is not one.
inline int time_of_day_from(const std::string &text)
{
	for (int t = 0; t < TIMES_OF_DAY; t++) {
		std::string name = time_of_day_name(t);
		for (char &c : name) c = char(std::tolower(static_cast<unsigned char>(c)));
		if (text == name) return t;
	}
	return -1;
}

// The grade of each time. The matrix works on the 8-bit channels (rows: red, green and blue out). `horizon` is the tint
// of the bottom row of a hi-res sky band (its top row keeps the flat grade). The project owner chose the values of Dawn
// to Twilight at strength 1.0 from a sheet of pictures on 2026-12-11 (docs/STUDY-SKY.md, section 4.5, step 4).
// The strength (VR_TIME_STRENGTH, 0 to 2, 1 by default) moves each value between the identity and the grade. Only the
// picture tests use it.
inline model1::colour_grade time_of_day_grade(int t)
{
	model1::colour_grade g;
	switch (t) {
	case DAWN:      g.m = { 0.92f, 0.05f, 0.00f,  0.00f, 0.80f, 0.04f,  0.02f, 0.04f, 0.82f }; g.horizon = { 1.30f, 1.06f, 0.88f }; break;
	case MORNING:   g.m = { 0.98f, 0.00f, 0.00f,  0.00f, 1.00f, 0.02f,  0.00f, 0.02f, 1.06f }; g.horizon = { 1.08f, 1.07f, 0.98f }; break;
	case AFTERNOON: g.m = { 1.06f, 0.03f, 0.00f,  0.00f, 0.98f, 0.00f,  0.00f, 0.00f, 0.84f }; g.horizon = { 1.16f, 1.03f, 0.86f }; break;
	case TWILIGHT:  g.m = { 0.62f, 0.04f, 0.04f,  0.02f, 0.50f, 0.06f,  0.04f, 0.06f, 0.80f }; g.horizon = { 1.70f, 0.98f, 0.72f }; break;
	case NIGHT:
		// docs/STUDY-NIGHT.md, part 1: a moonlit night, blue and dim, where the road stays easy to see. The project owner
		// chose it on 2026-12-12 over a darker grade. The sky band gets a night skybox (model1::grade_sky_rows).
		g.m = { 0.28f, 0.04f, 0.03f,  0.03f, 0.34f, 0.06f,  0.05f, 0.10f, 0.58f };
		g.sky = { 0.40f, 0.42f, 0.48f };
		g.stars = 0.004f;
		break;
	default: return g;
	}
	if (const char *s = std::getenv("VR_TIME_STRENGTH")) {
		const float k = std::clamp(float(std::atof(s)), 0.0f, 2.0f);
		const model1::colour_grade id;
		for (size_t i = 0; i < g.m.size(); i++) g.m[i] = id.m[i] + (g.m[i] - id.m[i]) * k;
		for (size_t i = 0; i < g.horizon.size(); i++) g.horizon[i] = std::max(0.0f, 1.0f + (g.horizon[i] - 1.0f) * k);
	}
	return g;
}

} // namespace game::vr
