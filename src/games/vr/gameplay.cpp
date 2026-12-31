#include "gameplay.h"
#include "floodlights.h"
#include "../settings.h"
#include "../../machine/model1.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <limits>
#include <map>
#include <set>
#include <tuple>
#include <utility>
#include <glm/glm.hpp>

namespace game::vr {

namespace {
constexpr uint32_t TRACK_SELECT_CAMERA = 0x00502150;
constexpr uint32_t SCENERY_COUNT = 0x1cc0;
constexpr uint32_t CAR_DIRECTORY = 0x322000;   // a course pack's car directory (extended/vrtools/arcade/cars.py)
constexpr uint32_t CAR_OLD_ENTRY_BYTES = 72;   // an entry of a directory whose header has no entry size (a pack from before 2026-11-30)
constexpr uint32_t CAR_RIVAL_POINTERS = 44;    // in an entry: the five model pointers for another driver's car (0: none)
constexpr uint32_t CAR_HANDLING = 64;          // in an entry: the address of the car's six handling tables (0: the arcade's)
// The six tables of the player's drive train (cars.py, ARCADE_TABLES): the cell that holds each one's address for the
// game's code, the arcade's own table, and the table's offset in a car's handling tables.
constexpr uint32_t CAR_HANDLING_CELLS = 0x411fd0;
constexpr std::array<uint32_t, 6> ARCADE_HANDLING{ 0xfd15fb, 0xfd183b, 0xfd37ba, 0xfd37d6, 0xfd37f2, 0xfd380e };
constexpr std::array<uint32_t, 6> HANDLING_OFFSETS{ 0, 576, 1152, 1180, 1208, 1236 };
constexpr uint32_t CAR_GRIP = 68;              // in an entry, 16 bits with a sign: what the car adds to the game's grip base (cars.py, GRIP)
constexpr uint32_t CAR_GRIP_CELL = 0x411fe8;   // that value for the pack's grip routine (0: the arcade's grip)
constexpr uint32_t CAR_CLOCK = 70;             // in an entry, 16 bits: the share of the race clock's steps to skip, in 1/256 (cars.py, clock_skip)
constexpr uint32_t CAR_CLOCK_CELL = 0x411fec;  // that share for the pack's clock routine (0: the arcade's clock)
constexpr uint32_t CAR_ENGINE = 72;            // in an entry of 76 bytes or more: the engine pitch's factor and shift (cars.py, ENGINE)
constexpr uint32_t CAR_ENGINE_CELL = 0x411fc4; // that word for the pack's engine sound routine (0: the arcade's pitch)
constexpr uint32_t CAR_BRAKE = 76;             // in an entry of 80 bytes or more: the brake force, a float (cars.py, BRAKE)
constexpr uint32_t CAR_COUNT_CELL = 0x411f80;  // the Cars setting, a byte, for the pack's count routine (morecars.COUNT_CELL)
constexpr uint32_t CAR_BRAKE_CELL = 0x411fc0;  // that float for the pack's brake code: it must hold one at each moment
constexpr uint32_t ARCADE_BRAKE = 0x44e38000;  // 1820.0, the arcade's brake force
constexpr uint32_t CAR_BRAKE_LIMIT_CELL = 0x411fbc;   // the same force with a minus sign: the limit of the net force
constexpr uint32_t CAR_WHEEL_CELL = 0x411ff0;  // the wheel table's address for the game's wheel code (cars.py, WHEEL_CELL)
constexpr uint32_t CAR_WHEEL_TABLE = 0xfd3856; // the arcade car's own table
// The shadow of a car (GitHub issue 4, item 1). The game draws one shadow object under each car: 12A822, the outline of the
// F-1 with its wheels seen from above (x from -1.1 to 1.1, z from -2.0 to 2.3: 0.1 behind the F-1, whose wheels and body go
// from -1.86 to 2.4). A pack writes after each wheel table of its directory the outline of that car with its wheels
// (cardir.py, SHADOW_MAGIC): the magic word, the lowest and the highest z, and 8 half widths from back to front. The runtime
// moves each corner of the F-1's shadow onto that outline (car_shadow).
constexpr uint32_t CAR_SHADOW = 96;            // in a wheel table: after the four places and the four scales
constexpr uint32_t CAR_SHADOW_MAGIC = 0x57444853;   // "SHDW"
constexpr uint32_t ARCADE_SHADOW = 0x12a822;   // the F-1's shadow object (racing; 12A927 is the one at the pit start)
constexpr float ARCADE_SHADOW_BACK = -2.0f, ARCADE_SHADOW_FRONT = 2.3f, SHADOW_BEHIND = 0.1f;
constexpr int SHADOW_WIDTHS = 8;
// The cockpits (docs/STUDY-COCKPITS.md; cardir.py, COCKPIT_CELLS). A car with its own cockpit has D, its steering wheel's place
// less the F-1's (y and z, two floats), at CAR_COCKPIT of its entry: 0 and 0 for a car that keeps the arcade's dashboard. The
// pack's code reads the cockpit view's table, the dashboard's four places and the three damaged cockpit records from cells.
constexpr uint32_t CAR_COCKPIT = 80;
constexpr uint32_t CAR_NEEDLE = 88;            // in an entry of 96 bytes or more: the needle's pivot on the car's dial (y, z; 0 and 0:
                                               // the arcade's place moved by D)
constexpr uint32_t CAR_VIEW_CELLS = 0x411e00;      // 4 rows of 12 bytes: the height and distance offsets (floats), the mode
constexpr uint32_t CAR_INTERIOR_CELLS = 0x411e30;  // y and z of the backing, the panel, the needle and the steering wheel
constexpr uint32_t CAR_DAMAGED_CELLS = 0x411e50;   // the three records drawn in place of the cockpit object after a crash
constexpr uint32_t ARCADE_VIEW_TABLE = 0xff15c6;   // OPTION-B: the game's view table (FF150F reads it)
constexpr std::array<uint32_t, 8> ARCADE_INTERIOR{ 0x3ecb4396, 0x3f7851ec, 0x3ecdd2f2, 0x3f75c28f,   // OPTION-B: the floats of
	0x3ecccccd, 0x3f733333, 0x3ec7ae14, 0x3f666666 };                                             // FF0E62 to FF0F51
constexpr std::array<uint32_t, 3> ARCADE_DAMAGED_COCKPITS{ 0x2e1270, 0x2e1280, 0x2e1290 };   // OPTION-B: FF0CEC, FF0CCE, FF0CDD
constexpr std::array<uint32_t, 2> ARCADE_DASHBOARD{ 0x2e0780, 0x2e0790 };   // OPTION-B: the records of the backing and the panel
constexpr double COCKPIT_PITCH = 2048.0 / 65536.0 * 2.0 * 3.14159265358979323846;   // OPTION-B: FF13DC, the camera's pitch
// The polygon palette in the program ROM (1024 words): the boot code copies it to the palette RAM for each course
// (extended/vrtools/arcade/colours.py, PALETTE_ROM). The converted courses and the cars of a pack use the same palette.
constexpr uint32_t POLYGON_PALETTE = 0x2ec980;

// The model pointers for the car of the other driver in record `k` (0 to 15) when the other
// drivers' cars are mixed: the address of five pointers in the directory, or 0 for the arcade's
// own car. The cars with a model for another driver take turns with the arcade car.
// The pool of scenery records: 127 records of 0x80 bytes after the record at 407880. A pack with room for 40 cars has 221
// objects in place of 197 (the count at FD26E0, morecars.py), and it moves the pool to work RAM (extended/vrtools/arcade/morecars.py).
// Then the cell 501358 gives the pool's first record.
uint32_t board_first(model1 &machine)
{
	return (has_room_for_cars(machine) ? machine.read32(0x501358) : 0x407880) + 0x80;
}
uint32_t board_limit(model1 &machine) { return board_first(machine) + 0x80 * 127; }

uint32_t rival_pointers(model1 &machine, const gameplay_state &state, uint32_t k)
{
	std::array<uint32_t, 17> with_model{};
	uint32_t count = 0;
	for (uint32_t c = 0; c < uint32_t(state.cars) && c < 16; c++) {
		const uint32_t table = CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * c + CAR_RIVAL_POINTERS;
		if (machine.read32(table)) with_model[count++] = table;
	}
	if (!count) return 0;
	const uint32_t turn = k % (count + 1);
	return turn ? with_model[turn - 1] : 0;
}
// The five model pointers that the other driver k takes (batch 9): mixed, the directory's cars in turn; the player's car,
// that car's pointers when it has a model for another driver. 0: the arcade's own car.
uint32_t rival_table(model1 &machine, const gameplay_state &state, uint32_t k)
{
	if (!state.cars) return 0;
	const int mode = state.time_trial_race ? 2 : state.rival_cars;   // (the ghost of a time trial has the player's car)
	if (mode == 1) return rival_pointers(machine, state, k);
	if (mode != 2 || state.car <= 0 || state.car > state.cars) return 0;
	const uint32_t table = CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * uint32_t(state.car - 1) + CAR_RIVAL_POINTERS;
	return machine.read32(table) ? table : 0;
}
// Night, part 4 (docs/STUDY-NIGHT.md): the lights of the cars at night with the ray tracer on. Each car has a red tail light,
// and a closed car has a headlight. The lights ride on the car's shadow object (object_effects::lights): the shadow is at
// the car's place on the road, as the game draws it in each picture (also between two game frames, and in a replay).
// Its z goes to the front of the car, its y up. VR_CAR_LIGHTS=0 turns them off (a study).
struct car_light_tuning
{
	float head_height = 0.55f, head_drop = 0.06f, head_cone = 0.93f, head_reach = 40, head_strength = 8;
	float tail_height = 0.5f, tail_reach = 6, tail_strength = 1.5f;
	std::array<float, 3> head_colour{150, 145, 125}, tail_colour{120, 8, 0};
	bool on = true;
};
const car_light_tuning &car_lights_tuning()
{
	static const car_light_tuning tune = [] {
		car_light_tuning t;
		const auto read = [](const char *name, float &value) { if (const char *v = getenv(name)) value = float(atof(v)); };
		read("VR_CAR_HEAD_HEIGHT", t.head_height);
		read("VR_CAR_HEAD_DROP", t.head_drop);
		read("VR_CAR_HEAD_CONE", t.head_cone);
		read("VR_CAR_HEAD_REACH", t.head_reach);
		read("VR_CAR_HEAD_STRENGTH", t.head_strength);
		read("VR_CAR_TAIL_HEIGHT", t.tail_height);
		read("VR_CAR_TAIL_REACH", t.tail_reach);
		read("VR_CAR_TAIL_STRENGTH", t.tail_strength);
		if (const char *v = getenv("VR_CAR_LIGHTS")) t.on = atoi(v) != 0;
		return t;
	}();
	return tune;
}
// An open car (the arcade F-1, the F-1 70'S, the F-160, the GO KART) has no headlight, as a real one has none.
bool open_car(model1 &machine, uint32_t entry)
{
	if (!entry) return true;
	char name[17]{};
	for (uint32_t i = 0; i < 16; i++) name[i] = char(machine.read8(entry + i));
	return !std::strncmp(name, "F-", 2) || !std::strncmp(name, "GO KART", 7);
}

// The directory entry of the car in record `owner`, or 0 for the arcade F-1 (as the drawing below takes its models).
uint32_t car_entry_of(model1 &machine, const gameplay_state &state, uint32_t owner)
{
	if (!state.cars || machine.read8(0x40dc8c)) return 0;
	const int k = car_record_index(owner);
	if (k < 0) return 0;
	if (owner == machine.read32(0x501320) || (state.time_trial_race && owner == car_record(1)))
		return state.car > 0 && state.car <= state.cars ? CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * uint32_t(state.car - 1) : 0;
	if (!state.rival_cars && !state.time_trial_race) return 0;
	const uint32_t rival = rival_table(machine, state, uint32_t(k));
	return rival ? rival - CAR_RIVAL_POINTERS : 0;
}
// The lights of the car in record `owner` on its shadow object, at night with the ray tracer on.
void add_car_lights(model1 &machine, const gameplay_state &state, uint32_t owner, object_effects &effect)
{
	const car_light_tuning &tune = car_lights_tuning();
	if (!tune.on || !machine.night_sky() || !machine.rt_shadows_enabled() || !machine.rt_reflections_enabled()) return;
	if (car_record_index(owner) < 0) return;
	const uint32_t entry = car_entry_of(machine, state, owner);
	float back = ARCADE_SHADOW_BACK, front = ARCADE_SHADOW_FRONT;
	if (entry) {
		const uint32_t table = machine.read32(entry + 40);
		if (table && machine.read32(table + CAR_SHADOW) == CAR_SHADOW_MAGIC) {
			back = std::bit_cast<float>(machine.read32(table + CAR_SHADOW + 4));
			front = std::bit_cast<float>(machine.read32(table + CAR_SHADOW + 8));
		}
	}
	game::world_light tail{{0, tune.tail_height, back - 0.15f}, tune.tail_strength, tune.tail_colour, {0, -0.3f, -1}, 0,
		tune.tail_reach};
	effect.lights.push_back(tail);
	if (open_car(machine, entry)) return;
	game::world_light head{{0, tune.head_height, front + 0.15f}, tune.head_strength, tune.head_colour,
		{0, -tune.head_drop, 1}, tune.head_cone, tune.head_reach};
	effect.lights.push_back(head);
}

// Issue 4, item 1: for the directory car of `entry`, the shadow object takes the car's outline (see CAR_SHADOW). False when
// the car has no outline (no wheel table, or a pack from before the outline): then the caller keeps its old rule.
bool car_shadow(model1 &machine, uint32_t entry, object_effects &effect)
{
	const uint32_t table = machine.read32(entry + 40);
	if (!table || machine.read32(table + CAR_SHADOW) != CAR_SHADOW_MAGIC) return false;
	std::array<float, 2 + SHADOW_WIDTHS> outline;
	for (size_t i = 0; i < outline.size(); i++) outline[i] = std::bit_cast<float>(machine.read32(table + CAR_SHADOW + 4 + 4 * uint32_t(i)));
	effect.point = [outline](float &x, float &, float &z) {
		// The place along the F-1's shadow (0 at its back, 1 at its front) is the same place along the car.
		const float t = std::clamp((z - ARCADE_SHADOW_BACK) / (ARCADE_SHADOW_FRONT - ARCADE_SHADOW_BACK), 0.0f, 1.0f);
		z = outline[0] + t * (outline[1] - outline[0]) - SHADOW_BEHIND;
		// Each half width is the middle of one eighth of the car's length.
		const float s = std::clamp(t * SHADOW_WIDTHS - 0.5f, 0.0f, float(SHADOW_WIDTHS - 1));
		const int i = std::min(int(s), SHADOW_WIDTHS - 2);
		const float half = outline[2 + i] + (s - float(i)) * (outline[3 + i] - outline[2 + i]);
		// Each band of the F-1's shadow from back to front goes from its left side to its right side: each corner goes to
		// the outline at its own side. (A face with all corners on one side becomes a line, and the game draws no area.)
		if (x != 0.0f) x = std::copysign(half, x);
	};
	return true;
}
constexpr uint32_t SCENERY_READY_PC = 0xff7dc5;
constexpr uint32_t TYRE_WEAR_PRODUCT = 0xfe907c;   // FE901E's `in.w [R23], R0`: the wear count times its rate, a float
constexpr uint32_t PLAYER_RIVAL_PROXIMITY_RESULT = 0xfeb5db;
constexpr uint32_t RACE_TIME = 0x50116c;
constexpr uint32_t TIME_BONUS = 30 * 32;
constexpr uint32_t MAX_RACE_TIME = 1000 * 32 - 1;
// Car 0's rank index (record 0x400d00 + 0x123). The boot code clears battery RAM and the first
// attract race (the medium course) leaves it alone; the next attract race sets it to 15 and every
// later medium-course race starts from that. SEGA AGES Virtua Racing shows that race from the start.
constexpr uint32_t CAR0_RANK = 0xe23;
constexpr uint8_t CAR0_ATTRACT_RANK = 15;

struct livery_face {
	std::array<glm::vec3, 4> vertices;
	glm::vec3 normal;
	uint32_t texture;
	bool painted;
};

std::vector<livery_face> livery_faces(model1 &machine, uint32_t descriptor)
{
	const auto &rom = machine.polygon_rom();
	const size_t words = rom.size() / 4;
	size_t at = machine.read32(descriptor);
	uint32_t texture = machine.read32(descriptor + 4);
	const auto invalid = [] {
		fprintf(stderr, "VR rival paint: invalid or unterminated body geometry\n");
		std::abort();
	};
	if (at > words || words - at < 6) invalid();
	const auto point = [&](size_t offset) {
		std::array<float, 3> value;
		std::memcpy(value.data(), rom.data() + offset * 4, sizeof value);
		if (!std::all_of(value.begin(), value.end(), [](float v) { return std::isfinite(v); })) invalid();
		return glm::vec3(value[0], value[1], value[2]);
	};
	glm::vec3 old0 = point(at), old1 = point(at + 3);
	std::vector<livery_face> faces;
	for (at += 6; ; at += 10) {
		if (at >= words) invalid();
		uint32_t flags;
		std::memcpy(&flags, rom.data() + at * 4, sizeof flags);
		if (!(flags & 3)) break;
		if (words - at < 10) invalid();
		if (flags & 0x1000) texture++;
		if (texture < 0x40000 || texture >= 0x100000) invalid();
		const glm::vec3 p0 = point(at + 4), p1 = (flags & 3) == 2 ? p0 : point(at + 7);
		const int link = (flags >> 8) & 3;
		const uint16_t pen = machine.texture_word(texture - 0x40000) & 0x3ff;
		glm::vec3 normal = point(at + 1);
		const float length = glm::length(normal);
		if (length > 0) normal /= length;
		faces.push_back({{old1, old0, p0, p1}, normal, texture - 0x40000,
			link != 0 && !(flags & 0x2000) && (car_paint(pen, 0xffff, true) || pen == 0x1e6)});
		if (link == 0 || link == 2) old0 = p0, old1 = p1;
		else if (link == 1) old1 = p0;
		else old0 = p1;
	}
	return faces;
}

float surface_distance_squared(glm::vec3 point, glm::vec3 a, glm::vec3 b, glm::vec3 c)
{
	const glm::vec3 normal = glm::cross(b - a, c - a);
	const float area = glm::dot(normal, normal);
	const glm::vec3 projected = area > 0 ? point - normal * (glm::dot(point - a, normal) / area) : point;
	if (area > 0 && glm::dot(glm::cross(b - a, projected - a), normal) >= 0 &&
		glm::dot(glm::cross(c - b, projected - b), normal) >= 0 &&
		glm::dot(glm::cross(a - c, projected - c), normal) >= 0) {
		const glm::vec3 delta = point - projected;
		return glm::dot(delta, delta);
	}
	float nearest = std::numeric_limits<float>::max();
	for (const auto &[start, end] : std::array<std::pair<glm::vec3, glm::vec3>, 3>{{{a, b}, {b, c}, {c, a}}}) {
		const glm::vec3 edge = end - start;
		const float length = glm::dot(edge, edge);
		const float t = length > 0 ? std::clamp(glm::dot(point - start, edge) / length, 0.0f, 1.0f) : 0;
		const glm::vec3 delta = point - (start + t * edge);
		nearest = std::min(nearest, glm::dot(delta, delta));
	}
	return nearest;
}

std::vector<uint32_t> map_rival_paint(model1 &machine, uint32_t source, uint32_t target)
{
	const auto original = livery_faces(machine, source), detailed = livery_faces(machine, target);
	std::vector<uint32_t> mapping(detailed.size(), UINT32_MAX);
	for (size_t i = 0; i < detailed.size(); i++) {
		const auto &face = detailed[i];
		const uint16_t pen = machine.texture_word(face.texture) & 0x3ff;
		if (!face.painted || (pen != 0x1e6 && pen != 0x13 && pen != 0x1f)) continue;
		const auto &vertices = face.vertices;
		const glm::vec3 center = vertices[2] == vertices[3]
			? (vertices[0] + vertices[1] + vertices[2]) / 3.0f
			: (vertices[0] + vertices[1] + vertices[2] + vertices[3]) * 0.25f;
		// Prefer a matching side of the body; fall back only when that orientation is absent.
		for (bool oriented : {true, false}) {
			float nearest = std::numeric_limits<float>::max();
			for (const auto &candidate : original) {
				if (!candidate.painted || (oriented && glm::dot(face.normal, candidate.normal) < 0.25f)) continue;
				const auto &v = candidate.vertices;
				const float distance = std::min(surface_distance_squared(center, v[0], v[1], v[2]),
					surface_distance_squared(center, v[0], v[2], v[3]));
				if (distance < nearest) {
					nearest = distance;
					mapping[i] = candidate.texture;
				}
			}
			if (mapping[i] != UINT32_MAX) break;
		}
		if (mapping[i] == UINT32_MAX) {
			fprintf(stderr, "VR rival paint: no painted surface for player face %zu\n", i);
			std::abort();
		}
	}
	return mapping;
}

struct rival_paint_mapping {
	uint32_t owner = 0, polygon = 0;
	std::shared_ptr<const std::vector<uint32_t>> faces;
	std::map<std::pair<uint32_t, uint32_t>, std::shared_ptr<const std::vector<uint32_t>>> cache;
};

std::array<float, 12> record_pose(model1 &machine, uint32_t record, const std::array<int, 3> &angles,
	float height, float local_height)
{
	glm::mat3 rotation(1);
	for (int axis = 0; axis < 3; axis++) {
		const int first = 2 - axis, second = (first + 1) % 3;
		const float angle = angles[axis] * (2.0f * 3.14159265358979323846f / 65536.0f);
		const float s = std::sin(angle), c = std::cos(angle);
		const glm::vec3 a = rotation[first], b = rotation[second];
		rotation[first] = c * a - s * b;
		rotation[second] = s * a + c * b;
	}
	auto number = [&](uint32_t offset) { return std::bit_cast<float>(machine.read32(record + offset)); };
	const glm::vec3 position = glm::vec3(number(0x1e), number(0x22) + height, number(0x26)) +
		rotation * glm::vec3(0, local_height, 0);
	std::array<float, 12> transform;
	for (int c = 0; c < 3; c++)
		for (int r = 0; r < 3; r++) transform[c * 3 + r] = rotation[c][r];
	for (int r = 0; r < 3; r++) transform[9 + r] = position[r];
	if (!std::all_of(transform.begin(), transform.end(), [](float v) { return std::isfinite(v); })) {
		fprintf(stderr, "VR draw distance: non-finite pose for record %06x\n", record);
		std::abort();
	}
	return transform;
}

// A TGP matrix in the scenery matrix's space: the commands at 0x12 (translate), 0x13 (scale)
// and 0x14..0x16 (rotate about X, Y and Z), as the TGP program applies them.
struct tgp_matrix
{
	glm::mat3 rotation{1};
	glm::vec3 position{0};

