#include "autopilot.h"
#include "cars.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace game::vr {

namespace {
float read_float(model1 &m, uint32_t a)
{
	const uint32_t bits = m.read32(a);
	float f;
	std::memcpy(&f, &bits, 4);
	return f;
}
}

void autopilot::tune_from_environment()
{
	if (const char *e = getenv("VR_PILOT_GAIN")) tune.gain = float(atof(e));
	if (const char *e = getenv("VR_PILOT_AHEAD")) tune.ahead = atoi(e);
	if (const char *e = getenv("VR_PILOT_YAW")) tune.yaw_sign = float(atof(e));
	if (const char *e = getenv("VR_PILOT_CAUTION")) tune.caution = float(atof(e));
	if (const char *e = getenv("VR_PILOT_PASS")) tune.pass = float(atof(e));
	if (const char *e = getenv("VR_PILOT_BRAKE")) tune.brake = float(atof(e));
	if (const char *e = getenv("VR_PILOT_SIDE")) tune.side = float(atof(e));
	if (const char *e = getenv("VR_PILOT_JOIN")) tune.join = float(atof(e));
	if (const char *e = getenv("VR_PILOT_UNSTICK")) tune.unstick_frames = atoi(e);
	if (const char *e = getenv("VR_PILOT_DEAD")) tune.dead = float(atof(e));
	if (const char *e = getenv("VR_PILOT_LOOK")) tune.look = float(atof(e));
	if (const char *e = getenv("VR_PILOT_LOOK_MIN")) tune.look_min = float(atof(e));
	if (const char *e = getenv("VR_PILOT_LOOK_MAX")) tune.look_max = float(atof(e));
	if (const char *e = getenv("VR_PILOT_LIFT")) tune.lift = atoi(e);
	if (const char *e = getenv("VR_PILOT_BY_DISTANCE")) tune.by_distance = atoi(e) != 0;
	if (const char *e = getenv("VR_PILOT_FOLLOW")) tune.follow = float(atof(e));
	debug = getenv("VR_PILOT_DEBUG") != nullptr;
	if (debug) debug_period = std::max(1, atoi(getenv("VR_PILOT_DEBUG")) > 1 ? atoi(getenv("VR_PILOT_DEBUG")) : 120);
	if (const char *e = getenv("VR_PILOT_VIA")) {
		tune.via.clear();
		float x, z;
		int used = 0;
		while (std::sscanf(e, " %f %f%n", &x, &z, &used) == 2) {
			tune.via.push_back({ x, z });
			e += used;
		}
	}
	if (const char *e = getenv("VR_PILOT_VIA_LAP")) tune.via_lap = atoi(e);
	if (const char *e = getenv("VR_PILOT_VIA_REACH")) tune.via_reach = float(atof(e));
	if (const char *e = getenv("VR_PILOT_VIA_SPEED")) tune.via_speed = float(atof(e));
}

