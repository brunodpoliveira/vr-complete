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
#include "../../../src/games/vr/gameplay.h"
#include "../../../src/games/vr/romset.h"
#include "../../../src/machine/model1_romset.h"
#include "../../../src/rt/native.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <memory>
#include <string>

static bool strict = false, lockstep = false;
static int drive = 60;       // race frames before the test ends
static bool driven = false;  // --drive: print the cars' hash
static int view = -1;        // --view N: press the camera button N (0 to 3) at the start of the race
static int car = 0;          // --car N: the player's car is car N of the pack's car directory (docs/ROADMAP.md, M7)
static float performance = 0;   // --performance X: a study of M7: the player's performance number (car record +3C and +48)
static int top_speed = 0;       // the highest speed word (+14) of the player's car in the race

static bool race(const model1::regions &regions, const std::vector<std::string> &names, int course, int reverse, int rain)
{
	model1 m{ model1::regions(regions) };
	m.set_drawing(getenv("VR_LOG_CAR_OBJECTS") != nullptr);   // (the study log of gameplay.cpp needs the drawing)
	std::unique_ptr<model1> reference;
	if (lockstep) {
		reference = std::make_unique<model1>(model1::regions(regions));
		reference->set_drawing(false);
		reference->reset();
	}
	if (car) {   // (as the game's host does at its start: the car's pointers go with the standalone car colour's hook)
		game::vr::enable_standalone_car_color(m);
		game::vr::set_car(m, car > 0 ? car : 0);
		game::vr::set_mixed_rivals(m, true);          // (the other drivers' cars from the directory too)
		if (reference) {
			game::vr::enable_standalone_car_color(*reference);
			game::vr::set_car(*reference, car > 0 ? car : 0);
			game::vr::set_mixed_rivals(*reference, true);
		}
	}
	rec::hints map;
	if (!map.read("assets/games/vr/vr_map.txt") || !map.read("assets/games/vr/vr_pack_map.txt")) { fprintf(stderr, "cannot read the native maps\n"); return false; }
	rec::attach(m.cpu(), "vr-course-choice-test");
	rec::native_stats stats;
	if (!rec::build_native(m.program_rom(), map, &stats)) { fprintf(stderr, "cannot build native code\n"); return false; }
	m.run_cpu = [](int cycles) { rec::run(cycles); };
	m.reset();
	game::vr::course_chooser chooser;
	chooser.set({ course, reverse, rain }, int(names.size()));
	int racing = 0, selecting = 0;
	bool ok = true;
	for (int frame = 1; frame <= 7000 + drive && racing < drive && ok; frame++) {
		chooser.frame(m);
		const uint8_t phase = m.work_ram()[0x1138];
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		if (view >= 0 && racing >= 20 && racing < 26) {   // (gameplay.cpp, camera_cycle: the four VR buttons)
			constexpr uint8_t system[4] = { 0x40, 0x20, 0, 0x80 };
			m.m_inputs[0] &= uint8_t(~system[view]);
			if (view == 2) m.m_inputs[1] &= uint8_t(~0x01);
		}
		if (!m.set_analog_input(0, uint8_t(chooser.wheel() >= 0 ? chooser.wheel() : 128)) ||
			!m.set_analog_input(1, uint8_t(chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30)) ||
			!m.set_analog_input(2, 0x30)) { fprintf(stderr, "missing I/O board\n"); return false; }
		m.run_frame();
		if (m.work_ram()[0x1138] == 0x14) {
			const uint32_t player = m.read32(0x501320);
			if (player >= 0x400d00 && player < 0x400d00 + 16 * 0x280) {
				if (performance > 0) {
					uint32_t bits;
					std::memcpy(&bits, &performance, 4);
					m.write32(player + 0x3c, bits);
					m.write32(player + 0x48, bits);
				}
				top_speed = std::max(top_speed, int(m.read8(player + 0x14) | m.read8(player + 0x15) << 8));
			}
		}
		if (reference) {
			for (int port = 0; port < 3; port++) reference->m_inputs[port] = m.m_inputs[port];
			reference->set_analog_input(0, uint8_t(chooser.wheel() >= 0 ? chooser.wheel() : 128));
			reference->set_analog_input(1, uint8_t(chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30));
			reference->set_analog_input(2, 0x30);
			reference->run_frame();
			if (reference->work_ram() != m.work_ram() || reference->nvram() != m.nvram() || reference->nvram_extra() != m.nvram_extra()) {
				fprintf(stderr, "%s frame %d: the native code and the interpreter differ\n", names[size_t(course)].c_str(), frame);
				ok = false;
			}
		}
		if (m.work_ram()[0x1138] == 0x10) selecting++;
		if (m.work_ram()[0x1138] == 0x14) {
			const int got_course = m.read8(0x501940), got_reverse = m.read8(0x502294), got_rain = m.read8(0x502296);
			if (got_course != course || got_reverse != reverse || got_rain != rain) {
				fprintf(stderr, "%s %s %s: the race is course %d, reverse %d, rain %d\n", names[size_t(course)].c_str(),
					reverse ? "reverse" : "normal", rain ? "rain" : "dry", got_course, got_reverse, got_rain);
				ok = false;
			}
			racing++;
		}
	}
	if (ok && racing < drive) { fprintf(stderr, "%s: the race did not start\n", names[size_t(course)].c_str()); ok = false; }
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
		top_speed = 0;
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
	if (argc < 2 || argc > 3) { fprintf(stderr, "usage: %s <pack folder> [course] [--strict] [--lockstep] [--drive N]\n", argv[0]); return 2; }
	const std::filesystem::path pack = argv[1];
	const auto loaded = romset::load(game::vr::COURSE_PACK, { (pack / "vr.zip").string(), (pack / "model1io.zip").string() });
	if (!loaded.ok) { fprintf(stderr, "course pack: %s\n", loaded.error.c_str()); return 1; }
	const auto names = game::vr::course_pack_names(loaded.regions);
	if (names.size() < 4) { fprintf(stderr, "course pack: no course directory\n"); return 1; }
	const int first = argc == 3 ? std::atoi(argv[2]) : 0, last = argc == 3 ? first + 1 : int(names.size());
	if (first < 0 || last > int(names.size())) return 2;
	bool ok = true;
	for (int course = first; course < last; course++) {
		ok &= race(loaded.regions, names, course, 0, 0);
		ok &= race(loaded.regions, names, course, 1, 1);
	}
	// the two mixed answers, on the first course the pack adds
	if (argc == 2) {
		ok &= race(loaded.regions, names, 3, 0, 1);
		ok &= race(loaded.regions, names, 3, 1, 0);
	}
	return ok ? 0 : 1;
}
