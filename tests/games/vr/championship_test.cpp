// The championship's logic (docs/ROADMAP.md, M8): the cups of a pack, the points, the standings and the settings text.
// RELODY's logic (M9): the opinions, their settings text, and the pace near the player.
#include "../../../src/games/vr/championship.h"
#include "../../../src/games/vr/cup_table.h"
#include "../../../src/games/vr/relody.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>

using namespace game::vr;

static int failures = 0;
#define CHECK(what) do { if (!(what)) { fprintf(stderr, "FAILED line %d: %s\n", __LINE__, #what); failures++; } } while (0)

int main()
{
	const std::vector<std::string> arcade{ "BIG FOREST", "BAY BRIDGE", "ACROPOLIS" };
	std::vector<std::string> all = arcade;
	for (const char *name : { "ALPINE", "AMAZON FALLS", "DIABLO CANYON", "METROPOLIS", "PACIFIC COAST", "SURFERS OVAL", "SURFERS ROAD", "ISLAND",
			"MOUNTAIN", "BELTWAY" })
		all.push_back(name);
	CHECK(cups(arcade).size() == 1 && cups(arcade)[0].name == "Arcade Cup");
	CHECK(cups(all).size() == 4 && cups(all)[3].name == "Grand Championship" && cups(all)[3].courses.size() == 13);
	std::vector<std::string> fifteen = all;
	fifteen.push_back("HIGHLAND");
	fifteen.push_back("SAND PARK");
	CHECK(cups(fifteen).size() == 5 && cups(fifteen)[3].name == "32X Cup" && cups(fifteen)[4].courses.size() == 15);
	CHECK(cups({}).empty());
	// batch 8: the custom pack's tracks make the Custom Cup; one custom track is not a cup
	std::vector<std::string> custom = arcade;
	custom.push_back("INTERLAGOS"); custom.push_back("MONACO"); custom.push_back("SUZUKA");
	CHECK(cups(custom).size() == 2 && cups(custom)[1].name == "Custom Cup" && cups(custom)[1].courses.size() == 3 &&
		cups(custom)[1].courses[0] == "INTERLAGOS");
	std::vector<std::string> one = arcade;
	one.push_back("LONG RING");
	CHECK(cups(one).size() == 1);

	championship c;
	CHECK(!c.running() && c.text().empty());
	c.start("Arcade Cup");
	CHECK(c.running() && c.race == 0 && c.player_rank() == 1);
	race_result first;   // the player 3rd, driver 15 the winner, driver 14 the second
	first.finished = true;
	for (int k = 0; k < ARCADE_CARS; k++) first.places[size_t(k)] = k;
	first.places[0] = 2; first.places[15] = 0; first.places[14] = 1; first.places[2] = 15; first.places[1] = 14;
	c.add(first);
	CHECK(c.race == 1 && c.points[0] == 15 && c.points[15] == 25 && c.points[14] == 18 && c.points[2] == 0);
	CHECK(c.player_places.size() == 1 && c.player_places[0] == 3 && c.player_rank() == 3);
	race_result second = first;   // the player wins, driver 15 is second
	second.places[0] = 0; second.places[15] = 1; second.places[14] = 2;
	c.add(second);
	CHECK(c.points[0] == 40 && c.points[15] == 43 && c.points[14] == 33 && c.player_rank() == 2);
	const auto table = c.standings();
	CHECK(table.size() == ARCADE_CARS && table[0].first == 15 && table[1].first == 0 && table[2].first == 14);
	// equal points: the better place in the last race is first
	championship tie;
	tie.start("PS2 Cup");
	race_result a, b;
	a.finished = b.finished = true;
	for (int k = 0; k < ARCADE_CARS; k++) a.places[size_t(k)] = b.places[size_t(k)] = k;
	a.places[0] = 0; a.places[1] = 1; a.places[2] = 2;
	b.places[0] = 1; b.places[1] = 0; b.places[2] = 2;
	tie.add(a);
	tie.add(b);
	CHECK(tie.points[0] == tie.points[1] && tie.standings()[0].first == 1 && tie.player_rank() == 2);

	// did not finish (report 2.3): the player was 3rd when the time ended. No points for them, they are last, and each
	// driver that was behind them is one place better: the 4th gets the points of the 3rd.
	championship dnf;
	dnf.start("Arcade Cup");
	race_result out_of_time = first;
	out_of_time.finished = false;
	dnf.add(out_of_time);
	CHECK(dnf.points[0] == 0 && dnf.points[15] == 25 && dnf.points[14] == 18 && dnf.points[3] == 15 && dnf.points[4] == 12);
	CHECK(dnf.player_places.size() == 1 && dnf.player_places[0] == 0 && dnf.player_rank() == ARCADE_CARS);
	const championship dnf_again = championship::from_text(dnf.text());
	CHECK(dnf_again.running() && dnf_again.player_places == dnf.player_places && dnf_again.points == dnf.points);
	// the weather (report 2.2): a cup with no seed is dry. A cup with a seed has rain in some races, the same after the
	// settings text, and not the same for each seed.
	CHECK(!c.rain(0) && !c.rain(5));
	championship wet;
	wet.start("Saturn Cup", 12345);
	int rains = 0, other = 0;
	championship wet2;
	wet2.start("Saturn Cup", 777);
	for (int k = 0; k < 200; k++) { rains += wet.rain(k); other += wet.rain(k) != wet2.rain(k); }
	CHECK(rains > 40 && rains < 100 && other > 20);
	const championship wet_again = championship::from_text(wet.text());
	CHECK(wet_again.running() && wet_again.weather == 12345 && wet_again.race == 0);
	for (int k = 0; k < 20; k++) CHECK(wet_again.rain(k) == wet.rain(k));
	wet.add(first);
	CHECK(championship::from_text(wet.text()).weather == 12345 && championship::from_text(wet.text()).race == 1);
	// the time of day (docs/STUDY-SKY.md, docs/STUDY-NIGHT.md): a cup with no time seed races at Day. A cup with a seed
	// gives each of the six times, the same after the settings text, also for a dry cup (weather 0, the seed in the seventh part).
	CHECK(c.time_of_day(0) == 0 && c.time_of_day(7) == 0);
	championship lit;
	lit.start("Saturn Cup", 0, ARCADE_CARS, 4242);
	int seen[6] = {};
	for (int k = 0; k < 240; k++) { const int t = lit.time_of_day(k); CHECK(t >= 0 && t < 6); if (t >= 0 && t < 6) seen[t]++; }
	for (int t = 0; t < 6; t++) CHECK(seen[t] > 15);
	const championship lit_again = championship::from_text(lit.text());
	CHECK(lit_again.running() && lit_again.daytime == 4242 && lit_again.weather == 0);
	for (int k = 0; k < 20; k++) CHECK(lit_again.time_of_day(k) == lit.time_of_day(k));
	championship both;
	both.start("Saturn Cup", 12345, ARCADE_CARS, 99);
	const championship both_again = championship::from_text(both.text());
	CHECK(both_again.weather == 12345 && both_again.daytime == 99 && both_again.text() == both.text());
	const std::string lit_text = lit.text();                      // a sixth part of 0 with no seventh part: not a cup
	CHECK(!championship::from_text(lit_text.substr(0, lit_text.rfind('|'))).running());

	// the settings text, and back
	const std::string text = c.text();
	const championship again = championship::from_text(text);
	CHECK(again.running() && again.cup == "Arcade Cup" && again.race == 2 && again.points == c.points && again.player_places == c.player_places);
	CHECK(again.text() == text && again.standings() == c.standings());
	championship fresh;
	fresh.start("Saturn Cup");
	CHECK(championship::from_text(fresh.text()).cup == "Saturn Cup" && championship::from_text(fresh.text()).race == 0);
	for (const char *bad : { "", "x", "Arcade Cup|1|2", "Arcade Cup|1|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15|",
			"Arcade Cup|1|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,99|3", "|0|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|",
			"Arcade Cup|a|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0|" })
		CHECK(!championship::from_text(bad).running());
	CHECK(driver_name(0) == "You" && driver_name(15) == "Driver 16");
	// the saved cups (2026-12-03): the cup, the opinions and the car, back from the settings line
	{
		cup_save save;
		CHECK(!save.used() && save.text().empty() && !cup_save::from_text("").used());
		save.cup.start("Saturn Cup", 77, 24);
		race_result r;
		r.finished = true;
		r.drivers = 24;
		for (int d = 0; d < 24; d++) r.places[size_t(d)] = (d + 3) % 24;
		save.cup.add(r);
		save.opinions = "-45,10,0,0,0,0,0,0,0,0,0,0,0,0,7";
		save.car = "F-1 70's";
		const cup_save back = cup_save::from_text(save.text());
		CHECK(back.used() && back.text() == save.text() && back.car == "F-1 70's" && back.opinions == save.opinions);
		CHECK(back.cup.cup == "Saturn Cup" && back.cup.race == 1 && back.cup.drivers == 24 && back.cup.weather == 77 &&
			back.cup.points == save.cup.points && back.cup.player_places == save.cup.player_places);
		save.car.clear();   // (the arcade F-1)
		CHECK(cup_save::from_text(save.text()).used() && cup_save::from_text(save.text()).car.empty());
		for (const std::string bad : { std::string("x;1;F-1"), save.cup.text() + ";1,2", save.cup.text() + ";a,b;F-1", save.cup.text() + ";1;2;3" })
			CHECK(!cup_save::from_text(bad).used());
	}
	int sum = 0;
	for (int p : POINTS) sum += p;
	CHECK(sum == 101);
	// RELODY
	relody_opinions o;
	CHECK(o.text() == "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0");
	o.add({ relody_event::kind::hit_from_behind, 3, 100 });   // (driver 3 holds a grudge: 1.5 times -30)
	o.add({ relody_event::kind::clean_pass, 5, 200 });
	o.add({ relody_event::kind::clean_pass, 0, 200 });    // (the player has no opinion of the player)
	o.add({ relody_event::kind::clean_pass, 40, 200 });   // (no such driver)
	CHECK(o.value[3] == -45 && o.value[5] == 4 && o.value[0] == 0);
	// (2026-12-03: one hit makes a driver Cold, and three clean passes make a driver Friendly; a grudge halves a good step)
	CHECK(std::string(relody_opinions::word(-30)) == "Cold" && std::string(relody_opinions::word(3 * o.value[5])) == "Friendly");
	o.add({ relody_event::kind::clean_pass, 1, 200 });    // (driver 1: temper -45, a grudge)
	CHECK(o.value[1] == 2 && relody_temper(1) <= GRUDGE && relody_temper(16) == relody_temper(1) && relody_temper(2) > GRUDGE);
	CHECK(relody_pace(o.value[3], 10.0f, 0.0f) > 1.1f && relody_pace(3 * o.value[5], 10.0f, 4.0f) < 1.0f);
	{
		// the tempers: a spread, more Cold and Hostile drivers than Friendly ones; settle goes a quarter of the way back
		int cold = 0, friendly = 0, sum = 0;
		for (int d = 1; d <= 15; d++) {
			const int t = relody_temper(d);
			cold += t <= -12;
			friendly += t >= 12;
			sum += t;
		}
		CHECK(cold > friendly && sum < 0 && friendly >= 2);
		relody_opinions s;
		s.value[2] = 100;      // (temper 10)
		s.value[6] = 100;      // (temper -60)
		s.settle(16);
		CHECK(s.value[2] == 77 && s.value[6] == 60 && s.value[1] == -11 && s.value[16] == 0);   // (16: not in a race of 16 cars)
		for (int k = 0; k < 30; k++) s.settle(16);
		CHECK(std::abs(s.value[6] - relody_temper(6)) <= 2 && std::abs(s.value[2] - relody_temper(2)) <= 2);
	}
	for (int k = 0; k < 20; k++) o.add({ relody_event::kind::hit_from_behind, 7, k });
	CHECK(o.value[7] == -100);
	for (int k = 0; k < 60; k++) o.add({ relody_event::kind::clean_pass, 8, k });
	CHECK(o.value[8] == 100);
	const relody_opinions back = relody_opinions::from_text(o.text());
	CHECK(back.value == o.value && back.text() == o.text());
	for (const char *bad : { "", "1,2,3", "0,0,0,0,0,0,0,0,0,0,0,0,0,0,x", "0,0,0,0,0,0,0,0,0,0,0,0,0,0,101", "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0" })
		CHECK(relody_opinions::from_text(bad).text() == relody_opinions{}.text());
	CHECK(std::string(relody_opinions::word(-100)) == "Hostile" && std::string(relody_opinions::word(0)) == "Neutral" &&
		std::string(relody_opinions::word(20)) == "Friendly" && std::string(relody_opinions::word(100)) == "Ally");
	// the pace: 1 far from the player and for a neutral driver; a hostile driver is faster, a friendly driver in front is slower
	CHECK(relody_pace(-60, 200.0f, 0.0f) == 1.0f && relody_pace(-60, 10.0f, 30.0f) == 1.0f && relody_pace(0, 10.0f, 0.0f) == 1.0f);
	CHECK(relody_pace(-60, 10.0f, 0.0f) > 1.1f && relody_pace(-60, -10.0f, 0.0f) > relody_pace(-60, 10.0f, 0.0f));
	CHECK(relody_pace(-20, 10.0f, 0.0f) > 1.0f && relody_pace(-20, 10.0f, 0.0f) < relody_pace(-60, 10.0f, 0.0f));
	CHECK(relody_pace(60, 10.0f, 4.0f) < 1.0f && relody_pace(60, 10.0f, 0.0f) == 1.0f && relody_pace(60, -10.0f, 4.0f) == 1.0f);   // (a friend in the player's way does not lift)
	// the cup table (report 2.4): two races; the player wins the second race and goes from 5th to 1st
	{
		championship cup;
		cup.start("Arcade Cup");
		race_result first;
		first.finished = true;
		for (int d = 0; d < ARCADE_CARS; d++) first.places[size_t(d)] = d == 0 ? 4 : d <= 4 ? d - 1 : d;   // (driver 1 wins, the player is 5th)
		cup.add(first);
		const auto before = cup.standings();
		race_result second = first;
		for (int d = 0; d < ARCADE_CARS; d++) second.places[size_t(d)] = d == 0 ? 0 : d <= 4 ? d + 11 : d - 4;   // (the player wins)
		cup.add(second);
		std::array<std::string, MOST_CARS> names;
		for (int d = 0; d < 16; d++) names[size_t(d)] = d == 0 ? "YOU" : std::string(1, char('A' + d)) + "AA";
		relody_opinions o;
		o.value[1] = -40;
		const cup_lines t = make_cup_lines("Arcade Cup", 2, 3, before, cup.standings(), names, &o.value, true);
		CHECK(t.lines.size() == 18 && t.lines[0].rfind("ARCADE CUP  RACE 2 OF 3", 0) == 0 && t.lines[0].find("PRESS START") != std::string::npos);
		CHECK(t.lines[0].size() <= size_t(cup_table::WIDTH));
		for (const auto &l : t.lines) printf("  %s\n", l.c_str());
		CHECK(t.player_line == 2 && t.lines[2].find("YOU") != std::string::npos && t.lines[2].find("+25") != std::string::npos &&
			t.lines[2].find("^4") != std::string::npos);   // (5th to 1st)
		bool hostile = false;
		for (const auto &l : t.lines) hostile = hostile || (l.find("BAA") != std::string::npos && l.find("Hostile") != std::string::npos);
		CHECK(hostile);
		const cup_lines last = make_cup_lines("Arcade Cup", 3, 3, before, cup.standings(), names, nullptr, false);
		CHECK(last.lines[0] == "ARCADE CUP  FINAL" && last.lines[1].find("RELODY") == std::string::npos);
	}
	{   // more cars (docs/STUDY-MORE-CARS.md, step 4): a cup of 40 drivers, its settings line, an old line of 16, the table
		championship big;
		big.start("Arcade Cup", 0, 40);
		CHECK(big.drivers == 40 && big.standings().size() == 40);
		race_result r;
		r.finished = true;
		r.drivers = 40;
		for (int d = 0; d < 40; d++) r.places[size_t(d)] = d == 0 ? 19 : d <= 19 ? d - 1 : d;   // (the player is 20th)
		big.add(r);
		CHECK(big.points[0] == 0 && big.points[1] == 25 && big.player_rank() == 20);
		const championship back = championship::from_text(big.text());
		CHECK(back.running() && back.drivers == 40 && back.text() == big.text());
		championship small;
		small.start("Arcade Cup");
		CHECK(small.drivers == 16 && championship::from_text(small.text()).drivers == 16);
		CHECK(!championship::from_text("Arcade Cup|0|" + std::string("0,0,0") + "|0,0,0|").running());   // (too few drivers)
		std::array<std::string, MOST_CARS> names;
		for (int d = 0; d < 40; d++) names[size_t(d)] = d == 0 ? "YOU" : "D" + std::to_string(d + 1);
		const cup_lines t = make_cup_lines("Arcade Cup", 1, 3, {}, big.standings(), names, nullptr, false);
		for (const auto &l : t.lines) printf("  %s\n", l.c_str());
		// "Top 16 plus mine": the title, places 1 to 16, then the player's line; the header goes to keep 18 lines
		CHECK(t.lines.size() == 18 && t.player_line == 17 && t.lines[17].find("YOU") != std::string::npos &&
			t.lines[17].rfind(" 20", 0) == 0 && t.lines[1].find("POS") == std::string::npos);
		const cup_lines top = make_cup_lines("Arcade Cup", 1, 3, {}, small.standings(), names, nullptr, false);
		CHECK(top.lines.size() == 18 && top.lines[1].find("POS") != std::string::npos);
		// RELODY: the settings line keeps 15 opinions, and grows only for an opinion of a driver after the 15th
		relody_opinions o;
		o.value[3] = 20;
		const std::string fifteen = o.text();
		CHECK(std::count(fifteen.begin(), fifteen.end(), ',') == 14 && relody_opinions::from_text(fifteen).value[3] == 20);
		o.value[30] = -50;
		const std::string thirty = o.text();
		CHECK(std::count(thirty.begin(), thirty.end(), ',') == 29 && relody_opinions::from_text(thirty).value[30] == -50);
		CHECK(relody_opinions::from_text("1,2,3").text() == relody_opinions{}.text());   // (too few: no opinions)
	}
	if (failures) return 1;
	printf("the championship's logic and RELODY's logic: all checks passed\n");
	return 0;
}