	void translate(float x, float y, float z) { position += rotation * glm::vec3(x, y, z); }
	void scale(float s) { rotation *= s; }
	void rotate(int first, int16_t angle)
	{
		const int second = (first + 1) % 3;
		const float a = angle * (2.0f * 3.14159265358979323846f / 65536.0f);
		const float s = std::sin(a), c = std::cos(a);
		const glm::vec3 u = rotation[first], v = rotation[second];
		rotation[first] = c * u - s * v;
		rotation[second] = s * u + c * v;
	}
	void rotate_x(int16_t angle) { rotate(1, angle); }
	void rotate_y(int16_t angle) { rotate(2, angle); }
	void rotate_z(int16_t angle) { rotate(0, angle); }
	std::array<float, 12> transform() const
	{
		std::array<float, 12> t;
		for (int c = 0; c < 3; c++)
			for (int r = 0; r < 3; r++) t[c * 3 + r] = rotation[c][r];
		for (int r = 0; r < 3; r++) t[9 + r] = position[r];
		return t;
	}
};

constexpr std::array<uint32_t, 4> ROAD_WHEELS{0x2e05d0, 0x2e05f0, 0x2e05c0, 0x2e05e0};

uint32_t rom_word(model1 &machine, uint32_t address, uint32_t bytes)
{
	if (address > 0x1000000 - bytes ||
		!((address < 0x400000 && address + bytes <= 0x400000) || address >= 0xf80000)) {   // (a course pack's program ROM ends at 0x400000)
		fprintf(stderr, "VR draw distance: invalid scenery ROM address %08x\n", address);
		std::abort();
	}
	v60_bus &bus = machine;
	return bus.read32(address);
}

float rom_float(model1 &machine, uint32_t address) { return std::bit_cast<float>(rom_word(machine, address, 4)); }

bool rival_wheel_group(model1 &machine, uint32_t polygon)
{
	for (uint32_t i = 0; i < 8; ++i) {
		const uint32_t descriptor = rom_word(machine, 0xff13b9 + i * 4, 4);
		if (polygon == rom_word(machine, descriptor, 8)) return true;
	}
	return false;
}

std::vector<render_object> rival_road_wheels(model1 &machine, uint32_t owner)
{
	std::vector<render_object> parts;
	const int16_t steer = int16_t(-int32_t(int16_t(machine.read16(owner + 0x162))) * 2);
	const int16_t spin = int16_t(machine.read16(owner + 0xb4));
	const bool damaged = machine.read16(owner + 0x191) != 0;
	tgp_matrix base;
	base.rotate_x(int16_t(-int32_t(int16_t(machine.read16(owner + 0xe5)))));
	base.rotate_z(int16_t(-int32_t(int16_t(machine.read16(owner + 0xe9)))));
	for (int wheel = 0; wheel < 4; ++wheel) {
		if (damaged && (machine.read32(owner) & (1u << (20 - wheel)))) continue;
		auto pose = base;
		const uint32_t offset = 0xfd3856 + wheel * 12;
		pose.translate(rom_float(machine, offset), rom_float(machine, offset + 4), rom_float(machine, offset + 8));
		if (wheel < 2) pose.rotate_y(steer);
		pose.rotate_x(spin);
		if (wheel >= 2 && !damaged) pose.rotation[0] *= 1.2f;
		const uint32_t descriptor = ROAD_WHEELS[wheel];
		parts.push_back({rom_word(machine, descriptor + 4, 4), rom_word(machine, descriptor, 8),
			0, owner, pose.transform()});
	}
	return parts;
}

bool replay_human_driver(model1 &machine, uint32_t owner)
{
	const unsigned driver = machine.read8(owner + 4);
	return owner == machine.read32(0x501320) ||
		(driver < 8 && (machine.read8(0x40d833) & (1u << driver)));
}

float replay_car_distance(model1 &machine, uint32_t owner)
{
	const float distance = std::bit_cast<float>(machine.read32(owner + 0x44));
	if (!std::isfinite(distance)) {
		fprintf(stderr, "VR replay cockpit: non-finite AI speed for car %06x\n", owner);
		std::abort();
	}
	return distance;
}

int16_t replay_cockpit_turn(model1 &machine, uint32_t owner)
{
	if (owner == machine.read32(0x501320))
		return int16_t(machine.read32(0x501060) << 7);
	if (replay_human_driver(machine, owner)) {
		const int32_t input = int16_t(machine.read16(owner + 0x10d)) >> 8;
		return int16_t(uint32_t(input) << 7);
	}

	// FEAA03 retains the previous AI heading in 4E (with E7's body offset).
	const float distance = replay_car_distance(machine, owner);
	if (distance == 0) return 0;
	constexpr float radians = 2.0f * 3.14159265358979323846f / 65536.0f;
	const float yaw = int16_t(machine.read16(owner + 0x2c) - machine.read16(owner + 0x4e) +
		machine.read16(owner + 0xe7)) * radians;
	const float wheelbase = rom_float(machine, 0xfd385e) - rom_float(machine, 0xfd3876);
	// AI has no wheel input: estimate curvature, using the native nominal 4:1 wheel ratio.
	const float turn = -4 * std::atan(wheelbase * yaw / distance) / radians;
	return int16_t(std::lround(std::clamp(turn, -16384.0f, 16256.0f)));
}

int32_t replay_cockpit_rpm(model1 &machine, uint32_t owner)
{
	if (replay_human_driver(machine, owner)) return int32_t(machine.read32(owner + 0x15e));
	// AI has no engine simulation. Estimate RPM via FED240's speed conversion and
	// FEDACA's automatic upshift thresholds, independently for each recorded scene.
	const float distance = std::fabs(replay_car_distance(machine, owner));
	float rpm = 0;
	for (uint32_t gear = 0; gear < 7; ++gear) {
		rpm = distance * rom_float(machine, 0xfd37ba + gear * 4) * 954.93f;
		if (rpm <= int32_t(rom_word(machine, 0xfd37f2 + gear * 4, 4))) break;
	}
	return int32_t(std::clamp(rpm, 0.0f, 18000.0f));
}

std::vector<game::replay_camera_rig> replay_camera_rigs(model1 &machine)
{
	auto turn_values = [](const glm::mat3 &m) {
		std::array<float, 9> t;
		for (int c = 0; c < 3; c++)
			for (int r = 0; r < 3; r++) t[c * 3 + r] = m[c][r];
		return t;
	};
	std::vector<game::replay_camera_rig> rigs;
	for (uint32_t car = CAR_RECORDS; car < car_record(race_car_count(machine)); car += CAR_RECORD_BYTES) {   // (16 to 40 cars, cars.h)
		if (!(machine.read32(car) & 0x80000000)) continue;
		auto angle = [&](uint32_t at) { return int16_t(machine.read16(car + at)); };
		auto number = [&](uint32_t at) { return std::bit_cast<float>(machine.read32(car + at)); };
		const bool player = car == machine.read32(0x501320);
		const float height = number(0x52);
		tgp_matrix body;
		body.rotate_y(int16_t(angle(0x4e) + (player ? 0 : angle(0x6e))));
		if (player && machine.read8(car + 0x6c)) {
			body.translate(0, 0, 0.7f);
			body.rotate_y(angle(0x6e));
			body.translate(0, 0, -0.7f);
		}
		body.translate(0, height, 0);
		body.rotate_x(angle(0x4c));
		body.rotate_z(angle(0x50));
		const int drift_pitch = machine.read32(0x501120) & 0x40000a8 ? 0 : int(16384 * number(0x40));
		const int16_t pitch = int16_t(0x800 - angle(0x2a) - drift_pitch);
		const int16_t sky_pitch = angle(machine.read8(car + 0x56) ? 0x2a : 0x4c);
		const int sky_height = machine.read16(0x50140a) & 0x3ff;
		// Native views share a sky pitch; retain the player's already-written, pipelined height.
		const float sky_y = player ? float(sky_height >= 512 ? sky_height - 1024 : sky_height) :
			-384 * std::sin(sky_pitch * (2.0f * 3.14159265358979323846f / 65536.0f));
		game::replay_camera_rig rig{car, {}};
		rig.eye_turns.emplace();
		if (!player) {
			const auto world = record_pose(machine, car, {
				int16_t(angle(0x4e) + angle(0x6e)), angle(0x4c), angle(0x50)
			}, height, 0);
			std::array<float, 12> camera;
			for (int i = 0; i < 12; ++i) camera[i] = std::bit_cast<float>(machine.read32(0x501b00 + i * 4));
			auto &anchor = rig.anchor.emplace();
			for (int c = 0; c < 3; ++c)
				for (int r = 0; r < 3; ++r)
					anchor[c * 3 + r] = camera[r] * world[c * 3] +
						camera[3 + r] * world[c * 3 + 1] + camera[6 + r] * world[c * 3 + 2];
			for (int r = 0; r < 3; ++r)
				anchor[9 + r] = camera[9 + r] + camera[r] * world[9] +
					camera[3 + r] * world[10] + camera[6 + r] * world[11];
			const uint32_t descriptor = machine.read32(car + 0xa8);
			rig.polygon = rom_word(machine, descriptor, 8);
			rig.texture = rom_word(machine, descriptor + 4, 4);
		}
		for (int view = 0; view < 4; ++view) {
			const float y = rom_float(machine, 0xff15c6 + view * 12) - 0.6f - height;
			const float z = rom_float(machine, 0xff15ca + view * 12) + 4.4f;
			const int16_t yaw = int16_t(view == 1 ? angle(0x4e) + angle(0x6e) :
				angle(0x2c) + angle(0x1b8));
			tgp_matrix forward;
			forward.rotate_x(pitch);
			forward.rotate_z(int16_t(-int(angle(0x2e))));
			forward.rotate_y(int16_t(-int(yaw)));
			for (int rear = 0; rear < 2; ++rear) {
				auto camera = forward;
				if (rear) camera.rotate_y(int16_t(0x8000));
				// FEF755 applies the camera offset in view space, before the world transform.
				const glm::vec3 offset = rear && view == 1 ?
					camera.rotation * glm::inverse(forward.rotation) * glm::vec3(0, y, z) : glm::vec3(0, y, z);
				camera.position = offset + camera.rotation * body.position;
				const int index = view + rear * game::replay_camera_rig::VIEW_COUNT;
				(*rig.eye_turns)[index] = turn_values(camera.rotation);
				camera.rotation *= body.rotation;
				rig.views[index] = camera.transform();
				rig.sky_scroll[index] = {uint16_t(yaw + rear * 0x8000) / 32.0f, sky_y};
			}
		}
		const glm::vec3 origin(number(0x1e), number(0x22), number(0x26));
		// FF0605 selects fixed cameras by course and the followed car's road section.
		const uint32_t table = rom_word(machine, 0xfd59ad + machine.read8(0x501934) * 4, 4);
		uint32_t trackside = 0;
		const int section = angle(0xa6);
		for (int i = 0; i < machine.read8(table); ++i) {
			const uint32_t entry = table + 1 + i * 16;
			if (section >= int16_t(machine.read16(entry + 12)) &&
				section <= int16_t(machine.read16(entry + 14))) {
				trackside = entry;
				break;
			}
		}
		for (int view = 4; view < game::replay_camera_rig::VIEW_COUNT; ++view) {
			const uint32_t entry = view == 5 ? trackside : 0;
			glm::vec3 eye = origin + glm::vec3(0, 32, 0);
			const glm::vec3 target = origin;
			float magnification = 1;
			if (entry) {
				eye = {rom_float(machine, entry), rom_float(machine, entry + 4), rom_float(machine, entry + 8)};
				const float distance = glm::length(target - eye);
				// FEE6DE raises the eye with distance and adjusts the native 70-unit projection.
				magnification = std::clamp(distance * 0.09f, 0.1f, 20.0f);
				eye.y += std::clamp(distance / 30.0f, 0.0f, 5.0f);
			}
			for (int rear = 0; rear < 2; ++rear) {
				auto position = eye;
				if (rear) {
					position.x = 2 * origin.x - position.x;
					position.z = 2 * origin.z - position.z;
				}
				const glm::vec3 direction = target - position;
				const float horizontal = std::hypot(direction.x, direction.z);
				constexpr float radians_to_native = 65536.0f / (2.0f * 3.14159265358979323846f);
				const int16_t yaw = entry ? int16_t(std::atan2(direction.x, direction.z) * radians_to_native) :
					int16_t(rear ? 0x8000 : 0);
				const int16_t pitch = int16_t(std::atan2(-direction.y, horizontal) * radians_to_native);
				tgp_matrix camera;
				camera.rotate_x(pitch);
				camera.rotate_y(yaw);
				if (entry) camera.position = camera.rotation * (origin + body.position - position);
				else {
					// Mode 1 applies the helicopter offset before the followed car's track frame.
					camera.position = camera.rotation * glm::vec3(0, -32, 0);
					camera.rotate_x(int16_t(-int(angle(0x2a))));
					camera.rotate_z(int16_t(-int(angle(0x2e))));
					camera.rotate_y(int16_t(-int(angle(0x2c))));
					camera.position += camera.rotation * body.position;
				}
				const int index = view + rear * game::replay_camera_rig::VIEW_COUNT;
				(*rig.eye_turns)[index] = turn_values(camera.rotation);
				camera.rotation *= body.rotation;
				rig.views[index] = camera.transform();
				const uint16_t sky_yaw = entry ? uint16_t(-int(yaw)) : uint16_t(angle(0x2c) + rear * 0x8000);
				rig.sky_scroll[index] = {sky_yaw / 32.0f,
					-256 * std::sin((0x800 - pitch) / radians_to_native)};
				const float zoom = rom_float(machine, 0xff9e26) * magnification;
				rig.zoom[index] = {zoom * (machine.read8(0x40dc8b) == 1 ? 0.75f : 1.0f), zoom};
				rig.cut[index] = entry;
			}
		}
		rigs.push_back(rig);
	}
	return rigs;
}

// The animated props whose handlers test a visibility mask first, at handler + 0F.
struct animated_prop { uint32_t handler, mask; };
constexpr std::array<animated_prop, 14> ANIMATED_PROPS{ {
	{ 0xffaab5, 0x501ac0 },   // light pole
	{ 0xffabd1, 0x501aa0 },   // prop with a pass-by sound
	{ 0xffb0dc, 0x501ac0 },   // start/goal banner
	{ 0xffb56f, 0x501aa0 },   // Expert roadside advertisement
	{ 0xffb66a, 0x501ac0 },   // building beside the windmill
	{ 0xffb75a, 0x501ac0 },   // windmill
	{ 0xffbf6c, 0x501aa0 },   // Acropolis sailboats
	{ 0xffc1a3, 0x501aa0 },   // flag
	{ 0xffd0d3, 0x501ac0 },   // Big Forest arrow board
	{ 0xffd635, 0x501aa0 },   // roller coaster
	{ 0xffd76b, 0x501aa0 },   // Bay Bridge rides
	{ 0xffd919, 0x501aa0 },
	{ 0xffdaab, 0x501aa0 },
	{ 0xffdc3e, 0x501ac0 },   // tall palm
} };
constexpr uint32_t RIDES_ENABLED = 0x501a35;

const animated_prop *find_animated_prop(uint32_t handler)
{
	for (const auto &prop : ANIMATED_PROPS)
		if (prop.handler == handler) return &prop;
	return nullptr;
}

void prepare_scenery(model1 &machine, gameplay_state &state)
{
	const auto &ram = machine.work_ram();
	const int count = ram[SCENERY_COUNT];
	if (count > 25) {
		fprintf(stderr, "VR draw distance: invalid scenery count %d\n", count);
		std::abort();
	}
	state.scenery_selected.fill(false);
	for (int i = 0; i < count; i++) {
		const int cell = ram[SCENERY_COUNT + 1 + i];
		if (state.scenery_selected[cell]) {
			fprintf(stderr, "VR draw distance: duplicate scenery cell %d\n", cell);
			std::abort();
		}
		state.scenery_selected[cell] = true;
	}
	const uint32_t center = machine.cpu().reg(21);
	if (center >= 256) {
		fprintf(stderr, "VR draw distance: invalid camera cell %u\n", center);
		std::abort();
	}
	state.nearby_scenery.fill(0);
	for (int dy = -2; dy <= 2; dy++)
		for (int dx = -2; dx <= 2; dx++) {
			const int x = int(center & 15) + dx, y = int(center >> 4) + dy;
			if (x < 0 || x >= 16 || y < 0 || y >= 16) continue;
			const int cell = y * 16 + x;
			state.nearby_scenery[cell / 32] |= 1u << (cell % 32);
		}
	state.scenery_pending = true;
	state.gated_props.swap(state.prop_gates);
	state.prop_gates.clear();
}

bool supplement_cell(const gameplay_state &state, int cell)
{
	return state.extended_draw_distance || (state.nearby_scenery[cell / 32] & (1u << (cell % 32)));
}

// FEFB8F's parts reach FF8500 through FF84A2 with the car in R19: the one-piece model (FEFC36)
// or the shadow, body and wheels (FEFC9E, FEFCE0, FEFD12). The cars' loops test the mask first.
void note_listed_car(model1 &machine, gameplay_state &state)
{
	if (machine.cpu().pc() != 0xff8500) return;
	const uint32_t caller = machine.read32(machine.cpu().reg(31));
	if (caller != 0xfefc3c && caller != 0xfefca4 && caller != 0xfefce6 && caller != 0xfefd18) return;
	const uint32_t car = machine.cpu().reg(19);
	const int index = car_record_index(car);   // (0 to 39: a race can have 40 cars, cars.h)
	if (index < 0) {
		fprintf(stderr, "VR draw distance: invalid drawn car record %06x\n", car);
		std::abort();
	}
	state.listed_cars[size_t(index)] = true;
	state.car_pass_seen = true;
}

}   // namespace (left for the table's type: gameplay.h names it)

// The Saturn props that move by a change of mesh (docs/STUDY-PROPS.md, section 8; extended/vrtools/arcade/propframes.py): the
// table a pack keeps at PROP_FRAMES. For each course (by its tile table, the address the game keeps at 0x501948): the props, each
// in a tile cell, with the polygon and colour addresses of its frames. The game code does not read it: the program adds the
// current frame of each prop in a drawn cell (scenery_objects), so the race and the polygon budget stay the same.
struct prop_frame_table
{
	struct prop { uint8_t cell, start, ticks; std::vector<std::pair<uint32_t, uint32_t>> frames; };
	const uint8_t *polygons = nullptr;   // the ROM set it was read from
	size_t polygon_words = 0;
	std::vector<std::pair<uint32_t, std::vector<prop>>> courses;
};

namespace {

constexpr uint32_t PROP_FRAMES = 0x32b000, PROP_FRAMES_BYTES = 0x4800;

// The table of this ROM set (an empty one when the pack has none or it does not read right: the props stay as the pack draws
// them). It is read again when the ROM set changes.
const prop_frame_table &prop_frames(model1 &machine, gameplay_state &state)
{
	const auto &rom = machine.polygon_rom();
	if (state.prop_frames && state.prop_frames->polygons == rom.data() && state.prop_frames->polygon_words == rom.size() / 4)
		return *state.prop_frames;
	auto table = std::make_shared<prop_frame_table>();
	table->polygons = rom.data();
	table->polygon_words = rom.size() / 4;
	state.prop_frames = table;
	v60_bus &bus = machine;
	uint32_t at = PROP_FRAMES;
	const uint32_t end = PROP_FRAMES + PROP_FRAMES_BYTES;
	auto word = [&]() { const uint32_t w = bus.read32(at); at += 4; return w; };
	if (word() != 0x46505256) return *table;   // "VRPF" (a pack with no program room reads 0xffffffff there)
	std::vector<std::pair<uint32_t, std::vector<prop_frame_table::prop>>> courses;
	for (uint32_t c = 0, count = word(); c < count; c++) {
		if (count > 64 || at + 8 > end) return *table;
		const uint32_t tile_table = word(), props = word();
		std::vector<prop_frame_table::prop> list;
		for (uint32_t k = 0; k < props; k++) {
			if (at + 4 > end) return *table;
			const uint32_t head = word();
			prop_frame_table::prop prop{ uint8_t(head), uint8_t(head >> 8), uint8_t(head >> 16), {} };
			const uint32_t frames = head >> 24;
			if (!frames || prop.start >= frames || !prop.ticks || at + 8 * frames > end) return *table;
			for (uint32_t f = 0; f < frames; f++) {
				const uint32_t polygon = word(), texture = word();
				if (!polygon || polygon >= table->polygon_words || texture < 0x40000 || texture >= 0x100000) return *table;
				prop.frames.emplace_back(polygon, texture);
			}
			list.push_back(std::move(prop));
		}
		courses.emplace_back(tile_table, std::move(list));
	}
	table->courses = std::move(courses);
	return *table;
}

std::vector<render_object> scenery_objects(model1 &machine, gameplay_state &state)
{
	if (!state.scenery_pending || machine.cpu().pc() != 0xff8500) return {};
	v60_bus &bus = machine;
	if (bus.read32(machine.cpu().reg(31)) != 0xff846f) return {};
	// The arcade's range draws only the cells in front of the race camera, for a 4:3 picture. The wide picture and the
	// replay's cameras also see the cells beside it (GitHub issue 11), so the nearby ones are added for them (wide_only). A
	// replay shows the scenes that the race recorded, so the race adds them for each picture shape, and its 4:3 picture
	// stays the arcade's. What the arcade selected and left out for its polygon budget stays out, except with the full
	// distance or when the player looks back.
	const bool whole = state.extended_draw_distance || machine.rear_view();
	auto left_out = [&](int cell) { return !whole && state.scenery_selected[cell]; };
	const uint32_t course_table = bus.read32(0x501948);
	const std::vector<prop_frame_table::prop> *moving = nullptr;
	for (const auto &[tile_table, props] : prop_frames(machine, state).courses)
		if (tile_table == course_table) moving = &props;
	state.scenery_pending = false;
	std::vector<render_object> objects;
	const uint32_t table = bus.read32(0x501948);
	auto read_rom = [&](uint32_t address, uint32_t bytes) { return rom_word(machine, address, bytes); };
	read_rom(table, 256 * 4);
	auto visit_cell = [&](int cell, auto visit) {
		uint32_t record = read_rom(table + uint32_t(cell) * 4, 4);
		if (!record || record == 0xffffffff) return;
		for (int guard = 0; ; guard++, record += 12) {
			if (guard == 4096) {
				fprintf(stderr, "VR draw distance: unterminated scenery cell %d\n", cell);
				std::abort();
			}
			const uint32_t polygon = read_rom(record, 4);
			if (!polygon) break;
			read_rom(record, 12);
			if (polygon >= machine.polygon_rom().size() / 4) {
				fprintf(stderr, "VR draw distance: invalid scenery polygon %08x in cell %d\n", polygon, cell);
				std::abort();
			}
			visit(record, polygon);
		}
	};
	// FF84A2 tests the cumulative budget before each cell, not each object. Full distance
	// always admits the first cell to supply this matrix, even if cars exhausted the budget.
	std::array<bool, 256> submitted{};
	uint32_t consumed = bus.read32(0x5011a0);
	const uint32_t budget = bus.read32(0x5011b0);
	const bool unlimited = !state.lod;
	const auto &ram = machine.work_ram();
	for (int i = 0; i < ram[SCENERY_COUNT]; i++) {
		const int cell = ram[SCENERY_COUNT + 1 + i];
		if (i && !unlimited && int32_t(consumed) > int32_t(budget)) continue;
		submitted[cell] = true;
		visit_cell(cell, [&](uint32_t record, uint32_t) { consumed += bus.read32(record + 8); });
	}
	// The moving props: the current frame of each one in a cell the game draws (or the longer draw distance adds). The clock is
	// the frame count of the machine that draws (the picture only).
	if (moving) {
		const uint64_t now = machine.frame_number();
		for (const auto &prop : *moving) {
			if (!submitted[prop.cell] && (left_out(prop.cell) || !supplement_cell(state, prop.cell))) continue;
			const auto &[polygon, texture] = prop.frames[(prop.start + now / prop.ticks) % prop.frames.size()];
			objects.push_back({ texture, polygon, 0 });
			objects.back().wide_only = !whole && !submitted[prop.cell];
		}
	}
	const size_t added = objects.size();
	std::array<std::pair<int, uint8_t>, 256> cells;
	const int center = int(machine.cpu().reg(22));
	if (center < 0 || center > 255) {
		fprintf(stderr, "VR draw distance: invalid anchor cell %d\n", center);
		std::abort();
	}
	for (int cell = 0; cell < 256; cell++) {
		const int dx = (cell & 15) - (center & 15), dy = (cell >> 4) - (center >> 4);
		cells[cell] = { dx * dx + dy * dy, uint8_t(cell) };
	}
	std::sort(cells.begin(), cells.end());
	for (const auto &[distance, cell] : cells) {
		if (submitted[cell] || left_out(cell) || !supplement_cell(state, cell)) continue;
		visit_cell(cell, [&](uint32_t record, uint32_t polygon) {
			objects.push_back({ bus.read32(record + 4), polygon, 0 });
		});
	}
	// FEFB8F's car outside the arcade's cell mask. Do not admit it through the CPU's drawing
	// loop: that changes the race's timing. With car LOD off, it is FEFC3F's full-detail car,
	// as the arcade draws every other car then (else a replay camera beside a car crossing the
	// live camera's mask saw it switch models); with LOD on, the distant one-piece model.
	if (ram[0x1138] == 0x03 || ram[0x1138] == 0x14) {
		for (uint32_t car = CAR_RECORDS; car < car_record(race_car_count(machine)); car += CAR_RECORD_BYTES) {
			if (!(machine.read32(car) & 0x80000000) || car == machine.read32(0x501320)) continue;
			const uint32_t cell = machine.read16(car + 0x34);
			if (cell >= 256) {
				fprintf(stderr, "VR draw distance: invalid car cell %u for record %06x\n", cell, car);
				std::abort();
			}
			if (!supplement_cell(state, cell)) continue;
			if (left_out(int(cell))) continue;
			// (the cars this list already has, not the mask: FF7C40 rebuilt it after the car pass,
			// and a car crossing a cell edge was drawn by both, or for a list by neither)
			if (state.listed_cars[size_t(car_record_index(car))]) continue;
			if (!state.car_pass_seen && (machine.read32(0x501ac0 + cell / 32 * 4) & (1u << (cell % 32)))) continue;
			auto number = [&](uint32_t offset) { return std::bit_cast<float>(machine.read32(car + offset)); };
			auto angle = [&](uint32_t offset) { return int16_t(machine.read16(car + offset)); };
			const int yaw = int16_t(machine.read16(car + 0x4e) + machine.read16(car + 0x6e));
			auto add = [&](uint32_t list, const std::array<float, 12> &transform, uint64_t part) {
				const uint32_t polygon = read_rom(list, 12);
				if (!polygon || polygon >= machine.polygon_rom().size() / 4) {
					fprintf(stderr, "VR draw distance: invalid car polygon %08x for record %06x\n", polygon, car);
					std::abort();
				}
				objects.push_back({ read_rom(list + 4, 4), polygon, 0, car, transform, 1, {}, (uint64_t(car) << 2) | part });
			};
			const auto body = record_pose(machine, car, { yaw, angle(0x4c), angle(0x50) }, number(0x52), 0);
			if (state.lod) {
				add(machine.read32(car + 0xa8), body, 0);
				continue;
			}
			// FEFC3F: the shadow in the track's plane, foreshortened by the car's own pitch and roll
			auto shadow = record_pose(machine, car, { yaw, angle(0x2a), angle(0x2e) }, 0, 0);
			const float turn = 2.0f * 3.14159265358979323846f / 65536.0f;
			for (int r = 0; r < 3; r++) {
				shadow[r] *= std::cos(angle(0x50) * turn);
				shadow[6 + r] *= std::cos(angle(0x4c) * turn);
			}
			add(0x2e06a0, shadow, 1);
			add(machine.read32(car + 0xac), body, 0);
			const uint32_t wheels = read_rom(0xff13b9 + ((machine.read16(car + 0xb4) >> 1) & 7) * 4, 4);
			add(wheels, record_pose(machine, car, { yaw, angle(0x4c), angle(0x50) }, number(0x52), -0.15f), 2);
		}
	}
	// These visibility gates also control collision handling. Full draws saved poses throughout
	// instead of switching drawing paths at the mask or running extra collision logic.
	const uint32_t end = machine.read32(0x501368);
	const uint32_t first = board_first(machine);
	if (end && (end < first || end > board_limit(machine) || (end - first) % 0x80)) {
		fprintf(stderr, "VR draw distance: invalid scenery records end %06x\n", end);
		std::abort();
	}
	for (uint32_t record = first; record < end; record += 0x80) {
		// FE1C09 skips inactive records, whose old course's handler and pose may remain.
		if (!(machine.read32(record) & 0x80000000)) continue;
		const uint32_t handler = machine.read32(record + 0xa);
		if (handler != 0xffcc7d && handler != 0xffd2d8 &&
			!(state.extended_draw_distance && (handler == 0xffc380 || handler == 0xffacf0))) continue;
		// vr-complete (docs/ROADMAP.md, D7 and report 19): only an active record (bit 31 of its first word, as the far
		// cars below). A course of a pack has the host course's records, not active: drawn from their saved poses, the
		// host's arrow boards floated in the air over Highland.
		if (!(machine.read32(record) & 0x80000000)) continue;
		const uint32_t cell = machine.read16(record + 0x34);
		if (cell >= 256) {
			fprintf(stderr, "VR draw distance: invalid trackside object cell %u\n", cell);
			std::abort();
		}
		if (!supplement_cell(state, cell)) continue;
		if (!state.extended_draw_distance &&
			(machine.read32(0x501ac0 + cell / 32 * 4) & (1u << (cell % 32)))) continue;
		auto number = [&](uint32_t offset) { return std::bit_cast<float>(machine.read32(record + offset)); };
		if (handler == 0xffacf0) {
			const uint32_t list = machine.read32(record + 0x18);
			const auto pose = record_pose(machine, record, {0, int16_t(machine.read16(record + 0x2e)), 0}, 0, 0);
			objects.push_back({read_rom(list + 4, 4), read_rom(list, 12), 0,
				record, pose, 1, {}, uint64_t(record) << 2});
			continue;
		}
		if (handler == 0xffc380) {
			const int count = machine.read8(record + 0x5a);
			if (count > 3) {
				fprintf(stderr, "VR draw distance: invalid cow count %d for record %06x\n", count, record);
				std::abort();
			}
			if (!count) continue;
			const int yaw = int16_t(machine.read16(record + 0x2c));
			const auto base = record_pose(machine, record, {
				int16_t(yaw + 0x8000), int16_t(machine.read16(record + 0x2a)), 0
			}, 0, 0);
			const uint32_t list = read_rom(0xfd9503 + (machine.read16(record + 0x4a) & 15) * 4, 4);
			const uint32_t polygon = read_rom(list, 12), texture = read_rom(list + 4, 4);
			// FFC744 scales the last cow in each group from its saved age.
			const float calf_scale = (uint8_t(machine.read8(record + 0x5b) - 1) + 76.5f) / 331.5f;
			for (int i = 0; i < count; i++) {
				auto pose = base;
				if (count > 1) {
					const int offset = std::array<int, 3>{0xd556, 0x2aaa, 0x8000}[i];
					const float angle = int16_t(-yaw - offset) * (2.0f * 3.14159265358979323846f / 65536.0f);
					pose[9] += 2 * std::sin(angle);
					pose[11] += 2 * std::cos(angle);
				}
				if (i == count - 1)
					for (int k = 0; k < 9; k++) pose[k] *= calf_scale;
				objects.push_back({ texture, polygon, 0, record, pose,
					1, {}, (uint64_t(record) << 2) | uint64_t(i) });
			}
			continue;
		}
		if (handler == 0xffd2d8) {
			const int yaw = int16_t(machine.read16(record + 0x2c));
			const int roll = int16_t(machine.read16(record + 0x2e));
			const auto base = record_pose(machine, record, { yaw, 0, 0 }, 0, 0);
			auto arm = record_pose(machine, record, { yaw, 0, roll }, 0, 0);
			for (int axis = 0; axis < 3; axis++)
				arm[9 + axis] += number(0x4c) * base[3 + axis] - 0.2f * base[6 + axis];
			const uint32_t base_list = machine.read32(record + 0x44);
			const uint32_t arm_list = machine.read32(record + 0x18);
			objects.push_back({ read_rom(base_list + 4, 4), read_rom(base_list, 12), 0,
				record, base, 1, {}, (uint64_t(record) << 2) | 1 });
			objects.push_back({ read_rom(arm_list + 4, 4), read_rom(arm_list, 12), 0,
				record, arm, 1, {}, (uint64_t(record) << 2) | 2 });
			continue;
		}
		const auto transform = record_pose(machine, record, {
			int16_t(machine.read16(record + 0x2c)), int16_t(machine.read16(record + 0x2a)),
			int16_t(machine.read16(record + 0x2e))
		}, number(0x5e), number(0x67));
		const uint32_t list = machine.read32(record + 0x4c);
		objects.push_back({ read_rom(list + 4, 4), read_rom(list, 12), 0, record, transform,
			1, {}, uint64_t(record) << 2 });
	}
	// Animated props that their gate culled in this update. The CPU does not run their drawing
	// code, so their animation stays where it stopped. Running that code would also advance it.
	for (const auto &[record, visible] : state.gated_props) {
		if (visible) continue;
		const animated_prop *prop = find_animated_prop(machine.read32(record + 0xa));
		if (!prop) continue;
		const uint32_t cell = machine.read16(record + 0x34);
		if (cell >= 256) {
			fprintf(stderr, "VR draw distance: invalid animated scenery cell %u\n", cell);
			std::abort();
		}
		if (!supplement_cell(state, int(cell))) continue;
		const bool ride = prop->handler == 0xffd635 || prop->handler == 0xffd76b ||
			prop->handler == 0xffd919 || prop->handler == 0xffdaab;
		if (ride && !machine.read8(RIDES_ENABLED)) continue;
		for (auto &object : animated_prop_objects(machine, record)) objects.push_back(std::move(object));
	}
	state.gated_props.clear();
	if (!whole)
		for (size_t n = added; n < objects.size(); n++) objects[n].wide_only = true;
	return objects;
}
}

// True when the camera is inside the box of the model `polygon` (with a margin of `margin` units), for the object that the
// renderer draws now: the camera stands at -Mt/s2 of the model, with M the object matrix (rotation and scale), t its
// translation and s2 the square of its scale. The box comes from the model's vertices (as bounds_for of the Star Wars game).
static bool camera_inside_model(model1 &machine, uint32_t polygon, const float *data, float margin)
{
	static std::map<uint32_t, std::array<float, 6>> boxes;   // (lo x, y, z, hi x, y, z for each model)
	auto it = boxes.find(polygon);
	if (it == boxes.end()) {
		const size_t words = polygon & 0x800000 ? 0x400000 : machine.polygon_rom().size() / sizeof(float);
		size_t at = polygon & 0x7fffff;
		std::array<float, 6> box{ INFINITY, INFINITY, INFINITY, -INFINITY, -INFINITY, -INFINITY };
		const auto reach = [&](size_t v) {
			for (int i = 0; i < 3; i++) box[size_t(i)] = std::min(box[size_t(i)], data[v + size_t(i)]), box[size_t(i) + 3] = std::max(box[size_t(i) + 3], data[v + size_t(i)]);
		};
		if (at + 6 <= words) {
			reach(at);
			reach(at + 3);
			for (at += 6; at + 10 <= words; at += 10) {
				uint32_t flags;
				std::memcpy(&flags, data + at, 4);
				if (!(flags & 3)) break;
				reach(at + 4);
				reach(at + 7);
			}
		}
		it = boxes.emplace(polygon, box).first;
	}
	const float *m = machine.render_matrix();
	const float s2 = m[0] * m[0] + m[1] * m[1] + m[2] * m[2];
	if (!(s2 > 0.0f)) return false;
	for (int c = 0; c < 3; c++) {
		const float q = -(m[3 * c] * m[9] + m[3 * c + 1] * m[10] + m[3 * c + 2] * m[11]) / s2;
		if (q < it->second[size_t(c)] - margin || q > it->second[size_t(c) + 3] + margin) return false;
	}
	return true;
}

// D of the player's car when it draws its own cockpit (cardir.py, ps2_cockpit), else nothing: the arcade's dashboard.
static bool own_cockpit(model1 &machine, const gameplay_state &state, float &dy, float &dz)
{
	if (!state.cars || state.car <= 0 || state.car_entry_bytes < int(CAR_COCKPIT) + 8) return false;
	const uint32_t entry = CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * uint32_t(state.car - 1);
	const uint32_t y = machine.read32(entry + CAR_COCKPIT), z = machine.read32(entry + CAR_COCKPIT + 4);
	if (!y && !z) return false;
	const uint32_t player = machine.read32(0x501320);   // (the car that the game draws: its cockpit pointer is the car's)
	if (car_record_index(player) < 0 || machine.read32(player + 0xa2) != machine.read32(entry + 16 + 8)) return false;
	memcpy(&dy, &y, sizeof dy);
	memcpy(&dz, &z, sizeof dz);
	return true;
}

// The cockpit cells: the arcade's values, or the player's car's (its cockpit moved by D). The cells must hold values at each
// moment: this runs at the reset and on each frame.
static void set_cockpit_cells(model1 &machine, const gameplay_state &state)
{
	float dy = 0, dz = 0;
	const bool own = own_cockpit(machine, state, dy, dz);
	const auto put = [&machine](uint32_t at, uint32_t value) { if (machine.read32(at) != value) machine.write32(at, value); };
	const auto bits = [](float v) { uint32_t u; memcpy(&u, &v, sizeof u); return u; };
	const auto real = [](uint32_t u) { float v; memcpy(&v, &u, sizeof v); return v; };
	for (uint32_t i = 0; i < 12; i++) {
		uint32_t value = machine.read32(ARCADE_VIEW_TABLE + 4 * i);
		// The cockpit row (1): the camera's offsets that move its eye by D in the car's frame (cars/install.py, row_of_eye).
		if (own && i == 3) value = bits(real(value) - float(std::cos(COCKPIT_PITCH) * dy + std::sin(COCKPIT_PITCH) * dz));
		if (own && i == 4) value = bits(real(value) + float(std::sin(COCKPIT_PITCH) * dy - std::cos(COCKPIT_PITCH) * dz));
		put(CAR_VIEW_CELLS + 4 * i, value);
	}
	uint32_t needle_y = 0, needle_z = 0;
	if (own && state.car_entry_bytes >= int(CAR_NEEDLE) + 8) {
		const uint32_t entry = CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * uint32_t(state.car - 1);
		needle_y = machine.read32(entry + CAR_NEEDLE);
		needle_z = machine.read32(entry + CAR_NEEDLE + 4);
	}
	for (uint32_t i = 0; i < 8; i++) {
		uint32_t value = own ? bits(real(ARCADE_INTERIOR[i]) + (i % 2 ? dz : dy)) : ARCADE_INTERIOR[i];
		if (i / 2 == 2 && (needle_y || needle_z)) value = i % 2 ? needle_z : needle_y;   // (the needle: the third place)
		put(CAR_INTERIOR_CELLS + 4 * i, value);
	}
	const uint32_t row = own ? machine.read32(machine.read32(0x501320) + 0xa2) : 0;
	for (uint32_t i = 0; i < 3; i++) put(CAR_DAMAGED_CELLS + 4 * i, own ? row : ARCADE_DAMAGED_COCKPITS[i]);
}

// The ghost of the time trial (part 2, docs/ROADMAP.md, "A time trial"). The second car of a time trial is the ghost: on
// each frame of a lap it has the pose of the same frame of the best lap. The TGP answers of the hit test and of the
// slipstream are "not near" for it (copro_result), so it never touches the player's car.
constexpr uint32_t GHOST_NEAR_TEST = 0xfeb5db;            // FEB56D: `in.w [R23], R0`, bit 31: the car in R22 is near the player
constexpr uint32_t GHOST_SLIPSTREAM_DISTANCE = 0xfecf8b;  // FECF60: `in.w [R23], R0`, the distance to the car in R19
constexpr std::array<uint32_t, 5> GHOST_MODEL_FIELDS{ 0x18, 0xa2, 0xa8, 0xac, 0xb0 };   // (the fields of rival_table's loop)
constexpr size_t GHOST_CELL_WORD = 11;                     // (GHOST_WORDS: +34)
static_assert(GHOST_WORDS[GHOST_CELL_WORD] == 0x34);

// On each frame end of a time trial: record the player's pose, take a new best flying lap as the ghost, and set the second
// car for the next frame.
void ghost_frame(model1 &machine, gameplay_state &state)
{
	const uint8_t phase = machine.work_ram()[0x1138];
	if (state.time_trial_race && phase == 0x14) {
		const int laps = state.standings.trial_laps();
		if (laps != state.ghost_laps_seen) {   // (the player crossed the line on this frame)
			state.ghost_laps_seen = laps;
			// Only a flying lap (lap 2 or a later lap) becomes the ghost. Lap 1 starts on the grid, behind the line and from a
			// stop: as the ghost of lap 2 it started behind the player (GitHub issue 5). Lap 1 still counts as a best lap.
			// The ghost is the fastest flying lap, so a ghost of lap 1 from before this rule goes at the first flying lap
			// that is faster.
			const int now = state.standings.trial_last_lap();
			if (laps >= 2 && now > 0 && (state.ghost.poses.empty() || state.ghost.frames < 0 || now < state.ghost.frames) &&
				!state.ghost_recording.empty()) {
				state.ghost = ghost_lap{ now, state.ghost_recording };
				state.ghost_new = state.ghost;
				fprintf(stderr, "time trial: the ghost is now the lap of %d frames (%zu poses)\n", now, state.ghost.poses.size());
			}
			state.ghost_recording.clear();
		}
		const uint32_t player = machine.read32(0x501320);
		ghost_pose pose;
		for (size_t i = 0; i < GHOST_WORDS.size(); i++) pose[i] = machine.read16(player + GHOST_WORDS[i]);
		state.ghost_recording.push_back(pose);
		// (VR_TEST_GHOST_AHEAD=N, a test: the ghost is N frames ahead, so that a picture shows it beside the test driver, which
		// drives the same line on each lap)
		static const size_t test_ahead = getenv("VR_TEST_GHOST_AHEAD") ? size_t(atoi(getenv("VR_TEST_GHOST_AHEAD"))) : 0;
		state.ghost_index = state.ghost_recording.size() + test_ahead;
	} else {
		state.ghost_recording.clear();
		state.ghost_laps_seen = 0;
		state.ghost_index = 0;
	}
	static const bool no_ghost = getenv("VR_TEST_NO_GHOST") != nullptr;   // (a test: the old parked car with a ghost lap)
	state.ghost_on = state.time_trial_race && phase == 0x14 && !no_ghost && state.ghost_shown &&
		state.ghost_index < state.ghost.poses.size();
	if (!state.time_trial_race) return;
	// The player always wins a time trial, so the podium scene with the staff names came after each one (GitHub issue 14).
	// The end of phase 1A shows it when bit 30 of the record at 501330 is 1 (cup_table.cpp): with 0 the RESULT screen comes next.
	if (phase == 0x19 || phase == 0x1a) {
		const uint32_t record = machine.read32(0x501330), word = record >= 0x400000 && record < 0x540000 ? machine.read32(record) : 0;
		if (word & 0x40000000) machine.write32(record, word & ~0x40000000u);
	}
	// The second car. With no ghost on this frame it is off, far from the course (its mark leaves the course map, and no
	// car can touch it), and its road point is the lowest, so the rank sort puts it last. As the ghost it is on, so that the
	// game draws it (FEFD90: a car that is on, in a cell that the camera sees), with the pose and the road point of the
	// lap that it replays. Its race handler runs, and FEDD6B gives it the pose again after the handler moved it
	// (read_value). A test of 2026-12-08 on Big Forest: the place stays "1ST/ 1" with the ghost ahead.
	const uint32_t second = car_record(1);
	const uint32_t first = machine.read32(second);
	// The ghost has the player's car and paint (GitHub issue 5: it looked like a random car). A car of the pack's directory:
	// its model for another driver (rival_table) with its own paint (video_effects, rival_livery_scheme). The arcade F-1:
	// the five model pointers of the player's record, the rows of the player's colour, as for a linked player's car.
	if (rival_table(machine, state, 1) == 0 && state.car <= 0) {
		const uint32_t player = machine.read32(0x501320);
		if (car_record_index(player) >= 0 && player != second)
			for (const uint32_t field : GHOST_MODEL_FIELDS)
				if (machine.read32(second + field) != machine.read32(player + field))
					machine.write32(second + field, machine.read32(player + field));
	}
	if (state.ghost_on) {
		if (!(first >> 31)) machine.write32(second, first | 0x80000000u);
		const ghost_pose &pose = state.ghost.poses[state.ghost_index];
		for (size_t i = 0; i < GHOST_WORDS.size(); i++) machine.write16(second + GHOST_WORDS[i], pose[i]);
	} else {
		if (first >> 31) machine.write32(second, first & 0x7fffffffu);
		uint32_t far;
		memcpy(&far, &TIME_TRIAL_PARK, sizeof far);
		if (machine.read32(second + 0x1e) != far) machine.write32(second + 0x1e, far);
		if (machine.read32(second + 0x26) != far) machine.write32(second + 0x26, far);
		if (machine.read16(second + 0xa6) != 0x8000) machine.write16(second + 0xa6, 0x8000);
	}
}

bool single_player_cheats_available(model1 &machine)
{
	return !machine.link() || machine.link_single_racer();
}

gameplay_callbacks create_gameplay(model1 &machine)
{
	gameplay_callbacks callbacks;
	auto state = std::make_shared<gameplay_state>();
	// object_model and object run consecutively for each submitted model.
	auto rival_paint = std::make_shared<rival_paint_mapping>();
	callbacks.state = state;
	state->cars = int(pack_cars(machine.program_rom()).size());   // (a pack with a car directory: its code reads the cells below)
	state->car_entry_bytes = pack_car_entry_bytes(machine.program_rom());
	callbacks.supported_cheats = PASS_THROUGH_RIVALS | EXTEND_TIME;
	callbacks.tile_cache = [](int, bool) { return tile_cache_policy::revision; };
	callbacks.reset = [&machine, state] {
		// A pack with a car directory reads the wheel places and the handling tables through cells
		// (cars.py): they hold the arcade's own tables from the start, before the first frame's end.
		if (state->cars) {
			machine.write32(CAR_WHEEL_CELL, CAR_WHEEL_TABLE);
			for (uint32_t t = 0; t < 6; t++) machine.write32(CAR_HANDLING_CELLS + 4 * t, ARCADE_HANDLING[t]);
			machine.write32(CAR_GRIP_CELL, 0);
			machine.write32(CAR_CLOCK_CELL, 0);
			machine.write32(CAR_ENGINE_CELL, 0);
			machine.write32(CAR_BRAKE_CELL, ARCADE_BRAKE);
			machine.write32(CAR_BRAKE_LIMIT_CELL, ARCADE_BRAKE | 0x80000000u);
			set_cockpit_cells(machine, gameplay_state{});
		}
		machine.set_rear_view(false);
		state->cheats = 0;
		state->scenery_pending = false;
		state->nearby_scenery.fill(0);
		state->prop_gates.clear();
		state->gated_props.clear();
		state->attract_rank_pending = true;
		state->observed_racers = 0;
		state->replay_sky.reset();
	};
	callbacks.observe = [&machine, state](model1 *source) {
		state->observed_racers = 0;
		if (!source || !machine.link() || machine.link()->read(2) != 0 ||
			machine.work_ram()[0x1138] != 0x14 || source->work_ram()[0x1138] != 0x14 ||
			machine.read8(0x501934) != source->read8(0x501934)) return;
		if (source->title() != machine.title() || !source->link()) {
			fprintf(stderr, "VR Live Monitor: race source must be the linked master\n");
			std::abort();
		}
		// Reset preserves race RAM while clearing the communication board and its cabinet ID.
		if (!machine.link()->ready() || !source->link()->ready()) return;
		if (source->link()->read(2) != 1) {
			fprintf(stderr, "VR Live Monitor: race source must be the linked master\n");
			std::abort();
		}
		const int racers = source->link()->read(3);
		if (racers < 1 || racers > 4) {
			fprintf(stderr, "VR Live Monitor: invalid racer count %d\n", racers);
			std::abort();
		}
		for (int i = racers; i < 16; i++) {
			const uint32_t car = 0x400d00 + uint32_t(i) * 0x280;
			if (source->read8(car + 4) != machine.read8(car + 4)) {
				fprintf(stderr, "VR Live Monitor: master/observer AI identity mismatch at %06x\n", car);
				std::abort();
			}
			state->observed_cars[i].flags = source->read32(car);
			std::copy_n(source->nvram().begin() + car - 0x400000 + 0x14,
				state->observed_cars[i].race.size(), state->observed_cars[i].race.begin());
		}
		state->observed_racers = racers;
	};
	callbacks.read_pc_first = callbacks.read_pc_last = 0xfedd6b;
	callbacks.read_value = [&machine, state](uint32_t, uint32_t address, uint16_t value) {
		const uint32_t car = machine.cpu().reg(25);
		// The ghost (time trial part 2): FEDD6B runs after the physics of the second car and before FF7B6D builds its pose
		// from its record. Here the second car takes the pose of the lap that it replays (as the Live Monitor below).
		if (state->ghost_on && car == car_record(1) && address == car + 0x34 && state->ghost_index < state->ghost.poses.size()) {
			const ghost_pose &pose = state->ghost.poses[state->ghost_index];
			for (size_t i = 0; i < GHOST_WORDS.size(); i++) machine.write16(car + GHOST_WORDS[i], pose[i]);
			return pose[GHOST_CELL_WORD];
		}
		if (!state->observed_racers || machine.work_ram()[0x1138] != 0x14) return value;
		if (address != car + 0x34 || car < 0x400d00 || car > 0x403280 || (car - 0x400d00) % 0x280)
			return value;
		const int index = int((car - 0x400d00) / 0x280);
		if (index < state->observed_racers) return value;
		const auto &snapshot = state->observed_cars[index];
		// FEDD6B runs after AI physics, before FF7B6D builds its pose and FEAB31 updates
		// lap state. Preserve this cabinet's ID, list links, handler and camera (04..13),
		// and the non-AI animation state following the physics/presentation prefix.
		// AI slots have the same ordering on the master and observer, unlike a slave.
		machine.write32(car, snapshot.flags);
		std::copy(snapshot.race.begin(), snapshot.race.end(), machine.nvram().begin() + car - 0x400000 + 0x14);
		const size_t offset = 0x34 - 0x14;
		return uint16_t(snapshot.race[offset] | uint16_t(snapshot.race[offset + 1]) << 8);
	};
	callbacks.frame_end = [&machine, state, last_phase = uint8_t(0)]() mutable {
		// The time of day and the saturation act only on screens that show the course: the course screen (phase 10) and
		// the name entry (phase 1E) use the backdrop pens for their own art (docs/STUDY-NIGHT.md, section 12).
		const uint8_t screen_phase = machine.work_ram()[0x1138];
		machine.set_grade_scene(screen_phase != 0x10 && screen_phase != 0x1e);
		// STUDY: VR_STUDY_CANARY=1 fills 503100-51FFFF (free in the arcade layout, docs/STUDY-MORE-CARS.md) with A5 after the boot
		// clear (FE1469), and reports each 600 frames how many bytes the game changed there.
		static const bool study_canary = getenv("VR_STUDY_CANARY") != nullptr;
		if (study_canary) {
			static uint32_t frames = 0;
			constexpr uint32_t from = 0x503100, to = 0x520000;
			if (++frames == 300) {
				for (uint32_t a = from; a < to; a++) machine.write8(a, 0xa5);
				fprintf(stderr, "study: canary set %06x-%06x\n", from, to);
			} else if (frames > 300 && frames % 600 == 0) {
				uint32_t changed = 0, first = 0;
				for (uint32_t a = from; a < to; a++)
					if (machine.read8(a) != 0xa5 && !changed++) first = a;
				fprintf(stderr, "study: canary frame %u phase %02x changed %u first %06x\n", frames, machine.read8(0x501138), changed, first);
			}
		}
		// The Cars setting (docs/STUDY-MORE-CARS.md, step 2): the pack's routine in the boot's setup (FE110F) takes the count
		// from this cell. The boot runs once, so a new setting goes into the count cells here too: in a set of one cabinet
		// (40DC8C 0, as the laps), and only when no other car record is on. The game turns cars on and off by the count, so a
		// count that changes while cars are on can leave a car on. A linked race keeps 16.
		if (has_room_for_cars(machine)) {
			const uint8_t want = uint8_t(state->time_trial ? TIME_TRIAL_CARS : state->car_count);
			if (machine.read8(CAR_COUNT_CELL) != want) machine.write8(CAR_COUNT_CELL, want);
			if (machine.read8(0x40dc8c) == 0 && machine.past_boot() && machine.read8(0x501114) != want) {
				bool idle = true;
				for (uint32_t k = 1; k < uint32_t(MOST_CARS) && idle; k++) idle = !(machine.read32(0x400d00 + 0x280 * k) >> 31);
				if (idle) {
					machine.write8(0x501114, want);
					machine.write8(0x501118, uint8_t(want - 1));   // (the last car's number; 0 with the player's car alone)
				}
			}
		}
		// The time trial (docs/ROADMAP.md, "A time trial"). The race has 2 cars, because about 28 loops of the game need 2 or more
		// (morecars.py, step 5). On each frame the second car is off (bit 31 of its first word: its handler does not run and
		// the game does not draw it), far from the course (its mark leaves the course map, and no car can touch it), and its
		// road point is the lowest, so the rank sort puts it last. The game then shows the place of the player as "1ST/ 2":
		// the count after the slash comes from 501114 (FF48CF), in the large digits of tile map 0 (8460 + 6 x the digit, two
		// columns and three rows for a digit). The program shows a 1 there. A test of 2026-12-04: the lap times of a race with
		// the car parked are the same as with the car off on its grid slot, on Big Forest and Bay Bridge.
		state->time_trial_race = state->time_trial && has_room_for_cars(machine) && machine.read8(0x501114) == TIME_TRIAL_CARS &&
			machine.read8(0x40dc8c) == 0;
		if (state->time_trial_race) {
			// (the second car: parked, or the ghost: ghost_frame, after the standings)
			if (machine.work_ram()[0x1138] == 0x14)
				for (uint32_t row = 2; row < 8; row++)
					for (uint32_t col = 6; col < 17; col++) {
						const uint16_t word = machine.tile_word(row * 64 + col);
						if (word >= 0x846c && word <= 0x8471) machine.tile_write(row * 64 + col, uint16_t(word - 6));   // (2 to 1)
					}
		}
		state->standings.time_trial = state->time_trial_race;
		if (const uint8_t count = machine.read8(0x501114); count != state->race_car_count) {
			if (count) fprintf(stderr, "VR cars: the game races %u cars\n", count);
			state->race_car_count = count;
		}
		state->standings.frame(machine);   // (report 7: the list in place of the lap time box, before the screen is drawn)
		ghost_frame(machine, *state);
		// The grid (phases 12 and 13) and the first frame of the race: until there the game turns the car toward the racing line.
		const uint8_t now = machine.work_ram()[0x1138];
		const bool on_grid = now == 0x12 || now == 0x13 || (now == 0x14 && (last_phase == 0x12 || last_phase == 0x13));
		last_phase = now;
		if (const uint32_t player = machine.read32(0x501320); on_grid && state->straight_start[machine.read8(0x501940)] && car_record_index(player) >= 0) {
			// (0, or half a turn in a reverse race. A car that points another way is not on the grid yet. The line starts at 3.9
			// degrees on Sand Park of the Japan ROM and at 9.9 in the USA ROM: the limit was 8.4, and it left that car as it was)
			const uint16_t heading = machine.read16(player + 0x36), straight = uint16_t((heading + 0x4000) & 0x8000);
			if (std::abs(int(int16_t(uint16_t(heading - straight)))) < 0x1000)
				for (const uint32_t field : { 0x2cu, 0x36u, 0x4eu, 0x6au }) machine.write16(player + field, straight);   // (+6A: the heading in the race)
		}
		state->cup.frame(machine);         // (report 2.4: the cup table on the RESULT screen)
		if (state->attract_rank_pending) {
			state->attract_rank_pending = false;
			if (machine.nvram()[CAR0_RANK] == 0) machine.nvram()[CAR0_RANK] = CAR0_ATTRACT_RANK;
		}
		const uint8_t phase = machine.work_ram()[0x1138];
		const bool own_race = state->standalone_car_color && (phase == 0x12 || phase == 0x14) && machine.read8(0x40dc8c) == 0;
		// The player's race and its end (GitHub issue 4): after the line the game drives the car past the GOAL banner and shows
		// it on the RESULT screen (phases 15 to 1E). A car of the directory keeps its models, wheels and handling there. With the
		// arcade's cells the GO KART became the F-1 at the GOAL camera, at the F-1's speed. The race clock stays race-only.
		const bool car_race = own_race || (state->standalone_car_color && phase >= 0x15 && phase <= 0x1e && machine.read8(0x40dc8c) == 0);
		// OPTION-B: the tyre wear of the Grand Prix mode (report 12.1; docs/OPTION-B.md, "Tyre wear"). The race start (FE8BD8, or
		// the pack's `pitstops` routine at that address) gives the player's car its pit stops (+1BF). In a Grand Prix that count
		// is 0 only when the course has no pit entry (the arcade's Bay Bridge, an entry of a pack with no pit quad). The count is
		// read on the grid, before a stop can use one. A C++ FE901E could read the pit quad of the course itself.
		if (phase == 0x12 || (phase == 0x14 && !state->tyre_wear_checked)) {
			const uint32_t player = machine.read32(0x501320);
			if (car_record_index(player) >= 0) {
				state->no_tyre_wear = machine.read8(player + 0x1bf) == 0;
				state->tyre_wear_checked = true;
			}
		} else if (phase != 0x14) state->no_tyre_wear = state->tyre_wear_checked = false;
		// The rules of the player's own race (reports 9 and 11): the laps, and a clock that stands still. A race with
		// another count of laps than the arcade's 5 has no time limit: the time tables of the game are for 5 laps.
		{
			const bool solo = machine.read8(0x40dc8c) == 0;
			if (solo && phase == 0x12 && state->race_laps > 0 && machine.read32(0x5011a4) != uint32_t(state->race_laps))
				machine.write32(0x5011a4, uint32_t(state->race_laps));
			const bool no_limit = state->race_clock == 2 || (state->race_laps > 0 && state->race_laps != 5) || state->time_trial_race;
			if (solo && phase == 0x14 && no_limit) {
				if (!state->clock_held) state->clock_held = machine.read32(0x50116c);
				else if (machine.read32(0x50116c) != state->clock_held) machine.write32(0x50116c, state->clock_held);
			} else state->clock_held = 0;
		}
		// A car of the pack's directory (M7): its table of wheel places for the game's wheel code
		// (the pack's routine reads the cell) in the player's own race, else the arcade car's.
		if (state->cars) {
			const uint32_t entry = CAR_DIRECTORY + 16 + uint32_t(state->car_entry_bytes) * uint32_t(std::max(state->car, 1) - 1);
			const uint32_t wheels = car_race && state->car > 0 ? machine.read32(entry + 40) : 0;
			const uint32_t wanted = wheels ? wheels : CAR_WHEEL_TABLE;
			if (machine.read32(CAR_WHEEL_CELL) != wanted) machine.write32(CAR_WHEEL_CELL, wanted);
			// The same for its gears and its engine (the pack's code reads each table through its
			// cell: a cell must hold a table at each moment, so this runs on each frame).
			const uint32_t handling = car_race && state->car > 0 ? machine.read32(entry + CAR_HANDLING) : 0;
			for (uint32_t t = 0; t < 6; t++) {
				const uint32_t table = handling ? handling + HANDLING_OFFSETS[t] : ARCADE_HANDLING[t];
				if (machine.read32(CAR_HANDLING_CELLS + 4 * t) != table) machine.write32(CAR_HANDLING_CELLS + 4 * t, table);
			}
			const uint32_t values = car_race && state->car > 0 ? machine.read32(entry + CAR_GRIP) : 0;
			const uint32_t grip = uint32_t(int32_t(int16_t(values & 0xffff)));
			// The race clock for the car. The builder gives a share only to a car far below the arcade car (cars.py,
			// clock_skip). "For the car" takes the top speed from the car's gear table: the top gear of a car is the
			// arcade's top gear divided by its top speed.
			uint32_t clock = std::min(values >> 16, 255u);
			if (state->race_clock == 1) clock = 0;
			else if (state->race_clock == 0 && handling) {
				const uint32_t own_bits = machine.read32(handling + HANDLING_OFFSETS[2] + 24), arcade_bits = machine.read32(ARCADE_HANDLING[2] + 24);
				float own_gear, arcade_gear;
				memcpy(&own_gear, &own_bits, sizeof own_gear);
				memcpy(&arcade_gear, &arcade_bits, sizeof arcade_gear);
				const float top = own_gear > 0 ? arcade_gear / own_gear : 1.0f;
				clock = top < 1.0f ? uint32_t(std::clamp(std::lround(256.0f * (1.0f - top)), 0l, 255l)) : 0;
			}
			if (machine.read32(CAR_GRIP_CELL) != grip) machine.write32(CAR_GRIP_CELL, grip);
			if (!own_race) clock = 0;
			if (machine.read32(CAR_CLOCK_CELL) != clock) machine.write32(CAR_CLOCK_CELL, clock);
			const uint32_t engine = car_race && state->car > 0 && state->car_entry_bytes >= int(CAR_ENGINE) + 4 ? machine.read32(entry + CAR_ENGINE) : 0;
			if (machine.read32(CAR_ENGINE_CELL) != engine) machine.write32(CAR_ENGINE_CELL, engine);
			uint32_t brake = car_race && state->car > 0 && state->car_entry_bytes >= int(CAR_BRAKE) + 4 ? machine.read32(entry + CAR_BRAKE) : 0;
			if (!brake) brake = ARCADE_BRAKE;
			if (machine.read32(CAR_BRAKE_CELL) != brake) machine.write32(CAR_BRAKE_CELL, brake);
			if (machine.read32(CAR_BRAKE_LIMIT_CELL) != (brake | 0x80000000u)) machine.write32(CAR_BRAKE_LIMIT_CELL, brake | 0x80000000u);
			set_cockpit_cells(machine, *state);
		}
		if (!car_race) return;
		// The other drivers' cars (M7 step 4): each one takes, by its record's number, the next
		// car of the directory that has a model for another driver, or stays the arcade's.
		if ((state->rival_cars || state->time_trial_race) && state->cars) {
			const uint32_t own = machine.read32(0x501320);
			for (uint32_t k = 0; k < uint32_t(race_car_count(machine)); k++) {
				const uint32_t record = car_record(int(k));
				const uint32_t table = rival_table(machine, *state, k);
				if (record == own || !table) continue;
				for (const auto &[field, entry] : std::array<std::pair<uint32_t, uint32_t>, 5>{ {
					{ 0x18, 4 }, { 0xac, 0 }, { 0xa2, 8 }, { 0xa8, 12 }, { 0xb0, 16 }
				} })
					machine.write32(record + field, machine.read32(table + entry));
			}
		}
		// Its five rendering pointers, as the livery's below. The other fields of the record (the
		// car's ID, its line, its handling) stay.
		if (state->car > 0) {
			const uint32_t player = machine.read32(0x501320);
			if (car_record_index(player) < 0) return;
			const uint32_t table = CAR_DIRECTORY + 16 + uint32_t(state->car_entry_bytes) * uint32_t(state->car - 1) + 16;
			for (const auto &[field, entry] : std::array<std::pair<uint32_t, uint32_t>, 5>{ {
				{ 0x18, 4 }, { 0xac, 0 }, { 0xa2, 8 }, { 0xa8, 12 }, { 0xb0, 16 }
			} })
				machine.write32(player + field, machine.read32(table + entry));
			return;
		}
		const uint32_t color = machine.read8(0x40dca2);
		if (!color) return;   // Preserve the original standalone red model.
		const uint32_t player = machine.read32(0x501320);
		if (color >= 8 || car_record_index(player) < 0) {
			fprintf(stderr, "VR: invalid standalone livery color %u or player record %06x\n", color, player);
			std::abort();
		}
		// FE8A91 uses fixed standalone models. Copy only the five rendering pointers from the
		// arcade's colored-model table (FE8DE9); never change car IDs, track or handling fields.
		const uint32_t table = 0xfcd195 + color * 32;
		for (const auto &[field, entry] : std::array<std::pair<uint32_t, uint32_t>, 5>{ {
			{ 0x18, 4 }, { 0xac, 0 }, { 0xa2, 8 }, { 0xa8, 12 }, { 0xb0, 16 }
		} })
			machine.write32(player + field, machine.read32(table + entry));
	};
	callbacks.work_ram_watch = 0x500000 + SCENERY_COUNT;
	callbacks.work_ram_written = [&machine, state](uint16_t mask) {
		if ((mask & 0xff) && machine.cpu().pc() == SCENERY_READY_PC)
			prepare_scenery(machine, *state);
	};
	callbacks.work_ram_watch_extra = RACE_TIME + 2;
	callbacks.work_ram_written_extra = [&machine, state](uint16_t mask) {
		const uint32_t pc = machine.cpu().pc();
		const uint8_t phase = machine.work_ram()[0x1138];
		if (mask != 0xffff || !(state->cheats & EXTEND_TIME) ||
			!single_player_cheats_available(machine) ||
			!((pc == 0xfe401a && phase == 0x11) || (pc == 0xfea426 && phase == 0x14))) return;
		if (pc == 0xfea426 &&
			(machine.read32(0x501320) == 0 || machine.cpu().reg(25) != machine.read32(0x501320))) return;
		const uint32_t time = machine.read32(RACE_TIME);
		if (time > MAX_RACE_TIME) return;
		const uint32_t extended = std::min(time, MAX_RACE_TIME - TIME_BONUS) + TIME_BONUS;
		auto &ram = machine.work_ram();
		for (unsigned i = 0; i < 4; i++) ram[RACE_TIME - 0x500000 + i] = uint8_t(extended >> (i * 8));
	};
	callbacks.matrix_objects = [&machine, state](uint32_t &word) {
		if (word == 0) {
			state->listed_cars.fill(false);
			state->car_pass_seen = false;
		}
		note_listed_car(machine, *state);
		return scenery_objects(machine, *state);
	};
	callbacks.rear_view_pivot = [&machine](uint32_t owner) {
		// FEFB46 submits the car's world-space origin; HUD writers can leave R19 at the car too.
		return machine.read8(0x501d02) != 1 && owner == machine.read32(0x501320) &&
			machine.cpu().pc() == 0xff8500 && machine.read32(machine.cpu().reg(31)) == 0xfefb46;
	};
	callbacks.replay_camera_target = [&machine](uint32_t owner) {
		if (owner != machine.read32(0x501320) || machine.cpu().pc() != 0xff8500) return false;
		const uint32_t caller = machine.read32(machine.cpu().reg(31));
		// Linked cars use the arcade car draw routine rather than the standalone driver.
		return caller == 0xfefb46 || (machine.link() && caller == 0xfead29);
	};
	callbacks.replay_camera_rigs = [&machine] { return replay_camera_rigs(machine); };
	callbacks.replay_sky = [state] { return state->replay_sky; };
	callbacks.replay_recorded_hud = [&machine] {
		const auto &camera = machine.replay_camera_override();
		return camera && camera->view < 4 && machine.replay_camera_available() &&
			(!camera->owner || camera->owner == machine.read32(0x501320));
	};
	callbacks.replay_overlay = [&machine] { return replay_caption_tiles(machine); };
	callbacks.attract_menu_hidden_tiles = [&machine] {
		std::vector<uint16_t> hidden;
		auto matches = [&](int row, int col, std::initializer_list<uint16_t> values) {
			for (uint16_t value : values)
				if (machine.tile_word(row * 64 + col++) != value) return false;
			return true;
		};
		auto hide = [&](int map, int left, int top, int right, int bottom) {
			for (int y = top; y < bottom; y++)
				for (int x = left; x < right; x++) {
					const uint16_t at = uint16_t(map * 0x1000 + y * 64 + x);
					if (machine.tile_word(at) & 0x8000) hidden.push_back(at);
				}
		};
		// The course ranking's heading is on map 0; its entries and car pictures are on map 1.
		if (matches(4, 24, {0x8201, 0x8202, 0x8201, 0x8202, 0x8205, 0x8205}) ||
			matches(4, 26, {0x8201, 0x8202, 0x8201, 0x8202, 0x8205, 0x8205})) {
			hide(0, 8, 4, 55, 11);
			hide(1, 9, 11, 53, 34);
		}
		// The viewing-mode instructions, including the animated buttons and their labels.
		if ((matches(2, 17, {0xa801, 0xa802, 0xa801, 0xa802}) &&
			matches(3, 16, {0xa80d, 0xa80e, 0xa80f, 0xa810})) ||
			matches(2, 9, {0xa9cc, 0xa9cd, 0xa9ce, 0xa9cf}))
			hide(0, 4, 2, 59, 21);
		// The recruitment text stays visible while LINK SYSTEM!! blinks off.
		if (matches(2, 15, {0x9d00, 0x9d01, 0x9d01, 0x9d00, 0x9d02, 0x9d03}) ||
			matches(2, 15, {0x9a00, 0x9a00, 0x9a01, 0x9a02, 0x9a03, 0x9a04}) ||
			matches(9, 3, {0xae80, 0xae81, 0xae82, 0xae83}) ||
			matches(9, 6, {0x9a00, 0x9c46, 0x9c45, 0x9a00}))
			hide(0, 3, 2, 59, 23);
		// Blinking coin/start prompts use the same three rows of the first map.
		if (matches(36, 17, {0xa081, 0xa082, 0xa0a5, 0xa0a6}) ||
			matches(36, 14, {0xa06e, 0xa055, 0xa09a, 0xa0af}))
			hide(0, 14, 36, 48, 39);
		if (matches(44, 5, {0x84e4, 0x84e5, 0x852c, 0x852d}))
			hide(0, 5, 44, 21, 47);
		return hidden;
	};
	callbacks.replay_camera_anchor_model = [&machine](uint32_t owner, uint32_t polygon) {
		if (car_record_index(owner) < 0 || !(machine.read32(owner) & 0x80000000)) return false;
		for (uint32_t field : {0x18u, 0xa8u, 0xacu, 0xa2u}) {
			if (field == 0xa2 && owner != machine.read32(0x501320)) continue;
			if (field == 0xac && owner == machine.read32(0x501320)) continue;
			const uint32_t descriptor = machine.read32(owner + field);
			if (descriptor < 0x200000 || descriptor > 0x2ffff8) {
				fprintf(stderr, "VR replay camera: invalid car model descriptor %08x\n", descriptor);
				return false;
			}
			if (polygon == machine.read32(descriptor)) return true;
		}
		return false;
	};
	// The front of the car that the game draws in the cockpit view: the car's own object, or one of three others after a crash
	// (GitHub issue 11: the replay did not know those three, and showed four wheels with no car).
	const auto cockpit_object = [&machine](uint32_t owner, uint32_t polygon) {
		const auto first = [&](uint32_t record) {
			return record >= 0x200000 && record <= 0x7ffff0 && polygon == machine.read32(record);
		};
		if (first(machine.read32(owner + 0xa2))) return true;
		for (uint32_t i = 0; i < 3; i++)
			if (first(ARCADE_DAMAGED_COCKPITS[i]) || first(machine.read32(CAR_DAMAGED_CELLS + 4 * i))) return true;
		return false;
	};
	// The player's car from outside, when the game draws it for the cockpit view: its body in place of the front. False: a part of
	// the cockpit (the steering wheel, the gear lever, the hands, the arms, the dials), which is not drawn. The rest stays: the
	// wheels, the shadow, and the sparks and the smoke, which have the car as their owner too.
	const auto outside_model = [&machine, cockpit_object](uint32_t owner, uint32_t &texture, uint32_t &polygon, uint32_t &size) {
		const uint32_t body = machine.read32(owner + 0x18);
		if (body < 0x200000 || body > 0x7ffff0) return true;
		if (cockpit_object(owner, polygon)) {
			polygon = machine.read32(body);
			texture = machine.read32(body + 4);
			size = 0;
			return true;
		}
		for (const uint32_t record : { 0x2e0740u, 0x2e91a0u, 0x2e07f0u, 0x2e0780u, 0x2e0790u, 0x2e07b0u })
			if (polygon == machine.read32(record)) return false;
		for (uint32_t hand = 0; hand < 14; hand++) {
			const uint32_t record = machine.read32(0xfd49c1 + 4 * hand);
			if (record >= 0x200000 && record <= 0x7ffff0 && polygon == machine.read32(record)) return false;
		}
		return true;
	};
	callbacks.replay_camera_model = [&machine, state, outside_model](uint32_t owner, uint32_t &texture, uint32_t &polygon, uint32_t &size) {
		if (machine.free_cam())
			return machine.read32(0x501a28) != 2 || car_record_index(owner) < 0 || owner != machine.read32(0x501320) ||
				outside_model(owner, texture, polygon, size);
		const auto &camera = machine.replay_camera_override();
		if (!camera || car_record_index(owner) < 0) return true;
		if (owner != machine.read32(0x501320)) {
			if (!state->player_model_rivals || camera->owner != owner || !machine.replay_camera_available()) return true;
			// The followed Player-model rival uses separate detailed wheels, not FF13B9's combined set.
			if (rival_wheel_group(machine, polygon)) return false;
			return true;
		}
		const uint32_t nose = machine.read32(owner + 0xa2), body = machine.read32(owner + 0x18);
		if (nose < 0x200000 || nose > 0x2ffff8 || body < 0x200000 || body > 0x2ffff8) {
			fprintf(stderr, "VR replay camera: invalid player model descriptors\n");
			std::abort();
		}
		const bool is_body = polygon == machine.read32(body);
		const bool cockpit = camera->cockpit && (!camera->owner || camera->owner == owner);
		// (the shadow, 2E06A0, also in the table of FD4A19: callbacks.object hides it, so it keeps the car's lights)
		if (cockpit && polygon != machine.read32(0x2e06a0)) {
			for (uint32_t i = 0; i < 8; ++i)
				if (polygon == machine.read32(machine.read32(0xfd4a19 + i * 4))) return false;
		}
		if (!cockpit) return outside_model(owner, texture, polygon, size);
		if (is_body) {
			polygon = machine.read32(nose);
			texture = machine.read32(nose + 4);
			size = 0;
		}
		return true;
	};
	callbacks.rear_view_model = [&machine, cockpit_object](uint32_t owner, uint32_t &texture, uint32_t &polygon, uint32_t &size) {
		if (machine.read32(0x501a28) != 2 || car_record_index(owner) < 0 || owner != machine.read32(0x501320)) return;
		if (!cockpit_object(owner, polygon)) return;
		const uint32_t body = machine.read32(owner + 0x18);
		if (body < 0x200000 || body > 0x2ffff8) {
			fprintf(stderr, "VR rear view: invalid player body descriptor %08x\n", body);
			std::abort();
		}
		polygon = machine.read32(body);
		texture = machine.read32(body + 4);
		size = 0;
	};
	callbacks.replay_camera_parts = [&machine, state, anchor_model = callbacks.replay_camera_anchor_model](uint32_t owner, uint32_t polygon) {
		std::vector<render_object> parts;
		const auto &camera = machine.replay_camera_override();
		const uint32_t player = machine.read32(0x501320);
		const bool original_player = owner == player;
		if (!camera || (camera->owner ? camera->owner : player) != owner ||
			(!original_player && !state->player_model_rivals) || !machine.replay_camera_available()) return parts;
		if (!anchor_model(owner, polygon)) return parts;
		auto add = [&](uint32_t descriptor, const tgp_matrix &pose) {
			parts.push_back({rom_word(machine, descriptor + 4, 4), rom_word(machine, descriptor, 8),
				0, owner, pose.transform()});
		};
		if (camera->cockpit) {
			// FF0D84: wheel, gear lever, gloves and forearms in the car's local space.
			const int16_t turn = replay_cockpit_turn(machine, owner);
			const uint8_t shift = machine.read8(owner + 0x1ac);
			if (shift > 12) {
				fprintf(stderr, "VR replay cockpit: invalid hand pose %u for car %06x\n", shift, owner);
				std::abort();
			}
			tgp_matrix wheel;
			wheel.translate(0, 0.39f, 0.9f);
			wheel.rotate_z(turn);
			add(0x2e0740, wheel);
			auto lever = wheel;
			lever.translate(0, -0.015f, 0.02f);
			lever.rotate_y(int16_t((int(shift) - 6) * -336));
			add(0x2e91a0, lever);
			for (int side = 0; side < 2; ++side) {
				const float x = side ? -0.1f : 0.1f;
				auto glove = wheel;
				glove.translate(x, 0, -0.03f);
				add(rom_word(machine, 0xfd49c1 + (shift & ~1u) * 4 + side * 4, 4), glove);
				auto arm = wheel;
				arm.translate(x, 0, 0);
				arm.rotate_y(int16_t(int(turn) / 4 + (side ? -0x800 : 0x800)));
				arm.rotate_x(0x5a00);
				arm.rotate_z(int16_t(int(turn) / 4));
				add(0x2e07f0, arm);
			}
			// FF0E46..FF0F32: instrument faces and the RPM needle, with FF51E7's angle.
			for (int dial = 0; dial < 2; ++dial) {
				tgp_matrix face;
				face.translate(0, dial ? 0.402f : 0.397f, dial ? 0.96f : 0.97f);
				face.rotate_x(-0x7d0);
				add(dial ? 0x2e0790 : 0x2e0780, face);
			}
			const float rpm = float(std::max(int64_t(replay_cockpit_rpm(machine, owner)) - 6000, int64_t(0)));
			const int angle = std::min(int(int16_t(uint32_t(rpm * 1.365f) + 0x8000)), int(int16_t(0xb6ab)));
			tgp_matrix needle;
			needle.translate(0, 0.4f, 0.95f);
			needle.rotate_z(int16_t(angle * 4 - angle / 2));
			needle.rotate_x(-0x7d0);
			add(0x2e07b0, needle);
		}
		return parts;
	};
	const auto player_model_rival = [&machine, state](uint32_t owner) {
		return state->player_model_rivals && car_record_index(owner) >= 0 && owner != machine.read32(0x501320) &&
			(machine.read32(owner) & 0x80000000);
	};
	callbacks.object_visible = [&machine, player_model_rival](uint32_t owner, uint32_t polygon) {
		return !player_model_rival(owner) || !rival_wheel_group(machine, polygon);
	};
	callbacks.object_parts = [&machine, player_model_rival, anchor_model = callbacks.replay_camera_anchor_model](
		uint32_t owner, uint32_t polygon) {
		if (!player_model_rival(owner) || !anchor_model(owner, polygon))
			return std::vector<render_object>{};
		return rival_road_wheels(machine, owner);
	};
	callbacks.object_model = [&machine, state, rival_paint](uint32_t owner, uint32_t &texture, uint32_t &polygon, uint32_t &size) {
		rival_paint->owner = 0;
		// The player's car of the directory (GitHub issue 4): the game draws the F-1's damaged bodies from its own lists, not
		// from the car record's model pointers. After a hard crash (damage bits +1AB) it takes FD377A by the bits, and the
		// draw at FFB361 takes FD377A by +131. So a GO KART showed as a damaged F-1. The first object of each of these
		// bodies, and the arcade body, is drawn as the first object of the car's own row (the body near the camera).
		if (state->cars && state->car > 0 && state->standalone_car_color && machine.read8(0x40dc8c) == 0 &&
			owner == machine.read32(0x501320) && car_record_index(owner) >= 0) {
			static std::set<uint32_t> f1_bodies;
			if (f1_bodies.empty()) {
				const auto first_object = [&](uint32_t slot) { return machine.read32(machine.read32(slot)); };
				f1_bodies.insert(first_object(0xfcd395 + 4));
				for (uint32_t i = 0; i < 16; i++) f1_bodies.insert(first_object(0xfd377a + 4 * i));
				for (uint32_t i = 0; i < 3; i++) f1_bodies.insert(first_object(0xfd4a39 + 4 * i));
			}
			if (f1_bodies.count(polygon)) {
				const uint32_t table = CAR_DIRECTORY + 16 + uint32_t(state->car_entry_bytes) * uint32_t(state->car - 1) + 16;
				const uint32_t row = machine.read32(table + 4);
				if (row >= 0x200000 && row <= 0x7ffff0 && machine.read32(row) && machine.read32(row) != polygon) {
					polygon = machine.read32(row);
					texture = machine.read32(row + 4);
					size = 0;
				}
			}
			return;
		}
		if (!state->player_model_rivals || car_record_index(owner) < 0 || owner == machine.read32(0x501320)) return;
		const auto descriptor_at = [&](uint32_t slot) {
			const uint32_t descriptor = machine.read32(slot);
			return descriptor >= 0x200000 && descriptor <= 0x2ffff8 ? descriptor : 0u;
		};
		// Livery 5 keeps its paint pens distinct from the chassis.
		for (int row = 1; row < 16; row++)
			for (const auto &[rival, player] : std::array<std::pair<uint32_t, uint32_t>, 3>{ {
				{ 0, 4 }, { 4, 4 }, { 12, 4 }
			} }) {
				const uint32_t from = descriptor_at(0xfcd395 + row * 32 + rival);
				if (!from || machine.read32(from) != polygon) continue;
				const auto &camera = machine.replay_camera_override();
				const uint32_t selected_model = camera && camera->owner == owner
					? (camera->cockpit ? 8u : 4u) : player;
				const uint32_t to = descriptor_at(0xfcd195 + 5 * 32 + selected_model);
				const uint32_t body = descriptor_at(0xfcd395 + row * 32 + 4);
				if (!to || !body) {
					fprintf(stderr, "VR rival paint: invalid body descriptor in row %d\n", row);
					std::abort();
				}
				const auto key = std::pair{body, to};
				auto found = rival_paint->cache.find(key);
				if (found == rival_paint->cache.end())
					found = rival_paint->cache.emplace(key,
						std::make_shared<const std::vector<uint32_t>>(map_rival_paint(machine, body, to))).first;
				polygon = machine.read32(to);
				texture = machine.read32(to + 4);
				size = 0;
				rival_paint->owner = owner;
				rival_paint->polygon = polygon;
				rival_paint->faces = found->second;
				return;
			}
	};
	callbacks.copro_result = [&machine, state](uint32_t pc, uint32_t value) {
		// The ghost (time trial part 2) never touches the player's car. FEB56D asks the TGP if each car is near the player
		// (R22, bit 31 of the answer at FEB5DB): only a near car gets the box test of a hit. FECF60 asks for the distance to
		// the car behind (R19, at FECF8B) for the slipstream. For the ghost the answers are "not near" and "far".
		if (state->ghost_on) {
			if (pc == GHOST_NEAR_TEST && machine.cpu().reg(22) == car_record(1)) return value & 0x7fffffffu;
			if (pc == GHOST_SLIPSTREAM_DISTANCE && machine.cpu().reg(19) == car_record(1)) return std::bit_cast<uint32_t>(1000.0f);
		}
		if ((state->cheats & PASS_THROUGH_RIVALS) && single_player_cheats_available(machine) &&
			pc == PLAYER_RIVAL_PROXIMITY_RESULT) {
			// vr-complete: any of the 40 car records (cars.h), not only the arcade's 16
			const auto active_car = [&machine](uint32_t address) {
				return car_record_index(address) >= 0 && (machine.read32(address) & 0x80000000);
			};
			const uint32_t player = machine.read32(0x501320);
			const uint32_t rival = machine.cpu().reg(22);
			if (machine.cpu().reg(19) == player && rival != player &&
				active_car(player) && active_car(rival))
				// The following ROM test treats the result's sign bit as a collision candidate.
				value &= 0x7fffffff;
		}
		// OPTION-B: FE901E, the tyre wear of the player's car in a Grand Prix (report 12.1). FE907C reads the TGP's product of the
		// wear count (+1C0) and its rate. The game adds 1 to it (at most 0.4) and stores the wear factor +1C2, which multiplies a
		// load term of the grip (FEB42D). On a course with no pit stop the product is 0, so the factor stays 1 (new tyres).
		// VR_TYRE_WEAR_ARCADE=1 (a study): the arcade's wear on each course.
		static const bool arcade_wear = getenv("VR_TYRE_WEAR_ARCADE") != nullptr;
		if (pc == TYRE_WEAR_PRODUCT && state->no_tyre_wear && !arcade_wear) return 0u;   // (0.0f)
		return std::bit_cast<uint32_t>(lod_distance(state->lod, pc, std::bit_cast<float>(value)));
	};
	callbacks.read32_watch = 0x5011b0;
	callbacks.read32_watch_end = 0x501adc;
	callbacks.read32_value = [&machine, state](uint32_t pc, uint32_t address, uint32_t value) {
		if (pc == 0xfe48dc && address == 0x501a2c) {
			const uint32_t player = machine.read32(0x501320);
			if (car_record_index(player) >= 0) {
				game::replay_sky_inputs inputs;
				for (int view = 0; view < 4; ++view) {
					const uint16_t yaw = view == 1
						? uint16_t(machine.read16(player + 0x4e) + machine.read16(player + 0x6e))
						: uint16_t(machine.read16(player + 0x2c) + machine.read16(player + 0x1b8));
					inputs.heading[view] = (yaw >> 5) & 0x3ff;
				}
				inputs.previous = state->replay_sky ? state->replay_sky->heading : inputs.heading;
				state->replay_sky = inputs;
			} else state->replay_sky.reset();
		}
		// The LIVE portrait has its own 150-unit reserve check, separate from scenery.
		// Full-detail cars can exhaust it and suppress the entire inset, but not its text.
		if (!state->lod && address == 0x5011b0 && pc == 0xff5e33) return 0x7fffffffu;
		// More detailed cars must not exhaust the arcade's submission budget.
		if (address == 0x5011b0 && (pc == 0xff848a || pc == 0xff84a2)) {
			if (!state->lod) return 0x7fffffffu;
			if (state->extended_draw_distance || machine.rear_view()) {
				const uint32_t caller = machine.read32(machine.cpu().reg(31));
				// Without one static matrix, no renderer-only track can be attached. Admit
				// only the first cell; later cells still use the arcade's remaining budget.
				if (pc == 0xff84a2 && caller == 0xff846f && state->scenery_pending)
					return 0x7fffffffu;
				if (caller == 0xffd72b || caller == 0xffacb3 || caller == 0xffb607 ||
					caller == 0xffd809 || caller == 0xffd85a || caller == 0xffd9e8 ||
					caller == 0xffda21 || caller == 0xffda67 || caller == 0xffdb49 ||
					caller == 0xffdb9a || caller == 0xffdbd5 || caller == 0xffb254 ||
					caller == 0xffb81c || caller == 0xffb859 || caller == 0xffc235 ||
					caller == 0xffc251 || caller == 0xffab97 || caller == 0xffb72c ||
					caller == 0xffddd4 || caller == 0xffddeb || caller == 0xffde6e ||
					caller == 0xffdedc || caller == 0xffdf42 || caller == 0xffd19c ||
					caller == 0xffc0a1 || caller == 0xffd5d3 || caller == 0xffd603 ||
					caller == 0xffcec9) return 0x7fffffffu;
			}
		}
		// An animated prop's visibility gate also controls its animation and collisions. Only
		// note the result: the renderer draws the culled props from their records.
		if (address >= 0x501aa0 && address <= 0x501adc)
			if (const animated_prop *prop = find_animated_prop(pc - 0xf);
				prop && address >= prop->mask && address < prop->mask + 32) {
				const uint32_t record = machine.cpu().reg(25);
				const uint32_t cell = machine.read16(record + 0x34);
				if (cell < 256 && address == prop->mask + cell / 32 * 4 && state->prop_gates.size() < 4096)
					state->prop_gates.emplace_back(record, (value >> (cell % 32)) & 1);
			}
		// FE48DC selects the panorama's full-turn column from the camera heading.
		if (machine.rear_view() && pc == 0xfe48dc && address == 0x501a2c)
			return value ^ 0x8000;
		return value;
	};
	// the floodlights of a night race with the ray tracer on (docs/STUDY-NIGHT.md, part 3)
	state->flood = std::make_shared<floodlights>();
	callbacks.world_lights = [&machine, flood = state->flood](std::vector<world_light> &out) {
		flood->near(machine, out);
	};
	callbacks.object = [&machine, state, rival_paint](uint32_t owner, uint32_t, uint32_t polygon, uint32_t size, const float *data) {
		object_effects effect = video_effects(machine, owner, polygon, data);
		if (polygon == ARCADE_SHADOW) add_car_lights(machine, *state, owner, effect);
		// The replay's cockpit view of the player's car hides its shadow, as the race's cockpit does. The hidden shadow
		// keeps its lights (model1::push_object), so the headlights light the road ahead.
		if (const auto &camera = machine.replay_camera_override(); camera && camera->cockpit &&
			machine.replay_camera_available() && owner && owner == machine.read32(0x501320) &&
			(!camera->owner || camera->owner == owner) && polygon == machine.read32(0x2e06a0))
			effect.hidden = true;
		if (state->player_model_rivals && owner && owner == rival_paint->owner && polygon == rival_paint->polygon) {
			effect.surface = [&machine, mapping = rival_paint->faces, surface = std::move(effect.surface)](
				int face, uint32_t flags, const std::array<float, 3> &normal, bool collect, surface_effects &result) {
				if (face >= 0 && size_t(face) < mapping->size() && (*mapping)[face] != UINT32_MAX)
					result.material = uint16_t((result.material & 0xfc00) |
						(machine.texture_word((*mapping)[face]) & 0x3ff));
				if (surface) surface(face, flags, normal, collect, result);
			};
		}
		// Full draws collidable props from saved poses throughout, not just outside the mask.
		// Arcade calls have a nonzero face limit; renderer-only copies walk to the terminator.
		if (state->extended_draw_distance && size && owner >= board_first(machine) && owner < board_limit(machine)) {
			const uint32_t handler = machine.read32(owner + 0xa);
			if (handler == 0xffcc7d || handler == 0xffd2d8 || handler == 0xffc380 || handler == 0xffacf0) {
				effect.hidden = true;
				return effect;
			}
		}
		const uint8_t phase = machine.work_ram()[0x1138];
		// A study aid (docs/ROADMAP.md, M7): VR_LOG_CAR_OBJECTS=1 prints each polygon object that a
		// car draws, one time for each camera, to find what each entry of a model record is for.
		static const bool log_cars = getenv("VR_LOG_CAR_OBJECTS") != nullptr;
		if (log_cars && (phase == 0x12 || phase == 0x14) && car_record_index(owner) >= 0) {
			static std::set<std::tuple<uint32_t, uint32_t, uint32_t>> seen;
			const uint32_t car = (owner - 0x400d00) / 0x280;
			const uint32_t view = machine.read8(0x501d02) & 3;   // (FF1482: the camera index)
			if (seen.insert({ view, car == (machine.read32(0x501320) - 0x400d00) / 0x280 ? 0u : 1u, polygon }).second)
				fprintf(stderr, "car objects: view %02x %s car %2u draws %06x\n", view,
					owner == machine.read32(0x501320) ? "player" : "other ", car, polygon);
		}
		// (Issue 4, item 2: a car of the directory keeps its models in phases 15 to 1E, the GOAL camera and the RESULT screen.
		// Its wheels and its shadow follow the same rule.)
		const bool car_phase = phase == 0x12 || phase == 0x14 || (phase >= 0x15 && phase <= 0x1e);
		if (!state->standalone_car_color || !car_phase || machine.read8(0x40dc8c)) return effect;
		// The ghost of a time trial with the arcade F-1 has the player's model pointers (ghost_frame): it also takes the
		// player's colour below (GitHub issue 5).
		const bool f1_ghost = state->time_trial_race && state->car <= 0 && owner == car_record(1);
		if (owner != machine.read32(0x501320) && !f1_ghost) {
			// Another driver's car from the directory has its wheels in its own model: the
			// arcade's wheel objects for the other cars are not drawn for it.
			// (the ghost of a time trial: the player's car for another driver, with any Other cars value; ghost_frame)
			const uint32_t rival = (state->rival_cars || state->time_trial_race) && car_record_index(owner) >= 0
				? rival_table(machine, *state, uint32_t(car_record_index(owner))) : 0;
			if (rival) {
				// Its shadow has the car's outline (issue 4, item 1), with the shadow's own colour. A pack with no outline: no shadow.
				if (polygon == ARCADE_SHADOW) {
					if (!car_shadow(machine, rival - CAR_RIVAL_POINTERS, effect)) effect.hidden = true;
					return effect;
				}
				for (const uint32_t wheel : { 0x129583u, 0x129ad5u, 0x12a027u, 0x12a579u })
					if (polygon == wheel) effect.hidden = true;
				// The stretch goal of batch 9: each other driver's car of the directory has its own paint (rival_livery).
				// Only the drawing changes: the colour pen of each face, after the colour table. The game's data stays.
				if (state->rival_liveries.empty()) {
					std::array<uint16_t, 1024> palette;
					for (uint32_t pen = 0; pen < 1024; pen++) palette[pen] = machine.read16(POLYGON_PALETTE + 2 * pen);
					for (int scheme = 0; scheme < RIVAL_LIVERIES; scheme++) state->rival_liveries.push_back(rival_livery(palette, scheme));
				}
				const uint32_t own = machine.read32(0x501320);
				// (in a time trial the only other car is the ghost: it keeps the paint of the player's car, GitHub issue 5)
				const int scheme = state->time_trial_race ? 0 : rival_livery_scheme(car_record_index(owner), car_record_index(own));
				if (scheme > 0) {
					const std::array<uint16_t, 1024> *pens = &state->rival_liveries[size_t(scheme)];
					effect.material = [pens](uint16_t material) {
						return material == 0xffff ? material : uint16_t((material & 0xfc00) | (*pens)[material & 0x3ff]);
					};
				}
			}
			return effect;
		}
		if (state->car > 0) {
			// A car of the pack's directory with no table of wheel places has its wheels in its
			// own model: the arcade's wheel objects, which the game's code puts where the arcade
			// car has them, are not drawn.
			const uint32_t entry = CAR_DIRECTORY + 16 + uint32_t(state->car_entry_bytes) * uint32_t(state->car - 1);
			if (!machine.read32(entry + 40))
				for (const uint32_t wheel : { 0x128794u, 0x128975u, 0x128b56u, 0x128d37u, 0x12a822u })
					if (polygon == wheel) effect.hidden = true;
			if (polygon == ARCADE_SHADOW && !effect.hidden) car_shadow(machine, entry, effect);   // (issue 4, item 1)
			// The cockpit view (camera 1; report 16 of docs/ROADMAP.md): for a car with no cockpit of its own, its camera
			// stands where the arcade F-1 has it. With such a car of the directory, the arcade's wheel objects (at the car's own wheel places) and the cockpit object that
			// the builder makes from the car's body stood large and dark in front of the driver. Both are not drawn there:
			// the view shows the road and the arcade's dashboard. VR_COCKPIT_HIDE (a study) gives other parts to hide: 1 the
			// wheel objects, 2 the body, 4 the cockpit object, 8 the damaged F-1 parts, 0 none (the view of before).
			static const int cockpit_hide = getenv("VR_COCKPIT_HIDE") ? atoi(getenv("VR_COCKPIT_HIDE")) : 13;
			// A car with its own cockpit (docs/STUDY-COCKPITS.md): its cockpit object is the driver's view model of the disc,
			// and the camera and the arcade's steering wheel stand at the car's places (set_cockpit_cells). The project
			// owner's answer of 2026-12-03: the arcade's steering wheel and hands stay. The arcade's backing and panel go:
			// the car's model has its own dashboard. The needle stays on the car's dial.
			float dy, dz;
			const bool own = own_cockpit(machine, *state, dy, dz);
			// (Not for a view from outside of a race in the cockpit view, the free camera or a replay: the car was not there.)
			const auto &replay = machine.replay_camera_override();
			const bool outside = machine.free_cam() || (replay && !(replay->cockpit && (!replay->owner || replay->owner == owner)));
			if (cockpit_hide && !outside && (machine.read8(0x501d02) & 3) == 1) {
				if (own)
					for (const uint32_t record : ARCADE_DASHBOARD)
						if (polygon == machine.read32(record)) effect.hidden = true;
				// (The wheel objects of a car with its own cockpit stay: the F-1 70'S shows its front wheels, as on the PS2, and
				// the body of a closed car covers its wheels. His report of 2026-12-03.)
				if ((cockpit_hide & 1) && !own)
					for (const uint32_t wheel : { 0x128794u, 0x128975u, 0x128b56u, 0x128d37u, 0x12a822u })
						if (polygon == wheel) effect.hidden = true;
				if ((cockpit_hide & 2) && polygon == machine.read32(machine.read32(entry + 16)))
					effect.hidden = true;
				// After a big crash the game moves the camera out of the car and back, and from the crash to the return it draws
				// the car's body (not the cockpit object). On the way back the camera passes through the body: a closed body (the
				// CLASSIC) made the view black for about 20 frames (the crash test of 2026-12-03). So the body is not drawn while the
				// camera is inside its box.
				// The car's wheel objects then go too (on this frame and the next: the order of the objects is not known).
				if (polygon == machine.read32(machine.read32(entry + 16)) && camera_inside_model(machine, polygon, data, 0.05f)) {
					effect.hidden = true;
					state->body_hidden_frame = machine.frame_number();
				}
				if (state->body_hidden_frame && machine.frame_number() - state->body_hidden_frame <= 1)
					for (const uint32_t wheel : { 0x128794u, 0x128975u, 0x128b56u, 0x128d37u, 0x12a822u })
						if (polygon == wheel) effect.hidden = true;
				if ((cockpit_hide & 4) && !own && polygon == machine.read32(machine.read32(entry + 16 + 8)))
					effect.hidden = true;
				// The damaged F-1 parts (his report of 2026-12-02: after a crash, a bent F-1 wing showed in the cockpit of
				// another car). In the cockpit view the game draws the F-1 body by the damage bits (+1AB): the list at
				// FD377A has a model record for each value of the bits, 0 the car with no damage. The objects of the
				// records 1 to 15 that are not in record 0 are the damaged parts: not drawn for a car of the directory.
				if (cockpit_hide & 8) {
					static std::set<uint32_t> damaged;
					if (damaged.empty()) {
						constexpr uint32_t DAMAGE_MODELS = 0xfd377a;
						const auto objects = [&](uint32_t record) {
							std::set<uint32_t> out;
							for (uint32_t r = 0; r < 64; r++) {
								const uint32_t poly = machine.read32(record + 16 * r);
								if (!poly || (poly & 0x800000)) break;
								out.insert(poly);
							}
							return out;
						};
						const auto intact = objects(machine.read32(DAMAGE_MODELS));
						for (uint32_t bits = 1; bits < 16; bits++)
							for (const uint32_t poly : objects(machine.read32(DAMAGE_MODELS + 4 * bits)))
								if (!intact.count(poly)) damaged.insert(poly);
						damaged.insert(0);   // (computed: not empty again)
					}
					if (damaged.count(polygon)) effect.hidden = true;
				}
			}
			return effect;
		}
		const uint32_t color = machine.read8(0x40dca2);
		if (!color) return effect;
		if (color >= 8) {
			fprintf(stderr, "VR: invalid standalone livery color %u\n", color);
			std::abort();
		}
		// Collision and recovery use standalone red models rather than the livery pointers.
		// Keep their geometry, but use the selected B0 body's paint material (texture slot 1).
		bool standalone = polygon == machine.read32(machine.read32(0xfcd395 + 4));
		for (int i = 0; !standalone && i < 16; i++)
			standalone = polygon == machine.read32(machine.read32(0xfd377a + i * 4));
		for (int i = 0; !standalone && i < 3; i++)
			standalone = polygon == machine.read32(machine.read32(0xfd4a39 + i * 4));
		if (!standalone) return effect;
		const uint32_t body = machine.read32(0xfcd195 + color * 32 + 16);
		const uint32_t texture = machine.read32(body + 4);
		const uint16_t paint = machine.texture_word(texture - 0x40000 + 1) & 0x3ff;
		effect.material = [paint](uint16_t material) {
			const uint16_t pen = material & 0x3ff;
			if (pen != 0x02 && pen != 0xee && pen != 0xf6) return material;
			return uint16_t((material & 0xfc00) | paint);
		};
		return effect;
	};
	callbacks.save_render_state = [state] {
		return std::vector<uint8_t>{uint8_t(state->extended_draw_distance), uint8_t(state->standalone_car_color)};
	};
	callbacks.load_render_state = [state](const std::vector<uint8_t> &saved) {
		if (saved.size() != 2 || saved[0] > 1 || saved[1] > 1) return false;
		state->extended_draw_distance = saved[0];
		state->standalone_car_color = saved[1];
		return true;
	};
	callbacks.sync_render_settings = [&machine, state](const model1 &source) {
		const auto source_state = std::dynamic_pointer_cast<gameplay_state>(source.game_state());
		if (!source_state) {
			fprintf(stderr, "VR replay: incompatible render settings source\n");
			return false;
		}
		const bool changed = state->player_model_rivals != source_state->player_model_rivals;
		state->player_model_rivals = source_state->player_model_rivals;
		// A scene restores the RAM, not the ROM bank, so a replay machine cannot read the line of the floodlights itself.
		if (state->flood && source_state->flood) state->flood->copy_from(*source_state->flood);
		const auto &camera = machine.replay_camera_override();
		if (!state->player_model_rivals && camera && camera->owner &&
			camera->owner != machine.read32(0x501320) && camera->cockpit)
			return cycle_replay_camera(machine) || changed;
		return changed;
	};
	callbacks.record_visibility = [&machine](uint32_t owner) {
		std::vector<game::record_visibility> records;
		if (owner < 0x400d00 || owner > 0x401e80 || (owner - 0x400d00) % 0x280)
			return records;
		const auto &ram = machine.work_ram();
		if (ram[0x1138] != 0x03 && ram[0x1138] != 0x14) return records;
		for (uint32_t car = 0x400d00; car <= 0x401e80; car += 0x280) {
			if (!(machine.read32(car) & 0x80000000)) continue;
			const uint32_t cell = machine.read16(car + 0x34);
			if (cell >= 256) {
				fprintf(stderr, "VR car visibility: invalid course cell %u for record %06x\n", cell, car);
				std::abort();
			}
			game::record_visibility result{};
			result.owner = car;
			for (int i = 0; i < 3; i++) {
				const uint32_t bits = machine.read32(car + 0x1e + i * 4);
				memcpy(&result.position[i], &bits, sizeof bits);
				if (!std::isfinite(result.position[i])) {
					fprintf(stderr, "VR car visibility: non-finite position for record %06x\n", car);
					std::abort();
				}
			}
			result.culled = !(machine.read32(0x501ac0 + (cell / 32) * 4) & (1u << (cell % 32)));
			records.push_back(result);
		}
		return records;
	};
	callbacks.wide_scene = [&machine](uint32_t camera, bool) {
		if (machine.work_ram()[0x1138] == 0x0e) return false;
		// LIVE uses a different camera record for the same painted course-selection screen.
		if (machine.read8(0x40dc8c) == 3 && machine.work_ram()[0x1138] == 0x10) return false;
		return camera != 0 && camera != TRACK_SELECT_CAMERA;
	};
	// The linked entry screen's beach is a fixed-width photograph, not a repeating panorama.
	callbacks.extend_backdrops = [&machine] { return machine.work_ram()[0x1138] != 0x0e; };
	callbacks.layer_sides = [&machine](int layer, uint32_t *pixels, int width, int height, int ext) {
		if (layer != 4 || machine.tile_word(0x5002) || machine.tile_word(0x5006)) return false;
		// Selection screens paint a 64x32 brick repeat, but the hidden map columns contain
		// edge tiles and a blue block. Recognize an unobscured repeat below the course maps.
		static constexpr uint16_t bricks[4][8] = {
			{ 0x3781, 0x3782, 0x3783, 0x3784, 0x3785, 0x3784, 0x3785, 0x3780 },
			{ 0x3787, 0x3787, 0x3788, 0x3785, 0x3784, 0x3785, 0x3784, 0x3786 },
			{ 0x3785, 0x3784, 0x3785, 0x3789, 0x378a, 0x378b, 0x378c, 0x3784 },
			{ 0x3784, 0x3785, 0x3784, 0x378d, 0x378e, 0x378e, 0x378f, 0x3785 },
		};
		for (int y = 0; y < 4; y++)
			for (int x = 0; x < 8; x++)
				if (machine.tile_word(0x2000 + (24 + y) * 64 + x) != bricks[y][x]) return false;
		for (int y = 0; y < height; y++) {
			const uint32_t *source = pixels + (192 + (y & 31)) * width + ext;
			uint32_t *row = pixels + y * width;
			for (int x = 0; x < ext; x++) row[x] = source[(x - ext) & 63];
			for (int x = ext + model1::SCREEN_W; x < width; x++) row[x] = source[(x - ext) & 63];
		}
		return true;
	};
	return callbacks;
}

void set_extended_draw_distance(model1 &machine, bool extended)
{
	auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	state->extended_draw_distance = extended;
	state->scenery_pending = false;
	state->gated_props.clear();
}

// The car directory (extended/vrtools/arcade/cars.py): "VRXCARS1", the count, then for each car its
// name (16 bytes), the five model pointers of the game's car table, and the address of its row.
constexpr char CAR_MAGIC[] = "VRXCARS1";

int pack_car_entry_bytes(const std::vector<uint8_t> &maincpu)
{
	if (maincpu.size() < CAR_DIRECTORY + 16 || std::memcmp(maincpu.data() + CAR_DIRECTORY, CAR_MAGIC, 8)) return int(CAR_OLD_ENTRY_BYTES);
	const uint32_t bytes = maincpu[CAR_DIRECTORY + 12] | maincpu[CAR_DIRECTORY + 13] << 8;
	return bytes >= CAR_OLD_ENTRY_BYTES && bytes <= 256 ? int(bytes) : int(CAR_OLD_ENTRY_BYTES);
}

std::vector<std::string> pack_cars(const std::vector<uint8_t> &maincpu)
{
	std::vector<std::string> names;
	if (maincpu.size() < CAR_DIRECTORY + 16 || std::memcmp(maincpu.data() + CAR_DIRECTORY, CAR_MAGIC, 8)) return names;
	const uint32_t count = maincpu[CAR_DIRECTORY + 8] | maincpu[CAR_DIRECTORY + 9] << 8;
	const uint32_t entry_bytes = uint32_t(pack_car_entry_bytes(maincpu));
	for (uint32_t k = 0; k < count && k < 16 && CAR_DIRECTORY + 16 + entry_bytes * (k + 1) <= maincpu.size(); k++) {
		const char *name = reinterpret_cast<const char *>(maincpu.data() + CAR_DIRECTORY + 16 + entry_bytes * k);
		names.emplace_back(name, strnlen(name, 16));
	}
	return names;
}

void set_rival_cars(model1 &machine, int mode)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->rival_cars = mode;
}

