#include "gameplay.h"
#include "../settings.h"
#include "../../machine/model1.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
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
	if (state.rival_cars == 1) return rival_pointers(machine, state, k);
	if (state.rival_cars != 2 || state.car <= 0 || state.car > state.cars) return 0;
	const uint32_t table = CAR_DIRECTORY + 16 + uint32_t(state.car_entry_bytes) * uint32_t(state.car - 1) + CAR_RIVAL_POINTERS;
	return machine.read32(table) ? table : 0;
}
constexpr uint32_t SCENERY_READY_PC = 0xff7dc5;
constexpr uint32_t TYRE_WEAR_PRODUCT = 0xfe907c;   // FE901E's `in.w [R23], R0`: the wear count times its rate, a float
// Car 0's rank index (record 0x400d00 + 0x123). The boot code clears battery RAM and the first
// attract race (the medium course) leaves it alone; the next attract race sets it to 15 and every
// later medium-course race starts from that. SEGA AGES Virtua Racing shows that race from the start.
constexpr uint32_t CAR0_RANK = 0xe23;
constexpr uint8_t CAR0_ATTRACT_RANK = 15;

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
}

bool supplement_cell(const gameplay_state &state, int cell)
{
	return state.extended_draw_distance || (state.nearby_scenery[cell / 32] & (1u << (cell % 32)));
}

