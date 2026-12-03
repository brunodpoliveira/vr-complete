#include "relody.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <sstream>

namespace game::vr {

namespace {
// docs/OPTION-B.md, "Cars and opponents": the car records and their fields.
constexpr uint32_t PLAYER_POINTER = 0x501320;
constexpr uint32_t CARS = 0x400d00, CAR_BYTES = 0x280;
constexpr uint32_t CAR_X = 0x1e, CAR_Z = 0x26, CAR_YAW = 0x36, CAR_PERFORMANCE = 0x3c;
// A car's line: the address of its table of 16-byte points (x and z as floats at +0 and +4), its place in the table as a
// byte offset, and the count of points.
constexpr uint32_t CAR_LINE = 0xdd, CAR_LINE_AT = 0xe1, CAR_LINE_POINTS = 0xe3;
constexpr int LINE_OPINION = 12;       // a driver changes its line from this opinion, for or against the player: the
                                       // opinion where its word changes to Cold or to Friendly (30 before report 10)
constexpr float LINE_AHEAD = 30.0f, LINE_ACROSS = 9.0f;   // ... while it is this near in front of the player
constexpr int LINE_GAP = 60;           // frames between two line changes of a driver
// A car is 1.5 wide and 4.2 long. Two cars touch when their middles are nearer than this, along and across.
constexpr float TOUCH_ALONG = 4.0f, TOUCH_ACROSS = 1.45f;
constexpr float SIDE_ALONG = 3.0f, SIDE_ACROSS = 4.0f;   // side by side: beside each other on the same road
constexpr float PASS_ACROSS = 9.0f;                      // a pass counts only for a car on the same road
constexpr int CONTACT_GAP = 90;        // frames: one contact gives one event
constexpr int ROUGH_FRAMES = 240;      // a pass in the four seconds after a contact is a rough pass
constexpr int SIDE_FRAMES = 120;       // two seconds side by side give one event
constexpr int PASS_GAP = 180;          // frames: a car that goes in front and behind again gives one event
// The pace: the most that a driver's performance number changes near the player, at an opinion of 60 or more against 0.
// The other drivers have 4/5 of the F-1's speed on a straight, so a small change does not change a race.
// A friendly driver that slows on the line is also in the way, so its change is small.
constexpr float FRIEND_CLEAR = 2.5f;      // a friend lifts only when it is this far to the side of the player
constexpr float HOSTILE_DEFENDS = 0.18f, HOSTILE_ATTACKS = 0.22f, FRIEND_YIELDS = 0.15f;   // (a friend lifted 8 % before report 10)

float read_float(model1 &m, uint32_t a)
{
	const uint32_t bits = m.read32(a);
	float f;
	std::memcpy(&f, &bits, 4);
	return f;
}

// The player's record, or 0.
uint32_t player_record(model1 &m)
{
	const uint32_t player = m.read32(PLAYER_POINTER);
	return car_record_index(player) < 0 ? 0 : player;
}
}

const char *relody_event_name(relody_event::kind what)
{
	using kind = relody_event::kind;
	switch (what) {
	case kind::hit_from_behind: return "the player hit the driver from behind";
	case kind::side_contact: return "a contact side by side";
	case kind::hit_by_driver: return "the driver hit the player from behind";
	case kind::clean_pass: return "a clean pass by the player";
	case kind::rough_pass: return "a pass by the player after a contact";
	case kind::passed_by_driver: return "the driver passed the player";
	case kind::wheel_to_wheel: return "two seconds side by side with no contact";
	}
	return "";
}

const char *relody_event_note(relody_event::kind what)
{
	using kind = relody_event::kind;
	switch (what) {
	case kind::hit_from_behind: return "you hit it from behind";
	case kind::side_contact: return "a contact side by side";
	case kind::hit_by_driver: return "it hit you from behind";
	case kind::clean_pass: return "a clean pass";
	case kind::rough_pass: return "a pass after a contact";
	case kind::passed_by_driver: return "it passed you";
	case kind::wheel_to_wheel: return "side by side with no contact";
	}
	return "";
}

int relody_event_value(relody_event::kind what)
{
	using kind = relody_event::kind;
	switch (what) {
	// (report 10 of the project owner, docs/ROADMAP.md: with the first values, -12 to 3, a session of play left 14 of 15
	// drivers below the opinion where the pace starts to change. These values are about three times those.)
	case kind::hit_from_behind: return -30;
	case kind::side_contact: return -15;
	case kind::hit_by_driver: return -2;
	case kind::clean_pass: return 4;   // (8 before 2026-12-03: 35 of his 39 drivers were Friendly or Ally)
	case kind::rough_pass: return -10;
	case kind::passed_by_driver: return 1;
	case kind::wheel_to_wheel: return 3;
	}
	return 0;
}

std::vector<relody_event> relody_observer::frame(model1 &machine)
{
	std::vector<relody_event> events;
	const uint32_t player = player_record(machine);
	if (!player) return events;
	m_frame++;
	const float x = read_float(machine, player + CAR_X), z = read_float(machine, player + CAR_Z);
	// (the heading word turns against atan2(x, z): autopilot.h)
	const float yaw = -float(int16_t(machine.read8(player + CAR_YAW) | machine.read8(player + CAR_YAW + 1) << 8)) * (3.14159265f / 32768.0f);
	const float fx = std::sin(yaw), fz = std::cos(yaw);
	int driver = 0;
	for (int record = 0; record < race_car_count(machine); record++) {
		const uint32_t car = CARS + CAR_BYTES * uint32_t(record);
		if (car == player) continue;
		driver++;
		seen &s = m_seen[size_t(driver)];
		const float dx = read_float(machine, car + CAR_X) - x, dz = read_float(machine, car + CAR_Z) - z;
		const float ahead = dx * fx + dz * fz, lateral = dx * fz - dz * fx;
		const bool touch = std::fabs(ahead) < TOUCH_ALONG && std::fabs(lateral) < TOUCH_ACROSS;
		if (touch && m_frame - s.last_contact > CONTACT_GAP) {
			using kind = relody_event::kind;
			// Which car ran into the other: the one behind, when the cars are one after the other.
			const kind what = std::fabs(ahead) < 1.5f ? kind::side_contact : ahead > 0 ? kind::hit_from_behind : kind::hit_by_driver;
			events.push_back({ what, driver, m_frame });
		}
		if (touch) { s.last_contact = m_frame; s.side_frames = 0; }
		if (s.known && std::fabs(lateral) < PASS_ACROSS && std::fabs(ahead) < 30.0f && m_frame - s.pass_guard > PASS_GAP) {
			using kind = relody_event::kind;
			if (s.ahead > 0 && ahead <= 0) {          // the driver was in front and is now behind: the player passed
				events.push_back({ m_frame - s.last_contact <= ROUGH_FRAMES ? kind::rough_pass : kind::clean_pass, driver, m_frame });
				s.pass_guard = m_frame;
			} else if (s.ahead < 0 && ahead >= 0) {   // the driver passed the player
				events.push_back({ kind::passed_by_driver, driver, m_frame });
				s.pass_guard = m_frame;
			}
		}
		if (!touch && std::fabs(ahead) < SIDE_ALONG && std::fabs(lateral) < SIDE_ACROSS) {
			if (++s.side_frames == SIDE_FRAMES) {
				events.push_back({ relody_event::kind::wheel_to_wheel, driver, m_frame });
				s.side_frames = 0;
			}
		} else if (!touch) s.side_frames = 0;
		s.known = true;
		s.ahead = ahead;
		s.lateral = lateral;
	}
	return events;
}

void relody_opinions::add(const relody_event &event)
{
	if (event.driver < 1 || event.driver >= RELODY_DRIVERS) return;
	int &v = value[size_t(event.driver)];
	int step = relody_event_value(event.what);
	if (relody_temper(event.driver) <= GRUDGE) step = step > 0 ? step / 2 : step * 3 / 2;
	v = std::clamp(v + step, -100, 100);
}

int relody_temper(int driver)
{
	// 15 tempers, the same for driver N and N + 15: a mean of -11, 7 of 15 Cold or Hostile, 3 Friendly, 5 with a grudge
	static constexpr std::array<int, 15> TEMPERS{ { -45, 10, -25, 30, -5, -60, 0, 20, -30, -15, 15, -40, 5, -20, 0 } };
	return driver < 1 ? 0 : TEMPERS[size_t((driver - 1) % 15)];
}

void relody_opinions::settle(int drivers)
{
	for (int d = 1; d < std::min(drivers, RELODY_DRIVERS); d++) {
		int &v = value[size_t(d)];
		v += int(std::lround(float(relody_temper(d) - v) * SETTLE));
	}
}

relody_opinions relody_race_opinions(model1 &machine, const relody_opinions &opinions, std::array<bool, RELODY_DRIVERS> *top)
{
	constexpr uint32_t CAR_PLACE = 0x123;   // of a car record: its place in the race, 0 the first
	relody_opinions out = opinions;
	if (top) top->fill(false);
	const uint32_t player = player_record(machine);
	if (!player) return out;
	int driver = 0;
	for (int record = 0; record < race_car_count(machine); record++) {
		const uint32_t car = CARS + CAR_BYTES * uint32_t(record);
		if (car == player) continue;
		driver++;
		if (machine.read8(car + CAR_PLACE) >= TOP_DEFEND) continue;
		out.value[size_t(driver)] = -100;
		if (top) (*top)[size_t(driver)] = true;
	}
	return out;
}

const char *relody_opinions::word(int value)
{
	return value <= -40 ? "Hostile" : value <= -12 ? "Cold" : value < 12 ? "Neutral" : value < 40 ? "Friendly" : "Ally";
}

std::string relody_opinions::text() const
{
	std::ostringstream out;
	int last = RELODY_SAVED - 1;
	for (int k = RELODY_SAVED; k < RELODY_DRIVERS; k++) if (value[size_t(k)]) last = k;
	for (int k = 1; k <= last; k++) out << (k > 1 ? "," : "") << value[size_t(k)];
	return out.str();
}

relody_opinions relody_opinions::from_text(const std::string &text)
{
	relody_opinions out, none;
	std::istringstream in(text);
	int k = 1;
	for (std::string item; std::getline(in, item, ',');) {
		char *end = nullptr;
		const long v = strtol(item.c_str(), &end, 10);
		if (end == item.c_str() || *end || v < -100 || v > 100 || k >= RELODY_DRIVERS) return none;
		out.value[size_t(k++)] = int(v);
	}
	return k >= RELODY_SAVED ? out : none;   // (15 opinions or more)
}

float relody_pace(int opinion, float ahead, float lateral)
{
	if (std::fabs(lateral) > 12.0f) return 1.0f;               // (another road part)
	const float strength = std::clamp(float(std::abs(opinion)) / 40.0f, 0.0f, 1.0f);   // (full at Hostile and at Ally)
	if (opinion <= -12) {
		// hostile: it defends in front of the player (to 40 behind it), and attacks from behind (to 60)
		if (ahead > 0 && ahead < 40.0f) return 1.0f + HOSTILE_DEFENDS * strength;
		if (ahead <= 0 && ahead > -60.0f) return 1.0f + HOSTILE_ATTACKS * strength;
	} else if (opinion >= 12) {
		// friendly: it lets the player pass when the player is close behind it. It does not lift while it is in the
		// player's way: a car that slows directly in front of the player gets hit. Its line moves it to the side first.
		if (ahead > 0 && ahead < 25.0f && std::fabs(lateral) >= FRIEND_CLEAR) return 1.0f - FRIEND_YIELDS * strength;
	}
	return 1.0f;
}

void relody_pacer::frame(model1 &machine, const relody_opinions &opinions)
{
	changed.clear();
	const uint32_t player = player_record(machine);
	if (!player) return;
	const float x = read_float(machine, player + CAR_X), z = read_float(machine, player + CAR_Z);
	const float yaw = -float(int16_t(machine.read8(player + CAR_YAW) | machine.read8(player + CAR_YAW + 1) << 8)) * (3.14159265f / 32768.0f);
	const float fx = std::sin(yaw), fz = std::cos(yaw);
	int driver = 0;
	for (int record = 0; record < race_car_count(machine); record++) {
		const uint32_t car = CARS + CAR_BYTES * uint32_t(record);
		if (car == player) continue;
		driver++;
		const size_t r = size_t(record);
		// The game's own number: what the record holds when it is not what this code wrote.
		const uint32_t now = machine.read32(car + CAR_PERFORMANCE);
		if (now != m_written[r] || !m_base[r]) m_base[r] = now;
		if (!m_base[r]) continue;
		const float dx = read_float(machine, car + CAR_X) - x, dz = read_float(machine, car + CAR_Z) - z;
		const float factor = relody_pace(opinions.value[size_t(driver)], dx * fx + dz * fz, dx * fz - dz * fx) * extra;
		float value;
		std::memcpy(&value, &m_base[r], 4);
		value *= factor;
		uint32_t bits;
		std::memcpy(&bits, &value, 4);
		if (factor == 1.0f) bits = m_base[r];
		if (bits != now) machine.write32(car + CAR_PERFORMANCE, bits);
		m_written[r] = bits;
	}
	if (!lines) return;
	// The lines. Each record's own line is the one that it has when this code first sees it.
	m_frame++;
	for (int record = 0; record < race_car_count(machine); record++) {
		const uint32_t car = CARS + CAR_BYTES * uint32_t(record);
		if (!m_own[size_t(record)].base)
			m_own[size_t(record)] = { machine.read32(car + CAR_LINE), int(machine.read8(car + CAR_LINE_POINTS) | machine.read8(car + CAR_LINE_POINTS + 1) << 8) };
	}
	driver = 0;
	for (int record = 0; record < race_car_count(machine); record++) {
		const uint32_t car = CARS + CAR_BYTES * uint32_t(record);
		if (car == player) continue;
		driver++;
		const size_t r = size_t(record);
		const line own = m_own[r];
		if (!own.base || own.points < 8) continue;
		const int opinion = opinions.value[size_t(driver)];
		const float cx = read_float(machine, car + CAR_X), cz = read_float(machine, car + CAR_Z);
		const float dx = cx - x, dz = cz - z, ahead = dx * fx + dz * fz, lateral = dx * fz - dz * fx;
		line want = own;
		if (std::abs(opinion) >= LINE_OPINION && ahead > 2.0f && ahead < LINE_AHEAD && std::fabs(lateral) < LINE_ACROSS) {
			// The place in front of the player at the driver's distance, and each line's point where the driver is on its line.
			const float px = x + fx * ahead, pz = z + fz * ahead;
			const uint32_t at = machine.read8(car + CAR_LINE_AT) | uint32_t(machine.read8(car + CAR_LINE_AT + 1)) << 8;
			float best = opinion < 0 ? 1e30f : -1.0f;
			for (int other = 0; other < race_car_count(machine); other++) {
				const line candidate = m_own[size_t(other)];
				if (CARS + CAR_BYTES * uint32_t(other) == player || !candidate.base || at + 32 >= uint32_t(candidate.points) * 16) continue;
				const float lx = read_float(machine, candidate.base + at + 16), lz = read_float(machine, candidate.base + at + 20);
				// (a point that is not near the driver is not a point of this road part: the line is not used)
				if (!std::isfinite(lx) || !std::isfinite(lz) || (lx - cx) * (lx - cx) + (lz - cz) * (lz - cz) > 60.0f * 60.0f) continue;
				const float d = (lx - px) * (lx - px) + (lz - pz) * (lz - pz);
				if (opinion < 0 ? d < best : d > best) { best = d; want = candidate; }
			}
		}
		const uint32_t now = machine.read32(car + CAR_LINE);
		if (want.base == now || m_frame - m_line_frame[r] < LINE_GAP) continue;
		// (only a line of this race is replaced: a value that is not one of the 16 own lines is the game's business)
		bool known = false;
		for (const line &l : m_own) known = known || l.base == now;
		if (!known) continue;
		machine.write32(car + CAR_LINE, want.base);
		if (want.base != own.base) changed.push_back({ driver, opinion < 0 ? 1 : -1 });
		machine.write8(car + CAR_LINE_POINTS, uint8_t(want.points));
		machine.write8(car + CAR_LINE_POINTS + 1, uint8_t(want.points >> 8));
		m_line_frame[r] = m_frame;
		line_changes++;
	}
}

}