float player_car_speed_share(model1 &machine)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	if (!state || !state->cars || state->car <= 0 || state->car > state->cars) return 1.0f;
	const uint32_t entry = CAR_DIRECTORY + 16 + uint32_t(state->car_entry_bytes) * uint32_t(state->car - 1);
	const uint32_t handling = machine.read32(entry + CAR_HANDLING);
	if (!handling) return 1.0f;
	const uint32_t own_bits = machine.read32(handling + HANDLING_OFFSETS[2] + 24), arcade_bits = machine.read32(ARCADE_HANDLING[2] + 24);
	float own_gear, arcade_gear;
	memcpy(&own_gear, &own_bits, sizeof own_gear);
	memcpy(&arcade_gear, &arcade_bits, sizeof arcade_gear);
	const float share = own_gear > 0 ? arcade_gear / own_gear : 1.0f;
	return std::isfinite(share) ? std::clamp(share, 0.3f, 1.5f) : 1.0f;
}

// The schemes of rival_livery: the colour of the paint and the colour of the white parts, each at the full brightness of
// the source pen (0, 0, 0: no change). The arcade gives its 15 other F-1 cars 7 schemes, two cars for each (docs/ROADMAP.md,
// batch 9). These are 15 schemes, one for each other car. The colours are near to the arcade's own schemes (red, blue,
// yellow, green, white, dark blue).
namespace {
struct livery_scheme { std::array<float, 3> paint, white; };
constexpr std::array<livery_scheme, RIVAL_LIVERIES> LIVERY_SCHEMES{ {
	{ { 0, 0, 0 }, { 0, 0, 0 } },              // the car's own paint
	{ { 0, 0, 255 }, { 0, 0, 0 } },            // blue
	{ { 255, 255, 0 }, { 0, 0, 0 } },          // yellow
	{ { 0, 255, 0 }, { 0, 0, 0 } },            // green
	{ { 255, 255, 255 }, { 255, 0, 0 } },      // white with red parts
	{ { 255, 115, 0 }, { 0, 0, 0 } },          // orange
	{ { 100, 165, 255 }, { 0, 0, 0 } },        // light blue
	{ { 255, 90, 165 }, { 0, 0, 0 } },         // pink
	{ { 70, 70, 70 }, { 255, 255, 0 } },       // black with yellow parts
	{ { 0, 0, 255 }, { 255, 255, 0 } },        // blue with yellow parts
	{ { 170, 0, 255 }, { 0, 0, 0 } },          // purple
	{ { 255, 255, 255 }, { 0, 0, 255 } },      // white with blue parts
	{ { 0, 255, 0 }, { 255, 255, 0 } },        // green with yellow parts
	{ { 0, 255, 255 }, { 0, 0, 0 } },          // cyan
	{ { 255, 255, 255 }, { 0, 200, 0 } },      // white with green parts
	{ { 0, 0, 110 }, { 0, 0, 0 } },            // dark blue
} };
}