std::vector<render_object> scenery_objects(model1 &machine, gameplay_state &state)
{
	if ((!state.extended_draw_distance && !machine.rear_view()) || !state.scenery_pending || machine.cpu().pc() != 0xff8500) return {};
	v60_bus &bus = machine;
	if (bus.read32(machine.cpu().reg(31)) != 0xff846f) return {};
	state.scenery_pending = false;
	std::vector<render_object> objects;
	const uint32_t table = bus.read32(0x501948);
	auto read_rom = [&](uint32_t address, uint32_t bytes) {
		if (address > 0x1000000 - bytes ||
			!((address < 0x400000 && address + bytes <= 0x400000) || address >= 0xf80000)) {   // (a course pack's program ROM ends at 0x400000)
			fprintf(stderr, "VR draw distance: invalid scenery ROM address %08x\n", address);
			std::abort();
		}
		return bus.read32(address);
	};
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
		if (submitted[cell] || !supplement_cell(state, cell)) continue;
		visit_cell(cell, [&](uint32_t record, uint32_t polygon) {
			objects.push_back({ bus.read32(record + 4), polygon, 0 });
		});
	}
	// FEFB8F's distant car: the complete one-piece model, outside the arcade's cell mask.
	// Do not admit it through the CPU's drawing loop: that changes the race's timing.
	if (ram[0x1138] == 0x03 || ram[0x1138] == 0x14) {
		for (uint32_t car = CAR_RECORDS; car < car_record(race_car_count(machine)); car += CAR_RECORD_BYTES) {
			if (!(machine.read32(car) & 0x80000000) || car == machine.read32(0x501320)) continue;
			const uint32_t cell = machine.read16(car + 0x34);
			if (cell >= 256) {
				fprintf(stderr, "VR draw distance: invalid car cell %u for record %06x\n", cell, car);
				std::abort();
			}
			if (!supplement_cell(state, cell)) continue;
			if (machine.read32(0x501ac0 + cell / 32 * 4) & (1u << (cell % 32))) continue;
			const uint32_t list = machine.read32(car + 0xa8);
			const uint32_t polygon = read_rom(list, 12);
			if (!polygon || polygon >= machine.polygon_rom().size() / 4) {
				fprintf(stderr, "VR draw distance: invalid car polygon %08x for record %06x\n", polygon, car);
				std::abort();
			}
			auto number = [&](uint32_t offset) { return std::bit_cast<float>(machine.read32(car + offset)); };
			const auto transform = record_pose(machine, car, {
				int16_t(machine.read16(car + 0x4e) + machine.read16(car + 0x6e)),
				int16_t(machine.read16(car + 0x4c)), int16_t(machine.read16(car + 0x50))
			}, number(0x52), 0);
			objects.push_back({ read_rom(list + 4, 4), polygon, 0, car, transform });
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

gameplay_callbacks create_gameplay(model1 &machine)
{
	gameplay_callbacks callbacks;
	auto state = std::make_shared<gameplay_state>();
	callbacks.state = state;
	state->cars = int(pack_cars(machine.program_rom()).size());   // (a pack with a car directory: its code reads the cells below)
	state->car_entry_bytes = pack_car_entry_bytes(machine.program_rom());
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
		state->scenery_pending = false;
		state->nearby_scenery.fill(0);
		state->attract_rank_pending = true;
		state->observed_racers = 0;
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
		if (!state->observed_racers || machine.work_ram()[0x1138] != 0x14) return value;
		const uint32_t car = machine.cpu().reg(25);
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
	callbacks.frame_end = [&machine, state] {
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
			const uint32_t parked = car_record(1);
			if (const uint32_t first = machine.read32(parked); first >> 31) machine.write32(parked, first & 0x7fffffffu);
			uint32_t far;
			memcpy(&far, &TIME_TRIAL_PARK, sizeof far);
			if (machine.read32(parked + 0x1e) != far) machine.write32(parked + 0x1e, far);
			if (machine.read32(parked + 0x26) != far) machine.write32(parked + 0x26, far);
			if (machine.read16(parked + 0xa6) != 0x8000) machine.write16(parked + 0xa6, 0x8000);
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
		state->cup.frame(machine);         // (report 2.4: the cup table on the RESULT screen)
		if (state->attract_rank_pending) {
			state->attract_rank_pending = false;
			if (machine.nvram()[CAR0_RANK] == 0) machine.nvram()[CAR0_RANK] = CAR0_ATTRACT_RANK;
		}
		const uint8_t phase = machine.work_ram()[0x1138];
		const bool own_race = state->standalone_car_color && (phase == 0x12 || phase == 0x14) && machine.read8(0x40dc8c) == 0;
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
			const uint32_t wheels = own_race && state->car > 0 ? machine.read32(entry + 40) : 0;
			const uint32_t wanted = wheels ? wheels : CAR_WHEEL_TABLE;
			if (machine.read32(CAR_WHEEL_CELL) != wanted) machine.write32(CAR_WHEEL_CELL, wanted);
			// The same for its gears and its engine (the pack's code reads each table through its
			// cell: a cell must hold a table at each moment, so this runs on each frame).
			const uint32_t handling = own_race && state->car > 0 ? machine.read32(entry + CAR_HANDLING) : 0;
			for (uint32_t t = 0; t < 6; t++) {
				const uint32_t table = handling ? handling + HANDLING_OFFSETS[t] : ARCADE_HANDLING[t];
				if (machine.read32(CAR_HANDLING_CELLS + 4 * t) != table) machine.write32(CAR_HANDLING_CELLS + 4 * t, table);
			}
			const uint32_t values = own_race && state->car > 0 ? machine.read32(entry + CAR_GRIP) : 0;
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
			if (machine.read32(CAR_CLOCK_CELL) != clock) machine.write32(CAR_CLOCK_CELL, clock);
			const uint32_t engine = own_race && state->car > 0 && state->car_entry_bytes >= int(CAR_ENGINE) + 4 ? machine.read32(entry + CAR_ENGINE) : 0;
			if (machine.read32(CAR_ENGINE_CELL) != engine) machine.write32(CAR_ENGINE_CELL, engine);
			uint32_t brake = own_race && state->car > 0 && state->car_entry_bytes >= int(CAR_BRAKE) + 4 ? machine.read32(entry + CAR_BRAKE) : 0;
			if (!brake) brake = ARCADE_BRAKE;
			if (machine.read32(CAR_BRAKE_CELL) != brake) machine.write32(CAR_BRAKE_CELL, brake);
			if (machine.read32(CAR_BRAKE_LIMIT_CELL) != (brake | 0x80000000u)) machine.write32(CAR_BRAKE_LIMIT_CELL, brake | 0x80000000u);
			set_cockpit_cells(machine, *state);
		}
		if (!own_race) return;
		// The other drivers' cars (M7 step 4): each one takes, by its record's number, the next
		// car of the directory that has a model for another driver, or stays the arcade's.
		if (state->rival_cars && state->cars) {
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
	callbacks.matrix_objects = [&machine, state](uint32_t &) { return scenery_objects(machine, *state); };
	callbacks.rear_view_pivot = [&machine](uint32_t owner) {
		// FEFB46 submits the car's world-space origin; HUD writers can leave R19 at the car too.
		return machine.read8(0x501d02) != 1 && owner == machine.read32(0x501320) &&
			machine.cpu().pc() == 0xff8500 && machine.read32(machine.cpu().reg(31)) == 0xfefb46;
	};
	callbacks.rear_view_model = [&machine](uint32_t owner, uint32_t &texture, uint32_t &polygon, uint32_t &size) {
		if (machine.read32(0x501a28) != 2 || owner < 0x400d00 || owner > 0x403280 ||
			owner != machine.read32(0x501320)) return;
		const uint32_t nose = machine.read32(owner + 0xa2);
		if (nose < 0x200000 || nose > 0x2ffff8 || polygon != machine.read32(nose)) return;
		const uint32_t body = machine.read32(owner + 0x18);
		if (body < 0x200000 || body > 0x2ffff8) {
			fprintf(stderr, "VR rear view: invalid player body descriptor %08x\n", body);
			std::abort();
		}
		polygon = machine.read32(body);
		texture = machine.read32(body + 4);
		size = 0;
	};
	callbacks.copro_result = [&machine, state](uint32_t pc, uint32_t value) {
		// OPTION-B: FE901E, the tyre wear of the player's car in a Grand Prix (report 12.1). FE907C reads the TGP's product of the
		// wear count (+1C0) and its rate. The game adds 1 to it (at most 0.4) and stores the wear factor +1C2, which multiplies a
		// load term of the grip (FEB42D). On a course with no pit stop the product is 0, so the factor stays 1 (new tyres).
		// VR_TYRE_WEAR_ARCADE=1 (a study): the arcade's wear on each course.
		static const bool arcade_wear = getenv("VR_TYRE_WEAR_ARCADE") != nullptr;
		if (pc == TYRE_WEAR_PRODUCT && state->no_tyre_wear && !arcade_wear) return 0u;   // (0.0f)
		// Full-distance props must retain the arcade's collision visibility.
		if ((state->extended_draw_distance || machine.rear_view()) &&
			(pc == 0xffb19d || pc == 0xffb1bd || pc == 0xffb797 || pc == 0xffaaed ||
			 pc == 0xffb6a7 || pc == 0xffdc94)) {
			const uint32_t cell = machine.read16(machine.cpu().reg(25) + 0x34);
			if (cell >= 256) {
				fprintf(stderr, "VR draw distance: invalid animated scenery cell %u\n", cell);
				std::abort();
			}
			if (!(machine.read32(0x501ac0 + cell / 32 * 4) & (1u << (cell % 32))))
				return std::bit_cast<uint32_t>(10000.0f);
		}
		return std::bit_cast<uint32_t>(lod_distance(state->lod, pc, std::bit_cast<float>(value)));
	};
	callbacks.read32_watch = 0x5011b0;
	callbacks.read32_watch_end = 0x501adc;
	callbacks.read32_value = [&machine, state](uint32_t pc, uint32_t address, uint32_t value) {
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
				if (caller == 0xffd809 || caller == 0xffd85a || caller == 0xffd9e8 ||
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
		// Render-only scenery and flags use the narrow mask; collidable props use the wider one.
		if ((state->extended_draw_distance || machine.rear_view()) && address >= 0x501aa0 && address <= 0x501abc &&
			(pc == 0xffd77a || pc == 0xffd928 || pc == 0xffdaba || pc == 0xffc1b2 ||
			 pc == 0xffbf7b))
			return value | (state->extended_draw_distance ? 0xffffffffu : state->nearby_scenery[(address - 0x501aa0) / 4]);
		if ((state->extended_draw_distance || machine.rear_view()) && address >= 0x501ac0 && address <= 0x501adc &&
			(pc == 0xffb0eb || pc == 0xffb769 || pc == 0xffaac4 || pc == 0xffb679 ||
			 pc == 0xffdc4d || pc == 0xffd0e2))
			return value | (state->extended_draw_distance ? 0xffffffffu : state->nearby_scenery[(address - 0x501ac0) / 4]);
		// FE48DC selects the panorama's full-turn column from the camera heading.
		if (machine.rear_view() && pc == 0xfe48dc && address == 0x501a2c)
			return value ^ 0x8000;
		return value;
	};
	callbacks.object = [&machine, state](uint32_t owner, uint32_t, uint32_t polygon, uint32_t size, const float *data) {
		object_effects effect = video_effects(machine, owner, polygon, data);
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
		if (!state->standalone_car_color || (phase != 0x12 && phase != 0x14) || machine.read8(0x40dc8c)) return effect;
		if (owner != machine.read32(0x501320)) {
			// Another driver's car from the directory has its wheels in its own model: the
			// arcade's wheel objects for the other cars are not drawn for it.
			if (state->rival_cars && car_record_index(owner) >= 0 && rival_table(machine, *state, uint32_t(car_record_index(owner)))) {
				for (const uint32_t wheel : { 0x129583u, 0x129ad5u, 0x12a027u, 0x12a579u, 0x12a822u })
					if (polygon == wheel) effect.hidden = true;
				// The stretch goal of batch 9: each other driver's car of the directory has its own paint (rival_livery).
				// Only the drawing changes: the colour pen of each face, after the colour table. The game's data stays.
				if (state->rival_liveries.empty()) {
					std::array<uint16_t, 1024> palette;
					for (uint32_t pen = 0; pen < 1024; pen++) palette[pen] = machine.read16(POLYGON_PALETTE + 2 * pen);
					for (int scheme = 0; scheme < RIVAL_LIVERIES; scheme++) state->rival_liveries.push_back(rival_livery(palette, scheme));
				}
				const uint32_t own = machine.read32(0x501320);
				const int scheme = rival_livery_scheme(car_record_index(owner), car_record_index(own));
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
			if (cockpit_hide && (machine.read8(0x501d02) & 3) == 1) {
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

bool has_room_for_cars(model1 &machine) { return machine.read32(0xfd26e0) == 221; }

void set_time_trial(model1 &machine, bool on)
{
	std::static_pointer_cast<gameplay_state>(machine.game_state())->time_trial = on;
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

float lod_distance(bool enabled, uint32_t caller, float distance)
{
	// Only the two render-only car detail tests, never collision/proximity queries.
	if (!enabled && (caller == 0xfefbf5 || caller == 0xff0d3b)) return -1.0f;
	return distance;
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
	return machine.past_boot() && !machine.in_test_menu_mode() && (phase == 0x03 || phase == 0x07);
}

bool in_course_selection(model1 &machine)
{
	return machine.past_boot() && !machine.in_test_menu_mode() &&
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
	if (m_entries >= 3 && standalone && machine.past_boot() && !machine.in_test_menu_mode() && machine.work_ram()[0x1138] == 0x10) {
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
