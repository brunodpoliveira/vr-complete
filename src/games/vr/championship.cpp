#include "championship.h"
#include <algorithm>
#include <cstdlib>
#include <sstream>

namespace game::vr {

namespace {
// docs/OPTION-B.md, "Race end": the phase byte, the player's car record, and a car's place.
constexpr uint32_t PHASE = 0x1138;            // in the work RAM: 0x14 the race, then 0x19 the finish or 0x15 the time's end
constexpr uint8_t PHASE_RACE = 0x14, PHASE_FINISH = 0x19;
constexpr uint32_t PLAYER_POINTER = 0x501320;
constexpr uint32_t CARS = 0x400d00, CAR_BYTES = 0x280;
constexpr uint32_t CAR_PLACE = 0x123;         // of a car record: its place in the race, 0 the first
constexpr uint32_t LINKED = 0x40dc8c;         // not 0: a linked race

const std::vector<cup> ALL_CUPS{
	{ "Arcade Cup", { "BIG FOREST", "BAY BRIDGE", "ACROPOLIS" } },
	{ "Saturn Cup", { "ALPINE", "AMAZON FALLS", "DIABLO CANYON", "METROPOLIS", "PACIFIC COAST", "SURFERS OVAL", "SURFERS ROAD" } },
	{ "PS2 Cup", { "ISLAND", "MOUNTAIN", "BELTWAY" } },
	{ "32X Cup", { "HIGHLAND", "SAND PARK" } },
};
constexpr size_t GRAND_COURSES = 13;   // the Grand Championship: each course of a pack that has this many or more
}

std::vector<cup> cups(const std::vector<std::string> &pack_courses)
{
	std::vector<cup> out;
	for (const cup &c : ALL_CUPS)
		if (std::all_of(c.courses.begin(), c.courses.end(), [&](const std::string &name) {
				return std::find(pack_courses.begin(), pack_courses.end(), name) != pack_courses.end();
			}))
			out.push_back(c);
	// batch 8 of docs/ROADMAP.md: the courses of the pack that are in no cup above (the custom tracks of the custom pack)
	std::vector<std::string> others;
	for (const std::string &name : pack_courses)
		if (std::none_of(ALL_CUPS.begin(), ALL_CUPS.end(), [&](const cup &c) {
				return std::find(c.courses.begin(), c.courses.end(), name) != c.courses.end();
			}))
			others.push_back(name);
	if (others.size() >= 2) out.push_back({ "Custom Cup", others });
	if (pack_courses.size() >= GRAND_COURSES) out.push_back({ "Grand Championship", pack_courses });
	return out;
}

void championship::add(const race_result &result)
{
	const int own = std::clamp(result.places[0], 0, DRIVERS - 1);
	for (int driver = 0; driver < DRIVERS; driver++) {
		int place = std::clamp(result.places[size_t(driver)], 0, DRIVERS - 1);
		if (!result.finished) {
			// did not finish: the player is last, and a driver that was behind them is one place better
			if (driver == 0) { last_places[0] = DRIVERS - 1; continue; }
			if (place > own) place--;
		}
		points[size_t(driver)] += POINTS[size_t(place)];
		last_places[size_t(driver)] = place;
	}
	player_places.push_back(result.finished ? own + 1 : 0);
	race++;
}

bool championship::rain(int number) const
{
	if (!weather) return false;
	uint32_t x = uint32_t(weather) * 1103515245u + 12345u + uint32_t(number) * 2246822519u;
	x ^= x >> 15;
	x *= 2246822519u;
	x ^= x >> 13;
	return x % 100 < 35;
}

std::vector<std::pair<int, int>> championship::standings() const
{
	std::vector<std::pair<int, int>> out;
	for (int driver = 0; driver < DRIVERS; driver++) out.push_back({ driver, points[size_t(driver)] });
	std::stable_sort(out.begin(), out.end(), [this](const auto &a, const auto &b) {
		if (a.second != b.second) return a.second > b.second;
		return last_places[size_t(a.first)] < last_places[size_t(b.first)];
	});
	return out;
}

int championship::player_rank() const
{
	const auto table = standings();
	for (size_t k = 0; k < table.size(); k++)
		if (table[k].first == 0) return int(k) + 1;
	return DRIVERS;
}

// cup|race|points of the 16 drivers|the last race's places of the 16 drivers|the player's places
std::string championship::text() const
{
	if (!running()) return "";
	std::ostringstream out;
	out << cup << '|' << race << '|';
	for (int k = 0; k < DRIVERS; k++) out << (k ? "," : "") << points[size_t(k)];
	out << '|';
	for (int k = 0; k < DRIVERS; k++) out << (k ? "," : "") << last_places[size_t(k)];
	out << '|';
	for (size_t k = 0; k < player_places.size(); k++) out << (k ? "," : "") << player_places[k];
	if (weather) out << '|' << weather;   // (a sixth part: a cup of an older version has five, and dry races)
	return out.str();
}

championship championship::from_text(const std::string &text)
{
	std::vector<std::string> parts;
	std::istringstream in(text);
	for (std::string part; std::getline(in, part, '|');) parts.push_back(part);
	if (text.size() && text.back() == '|') parts.push_back("");
	const auto numbers = [](const std::string &list) {
		std::vector<int> out;
		std::istringstream in(list);
		for (std::string item; std::getline(in, item, ',');) {
			char *end = nullptr;
			const long value = strtol(item.c_str(), &end, 10);
			if (end == item.c_str() || *end || value < 0 || value > 2000000000) return std::vector<int>{ -1 };
			out.push_back(int(value));
		}
		return out;
	};
	championship c;
	if ((parts.size() != 5 && parts.size() != 6) || parts[0].empty()) return c;
	const auto race = numbers(parts[1]), points = numbers(parts[2]), last = numbers(parts[3]), places = numbers(parts[4]);
	if (race.size() != 1 || race[0] < 0 || points.size() != DRIVERS || last.size() != DRIVERS || int(places.size()) != race[0]) return c;
	for (const auto *list : { &points, &last, &places })
		if (std::find(list->begin(), list->end(), -1) != list->end()) return c;
	for (int value : last) if (value >= DRIVERS) return c;
	for (int value : places) if (value < 0 || value > DRIVERS) return c;   // (0: did not finish)
	if (parts.size() == 6) {
		const auto seed = numbers(parts[5]);
		if (seed.size() != 1 || seed[0] < 1) return c;
		c.weather = unsigned(seed[0]);
	}
	c.cup = parts[0];
	c.race = race[0];
	std::copy(points.begin(), points.end(), c.points.begin());
	std::copy(last.begin(), last.end(), c.last_places.begin());
	c.player_places = places;
	return c;
}

std::string driver_name(int driver)
{
	return driver == 0 ? std::string("You") : "Driver " + std::to_string(driver + 1);
}

std::optional<race_result> race_watcher::frame(model1 &machine)
{
	const uint8_t phase = machine.work_ram()[PHASE];
	const uint8_t before = m_last;
	m_last = phase;
	if (before != PHASE_RACE || phase == PHASE_RACE || machine.read8(LINKED)) return std::nullopt;
	const uint32_t player = machine.read32(PLAYER_POINTER);
	if (player < CARS || player >= CARS + DRIVERS * CAR_BYTES || (player - CARS) % CAR_BYTES) return std::nullopt;
	const int own = int((player - CARS) / CAR_BYTES);
	race_result result;
	result.finished = phase == PHASE_FINISH;
	// Driver 0 is the player's record. The other records keep their order.
	int driver = 1;
	std::array<bool, DRIVERS> taken{};
	for (int record = 0; record < DRIVERS; record++) {
		const int place = machine.read8(CARS + CAR_BYTES * uint32_t(record) + CAR_PLACE);
		if (place >= DRIVERS || taken[size_t(place)]) return std::nullopt;   // (not a race with 16 places: no result)
		taken[size_t(place)] = true;
		result.places[size_t(record == own ? 0 : driver++)] = place;
	}
	return result;
}

}