std::array<uint16_t, 1024> rival_livery(const std::array<uint16_t, 1024> &palette, int scheme)
{
	std::array<uint16_t, 1024> out;
	for (int pen = 0; pen < 1024; pen++) out[size_t(pen)] = uint16_t(pen);
	if (scheme <= 0 || scheme >= RIVAL_LIVERIES) return out;
	const auto rgb = [&](int pen) {
		const uint16_t w = palette[size_t(pen)];
		return std::array<float, 3>{ float((w & 31) << 3), float((w >> 5 & 31) << 3), float((w >> 10 & 31) << 3) };
	};
	const auto nearest = [&](const std::array<float, 3> &want) {
		int best = 0;
		float best_distance = 1e30f;
		for (int pen = 0; pen < 1024; pen++) {
			const auto c = rgb(pen);
			const float d = (c[0] - want[0]) * (c[0] - want[0]) + (c[1] - want[1]) * (c[1] - want[1]) + (c[2] - want[2]) * (c[2] - want[2]);
			if (d < best_distance) best_distance = d, best = pen;
		}
		return uint16_t(best);
	};
	const livery_scheme &s = LIVERY_SCHEMES[size_t(scheme)];
	for (int pen = 0; pen < 1024; pen++) {
		const auto c = rgb(pen);
		const float high = std::max({ c[0], c[1], c[2] }), low = std::min({ c[0], c[1], c[2] });
		const float value = high / 248.0f, saturation = high > 0 ? (high - low) / high : 0.0f;
		// The paint: a red (the hue at most about 25 degrees from red) that is not near to black. The cars of the directory
		// are red (the PS2, Saturn and 32X cars), some with yellow or white parts.
		const bool red = saturation >= 0.5f && value >= 0.1f && c[0] == high && std::max(c[1], c[2]) - low <= 0.45f * (high - low);
		const bool white = saturation < 0.12f && value >= 0.8f;
		const std::array<float, 3> &target = red ? s.paint : s.white;
		if ((!red && !white) || (target[0] == 0 && target[1] == 0 && target[2] == 0)) continue;
		out[size_t(pen)] = nearest({ target[0] * value, target[1] * value, target[2] * value });
	}
	return out;
}

