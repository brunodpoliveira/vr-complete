#pragma once

#include "../../machine/model1.h"
#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace game::vr {

// The championship (docs/ROADMAP.md, M8): a cup is a list of courses, raced one after the other. Each race gives points to
// each of the 16 drivers by the place at the race's end. The program keeps the state in the settings, so a cup continues
// after the program starts again. The lock rule (the Saturn and the PS2 courses added) is the host's: it offers the cups
// only for the pack with all courses.

struct cup
{
	std::string name;
	std::vector<std::string> courses;   // by their names in the pack's course directory
};

// The cups whose courses are all in `pack_courses` (course_pack_names), and the Grand Championship with each course of a
// pack that has 13 courses or more.
std::vector<cup> cups(const std::vector<std::string> &pack_courses);

constexpr int DRIVERS = 16;
// The points for the places 1 to 16.
constexpr std::array<int, DRIVERS> POINTS{ 25, 18, 15, 12, 10, 8, 6, 4, 2, 1, 0, 0, 0, 0, 0, 0 };

// What a race gave: the place (0 the first) of each driver at the race's end. Driver 0 is the player. The drivers 1 to 15
// are the other cars by their place on the starting grid: driver 1 starts next to the player, driver 15 at the front.
struct race_result
{
	bool finished = false;                 // the player completed the race's laps (else the time ended)
	std::array<int, DRIVERS> places{};
};

struct championship
{
	std::string cup;                       // the cup's name; empty: no championship runs
	int race = 0;                          // the next race, from 0; the count of the cup's courses: the cup is complete
	std::array<int, DRIVERS> points{};     // by driver
	std::vector<int> player_places;        // the player's place (from 1) in each race done; 0: did not finish
	unsigned weather = 0;                  // 0: each race on a dry road. Other: the seed of the weather of each race

	bool running() const { return !cup.empty(); }
	void start(const std::string &name, unsigned weather_seed = 0) { *this = championship{}; cup = name; weather = weather_seed; }
	void stop() { *this = championship{}; }
	// A race that the player did not finish (the time ended) gives them no points: they are last, and each other driver
	// has its place among the 15 other drivers.
	void add(const race_result &result);
	// The weather of race `number` (from 0): rain in about one race of three when the cup has a weather seed. The seed
	// makes the weather of each race the same after the program starts again.
	bool rain(int number) const;
	// The drivers by their points, the most first; with equal points, the driver with the better last race is first.
	std::vector<std::pair<int, int>> standings() const;   // (driver, points)
	int player_rank() const;                              // from 1
	// One line for the settings file, and back. A text that is not such a line gives no championship.
	std::string text() const;
	static championship from_text(const std::string &text);

private:
	std::array<int, DRIVERS> last_places{};
};

// The name of a driver for the menu: "You", or "Driver 2" to "Driver 16".
std::string driver_name(int driver);

// Watches the game's phase. frame() gives a result one time, on the frame where the player's own race ends.
class race_watcher
{
public:
	std::optional<race_result> frame(model1 &machine);

private:
	uint8_t m_last = 0;
};

}
