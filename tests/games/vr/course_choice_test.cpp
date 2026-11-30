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
#include <vector>
#include <cmath>

static bool strict = false, lockstep = false;
static int drive = 60;       // race frames before the test ends
static bool driven = false;  // --drive: print the cars' hash
static int view = -1;        // --view N: press the camera button N (0 to 3) at the start of the race
static int car = 0;          // --car N: the player's car is car N of the pack's car directory (docs/ROADMAP.md, M7)
static float performance = 0;   // --performance X: a study of M7: the player's performance number (car record +3C and +48)
static const char *ram_dump = nullptr;
static bool damage_log = false;
static uint32_t damage_seen[7] = {};
static int brake_pedal = 0xff;   // VR_TEST_BRAKE_PEDAL: the pedal value of that test
static int brake_at = -1, brake_speed = 0, brake_frames = -1;   // VR_TEST_BRAKE=N: full brake from race frame N; the frames to a stop
static int swerve_at = -1;   // VR_TEST_SWERVE=N: from race frame N the wheel is at full lock (to make a crash)
static int top_speed = 0;       // the highest speed word (+14) of the player's car in the race
// --autopilot (docs/ROADMAP.md, M7): the test drives the player's car along the line that the game's own drivers follow (the
// car record's +DD: 16-byte points with x and z as floats; docs/OPTION-B.md), and prints the frames of each lap. It drives
// only the dry race in the normal direction, and it stops when the race ends. VR_PILOT_DEBUG=1 prints its state.
static bool autopilot = false;
static float pilot_gain = 1.0f;
static int pilot_ahead = 4;
static float pilot_yaw_sign = -1.0f; // the heading word of a car record (+36) turns against atan2(x, z)
static float pilot_caution = 0.7f;   // more is slower in the corners
static float pilot_pass = 3.5f;      // how far to the side of the line the car passes another car
static float pilot_brake = 5.0f;     // the speed that the car can lose for each point of road before a bend

struct pilot_state
{
	std::vector<std::pair<float, float>> line;
	float offset = 0.0f;   // the distance to the side of the line, to pass another car
	int at = -1, lap_start = 0, laps = 0, last_report = 0;
	std::vector<int> lap_frames;
};

static float read_float(model1 &m, uint32_t a)
{
	const uint32_t bits = m.read32(a);
	float f;
	std::memcpy(&f, &bits, 4);
	return f;
}

