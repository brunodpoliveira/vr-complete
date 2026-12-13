// The floodlights of a night race (docs/STUDY-NIGHT.md, part 3). See floodlights.h.
#include "floodlights.h"
#include "car_record.h"
#include "cars.h"
#include "../../machine/model1.h"
#include <bit>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace game::vr {

namespace {
float env_float(const char *name, float fallback)
{
	const char *e = getenv(name);
	return e ? float(atof(e)) : fallback;
}
float read_float(model1 &m, uint32_t at) { return std::bit_cast<float>(m.read32(at)); }
// a word at an odd address, byte by byte (as the autopilot reads them)
uint32_t read_word(model1 &m, uint32_t at) { return m.read8(at) | m.read8(at + 1) << 8; }
// The sign of the pitch of a line point against the height (the world's y), and the side of "up" in y. Measured with
// VR_FLOOD_DEBUG=1 (the heights of the line against the car along a lap).
const float PITCH_SIGN = env_float("VR_FLOOD_PITCH_SIGN", 1);
const float UP = env_float("VR_FLOOD_UP", 1);
}

// the point of the line nearest to x, z (the car's LINE_PLACE does not move in the race: the player drives)
static uint32_t nearest_point(const std::vector<floodlights_point> &line, float x, float z)
{
	uint32_t best = 0;
	float distance = 1e30f;
	for (uint32_t k = 0; k < line.size(); k++)
		if (const float d = (line[k].x - x) * (line[k].x - x) + (line[k].z - z) * (line[k].z - z); d < distance) {
			distance = d;
			best = k;
		}
	return best;
}

floodlights::floodlights()
{
	tune.spacing = std::max(4.0f, env_float("VR_FLOOD_SPACING", tune.spacing));
	tune.side = env_float("VR_FLOOD_SIDE", tune.side);
	tune.height = env_float("VR_FLOOD_HEIGHT", tune.height);
	tune.strength = env_float("VR_FLOOD_STRENGTH", tune.strength);
	tune.reach = env_float("VR_FLOOD_REACH", tune.reach);
	m_debug = getenv("VR_FLOOD_DEBUG") != nullptr;
}

void floodlights::build(model1 &m, uint32_t base, uint32_t count, uint32_t car)
{
	m_base = base;
	m_count = count;
	m_line.clear();
	m_lights.clear();
	if (count < 8) return;
	// the heights from the pitch of each point, then the error of the closed loop spread along it
	std::vector<float> along(count + 1, 0.0f);
	m_line.resize(count);
	float y = 0;
	for (uint32_t k = 0; k < count; k++) {
		const uint32_t at = base + k * line::POINT_BYTES, next = base + ((k + 1) % count) * line::POINT_BYTES;
		const float x = read_float(m, at + line::X), z = read_float(m, at + line::Z);
		m_line[k] = {x, y, z};
		const float d = std::hypot(read_float(m, next + line::X) - x, read_float(m, next + line::Z) - z);
		const float pitch = float(int16_t(read_word(m, at + line::PITCH))) * (2.0f * 3.14159265f / 65536.0f);
		y += PITCH_SIGN * std::tan(std::clamp(pitch, -0.5f, 0.5f)) * d;
		along[k + 1] = along[k] + d;
	}
	const float length = along[count];
	// (a lap of a course is some thousands of units: a longer line is not a course line, and its loop below never ends)
	if (!(length > 0) || !(length < 1e6f)) {
		if (m_debug) fprintf(stderr, "flood: line %06x, %u points, length %g: no lights\n", base, count, length);
		m_line.clear();
		return;
	}
	for (uint32_t k = 0; k < count; k++) m_line[k].y -= y * along[k] / length;
	// the height of the road at the car
	const uint32_t at_car = nearest_point(m_line, read_float(m, car + car_field::X), read_float(m, car + car_field::Z));
	const float offset = read_float(m, car + 0x22) - m_line[at_car].y;
	for (auto &p : m_line) p.y += offset;
	// a light each `spacing` units, on the two sides in turn
	int n = 0;
	for (float s = 0; s < length; s += tune.spacing, n++) {
		uint32_t k = 0;
		while (k + 1 < count && along[k + 1] <= s) k++;
		const floodlights_point &a = m_line[k], &b = m_line[(k + 1) % count];
		const float d = along[k + 1] - along[k], t = d > 0 ? (s - along[k]) / d : 0;
		const float dx = b.x - a.x, dz = b.z - a.z, l = std::hypot(dx, dz);
		const float side = (n & 1 ? 1.0f : -1.0f) * tune.side;
		const float sx = l > 0 ? dz / l * side : 0, sz = l > 0 ? -dx / l * side : 0;
		m_lights.push_back({a.x + dx * t + sx, a.y + (b.y - a.y) * t + UP * tune.height, a.z + dz * t + sz});
	}
	if (m_debug)
		fprintf(stderr, "flood: line %06x, %u points, %.0f units long, closing error %.2f, %zu lights\n", base, count, length,
			y, m_lights.size());
}

