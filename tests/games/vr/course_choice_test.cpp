// The course screens answered for the player (docs/ROADMAP.md, M3): for every course of a pack, the
// chooser puts the course, the direction and the weather in through the game's own screens, and the
// race that starts is the one asked for.
//   vr_course_choice_test <pack folder with vr.zip and model1io.zip> [course] [--strict] [--lockstep] [--drive N]
// --strict (docs/ROADMAP.md, M5): no call may fall back to the interpreter (the pack's own map,
// assets/games/vr/vr_pack_map.txt, names the builder's routines and the storm's code in RAM).
// --lockstep: the interpreter runs beside the native code, and the RAM must be the same every frame.
// --car N (docs/ROADMAP.md, M7): the race runs with car N of the pack's car directory as the player's car.
// --drive N (docs/ROADMAP.md, M6b): the race runs for N frames at full throttle with the wheel at its
// centre, and the line gives a hash of the 16 car records at the end. Two packs with the same courses
// must give the same hash: the cars go where the road, the walls and the other cars put them.
// A pit stop (report 12 of docs/ROADMAP.md): with --autopilot, VR_PILOT_VIA (src/games/vr/autopilot.h) steers the car into
// the pit, VR_LOG_PIT=1 prints the stop, and the last line gives the pit stops of the race.
#include <bit>
#include "../../../src/games/vr/autopilot.h"
#include "../../../src/games/vr/championship.h"
#include "../../../src/games/vr/controls.h"
#include "../../../src/games/vr/course_levels.h"
#include "../../../src/games/vr/cup_table.h"
#include "../../../src/games/vr/gameplay.h"
#include "../../../src/games/vr/opponent.h"
#include "../../../src/games/vr/relody.h"
#include "../../../src/games/vr/romset.h"
#include "../../../src/games/vr/time_of_day.h"
#include "../../../src/host/backgrounds.h"
#include "../../../src/host/regions.h"
#include "../../../src/machine/model1_romset.h"
#include "../../../src/rt/native.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>
#include <cmath>

static bool strict = false, lockstep = false;
static std::string pack_folder;   // the pack's folder (its backdrop pictures are in <pack>/backdrops)
static int drive = 60;       // race frames before the test ends
static bool driven = false;  // --drive: print the cars' hash
static int view = -1;        // --view N: press the camera button N (0 to 3) at the start of the race
static int car = 0;          // --car N: the player's car is car N of the pack's car directory (docs/ROADMAP.md, M7)
static float performance = 0;   // --performance X: a study of M7: the player's performance number (car record +3C and +48)
static const char *ram_dump = nullptr;
static bool damage_log = false, phase_log = false;
static int phase_seen = -1, after_race = 0;
static bool endless_time = false;
static float rival_factor = 0;
static uint32_t rival_base[16] = {};
static uint32_t damage_seen[7] = {};
static int brake_pedal = 0xff;   // VR_TEST_BRAKE_PEDAL: the pedal value of that test
static int brake_at = -1, brake_speed = 0, brake_frames = -1;   // VR_TEST_BRAKE=N: full brake from race frame N; the frames to a stop
static int swerve_at = -1;   // VR_TEST_SWERVE=N: from race frame N the wheel is at full lock (to make a crash)
static int top_speed = 0;       // the highest speed word (+14) of the player's car in the race
// --autopilot (docs/ROADMAP.md, M7): the test drives the player's car along the line that the game's own drivers follow (the
// car record's +DD: 16-byte points with x and z as floats; docs/OPTION-B.md), and prints the frames of each lap. It drives
// only the dry race in the normal direction, and it stops when the race ends. The driver is src/games/vr/autopilot.h.
static bool autopilot = false;
static int rivals_stopped = 0, rivals_spinning = 0;   // --autopilot: frames of the 15 other drivers, summed
static int16_t rival_yaw[16] = {};
static int stopped_frames = 0;       // --autopilot: race frames after the start with the player's car at less than 5 km/h
static float lowest_height = 0, highest_height = 0, start_height = 0;   // --autopilot: the range of the height word of the player's car
// VR_TEST_RACE_TYPE=N (report 12.1 of docs/ROADMAP.md): the machine setting Race type before the start (0 Normal, 1 Grand Prix).
// VR_LOG_TYRES=N: each N race frames, the tyre wear of the player's car (docs/OPTION-B.md, "Tyre wear"), and a summary line.
static bool arcade_set = false;   // (the folder holds the regions of the arcade set itself: maincpu.bin and the others)
static int tyre_log = 0, tyre_granted = -1, tyre_worn_frames = 0;
static float tyre_highest = 0, tyre_lowest = 0;
// --autopilot (report 12 of docs/ROADMAP.md): the pit stops. The player's +1BF is the count of pit stops left, +A its handler,
// +191 its sub-state, +150 its lap-position quad. A stop counts when +1BF goes down. VR_LOG_PIT=1 prints each change of them.
static int pit_stops = 0, pit_first = -1;
static uint32_t pit_seen[4] = {};   // (VR_LOG_PIT=2: each change of the lap-position quad too)

// VR_DUMP_TILES=N with VR_DUMP_DIR (a study for batch 4b of docs/ROADMAP.md): at race frame N, the four tile maps of the
// screen's text layer as pictures (tiles-L.ppm, 512 x 512), their words (tiles.txt, a row of 64 words for each tile row),
// and each tile word from 8000 to 8FFF and from C000 to CFFF, 64 to a row (sheet-8.ppm, sheet-c.ppm). With
// VR_DUMP_PHASES=1 and VR_LOG_PHASES=1, also the maps 90 frames after each change of the phase (the names start with the
// phase). VR_AFTER_RACE=N: the frames that VR_LOG_PHASES runs after the race (2400 when not set).
static void dump_tiles(model1 &m, const std::string &dir, const std::string &tag)
{
	std::vector<uint32_t> px;
	const auto write = [&](const std::string &name) {
		if (FILE *f = fopen((dir + "/" + tag + name).c_str(), "wb")) {
			fprintf(f, "P6 512 512 255\n");
			for (uint32_t p : px) { const uint8_t rgb[3] = { uint8_t(p >> 16), uint8_t(p >> 8), uint8_t(p) }; fwrite(rgb, 1, 3, f); }
			fclose(f);
		}
	};
	for (int l = 0; l < 4; l++) { m.tilemap_image(l, px); write("tiles-" + std::to_string(l) + ".ppm"); }
	if (tag.empty())
		for (const uint16_t base : { uint16_t(0x8000), uint16_t(0xc000) }) {
			std::vector<uint16_t> words(4096);
			for (int i = 0; i < 4096; i++) words[size_t(i)] = uint16_t(base + i);
			px.resize(512 * 512);
			m.render_tiles(words.data(), 64, 64, px.data());
			write(base == 0x8000 ? "sheet-8.ppm" : "sheet-c.ppm");
		}
	if (FILE *f = fopen((dir + "/" + tag + "tiles.txt").c_str(), "w")) {
		for (uint32_t row = 0; row < 4 * 64; row++) {
			fprintf(f, "%03x:", row * 64);
			for (uint32_t x = 0; x < 64; x++) fprintf(f, " %04x", m.tile_word(row * 64 + x));
			fprintf(f, "\n");
		}
		fclose(f);
	}
}

// An example cup for the pictures of the cup table and the podium (VR_TEST_CUP_TABLE, VR_TEST_PODIUM): the Arcade Cup after
// race 2 of 3 (the player 5th, then 1st), with the names of the game's ranking table and RELODY words.
static game::vr::cup_lines example_cup(model1 &m, bool final_race)
{
	using namespace game::vr;
	championship cup;
	cup.start("Arcade Cup");
	race_result r;
	r.finished = true;
	for (int d = 0; d < ARCADE_CARS; d++) r.places[size_t(d)] = d == 0 ? 4 : d <= 4 ? d - 1 : d;
	cup.add(r);
	if (final_race) {
		for (int d = 0; d < ARCADE_CARS; d++) r.places[size_t(d)] = d == 0 ? 0 : d <= 4 ? d + 11 : d - 4;
		cup.add(r);
	}
	const auto before = cup.standings();
	for (int d = 0; d < ARCADE_CARS; d++) r.places[size_t(d)] = d == 0 ? 0 : d <= 4 ? d + 11 : d - 4;
	cup.add(r);
	std::array<int, MOST_CARS> opinions{};
	for (int d = 1; d < 16; d++) opinions[size_t(d)] = d % 3 == 0 ? -30 : d % 3 == 1 ? 25 : 0;
	return make_cup_lines("Arcade Cup", final_race ? 3 : 2, 3, before, cup.standings(), short_driver_names(m, {}), &opinions, !final_race);
}

