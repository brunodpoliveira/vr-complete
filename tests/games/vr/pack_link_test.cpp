// Linked play on a course pack (docs/ROADMAP.md, M10): two cabinets in one process, linked as in the
// split screen. The first cabinet (the master) holds its wheel on a course of the pack, and the test
// shows which course each cabinet loads and how the race goes.
//   vr_pack_link_test <pack folder with vr.zip and model1io.zip> [entry] [entry of the second cabinet] [--strict]
//   vr_pack_link_test <pack folder> --cursor   (one cabinet: which entries the Left and Right cursor of the program reaches)
// entry: the menu entry that the master holds its wheel on (default 3, the first new course).
// The second cabinet holds its wheel at the centre, or on its own entry when one is given.
// Each cabinet has one vote, and the lowest entry wins a tie. First a single cabinet races the entry that
// must win (the course chooser puts it in), and its course cells are the reference: the time table, the checkpoint table, and the first points of the player's line.
// VR_LINK_FRAMES: the race frames of the linked race (default 600).
#include "../../../src/games/vr/controls.h"
#include "../../../src/games/vr/course_levels.h"
#include "../../../src/games/vr/gameplay.h"
#include "../../../src/games/vr/opponent.h"
#include "../../../src/games/vr/romset.h"
#include "../../../src/machine/linked_pair.h"
#include "../../../src/machine/model1_romset.h"
#include "../../../src/rt/native.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

// What tells one loaded course from another: the cells that the course loader sets, and the road data.
struct course_cells
{
	uint32_t menu = 0, data_index = 0, times = 0, checkpoints = 0, line = 0;
	uint64_t line_hash = 0;
	// The checkpoint table is in the race data of the entry, so it tells the entries apart. A linked race has its own
	// time table, and the two cabinets have their cars on different lines: these two are not a part of the comparison.
	bool operator==(const course_cells &o) const { return checkpoints == o.checkpoints; }
};

static course_cells cells_of(model1 &m)
{
	course_cells c;
	c.menu = m.read8(0x501940);
	c.data_index = m.read8(0x501934);
	c.times = m.read32(0x501968);
	c.checkpoints = m.read32(0x50195c);
	c.line = m.read32(0x400d00 + 0xdd);   // the line table of the first car record
	c.line_hash = 1469598103934665603ull;
	if (c.line >= 0x100000 && c.line < 0x400000)
		for (uint32_t a = c.line; a < c.line + 256; a++) c.line_hash = (c.line_hash ^ m.read8(a)) * 1099511628211ull;
	return c;
}

static void print(const char *who, const course_cells &c)
{
	printf("%s: menu entry %u, data index %u, time table %06x, checkpoint table %06x, line table %06x, line hash %016llx\n", who,
		c.menu, c.data_index, c.times, c.checkpoints, c.line, (unsigned long long)c.line_hash);
}

static bool read_maps(rec::hints &map)
{
	if (map.read("assets/games/vr/vr_map.txt") && map.read("assets/games/vr/vr_pack_map.txt")) return true;
	fprintf(stderr, "cannot read the native maps\n");
	return false;
}

// One cabinet alone races the entry: the reference course cells.
static bool reference_cells(const model1::regions &regions, int entry, int entries, course_cells &out)
{
	model1 m{ model1::regions(regions) };
	m.set_drawing(false);
	rec::hints map;
	if (!read_maps(map)) return false;
	rec::context runtime;
	runtime.attach(m.cpu(), "vr-pack-link-reference");
	if (!rec::build_native(m.program_rom(), map)) { fprintf(stderr, "cannot build native code\n"); return false; }
	m.run_cpu = [&](int n) { runtime.run(n); };
	m.reset();
	game::vr::course_chooser chooser;
	chooser.set({ entry, 0, 0 }, entries);
	int racing = 0;
	for (int frame = 1; frame <= 7000 && racing < 60; frame++) {
		chooser.frame(m);
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		const int wheel = chooser.wheel() >= 0 ? chooser.wheel() : 128;
		const int gas = chooser.accelerator() >= 0 ? chooser.accelerator() : 0x30;
		if (!m.set_analog_input(0, uint8_t(wheel)) || !m.set_analog_input(1, uint8_t(gas)) || !m.set_analog_input(2, 0x30)) return false;
		m.run_frame();
		if (m.work_ram()[0x1138] == 0x14) racing++;
	}
	if (racing < 60) { fprintf(stderr, "the single cabinet did not reach the race\n"); return false; }
	out = cells_of(m);
	return true;
}