void floodlights::copy_from(floodlights &source)
{
	if (&source == this) return;
	std::scoped_lock lock(m_lock, source.m_lock);
	if (source.m_lights.empty() || (m_base == source.m_base && m_count == source.m_count && m_lights.size() == source.m_lights.size()))
		return;
	m_base = source.m_base;
	m_count = source.m_count;
	m_line = source.m_line;
	m_lights = source.m_lights;
}

void floodlights::near(model1 &m, std::vector<game::world_light> &out)
{
	if (!m.night_sky() || !m.rt_shadows_enabled() || !m.rt_reflections_enabled()) return;
	const uint32_t car = m.read32(PLAYER_RECORD);
	if (car_record_index(car) < 0) return;
	const uint32_t base = m.read32(car + car_field::LINE);
	const uint32_t count = read_word(m, car + car_field::LINE_POINTS);
	if (m_debug && ++m_debug_frame % 60 == 1)
		fprintf(stderr, "flood: car %06x line %06x count %u\n", car, base, count);
	if (count < 8 || count > 4000) return;
	std::lock_guard lock(m_lock);
	if (base != m_base || count != m_count) build(m, base, count, car);
	// The lamps stand along the player's line. A replay that follows another car lights the lamps near that car.
	const uint32_t followed = m.replay_camera_override() ? m.replay_camera_override()->owner : 0;
	const uint32_t near_car = followed && car_record_index(followed) >= 0 ? followed : car;
	const float cx = read_float(m, near_car + car_field::X), cy = read_float(m, near_car + 0x22),
		cz = read_float(m, near_car + car_field::Z);
	if (m_debug && m_debug_frame % 60 == 1 && !m_line.empty()) {
		const uint32_t at = nearest_point(m_line, cx, cz);
		std::array<float, 12> c;
		for (int i = 0; i < 12; i++) c[size_t(i)] = std::bit_cast<float>(m.read32(0x501b00 + uint32_t(i) * 4));
		// the eye: minus the turn's transpose times the translation
		const float ey = -(c[3] * c[9] + c[4] * c[10] + c[5] * c[11]);
		fprintf(stderr, "flood: point %u car y %.2f line y %.2f (off %.2f) eye y %.2f (eye - car %.2f)\n", at, cy,
			m_line[at].y, cy - m_line[at].y, ey, ey - cy);
		// the nearest light: its distance in x and z, and its height above the car
		const floodlights_point *n = nullptr;
		float best = 1e30f;
		for (const auto &p : m_lights)
			if (const float d = (p.x - cx) * (p.x - cx) + (p.z - cz) * (p.z - cz); d < best) { best = d; n = &p; }
		if (n) fprintf(stderr, "flood: nearest light %.1f units away, %.2f above the car\n", std::sqrt(best), n->y - cy);
	}
	const float reach2 = tune.reach * tune.reach;
	for (const auto &p : m_lights) {
		const float dx = p.x - cx, dz = p.z - cz;
		if (dx * dx + dz * dz <= reach2) out.push_back({{p.x, p.y, p.z}, tune.strength});
	}
}

}