int rival_livery_scheme(int k, int player)
{
	if (k == player) return 0;
	// (the player's car has the car's own paint: the car in record 0 takes the scheme of the player's record)
	return k == 0 && player > 0 && player < RIVAL_LIVERIES ? player : k & (RIVAL_LIVERIES - 1);
}

void set_race_rules(model1 &machine, int clock, int laps)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	state->race_clock = std::clamp(clock, 0, 2);
	state->race_laps = laps >= 1 && laps <= 99 ? laps : 0;
}

void set_car_count(model1 &machine, int count)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->car_count = std::clamp(count, ARCADE_CARS, MOST_CARS);
}

void set_test_car_count(model1 &machine, int count)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->car_count = std::clamp(count, 1, MOST_CARS);
}

// (A machine with a short program ROM, as in model1_video_test, has no count at FD26E0.)
bool has_room_for_cars(model1 &machine)
{
	return machine.program_rom().size() >= 0xfd26e4 && machine.read32(0xfd26e0) == 221;
}

void set_time_trial(model1 &machine, bool on)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->time_trial = on;
}

void set_ghost(model1 &machine, ghost_lap lap)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	state->ghost = std::move(lap);
	state->ghost_on = false;
}

void set_ghost_shown(model1 &machine, bool shown)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->ghost_shown = shown;
}

