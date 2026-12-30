#pragma once

#include "cars.h"

#include "../game.h"
#include "cup_table.h"
#include "standings.h"
#include <array>
#include <memory>
#include <cstdint>
#include <string>
#include <vector>

namespace game::vr {

class floodlights;

// The ghost of the time trial (part 2, docs/ROADMAP.md, "A time trial"). A pose is these 16-bit words of the player's car
// record on one frame: the speed (+14), the position x, y and z (+1E, +22, +26), the pitch, the drawn yaw and the roll
// (+2A, +2C, +2E), the cell of the course (+34) and the yaw (+36). Not the model pointer at +18: the second car keeps its
// own model, the player's car (rival_table).
inline constexpr std::array<uint32_t, 14> GHOST_WORDS{ 0x14, 0x16, 0x1e, 0x20, 0x22, 0x24, 0x26, 0x28, 0x2a, 0x2c, 0x2e, 0x34, 0x36, 0xa6 };
using ghost_pose = std::array<uint16_t, GHOST_WORDS.size()>;
struct ghost_lap
{
	int frames = -1;                  // the lap time, in frames of the game's clock (64 a second)
	std::vector<ghost_pose> poses;    // a pose for each game frame of the lap, from the frame after the line
};

struct prop_frame_table;   // gameplay.cpp: the Saturn props that move (docs/STUDY-PROPS.md, section 8)

inline constexpr uint32_t PASS_THROUGH_RIVALS = 1;
inline constexpr uint32_t EXTEND_TIME = 2;

struct gameplay_state : game::gameplay_state
{
	bool extended_draw_distance = true;
	bool lod = false;
	bool player_model_rivals = false;
	// The floodlights of a night race (floodlights.h). A replay machine takes the race machine's (sync_render_settings).
	std::shared_ptr<floodlights> flood;
	// The Saturn props that move by a change of mesh (docs/STUDY-PROPS.md, section 8): the pack's table, read once for each
	// ROM set (prop_frame_table in gameplay.cpp). Null: not read yet.
	std::shared_ptr<const prop_frame_table> prop_frames;
	bool scenery_pending = false;
	bool attract_rank_pending = false;
	bool standalone_car_color = false;
	std::array<bool, 256> straight_start{};   // (set_straight_starts) by the entry on the pack's wheel
	int car = 0;   // the player's car: 0 the arcade's own, else an entry (from 1) of the pack's car directory
	int cars = 0;  // how many cars the pack's directory has (0: none, and the wheel cell is never written)
	int car_entry_bytes = 72;   // the size of an entry of that directory (its header says; an older pack: 72)
	uint64_t body_hidden_frame = 0;   // the last frame that hid the player's body with the camera inside it (cockpit view, a crash)
	// The other drivers' cars: 0 the arcade's own, 1 mixed (the directory's cars that have a model for them, in turn),
	// 2 the player's car (batch 9 of docs/ROADMAP.md: when it has a model for another driver).
	int rival_cars = 0;
	// rival_livery for each scheme (RIVAL_LIVERIES), made from the palette of the program ROM at the first use
	std::vector<std::array<uint16_t, 1024>> rival_liveries;
	// The race clock of the player's own race (reports 5 and 9 of docs/ROADMAP.md). 0: for the car, the clock is slower
	// by the share that the top speed of the car is below the arcade car's. 1: the arcade's clock for each car. 2: no time
	// limit, the clock stands still.
	int race_clock = 0;
	int race_laps = 0;           // the laps of the player's own race (report 11). 0: the arcade's 5. Another count: no time limit
	int car_count = 16;          // the Cars setting (docs/STUDY-MORE-CARS.md, step 2): the cars of a race of one cabinet, 16 to 40
	uint8_t race_car_count = 0;  // the count that the game uses (501114), for a log line when it changes
	// The time trial (docs/ROADMAP.md, "A time trial"): the Cars row "Time trial". The game races 2 cars, and the second car
	// is off and far from the course, so the player races alone. time_trial_race: the race now is one.
	bool time_trial = false;
	bool time_trial_race = false;
	// The ghost of the time trial (part 2): the second car replays the player's best lap (ghost_lap below). ghost: the lap
	// that it replays (no poses: no ghost). ghost_new: a new best lap of this race that the host did not save yet.
	// ghost_recording: the poses of the player's lap now. ghost_index: the pose of this frame. ghost_on: the second car
	// shows the ghost on this frame.
	ghost_lap ghost, ghost_new;
	std::vector<ghost_pose> ghost_recording;
	int ghost_player_lap = -1;
	int ghost_laps_seen = 0;
	size_t ghost_index = 0;
	bool ghost_on = false;
	bool ghost_shown = true;   // the menu's Ghost car row (GitHub issue 5). Off: the program still records and keeps the ghost
	uint32_t clock_held = 0;     // with no time limit: the clock value that the race started with
	// Report 12.1: the race started with no pit stop for the player (a course with no pit entry), so its tyres do not wear
	bool no_tyre_wear = false;
	bool tyre_wear_checked = false;   // the count was read in this race
	std::optional<replay_sky_inputs> replay_sky;
	// The replay's last game screen view (0-3) and LIVE monitor camera (4 helicopter, 5 trackside).
	int replay_game_view = 0, replay_live_view = 5;
	std::array<bool, 256> scenery_selected{};
	std::array<uint32_t, 8> nearby_scenery{};   // camera's 5x5 cells, without directional culling
	// Cars FEFB8F drew into the display list being written, and whether its car pass has run.
	// FF7C40 rebuilds the cell mask between the car pass and the scenery, so the mask the
	// draw-distance supplement reads isn't always the one the arcade's cars were tested with.
	// (One for each car record of a 40-car pack, cars.h: a race of 17 to 40 cars draws records 16 and up.)
	std::array<bool, MOST_CARS> listed_cars{};
	bool car_pass_seen = false;
	// Animated props whose visibility gate the CPU read, with the gate's result: prop_gates for
	// the current game update, gated_props for the update whose scenery list FF7DC5 completed.
	// The CPU runs these gates before it selects the scenery cells.
	std::vector<std::pair<uint32_t, bool>> prop_gates, gated_props;
	struct observed_car {
		uint32_t flags = 0;
		std::array<uint8_t, 0x1c6 - 0x14> race{};
	};
	std::array<observed_car, 16> observed_cars{};
	int observed_racers = 0;
	race_standings standings;   // report 7 of docs/ROADMAP.md (standings.h)
	cup_table cup;              // report 2.4: the cup table on the RESULT screen (cup_table.h)
};

gameplay_callbacks create_gameplay(model1 &machine);
bool single_player_cheats_available(model1 &machine);
object_effects video_effects(model1 &machine, uint32_t owner, uint32_t polygon, const float *data);
bool water_surface(uint32_t object, uint16_t pen, const std::array<float, 3> &normal);
bool car_paint(uint16_t pen, uint16_t body_paint, bool rival_body = false);
void set_extended_draw_distance(model1 &machine, bool extended);
void set_lod(model1 &machine, bool enabled);
// The cars a course pack adds for the player (docs/ROADMAP.md, M7; extended/vrtools/arcade/cars.py):
// their names, from the car directory in the pack's program ROM. Empty: the pack has none.
std::vector<std::string> pack_cars(const std::vector<uint8_t> &maincpu);
// The size of an entry of that directory: 72 for a pack whose header does not say.
int pack_car_entry_bytes(const std::vector<uint8_t> &maincpu);
// The player's car for the next frames: 0 the arcade's own, else a car of pack_cars (from 1).
void set_car(model1 &machine, int car);
// The other drivers' cars (gameplay_state::rival_cars): 0 the arcade's own, 1 mixed, 2 the player's car.
void set_rival_cars(model1 &machine, int mode);
// The top speed of the player's car as a share of the arcade car's (from the top gear of the gear tables), 1 for the
// arcade car. With rival_cars 2 the other drivers race at this share of their speed (batch 9).
float player_car_speed_share(model1 &machine);
// The paint of the other drivers' cars from the pack's directory (the stretch goal of batch 9 of docs/ROADMAP.md: the other
// cars in distinct colours). Each car record has its scheme. Scheme 0 is the car's own paint. Another scheme changes the
// red paint and the white parts of the car to other pens of the polygon palette (`palette`: its 1024 xBGR555 words).
// rival_livery gives a pen for each pen. rival_livery_scheme gives the scheme of car record k (0 to 15) when the player's
// car is in record `player`: only the player's car keeps its own paint.
inline constexpr int RIVAL_LIVERIES = 16;
std::array<uint16_t, 1024> rival_livery(const std::array<uint16_t, 1024> &palette, int scheme);
int rival_livery_scheme(int k, int player);
// The race clock (gameplay_state::race_clock) and the laps (gameplay_state::race_laps) of the player's own race.
void set_race_rules(model1 &machine, int clock, int laps);
// The cars of a race of one cabinet (gameplay_state::car_count), 16 to 40 (ARCADE_CARS and MOST_CARS, cars.h). Only a pack
// with room for 40 cars (extended/vrtools/arcade/morecars.py) reads it: has_room_for_cars says if the running set is one.
void set_car_count(model1 &machine, int count);
// For a test only (VR_TEST_CARS of vr_course_choice_test): 1 to 40 cars. 1 is the player's car alone, as a time trial
// (docs/ROADMAP.md, the test driver's pace). The menu offers 16 to 40.
void set_test_car_count(model1 &machine, int count);
bool has_room_for_cars(model1 &machine);
// The time trial (gameplay_state::time_trial): only in a pack with room for 40 cars, and only in a race of one cabinet.
void set_time_trial(model1 &machine, bool on);
// The ghost (gameplay_state::ghost): the lap that the second car replays from the start of each lap of the player, and a
// new best lap of the race for the host to save (false: none since the last call).
void set_ghost(model1 &machine, ghost_lap lap);
bool take_new_ghost(model1 &machine, ghost_lap &lap);
bool time_trial_ghost(model1 &machine, uint32_t record);   // the car record shows the ghost on this frame
void set_ghost_shown(model1 &machine, bool shown);         // the menu's Ghost car row (gameplay_state::ghost_shown)
inline constexpr int TIME_TRIAL_CARS = 2;   // the player's car and the parked car (morecars.py, step 5)
inline constexpr float TIME_TRIAL_PARK = 50000.0f;   // x and z of the parked car: off the course map and far from each car
void set_player_model_rivals(model1 &machine, bool enabled);
float lod_distance(bool enabled, uint32_t caller, float distance);
// The visibility gate (FFxxxx) and mask of an animated prop's handler, or 0 if it has none.
uint32_t animated_prop_gate(uint32_t handler);
uint32_t animated_prop_mask(uint32_t handler);
// Renderer-only copies of an animated prop, posed from its record as its handler draws it.
// The pose that the CPU drew last: a culled record's fields stay as that drawing left them.
std::vector<render_object> animated_prop_objects(model1 &machine, uint32_t record);
int language_value(model1 &machine);   // 0 Japanese, 1 English, -1 before EEPROM initialization
bool set_language(model1 &machine, int language);
inline constexpr int FREE_PLAY = 26;
int coin_setting(model1 &machine);
bool set_coin_setting(model1 &machine, int value);
bool enable_standalone_car_color(model1 &machine);
bool enable_ranking_minutes(model1 &machine);
// The test menu's MONITOR TYPE (EEPROM byte 0x0b, RAM 0x40dc8b): 0 4:3 NORMAL, 1 16:9 WIDE; -1 invalid.
int monitor_type(model1 &machine);
bool set_monitor_type(model1 &machine, int value);
class camera_cycle
{
public:
	void update(model1 &machine, bool pressed);
private:
	bool m_pressed = false;
	int m_frames = 0, m_view = 0;
};
bool initialize_replay_camera(model1 &machine);
bool cycle_replay_camera(model1 &machine);
bool cycle_replay_target(model1 &machine, int direction);
bool toggle_replay_live_camera(model1 &machine);
bool cycle_replay_vr_view(model1 &machine);
std::string replay_target_label(model1 &machine);
// The LIVE monitor's camera caption for a trackside table entry, or HELICOPTER for 0.
std::string broadcast_caption(model1 &machine, uint32_t trackside);
std::vector<game::replay_tiles> replay_standings_tiles(model1 &machine);
// Multiplayer standings, plus the monitor caption and car panel in broadcast views.
std::vector<game::replay_tiles> replay_caption_tiles(model1 &machine);
// The LIVE monitor's car panel for a car record: lap and speed, plus color name, number and rank
// (linked racers) for human drivers.
std::vector<game::replay_tiles> replay_car_panel_tiles(model1 &machine, uint32_t car);
enum class machine_setting { car_color, race_type, course_select, difficulty };
int machine_setting_value(model1 &machine, machine_setting setting);
bool set_machine_setting(model1 &machine, machine_setting setting, int value);
bool set_link_player(model1 &machine, int player);
bool set_standalone(model1 &machine);
bool set_live_monitor(model1 &machine);
bool in_attract_mode(model1 &machine);
bool in_test_menu(model1 &machine);          // the game's test menu is open
// Call before each frame. On a course that is not one of the arcade's three: puts the player's car back at once when it is past a
// wall after a hit (GitHub issues 11 and 12). True: it did.
bool keep_inside_walls(model1 &machine);
// The courses of the pack, by their names (course_pack_names): on the courses of the 32X the player's car starts straight across
// the yellow lines (GitHub issue 12).
void set_straight_starts(model1 &machine, const std::vector<std::string> &courses);
bool in_course_selection(model1 &machine);   // the whole select phase: the course, the direction and the weather screens
// The course wheel only (not the COURSE DIRECTION and COURSE WEATHER screens, which the game reads as left or right of the
// centre). His report of 2026-12-02: the course cursor on those screens kept the wheel on the band of the course.
bool in_course_wheel(model1 &machine);

// The course screens answered for the player (docs/ROADMAP.md, M3): the course, the direction and
// the weather chosen in the menu are put in through the game's own screens, as a player would with
// the wheel and the accelerator. Only in a course pack (the screens are the Extended builder's),
// and only for a standalone cabinet. -1: the player chooses on that screen.
struct course_choice
{
	int course = -1;      // the entry on the pack's wheel (course_pack_names' index)
	int direction = -1;   // 0 normal, 1 reverse
	int weather = -1;     // 0 dry, 1 rain
};

class course_chooser
{
public:
	// entries: how many courses the wheel has: a pack's, or 3 for the arcade set (0: the chooser does nothing)
	void set(const course_choice &choice, int entries) { m_choice = choice; m_entries = entries; }
	// Once a game frame, before the inputs are read.
	void frame(model1 &machine);
	// The raw wheel and accelerator values for this frame; -1: the player's own.
	int wheel() const { return m_wheel; }
	int accelerator() const { return m_accelerator; }
	enum class screen : uint8_t { none, course, direction, weather };
	screen current() const { return m_screen; }

private:
	course_choice m_choice;
	int m_entries = 0, m_age = 0, m_wheel = -1, m_accelerator = -1;
	int m_trim = 0, m_moved = 0, m_stable = 0;   // a wheel of more than ten entries: see frame()
	screen m_screen = screen::none;
	uint64_t m_frame = ~uint64_t(0);
};
extern const video_traits VIDEO;

}