static bool race(const model1::regions &regions, const std::vector<std::string> &names, int course, int reverse, int rain)
{
	model1 m{ model1::regions(regions) };
	// (the study log of gameplay.cpp needs the drawing, and so do VR_SHOT_AFTER and VR_SHOT_RACE)
	m.set_drawing(getenv("VR_LOG_CAR_OBJECTS") != nullptr || getenv("VR_SHOT_AFTER") != nullptr || getenv("VR_SHOT_RACE") != nullptr || getenv("VR_SHOT_FRAMES") != nullptr);
	// VR_SHOT_ASPECT=W/H as a number, for example 1.7778 (report 7.1): the pictures are wide, as in the host, with the HUD
	// pinned to the edges (model1::pin_hud_tiles).
	if (const char *e = getenv("VR_SHOT_ASPECT")) m.set_aspect(float(atof(e)));
	// VR_SHOT_SCALE=N (report 20 of docs/ROADMAP.md): the pictures at N times the arcade's size, as the host draws above 1x.
	// The pack's backdrop pictures then take the place of the tile backdrops of its courses, as in the host;
	// VR_NO_BACKDROPS=1: the tiles, as before report 20.
	if (const char *e = getenv("VR_SHOT_SCALE")) m.set_render_scale(atoi(e));
	// VR_SKY_FILTER=1: Background filtering on (Display > Quality, off by default): above 1x the courses then draw their
	// sky from the hi-res panorama, not from the tiles (sky_replay_only)
	if (getenv("VR_SKY_FILTER")) m.set_sky_filter(true);
	// VR_TIME_OF_DAY=dawn (and so on, docs/STUDY-SKY.md): the race in the colours of that time (VR_TIME_STRENGTH scales the
	// grade). VR_SHOT_SATURATION=N: the saturation at N percent. Both change only the drawing.
	if (const char *e = getenv("VR_TIME_OF_DAY"); e && game::vr::time_of_day_from(e) >= 0)
		m.set_colour_grade(game::vr::time_of_day_grade(game::vr::time_of_day_from(e)));
	if (const char *e = getenv("VR_SHOT_SATURATION")) m.set_saturation(atoi(e));
	if ((getenv("VR_SHOT_AFTER") || getenv("VR_SHOT_RACE") || getenv("VR_SHOT_FRAMES")) && !getenv("VR_NO_BACKDROPS"))
		fprintf(stderr, "backdrop pictures: %d\n", pack_backdrops::load(m, pack_folder + "/backdrops"));
	std::unique_ptr<model1> reference;
	if (lockstep) {
		reference = std::make_unique<model1>(model1::regions(regions));
		reference->set_drawing(false);
		reference->reset();
	}
	if (car) {   // (as the game's host does at its start: the car's pointers go with the standalone car colour's hook)
		game::vr::enable_standalone_car_color(m);
		game::vr::set_car(m, car > 0 ? car : 0);
		// (the other drivers' cars from the directory too; VR_TEST_RIVAL_CARS=2: the player's car for each, batch 9)
		const int rival_mode = getenv("VR_TEST_RIVAL_CARS") ? atoi(getenv("VR_TEST_RIVAL_CARS")) : 1;
		game::vr::set_rival_cars(m, rival_mode);
		fprintf(stderr, "car %d: its top speed is %.3f of the arcade car's\n", car, game::vr::player_car_speed_share(m));
		if (reference) {
			game::vr::enable_standalone_car_color(*reference);
			game::vr::set_car(*reference, car > 0 ? car : 0);
			game::vr::set_rival_cars(*reference, rival_mode);
		}
	}
	// VR_TEST_RULES=CLOCK,LAPS (reports 5, 9 and 11 of docs/ROADMAP.md): the race clock (0 for the car, 1 the arcade's,
	// 2 no time limit) and the laps of the race, as the menu's rows set them.
	if (const char *e = getenv("VR_TEST_RULES")) {
		int clock = 0, laps = 0;
		sscanf(e, "%d,%d", &clock, &laps);
		game::vr::set_race_rules(m, clock, laps);
		if (reference) game::vr::set_race_rules(*reference, clock, laps);
	}
	// VR_TEST_CARS=N (docs/STUDY-MORE-CARS.md, step 2): the menu row Cars, 16 to 40, in a pack with room for 40 cars. A test
	// can also give 1 to 15: 1 races the player's car alone (docs/ROADMAP.md, the test driver's pace).
	if (const char *e = getenv("VR_TEST_CARS")) {
		game::vr::set_test_car_count(m, atoi(e));
		if (reference) game::vr::set_test_car_count(*reference, atoi(e));
	}
	// VR_TEST_TIME_TRIAL=1 (docs/ROADMAP.md, "A time trial"): the Cars row "Time trial". VR_TEST_TRIAL_BEST=N gives a best lap of
	// N frames before the race, as the host does from time_trial.txt.
	if (getenv("VR_TEST_TIME_TRIAL")) {
		game::vr::set_time_trial(m, true);
		if (reference) game::vr::set_time_trial(*reference, true);
		if (const char *e = getenv("VR_TEST_TRIAL_BEST"))
			std::static_pointer_cast<game::vr::gameplay_state>(m.game_state())->standings.trial_best.lap = atoi(e);
	}
	// VR_TEST_LEVELS=1 (GitHub issue 15): the course screen by level, as in the program. VR_TEST_LEVELS=2: the cursor of the
	// player also visits each course with Left, Right and the gear lever, and the test ends there.
	// (before the recompiler reads the ROM)
	game::vr::set_straight_starts(m, names);
	if (reference) game::vr::set_straight_starts(*reference, names);
	game::vr::course_levels level_screen, level_screen_reference;
	const int level_test = getenv("VR_TEST_LEVELS") ? atoi(getenv("VR_TEST_LEVELS")) : 0;
	const int pack_total = int(game::vr::pack_set_entries(m.program_rom()));
	if (level_test) {
		const bool done = level_screen.install(m, pack_total, int(names.size())) &&
			(!reference || level_screen_reference.install(*reference, pack_total, int(names.size())));
		if (!done) { fprintf(stderr, "the course screen by level: not installed\n"); return false; }
	}
	rec::hints map;
	if (!map.read("assets/games/vr/vr_map.txt") || !map.read("assets/games/vr/vr_pack_map.txt")) { fprintf(stderr, "cannot read the native maps\n"); return false; }
	rec::attach(m.cpu(), "vr-course-choice-test");
	rec::native_stats stats;
	if (!rec::build_native(m.program_rom(), map, &stats)) { fprintf(stderr, "cannot build native code\n"); return false; }
	m.run_cpu = [](int cycles) { rec::run(cycles); };
	// VR_TEST_RELODY2=1 (docs/STUDY-RELODY2.md, M12): the C++ opponent driver (the whole routine) in place of the arcade code. The
	// cars after the race must be the same as without it, and the line gives how many calls the C++ code did.
	const bool relody2 = getenv("VR_TEST_RELODY2") != nullptr;
	if (relody2) {
		game::vr::set_opponent_routine(m, true);
		game::vr::reset_opponent_routine_counts();
		// (--lockstep: the interpreter runs the parts that the C++ code does as one step, so it takes each interrupt at
		// the same place. Then the RAM of the two machines must be the same on each frame. Step 2 of the study.)
		if (reference) game::vr::set_opponent_reference(*reference, true);
	}
	m.reset();
	if (const char *e = getenv("VR_TEST_RACE_TYPE")) {   // (the first start writes the settings memory; the game reads it at a start)
		for (int frame = 0; frame < 900; frame++) m.run_frame();
		game::vr::set_machine_setting(m, game::vr::machine_setting::race_type, atoi(e));   // (false also when the value is the same)
		if (game::vr::machine_setting_value(m, game::vr::machine_setting::race_type) != atoi(e)) { fprintf(stderr, "cannot set the race type\n"); return false; }
		rec::attach(m.cpu(), "vr-course-choice-test");
		m.reset();
		rec::reset_fallbacks();
	}
	// VR_TEST_CAR_COLOR=N (GitHub issue 5): the standalone car colour of the machine settings, 1 to 7, as the menu's colour row
	// sets it. The ghost of a time trial with the F-1 must have this colour too.
	if (const char *e = getenv("VR_TEST_CAR_COLOR")) {
		for (int frame = 0; frame < 900; frame++) m.run_frame();
		game::vr::set_machine_setting(m, game::vr::machine_setting::car_color, atoi(e));
		if (game::vr::machine_setting_value(m, game::vr::machine_setting::car_color) != atoi(e)) { fprintf(stderr, "cannot set the car colour\n"); return false; }
		rec::attach(m.cpu(), "vr-course-choice-test");
		m.reset();
		rec::reset_fallbacks();
	}
	tyre_log =getenv("VR_LOG_TYRES") ? std::max(1, atoi(getenv("VR_LOG_TYRES"))) : 0;
	tyre_granted = -1;
	tyre_worn_frames = 0;
	tyre_highest = 0;
	tyre_lowest = 2;
	game::vr::menu_steering cursor;
	std::vector<int> visited(names.size());
	int cursor_frames = 0;
	game::vr::course_chooser chooser;
	chooser.set({ level_test == 2 ? -1 : course, reverse, rain }, int(names.size()));
	int racing = 0, selecting = 0;
	stopped_frames = rivals_stopped = rivals_spinning = 0;
	bool ok = true;
	game::vr::autopilot pilot;
	game::vr::race_watcher watcher;   // (docs/ROADMAP.md, M8: the places at the race's end)
	// VR_TEST_RELODY (docs/ROADMAP.md, M9): the events between the player and each driver, and the opinions at the end;
	// VR_TEST_RELODY=opinions (15 numbers, as the settings line) gives the opinions at the start and turns the pace on
	game::vr::relody_observer relody_watch;
	game::vr::relody_pacer relody_pace, relody_pace_reference;
	game::vr::relody_opinions opinions;
	const char *relody = getenv("VR_TEST_RELODY");
	const bool relody_acts = relody && strchr(relody, ',');
	if (relody_acts) opinions = game::vr::relody_opinions::from_text(relody);
	// VR_TEST_RELODY2=2: also the behaviour changes of level 2 (step 6 of the study) that VR_TEST_BEHAVIOUR names (a list of
	// mistakes, defend, attack, give_room; the default: mistakes), with the opinions of VR_TEST_RELODY
	game::vr::opponent_behaviour behaviour;
	if (relody2 && atoi(getenv("VR_TEST_RELODY2")) == 2) {
		const std::string named = getenv("VR_TEST_BEHAVIOUR") ? getenv("VR_TEST_BEHAVIOUR") : "mistakes";
		behaviour.mistakes = named.find("mistakes") != std::string::npos;
		behaviour.defend = named.find("defend") != std::string::npos;
		behaviour.attack = named.find("attack") != std::string::npos;
		behaviour.give_room = named.find("give_room") != std::string::npos;
	}
	behaviour.opinions = opinions.value;
	behaviour.mistake_opinions = opinions.value;
	game::vr::set_opponent_behaviour(behaviour);
	// The measure of the behaviour changes: race frames with a driver near in front of the player (2 to 30 ahead, 9 to the
	// side), with one in the lane of the player (3 to the side at most), and with one close behind (2 to 20 behind, 9 to the side)
	int near_front_frames = 0, lane_front_frames = 0, near_behind_frames = 0;
	int relody_counts[7] = {};
	double near_side = 0;   // the sum of how far to the side the nearest driver in front of the player is, and its frames
	int near_frames = 0;
	if (getenv("VR_TEST_RELODY_NO_LINES")) relody_pace.lines = relody_pace_reference.lines = false;
	pilot.tune_from_environment();
	damage_log = getenv("VR_LOG_DAMAGE") != nullptr;
	phase_log = getenv("VR_LOG_PHASES") != nullptr;
	endless_time = getenv("VR_TEST_TIME") != nullptr;
	if (const char *e = getenv("VR_TEST_RIVALS")) rival_factor = float(atof(e));
	ram_dump = getenv("VR_RAM_DUMP");
	if (const char *e = getenv("VR_TEST_SWERVE")) swerve_at = atoi(e);
	if (const char *e = getenv("VR_TEST_BRAKE")) brake_at = atoi(e);
	if (const char *e = getenv("VR_TEST_BRAKE_PEDAL")) brake_pedal = atoi(e);
	const int after_limit = getenv("VR_AFTER_RACE") ? atoi(getenv("VR_AFTER_RACE")) : 2400;
	int phase_frame = -1;   // (VR_DUMP_PHASES: the frame of the last phase change)
	for (int frame = 1; frame <= 7000 + drive + (phase_log ? after_limit : 0) && racing < drive && ok; frame++) {
		chooser.frame(m);
		if (frame == 1 && getenv("VR_TEST_STANDINGS") && !atoi(getenv("VR_TEST_STANDINGS")))   // (report 7: the list off)
			for (model1 *machine : { &m, reference.get() })
				if (auto state = machine ? std::dynamic_pointer_cast<game::vr::gameplay_state>(machine->game_state()) : nullptr)
					state->standings.enabled = false;
		const uint8_t phase = m.work_ram()[0x1138];
		// VR_LOG_SELECT=1 (his report of 2026-12-02: the wheel does not change the direction and the weather): on the select
		// screens, each change of the sub-screen byte (0x502295) with the camera and in_course_selection
		if (getenv("VR_LOG_SELECT") && phase == 0x10) {
			static int seen = -1;
			const int key = m.read8(0x502295) << 1 | int(game::vr::in_course_selection(m));
			if (key != seen) {
				seen = key;
				fprintf(stderr, "select: frame %d sub-screen %u camera %06x in_course_selection %d\n", frame, m.read8(0x502295),
					m.camera(), int(game::vr::in_course_selection(m)));
			}
		}
		if (phase_log && phase != phase_seen) {   // VR_LOG_PHASES: each change of the game's phase, and 2400 frames after the race
			const uint32_t player = m.read32(0x501320);
			fprintf(stderr, "phase: frame %d (race frame %d): %02x to %02x, player position %d, time left %d\n", frame, racing, phase_seen, phase,
				player >= 0x400d00 && player < 0x403500 ? m.read8(player + 0x123) + 1 : 0, int(int32_t(m.read32(0x50116c))));
			phase_seen = phase;
			phase_frame = frame;
		}
		// VR_LOG_PLAYER=1 (docs/STUDY-PROPS.md, section 8): the player's place (x, z) and its tile cell each 20 race frames (N > 1: each N), to find
		// the frames that pass a prop
		if (getenv("VR_LOG_PLAYER") && phase == 0x14 && racing > 0 && racing % (atoi(getenv("VR_LOG_PLAYER")) > 1 ? atoi(getenv("VR_LOG_PLAYER")) : 20) == 0) {
			const uint32_t own = m.read32(0x501320);
			fprintf(stderr, "player: race frame %d x %+9.2f z %+9.2f cell %u yaw %04x quad direction %04x\n", racing,
				std::bit_cast<float>(m.read32(own + 0x1e)), std::bit_cast<float>(m.read32(own + 0x26)), m.read16(own + 0x34),
				m.read8(own + 0x36) | m.read8(own + 0x37) << 8, m.read8(own + 0xeb) | m.read8(own + 0xec) << 8);
		}
		// VR_LOG_GRID=1 (GitHub issue 12): the heading fields of the player and of two other cars, from the grid to the start, at each change
		if (getenv("VR_LOG_GRID") && phase >= 0x12 && phase <= 0x14 && racing < 40) {
			if (atoi(getenv("VR_LOG_GRID")) > 1 && racing < 6) {   // (2: the whole record of the player)
				fprintf(stderr, "record: %02x %d", phase, racing);
				for (uint32_t at = 0; at < 0x280; at += 2) fprintf(stderr, " %04x", m.read16(m.read32(0x501320) + at));
				fprintf(stderr, "\n");
			}
			static std::map<uint32_t, std::string> last;
			for (uint32_t k : { 0u, 1u, 15u }) {
				const uint32_t car = 0x400d00 + 0x280 * k;
				char line[160];
				snprintf(line, sizeof line, "car %u%s x %.2f z %.2f +2c %04x +36 %04x +4e %04x +6e %04x +eb %04x", k, car == m.read32(0x501320) ? " (player)" : "",
					std::bit_cast<float>(m.read32(car + 0x1e)), std::bit_cast<float>(m.read32(car + 0x26)), m.read16(car + 0x2c), m.read16(car + 0x36),
					m.read16(car + 0x4e), m.read16(car + 0x6e), m.read8(car + 0xeb) | m.read8(car + 0xec) << 8);
				if (last[car] != line) fprintf(stderr, "grid: phase %02x race frame %d %s\n", phase, racing, line);
				last[car] = line;
			}
		}
		// VR_LOG_WRONG_WAY=1 (GitHub issue 8, report 4): each race frame where the game's wrong-way test holds for the player. The
		// test (boot 0xff4c9e) shows its warning when the yaw (+0x36) is within 0x800 of the opposite of the direction of the car's
		// quad, which the car keeps at +0xeb (turned half a turn in a reverse race)
		if (getenv("VR_LOG_WRONG_WAY") && phase == 0x14 && racing > 0) {
			const uint32_t own = m.read32(0x501320);
			const uint16_t yaw = uint16_t(m.read8(own + 0x36) | m.read8(own + 0x37) << 8);
			const uint16_t dir = uint16_t(m.read8(own + 0xeb) | m.read8(own + 0xec) << 8);
			const int off = int(int16_t(uint16_t(yaw - dir - 0x8000)));
			if (std::abs(off) <= 0x800)
				fprintf(stderr, "wrong way: race frame %d x %+9.2f z %+9.2f yaw %04x quad direction %04x\n", racing,
					std::bit_cast<float>(m.read32(own + 0x1e)), std::bit_cast<float>(m.read32(own + 0x26)), yaw, dir);
		}
		// VR_LOG_BUDGET=1 (docs/STUDY-PROPS.md, the survey): in the race, the polygon records of each frame (0x5011A0) against
		// the budget (0x5011B0). Each 600 race frames: the largest count, the 95th percentile and the frames over the budget.
		if (getenv("VR_LOG_BUDGET") && phase == 0x14 && racing > 0) {
			static std::vector<uint32_t> used;
			static int over = 0;
			const uint32_t count = m.read32(0x5011a0), budget = m.read32(0x5011b0);
			used.push_back(count);
			over += count > budget;
			if (racing % 600 == 0) {
				std::vector<uint32_t> sorted = used;
				std::sort(sorted.begin(), sorted.end());
				fprintf(stderr, "budget: race frames %d to %d: largest %u, p95 %u, median %u, budget %u, frames over %d\n",
					racing - int(used.size()) + 1, racing, sorted.back(), sorted[sorted.size() * 95 / 100], sorted[sorted.size() / 2],
					budget, over);
				used.clear();
				over = 0;
			}
		}
		// VR_SHOT_AFTER=N with VR_DUMP_DIR (the study of the finish scene, batch 4b): after the race, the drawn picture each
		// N frames, as shot-FRAME-PHASE.ppm
		// VR_SHOT_RACE=N[,N...]: the same picture at each of these race frames
		const char *after = getenv("VR_SHOT_AFTER"), *at = getenv("VR_SHOT_RACE");
		const auto shot_now = [&] {
			for (const char *c = at; c && *c; c = strchr(c, ',') ? strchr(c, ',') + 1 : "")
				if (atoi(c) == racing) return true;
			return false;
		};
		// VR_SHOT_FRAMES=N[,N...]: the same picture at each of these frames of the test, in any phase (the menu screens too)
		const char *frames = getenv("VR_SHOT_FRAMES");
		const auto shot_frame = [&] {
			for (const char *c = frames; c && *c; c = strchr(c, ',') ? strchr(c, ',') + 1 : "")
				if (atoi(c) == frame) return true;
			return false;
		};
		static int shot_racing = -1;   // (one picture for each race frame)
		if (getenv("VR_DUMP_DIR") && (shot_frame() || (after && racing > 600 && phase != 0x14 && frame % std::max(1, atoi(after)) == 0) ||
			(at && phase == 0x14 && racing != shot_racing && shot_now() && (shot_racing = racing) >= 0))) {
			// VR_LOG_CAR_PLACES=1 (report 4): with each picture, each car's model pointer and its distance from the player
			if (getenv("VR_LOG_CAR_PLACES")) {
				const uint32_t own = m.read32(0x501320);
				const auto at_ = [&](uint32_t r, uint32_t o) { return std::bit_cast<float>(m.read32(r + o)); };
				for (uint32_t k = 0; k < 16; k++) {
					const uint32_t r = 0x400d00 + 0x280 * k;
					fprintf(stderr, "places: frame %d car %2u%s model %06x dx %+8.2f dz %+8.2f\n", frame, k, r == own ? " (player)" : "",
						m.read32(r + 0x18), at_(r, 0x1e) - at_(own, 0x1e), at_(r, 0x26) - at_(own, 0x26));
				}
			}
			const bitmap_rgb32 &b = m.frame();
			char name[64];
			snprintf(name, sizeof name, "/shot-%05d-%02x.ppm", frame, phase);
			fprintf(stderr, "shot%s: machine frame %llu (for M1_PICK)\n", name, (unsigned long long)m.frame_number());
			if (b.width() > 0)
				if (FILE *f = fopen((std::string(getenv("VR_DUMP_DIR")) + name).c_str(), "wb")) {
					fprintf(f, "P6 %d %d 255\n", b.width(), b.height());
					for (int y = 0; y < b.height(); y++)
						for (int x = 0; x < b.width(); x++) { const uint32_t p = b.pix(y, x); const uint8_t rgb[3] = { uint8_t(p >> 16), uint8_t(p >> 8), uint8_t(p) }; fwrite(rgb, 1, 3, f); }
					fclose(f);
				}
		}
		if (getenv("VR_DUMP_PHASES") && getenv("VR_DUMP_DIR") && racing > 600 &&
			(frame == phase_frame + 90 || (phase == 0x20 && (frame == phase_frame + 600 || frame == phase_frame + 1200)))) {
			char tag[32];   // (the podium of phase 20 changes its text: also at 600 and 1,200 frames)
			snprintf(tag, sizeof tag, frame == phase_frame + 90 ? "phase-%02x-" : "phase-%02x-%d-", phase, frame - phase_frame);
			dump_tiles(m, getenv("VR_DUMP_DIR"), tag);
		}
		if (autopilot && racing > 600 && phase != 0x14 && (!phase_log || ++after_race > after_limit)) break;   // (the race ended: the laps so far are the result)
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		// VR_TEST_HOLD_START (report 2.1 of docs/ROADMAP.md): Start is held on the course screen, which is the arcade's way
		// to choose the manual transmission of 7 gears. A manual car that never shifts stays in its first gear.
		if (getenv("VR_TEST_HOLD_START") && chooser.current() == game::vr::course_chooser::screen::course) m.m_inputs[0] &= uint8_t(~0x10);
		// VR_TEST_CUP_TABLE=N (report 2.4, with VR_LOG_PHASES): after the race the cup table gets two test lines, as after a
		// race of a cup, and the test presses Start N frames after the RESULT screen (phase 1C) starts. The screen must stay
		// until then (src/games/vr/cup_table.h).
		if (const char *e = getenv("VR_TEST_CUP_TABLE"); e && racing > 600) {
			static bool given = false;
			if (auto state = std::dynamic_pointer_cast<game::vr::gameplay_state>(m.game_state()); state && !given && phase != 0x14) {
				const auto example = example_cup(m, false);
				state->cup.show(example.lines, example.player_line);
				given = true;
			}
			if (phase == 0x1c && frame >= phase_frame + atoi(e) && frame < phase_frame + atoi(e) + 6) m.m_inputs[0] &= uint8_t(~0x10);
		}
		// VR_TEST_RELODY_MARKS=N (report 3): the list shows the RELODY marks of test opinions (the drivers 1 to 7 Cold, 8 to 15
		// Friendly), and at race frame N a note shows for 4 seconds
		if (const char *e = getenv("VR_TEST_RELODY_MARKS"); e && phase == 0x14)
			if (auto state = std::dynamic_pointer_cast<game::vr::gameplay_state>(m.game_state())) {
				state->standings.marks = true;
				for (int d = 1; d < 16; d++) state->standings.opinions[size_t(d)] = d < 8 ? -20 : 20;
				if (racing == atoi(e)) state->standings.show_note(state->standings.short_name(3) + ": a clean pass, +8 (Cold, -14)");
			}
		// VR_TEST_PODIUM=1 (report 2.5, with VR_LOG_PHASES): after the race the table gets podium lines, as at the end of a cup
		// in the top three. The podium (phases 1F and 20) must come after phase 1A also when the player did not win.
		if (getenv("VR_TEST_PODIUM") && racing > 600) {
			static bool given = false;
			if (auto state = std::dynamic_pointer_cast<game::vr::gameplay_state>(m.game_state()); state && !given && phase != 0x14) {
				const auto example = example_cup(m, true);   // (the podium lines as the host makes them: the cup's top three)
				std::vector<std::string> podium{ "ARCADE CUP  CHAMPION", "" };
				for (size_t i = 2; i < 5 && i < example.lines.size(); i++) podium.push_back(example.lines[i].substr(0, 18));
				state->cup.show_podium(podium);
				given = true;
			}
		}
		if (view >= 0 && racing >= 20 && racing < 26) {   // (gameplay.cpp, camera_cycle: the four VR buttons)
			constexpr uint8_t system[4] = { 0x40, 0x20, 0, 0x80 };
			m.m_inputs[0] &= uint8_t(~system[view]);
			if (view == 2) m.m_inputs[1] &= uint8_t(~0x01);
		}
		int wheel = chooser.wheel() >= 0 ? chooser.wheel() : 128;
		int gas = chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30, brake = 0x30;
		static const bool parked = getenv("VR_TEST_PARK") != nullptr;   // (a study of the other drivers: the player's car stays on the grid)
		if (autopilot && phase == 0x14 && racing > 30 && !parked) pilot.drive(m, racing, wheel, gas, brake);
		if (parked && phase == 0x14) gas = 0, brake = 0xff;
		if (swerve_at >= 0 && phase == 0x14 && racing >= swerve_at && racing < swerve_at + 40) wheel = getenv("VR_TEST_SWERVE_TO") ? atoi(getenv("VR_TEST_SWERVE_TO")) : 40;
		// (VR_TEST_BRAKE_FOR=N: the brake only for N frames, to make one lap slow)
		static const int brake_for = getenv("VR_TEST_BRAKE_FOR") ? atoi(getenv("VR_TEST_BRAKE_FOR")) : -1;
		if (brake_at >= 0 && phase == 0x14 && racing >= brake_at && (brake_for < 0 || racing < brake_at + brake_for)) { gas = 0x30; brake = brake_pedal; }
		if (!m.set_analog_input(0, uint8_t(wheel)) || !m.set_analog_input(1, uint8_t(gas)) ||
			!m.set_analog_input(2, uint8_t(brake))) { fprintf(stderr, "missing I/O board\n"); return false; }
		// (pictures of race frames only: the drawing is on for the 40 frames before each one, which the sky and the smooth motion
		// need. The frames before the race and between the pictures are then 10 to 100 times faster.)
		static const bool sparse = getenv("VR_SHOT_RACE") && !getenv("VR_SHOT_AFTER") && !getenv("VR_SHOT_FRAMES") && !getenv("VR_LOG_CAR_OBJECTS") && !getenv("VR_DRAW_ALL");
		if (sparse) {
			bool near = false;
			for (const char *c = getenv("VR_SHOT_RACE"); c && *c; c = strchr(c, ',') ? strchr(c, ',') + 1 : "")
				near |= phase == 0x14 && racing <= atoi(c) + 1 && racing + 40 >= atoi(c);
			m.set_drawing(near);
		}
		// VR_TEST_FREE_CAM="x,y,z,yaw,pitch" (GitHub issue 11): the free camera in the race, moved from the camera of the view (degrees)
		if (static const char *free_cam = getenv("VR_TEST_FREE_CAM"); free_cam && phase == 0x14 && racing == 40) {
			model1::free_cam_pose pose;
			sscanf(free_cam, "%f,%f,%f,%f,%f", &pose.position[0], &pose.position[1], &pose.position[2], &pose.yaw, &pose.pitch);
			pose.yaw *= 3.14159265f / 180; pose.pitch *= 3.14159265f / 180;
			m.set_free_cam(true);
			m.set_free_cam_pose(pose);
		}
		static const bool old_walls = getenv("VR_TEST_OLD_WALLS") != nullptr;   // (a study: the walls with no help of the program)
		if (!old_walls) {
			if (game::vr::keep_inside_walls(m) && getenv("VR_LOG_WALL")) fprintf(stderr, "wall: race frame %d: put back\n", racing);
			if (reference) game::vr::keep_inside_walls(*reference);
		}
		if (level_test) {
			level_screen.frame(m);
			if (reference) level_screen_reference.frame(*reference);
			static int last_seen = -1;
			const int seen = m.read8(0x501940);
			static int same = 0;
			same = seen == last_seen ? same + 1 : 0;
			const auto now = level_screen.shown(m);
			if (game::vr::in_course_wheel(m) && same >= 5 && m.read8(0x501942) == seen && size_t(seen) < names.size() &&
				now[size_t(level_screen.levels()[size_t(seen)])] != seen) {
				fprintf(stderr, "the course screen by level: %s is not in the place of its level\n", names[size_t(seen)].c_str());
				ok = false;
			}
			last_seen = seen;
			if (level_test == 2 && game::vr::in_course_wheel(m)) {
				// the mode byte 503002 can have the test menu's value on this screen: the cursor must work then too
				uint8_t &mode = m.work_ram()[0x3002];
				const uint8_t kept_mode = mode;
				mode = 18;
				if (!game::vr::in_course_wheel(m)) { fprintf(stderr, "the course screen by level: the mode byte 18 stops the cursor\n"); ok = false; }
				mode = kept_mode;
				// a tap each 12 frames: to Beginner, each course of the level with the gear lever, then the next level
				static std::vector<std::pair<int, int>> taps;
				if (!cursor_frames) {
					taps.assign(2, { -1, 0 });
					for (int l = 0; l < 3; l++) {
						const auto &levels = level_screen.levels();
						taps.insert(taps.end(), size_t(std::count(levels.begin(), levels.end(), l)), { 0, l == 1 ? -1 : 1 });
						taps.push_back({ 1, 0 });
					}
				}
				const size_t k = size_t(cursor_frames / 12);
				const bool down = cursor_frames % 12 < 4 && k < taps.size();
				game::vr::menu_steering::level_choice by_level{ &level_screen.levels(), now, down && taps[k].second > 0, down && taps[k].second < 0 };
				wheel = cursor.update(game::vr::menu_steering::screen::course, down && taps[k].first < 0, down && taps[k].first > 0, 128, false, 0,
					game::vr::menu_steering::FRAME_SECONDS, int(names.size()), pack_total, &by_level);
				gas = 0x30;
				level_screen.choose(m, cursor.chosen());
				if (reference) level_screen_reference.choose(*reference, cursor.chosen());
				m.set_analog_input(0, uint8_t(wheel));   // (the reference gets the same values below)
				m.set_analog_input(1, uint8_t(gas));
				if (cursor_frames % 12 == 11 && size_t(seen) < names.size()) {
					visited[size_t(seen)]++;
					// a level keeps its course while the cursor is on another level
					static game::vr::course_levels::shown_courses kept{ -1, -1, -1 };
					const auto places = level_screen.shown(m);
					const int own = level_screen.levels()[size_t(seen)];
					for (int l = 0; l < 3; l++) {
						if (l != own && kept[size_t(l)] >= 0 && places[size_t(l)] != kept[size_t(l)]) {
							fprintf(stderr, "the course screen by level: level %d lost its course\n", l);
							ok = false;
						}
						kept[size_t(l)] = places[size_t(l)];
					}
					if (cursor_frames / 12 < int(taps.size())) fprintf(stderr, "cursor: %s (level %d)\n", names[size_t(seen)].c_str(), level_screen.levels()[size_t(seen)]);
				}
				if (++cursor_frames > int(taps.size() + 1) * 12) {
					const bool all = std::count(visited.begin(), visited.end(), 0) == 0;
					printf("the course screen by level: the cursor visited %s\n", all ? "each course" : "NOT each course");
					return ok && all;
				}
			}
		}
		m.run_frame();
		if (tyre_log && (m.work_ram()[0x1138] == 0x12 || m.work_ram()[0x1138] == 0x14)) {
			// the race type (501105), the course's data index (501934), and of the player's car: the pit stops left (+1BF), the
			// wear count (+1C0), the wear factor (+1C2, a float: 1 is new tyres) and the grip (+164)
			const uint32_t player = m.read32(0x501320);
			if (player >= 0x400d00 && player < 0x400d00 + 16 * 0x280) {
				const bool grid = m.work_ram()[0x1138] == 0x12;
				const float factor = std::bit_cast<float>(m.read32(player + 0x1c2));
				if (!grid) {
					if (tyre_granted < 0) tyre_granted = m.read8(player + 0x1bf);
					tyre_highest = std::max(tyre_highest, factor);
					tyre_lowest = std::min(tyre_lowest, factor);
					if (factor != 1.0f) tyre_worn_frames++;
				}
				if ((grid && phase != 0x12) || (!grid && racing % tyre_log == 0))
					fprintf(stderr, "tyres: %s frame %d: race type %u, data index %u, stops left %u, wear count %d, wear factor %.5f, grip %d, speed %d\n",
						grid ? "grid" : "race", racing, m.read8(0x501105), m.read8(0x501934), m.read8(player + 0x1bf),
						int(int16_t(m.read8(player + 0x1c0) | m.read8(player + 0x1c1) << 8)), factor,
						int(int16_t(m.read8(player + 0x164) | m.read8(player + 0x165) << 8)),
						m.read8(player + 0x14) | m.read8(player + 0x15) << 8);
			}
		}
		if (m.work_ram()[0x1138] == 0x14) {
			const uint32_t player = m.read32(0x501320);
			if (player >= 0x400d00 && player < 0x400d00 + 16 * 0x280) {
				if (const char *e = getenv("VR_LOG_RIVAL"); e && racing % 20 == 0) {   // a study: one car record over the race
					const uint32_t other = 0x400d00 + uint32_t(atoi(e)) * 0x280;
					uint32_t bx = m.read32(other + 0x1e), bz = m.read32(other + 0x26);
					float fx, fz;
					memcpy(&fx, &bx, 4); memcpy(&fz, &bz, 4);
					fprintf(stderr, "rival: race frame %d at (%.0f, %.0f) speed %d, line %06x point %u of %u, place %u, bytes 1ab..1c0:", racing, fx, fz,
						m.read8(other + 0x14) | m.read8(other + 0x15) << 8, m.read32(other + 0xdd), (m.read8(other + 0xe1) | m.read8(other + 0xe2) << 8) / 16,
						m.read8(other + 0xe3) | m.read8(other + 0xe4) << 8, m.read8(other + 0x123) + 1);
					for (int b = 0x1ab; b < 0x1c1; b++) fprintf(stderr, " %02x", m.read8(other + uint32_t(b)));
					fprintf(stderr, "\n");
				}
				// VR_LOG_STANDINGS=N (a study for batch 4b of docs/ROADMAP.md): each N race frames, for each car record, the
				// progress word +A6 that the rank sort (FEA597) uses, the place +123, the byte +70, and the records in front
				// (+198) and behind (+19C).
				if (const char *e = getenv("VR_LOG_STANDINGS"); e && racing % std::max(1, atoi(e)) == 0) {
					const auto index = [](uint32_t a) { return a >= 0x400d00 && a < 0x400d00 + 16 * 0x280 ? int((a - 0x400d00) / 0x280) : -1; };
					fprintf(stderr, "standings: race frame %d player %d:", racing, index(player));
					for (uint32_t r = 0; r < 16; r++) {
						const uint32_t c = 0x400d00 + r * 0x280;
						fprintf(stderr, " %u=%u/%u/%02x/%d/%d", r, m.read8(c + 0xa6) | m.read8(c + 0xa7) << 8, m.read8(c + 0x123),
							m.read8(c + 0x70), index(m.read32(c + 0x198)), index(m.read32(c + 0x19c)));
					}
					fprintf(stderr, "\n");
				}
				if (const char *e = getenv("VR_DUMP_TILES"); e && racing == atoi(e) && getenv("VR_DUMP_DIR")) dump_tiles(m, getenv("VR_DUMP_DIR"), "");
				// VR_LOG_STANDING_LINES=N (report 7): each N race frames, the lines of the list in the race (src/games/vr/standings.h)
				if (const char *e = getenv("VR_LOG_STANDING_LINES"); e && racing % std::max(1, atoi(e)) == 0)
					if (auto state = std::dynamic_pointer_cast<game::vr::gameplay_state>(m.game_state())) {
						fprintf(stderr, "list: race frame %d:", racing);
						for (const auto &l : state->standings.lines()) fprintf(stderr, " [%s]%s", l.text.c_str(), l.player ? "*" : "");
						fprintf(stderr, "\n");
					}
				// VR_LOG_BATTLE=N (report 7.1): each N race frames while a battle line shows, the line, the other car and the
				// signed gap. VR_LOG_BATTLE_SPEED=N: each N race frames, the speed word +14 of the player's car and the distance
				// that the car moved in the frame (the study of the speed unit).
				// The words of the line's row in tile map 0 follow: the text for the 8 x 8 font, else the word in hex.
				if (const char *e = getenv("VR_LOG_BATTLE"); e && racing % std::max(1, atoi(e)) == 0)
					if (auto state = std::dynamic_pointer_cast<game::vr::gameplay_state>(m.game_state())) {
						using line = game::vr::battle_line;
						std::string row;
						for (int col = line::COL; col < line::COL + line::WIDTH; col++) {
							const uint16_t w = m.tile_word(uint32_t(line::ROW * 64 + col));
							char cell[8];
							if ((w & 0xff00) == 0x8000 && (w & 0xff) >= 0x20 && (w & 0xff) < 0x7f) snprintf(cell, sizeof cell, "%c", char(w & 0xff));
							else snprintf(cell, sizeof cell, "<%04x>", w);
							row += cell;
						}
						fprintf(stderr, "battle: race frame %d: [%s] other car %d gap %+.3f, row {%s}\n", racing, state->standings.battle().text().c_str(),
							state->standings.battle().opponent(), state->standings.battle().gap(), row.c_str());
					}
				if (const char *e = getenv("VR_LOG_BATTLE_SPEED")) {
					static float last_x = 0, last_z = 0;
					uint32_t bx = m.read32(player + 0x1e), bz = m.read32(player + 0x26);
					float fx, fz;
					memcpy(&fx, &bx, 4); memcpy(&fz, &bz, 4);
					if (racing % std::max(1, atoi(e)) == 0)
						fprintf(stderr, "speed: race frame %d speed %d moved %.4f\n", racing, m.read8(player + 0x14) | m.read8(player + 0x15) << 8,
							std::sqrt((fx - last_x) * (fx - last_x) + (fz - last_z) * (fz - last_z)));
					last_x = fx; last_z = fz;
				}
				if (autopilot) {   // (a hole in the road shows as a car that stops, or as a height far from the road's)
					uint32_t bits = m.read32(player + 0x22);
					float y;
					memcpy(&y, &bits, sizeof y);
					{
						const uint32_t now[4] = { m.read8(player + 0x1bf), m.read32(player + 0xa), m.read8(player + 0x191),
							uint32_t(m.read8(player + 0x150) | m.read8(player + 0x151) << 8) };
						if (racing == 5) { pit_first = int(now[0]); pit_stops = 0; std::copy(now, now + 4, pit_seen); }
						if (racing > 5 && now[0] < pit_seen[0]) pit_stops++;
						const char *pit_log = getenv("VR_LOG_PIT");
						if (racing > 5 && pit_log && (now[0] != pit_seen[0] || now[1] != pit_seen[1] || now[2] != pit_seen[2] ||
							(pit_log[0] == '2' && now[3] != pit_seen[3]))) {
							float px, pz;
							const uint32_t bx = m.read32(player + 0x1e), bz = m.read32(player + 0x26);
							memcpy(&px, &bx, 4); memcpy(&pz, &bz, 4);
							fprintf(stderr, "pit: race frame %d: stops left %u, handler %06x, sub-state %u, quad %u, at (%.2f, %.2f, height %.2f) yaw %04x speed %d, clock %d\n",
								racing, now[0], now[1], now[2], m.read8(player + 0x150) | m.read8(player + 0x151) << 8, px, pz, y,
								m.read8(player + 0x36) | m.read8(player + 0x37) << 8, m.read8(player + 0x14) | m.read8(player + 0x15) << 8,
								int(int32_t(m.read32(0x50116c))));
						}
						if (racing > 5) std::copy(now, now + 4, pit_seen);
					}
					if (racing == 5) start_height = lowest_height = highest_height = y;
					if (racing > 5) { lowest_height = std::min(lowest_height, y); highest_height = std::max(highest_height, y); }
					if (getenv("VR_LOG_LOW") && racing > 5 && y < start_height - 5.0f) {   // a study: where the car goes under the grid's height
						uint32_t bx = m.read32(player + 0x1e), bz = m.read32(player + 0x26);
						float fx, fz;
						memcpy(&fx, &bx, sizeof fx), memcpy(&fz, &bz, sizeof fz);
						fprintf(stderr, "low: race frame %d at (%.1f, %.1f) height %.1f speed %d\n", racing, fx, fz, y, m.read8(player + 0x14) | m.read8(player + 0x15) << 8);
					}
					if (racing > 400 && (m.read8(player + 0x14) | m.read8(player + 0x15) << 8) < 5) stopped_frames++;
					// the other drivers: a driver that stands, and a driver that turns fast about its own axis (a spin)
					for (int k = 0; k < 16; k++) {
						const uint32_t other = 0x400d00 + uint32_t(k) * 0x280;
						if (other == player) continue;
						const int16_t yaw = int16_t(m.read8(other + 0x36) | m.read8(other + 0x37) << 8);
						// (VR_LOG_SPINS and VR_LOG_STOPS look at the start of the race too: GitHub issue 12, a car near the grid)
						static const int from = getenv("VR_LOG_SPINS") || getenv("VR_LOG_STOPS") ? 10 : 400;
						if (racing > from) {
							if ((m.read8(other + 0x14) | m.read8(other + 0x15) << 8) < 5) {
								rivals_stopped++;
								if (getenv("VR_LOG_STOPS") && racing % 60 == 0) {   // a study: where a driver stands
									uint32_t bx = m.read32(other + 0x1e), bz = m.read32(other + 0x26);
									float fx, fz;
									memcpy(&fx, &bx, 4); memcpy(&fz, &bz, 4);
									fprintf(stderr, "stop: race frame %d driver %d at (%.1f, %.1f), quad %u\n", racing, k, fx, fz,
										m.read8(other + 0x150) | m.read8(other + 0x151) << 8);
								}
							}
							if (std::abs(int16_t(yaw - rival_yaw[k])) > 0x500) {   // (more than 7 degrees in a frame)
								rivals_spinning++;
								if (getenv("VR_LOG_SPINS")) {   // a study: where a driver spins (its place and its point of the line)
									uint32_t bx = m.read32(other + 0x1e), bz = m.read32(other + 0x26);
									float fx, fz;
									memcpy(&fx, &bx, 4); memcpy(&fz, &bz, 4);
									fprintf(stderr, "spin: race frame %d driver %d at (%.0f, %.0f), line offset %u\n", racing, k, fx, fz, m.read8(other + 0xe1) | m.read8(other + 0xe2) << 8);
								}
							}
						}
						if (getenv("VR_LOG_CARS") && racing > 10)   // a study: the place, the direction (degrees) and the speed of each other driver
							fprintf(stderr, "car: %d %d %.2f %.2f %.1f %d\n", racing, k, std::bit_cast<float>(m.read32(other + 0x1e)), std::bit_cast<float>(m.read32(other + 0x26)),
								yaw * 360.0f / 65536.0f, m.read8(other + 0x14) | m.read8(other + 0x15) << 8);
						rival_yaw[k] = yaw;
					}
				}
				if (performance > 0) {
					uint32_t bits;
					std::memcpy(&bits, &performance, 4);
					m.write32(player + 0x3c, bits);
					m.write32(player + 0x48, bits);
				}
				top_speed = std::max(top_speed, int(m.read8(player + 0x14) | m.read8(player + 0x15) << 8));
				if (brake_at >= 0) {
					const int speed_now = m.read8(player + 0x14) | m.read8(player + 0x15) << 8;
					if (racing == brake_at) { brake_speed = speed_now; brake_frames = -1; }
					if (racing > brake_at && brake_frames < 0 && speed_now < 5) {
						brake_frames = racing - brake_at;
						fprintf(stderr, "brake: from speed %d to a stop in %d race frames\n", brake_speed, brake_frames);
					}
				}
				if (getenv("VR_LOG_WALL") && racing > 5) {   // (GitHub issue 11) each frame of a hit response: the place, the four wheels' ground, the timers
					uint32_t wheels = 0xffff;
					for (uint32_t w = 0; w < 4; w++) wheels &= m.read16(player + 0x142 + 2 * w);
					if (m.read8(player + 0x124) || (wheels & 0x21) || m.read32(0x501160))
						fprintf(stderr, "wall: race frame %d at (%.1f, %.1f, height %.1f) yaw %04x speed %d, response %02x, wheels %04x %04x %04x %04x all %04x, put-back %u\n", racing,
							std::bit_cast<float>(m.read32(player + 0x1e)), std::bit_cast<float>(m.read32(player + 0x26)), std::bit_cast<float>(m.read32(player + 0x22)),
							m.read16(player + 0x36), m.read8(player + 0x14) | m.read8(player + 0x15) << 8, m.read8(player + 0x124),
							m.read16(player + 0x142), m.read16(player + 0x144), m.read16(player + 0x146), m.read16(player + 0x148), wheels, m.read32(0x501160));
				}
				if (damage_log) {   // VR_LOG_DAMAGE: each change of the damage bits (+1AB), the flags (+0) and the near model (+18)
					const uint32_t now[7] = { m.read8(player + 0x1ab), m.read32(player), m.read32(player + 0x18), m.read32(player + 0xac),
						m.read32(player + 0xa2), m.read32(player + 0xa8), m.read32(player + 0xb0) };
					bool changed = now[0] != damage_seen[0] || (now[1] & 0x1e0018) != (damage_seen[1] & 0x1e0018);
					for (int k = 2; k < 7; k++) changed |= now[k] != damage_seen[k];
					if (changed)
						fprintf(stderr, "damage: race frame %d: bits %02x, flags %08x, models %06x %06x %06x %06x %06x, speed %d\n", racing, now[0],
							now[1], now[2], now[3], now[4], now[5], now[6], m.read8(player + 0x14) | m.read8(player + 0x15) << 8);
					std::copy(now, now + 7, damage_seen);
				}
			}
		}
		if (reference) {
			for (int port = 0; port < 3; port++) reference->m_inputs[port] = m.m_inputs[port];
			reference->set_analog_input(0, uint8_t(wheel));
			reference->set_analog_input(1, uint8_t(gas));
			reference->set_analog_input(2, uint8_t(brake));
			reference->run_frame();
			if (reference->work_ram() != m.work_ram() || reference->nvram() != m.nvram() || reference->nvram_extra() != m.nvram_extra()) {
				fprintf(stderr, "%s frame %d (race frame %d): the native code and the interpreter differ\n", names[size_t(course)].c_str(), frame, racing);
				const auto &a = m.work_ram(), &b = reference->work_ram();
				for (size_t i = 0, shown = 0; i < a.size() && shown < 12; i++)
					if (a[i] != b[i]) { fprintf(stderr, "  work RAM +%05zx: native %02x, interpreter %02x\n", i, a[i], b[i]); shown++; }
				ok = false;
			}
		}
		if (getenv("VR_LOG_GRID") && m.work_ram()[0x1138] == 0x14 && racing == 1) {
			// VR_LOG_GRID=1 (a study, report 14 of docs/ROADMAP.md): each car on the grid, along and across the player's heading
			auto number = [&](uint32_t a) { return std::bit_cast<float>(m.read32(a)); };
			const uint32_t player = m.read32(0x501320);
			const float yaw = -float(int16_t(m.read8(player + 0x36) | m.read8(player + 0x37) << 8)) * (3.14159265f / 32768.0f);
			const float fx = std::sin(yaw), fz = std::cos(yaw), px = number(player + 0x1e), pz = number(player + 0x26);
			fprintf(stderr, "grid of %s:", names[size_t(course)].c_str());
			for (uint32_t k = 0; k < 16; k++) {
				const uint32_t car = 0x400d00 + 0x280 * k;
				const float dx = number(car + 0x1e) - px, dz = number(car + 0x26) - pz;
				fprintf(stderr, " %u(%.1f,%.1f)", k, dx * fx + dz * fz, dx * fz - dz * fx);
			}
			fprintf(stderr, "\n");
		}
		if (const char *at = getenv("VR_LOG_BOARDS"); at && m.work_ram()[0x1138] == 0x14 && racing == atoi(at)) {
			// VR_LOG_BOARDS=N (a study, D7 of docs/ROADMAP.md): on race frame N, each scenery record of a breakable board
			// (handler FFCC7D), which the extended draw distance draws from its saved pose: its cell and its position.
			auto number = [&](uint32_t a) { return std::bit_cast<float>(m.read32(a)); };
			const uint32_t end = m.read32(0x501368);
			for (uint32_t record = 0x407900; record < end && record < 0x410000; record += 0x80)
				if (m.read32(record + 0xa) == 0xffcc7d)
					fprintf(stderr, "board %06x: cell %u, x %.1f y %.1f z %.1f, height %.1f, local height %.1f\n", record, m.read16(record + 0x34),
						number(record + 0x1e), number(record + 0x22), number(record + 0x26), number(record + 0x5e), number(record + 0x67)),
					[&] { if (!getenv("VR_LOG_BOARD_BYTES")) return; fprintf(stderr, "  bytes"); for (uint32_t i = 0; i < 0x80; i += 4) fprintf(stderr, " %08x", m.read32(record + i)); fprintf(stderr, "\n"); }();
		}
		// (VR_RAM_DUMP_AT=N[,N...]: only at these race frames, report 26)
		static const char *dump_at = getenv("VR_RAM_DUMP_AT");
		const auto dump_now = [&] {
			if (!dump_at) return racing % 20 == 0 && racing >= 200 && racing < 1000;
			for (const char *c = dump_at; *c; c = strchr(c, ',') ? strchr(c, ',') + 1 : "") if (atoi(c) == racing) return true;
			return false;
		};
		static int dumped = -1;
		if (ram_dump && m.work_ram()[0x1138] == 0x14 && racing != dumped && dump_now() && (dumped = racing) >= 0) {
			// VR_RAM_DUMP=folder (a study): the work RAM and the battery RAM on each 20th race frame from 200 to 980
			// (a reverse race gets its own name, docs/STUDY-MORE-CARS.md step 5: the grids of both directions)
			const std::string path = std::string(ram_dump) + "/ram-" + std::to_string(racing) + (reverse ? "-reverse" : "") + ".bin";
			if (FILE *f = fopen(path.c_str(), "wb")) {
				fwrite(m.work_ram().data(), 1, m.work_ram().size(), f);
				fwrite(m.nvram().data(), 1, m.nvram().size(), f);
				fclose(f);
			}
		}
		// VR_TEST_RIVALS=F (a study for RELODY): the performance number (+3C) of each other car is F times the game's own value.
		// The game sets the number after the start, so the test takes the base when it first is not 0.
		if (rival_factor > 0 && m.work_ram()[0x1138] == 0x14) {
			const uint32_t own = m.read32(0x501320);
			for (uint32_t k = 0; k < 16; k++) {
				const uint32_t record = 0x400d00 + 0x280 * k;
				if (record == own) continue;
				if (racing <= 1) rival_base[k] = 0;
				if (k == 5 && (racing == 1 || racing == 200 || racing == 400 || racing == 1000 || racing == 3000))
					fprintf(stderr, "rival 5 at race frame %d: +3C %08x, +48 %08x, speed %d\n", racing, m.read32(record + 0x3c), m.read32(record + 0x48),
						m.read8(record + 0x14) | m.read8(record + 0x15) << 8);
				if (!rival_base[k]) { rival_base[k] = m.read32(record + 0x3c); if (!rival_base[k]) continue; }
				float value;
				std::memcpy(&value, &rival_base[k], 4);
				value *= rival_factor;
				uint32_t bits;
				std::memcpy(&bits, &value, 4);
				m.write32(record + 0x3c, bits);
			}
		}
		// VR_LOG_CLOCK (docs/ROADMAP.md, the test driver's pace): each rise of the race clock (a checkpoint), with the time left
		// before it. With VR_TEST_TIME also the time left without the steps that the test added (below 0: the car was late).
		static int clock_added = 0, clock_last = 0;
		if (getenv("VR_LOG_CLOCK") && m.work_ram()[0x1138] == 0x14) {
			const int clock = int(int32_t(m.read32(0x50116c)));
			if (racing <= 1) clock_added = 0;
			else if (clock > clock_last + 2)
				fprintf(stderr, "clock: race frame %d: %d to %d, without the added steps %d\n", racing, clock_last, clock, clock_last - clock_added);
			clock_last = clock;
		}
		// VR_TEST_TIME: the race clock never ends the race (the time left stays at 600 steps or more)
		if (endless_time && m.work_ram()[0x1138] == 0x14 && int32_t(m.read32(0x50116c)) < 600) {
			clock_added += 600 - int(int32_t(m.read32(0x50116c)));
			m.write32(0x50116c, 600);
			if (reference) reference->write32(0x50116c, 600);   // (the same write on the interpreter's machine, for --lockstep)
		}
		// VR_TEST_LAPS=N (report 11 of docs/ROADMAP.md): the race has N laps (the lap count cell, written on the grid)
		if (const char *e = getenv("VR_TEST_LAPS"); e && m.work_ram()[0x1138] == 0x12)
			for (model1 *machine : { &m, reference.get() })   // (the interpreter's machine too, for --lockstep)
				if (machine) machine->write32(0x5011a4, uint32_t(atoi(e)));
		// VR_TEST_LINES (a study for RELODY): at race frame 100, each line table of the 16 cars against the player's line: how far
		// to the side its points are (the mean, the least and the most), by the nearest point of the player's line
		if (getenv("VR_TEST_LINES") && m.work_ram()[0x1138] == 0x14 && racing == 100) {
			const auto number = [&](uint32_t a) { const uint32_t bits = m.read32(a); float f; std::memcpy(&f, &bits, 4); return f; };
			const uint32_t own = m.read32(0x501320);
			const uint32_t base0 = m.read32(own + 0xdd);
			const int n0 = m.read8(own + 0xe3) | m.read8(own + 0xe4) << 8;
			uint32_t done[16] = {};
			for (uint32_t k = 0; k < 16; k++) {
				const uint32_t record = 0x400d00 + 0x280 * k, base = m.read32(record + 0xdd);
				const int n = m.read8(record + 0xe3) | m.read8(record + 0xe4) << 8;
				if (std::find(done, done + 16, base) != done + 16) continue;
				done[k] = base;
				double sum = 0, least = 1e9, most = -1e9;
				for (int i = 0; i < n; i++) {
					const float x = number(base + 16 * uint32_t(i)), z = number(base + 16 * uint32_t(i) + 4);
					int best = 0; float best_d = 1e30f;
					for (int j = 0; j < n0; j++) {
						const float dx = number(base0 + 16 * uint32_t(j)) - x, dz = number(base0 + 16 * uint32_t(j) + 4) - z;
						if (dx * dx + dz * dz < best_d) { best_d = dx * dx + dz * dz; best = j; }
					}
					const uint32_t a = base0 + 16 * uint32_t(best), b = base0 + 16 * uint32_t((best + 1) % n0);
					const float hx = number(b) - number(a), hz = number(b + 4) - number(a + 4), len = std::sqrt(hx * hx + hz * hz);
					const float side = len > 0 ? ((x - number(a)) * hz - (z - number(a + 4)) * hx) / len : 0;
					sum += side; least = std::min(least, double(side)); most = std::max(most, double(side));
				}
				fprintf(stderr, "line of car %u at %06x, %d points: to the side of the player's line by %.2f (mean), %.2f to %.2f\n", k, base, n, n ? sum / n : 0, least, most);
			}
		}
		if (relody2 && m.work_ram()[0x1138] == 0x14) {
			behaviour.opinions = opinions.value;
			behaviour.mistake_opinions = opinions.value;
			behaviour.frame = racing;
			game::vr::set_opponent_behaviour(behaviour);
			const auto number = [&](uint32_t a) { const uint32_t bits = m.read32(a); float f; std::memcpy(&f, &bits, 4); return f; };
			const uint32_t own = m.read32(0x501320);
			const float yaw = -float(int16_t(m.read8(own + 0x36) | m.read8(own + 0x37) << 8)) * (3.14159265f / 32768.0f);
			bool front = false, lane = false, behind = false;
			for (int k = 0; k < game::vr::race_car_count(m); k++) {
				const uint32_t record = game::vr::car_record(k);
				if (record == own) continue;
				const float dx = number(record + 0x1e) - number(own + 0x1e), dz = number(record + 0x26) - number(own + 0x26);
				const float ahead = dx * std::sin(yaw) + dz * std::cos(yaw), side = dx * std::cos(yaw) - dz * std::sin(yaw);
				front |= ahead > 2 && ahead < 30 && std::fabs(side) < 9;
				lane |= ahead > 2 && ahead < 30 && std::fabs(side) < 3;
				behind |= ahead < -2 && ahead > -20 && std::fabs(side) < 9;
			}
			near_front_frames += front;
			lane_front_frames += lane;
			near_behind_frames += behind;
		}
		if (relody && m.work_ram()[0x1138] == 0x14) {
			if (relody_acts) relody_pace.frame(m, opinions);
			if (relody_acts && reference) relody_pace_reference.frame(*reference, opinions);   // (the same writes on the interpreter's machine)
			{   // the nearest driver in front of the player, within 30 along and 9 across: how far to the side it is
				const auto number = [&](uint32_t a) { const uint32_t bits = m.read32(a); float f; std::memcpy(&f, &bits, 4); return f; };
				const uint32_t own = m.read32(0x501320);
				const float yaw = -float(int16_t(m.read8(own + 0x36) | m.read8(own + 0x37) << 8)) * (3.14159265f / 32768.0f);
				float best_ahead = 1e9f, best_side = 0;
				for (uint32_t k = 0; k < 16; k++) {
					const uint32_t record = 0x400d00 + 0x280 * k;
					if (record == own) continue;
					const float dx = number(record + 0x1e) - number(own + 0x1e), dz = number(record + 0x26) - number(own + 0x26);
					const float ahead = dx * std::sin(yaw) + dz * std::cos(yaw), side = dx * std::cos(yaw) - dz * std::sin(yaw);
					if (ahead > 2 && ahead < 30 && std::fabs(side) < 9 && ahead < best_ahead) { best_ahead = ahead; best_side = std::fabs(side); }
				}
				if (best_ahead < 1e8f) { near_side += best_side; near_frames++; }
			}
			for (const auto &event : relody_watch.frame(m)) {
				opinions.add(event);
				relody_counts[int(event.what)]++;
				if (getenv("VR_TEST_RELODY_LOG")) fprintf(stderr, "relody: race frame %d, driver %d: %s\n", event.frame, event.driver + 1, game::vr::relody_event_name(event.what));
			}
		}
		if (const auto result = watcher.frame(m)) {
			if (relody) {
				printf("%-14s: RELODY events:", names[size_t(course)].c_str());
				for (int k = 0; k < 7; k++) printf(" %d %s%s", relody_counts[k], game::vr::relody_event_name(game::vr::relody_event::kind(k)), k < 6 ? "," : "\n");
				printf("%-14s: RELODY opinions of the drivers 2 to 16: %s\n", names[size_t(course)].c_str(), opinions.text().c_str());
				printf("%-14s: RELODY: a driver was near in front of the player for %d frames, %.2f to the side on average; %d line changes\n",
					names[size_t(course)].c_str(), near_frames, near_frames ? near_side / near_frames : 0.0, relody_pace.line_changes);
			}
			printf("%-14s: the race ended after %d race frames, %s; the places of the drivers (the player first):", names[size_t(course)].c_str(), racing,
				result->finished ? "at the finish" : "at the end of the time");
			for (int place : result->places) printf(" %d", place + 1);
			printf("\n");
			// VR_LOG_NAMES=1: the names of the drivers of this race, as the list in the race and the cup table give them
			if (getenv("VR_LOG_NAMES")) {
				const auto driver_names = game::vr::short_driver_names(m, {});
				printf("%-14s: the names of the %d drivers:", names[size_t(course)].c_str(), int(result->places.size()));
				for (size_t d = 0; d < result->places.size() && d < driver_names.size(); d++) printf(" %s", driver_names[d].c_str());
				printf("\n");
			}
		}
		if (m.work_ram()[0x1138] == 0x10) selecting++;
		if (m.work_ram()[0x1138] == 0x14) {
			// (the arcade set has no directory: its race is the data index of the course, Bay Bridge 0, Acropolis 1, Big Forest 2)
			constexpr int ARCADE_DATA_INDEX[3] = { 2, 0, 1 };
			const int got_course = arcade_set ? (m.read8(0x501934) == ARCADE_DATA_INDEX[course] ? course : -1) : m.read8(0x501940);
			const int got_reverse = arcade_set ? 0 : m.read8(0x502294), got_rain = arcade_set ? 0 : m.read8(0x502296);
			if (got_course != course || got_reverse != reverse || got_rain != rain) {
				fprintf(stderr, "%s %s %s: the race is course %d, reverse %d, rain %d\n", names[size_t(course)].c_str(),
					reverse ? "reverse" : "normal", rain ? "rain" : "dry", got_course, got_reverse, got_rain);
				ok = false;
			}
			racing++;
		}
	}
	if (ok && racing < drive && !(autopilot && racing > 600)) { fprintf(stderr, "%s: the race did not start\n", names[size_t(course)].c_str()); ok = false; }
	if (ok && tyre_log)
		printf("%-14s %-7s %-4s: tyres after %d race frames: pit stops at the start %d, wear factor from %.5f to %.5f, frames with a factor other than 1: %d\n",
			names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", racing, tyre_granted, tyre_lowest, tyre_highest, tyre_worn_frames);
	if (ok && strict && rec::fallback_count()) {
		fprintf(stderr, "%s %s %s: %zu calls fell back to the interpreter, the first at %06x\n", names[size_t(course)].c_str(),
			reverse ? "reverse" : "normal", rain ? "rain" : "dry", rec::fallback_count(), rec::first_fallback_address());
		ok = false;
	}
	if (ok) printf("%-14s %-7s %-4s: the race asked for, after %d frames on the three screens (%zu interpreter calls%s; RAM code: %zu compiled, %zu reused)\n",
		names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", selecting, rec::fallback_count(),
		lockstep ? ", same as the interpreter" : "", stats.overlays ? stats.overlays->compilations : 0, stats.overlays ? stats.overlays->cache_hits : 0);
	if (ok && driven) {
		uint32_t hash = 2166136261u;   // FNV-1a over the car records (0x400d00, 16 of 0x280 bytes)
		for (uint32_t a = 0x400d00; a < 0x400d00 + 16 * 0x280; a++) hash = (hash ^ m.read8(a)) * 16777619u;
		if (const char *folder = getenv("VR_CARS_DUMP")) {   // the records themselves, to compare two packs field by field
			const std::string path = std::string(folder) + "/" + names[size_t(course)] + (reverse ? "-reverse" : "-normal") + (rain ? "-rain" : "-dry") + ".bin";
			if (FILE *f = fopen(path.c_str(), "wb")) {
				for (uint32_t a = 0x400d00; a < 0x400d00 + 16 * 0x280; a++) fputc(m.read8(a), f);
				fclose(f);
			}
		}
		printf("%-14s %-7s %-4s: cars after %d race frames: %08x (player speed %04x, road cell %04x, top speed %04x)\n", names[size_t(course)].c_str(),
			reverse ? "reverse" : "normal", rain ? "rain" : "dry", racing, hash, m.read8(0x400d14) | (m.read8(0x400d15) << 8),
			m.read8(0x400d34) | (m.read8(0x400d35) << 8), top_speed);
		if (getenv("VR_TEST_RULES")) printf("%-14s %-7s %-4s: race clock after %d race frames: %d, laps of the race: %u\n", names[size_t(course)].c_str(),
			reverse ? "reverse" : "normal", rain ? "rain" : "dry", racing, int(int32_t(m.read32(0x50116c))), m.read32(0x5011a4));
		top_speed = 0;
		if (autopilot) {
			printf("%-14s %-7s %-4s: autopilot: %d laps, frames of each lap:", names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", pilot.laps());
			for (int f : pilot.lap_frames()) printf(" %d", f);
			printf("; race frames %d, with the car stopped %d, height of the car from %.1f to %.1f (%.1f on the grid); the other drivers: %d frames stopped, %d frames in a fast turn; pit stops %d of %d; hits %d\n", racing, stopped_frames, lowest_height, highest_height, start_height, rivals_stopped, rivals_spinning, pit_stops, pit_first, pilot.hits());
		}
	}
	if (relody2) {
		const auto counts = game::vr::opponent_routine_counts();
		printf("%-14s %-7s %-4s: opponent driver: %llu calls in C++, %llu to the arcade code, %llu late brakes, %llu with the factor of rain\n",
			names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", (unsigned long long)counts.cpp,
			(unsigned long long)counts.declined, (unsigned long long)counts.late_brakes, (unsigned long long)counts.rain);
		if (behaviour.any())
			printf("%-14s %-7s %-4s: behaviour: %llu wide, %llu defend, %llu no lift, %llu room; race frames with a driver near in front %d, in the lane in front %d, close behind %d\n",
				names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", (unsigned long long)counts.wide,
				(unsigned long long)counts.defends, (unsigned long long)counts.no_lift, (unsigned long long)counts.room, near_front_frames,
				lane_front_frames, near_behind_frames);
		else
			printf("%-14s %-7s %-4s: no behaviour change; race frames with a driver near in front %d, in the lane in front %d, close behind %d\n",
				names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", near_front_frames, lane_front_frames,
				near_behind_frames);
		if (!counts.cpp || counts.declined) { fprintf(stderr, "the C++ opponent driver did not do all calls\n"); ok = false; }
		// (a race in rain with the module: the factor of the module must apply in the C++ code)
		if (rain && !counts.rain) { fprintf(stderr, "the C++ opponent driver did not use the factor of rain\n"); ok = false; }
		game::vr::set_opponent_routine(m, false);
	}
	fflush(stdout);
	rec::detach(m.cpu());
	return ok;
}

int main(int argc, char **argv)
{
	for (int i = argc - 1; i >= 2; i--) {
		const std::string a = argv[i];
		if (a == "--strict") strict = true;
		else if (a == "--lockstep") lockstep = true;
		else if (a == "--autopilot") autopilot = true;
		else if (a == "--performance" && i + 1 < argc) {
			performance = float(std::atof(argv[i + 1]));
			for (int j = i + 1; j < argc - 1; j++) argv[j] = argv[j + 1];
			argc--;
		}
		else if (a == "--car" && i + 1 < argc) {
			car = std::atoi(argv[i + 1]);
			for (int j = i + 1; j < argc - 1; j++) argv[j] = argv[j + 1];
			argc--;
		}
		else if (a == "--view" && i + 1 < argc) {
			view = std::atoi(argv[i + 1]);
			for (int j = i + 1; j < argc - 1; j++) argv[j] = argv[j + 1];
			argc--;
		}
		else if (a == "--drive" && i + 1 < argc) {
			drive = std::atoi(argv[i + 1]);
			driven = true;
			for (int j = i + 1; j < argc - 1; j++) argv[j] = argv[j + 1];
			argc--;
		}
		else continue;
		for (int j = i; j < argc - 1; j++) argv[j] = argv[j + 1];
		argc--;
	}
	if (argc < 2 || argc > 3) { fprintf(stderr, "usage: %s <pack folder> [course] [--strict] [--lockstep] [--drive N] [--car N] [--view N] [--autopilot]\n", argv[0]); return 2; }
	const std::filesystem::path pack = argv[1];
	pack_folder = pack.string();
	// A folder with maincpu.bin: the regions of the arcade set itself (tools/romset.py), with its three courses in the order of the
	// arcade's wheel. It races the normal direction on a dry road only (the arcade set has no screens for the two).
	arcade_set = std::filesystem::exists(pack / "maincpu.bin");
	romset::result loaded;
	if (arcade_set) { loaded.ok = true; loaded.regions = load_regions(pack.string(), game::id{ "vr" }); }
	else loaded = romset::load(game::vr::COURSE_PACK, { (pack / "vr.zip").string(), (pack / "model1io.zip").string() });
	if (!loaded.ok) { fprintf(stderr, "course pack: %s\n", loaded.error.c_str()); return 1; }
	const auto names = arcade_set ? std::vector<std::string>{ "BIG FOREST", "BAY BRIDGE", "ACROPOLIS" } : game::vr::course_pack_names(loaded.regions);
	if (names.size() < (arcade_set ? 3u : 4u)) { fprintf(stderr, "course pack: no course directory\n"); return 1; }
	const int first = argc == 3 ? std::atoi(argv[2]) : 0, last = argc == 3 ? first + 1 : int(names.size());
	if (first < 0 || last > int(names.size())) return 2;
	bool ok = true;
	for (int course = first; course < last; course++) {
		// (VR_TEST_RAIN=1: the first race in rain, for pictures with the test driver; the README media of 2026-12-02)
		// (VR_TEST_REVERSE=1: the first race in reverse, for pictures of a reverse course with the test driver; GitHub issue 8)
		ok &= race(loaded.regions, names, course, getenv("VR_TEST_REVERSE") && !arcade_set ? 1 : 0, getenv("VR_TEST_RAIN") ? 1 : 0);
		if (!autopilot && !arcade_set) ok &= race(loaded.regions, names, course, 1, 1);   // (the autopilot measures the dry lap only)
	}
	// the two mixed answers, on the first course the pack adds
	if (argc == 2 && !autopilot && !arcade_set) {
		ok &= race(loaded.regions, names, 3, 0, 1);
		ok &= race(loaded.regions, names, 3, 1, 0);
	}
	return ok ? 0 : 1;
}