bool time_trial_ghost(model1 &machine, uint32_t record)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	return state && state->ghost_on && record == car_record(1);
}

bool take_new_ghost(model1 &machine, ghost_lap &lap)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	if (state->ghost_new.poses.empty()) return false;
	lap = std::move(state->ghost_new);
	state->ghost_new = ghost_lap{};
	return true;
}

void set_car(model1 &machine, int car)
{
	const auto state = std::static_pointer_cast<gameplay_state>(machine.game_state());
	const int count = int(pack_cars(machine.program_rom()).size());
	state->cars = count;
	state->car = car >= 1 && car <= count ? car : 0;
}

void set_lod(model1 &machine, bool enabled)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->lod = enabled;
}

void set_player_model_rivals(model1 &machine, bool enabled)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->player_model_rivals = enabled;
}

float lod_distance(bool enabled, uint32_t caller, float distance)
{
	// Only the two render-only car detail tests, never collision/proximity queries.
	if (!enabled && (caller == 0xfefbf5 || caller == 0xff0d3b)) return -1.0f;
	return distance;
}

uint32_t animated_prop_gate(uint32_t handler)
{
	return find_animated_prop(handler) ? handler + 0xf : 0;
}

uint32_t animated_prop_mask(uint32_t handler)
{
	const animated_prop *prop = find_animated_prop(handler);
	return prop ? prop->mask : 0;
}