// --cursor (report 13 of docs/ROADMAP.md): one cabinet on the wheel screen, with Left and Right through the menu
// steering of the program (src/games/vr/controls.h), as a player with keys or a pad has them. The test taps Right
// to the last course, then Left to the first course, then Right two times. After each tap the game must select the
// next course of the wheel. Before the correction the cursor had 3 positions, and a player reached 3 courses.
static int cursor(const model1::regions &regions, const std::vector<std::string> &names)
{
	model1 m{ model1::regions(regions) };
	m.set_drawing(false);
	rec::hints map;
	if (!read_maps(map)) return 1;
	rec::context runtime;
	runtime.attach(m.cpu(), "vr-pack-cursor");
	if (!rec::build_native(m.program_rom(), map)) { fprintf(stderr, "cannot build native code\n"); return 1; }
	m.run_cpu = [&](int n) { runtime.run(n); };
	m.reset();
	const int shown = int(names.size()), total = int(game::vr::pack_set_entries(m.program_rom()));
	game::vr::menu_steering steering;
	constexpr int TAP = 12;   // frames for one tap: 2 pressed, 10 released
	std::vector<int> taps;    // +1 Right, -1 Left
	for (int k = 0; k < shown; k++) taps.push_back(1);
	for (int k = 0; k < shown + 1; k++) taps.push_back(-1);
	taps.push_back(1); taps.push_back(1);
	int on_wheel = 0, expected = -1, faults = 0;
	std::vector<bool> reached(size_t(shown), false);
	for (int frame = 1; frame <= 9000 && on_wheel < 30 + TAP * int(taps.size()); frame++) {
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		const bool selecting = game::vr::in_course_selection(m);
		int wheel = 0x80;
		const int tap = selecting && on_wheel >= 30 ? (on_wheel - 30) / TAP : -1, tap_frame = selecting ? (on_wheel - 30) % TAP : 0;
		if (selecting) {
			const int direction = tap >= 0 && tap_frame < 2 ? taps[size_t(tap)] : 0;
			wheel = steering.update(game::vr::menu_steering::screen::course, direction < 0, direction > 0, 0x80, false, 0,
				game::vr::menu_steering::FRAME_SECONDS, shown, total);
			on_wheel++;
		}
		if (!m.set_analog_input(0, uint8_t(wheel)) || !m.set_analog_input(1, 0x30) || !m.set_analog_input(2, 0x30)) return 1;
		m.run_frame();
		if (!selecting) continue;
		const int entry = m.read8(0x501940);
		if (on_wheel == 30) {
			expected = entry;
			printf("the wheel at its centre: entry %d (%s)\n", entry, names[size_t(entry)].c_str());
		}
		if (tap >= 0 && tap_frame == TAP - 1) {   // the end of a tap
			expected = std::clamp(expected + taps[size_t(tap)], 0, shown - 1);
			const bool good = entry == expected;
			if (entry >= 0 && entry < shown) reached[size_t(entry)] = true;
			printf("tap %2d %s: wheel value %3d, the game selects entry %2d (%s)%s\n", tap + 1, taps[size_t(tap)] > 0 ? "Right" : "Left ", wheel, entry,
				entry < shown ? names[size_t(entry)].c_str() : "?", good ? "" : "  FAULT: not the next course");
			if (!good) faults++;
		}
	}
	const int count = int(std::count(reached.begin(), reached.end(), true));
	printf("courses that the cursor selected: %d of %d; faults: %d\n", count, shown, faults);
	return count == shown && !faults ? 0 : 1;
}

