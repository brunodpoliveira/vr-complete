#include "autopilot.h"
#include "cars.h"
#include "gameplay.h"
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
	if (const char *e = getenv("VR_PILOT_WIDE")) tune.wide = float(atof(e));
	if (const char *e = getenv("VR_PILOT_WIDE_SPEED")) tune.wide_speed = float(atof(e));
	if (const char *e = getenv("VR_PILOT_EVEN")) tune.even = float(atof(e));
	if (const char *e = getenv("VR_PILOT_FAR_GAIN")) tune.far_gain = float(atof(e));
	if (const char *e = getenv("VR_PILOT_STEP_ASIDE")) tune.step_aside = atoi(e);
	if (const char *e = getenv("VR_PILOT_CROSS")) tune.cross = float(atof(e));
	if (const char *e = getenv("VR_PILOT_CROSS_MAX")) tune.cross_max = float(atof(e));
	if (const char *e = getenv("VR_PILOT_FOLLOW_WIDTH")) tune.follow_width = float(atof(e));
	if (const char *e = getenv("VR_PILOT_PASS_WIDTH")) tune.pass_width = float(atof(e));
	if (const char *e = getenv("VR_PILOT_PASS_KEEP")) tune.pass_keep = float(atof(e));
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
		const float length = spacing;
		spacing = line.empty() ? 8.0f : spacing / float(line.size());
		road.clear();
		road_at.clear();
		if (tune.even > 0.0f && line.size() >= 8) {
			const int count = std::max(8, int(std::lround(length / tune.even)));
			const float each = length / float(count);
			float along = 0.0f;   // the distance from point 0 to point k of the line
			for (size_t k = 0; k < line.size(); k++) {
				const auto &a = line[k], &b = line[(k + 1) % line.size()];
				const float d = std::hypot(b.first - a.first, b.second - a.second);
				road_at.push_back(int(std::lround(along / each)) % count);
				while (int(road.size()) < count && float(road.size()) * each < along + d) {
					const float t = d > 0.0f ? (float(road.size()) * each - along) / d : 0.0f;
					road.push_back({ a.first + t * (b.first - a.first), a.second + t * (b.second - a.second) });
				}
				along += d;
			}
			spacing = each;
		}
	}
	const int n = int(line.size());
	if (n < 8) return false;
	// The line that the car steers at and that gives the bends: the line, or with `even` the evenly spaced `road`
	const bool on_road = !road.empty();
	const auto &way = on_road ? road : line;
	const float x = read_float(m, car + 0x1e), z = read_float(m, car + 0x26);
	// the nearest point: near the last one, or anywhere at the start. After the car goes to the points of `via`, a third of
	// the line ahead: a fork can end far along the line (GitHub issue 8, report 3: the shortcut of Sand Park joins 106 points
	// after its split, and the car steered back to the point where it left the line). In that third, the first point within
	// 20 units ends the search: a line that crosses itself has a second near point farther on (GitHub issue 8, report 4: on
	// Highland, after its second fork, the car steered to the far pass of the bridge crossing and drove 190 units off)
	int best = at;
	float best_d = 1e30f;
	const bool wide = at >= 0 && via_next >= 0;
	const int search = at < 0 ? n : wide ? std::max(12, n / 3) : 12;
	for (int i = 0; i < search; i++) {
		const int k = at < 0 ? i : ((at - 3 + i) % n + n) % n;
		const float dx = line[size_t(k)].first - x, dz = line[size_t(k)].second - z, d = dx * dx + dz * dz;
		if (d < best_d) { best_d = d; best = k; }
		else if (wide && best_d < 400.0f) break;     // (past the first near point's minimum)
	}
	// The line's end to its start: a lap. The line's start to its end: the car is back over the start line (the game put it
	// back, or it drove back), and the next crossing ahead is the same lap again, not a new one (report 32: on Monaco the
	// game put the car back 70 units over the line after the pit wall, and a lap of 352 frames was counted).
	if (at >= 0 && best < at - n / 2) {
		if (back_crossings > 0) {
			back_crossings--;
		} else {
			m_lap_frames.push_back(racing - lap_start);
			lap_start = racing;
			m_laps++;
		}
	} else if (at >= 0 && best > at + n / 2) {
		back_crossings++;
	}
	at = best;
	const int wn = int(way.size()), wb = on_road ? road_at[size_t(best)] : best;   // `way` and the nearest point on it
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
			const auto &a = way[size_t((wb + k) % wn)], &b = way[size_t((wb + k + 1) % wn)];
			return std::hypot(b.first - a.first, b.second - a.second);
		};
		float along = 0.0f;
		for (int k = 0; k < ahead; k++) along += step(k);
		while (along < tune.join * std::sqrt(best_d) && ahead < wn / 4) along += step(ahead++);
	}
	auto target = way[size_t((wb + ahead) % wn)];
	float near_d = 1e9f, near_ahead = 0.0f, near_lateral = 0.0f;   // the nearest other car, for the debug line
	int near_speed = 0;
	float follow_speed = 1e9f;                                     // see `follow`
	float mine_debug = 0.0f;                                       // the car's distance to the side of the line, for the debug line
	// The other cars follow the same line. When a slower car is near ahead, the target moves to the side that is free.
	{
		const auto &here = line[size_t(best)], &next = line[size_t((best + 2) % n)];
		const float h = std::atan2(next.first - here.first, next.second - here.second), fx = std::sin(h), fz = std::cos(h);
		const int speed_now = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
		float side = 0.0f;
		for (uint32_t other = CAR_RECORDS; other < car_record(race_car_count(m)); other += CAR_RECORD_BYTES) {
			if (other == car || time_trial_ghost(m, other)) continue;   // (the ghost of a time trial is not traffic)
			const float ox = read_float(m, other + 0x1e) - x, oz = read_float(m, other + 0x26) - z;
			const float ahead = ox * fx + oz * fz, lateral = ox * fz - oz * fx;
			const int other_speed = m.read8(other + 0x14) | m.read8(other + 0x15) << 8;
			if (std::hypot(ox, oz) < near_d) near_d = std::hypot(ox, oz), near_ahead = ahead, near_lateral = lateral, near_speed = other_speed;
			if (ahead > -3.0f && ahead < 12.0f + float(speed_now) * 0.12f && std::fabs(lateral) < tune.pass_width && other_speed < speed_now + 10)
				side = lateral >= 0.0f ? -1.0f : 1.0f;
			// With `pass_keep`: the car is beside that car, more than `pass_width` from it. It keeps to its side until it passes.
			else if (side == 0.0f && pass_side != 0.0f && ahead > -3.0f && ahead < 12.0f + float(speed_now) * 0.12f &&
			         std::fabs(lateral) < tune.pass_keep && lateral * pass_side < 0.0f && other_speed < speed_now + 10)
				side = pass_side;
			// With `follow`: a slower car close ahead and in the car's way. The move to the side takes about 30 frames, so
			// before it is done the car keeps to the speed of the other car (on Highland it hit them and lost up to 300 frames)
			if (tune.follow > 0.0f && ahead > 0.0f && ahead < tune.follow + float(speed_now) * 0.05f && std::fabs(lateral) < tune.follow_width)
				follow_speed = std::min(follow_speed, float(other_speed));
		}
		// `step_aside`: stuck on the line
		if (tune.step_aside > 0 && speed_now < 50 && std::sqrt(best_d) <= tune.far && racing >= aside_until) {
			const int moved = std::abs(best - slow_point), apart = std::min(moved, n - moved);
			if (slow_since < 0 || apart >= 2) slow_since = racing, slow_point = best;
			else if (racing - slow_since > tune.step_aside) {
				aside = aside > 0.0f ? -5.0f : 5.0f;
				aside_until = racing + 90;
				slow_since = -1;
				if (debug) fprintf(stderr, "pilot: frame %d, stuck at point %d: %.0f units to the side\n", racing, best, aside);
			}
		}
		else if (racing >= aside_until) slow_since = -1;
		pass_side = side;
		const float goal = racing < aside_until ? aside : side * tune.pass;
		offset += std::clamp(goal - offset, -0.12f, 0.12f);
		mine_debug = (x - here.first) * fz - (z - here.second) * fx;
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
	// With `cross`: the distance to the car's place beside the line adds to the error (not far from the line, and not on the
	// points of `via`: there `join` and `unstick_frames` steer)
	float steer = error;
	if (tune.cross > 0.0f && !on_via && std::sqrt(best_d) <= tune.far)
		steer += std::clamp(tune.cross * (offset + tune.side - mine_debug), -tune.cross_max, tune.cross_max);
	// How much the road turns ahead: each bend gives a speed for its place, and a bend that is further away allows more
	// speed now, because the car can still brake.
	// With `by_distance` the bends and the braking distance count in units of road, with a step of 3 points of 8 units (the
	// points of Bay Bridge): the points of a kit course are about 10 units apart, and in points its bends look sharper.
	const float scale = tune.by_distance ? spacing / 8.0f : 1.0f;
	const int step = std::max(1, int(std::lround(3.0f / scale))), window = int(std::lround(36.0f / scale));
	const auto dir = [&](int k) {
		const auto &a0 = way[size_t((wb + k) % wn)], &a1 = way[size_t((wb + k + step) % wn)];
		return std::atan2(a1.first - a0.first, a1.second - a0.second);
	};
	const int speed = m.read8(car + 0x14) | m.read8(car + 0x15) << 8;
	if (last_speed - speed > 4 && racing - hit_frame > 30) {
		m_hits++;
		hit_frame = racing;
		if (debug) fprintf(stderr, "pilot: frame %d, a hit at point %d: speed %d to %d\n", racing, best, last_speed, speed);
	}
	last_speed = speed;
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
	if (std::fabs(error) > tune.wide) target_speed = std::min(target_speed, tune.wide_speed);
	target_speed = std::min(target_speed, follow_speed);
	if (on_via) target_speed = std::min(target_speed, tune.via_speed);
	const float gain = std::sqrt(best_d) > tune.far ? tune.far_gain : tune.gain;
	wheel = std::clamp(int(128.0f + gain * steer * 150.0f), 40, 216);
	gas = float(speed) < target_speed ? 0xff : tune.lift;
	brake = float(speed) > target_speed + 25.0f ? 0xff : 0x30;
	if (debug && (racing - last_report >= debug_period || (best_d > 100.0f && racing - last_report >= 15))) {
		last_report = racing;
		fprintf(stderr, "pilot: off %.0f frame %d point %d of %d pos (%.1f, %.1f) yaw %.2f want %.2f error %.2f speed %d target %.0f wheel %d gas %d brake %d laps %d car %.0f %.0f %d side %.1f %.1f\n",
			std::sqrt(best_d), racing, best, n, x, z, yaw, want, error, speed, target_speed, wheel, gas, brake, m_laps, near_ahead,
			near_lateral, near_speed, offset, mine_debug);
	}
	return true;
}

}