bool autopilot::drive(model1 &m, int racing, int &wheel, int &gas, int &brake)
{
	const uint32_t car = m.read32(0x501320);
	if (car_record_index(car) < 0) return false;
	if (line.empty()) {
		const uint32_t base = m.read32(car + 0xdd), count = m.read8(car + 0xe3) | m.read8(car + 0xe4) << 8;
		for (uint32_t k = 0; k < count && k < 2000; k++)
			line.push_back({ read_float(m, base + 16 * k), read_float(m, base + 16 * k + 4) });
		if (debug) fprintf(stderr, "pilot: line at %06x, %u points, first (%.1f, %.1f)\n", base, count, line.empty() ? 0 : line[0].first, line.empty() ? 0 : line[0].second);
		lap_start = racing;
		spacing = 0.0f;
		for (size_t k = 0; k < line.size(); k++)
			spacing += std::hypot(line[(k + 1) % line.size()].first - line[k].first, line[(k + 1) % line.size()].second - line[k].second);
		spacing = line.empty() ? 8.0f : spacing / float(line.size());
	}
	const int n = int(line.size());
	if (n < 8) return false;
	const float x = read_float(m, car + 0x1e), z = read_float(m, car + 0x26);
	// the nearest point: near the last one, or anywhere at the start
	int best = at;
	float best_d = 1e30f;
	for (int i = 0; i < (at < 0 ? n : 12); i++) {
		const int k = at < 0 ? i : ((at - 3 + i) % n + n) % n;
		const float dx = line[size_t(k)].first - x, dz = line[size_t(k)].second - z, d = dx * dx + dz * dz;
		if (d < best_d) { best_d = d; best = k; }
	}
	if (at >= 0 && best < at - n / 2) {   // the line's end to its start: a lap
		m_lap_frames.push_back(racing - lap_start);
		lap_start = racing;
		m_laps++;
	}
	at = best;
	// The point to steer at: `ahead` points on, or with `look` a distance that grows with the speed (`look` units for each
	// unit of speed, from `look_min` to `look_max` units of road)
	int ahead = tune.ahead;
	if (tune.look > 0.0f) {
		const int speed_now = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
		ahead = std::max(1, int(std::lround(std::clamp(tune.look * float(speed_now), tune.look_min, tune.look_max) / spacing)));
	}
	// Far from the line (further than `far`: on the grid, or after a crash), the point to steer at is at least `join` times
	// that distance on. The car then joins the line at a small angle. On Big Forest a barrier stands between the grid and
	// the line, and with a near point the car turned into it again and again: a slow car (the GO KART) stopped there.
	if (std::sqrt(best_d) > tune.far) {
		const auto step = [&](int k) {
			const auto &a = line[size_t((best + k) % n)], &b = line[size_t((best + k + 1) % n)];
			return std::hypot(b.first - a.first, b.second - a.second);
		};
		float along = 0.0f;
		for (int k = 0; k < ahead; k++) along += step(k);
		while (along < tune.join * std::sqrt(best_d) && ahead < n / 4) along += step(ahead++);
	}
	auto target = line[size_t((best + ahead) % n)];
	float near_d = 1e9f, near_ahead = 0.0f, near_lateral = 0.0f;   // the nearest other car, for the debug line
	int near_speed = 0;
	float follow_speed = 1e9f;                                     // see `follow`
	// The other cars follow the same line. When a slower car is near ahead, the target moves to the side that is free.
	{
		const auto &here = line[size_t(best)], &next = line[size_t((best + 2) % n)];
		const float h = std::atan2(next.first - here.first, next.second - here.second), fx = std::sin(h), fz = std::cos(h);
		const int speed_now = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
		float side = 0.0f;
		for (uint32_t other = CAR_RECORDS; other < car_record(race_car_count(m)); other += CAR_RECORD_BYTES) {
			if (other == car) continue;
			const float ox = read_float(m, other + 0x1e) - x, oz = read_float(m, other + 0x26) - z;
			const float ahead = ox * fx + oz * fz, lateral = ox * fz - oz * fx;
			const int other_speed = m.read8(other + 0x14) | m.read8(other + 0x15) << 8;
			if (std::hypot(ox, oz) < near_d) near_d = std::hypot(ox, oz), near_ahead = ahead, near_lateral = lateral, near_speed = other_speed;
			if (ahead > -3.0f && ahead < 12.0f + float(speed_now) * 0.12f && std::fabs(lateral) < 3.0f && other_speed < speed_now + 10)
				side = lateral >= 0.0f ? -1.0f : 1.0f;
			// With `follow`: a slower car close ahead and in the car's way. The move to the side takes about 30 frames, so
			// before it is done the car keeps to the speed of the other car (on Highland it hit them and lost up to 300 frames)
			if (tune.follow > 0.0f && ahead > 0.0f && ahead < tune.follow + float(speed_now) * 0.05f && std::fabs(lateral) < 3.5f)
				follow_speed = std::min(follow_speed, float(other_speed));
		}
		offset += std::clamp(side * tune.pass - offset, -0.12f, 0.12f);
		target.first += fz * (offset + tune.side);
		target.second -= fx * (offset + tune.side);
	}
	// The points of `via` (a test of a pit stop): after `via_lap` laps, the car drives through them in their order
	bool on_via = false;
	if (!tune.via.empty() && m_laps >= tune.via_lap && via_next < int(tune.via.size())) {
		const auto distance = [&](int k) { return std::hypot(tune.via[size_t(k)].first - x, tune.via[size_t(k)].second - z); };
		if (via_next < 0 && distance(0) < tune.via_reach) {
			via_next = 0;
			if (debug) fprintf(stderr, "pilot: frame %d, to the via points at (%.1f, %.1f)\n", racing, x, z);
		}
		// a point is passed when the car is near it or has it behind (after a pit stop the game puts the car further on)
		const float heading = tune.yaw_sign * float(int16_t(m.read8(car + 0x36) | m.read8(car + 0x37) << 8)) * (3.14159265f / 32768.0f);
		const auto behind = [&](int k) {
			return (tune.via[size_t(k)].first - x) * std::sin(heading) + (tune.via[size_t(k)].second - z) * std::cos(heading) < 0.0f;
		};
		while (via_next >= 0 && via_next < int(tune.via.size()) && (distance(via_next) < 6.0f || behind(via_next))) via_next++;
		if (via_next >= 0 && via_next < int(tune.via.size())) {
			target = tune.via[size_t(via_next)];
			on_via = true;
		}
	}
	float want = std::atan2(target.first - x, target.second - z);
	const float yaw = tune.yaw_sign * float(int16_t(m.read8(car + 0x36) | m.read8(car + 0x37) << 8)) * (3.14159265f / 32768.0f);
	// A barrier between the car and the line (on Big Forest, beside the grid). When the car pushes into it, the barrier
	// holds the car's heading, and the car loses all its speed: a slow car (the GO KART) stopped there. So, far from the
	// line, the car is `blocked` when the barrier turns it away from the line (a bump), or when it does not get nearer to
	// the line in 30 frames. Then it drives parallel to the line for `unstick_frames`, and tries again.
	{
		const auto wrap = [](float a) {
			while (a > 3.14159265f) a -= 6.2831853f;
			while (a < -3.14159265f) a += 6.2831853f;
			return a;
		};
		const auto &a = line[size_t(best)], &b = line[size_t((best + 3) % n)];
		const float h = std::atan2(b.first - a.first, b.second - a.second);
		const float toward = wrap(std::atan2(a.first - x, a.second - z) - h) >= 0.0f ? 1.0f : -1.0f;
		const float off_now = std::sqrt(best_d), turn = wrap(yaw - last_yaw);
		last_yaw = yaw;
		const bool far = tune.unstick_frames > 0 && racing > 60 && off_now > tune.far;
		if (!far) blocked = false;
		else if (blocked && racing - blocked_at >= tune.unstick_frames) blocked = false, mark_frame = racing, mark_off = off_now;
		else if (!blocked && (toward * turn < -0.04f || (racing - mark_frame >= 30 && mark_off - off_now < 0.3f))) blocked = true, blocked_at = racing;
		if (racing - mark_frame >= 30) mark_frame = racing, mark_off = off_now;
		if (blocked && !on_via) want = h;
	}
	float error = want - yaw;
	while (error > 3.14159265f) error -= 6.2831853f;
	while (error < -3.14159265f) error += 6.2831853f;
	// How much the road turns ahead: each bend gives a speed for its place, and a bend that is further away allows more
	// speed now, because the car can still brake.
	// With `by_distance` the bends and the braking distance count in units of road, with a step of 3 points of 8 units (the
	// points of Bay Bridge): the points of a kit course are about 10 units apart, and in points its bends look sharper.
	const float scale = tune.by_distance ? spacing / 8.0f : 1.0f;
	const int step = std::max(1, int(std::lround(3.0f / scale))), window = int(std::lround(36.0f / scale));
	const auto dir = [&](int k) {
		const auto &a0 = line[size_t((best + k) % n)], &a1 = line[size_t((best + k + step) % n)];
		return std::atan2(a1.first - a0.first, a1.second - a0.second);
	};
	const int speed = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
	float target_speed = 330.0f;
	for (int k = step; k <= window; k += step) {
		float bend = dir(k) - dir(k - step);
		while (bend > 3.14159265f) bend -= 6.2831853f;
		while (bend < -3.14159265f) bend += 6.2831853f;
		// (the turn over 24 units of road: `step` points are only about 24 units)
		const float turn = tune.by_distance ? std::fabs(bend) * 24.0f / (float(step) * spacing) : std::fabs(bend);
		const float sharp = std::min(std::max(turn - tune.dead, 0.0f), 0.42f);
		const float allowed = 320.0f - tune.caution * 520.0f * sharp;
		target_speed = std::min(target_speed, allowed + float(k) * scale * tune.brake);
	}
	if (std::fabs(error) > 0.35f) target_speed = std::min(target_speed, 110.0f);
	target_speed = std::min(target_speed, follow_speed);
	if (on_via) target_speed = std::min(target_speed, tune.via_speed);
	wheel = std::clamp(int(128.0f + tune.gain * error * 150.0f), 40, 216);
	gas = float(speed) < target_speed ? 0xff : tune.lift;
	brake = float(speed) > target_speed + 25.0f ? 0xff : 0x30;
	if (debug && (racing - last_report >= debug_period || (best_d > 100.0f && racing - last_report >= 15))) {
		last_report = racing;
		fprintf(stderr, "pilot: off %.0f frame %d point %d of %d pos (%.1f, %.1f) yaw %.2f want %.2f error %.2f speed %d target %.0f wheel %d gas %d brake %d laps %d car %.0f %.0f %d\n",
			std::sqrt(best_d), racing, best, n, x, z, yaw, want, error, speed, target_speed, wheel, gas, brake, m_laps, near_ahead,
			near_lateral, near_speed);
	}
	return true;
}

}
