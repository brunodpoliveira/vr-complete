#pragma once
// The floodlights of a night race (docs/STUDY-NIGHT.md, part 3): lights on tall poles along the road, for the ray
// tracer. They have no model. The program places them along the line of the player's car (car_field::LINE), on the
// two sides of the road in turn, and gives model1 the ones near the car (gameplay_callbacks::world_lights).
#include "../game.h"
#include <array>
#include <cstdint>
#include <mutex>
#include <vector>

class model1;

namespace game::vr {

struct floodlights_point { float x, y, z; };

class floodlights
{
public:
	// The lights near the player's car in world space: x, y, z and a strength. In a replay that follows another car, the
	// lights near that car. None by day, with the ray tracer off, or with no player's car.
	void near(model1 &m, std::vector<game::world_light> &out);

	// The values, also from the environment for a study: VR_FLOOD_SPACING, VR_FLOOD_SIDE, VR_FLOOD_HEIGHT,
	// VR_FLOOD_STRENGTH, VR_FLOOD_REACH. VR_FLOOD_DEBUG=1 prints the heights of the line against the car.
	struct tuning {
		float spacing = 24;     // units along the line between two lights
		float side = 5;         // units to the side of the line
		float height = 9;       // units above the road
		float strength = 3;     // the strength of each light (a tunnel lamp by day has 1): the road under it near full light
		float reach = 160;      // the lights within this distance of the car go to the ray tracer
	};
	tuning tune;
	floodlights();
	// The lights that `source` built, for a replay machine: a scene restores the RAM, not the ROM bank, so the replay
	// machine reads other bytes at the line's address.
	void copy_from(floodlights &source);

private:
	void build(model1 &m, uint32_t base, uint32_t count, uint32_t car);
	std::mutex m_lock;
	uint32_t m_base = 0, m_count = 0;
	std::vector<floodlights_point> m_line;     // the points of the line, with the height from the pitch
	std::vector<floodlights_point> m_lights;   // the lights, in world space
	bool m_debug = false;
	int m_debug_frame = 0;
};

}