// The wheel (0 to 255, 128 the centre), the accelerator and the brake for this frame.
static void pilot(model1 &m, pilot_state &p, int racing, int &wheel, int &gas, int &brake, bool debug)
{
	const uint32_t car = m.read32(0x501320);
	if (car < 0x400d00 || car >= 0x400d00 + 16 * 0x280) return;
	if (p.line.empty()) {
		const uint32_t base = m.read32(car + 0xdd), count = m.read8(car + 0xe3) | m.read8(car + 0xe4) << 8;
		for (uint32_t k = 0; k < count && k < 2000; k++)
			p.line.push_back({ read_float(m, base + 16 * k), read_float(m, base + 16 * k + 4) });
		if (debug) fprintf(stderr, "pilot: line at %06x, %u points, first (%.1f, %.1f)\n", base, count, p.line.empty() ? 0 : p.line[0].first, p.line.empty() ? 0 : p.line[0].second);
		p.lap_start = racing;
	}
	const int n = int(p.line.size());
	if (n < 8) return;
	const float x = read_float(m, car + 0x1e), z = read_float(m, car + 0x26);
	// the nearest point: near the last one, or anywhere at the start
	int best = p.at;
	float best_d = 1e30f;
	for (int i = 0; i < (p.at < 0 ? n : 12); i++) {
		const int k = p.at < 0 ? i : ((p.at - 3 + i) % n + n) % n;
		const float dx = p.line[size_t(k)].first - x, dz = p.line[size_t(k)].second - z, d = dx * dx + dz * dz;
		if (d < best_d) { best_d = d; best = k; }
	}
	if (p.at >= 0 && best < p.at - n / 2) {   // the line's end to its start: a lap
		p.lap_frames.push_back(racing - p.lap_start);
		p.lap_start = racing;
		p.laps++;
	}
	p.at = best;
	auto target = p.line[size_t((best + pilot_ahead) % n)];
	// The other cars follow the same line. When a slower car is near ahead, the target moves to the side that is free.
	{
		const auto &here = p.line[size_t(best)], &next = p.line[size_t((best + 2) % n)];
		const float h = std::atan2(next.first - here.first, next.second - here.second), fx = std::sin(h), fz = std::cos(h);
		const int speed_now = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
		float side = 0.0f;
		for (uint32_t other = 0x400d00; other < 0x400d00 + 16 * 0x280; other += 0x280) {
			if (other == car) continue;
			const float ox = read_float(m, other + 0x1e) - x, oz = read_float(m, other + 0x26) - z;
			const float ahead = ox * fx + oz * fz, lateral = ox * fz - oz * fx;
			const int other_speed = m.read8(other + 0x14) | m.read8(other + 0x15) << 8;
			if (ahead > -3.0f && ahead < 12.0f + float(speed_now) * 0.12f && std::fabs(lateral) < 3.0f && other_speed < speed_now + 10)
				side = lateral >= 0.0f ? -1.0f : 1.0f;
		}
		p.offset += std::clamp(side * pilot_pass - p.offset, -0.12f, 0.12f);
		target.first += fz * p.offset;
		target.second -= fx * p.offset;
	}
	const float want = std::atan2(target.first - x, target.second - z);
	const float yaw = pilot_yaw_sign * float(int16_t(m.read8(car + 0x36) | m.read8(car + 0x37) << 8)) * (3.14159265f / 32768.0f);
	float error = want - yaw;
	while (error > 3.14159265f) error -= 6.2831853f;
	while (error < -3.14159265f) error += 6.2831853f;
	// How much the road turns ahead: each bend gives a speed for its place, and a bend that is further away allows more
	// speed now, because the car can still brake.
	const auto dir = [&](int k) {
		const auto &a0 = p.line[size_t((best + k) % n)], &a1 = p.line[size_t((best + k + 3) % n)];
		return std::atan2(a1.first - a0.first, a1.second - a0.second);
	};
	const int speed = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
	float target_speed = 330.0f;
	for (int k = 3; k <= 36; k += 3) {
		float bend = dir(k) - dir(k - 3);
		while (bend > 3.14159265f) bend -= 6.2831853f;
		while (bend < -3.14159265f) bend += 6.2831853f;
		const float allowed = 320.0f - pilot_caution * 520.0f * std::min(std::fabs(bend), 0.42f);
		target_speed = std::min(target_speed, allowed + float(k) * pilot_brake);
	}
	if (std::fabs(error) > 0.35f) target_speed = std::min(target_speed, 110.0f);
	wheel = std::clamp(int(128.0f + pilot_gain * error * 150.0f), 40, 216);
	gas = float(speed) < target_speed ? 0xff : 0x30;
	brake = float(speed) > target_speed + 25.0f ? 0xff : 0x30;
	if (debug && (racing - p.last_report >= 120 || (best_d > 100.0f && racing - p.last_report >= 15))) {
		p.last_report = racing;
		fprintf(stderr, "pilot: off %.0f frame %d point %d of %d pos (%.1f, %.1f) yaw %.2f want %.2f error %.2f speed %d target %.0f wheel %d laps %d\n",
			std::sqrt(best_d), racing, best, n, x, z, yaw, want, error, speed, target_speed, wheel, p.laps);
	}
}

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
	pilot_state pilot_data;
	const bool pilot_debug = getenv("VR_PILOT_DEBUG") != nullptr;
	damage_log = getenv("VR_LOG_DAMAGE") != nullptr;
	ram_dump = getenv("VR_RAM_DUMP");
	if (const char *e = getenv("VR_TEST_SWERVE")) swerve_at = atoi(e);
	if (const char *e = getenv("VR_TEST_BRAKE")) brake_at = atoi(e);
	if (const char *e = getenv("VR_TEST_BRAKE_PEDAL")) brake_pedal = atoi(e);
	if (const char *e = getenv("VR_PILOT_CAUTION")) pilot_caution = float(atof(e));
	if (const char *e = getenv("VR_PILOT_GAIN")) pilot_gain = float(atof(e));
	if (const char *e = getenv("VR_PILOT_PASS")) pilot_pass = float(atof(e));
	if (const char *e = getenv("VR_PILOT_BRAKE")) pilot_brake = float(atof(e));
	if (const char *e = getenv("VR_PILOT_YAW")) pilot_yaw_sign = float(atof(e));
	if (const char *e = getenv("VR_PILOT_AHEAD")) pilot_ahead = atoi(e);
	for (int frame = 1; frame <= 7000 + drive && racing < drive && ok; frame++) {
		chooser.frame(m);
		const uint8_t phase = m.work_ram()[0x1138];
		if (autopilot && racing > 600 && phase != 0x14) break;   // (the race ended: the laps so far are the result)
		const bool coin = frame >= 1000 && frame < 1010, start = frame >= 1120 && frame < 1130;
		m.m_inputs[0] = uint8_t(~((coin ? 1 : 0) | (start ? 0x10 : 0)));
		m.m_inputs[1] = m.m_inputs[2] = 0xff;
		if (view >= 0 && racing >= 20 && racing < 26) {   // (gameplay.cpp, camera_cycle: the four VR buttons)
			constexpr uint8_t system[4] = { 0x40, 0x20, 0, 0x80 };
			m.m_inputs[0] &= uint8_t(~system[view]);
			if (view == 2) m.m_inputs[1] &= uint8_t(~0x01);
		}
		int wheel = chooser.wheel() >= 0 ? chooser.wheel() : 128;
		int gas = chooser.accelerator() >= 0 ? chooser.accelerator() : phase == 0x14 ? 0xff : 0x30, brake = 0x30;
		if (autopilot && phase == 0x14 && racing > 30) pilot(m, pilot_data, racing, wheel, gas, brake, pilot_debug);
		if (swerve_at >= 0 && phase == 0x14 && racing >= swerve_at && racing < swerve_at + 40) wheel = 40;
		if (brake_at >= 0 && phase == 0x14 && racing >= brake_at) { gas = 0x30; brake = brake_pedal; }
		if (!m.set_analog_input(0, uint8_t(wheel)) || !m.set_analog_input(1, uint8_t(gas)) ||
			!m.set_analog_input(2, uint8_t(brake))) { fprintf(stderr, "missing I/O board\n"); return false; }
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
				if (brake_at >= 0) {
					const int speed_now = m.read8(player + 0x14) | m.read8(player + 0x15) << 8;
					if (racing == brake_at) { brake_speed = speed_now; brake_frames = -1; }
					if (racing > brake_at && brake_frames < 0 && speed_now < 5) {
						brake_frames = racing - brake_at;
						fprintf(stderr, "brake: from speed %d to a stop in %d race frames\n", brake_speed, brake_frames);
					}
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
				fprintf(stderr, "%s frame %d: the native code and the interpreter differ\n", names[size_t(course)].c_str(), frame);
				ok = false;
			}
		}
		if (ram_dump && m.work_ram()[0x1138] == 0x14 && racing % 20 == 0 && racing >= 200 && racing < 1000) {
			// VR_RAM_DUMP=folder (a study): the work RAM and the battery RAM on each 20th race frame from 200 to 980
			const std::string path = std::string(ram_dump) + "/ram-" + std::to_string(racing) + ".bin";
			if (FILE *f = fopen(path.c_str(), "wb")) {
				fwrite(m.work_ram().data(), 1, m.work_ram().size(), f);
				fwrite(m.nvram().data(), 1, m.nvram().size(), f);
				fclose(f);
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
	if (ok && racing < drive && !(autopilot && racing > 600)) { fprintf(stderr, "%s: the race did not start\n", names[size_t(course)].c_str()); ok = false; }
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
		if (autopilot) {
			printf("%-14s %-7s %-4s: autopilot: %d laps, frames of each lap:", names[size_t(course)].c_str(), reverse ? "reverse" : "normal", rain ? "rain" : "dry", pilot_data.laps);
			for (int f : pilot_data.lap_frames) printf(" %d", f);
			printf("\n");
		}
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
	const auto loaded = romset::load(game::vr::COURSE_PACK, { (pack / "vr.zip").string(), (pack / "model1io.zip").string() });
	if (!loaded.ok) { fprintf(stderr, "course pack: %s\n", loaded.error.c_str()); return 1; }
	const auto names = game::vr::course_pack_names(loaded.regions);
	if (names.size() < 4) { fprintf(stderr, "course pack: no course directory\n"); return 1; }
	const int first = argc == 3 ? std::atoi(argv[2]) : 0, last = argc == 3 ? first + 1 : int(names.size());
	if (first < 0 || last > int(names.size())) return 2;
	bool ok = true;
	for (int course = first; course < last; course++) {
		ok &= race(loaded.regions, names, course, 0, 0);
		if (!autopilot) ok &= race(loaded.regions, names, course, 1, 1);   // (the autopilot measures the dry lap only)
	}
	// the two mixed answers, on the first course the pack adds
	if (argc == 2 && !autopilot) {
		ok &= race(loaded.regions, names, 3, 0, 1);
		ok &= race(loaded.regions, names, 3, 1, 0);
	}
	return ok ? 0 : 1;
}