// Each case follows its handler's drawing path after the gate, and changes nothing. It gives the
// pose that the handler drew last, so a culled copy keeps the last pose and does not jump. Where
// the handler steps its animation before it draws, the record holds the drawn value. Where it
// steps after it draws, the drawn value is one step before the record's.
std::vector<render_object> animated_prop_objects(model1 &machine, uint32_t record)
{
	std::vector<render_object> objects;
	const uint32_t handler = machine.read32(record + 0xa);
	auto field16 = [&](uint32_t offset) { return machine.read16(record + offset); };
	auto angle = [&](uint32_t offset) { return int16_t(field16(offset)); };
	auto number = [&](uint32_t offset) { return std::bit_cast<float>(machine.read32(record + offset)); };
	auto origin = [&] {
		tgp_matrix m;
		m.translate(number(0x1e), number(0x22), number(0x26));
		m.rotate_y(angle(0x2c));
		return m;
	};
	auto fixed_origin = [&](uint32_t table) {
		tgp_matrix m;
		m.translate(rom_float(machine, table), rom_float(machine, table + 4), rom_float(machine, table + 8));
		m.rotate_y(angle(0x2c));
		return m;
	};
	auto draw = [&](const tgp_matrix &m, uint32_t list, int part) {
		const uint32_t polygon = rom_word(machine, list, 12);
		if (!polygon || polygon >= machine.polygon_rom().size() / 4) {
			fprintf(stderr, "VR draw distance: invalid polygon %08x for animated record %06x\n", polygon, record);
			std::abort();
		}
		objects.push_back({ rom_word(machine, list + 4, 4), polygon, 0, record, m.transform(),
			1, {}, (uint64_t(record) << 2) | uint64_t(part) });
	};
	auto frame = [&](uint32_t mask, bool step_after) {
		// The list table at 18 holds one model for each animation frame.
		const uint16_t count = uint16_t(field16(0x1c) - (step_after ? 1 : 0));
		return rom_word(machine, machine.read32(record + 0x18) + (count & mask) * 4, 4);
	};
	switch (handler) {
	case 0xffaab5:   // light pole (FFAB69)
	case 0xffabd1:   // prop with a pass-by sound (FFAC85)
	case 0xffb66a:   // building beside the windmill (FFB6FE)
		draw(origin(), machine.read32(record + 0x18), 0);
		break;
	case 0xffb0dc:   // banner (FFB214): frame 1C, stepped after the draw
		draw(origin(), frame(0x1f, true), 0);
		// Its arcade draw uses the camera-facing light, not the static scenery's light.
		objects.back().light = std::array<float, 3>{0, 0, 1};
		break;
	case 0xffb56f:   // Expert roadside advertisement (FFB5D0)
		draw(origin(), machine.read32(record + 0x18), 0);
		break;
	case 0xffb75a: {   // windmill (FFB7EE): blades turn by 200 before the draw
		tgp_matrix m = origin();
		draw(m, machine.read32(record + 0x18), 0);
		m.translate(0, std::bit_cast<float>(0x4138a3d7u), std::bit_cast<float>(0xc08e147bu));
		m.rotate_z(int16_t(field16(0x2e)));
		draw(m, 0x2e00e0, 1);
		break;
	}
	case 0xffbf6c: {   // ten sailboats (FFBF86): the fleet turns and bobs before the draw
		const uint16_t heading = field16(0x2c);
		uint32_t wave = field16(0x1c) & 0xff;
		const uint32_t models = machine.read32(record + 0x18);
		for (int i = 0; i < 10; i++, wave += 0x19) {
			tgp_matrix m;
			const uint32_t place = 0xffc0b6 + uint32_t(i) * 12;
			m.translate(rom_float(machine, place), rom_float(machine, place + 4), rom_float(machine, place + 8));
			m.rotate_y(int16_t(heading + i * 0x1999));
			const uint16_t height = uint16_t(rom_word(machine, 0xfd9bc3 + wave * 2, 2));
			m.translate(0, std::bit_cast<float>(0xba449ba6u) * float(height), rom_float(machine, 0xffc156 + uint32_t(i) * 4));
			m.rotate_y(0x4000);
			const uint16_t roll = uint16_t(height - 0x300);
			m.rotate_x(int16_t(roll));
			m.rotate_z(int16_t(roll << 1));
			draw(m, rom_word(machine, models + uint32_t(i) * 4, 4), i);
		}
		break;
	}
	case 0xffc1a3: {   // flag (FFC204): pole, then cloth frame 1C, stepped after the draw
		const tgp_matrix m = origin();
		draw(m, 0x2e01c0, 0);
		draw(m, frame(0x1f, true), 1);
		break;
	}
	case 0xffd0d3: {   // arrow board (FFD134)
		tgp_matrix m = origin();
		m.rotate_x(angle(0x2a));
		m.rotate_z(angle(0x2e));
		m.scale(2);
		draw(m, machine.read32(record + 0x18), 0);
		objects.back().light = std::array<float, 3>{0, 0, 1};
		break;
	}
	case 0xffd635:   // roller coaster (FFD703)
		draw(fixed_origin(0xffd73a), machine.read32(record + 0x18), 0);
		break;
	case 0xffd76b: {   // ride (FFD7D7): its arm swings from a table, stepped before the draw
		tgp_matrix m = fixed_origin(0xffd8e3);
		draw(m, machine.read32(record + 0x18), 0);
		m.translate(0, std::bit_cast<float>(0x41d40000u), 0);
		const uint16_t step = field16(0x1c);
		int16_t swing = int16_t(rom_word(machine, 0xffd863 + (step & 0x3f) * 2, 2));
		if (step & 0x40) swing = int16_t(-swing);
		m.rotate_z(swing);
		draw(m, 0x2e0110, 1);
		break;
	}
	case 0xffd919: {   // wheel (FFD985): turns by 80 before the draw
		const tgp_matrix base = fixed_origin(0xffda78);
		tgp_matrix m = base;
		m.translate(0, 0, -0.5f);
		draw(m, 0x2e0130, 0);
		m = base;
		m.translate(0, std::bit_cast<float>(0x4230cccdu), -1);
		draw(m, 0x2e0140, 1);
		m = base;
		m.translate(0, std::bit_cast<float>(0x4230cccdu), 2);
		m.rotate_z(int16_t(field16(0x2e)));
		draw(m, 0x2e0150, 2);
		break;
	}
	case 0xffdaab: {   // ride (FFDB17): swings by 40 before the draw
		tgp_matrix m = fixed_origin(0xffdbde);
		draw(m, machine.read32(record + 0x18), 0);
		const uint16_t swing = field16(0x2a);
		int16_t tilt = int16_t(0x3fff - (swing >> 1));
		if (tilt < 0) tilt = int16_t(-tilt);
		m.translate(0, 4, std::bit_cast<float>(0xc04147aeu));
		m.rotate_x(tilt);
		draw(m, 0x2e0170, 1);
		m.translate(0, std::bit_cast<float>(0xbf666666u), std::bit_cast<float>(0x413051ecu));
		m.rotate_y(int16_t(swing << 4));
		draw(m, 0x2e0180, 2);
		break;
	}
	case 0xffdc3e: {   // tall palm (FFDD63): sway frame 1C, stepped after the draw
		const tgp_matrix base = origin();
		const uint32_t list = frame(0x7f, true);
		if (!(machine.read8(record + 0x36) & 2)) {
			draw(base, list, 0);
			break;
		}
		// A struck palm (FFDDA5) shakes from a table and drops its fronds (FFDDF4).
		tgp_matrix m = base;
		if (const uint8_t shake = machine.read8(record + 0x38))
			m.rotate_x(int16_t(rom_word(machine, 0xfd9061 + uint32_t(shake) * 2, 2)));
		draw(m, list, 0);
		const uint32_t fall = machine.read8(record + 0x37);
		const uint32_t lift = 0xfd90a1 + fall * 4, reach = 0xfd9261 + fall * 4, tip = 0xfd9421 + fall * 2;
		tgp_matrix crown = base;
		crown.translate(0, 0, 1.5f);
		for (int i = 0; i < 3; i++) {
			tgp_matrix frond = crown;
			frond.rotate_y(int16_t(std::array<uint16_t, 3>{ 0x93ff, 0x47ff, 0xbc01 }[i]));
			frond.translate(0, rom_float(machine, lift + 0x10 * (i + 1)), rom_float(machine, reach + 0x10 * (i + 1)));
			frond.rotate_x(int16_t(rom_word(machine, tip + 8 * (i + 1), 2)));
			if (i) frond.scale(0.75f);
			draw(frond, 0x2e04e0, 1 + i);
		}
		break;
	}
	}
	if (handler == 0xffdc3e) {
		const uint32_t view = machine.read32(record + 0xe);
		if (view < 0x500000 || view > 0x53ffe4) {
			fprintf(stderr, "VR draw distance: invalid palm view %08x for record %06x\n", view, record);
			std::abort();
		}
		const std::array<float, 3> light{
			std::bit_cast<float>(machine.read32(view + 0x10)),
			std::bit_cast<float>(machine.read32(view + 0x14)),
			std::bit_cast<float>(machine.read32(view + 0x18))
		};
		const glm::vec3 direction(light[0], light[1], light[2]);
		if (!std::all_of(light.begin(), light.end(), [](float v) { return std::isfinite(v); }) ||
			!std::isfinite(glm::dot(direction, direction)) || glm::dot(direction, direction) == 0) {
			fprintf(stderr, "VR draw distance: invalid palm light for record %06x\n", record);
			std::abort();
		}
		for (auto &object : objects) object.light = light;
	}
	return objects;
}

namespace {
struct setting_field { int byte, count; };
constexpr std::array<setting_field, 4> setting_fields{ {
	{ 0x22, 8 }, { 0x23, 2 }, { 0x21, 4 }, { 0x20, 4 }
} };

const setting_field *field_for(machine_setting setting)
{
	const auto index = size_t(setting);
	if (index < setting_fields.size()) return &setting_fields[index];
	fprintf(stderr, "VR: invalid machine setting %zu\n", index);
	return nullptr;
}
}

int machine_setting_value(model1 &machine, machine_setting setting)
{
	const auto *field = field_for(setting);
	if (!field) return -1;
	int value = -1;
	edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int shift = field->byte % 2 ? 0 : 8;
		const int stored = (e[field->byte / 2] >> shift) & 0xff;
		if (stored < field->count) value = stored;
		else fprintf(stderr, "VR: invalid machine setting at EEPROM byte %02x: %d\n", field->byte, stored);
		return false;
	});
	return value;
}

bool set_machine_setting(model1 &machine, machine_setting setting, int value)
{
	const auto *field = field_for(setting);
	if (!field) return false;
	if (value < 0 || value >= field->count) {
		fprintf(stderr, "VR: invalid value %d for machine setting %zu\n", value, size_t(setting));
		return false;
	}
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int shift = field->byte % 2 ? 0 : 8;
		auto &word = e[field->byte / 2];
		const uint16_t updated = uint16_t((word & ~(0xff << shift)) | (value << shift));
		if (word == updated) return false;
		word = updated;
		return true;
	});
}

bool set_link_player(model1 &machine, int player)
{
	if (player < 1 || player > 2) {
		fprintf(stderr, "VR: link player must be 1 (master) or 2 (slave)\n");
		return false;
	}
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const uint16_t value = uint16_t((e[6] & 0x00ff) | (player << 8));
		if (e[6] == value) return false;
		e[6] = value;
		return true;
	});
}

bool set_live_monitor(model1 &machine)
{
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const uint16_t value = uint16_t((e[6] & 0x00ff) | 0x0300);
		if (e[6] == value) return false;
		e[6] = value;
		return true;
	});
}

bool set_standalone(model1 &machine)
{
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		if (!(e[6] & 0xff00)) return false;
		e[6] &= 0x00ff;
		return true;
	});
}

bool in_attract_mode(model1 &machine)
{
	const auto phase = machine.work_ram()[0x1138];
	// The mode byte also reaches the test-menu value during attract; the test dispatcher owns DF00.
	return machine.past_boot() && machine.nvram()[0xdf00] != 0xff && (phase == 0x03 || phase == 0x07);
}

// In the 32X ROM each car starts straight across the yellow lines (heading 0). The arcade game turns a car along the racing line:
// 4.2 degrees on Sand Park (GitHub issue 12).
void set_straight_starts(model1 &machine, const std::vector<std::string> &courses)
{
	const auto state = std::dynamic_pointer_cast<gameplay_state>(machine.game_state());
	if (!state) return;
	for (size_t k = 0; k < state->straight_start.size(); k++)
		state->straight_start[k] = k < courses.size() && (courses[k] == "HIGHLAND" || courses[k] == "SAND PARK");
}

// After a hit the game turns the car for 16 steps (32 frames, the byte +124), and in that time it does not test the walls (FEBDBE).
// At high speed the car goes through the wall strip in less time: on Highland it stood on the river, and on Sand Park in the
// building. With all four wheels on a wall (0x20) or on no ground (1), the game has its own way to put the car back on the road
// (FEBF4A). This ends the turn, so that the game does that in its next step. The arcade's courses keep the arcade's rule.
bool keep_inside_walls(model1 &machine)
{
	constexpr uint32_t COURSE = 0x501940, PLAYER = 0x501320, TURNING = 0x124, WHEELS = 0x142;
	if (machine.work_ram()[0x1138] != 0x14 || machine.read8(COURSE) < 3) return false;
	const uint32_t player = machine.read32(PLAYER);
	if (car_record_index(player) < 0 || !machine.read8(player + TURNING)) return false;
	uint32_t ground = 0x21;
	for (uint32_t wheel = 0; wheel < 4; wheel++) ground &= machine.read8(player + WHEELS + 2 * wheel);
	if (!ground) return false;
	machine.write8(player + TURNING, 0);
	return true;
}

// The test menu is open. (The mode byte 503002 is not a safe sign: in a game it can also have the test menu's value, 18, on
// the course screen. Then the cursor and the course choice of the menu did nothing. Found 2026-12-30.)
bool in_test_menu(model1 &machine) { return machine.nvram()[0xdf00] == 0xff; }

bool in_course_selection(model1 &machine)
{
	return machine.past_boot() && !in_test_menu(machine) &&
		machine.work_ram()[0x1138] == 0x10 && machine.camera() == 0x502150;
}

bool in_course_wheel(model1 &machine)
{
	// the sub-screen byte of the select phase (course_chooser::frame): 0 the course wheel, 1 the direction, 3 the weather
	return in_course_selection(machine) && machine.read8(0x502295) == 0;
}

// OPTION-B: the course select FC26C8..FC28A7 and the builder's two screens. A C++ course select
// would take the menu's choice at once; here the host plays the screens with the wheel and pedal.
// The builder's RAM (extended/vrtools/arcade/dirscreen.py, weather/screen.py): 502295 is the
// screens' phase (0 the course wheel, 1 the direction being chosen, 3 the weather being chosen).
void course_chooser::frame(model1 &machine)
{
	if (machine.frame_number() == m_frame) return;
	m_frame = machine.frame_number();
	m_wheel = m_accelerator = -1;
	screen now = screen::none;
	const bool standalone = machine.read8(0x40dc8c) == 0;   // (a linked cabinet has the arcade's own select)
	if (m_entries >= 3 && standalone && machine.past_boot() && !in_test_menu(machine) && machine.work_ram()[0x1138] == 0x10) {
		const uint8_t phase = machine.read8(0x502295);
		now = phase == 1 ? screen::direction : phase == 3 ? screen::weather :
			phase == 0 && machine.camera() == 0x502150 ? screen::course : screen::none;
	}
	if (now != m_screen) { m_screen = now; m_age = 0; m_trim = m_moved = m_stable = 0; } else m_age++;
	// The wheel is held where the choice is, and the accelerator pressed once the game has read it.
	// A choice on the right (reverse, rain) counts only after the wheel was at the centre while the
	// screen was up: measured on a v0.5 pack, 12 frames at the centre are too few and 30 are enough.
	constexpr int CENTRE_FRAMES = 30, PRESS_AFTER = 90, COURSE_PRESS_AFTER = 36, IDLE = 0x30, PRESSED = 0xff;
	// the ten-entry wheel's band centres (extended/vrtools/arcade/select.py); a shorter wheel has the middle ones
	constexpr std::array<int, 10> WHEEL{ 61, 76, 91, 106, 120, 135, 150, 165, 180, 195 };
	int answer = -1;
	if (m_screen == screen::course && m_choice.course >= 0 && m_choice.course < m_entries) {
		if (m_entries > 10) {
			// A longer wheel (docs/ROADMAP.md, M6b) has equal bands over the same travel (select.py,
			// wheel_values), and narrower ones: the value its formula gives is one band off for some
			// entries (measured on the 13-entry pack). So the wheel starts there and is then moved
			// until the game shows the entry asked for (0x501940), and one step more, away from the
			// band's edge. The accelerator waits until the entry has been the right one for a while.
			const int shown = machine.read8(0x501940);
			if (shown == m_choice.course) {
				if (m_moved) { m_trim += 2 * m_moved; m_moved = 0; }
				m_stable++;
			} else {
				m_stable = 0;
				if (m_age % 4 == 3) { m_moved = shown < m_choice.course ? 1 : -1; m_trim += 2 * m_moved; }
			}
			m_wheel = std::clamp(int(std::lround(128.0 + (-128.0 + 256.0 * (m_choice.course + 0.5) / m_entries) / 1.72)) + m_trim, 54, 202);
			if (m_stable < 20) m_age = std::min(m_age, COURSE_PRESS_AFTER - 1);   // (the press below waits)
		} else if (m_entries == 3) {
			// the arcade set (his word of 2026-12-01: the championship from the start): the arcade's own course screen,
			// Beginner at the centre, Medium and Expert to the right (FC26C8, menu_steering::course)
			constexpr std::array<int, 3> ARCADE{ 128, 168, 190 };
			m_wheel = ARCADE[size_t(m_choice.course)];
		} else m_wheel = WHEEL[size_t(m_choice.course + (10 - m_entries) / 2)];
		answer = 0;
	} else if (m_screen == screen::direction && m_choice.direction >= 0) answer = m_choice.direction;
	else if (m_screen == screen::weather && m_choice.weather >= 0) answer = m_choice.weather;
	if (answer < 0) return;
	if (m_screen != screen::course) m_wheel = answer && m_age >= CENTRE_FRAMES ? 200 : 128;
	m_accelerator = m_age >= (m_screen == screen::course ? COURSE_PRESS_AFTER : PRESS_AFTER) ? PRESSED : IDLE;
}

namespace {
constexpr std::array<int, game::replay_camera_rig::VIEW_COUNT> next_replay_view{3, 0, 1, 4, 5, 2};

bool replay_cockpit_available(model1 &machine, uint32_t owner)
{
	if (!owner || owner == machine.read32(0x501320)) return true;
	const auto state = std::dynamic_pointer_cast<gameplay_state>(machine.game_state());
	if (!state) {
		fprintf(stderr, "VR replay camera: missing gameplay state\n");
		return false;
	}
	return state->player_model_rivals;
}

model1::replay_camera replay_view(int view, uint32_t owner)
{
	model1::replay_camera selected;
	selected.view = view;
	selected.cockpit = view == 1;
	selected.owner = owner;
	selected.native_view = true;
	return selected;
}
}

bool initialize_replay_camera(model1 &machine)
{
	const int view = machine.read8(0x501d02) & 3;
	if (const auto state = std::dynamic_pointer_cast<gameplay_state>(machine.game_state())) {
		state->replay_game_view = view;
		state->replay_live_view = 5;
	}
	return machine.set_replay_camera(replay_view(view, 0));
}

bool cycle_replay_camera(model1 &machine)
{
	const auto &camera = machine.replay_camera_override();
	const int current = camera ? camera->view : machine.read8(0x501d02) & 3;
	if (current < 0 || current >= game::replay_camera_rig::VIEW_COUNT) {
		fprintf(stderr, "VR replay camera: invalid view index %d\n", current);
		return false;
	}
	int view = next_replay_view[current];
	const uint32_t owner = camera ? camera->owner : 0;
	if (view == 1 && !replay_cockpit_available(machine, owner)) view = next_replay_view[view];
	return machine.set_replay_camera(replay_view(view, owner));
}

