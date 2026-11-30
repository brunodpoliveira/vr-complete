// The course screens answered for the player (docs/ROADMAP.md, M3): for every course of a pack, the
// chooser puts the course, the direction and the weather in through the game's own screens, and the
// race that starts is the one asked for.
//   vr_course_choice_test <pack folder with vr.zip and model1io.zip> [course] [--strict] [--lockstep]
// --strict (docs/ROADMAP.md, M5): no call may fall back to the interpreter (the pack's own map,
// assets/games/vr/vr_pack_map.txt, names the builder's routines and the storm's code in RAM).
// --lockstep: the interpreter runs beside the native code, and the RAM must be the same every frame.
#include "../../../src/games/vr/gameplay.h"
#include "../../../src/games/vr/romset.h"
#include "../../../src/machine/model1_romset.h"
#include "../../../src/rt/native.h"
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <memory>
#include <string>

static bool strict = false, lockstep = false;

static bool race(const model1::regions &regions, const std::vector<std::string> &names, int course, int reverse, int rain)
{
	model1 m{ model1::regions(regions) };
	m.set_drawing(false);
	std::unique_ptr<model1> reference;
	if (lockstep) {
		reference = std::make_unique<model1>(model1::regions(regions));
		reference->set_drawing(false);
		reference->reset();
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
	for (int frame = 1; frame <= 7000 && racing < 60 && ok; frame++) {
		chooser.frame(m);
		const uint8_t phase = m.work_ram()[0x1138];
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		if (!m.set_analog_input(0, uint8_t(chooser.wheel() >= 0 ? chooser.wheel() : 128)) ||
			!m.set_analog_input(1, uint8_t(chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30)) ||
			!m.set_analog_input(2, 0x30)) { fprintf(stderr, "missing I/O board\n"); return false; }
		m.run_frame();
		if (reference) {
			for (int port = 0; port < 3; port++) reference->m_inputs[port] = m.m_inputs[port];
			reference->set_analog_input(0, uint8_t(chooser.wheel() >= 0 ? chooser.wheel() : 128));
			reference->set_analog_input(1, uint8_t(chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30));
			reference->set_analog_input(2, 0x30);
			reference->run_frame();
			if (reference->work_ram() != m.work_ram() || reference->nvram() != m.nvram()) {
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
	if (ok && racing < 60) { fprintf(stderr, "%s: the race did not start\n", names[size_t(course)].c_str()); ok = false; }
	if (ok && strict && rec::fallback_count()) {
		fprintf(stderr, "%s %s %s: %zu calls fell back to the interpreter, the first at %06x\n", names[size_t(course)].c_str(),
			reverse ? "reverse" : "normal", rain ? "rain" : "dry", rec::fallback_count(), rec::first_fallback_address());
		ok = false;
	}
	if (ok) printf("%-14s %-7s %-4s: the race asked for, after %d frames on the three screens (%zu interpreter calls%s; RAM code: %zu compiled, %zu reused)\n",
		names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", selecting, rec::fallback_count(),
		lockstep ? ", same as the interpreter" : "", stats.overlays ? stats.overlays->compilations : 0, stats.overlays ? stats.overlays->cache_hits : 0);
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
		else continue;
		for (int j = i; j < argc - 1; j++) argv[j] = argv[j + 1];
		argc--;
	}
	if (argc < 2 || argc > 3) { fprintf(stderr, "usage: %s <pack folder> [course] [--strict] [--lockstep]\n", argv[0]); return 2; }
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