int main(int argc, char **argv)
{
	bool strict = false;   // --strict: an interpreter call in the linked race is a fault
	if (argc > 2 && !strcmp(argv[argc - 1], "--strict")) { strict = true; argc--; }
	if (argc < 2 || argc > 4) { fprintf(stderr, "usage: %s <pack folder> [entry] [entry of the second cabinet] [--strict] | <pack folder> --cursor\n", argv[0]); return 2; }
	const std::filesystem::path pack = argv[1];
	const auto loaded = romset::load(game::vr::COURSE_PACK, { (pack / "vr.zip").string(), (pack / "model1io.zip").string() });
	if (!loaded.ok) { fprintf(stderr, "course pack: %s\n", loaded.error.c_str()); return 1; }
	const auto names = game::vr::course_pack_names(loaded.regions);
	if (names.size() < 4) { fprintf(stderr, "course pack: no course directory\n"); return 1; }
	const int entries = int(names.size());
	const int total = int(game::vr::pack_set_entries(loaded.regions.maincpu));   // (with the hidden entries of the set)
	if (argc == 3 && !strcmp(argv[2], "--cursor")) return cursor(loaded.regions, names);
	const int entry = argc >= 3 ? std::atoi(argv[2]) : 3, second = argc >= 4 ? std::atoi(argv[3]) : -1;
	if (entry < 0 || entry >= entries || second >= entries) return 2;
	const int race_frames = getenv("VR_LINK_FRAMES") ? std::atoi(getenv("VR_LINK_FRAMES")) : 600;

	// Each cabinet has one vote. With two different votes the lowest entry wins, as in the arcade game.
	const int second_entry = second >= 0 ? second : game::vr::menu_steering::pack_entry(0x80, entries, total);
	const int winner = std::min(entry, second_entry);
	course_cells wanted;
	if (!reference_cells(loaded.regions, winner, entries, wanted)) return 1;
	printf("the course that must win the vote: %s (entry %d)\n", names[size_t(winner)].c_str(), winner);
	printf("%s (entry %d), the master's wheel; the second cabinet's wheel: %s\n", names[size_t(entry)].c_str(), entry,
		second < 0 ? "centre" : names[size_t(second)].c_str());
	print("single cabinet", wanted);

	rec::hints map;
	if (!read_maps(map)) return 1;
	std::array<std::unique_ptr<model1>, 2> machines;
	std::array<rec::context, 2> runtimes;
	std::array<game::vr::course_levels, 2> level_screens;
	for (int p = 0; p < 2; p++) {
		machines[p] = std::make_unique<model1>(model1::regions(loaded.regions));
		// VR_TEST_LEVELS=1 (GitHub issue 15): the course screen by level, as in the program
		if (getenv("VR_TEST_LEVELS") && !level_screens[p].install(*machines[p], total, entries)) { fprintf(stderr, "the course screen by level: not installed\n"); return 1; }
		runtimes[p].attach(machines[p]->cpu(), "vr-pack-link");
		if (!rec::build_native(machines[p]->program_rom(), map)) { fprintf(stderr, "cannot build native code\n"); return 1; }
		machines[p]->run_cpu = [&, p](int n) { runtimes[p].run(n); };
		machines[p]->set_drawing(false);
		machines[p]->reset();
	}
	for (int frame = 0; frame < 900; frame++)   // (the first start writes the settings memory)
		for (auto &machine : machines) machine->run_frame();
	for (int p = 0; p < 2; p++) {
		if (!game::vr::set_coin_setting(*machines[p], game::vr::FREE_PLAY) || !game::vr::set_link_player(*machines[p], p + 1)) return 1;
		// VR_TEST_RACE_TYPE=N (report 12.1 of docs/ROADMAP.md): the menu row Race type, which the program shares between the
		// cabinets of a link (0 Normal, 1 Grand Prix)
		if (const char *e = getenv("VR_TEST_RACE_TYPE")) {
			game::vr::set_machine_setting(*machines[p], game::vr::machine_setting::race_type, atoi(e));   // (false also when the value is the same)
			if (game::vr::machine_setting_value(*machines[p], game::vr::machine_setting::race_type) != atoi(e)) return 1;
		}
		// VR_TEST_CARS=N (docs/STUDY-MORE-CARS.md, step 2): the menu row Cars. A linked race must keep 16 cars.
		if (const char *e = getenv("VR_TEST_CARS")) game::vr::set_car_count(*machines[p], atoi(e));
		// VR_TEST_RELODY2=1 (docs/STUDY-RELODY2.md, the linked test): the C++ opponent driver on cabinet 1 (it drives one machine
		// at a time). The hashes of the cars at the end must be the same as with it off.
		if (p == 0 && getenv("VR_TEST_RELODY2")) game::vr::set_opponent_routine(*machines[p], true);
		machines[p]->reset();
		runtimes[p].attach(machines[p]->cpu(), "vr-pack-link");
		rec::reset_fallbacks();
	}
	linked_pair pair(*machines[0], *machines[1]);
	std::array<int, 2> racing{}, selecting{}, replicated{}, stable{}, previous_phase{ -1, -1 }, previous_menu{ -1, -1 };
	std::array<std::deque<std::array<uint32_t, 3>>, 2> sent;   // the last places that each cabinet sent
	std::array<course_cells, 2> got{};
	std::array<bool, 2> have{};
	std::array<int, 2> stops_at_start{ -1, -1 };
	std::array<float, 2> highest_factor{};
	constexpr int START_AT = 1500;
	bool ok = true;
	for (int frame = 0; frame < START_AT + 6000 + race_frames && (racing[0] < race_frames || racing[1] < race_frames); frame++) {
		const auto tick = machines[0]->link()->ticks();
		const bool start = (tick >= START_AT && tick < START_AT + 6) || (tick >= START_AT + 120 && tick < START_AT + 126);
		for (int p = 0; p < 2; p++) {
			model1 &m = *machines[p];
			level_screens[size_t(p)].frame(m);
			const uint8_t phase = m.work_ram()[0x1138];
			const bool on_wheel = phase == 0x10 && m.camera() == 0x502150;
			const int asked = p == 0 ? entry : second;
			int wheel = 0x80, gas = phase == 0x14 ? 0xff : 0x30;
			if (on_wheel) {
				selecting[p]++;
				if (asked >= 0) {
					wheel = game::vr::menu_steering::pack_wheel(asked, entries, total);
					stable[p] = m.read8(0x501940) == asked ? stable[p] + 1 : 0;
				}
				// the accelerator: when the game shows the entry asked for, or after 5 seconds
				if (p == 0 && (stable[p] >= 30 || selecting[p] >= 300)) gas = 0xff;
			}
			m.m_inputs[0] = uint8_t(~(start ? 0x10 : 0));
			m.m_inputs[1] = m.m_inputs[2] = 0xff;
			if (!m.set_analog_input(0, uint8_t(wheel)) || !m.set_analog_input(1, uint8_t(gas)) || !m.set_analog_input(2, 0x30)) return 1;
		}
		pair.run_frame();
		for (int p = 0; p < 2; p++) {
			model1 &m = *machines[p];
			const int phase = m.work_ram()[0x1138];
			if (phase != previous_phase[p]) {
				printf("cabinet %d: frame %d: phase %02x to %02x, menu entry %u, data index %u, wheel screen frames %d\n", p + 1, frame,
					previous_phase[p] & 0xff, phase, m.read8(0x501940), m.read8(0x501934), selecting[p]);
				previous_phase[p] = phase;
			}
			if (const int menu = m.read8(0x501940); menu != previous_menu[p] && phase == 0x10) {
				printf("cabinet %d: frame %d: the wheel screen shows entry %d (wheel screen frames %d, data index %u, choice flag %u)\n", p + 1, frame,
					menu, selecting[p], m.read8(0x501934), m.read8(0x501a35));
				previous_menu[p] = menu;
			}
			{
				std::array<uint32_t, 3> place{};
				for (int axis = 0; axis < 3; axis++) memcpy(&place[size_t(axis)], &m.link()->snapshot()[0x10 + 0x1e + axis * 4], 4);
				sent[size_t(p)].push_back(place);
				if (sent[size_t(p)].size() > 8) sent[size_t(p)].pop_front();
			}
			if (phase != 0x14) continue;
			racing[p]++;
			// VR_LOG_TYRES=N: each N race frames, the tyre wear of this cabinet's car (docs/OPTION-B.md, "Tyre wear"): the race
			// type (501105), the pit stops left (+1BF), the wear count (+1C0) and the wear factor (+1C2, 1 is new tyres)
			if (const char *e = getenv("VR_LOG_TYRES")) {
				const uint32_t own = m.read32(0x501320);
				if (own >= 0x400d00 && own < 0x400d00 + 16 * 0x280) {
					const float factor = std::bit_cast<float>(m.read32(own + 0x1c2));
					if (racing[p] == 1) stops_at_start[size_t(p)] = m.read8(own + 0x1bf);
					highest_factor[size_t(p)] = std::max(highest_factor[size_t(p)], factor);
					if (racing[p] % std::max(1, atoi(e)) == 0)
						printf("cabinet %d: tyres at race frame %d: race type %u, data index %u, stops left %u, wear count %d, wear factor %.5f\n", p + 1,
							racing[p], m.read8(0x501105), m.read8(0x501934), m.read8(own + 0x1bf),
							int(int16_t(m.read8(own + 0x1c0) | m.read8(own + 0x1c1) << 8)), factor);
				}
			}
			if (racing[p] == 60) { got[size_t(p)] = cells_of(m); have[size_t(p)] = true; }
			// the car of the other player, as this cabinet has it, against the place that the other cabinet sent
			const uint32_t car = m.read32(0x501324);
			if (car >= 0x400d00 && car < 0x400d00 + 16 * 0x280) {
				std::array<uint32_t, 3> remote{};
				for (int axis = 0; axis < 3; axis++) remote[size_t(axis)] = m.read32(car + 0x1e + axis * 4);
				const auto &other = sent[size_t(1 - p)];
				if (std::find(other.begin(), other.end(), remote) != other.end()) replicated[p]++;
			}
		}
	}
	for (int p = 0; p < 2; p++) {
		char who[32];
		snprintf(who, sizeof who, "cabinet %d", p + 1);
		if (!have[size_t(p)]) { printf("%s: no race (%d race frames, last phase %02x)\n", who, racing[p], previous_phase[p] & 0xff); ok = false; continue; }
		print(who, got[size_t(p)]);
		runtimes[size_t(p)].activate();
		printf("%s: %d race frames, the other car at a place that the other cabinet sent in %d frames, %zu interpreter calls\n", who, racing[p], replicated[p],
			rec::fallback_count());
		if (getenv("VR_LOG_TYRES"))
			printf("%s: tyres: pit stops at the start %d, highest wear factor %.5f\n", who, stops_at_start[size_t(p)], highest_factor[size_t(p)]);
		if (!(got[size_t(p)] == wanted)) { printf("%s: NOT the course that must win the vote\n", who); ok = false; }
		if (rec::fallback_count() && strict) ok = false;
		if (replicated[p] * 2 < racing[p]) { printf("%s: the other car is at a sent place in less than half of the race frames\n", who); ok = false; }
		{   // the cars at the end (FNV-1a over the 16 records), to compare a run with the C++ opponent driver and one without
			uint32_t hash = 2166136261u;
			for (uint32_t a = 0x400d00; a < 0x400d00 + 16 * 0x280; a++) hash = (hash ^ machines[size_t(p)]->read8(a)) * 16777619u;
			printf("%s: cars at the end: %08x\n", who, hash);
		}
		if (getenv("VR_TEST_RELODY2") && p == 0) {
			const auto c = game::vr::opponent_routine_counts();
			printf("%s: C++ opponent driver: %llu calls, %llu to the arcade code, %llu linked checks, %llu linked limits\n", who,
				(unsigned long long)c.cpp, (unsigned long long)c.declined, (unsigned long long)c.linked_checks, (unsigned long long)c.linked_limits);
			if (!c.cpp || !c.linked_checks) ok = false;
		}
		if (getenv("VR_TEST_CARS")) {   // (docs/STUDY-MORE-CARS.md, step 2: a linked race keeps 16 cars)
			const unsigned count = machines[size_t(p)]->read8(0x501114);
			printf("%s: the race has %u cars\n", who, count);
			if (count != 16) ok = false;
		}
	}
	if (have[0] && have[1] && !(got[0] == got[1])) { printf("the two cabinets have DIFFERENT courses\n"); ok = false; }
	printf("%s\n", ok ? "linked race: the two cabinets race the course that won the vote" : "linked race: FAULT");
	return ok ? 0 : 1;
}
