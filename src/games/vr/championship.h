#pragma once

#include "../../machine/model1.h"
#include "cars.h"
#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace game::vr {

// The championship (docs/ROADMAP.md, M8): a cup is a list of courses, raced one after the other. Each race gives points to
// each driver by the place at the race's end: 16 drivers, or the count of the Cars row (up to 40) that the cup started
// with (docs/STUDY-MORE-CARS.md). The program keeps the state in the settings, so a cup continues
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

constexpr int DRIVERS = MOST_CARS;   // the most drivers of a cup
// The points for the places 1 to 40: the first ten score.
constexpr std::array<int, DRIVERS> POINTS{ 25, 18, 15, 12, 10, 8, 6, 4, 2, 1 };

// What a race gave: the place (0 the first) of each driver at the race's end. Driver 0 is the player. The drivers 1 to 15
// (or to 39) are the other car records in their order.
struct race_result
{
	bool finished = false;                 // the player completed the race's laps (else the time ended)
	int drivers = ARCADE_CARS;             // the cars of the race
	std::array<int, DRIVERS> places{};
};

struct championship
{
	std::string cup;                       // the cup's name; empty: no championship runs
	int drivers = ARCADE_CARS;             // the drivers of the cup, 16 to 40: the Cars row at the cup's start
	int race = 0;                          // the next race, from 0; the count of the cup's courses: the cup is complete
	std::array<int, DRIVERS> points{};     // by driver
	std::vector<int> player_places;        // the player's place (from 1) in each race done; 0: did not finish
	unsigned weather = 0;                  // 0: each race on a dry road. Other: the seed of the weather of each race
	unsigned daytime = 0;                  // 0: each race at Day. Other: the seed of the time of day of each race (time_of_day.h)

	bool running() const { return !cup.empty(); }
	void start(const std::string &name, unsigned weather_seed = 0, int driver_count = ARCADE_CARS, unsigned daytime_seed = 0)
	{
		*this = championship{};
		cup = name;
		weather = weather_seed;
		daytime = daytime_seed;
		drivers = driver_count >= ARCADE_CARS && driver_count <= DRIVERS ? driver_count : ARCADE_CARS;
	}
	void stop() { *this = championship{}; }
	// A race that the player did not finish (the time ended) gives them no points: they are last, and each other driver
	// has its place among the other drivers.
	void add(const race_result &result);
	// The weather of race `number` (from 0): rain in about one race of three when the cup has a weather seed. The seed
	// makes the weather of each race the same after the program starts again.
	bool rain(int number) const;
	// The time of day of race `number` (time_of_day.h: 0 Day to 5 Night): each of the six equally often when the cup has
	// a time-of-day seed, else Day. Night came on 2026-12-12 (docs/STUDY-NIGHT.md), so a cup saved before then can give
	// other times to its next races.
	int time_of_day(int number) const;
	// The drivers by their points, the most first; with equal points, the driver with the better last race is first.
	std::vector<std::pair<int, int>> standings() const;   // (driver, points)
	int player_rank() const;                              // from 1
	// One line for the settings file, and back. A text that is not such a line gives no championship.
	std::string text() const;
	static championship from_text(const std::string &text);

private:
	std::array<int, DRIVERS> last_places{};
};

// A saved cup (the project owner, 2026-12-03: "champioship saves i can resume"; his stretch goal of 2026-11-30:
// "points, relody, team etc stays when you choose to resume"). The cup with its points and places, the RELODY opinions of
// the drivers, and the car of the player, at the moment of the save. The settings keep up to CUP_SAVES of them.
constexpr int CUP_SAVES = 5;
struct cup_save
{
	championship cup;
	std::string opinions;   // relody_opinions::text() (this file does not read it)
	std::string car;        // the Car row: a car's name, empty for the arcade F-1
	bool used() const { return cup.running(); }
	// One line for the settings file: the cup, the opinions and the car with ';' between them. A text that is not such a
	// line gives a save that is not used.
	std::string text() const;
	static cup_save from_text(const std::string &text);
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