namespace {
std::optional<int> current_replay_view(model1 &machine)
{
	const auto &camera = machine.replay_camera_override();
	const int view = camera ? camera->view : machine.read8(0x501d02) & 3;
	if (view < 0 || view >= game::replay_camera_rig::VIEW_COUNT) {
		fprintf(stderr, "VR replay camera: invalid view index %d\n", view);
		return std::nullopt;
	}
	return view;
}
}

bool toggle_replay_live_camera(model1 &machine)
{
	const auto state = std::dynamic_pointer_cast<gameplay_state>(machine.game_state());
	const auto current = current_replay_view(machine);
	if (!state || !current) {
		if (!state) fprintf(stderr, "VR replay camera: missing gameplay state\n");
		return false;
	}
	const auto &camera = machine.replay_camera_override();
	const uint32_t owner = camera ? camera->owner : 0;
	int view;
	if (*current < 4) {
		state->replay_game_view = *current;
		view = state->replay_live_view;
	} else {
		state->replay_live_view = *current;
		view = state->replay_game_view;
		if (view == 1 && !replay_cockpit_available(machine, owner)) view = 0;
	}
	return machine.set_replay_camera(replay_view(view, owner));
}

bool cycle_replay_vr_view(model1 &machine)
{
	// The V.R. button's order on the game screen: 0 -> 3 -> 2 -> 1 (cockpit) -> 0.
	constexpr std::array<int, 4> next_game_view{3, 0, 1, 2};
	const auto current = current_replay_view(machine);
	if (!current) return false;
	const auto &camera = machine.replay_camera_override();
	const uint32_t owner = camera ? camera->owner : 0;
	int view = *current >= 4 ? (*current == 4 ? 5 : 4) : next_game_view[*current];
	if (view == 1 && !replay_cockpit_available(machine, owner)) view = next_game_view[view];
	return machine.set_replay_camera(replay_view(view, owner));
}

bool cycle_replay_target(model1 &machine, int direction)
{
	if (direction != -1 && direction != 1) {
		fprintf(stderr, "VR replay camera: invalid car selection direction %d\n", direction);
		return false;
	}
	auto targets = machine.replay_camera_targets();
	targets.erase(std::remove_if(targets.begin(), targets.end(), [](uint32_t owner) {
		return car_record_index(owner) < 0;   // (a race can have 40 cars, cars.h)
	}), targets.end());
	const auto &camera = machine.replay_camera_override();
	const uint32_t player = machine.read32(0x501320);
	const uint32_t current = camera && camera->owner ? camera->owner : player;
	if (targets.empty() || (targets.size() == 1 && targets.front() == current)) {
		fprintf(stderr, "VR replay camera: no other captured car is available\n");
		return false;
	}
	const auto it = std::find(targets.begin(), targets.end(), current);
	const size_t current_index = size_t(it - targets.begin());
	const size_t index = it == targets.end() ? (direction > 0 ? 0 : targets.size() - 1) :
		(direction > 0 ? current_index + 1 : current_index + targets.size() - 1) % targets.size();
	const uint32_t owner = targets[index];
	const int view = camera ? camera->view : machine.read8(0x501d02) & 3;
	if (view < 0 || view >= game::replay_camera_rig::VIEW_COUNT) {
		fprintf(stderr, "VR replay camera: invalid view index %d\n", view);
		return false;
	}
	return machine.set_replay_camera(replay_view(view == 1 && !replay_cockpit_available(machine, owner) ? 0 : view,
		owner == player ? 0 : owner));
}

// FF0605 stores the LIVE monitor caption index at 501A47: course * 7 plus the trackside entry
// counted from the end of the course table, or 0 for HELICOPTER. FF5634 prints FD5AEC's string:
// its 13 bytes, space-padded (0 when the entry isn't one of the course's).
static uint32_t broadcast_caption_text(model1 &machine, uint32_t trackside)
{
	uint32_t index = 0;
	if (trackside) {
		const uint8_t course = machine.read8(0x501934);
		if (course > 2) return 0;
		const uint32_t table = rom_word(machine, 0xfd59ad + course * 4, 4);
		const uint32_t count = machine.read8(table);
		const uint32_t entry = (trackside - table - 1) / 16;
		if (trackside <= table || (trackside - table - 1) % 16 || entry >= count) return 0;
		index = course * 7 + count - entry;
	}
	return rom_word(machine, 0xfd5aec + index * 4, 4);
}

std::string broadcast_caption(model1 &machine, uint32_t trackside)
{
	const uint32_t text = broadcast_caption_text(machine, trackside);
	if (!text) return {};
	std::string caption;
	for (uint32_t i = 0; i < 13; ++i) caption += char(machine.read8(text + i));
	caption.erase(0, caption.find_first_not_of(' '));
	caption.erase(caption.find_last_not_of(' ') + 1);
	return caption;
}

static game::replay_tiles replay_rom_image(model1 &machine, int col, int row, uint32_t address)
{
	const uint16_t base = uint16_t(rom_word(machine, address, 2));
	const bool halves = rom_word(machine, address + 2, 2) & 0xffff;
	const int rows = int(rom_word(machine, address + 4, 4)), cols = int(rom_word(machine, address + 8, 4));
	if (rows < 1 || rows > 3 || cols < 1 || cols > 12) {
		fprintf(stderr, "VR replay: invalid ROM image %06x (%dx%d)\n", address, cols, rows);
		std::abort();
	}
	game::replay_tiles t{ col, row, cols, rows, {} };
	for (int i = 0; i < rows * cols; i++)
		t.entries.push_back(uint16_t(base + (halves ? rom_word(machine, address + 12 + i * 2, 2) & 0xffff
			: rom_word(machine, address + 12 + i, 1) & 0xff)));
	return t;
}

std::vector<game::replay_tiles> replay_standings_tiles(model1 &machine)
{
	const uint8_t phase = machine.work_ram()[0x1138];
	const unsigned racers = machine.read8(0x40d826);
	if ((phase != 0x12 && phase != 0x14) || racers < 2 || racers > 8) return {};
	struct racer { unsigned rank, driver, color; };
	std::vector<racer> order;
	const unsigned drivers = machine.read8(0x40d833);
	for (uint32_t car = CAR_RECORDS; car < car_record(race_car_count(machine)); car += CAR_RECORD_BYTES) {
		const unsigned driver = machine.read8(car + 4);
		if (!(machine.read32(car) & 0x80000000) || driver >= 8 || !(drivers & (1u << driver))) continue;
		const unsigned rank = machine.read8(car + 0x1b0) & 7, color = machine.read8(car + 0xb6);
		if (rank >= racers || color >= 8) continue; // Records can be incomplete during race setup.
		order.push_back({rank, driver, color});
	}
	if (order.size() != racers) return {};
	std::sort(order.begin(), order.end(), [](const racer &a, const racer &b) {
		return a.rank != b.rank ? a.rank < b.rank : a.driver < b.driver;
	});

	const int header_row = 43 - 3 * int(racers);
	game::replay_tiles header{4, header_row, 8, 2, {}};
	for (int i = 0; i < 16; i++) header.entries.push_back(uint16_t(0x8f00 + i));
	std::vector<game::replay_tiles> tiles{std::move(header)};
	for (size_t i = 0; i < order.size(); i++) {
		const int row = header_row + 3 + int(i) * 3;
		game::replay_tiles number{1, row, 2, 3, {}};
		for (int j = 0; j < 6; j++) number.entries.push_back(uint16_t(0x86e6 + i * 6 + j));
		tiles.push_back(std::move(number));
		tiles.push_back(replay_rom_image(machine, 4, row, rom_word(machine, 0xfd49a1 + order[i].color * 4, 4)));
	}
	return tiles;
}

std::vector<game::replay_tiles> replay_caption_tiles(model1 &machine)
{
	auto standings = replay_standings_tiles(machine);
	const auto &camera = machine.replay_camera_override();
	if (!camera || camera->view < 4 || !machine.replay_camera_available()) return standings;
	if (camera->owner) {
		const auto targets = machine.replay_camera_targets();
		if (std::find(targets.begin(), targets.end(), camera->owner) == targets.end()) return standings;
	}
	const auto *rig = machine.replay_camera_rig(camera->owner ? camera->owner : machine.read32(0x501320));
	if (camera->view == 5 && !rig) return standings;
	const uint32_t text = broadcast_caption_text(machine, camera->view == 5 ? rig->cut[5] : 0);
	if (!text) return standings;
	// The monitor's map: "FROM" in the 8x8 font at row 9, then FF8926's 8x16 font at row 11, column
	// 4 (tile address 700588): each character c as (c * 2 + (83 << 7) - 40) | 8000 over the same + 1.
	game::replay_tiles from{ 7, 9, 4, 1, {} }, caption{ 4, 11, 13, 2, std::vector<uint16_t>(26) };
	for (char c : std::string_view("FROM")) from.entries.push_back(uint16_t(0x8000 | c));
	for (int i = 0; i < 13; i++) {
		const uint16_t entry = uint16_t((machine.read8(text + i) * 2 + (0x83 << 7) - 0x40) | 0x8000);
		caption.entries[i] = entry;
		caption.entries[13 + i] = uint16_t(entry + 1);
	}
	auto tiles = std::vector<game::replay_tiles>{ from, caption };
	const auto panel = replay_car_panel_tiles(machine, camera->owner ? camera->owner : machine.read32(0x501320));
	tiles.insert(tiles.end(), panel.begin(), panel.end());
	tiles.insert(tiles.end(), standings.begin(), standings.end());
	return tiles;
}

// FF54C0 redraws the LIVE monitor's car panel each frame from its followed car's record: the color
// name image (FD49A1[B6]), car number B6 + 1, rank (1B0, linked racers only), lap and speed (14).
std::vector<game::replay_tiles> replay_car_panel_tiles(model1 &machine, uint32_t car)
{
	if (car_record_index(car) < 0) return {};
	// FF8926's 8x16 labels in color 3 (FF5376 draws them once).
	auto label = [](int col, int row, std::string_view text) {
		game::replay_tiles t{ col, row, int(text.size()), 2, std::vector<uint16_t>(text.size() * 2) };
		for (size_t i = 0; i < text.size(); i++) {
			t.entries[i] = uint16_t((uint8_t(text[i]) * 2 + (3 << 7) - 0x40) | 0x8000);
			t.entries[text.size() + i] = uint16_t(t.entries[i] + 1);
		}
		return t;
	};
	// FF8F88: 2x3-tile digits in color 8, right-aligned from the given column; unused places are blank.
	auto number = [](int col, int row, uint32_t value, int places) {
		game::replay_tiles t{ col, row, places * 2, 3, std::vector<uint16_t>(size_t(places) * 6, 0x8400) };
		for (int place = places - 1; place >= 0; place--) {
			const uint16_t base = uint16_t(0x8400 + (value % 10 + 0x10) * 6);
			for (int i = 0; i < 6; i++) t.entries[size_t((i / 2) * t.w + place * 2 + i % 2)] = uint16_t(base + i);
			value /= 10;
			if (!value) break;
		}
		return t;
	};
	const bool racing = !(machine.read32(0x501120) & 0x60000);
	// FF55E0 keeps the highest lap (70, signed: AI cars start at -1 behind the line) in 1B5, which
	// starts at 0.
	uint32_t lap = racing ? uint32_t(std::max<int>(0, int8_t(machine.read8(car + 0x70)))) : 0;
	if (lap < machine.read8(0x5011a4)) lap++;
	game::replay_tiles kmh{ 56, 43, 4, 3, std::vector<uint16_t>(12) };
	for (int c = 0; c < 2; c++)   // FF870D's "\x83\x84" (km/h) in color 8
		for (int i = 0; i < 6; i++)
			kmh.entries[size_t((i / 2) * 4 + c * 2 + i % 2)] = uint16_t(((0x83 + c - 0x20) * 6 + (8 << 7) + i) | 0x8000);
	std::vector<game::replay_tiles> panel{
		label(44, 41, "LAP"), number(52, 40, lap, 2),
		label(44, 44, "SPEED "), number(50, 43, racing ? machine.read16(car + 0x14) : 0, 3), kmh,
	};
	// AI cars have neither a color name nor a car number; the monitor only follows the racers.
	if (!replay_human_driver(machine, car)) return panel;
	uint32_t color = machine.read8(car + 0xb6);
	// The standalone color option (gameplay frame_end) repaints the player's red model with 40DCA2's.
	const uint32_t selected = machine.read8(0x40dca2);
	if (!machine.read8(0x40dc8c) && car == machine.read32(0x501320) && selected && selected < 8 &&
		machine.read32(car + 0x18) == machine.read32(0xfcd195 + selected * 32 + 4))
		color = selected;
	if (color >= 8) {
		fprintf(stderr, "VR replay car panel: invalid color %u for car %06x\n", color, car);
		std::abort();
	}
	game::replay_tiles name{ 44, 31, 12, 3, std::vector<uint16_t>(36) };
	for (int i = 0; i < 36; i++) name.entries[size_t(i)] = uint16_t(0x8400 + (i / 12) * 2 + i % 2);
	const auto glyphs = replay_rom_image(machine, 44, 31, rom_word(machine, 0xfd49a1 + color * 4, 4));
	for (int y = 0; y < glyphs.h; y++)
		for (int x = 0; x < glyphs.w; x++) name.entries[size_t(y * 12 + x)] = glyphs.entries[size_t(y * glyphs.w + x)];
	panel.push_back(name);
	panel.push_back(label(44, 35, "CAR N"));
	panel.push_back(game::replay_tiles{ 49, 36, 2, 1, { 0x8000 | 'o', 0x8000 | '.' } });
	panel.push_back(number(54, 34, color + 1, 1));
	const uint32_t racers = machine.read8(0x40d826), rank = machine.read8(car + 0x1b0) & 7;
	if (racers > 1 && rank < racers) {
		panel.push_back(label(44, 38, "RANK"));
		panel.push_back(number(54, 37, rank + 1, 1));
		panel.push_back(replay_rom_image(machine, 56, 38, rom_word(machine, 0xfd42b1 + (rank + 1) * 4, 4)));
	}
	return panel;
}

std::string replay_target_label(model1 &machine)
{
	const auto &camera = machine.replay_camera_override();
	if (!camera) return "Recorded car";
	if (!camera->owner) return machine.replay_camera_available()
		? "Player car" : "Player car unavailable";
	const int index = car_record_index(camera->owner);
	if (index < 0) return "Selected car unavailable";
	const auto targets = machine.replay_camera_targets();
	return "Car " + std::to_string(index + 1) +
		(!machine.replay_camera_available() || std::find(targets.begin(), targets.end(), camera->owner) == targets.end()
			? " unavailable" : "");
}

void camera_cycle::update(model1 &machine, bool pressed)
{
	const uint8_t phase = machine.work_ram()[0x1138];
	if (phase != 0x12 && phase != 0x14) {
		m_pressed = pressed;
		m_frames = 0;
		return;
	}
	if (pressed && !m_pressed) {
		// FF1482 stores the actual camera index. Cycle from it, including after a race reset.
		constexpr std::array<int, 4> next{ 3, 0, 1, 2 };   // Red -> Blue -> Yellow -> Green.
		m_view = next[machine.read8(0x501d02) & 3];
		m_frames = 6;
	}
	m_pressed = pressed;
	if (!m_frames) return;
	// FF1441: indices 0/1/2/3 are Blue/Red/Green/Yellow.
	constexpr std::array<uint8_t, 4> system{ 0x40, 0x20, 0, 0x80 };
	machine.m_inputs[0] &= uint8_t(~system[m_view]);
	if (m_view == 2) machine.m_inputs[1] &= uint8_t(~0x01);
	m_frames--;
}

bool enable_standalone_car_color(model1 &machine)
{
	if (machine.program_rom().size() < 0xfcd295) {
		fprintf(stderr, "VR: cannot enable standalone car color: missing colored-model table\n");
		return false;
	}
	std::static_pointer_cast<gameplay_state>(machine.game_state())->standalone_car_color = true;
	return true;
}

bool enable_ranking_minutes(model1 &machine)
{
	// FFE74D prints race-ranking times. Reserve a character for the tens digit and use
	// the ROM's existing leading-zero-suppressing number printer.
	constexpr size_t address = 0xffe774;
	constexpr std::array<uint8_t, 21> original{
		0x1d, 0x4a, 0xbf, 0x40, 0xa0, 0x76, 0xbf, 0x0d, 0xa0, 0xe1, 0xbf,
		0x2d, 0x40, 0xbf, 0x49, 0x80, 0xf2, 0x7b, 0x00, 0x00, 0x00
	};
	constexpr std::array<uint8_t, 21> patched{
		0xef, 0x6a, 0x40, 0xa0, 0x16, 0xfc, 0xbf, 0x0d, 0xa0, 0xe2, 0xbf,
		0x2d, 0x40, 0xbf, 0x49, 0x80, 0xf2, 0xc6, 0x00, 0x00, 0x00
	};
	constexpr size_t divide_address = 0xffe76d;
	constexpr std::array<uint8_t, 7> divide_original{0xb6, 0x20, 0xf4, 0x70, 0x17, 0x00, 0x00};
	constexpr std::array<uint8_t, 7> divide_patched{0xe8, 0xf3, 0x26, 0xef, 0xff, 0x00, 0xcd};
	// Unused ROM padding: after dividing into minutes, move short times half a character
	// left and clear the trailing tile column left by a previous two-digit time.
	constexpr size_t helper_address = 0xffef26;
	std::array<uint8_t, 38> helper_original;
	helper_original.fill(0xff);
	constexpr std::array<uint8_t, 38> helper_patched{
		0xb6, 0x20, 0xf4, 0x70, 0x17, 0x00, 0x00, // divux #6000, R0
		0xbc, 0x20, 0xea, 0x63, 0x1b,             // cmp.w #10, R0; bnl return
		0xac, 0x36, 0xe2,                         // sub.w #2, R22
		0xef, 0x76, 0xef, 0x61,                   // push R22; push R1
		0x40, 0x36, 0x16, 0x1c,                  // movea.b 1C[R22], R22
		0x09, 0x21, 0xf4, 0x20,                  // mov.b #20, R1
		0xe8, 0xf3, 0xa7, 0xe8, 0xff, 0x00,      // jsr FFE8A7
		0xe7, 0x61, 0xe7, 0x76, 0xca             // pop R1; pop R22; rsr
	};
	// Move the entire time one tile right to separate it from the initials and center it
	// under GOAL TIME. There is room before the car graphic to the right of the time.
	constexpr size_t row_address = 0xfc3e47;
	constexpr std::array<uint8_t, 5> row_original{0x40, 0xa0, 0x0b, 0x32, 0xbf};
	constexpr std::array<uint8_t, 5> row_patched{0x40, 0xa0, 0x0b, 0x34, 0xbf};
	auto &rom = machine.program_rom();
	const auto supported = [&](size_t offset, const auto &before, const auto &after) {
		return rom.size() >= offset + before.size() &&
			(std::equal(before.begin(), before.end(), rom.begin() + offset) ||
			 std::equal(after.begin(), after.end(), rom.begin() + offset));
	};
	if (!supported(address, original, patched) || !supported(row_address, row_original, row_patched) ||
		!supported(divide_address, divide_original, divide_patched) ||
		!supported(helper_address, helper_original, helper_patched)) {
		fprintf(stderr, "VR: unsupported ranking time formatter; cannot display two-digit minutes\n");
		return false;
	}
	std::copy(patched.begin(), patched.end(), rom.begin() + address);
	std::copy(row_patched.begin(), row_patched.end(), rom.begin() + row_address);
	std::copy(divide_patched.begin(), divide_patched.end(), rom.begin() + divide_address);
	std::copy(helper_patched.begin(), helper_patched.end(), rom.begin() + helper_address);
	return true;
}

int monitor_type(model1 &machine)
{
	int value = -1;
	edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int stored = e[5] & 0xff;
		if (stored <= 1) value = stored;
		else fprintf(stderr, "VR: invalid EEPROM monitor type %d; expected 4:3 or 16:9\n", stored);
		return false;
	});
	return value;
}

bool set_monitor_type(model1 &machine, int value)
{
	if (value < 0 || value > 1) {
		fprintf(stderr, "VR: invalid monitor type %d; expected 0 (4:3) or 1 (16:9)\n", value);
		return false;
	}
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const uint16_t updated = uint16_t((e[5] & 0xff00) | value);
		if (e[5] == updated) return false;
		e[5] = updated;
		return true;
	});
}

int coin_setting(model1 &machine)
{
	int value = -1;
	edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int stored = e[8] >> 8;
		if (stored <= FREE_PLAY) value = stored;
		else fprintf(stderr, "VR: invalid EEPROM coin setting %d\n", stored);
		return false;
	});
	return value;
}

bool set_coin_setting(model1 &machine, int value)
{
	if (value < 0 || value > FREE_PLAY) {
		fprintf(stderr, "VR: invalid coin setting %d; expected 0 through %d\n", value, FREE_PLAY);
		return false;
	}
	// FC68EA derives the credit ratios and free-play flag from the game's coinage table.
	const auto &rom = machine.program_rom();
	const size_t at = 0xfc6924 + size_t(value) * 4;
	if (at + 4 > rom.size()) {
		fprintf(stderr, "VR: coinage table is missing from the program ROM\n");
		return false;
	}
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const uint16_t coin = uint16_t(value << 8 | rom[at]);
		const uint16_t ratios = uint16_t(rom[at + 2] << 8 | rom[at + 3]);
		const uint16_t mode = uint16_t(rom[at + 1] << 8 | (e[10] & 0xff));
		if (e[8] == coin && e[9] == ratios && e[10] == mode) return false;
		e[8] = coin;
		e[9] = ratios;
		e[10] = mode;
		return true;
	});
}

int language_value(model1 &machine)
{
	int value = -1;
	edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int country = e[13] & 0xff;
		if (country <= 2) value = country != 0;
		else fprintf(stderr, "VR: invalid EEPROM country %d; expected Japan, U.S. or Export\n", country);
		return false;
	});
	return value;
}

bool set_language(model1 &machine, int language)
{
	if (language < 0 || language > 1) {
		fprintf(stderr, "VR: invalid language %d; expected 0 (Japanese) or 1 (English)\n", language);
		return false;
	}
	return edit_eeprom_settings(machine, 5, [&](uint16_t *e) {
		const int country = e[13] & 0xff;
		if (country <= 2 && int(country != 0) == language) return false;
		e[13] = uint16_t((e[13] & 0xff00) | (language ? 2 : 0));
		return true;
	});
}

}
