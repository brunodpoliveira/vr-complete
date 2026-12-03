#pragma once

#include "../../machine/model1.h"
#include "cars.h"
#include <array>
#include <string>
#include <utility>
#include <vector>

namespace game::vr {

// RELODY, level 1 (docs/ROADMAP.md, M9): the other drivers get an opinion of the player from what the player does to them in
// a race, and the opinion changes their pace near the player. A driver is a car record of the game that is not the player's:
// driver 1 to 15, or to 39 in a race of more cars (docs/STUDY-MORE-CARS.md), as in the championship (championship.h).
//
// This file has three parts: the observer (what happened between the player and each driver in this frame), the opinions
// (a number for each driver, kept in the settings), and the pace (a factor for a driver's performance number).

constexpr int RELODY_DRIVERS = MOST_CARS;   // 0 is the player and has no opinion
constexpr int RELODY_SAVED = ARCADE_CARS;     // the opinions in the settings line at least (drivers 1 to 15)

struct relody_event
{
	enum class kind {
		hit_from_behind,   // the player ran into the driver's rear
		side_contact,      // the two cars touched side by side
		hit_by_driver,     // the driver ran into the player's rear
		clean_pass,        // the player passed the driver with no contact in the seconds before
		rough_pass,        // the player passed the driver after a contact
		passed_by_driver,  // the driver passed the player
		wheel_to_wheel,    // two seconds side by side with no contact
	};
	kind what;
	int driver = 0;
	int frame = 0;   // the race frame
};
const char *relody_event_name(relody_event::kind what);
// The same in a few words to the player, for a note in the race.
const char *relody_event_note(relody_event::kind what);
// What an event adds to the driver's opinion of the player.
int relody_event_value(relody_event::kind what);

// Watches the car records of the race. frame() gives the events of this frame. Call it on each frame of the player's own race, and
// reset() at a race's start.
class relody_observer
{
public:
	void reset() { *this = relody_observer{}; }
	std::vector<relody_event> frame(model1 &machine);

private:
	struct seen
	{
		bool known = false;
		float ahead = 0, lateral = 0;   // the driver's place against the player's car: along its heading, and to its side
		int last_contact = -100000;     // the race frame of the last contact
		int side_frames = 0;            // frames side by side with no contact
		int pass_guard = -100000;       // the race frame of the last pass event (one pass gives one event)
	};
	std::array<seen, RELODY_DRIVERS> m_seen{};
	int m_frame = 0;
};

// The temper of a driver (the project owner, 2026-12-03: "there should be a bigger spread on opinions; as in i think there
// are too many friendly drivers"): the opinion that the driver goes back to after each race, -60 to 30. A driver with a
// temper of GRUDGE or less holds a grudge: it gets half of each good event and 1.5 times each bad event.
constexpr int GRUDGE = -25;
int relody_temper(int driver);
// The share of the way back to the temper after each race
constexpr float SETTLE = 0.25f;

// The top of the race (his word of 2026-12-03: "the top 7 drivers are always -100, or at least that they defend hard
// regardless of standing"): in the player's race, a driver in place 1 to TOP_DEFEND races the player as a hostile driver
// (-100) for the pace, the line, defend, attack and give room. Its own opinion stays, and the mistakes still come from it.
constexpr int TOP_DEFEND = 7;

// The opinions: -100 (the driver hates the player) to 100 (the driver likes the player), 0 at the start.
struct relody_opinions
{
	std::array<int, RELODY_DRIVERS> value{};
	void add(const relody_event &event);
	// After a race: each opinion goes SETTLE of the way to the driver's temper.
	void settle(int drivers);
	// One word for the menu: "Hostile", "Cold", "Neutral", "Friendly", "Ally".
	static const char *word(int value);
	// A line for the settings file, and back (a text that is not such a line gives no opinions). The line has the drivers
	// 1 to 15, and the drivers after them up to the last one with an opinion that is not 0: so a race of 16 cars keeps the
	// line of the versions before (docs/STUDY-MORE-CARS.md).
	std::string text() const;
	static relody_opinions from_text(const std::string &text);
};

// The pace of a driver near the player, as a factor for its performance number (+3C of its car record, which sets its
// speed in proportion). `ahead` is the driver's place along the player's heading (a positive value: the driver is in front).
// A hostile driver in front defends: it is faster while the player is close behind. A hostile driver behind attacks.
// A friendly driver in front lets the player pass. Far from the player the factor is 1.
float relody_pace(int opinion, float ahead, float lateral);

// The opinions for this frame of the player's race: the drivers in place 1 to TOP_DEFEND (not the player) at -100. A driver
// is a number as in relody_opinions. `top` (if given) gets true for each driver that the rule changed.
relody_opinions relody_race_opinions(model1 &machine, const relody_opinions &opinions, std::array<bool, RELODY_DRIVERS> *top = nullptr);

// Applies the pace and the line: on each frame of the player's own race, the performance number of each driver is the
// game's own value times its factor. A driver near and in front of the player also changes its line: the game's drivers
// follow 7 lines (two drivers for each), which are up to 10 m to the side of each other. A hostile driver takes the line
// that is nearest to the place in front of the player (it blocks). A friendly driver takes the line that is farthest from
// that place (it gives room). Away from the player a driver has its own line again. reset() at a race's start.
class relody_pacer
{
public:
	void reset() { *this = relody_pacer{}; }
	void frame(model1 &machine, const relody_opinions &opinions);
	bool lines = true;       // false: the pace only
	float extra = 1.0f;      // one more factor of each driver's pace (batch 9: the speed share of the player's car)
	int line_changes = 0;    // how many times a driver got another line, for a test
	// The drivers that left their own line in this frame, for a note to the player: (driver, 1 it blocks or -1 it gives room)
	std::vector<std::pair<int, int>> changed;

private:
	std::array<uint32_t, RELODY_DRIVERS> m_base{};   // the game's own performance number of each car record (float bits; 0: not seen yet)
	std::array<uint32_t, RELODY_DRIVERS> m_written{};
	struct line { uint32_t base = 0; int points = 0; };
	std::array<line, RELODY_DRIVERS> m_own{};        // each car record's own line
	std::array<int, RELODY_DRIVERS> m_line_frame{};  // the frame of the record's last line change
	int m_frame = 0;
};

}
