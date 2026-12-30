// Virtua Racing in the desktop host (src/host/game_host.h): its set and controls; the rest is the
// shared host's.
#include <filesystem>
#include "../../host/game_host.h"
#include "autopilot.h"
#include "championship.h"
#include "../../host/raytrace_quality.h"
#include "../../host/race_replay.h"
#include "controls.h"
#include "course_levels.h"
#include "gameplay.h"
#include "link.h"
#include "opponent.h"
#include "relody.h"
#include "romset.h"
#include "time_of_day.h"
#include <random>
#include "replay.h"
#include "rankings.h"
#include "../../machine/linked_pair.h"
#include <algorithm>
#include <optional>
#include <map>
#include <charconv>
#include <cctype>
#include <cstring>
#include <cstdlib>
#include <new>

namespace game::vr {
namespace {

void remove_wheel_matte(menu_image &image, int background)
{
	if (background <= 0) {
		fprintf(stderr, "VR: invalid wheel artwork background palette entry\n");
		return;
	}
	constexpr std::array<SDL_Point, 4> directions{{{-1, 0}, {1, 0}, {0, -1}, {0, 1}}};
	std::vector<uint8_t> outside(size_t(image.width) * image.height);
	std::vector<SDL_Point> pending;
	const auto visit = [&](int x, int y) {
		const size_t index = size_t(y) * image.width + x;
		if (!outside[index] && !image.rgba[index * 4 + 3]) {
			outside[index] = 1;
			pending.push_back({x, y});
		}
	};
	for (int x = 0; x < image.width; x++) {
		visit(x, 0);
		visit(x, image.height - 1);
	}
	for (int y = 0; y < image.height; y++) {
		visit(0, y);
		visit(image.width - 1, y);
	}
	for (size_t i = 0; i < pending.size(); i++) {
		const auto point = pending[i];
		for (const auto direction : directions) {
			const int x = point.x + direction.x, y = point.y + direction.y;
			if (x >= 0 && x < image.width && y >= 0 && y < image.height) visit(x, y);
		}
	}
	// Only the outside tire edge was blended against the instruction panel's light background.
	// Leave the wheel's interior metallic highlights intact.
	for (int y = 0; y < image.height; y++) {
		for (int x = 0; x < image.width; x++) {
			const size_t index = size_t(y) * image.width + x;
			auto *pixel = image.rgba.data() + index * 4;
			if (!pixel[3] || pixel[0] != pixel[1] || pixel[1] != pixel[2]) continue;
			bool edge = false;
			for (const auto direction : directions) {
				const int nx = x + direction.x, ny = y + direction.y;
				edge |= nx >= 0 && nx < image.width && ny >= 0 && ny < image.height &&
					outside[size_t(ny) * image.width + nx];
			}
			if (!edge) continue;
			pixel[3] = uint8_t(255 * std::max(background - int(pixel[0]), 0) / background);
			pixel[0] = pixel[1] = pixel[2] = 0;
		}
	}
}

const char *raytrace_quality(const std::optional<bool> &enabled, bool half)
{
	return !enabled.value_or(false) ? "Off" : half ? "Half" : "Full";
}

void change_raytrace_quality(std::optional<bool> &enabled, bool &half, int direction)
{
	const int current = !enabled.value_or(false) ? 0 : half ? 1 : 2;
	const int next = (current + direction + 3) % 3;
	enabled = next != 0;
	if (next) half = next == 1;
}

class local_link final : public local_cabinet_link
{
public:
	local_link(model1 &first, model1 *second, model1 *monitor)
		: pair(first, second, monitor), machines{&first, second, monitor} {}
	local_link(std::span<model1 *const> players, model1 *monitor)
		: pair(std::vector<model1 *>(players.begin(), players.end()), monitor)
	{
		std::copy(players.begin(), players.end(), machines.begin());
		machines[4] = monitor;
	}
	void run_frame() override { pair.run_frame(); }
	bool retire(model1 &machine) override { return pair.retire(machine, retire_local_snapshot); }
	local_link_status status(unsigned cabinet) const override
	{
		if (cabinet >= machines.size() || !machines[cabinet] || !machines[cabinet]->link()) return {};
		const auto &board = *machines[cabinet]->link();
		return {board.read(2), board.read(3), board.ticks()};
	}
private:
	linked_pair pair;
	std::array<model1 *, 5> machines{};
};

class host final : public game_host, public replay_support
{
public:
	replay_support *replay() override { return this; }
	menu_title_images menu_titles() override
	{
		if (!ctx) {
			fprintf(stderr, "VR: menu title font requested before host initialization\n");
			return {};
		}
		const auto &rom = ctx->machine.maincpu_rom();
		// The bank loaded into character tiles 0x400 onward for FF870D's 2x3 text.
		constexpr size_t font = 0x1003000;
		// Palette lines 8 onward, used by that bank's tiles.
		constexpr size_t palette = 0x1007d88;
		constexpr size_t glyph_bytes = 6 * 32;
		// The 0x83 text bank and its palette line, used by the live monitor captions.
		constexpr size_t option_font = 0x1000178;
		constexpr size_t option_palette = 0x10088f0;
		// Single-tile text and the palette used by the FROM label.
		constexpr size_t description_font = 0x1009898;
		constexpr size_t description_palette = 0x1007c88;
		if (rom.size() < font + (size_t('z') - 0x20 + 1) * glyph_bytes ||
			rom.size() < palette + 5 * 32 ||
			rom.size() < option_font + 64 * 64 || rom.size() < option_palette + 32 ||
			rom.size() < description_font + 95 * 32 || rom.size() < description_palette + 32) {
			fprintf(stderr, "VR: menu title font or palette is missing from the data ROM\n");
			return {};
		}
		const auto glyph = [&](unsigned char character) {
			menu_image image{16, 24, {}};
			image.rgba.resize(size_t(image.width) * image.height * 4);
			for (int y = 0; y < image.height; y++) {
				for (int x = 0; x < image.width; x++) {
					const size_t tile = size_t(y / 8) * 2 + size_t(x / 8);
					const size_t offset = font + (size_t(character) - 0x20) * glyph_bytes +
						tile * 32 + size_t(y % 8) * 4 + size_t(x % 8 / 4) * 2;
					const uint16_t bits = uint16_t(rom[offset] | (uint16_t(rom[offset + 1]) << 8));
					const int pen = (bits >> (12 - (x % 4) * 4)) & 0xf;
					const size_t pixel = (size_t(y) * image.width + x) * 4;
					if (pen) {
						const size_t code = 0x400 + (size_t(character) - 0x20) * 6 + tile;
						const size_t color_offset = palette + ((code >> 7) - 8) * 32 + size_t(pen) * 2;
						const uint16_t color = uint16_t(rom[color_offset] | (uint16_t(rom[color_offset + 1]) << 8));
						for (int channel = 0; channel < 3; channel++) {
							const uint8_t value = pal5bit((color >> (channel * 5)) & 31);
							image.rgba[pixel + channel] = color & 0x8000 ? value : value >> 1;
						}
						image.rgba[pixel + 3] = 255;
					}
				}
			}
			return image;
		};
		menu_title_images images;
		const auto small_glyph = [&](int c, int height, size_t base, size_t colors) {
			menu_image image{8, height, std::vector<uint8_t>(size_t(8 * height * 4))};
			for (int y = 0; y < image.height; y++)
				for (int x = 0; x < image.width; x++) {
					const size_t offset = base + size_t(c - 0x20) * size_t(height / 8) * 32 +
						size_t(y / 8) * 32 + size_t(y % 8) * 4 + size_t(x / 4) * 2;
					const uint16_t bits = uint16_t(rom[offset] | (uint16_t(rom[offset + 1]) << 8));
					const int pen = (bits >> (12 - (x % 4) * 4)) & 0xf;
					if (!pen) continue;
					// Use the heading's yellow for the option font's main ink pen.
					const size_t color_offset = base == option_font && pen == 1
						? palette + 2 * 2 : colors + size_t(pen) * 2;
					const uint16_t color = uint16_t(rom[color_offset] | (uint16_t(rom[color_offset + 1]) << 8));
					const size_t pixel = (size_t(y) * image.width + x) * 4;
					for (int channel = 0; channel < 3; channel++) {
						const uint8_t value = pal5bit((color >> (channel * 5)) & 31);
						image.rgba[pixel + channel] = color & 0x8000 ? value : value >> 1;
					}
					image.rgba[pixel + 3] = 255;
				}
			return image;
		};
		for (int c = 0x20; c <= 0x5f; c++) {
			auto &original = images.replay_options[c - 0x20];
			original = small_glyph(c, 16, option_font, option_palette);
			auto &image = images.options[c - 0x20] = original;
			for (size_t i = 0; i < image.rgba.size(); i += 4)
				if (!image.rgba[i] && !image.rgba[i + 1] && !image.rgba[i + 2])
					image.rgba[i + 3] = 0;
		}
		for (int c = 0x20; c <= 0x7e; c++)
			images.descriptions[c - 0x20] = small_glyph(c, 8, description_font, description_palette);
		const auto caption = [&](std::string_view text) {
			constexpr int advance = 18;
			menu_image image{int(text.size()) * advance - 2, 24, {}};
			image.rgba.resize(size_t(image.width) * image.height * 4);
			for (size_t c = 0; c < text.size(); c++) {
				const auto source = glyph(uint8_t(text[c]));
				for (int y = 0; y < image.height; y++)
					std::copy_n(source.rgba.data() + size_t(y) * 16 * 4, 16 * 4,
						image.rgba.data() + (size_t(y) * image.width + c * advance) * 4);
			}
			return image;
		};
		images.paused = caption("PAUSED");
		images.menu = caption("MENU");
		return images;
	}
	menu_image replay_wheel_image() override
	{
		if (!ctx) {
			fprintf(stderr, "VR: replay input artwork requested before host initialization\n");
			return {};
		}
		const auto &rom = ctx->machine.maincpu_rom();
		menu_image image;
		// Course-selection panel drawn by FC2B7E, in the first banked data ROM.
		constexpr size_t address = 0x10e0d5d;
		constexpr SDL_Rect crop{46, 26, 72, 72};
		constexpr size_t graphics = 0x10575c8, palette = 0x104a6e8;
		constexpr size_t cols = 20, rows = 13;
		if (address + 12 + cols * rows * 2 > rom.size()) {
			fprintf(stderr, "VR: replay wheel artwork is missing from the data ROM\n");
			return {};
		}
		const auto word = [&](size_t offset) { return uint16_t(rom[offset] | (uint16_t(rom[offset + 1]) << 8)); };
		const auto dword = [&](size_t offset) { return uint32_t(word(offset)) | (uint32_t(word(offset + 2)) << 16); };
		if (word(address + 2) != 1 || dword(address + 4) != rows || dword(address + 8) != cols) {
			fprintf(stderr, "VR: invalid replay wheel artwork descriptor at %zx\n", address);
			return {};
		}
		std::array<uint16_t, cols * rows> entries;
		for (size_t i = 0; i < entries.size(); i++)
			entries[i] = uint16_t(word(address) + word(address + 12 + i * 2));
		for (const auto entry : entries) {
			if ((entry & 0x3fff) < 0x3900 || (entry & 0x3fff) > 0x39ff) {
				fprintf(stderr, "VR: invalid replay wheel artwork tile %04x\n", entry);
				return {};
			}
		}
		image.width = crop.w;
		image.height = crop.h;
		image.rgba.reserve(size_t(crop.w) * crop.h * 4);
		for (int y = crop.y; y < crop.y + crop.h; y++) {
			for (int x = crop.x; x < crop.x + crop.w; x++) {
				const uint16_t entry = entries[size_t(y / 8) * cols + x / 8];
				const size_t tile = (entry & 0x3fff) - 0x3900;
				const uint16_t bits = word(graphics + tile * 32 + (y % 8) * 4 + ((x % 8) / 4) * 2);
				const int pen = (bits >> (12 - (x % 4) * 4)) & 0xf;
				// Omit the panel background and the wheel's red instruction arrows.
				const bool opaque = pen != 0 && pen != 8 && pen != 12;
				const uint16_t color = word(palette + ((entry >> 7) & 1) * 32 + pen * 2);
				const auto channel = [&](int shift) {
					if (!opaque) return uint8_t(0);
					const int value = pal5bit((color >> shift) & 31);
					return uint8_t(color & 0x8000 ? value : value >> 1);
				};
				image.rgba.insert(image.rgba.end(), {
					channel(0), channel(5), channel(10), uint8_t(opaque ? 255 : 0)});
			}
		}
		remove_wheel_matte(image, pal5bit(word(palette + 8 * 2) & 31));
		return image;
	}
	bool replay_enabled() const override { return ctx && ctx->race_replay_enabled; }
	bool instant_replay_available() const override { return ctx && ctx->machine.work_ram()[0x1138] == 0x14; }
	bool in_active_race() const override
	{
		if (!ctx) return false;
		const auto phase = ctx->machine.work_ram()[0x1138];
		return phase >= 0x12 && phase <= 0x14;
	}
	bool in_attract_mode() const override { return ctx && game::vr::in_attract_mode(ctx->machine); }
	bool replay_available() const override
	{
		const auto recording = race_recording(!instant_replay_available());
		return recording && !recording->frames.empty();
	}
	std::unique_ptr<replay_session> create_replay_session(model1 &machine) override
	{
		return game::vr::make_replay_session(machine, *this);
	}
	const romset::definition &romset() const override { return ROMSET; }

	// A course pack (docs/ROADMAP.md, M1): its own vr.zip with the I/O board's zip beside it, as
	// the builder leaves them. Its saves stay in the pack's folder: each pack marks the battery RAM
	// as its own, and resets the best times another set wrote.
	bool load_variant(const std::string &data_dir, const std::string &name, model1::regions &out, std::string &error) const override
	{
		namespace fs = std::filesystem;
		for (char c : name)
			if (!(c >= 'a' && c <= 'z') && !(c >= '0' && c <= '9') && c != '-') { error = "A course pack's name has small letters, digits and hyphens only."; return false; }
		const fs::path folder = fs::path(data_dir) / "packs" / name;
		std::error_code ec;
		if (!fs::is_regular_file(folder / "vr.zip", ec)) return false;
		std::vector<std::string> zips{ (folder / "vr.zip").string() };
		for (const fs::path &io : { folder / "model1io.zip", fs::path(data_dir) / "roms" / "model1io.zip" })
			if (fs::is_regular_file(io, ec)) { zips.push_back(io.string()); break; }
		romset::result r = romset::load(COURSE_PACK, zips);
		if (!r.ok) { error = r.error; return false; }
		r.regions.save_subdirectory = "packs/" + name;
		out = std::move(r.regions);
		return true;
	}
	const control_profile &controls() const override { return CONTROLS; }
	const local_multiplayer_info *local_multiplayer() const override
	{
		static const local_multiplayer_info info{
			true, "Race type, course, language, car color and difficulty.",
			"Language, race type and course selection are shared; player settings are kept separately.",
			"Car color and difficulty.", "waiting for attract mode or course selection",
			"Change this player's steering and pedal axes.", true, 4
		};
		return &info;
	}
	std::unique_ptr<local_cabinet_link> make_local_link(model1 &first, model1 *second, model1 *monitor) override
	{
		return std::make_unique<local_link>(first, second, monitor);
	}
	std::unique_ptr<local_cabinet_link> make_local_link(std::span<model1 *const> players, model1 *monitor) override
	{
		return std::make_unique<local_link>(players, monitor);
	}
	local_multiplayer_status local_status(model1 &machine) const override
	{
		return {machine.work_ram()[0x1138], machine.read8(0x40dc8c), machine.read8(0x40d826)};
	}
	bool supports_lan() const override { return true; }
	lan_config local_lan_config() const override { return {{'M', '1', 'V', 'R'}, 3, 19794, 0, 0, 0, LAN_LINK, 0, 4}; }
	std::function<m1comm::memory(m1comm::memory)> lan_retirement_policy() const override { return retire_lan_snapshot; }
	std::vector<uint8_t> lan_settings() const override
	{
		const int language = language_value(ctx->machine);
		const int race = machine_setting_value(ctx->machine, machine_setting::race_type);
		const int course = machine_setting_value(ctx->machine, machine_setting::course_select);
		if (language < 0 || race < 0 || course < 0) return {};
		return {uint8_t(language), uint8_t(race), uint8_t(course)};
	}
	bool apply_lan_settings(std::span<const uint8_t> values) override
	{
		if (values.size() != 3 || values[0] > 1 || values[1] > 1 || values[2] > 3) {
			fprintf(stderr, "VR LAN: invalid shared race settings\n");
			return false;
		}
		set_language(ctx->machine, values[0]);
		set_machine_setting(ctx->machine, machine_setting::race_type, values[1]);
		set_machine_setting(ctx->machine, machine_setting::course_select, values[2]);
		return lan_settings() == std::vector<uint8_t>(values.begin(), values.end());
	}

	uint8_t analog_key_input(model1 &machine, int channel, bool low, bool high, uint8_t value,
		bool standard_steering = false) override
	{
		if (channel != 0) return game_host::analog_key_input(machine, channel, low, high, value);
		const bool entering_initials = machine.work_ram()[0x1138] == 0x1e && machine.read32(0x5018fc) != 0;
		// (the cursor of the course wheel only: on the direction and weather screens the wheel goes to the game as it is, as in
		// the arcade game, his report of 2026-12-02)
		const bool selecting_course = in_course_wheel(machine);
		using screen = menu_steering::screen;
		const auto frame = machine.frame_number();
		const float seconds = steering_frame && *steering_frame == frame ? 0 : menu_steering::FRAME_SECONDS;
		steering_frame = frame;
		// The same integer km/h telemetry used by the qualifying driver.
		const float speed = float(machine.read32(0x400d14));
		// (docs/ROADMAP.md, M10: on a course pack the cursor has one position for each course of its wheel)
		// (GitHub issue 15: Left and Right choose the level, and the gear lever chooses the course of that level)
		menu_steering::level_choice by_level;
		if (selecting_course && level_screen.installed()) {
			by_level.levels = &level_screen.levels();
			by_level.shown = level_screen.shown(machine);
			by_level.gear_up = !(machine.m_inputs[1] & SHIFT_UP);
			by_level.gear_down = !(machine.m_inputs[1] & SHIFT_DOWN);
		}
		const uint8_t wheel = menu_wheel.update(entering_initials ? screen::initials : selecting_course ? screen::course : screen::none,
			low, high, value, standard_steering && !in_course_selection(machine), speed, seconds, int(courses.size()), pack_total, &by_level);
		// (not while the course choice of the menu holds the wheel)
		if (by_level.levels && (ctx->link_player || chooser.wheel() < 0)) level_screen.choose(machine, menu_wheel.chosen());
		return wheel;
	}

	std::vector<std::string> variant_courses(const std::vector<uint8_t> &program) const override { return course_pack_names(program); }
	void set_variants(const std::string &current, const std::vector<std::pair<std::string, std::vector<std::string>>> &all) override
	{
		current_pack = current;
		catalog = all;
		apply_course_choice();   // (a cup gives its course only in the pack with all courses)
	}

	// A course pack's own map (docs/ROADMAP.md, M5): assets/games/vr/vr_pack_map.txt.
	std::string variant_map(const std::vector<uint8_t> &program) const override
	{
		return course_pack_names(program).empty() ? std::string() : std::string("games/vr/vr_pack_map.txt");
	}

	// The course screens, answered from the menu's choice (course_chooser).
	int analog_override(model1 &machine, int channel) override
	{
		if (courses.empty() || (ctx && ctx->link_player)) return -1;
		chooser.frame(machine);
		// (testing: VR_TEST_AUTOPILOT=1 drives the player's car in a race, for a test of a full cup with no person)
		if (test_pilot_on && machine.work_ram()[0x1138] == 0x14 && pilot_frames > 30) {
			if (pilot_frame != machine.frame_number()) {
				pilot_frame = machine.frame_number();
				pilot_values = { 128, 0xff, 0x30 };
				test_pilot.drive(machine, pilot_frames, pilot_values[0], pilot_values[1], pilot_values[2]);
			}
			if (channel >= 0 && channel < 3) return pilot_values[size_t(channel)];
		}
		return channel == 0 ? chooser.wheel() : channel == 1 ? chooser.accelerator() : -1;
	}

	void load_settings(const settings_map &settings) override
	{
		if (const auto it = settings.find("course"); it != settings.end()) course_name = it->second == "ask" ? "" : it->second;
		if (const auto it = settings.find("course_direction"); it != settings.end())
			course_direction = it->second == "normal" ? 0 : it->second == "reverse" ? 1 : -1;
		if (const auto it = settings.find("course_weather"); it != settings.end())
			course_weather = it->second == "dry" ? 0 : it->second == "rain" ? 1 : -1;
		if (const auto it = settings.find("time_of_day"); it != settings.end()) course_time = std::max(0, time_of_day_from(it->second));
		if (const auto it = settings.find("cup_time_of_day"); it != settings.end()) cup_random_time = it->second == "random";
		if (const auto it = settings.find("course_autostart"); it != settings.end()) autostart_pending = it->second == "1";
		if (const auto it = settings.find("car"); it != settings.end()) car_name = it->second;
		if (const auto it = settings.find("other_cars"); it != settings.end()) rival_cars = it->second == "mixed" ? 1 : it->second == "yours" ? 2 : 0;
		if (const auto it = settings.find("cars_in_race"); it != settings.end()) {   // (docs/STUDY-MORE-CARS.md, step 2)
			// (before GitHub issue 5 the time trial was the value "time_trial" of this setting: it still turns it on)
			if (it->second == "time_trial") time_trial = true;
			else car_count = std::clamp(atoi(it->second.c_str()), ARCADE_CARS, MOST_CARS);
		}
		if (const auto it = settings.find("time_trial"); it != settings.end()) time_trial = it->second == "on";
		if (const auto it = settings.find("ghost_car"); it != settings.end()) ghost_car = it->second != "off";
		if (const auto it = settings.find("transmission"); it != settings.end()) manual_gears = it->second == "manual";
		if (const auto it = settings.find("race_clock"); it != settings.end())
			race_clock = it->second == "arcade" ? 1 : it->second == "off" ? 2 : 0;
		if (const auto it = settings.find("race_laps"); it != settings.end()) {
			const int laps = atoi(it->second.c_str());
			race_laps = std::find(LAP_CHOICES.begin(), LAP_CHOICES.end(), laps) != LAP_CHOICES.end() ? laps : 5;
		}
		if (const auto it = settings.find("race_standings"); it != settings.end()) standings_on = it->second != "off";
		if (const auto it = settings.find("driver_names"); it != settings.end()) {   // (three letters each, with commas or spaces)
			driver_names.clear();
			std::string name;
			for (const char c : it->second + ",") {
				if (c == ',' || c == ' ') { if (!name.empty()) driver_names.push_back(name); name.clear(); }
				else name += c;
			}
		}
		if (const auto it = settings.find("championship"); it != settings.end()) cup_state = championship::from_text(it->second);
		for (int i = 0; i < CUP_SAVES; i++)   // (the saved cups: championship_save_1 to championship_save_5)
			if (const auto it = settings.find("championship_save_" + std::to_string(i + 1)); it != settings.end())
				cup_saves[size_t(i)] = cup_save::from_text(it->second);
		if (const auto it = settings.find("relody"); it != settings.end()) relody_on = it->second == "on";
		if (const auto it = settings.find("relody_notes"); it != settings.end()) relody_notes = it->second == "marks" ? 1 : it->second == "off" ? 2 : 0;
		if (const auto it = settings.find("relody_opinions"); it != settings.end()) opinions = relody_opinions::from_text(it->second);
		if (const auto it = settings.find("relody_level"); it != settings.end()) relody_level = it->second == "1" ? 1 : 2;
		// (the behaviour changes of level 2, docs/STUDY-RELODY2.md step 6: each one "off", else on. Level 2 and its four
		// changes are the default since 2026-12-03, the project owner's word: "make relody v2 the standard mode for relody")
		for (auto &[key, value] : relody2_switches())
			if (const auto it = settings.find(key); it != settings.end()) *value = it->second != "off";
		apply_course_choice();
		if (const auto it = settings.find("lod"); it != settings.end()) {
			if (it->second == "on" || it->second == "off") lod = it->second == "on";
			else fprintf(stderr, "VR: invalid lod '%s'; expected on or off\n", it->second.c_str());
		}
		if (const auto it = settings.find("rival_cars"); it != settings.end()) {
			if (it->second == "arcade" || it->second == "player") rival_player_model = it->second == "player";
			else fprintf(stderr, "VR: invalid rival_cars '%s'; expected arcade or player\n", it->second.c_str());
		}
		if (const auto it = settings.find("raytracing"); it != settings.end()) {
			if (it->second == "off" || it->second == "half" || it->second == "full") {
				rt_shadows = rt_reflections = it->second != "off";
				if (*rt_shadows) shadows_half = reflections_half = it->second == "half";
			} else fprintf(stderr, "VR: invalid raytracing '%s'; expected off, half or full\n", it->second.c_str());
		} else {
			const auto read_enabled = [&](const char *key, std::optional<bool> &value) {
				if (const auto it = settings.find(key); it != settings.end()) {
					if (it->second == "on" || it->second == "off") value = it->second == "on";
					else fprintf(stderr, "VR: invalid %s '%s'; expected on or off\n", key, it->second.c_str());
				}
			};
			const auto read_resolution = [&](const char *key, bool &half) {
				if (const auto it = settings.find(key); it != settings.end()) {
					if (it->second == "half" || it->second == "full") half = it->second == "half";
					else fprintf(stderr, "VR: invalid %s '%s'; expected half or full\n", key, it->second.c_str());
				}
			};
			read_enabled("raytrace_shadows", rt_shadows);
			read_enabled("raytrace_reflections", rt_reflections);
			read_resolution("shadow_resolution", shadows_half);
			read_resolution("reflection_resolution", reflections_half);
		}
		if (const auto coins = settings.find("arcade_coins"); coins != settings.end()) {
			int value;
			const auto &text = coins->second;
			const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
			if (result.ec == std::errc{} && result.ptr == text.data() + text.size() && value >= 0 && value <= FREE_PLAY)
				arcade_coin = value;
			else fprintf(stderr, "VR: invalid arcade_coins '%s'; expected 0 through %d\n", text.c_str(), FREE_PLAY);
		}
		const auto it = settings.find("draw_distance");
		if (it != settings.end()) {
			if (it->second == "arcade" || it->second == "extended") extended = it->second == "extended";
			else fprintf(stderr, "VR: invalid draw_distance '%s'; expected arcade or extended\n", it->second.c_str());
		}
		if (ctx) {
			set_extended_draw_distance(ctx->machine, extended);
			set_lod(ctx->machine, lod);
			set_player_model_rivals(ctx->machine, rival_player_model);
			apply_raytrace(ctx->machine);
		}
	}

	settings_map shared_display_settings() const override
	{
		return {{"draw_distance", extended ? "extended" : "arcade"}, {"lod", lod ? "on" : "off"},
			{"rival_cars", rival_player_model ? "player" : "arcade"},
			{"raytrace_shadows", rt_shadows.value_or(false) ? "on" : "off"},
			{"shadow_resolution", shadows_half ? "half" : "full"},
			{"raytrace_reflections", rt_reflections.value_or(false) ? "on" : "off"},
			{"reflection_resolution", reflections_half ? "half" : "full"}};
	}

	void save_settings(FILE *f) const override
	{
		fprintf(f, "draw_distance = %s\n", extended ? "extended" : "arcade");
		fprintf(f, "lod = %s\n", lod ? "on" : "off");
		fprintf(f, "rival_cars = %s\n", rival_player_model ? "player" : "arcade");
		fprintf(f, "raytrace_shadows = %s\n", rt_shadows.value_or(false) ? "on" : "off");
		fprintf(f, "shadow_resolution = %s\n", shadows_half ? "half" : "full");
		fprintf(f, "raytrace_reflections = %s\n", rt_reflections.value_or(false) ? "on" : "off");
		fprintf(f, "reflection_resolution = %s\n", reflections_half ? "half" : "full");
		if (arcade_coin >= 0) fprintf(f, "arcade_coins = %d\n", arcade_coin);
		fprintf(f, "course = %s\n", course_name.empty() ? "ask" : course_name.c_str());
		fprintf(f, "course_direction = %s\n", course_direction == 0 ? "normal" : course_direction == 1 ? "reverse" : "ask");
		fprintf(f, "course_weather = %s\n", course_weather == 0 ? "dry" : course_weather == 1 ? "rain" : "ask");
		if (course_time) {
			std::string name = time_of_day_name(course_time);
			for (char &c : name) c = char(std::tolower(static_cast<unsigned char>(c)));
			fprintf(f, "time_of_day = %s\n", name.c_str());
		}
		if (cup_random_time) fprintf(f, "cup_time_of_day = random\n");
		if (autostart) fprintf(f, "course_autostart = 1\n");
		if (!car_name.empty()) fprintf(f, "car = %s\n", car_name.c_str());
		if (rival_cars) fprintf(f, "other_cars = %s\n", rival_cars == 1 ? "mixed" : "yours");
		if (time_trial) fprintf(f, "time_trial = on\n");
		if (!ghost_car) fprintf(f, "ghost_car = off\n");
		if (car_count != ARCADE_CARS) fprintf(f, "cars_in_race = %d\n", car_count);
		if (manual_gears) fprintf(f, "transmission = manual\n");
		if (race_clock) fprintf(f, "race_clock = %s\n", race_clock == 1 ? "arcade" : "off");
		if (race_laps != 5) fprintf(f, "race_laps = %d\n", race_laps);
		if (!standings_on) fprintf(f, "race_standings = off\n");
		if (!driver_names.empty()) {
			std::string names;
			for (const auto &name : driver_names) names += (names.empty() ? "" : ",") + name;
			fprintf(f, "driver_names = %s\n", names.c_str());
		}
		if (cup_state.running()) fprintf(f, "championship = %s\n", cup_state.text().c_str());
		for (int i = 0; i < CUP_SAVES; i++)
			if (cup_saves[size_t(i)].used()) fprintf(f, "championship_save_%d = %s\n", i + 1, cup_saves[size_t(i)].text().c_str());
		if (relody_on) fprintf(f, "relody = on\n");
		if (relody_notes) fprintf(f, "relody_notes = %s\n", relody_notes == 1 ? "marks" : "off");
		if (opinions.text() != relody_opinions{}.text()) fprintf(f, "relody_opinions = %s\n", opinions.text().c_str());
		if (relody_level == 1) fprintf(f, "relody_level = 1\n");
		for (const auto &[key, value] : std::array<std::pair<const char *, bool>, 4>{ { { "relody_mistakes", relody_mistakes },
				{ "relody_defend", relody_defend }, { "relody_attack", relody_attack }, { "relody_give_room", relody_give_room } } })
			if (!value) fprintf(f, "%s = off\n", key);
	}

	void start(host_context &context) override
	{
		ctx = &context;
		apply_time_of_day();
		default_blue_pending = context.link_player == 2 &&
			machine_setting_value(context.machine, machine_setting::car_color) < 0;
		if (!enable_standalone_car_color(context.machine)) {
			fprintf(stderr, "VR: standalone car-color support could not be initialized\n");
			std::abort();
		}
		separate_rankings = rankings::arcade_tables(context.machine.program_rom());
		if (!enable_ranking_minutes(context.machine))
			fprintf(stderr, "VR: ranking times of 10 minutes or longer will be displayed incorrectly\n");
		set_extended_draw_distance(context.machine, extended);
		set_lod(context.machine, lod);
		courses = course_pack_names(context.machine.program_rom());
		set_straight_starts(context.machine, courses);
		// the arcade set: its three courses, for the course choice and the cups (his word of 2026-12-01: the championship
		// and RELODY from the start, with no disc)
		if (courses.empty()) courses = { "BIG FOREST", "BAY BRIDGE", "ACROPOLIS" };
		pack_total = int(pack_set_entries(context.machine.program_rom()));
		level_screen.install(context.machine, pack_total, int(courses.size()));   // (before the recompiler reads the ROM)
		cars = pack_cars(context.machine.program_rom());
		apply_car();
		apply_course_choice();
		test_pilot.tune_from_environment();
		set_player_model_rivals(context.machine, rival_player_model);
		if (!rt_shadows) rt_shadows = context.machine.rt_shadows_enabled();
		if (!rt_reflections) rt_reflections = context.machine.rt_reflections_enabled();
		apply_raytrace(context.machine);
	}

	std::vector<std::string> additional_save_names() const override
	{
		if (!separate_rankings) return {};
		return {"rankings-normal.sav", "rankings-grand-prix.sav"};
	}

	bool load_additional_save(const std::string &name, std::span<const uint8_t> bytes) override
	{
		const auto names = additional_save_names();
		for (size_t i = 0; i < names.size(); ++i)
			if (name == names[i]) return ranking_data.load(int(i), bytes);
		return false;
	}

	std::vector<game_save> additional_saves() override
	{
		if (!ctx || ctx->replay || !separate_rankings) return {};
		ranking_data.capture(ctx->machine.nvram());
		std::vector<game_save> saves;
		const auto names = additional_save_names();
		for (int i = 0; i < 2; ++i)
			if (auto bytes = ranking_data.saved(i); !bytes.empty())
				saves.push_back({names[i], std::move(bytes)});
		return saves;
	}

	std::vector<menu_item> menu_items_after_controls() override
	{
		return { { "Cheats", "Optional single-player cheats.", {}, {},
			[this] {
				menu_page page{"Cheats", "", {}};
				page.items.push_back({ "Pass through rivals",
					"On lets your car pass through rival cars in single-player Normal and Grand Prix races. "
					"Unavailable in split-screen and linked multiplayer; the previous setting returns when playing alone. "
					"Walls, scenery and track collision are unchanged. "
					"Off by default; resets when the game restarts.",
					[this] {
						if (!single_player_cheats_available(ctx->machine)) return "Unavailable in multiplayer";
						return ctx->machine.cheats() & PASS_THROUGH_RIVALS ? "On" : "Off";
					},
					[this](int) {
						if (!single_player_cheats_available(ctx->machine)) return;
						if (!ctx->machine.set_cheats(ctx->machine.cheats() ^ PASS_THROUGH_RIVALS)) {
							fprintf(stderr, "VR: rival pass-through is unavailable\n");
							std::abort();
						}
					} });
				page.items.push_back({ "Extend time limit",
					"Adds 30 seconds at the start of a race and at each checkpoint while enabled. "
					"Already awarded time remains if switched off. Unavailable in split-screen and linked multiplayer. "
					"Off by default; resets when the game restarts.",
					[this] {
						if (!single_player_cheats_available(ctx->machine)) return "Unavailable in multiplayer";
						return ctx->machine.cheats() & EXTEND_TIME ? "On" : "Off";
					},
					[this](int) {
						if (!single_player_cheats_available(ctx->machine)) return;
						if (!ctx->machine.set_cheats(ctx->machine.cheats() ^ EXTEND_TIME)) {
							fprintf(stderr, "VR: time extension is unavailable\n");
							std::abort();
						}
					} });
				page.items.push_back(ctx->back_item());
				ctx->push_page(std::move(page));
			} } };
	}

	std::vector<menu_item> display_quality_menu_items() override
	{
		return { { "Draw distance", "Full shows distant scenery and cars in player and Live Monitor views; Arcade keeps the original range. Full costs more and applies to the next display list.",
			[this] { return extended ? "Full" : "Arcade"; },
			[this](int d) {
				extended = (int(extended) + d + 2) % 2;
				set_extended_draw_distance(ctx->machine, extended);
				ctx->settings_changed();
			} },
			{ "LOD", "On uses simpler distant cars; Off uses the most detailed. Full draw distance adds distant cars with simpler models. Scenery stays detailed. Off costs more.",
			[this] { return lod ? "On" : "Off"; },
			[this](int d) {
				lod = (int(lod) + d + 2) % 2;
				set_lod(ctx->machine, lod);
				ctx->settings_changed();
			} },
			{ "Rival cars", "Arcade uses simpler models. Player uses detailed player models with matched paint; colour boundaries may differ. Player costs more.",
			[this] { return rival_player_model ? "Player" : "Arcade"; },
			[this](int d) {
				rival_player_model = (int(rival_player_model) + d + 2) % 2;
				set_player_model_rivals(ctx->machine, rival_player_model);
				ctx->settings_changed();
			} },
			{ "Ray-traced shadows", "Experimental hard shadows. Half traces fewer rays with less detail. Uses GPU when supported; CPU can be very slow. Tunnel lighting also needs reflections.",
			[this] { return raytrace_quality(rt_shadows, shadows_half); },
			[this](int d) {
				change_raytrace_quality(rt_shadows, shadows_half, d);
				apply_raytrace(ctx->machine);
				ctx->settings_changed();
			} },
			{ "Ray-traced reflections", "Experimental water and car-paint reflections. Half traces fewer rays with less detail. Uses GPU when supported; CPU can be very slow. Tunnel lighting also needs shadows.",
			[this] { return raytrace_quality(rt_reflections, reflections_half); },
			[this](int d) {
				change_raytrace_quality(rt_reflections, reflections_half, d);
				apply_raytrace(ctx->machine);
				ctx->settings_changed();
			} } };
	}

	std::vector<menu_item> game_menu_items() override
	{
		return build_game_menu_items(true, true);
	}

	std::vector<menu_item> cabinet_game_menu_items() override
	{
		return build_game_menu_items(false, true);
	}

	std::vector<menu_item> shared_game_menu_items() override
	{
		return build_game_menu_items(true, false);
	}

	bool sync_shared_settings(model1 &primary) override
	{
		bool changed = false;
		const int language = language_value(primary);
		if (language < 0)
			fprintf(stderr, "VR: cannot synchronize language before valid EEPROM settings are available\n");
		else changed = set_language(ctx->machine, language);
		for (const auto setting : {machine_setting::course_select, machine_setting::race_type}) {
			const int value = machine_setting_value(primary, setting);
			if (value < 0) {
				fprintf(stderr, "VR: cannot synchronize shared setting %zu before valid EEPROM settings are available\n",
					size_t(setting));
				continue;
			}
			changed = set_machine_setting(ctx->machine, setting, value) || changed;
		}
		if (changed) ctx->settings_changed();
		return changed;
	}

	void sync_local_game_data(std::span<game_host *const> games) override
	{
		if (games.size() < 2 || games.size() > 4) {
			fprintf(stderr, "VR: invalid local ranking player count\n");
			return;
		}
		std::array<rankings *, 4> ranks{};
		std::array<std::vector<uint8_t> *, 4> memories{};
		for (size_t i = 0; i < games.size(); ++i) {
			auto *player = dynamic_cast<host *>(games[i]);
			if (!player || !player->ctx) {
				fprintf(stderr, "VR: invalid local ranking player\n");
				return;
			}
			if (player->ctx->replay || !player->separate_rankings || !game::vr::in_attract_mode(player->ctx->machine)) return;
			player->prepare_rankings();
			player->ranking_data.capture(player->ctx->machine.nvram());
			ranks[i] = &player->ranking_data;
			memories[i] = &player->ctx->machine.nvram();
		}
		rankings::share(std::span(ranks).first(games.size()), std::span(memories).first(games.size()));
	}

private:
	std::vector<menu_item> build_game_menu_items(bool shared, bool cabinet)
	{
		if (shared && !language_before) {
			language_before = language_value(ctx->machine);
			language_choice = *language_before;
		}
		std::vector<menu_item> items;
		if (cabinet && !ctx->link_player && !all_courses().empty()) {
			// The time trial and its ghost at the top of the page (GitHub issue 5: as a value of the Cars row it was hard to find).
			if (has_room_for_cars(ctx->machine)) {
				items.push_back({ "Time trial",
					"On: you race alone, with no time limit. A line under TIME shows your best lap on this course, and after each "
					"lap the lap time and the gap to your best lap. The program keeps the best laps for each course, direction, "
					"weather and car in time_trial.txt in the data folder. Game > Best times shows them. A cup races with the "
					"other cars.",
					[this] { return std::string(time_trial ? "On" : "Off"); },
					[this](int) {
						if (cup_race_next()) {
							if (ctx->toast) ctx->toast("A championship runs: it races with the other cars to its end.");
							return;
						}
						time_trial = !time_trial;
						ctx->settings_changed();
						if (in_race() && ctx->toast) ctx->toast(time_trial ? "The time trial starts at the next race." : "The time trial stops at the next race.");
					} });
				menu_item ghost{ "Ghost car",
					"On: in a time trial, a ghost car drives your best flying lap (lap 2 or a later lap) with you, from the start "
					"of each lap. It has your car and your paint, and it does not touch your car. The program keeps it in the "
					"ghosts folder in the data folder, also when this row is Off.",
					[this] { return std::string(ghost_car ? "On" : "Off"); },
					[this](int) {
						ghost_car = !ghost_car;
						if (ctx) set_ghost_shown(ctx->machine, ghost_car);
						ctx->settings_changed();
					} };
				ghost.sub = true;
				items.push_back(std::move(ghost));
			}
			menu_item course{ "Course",
				"The course of your next race, from every course set you added. The game selects it for you on its course screen. Ask: you choose there with the wheel.",
				[this] {
					const auto list = all_courses();
					const bool known = std::any_of(list.begin(), list.end(), [&](const auto &e) { return e.first == course_name; });
					return course_name.empty() || !known ? std::string("Ask") : course_name;
				},
				[this](int d) {
					const auto list = all_courses();
					const auto at = std::find_if(list.begin(), list.end(), [&](const auto &e) { return e.first == course_name; });
					const int n = int(list.size()) + 1, i = at == list.end() ? 0 : int(at - list.begin()) + 1;
					const int next = ((i + d) % n + n) % n;
					course_name = next ? list[size_t(next - 1)].first : std::string();
					pending_pack = next && list[size_t(next - 1)].second != current_pack ? list[size_t(next - 1)].second : std::string();
					apply_course_choice();
					ctx->settings_changed();
				} };
			course.below = [this]() -> std::string {
				if (cup_race_next()) return "A championship runs: its cup gives the course of the next race.";
				if (pending_pack.empty()) return "";
				if (!ctx->switch_variant) return "In another course set: choose that set in Courses.";
				return std::string("The game starts again with ") + pack_words(pending_pack) + ", then this race.";
			};
			items.push_back(std::move(course));
			items.push_back({ "Direction",
				"Normal or Reverse for your next race. Ask: you choose on the COURSE DIRECTION screen.",
				[this] { return std::string(course_direction == 0 ? "Normal" : course_direction == 1 ? "Reverse" : "Ask"); },
				[this](int d) {
					course_direction = ((course_direction + 1 + d) % 3 + 3) % 3 - 1;
					apply_course_choice();
					ctx->settings_changed();
				} });
			if (!cars.empty())
				items.push_back({ "Car",
					"Your car. The F-1 is the arcade car. The other cars come from the PS2 disc and the Saturn disc. The Stock car and "
					"the Prototype 32X come from the 32X ROM, when that file is in your ROM folder. Each car has its own top speed, engine, "
					"grip and brakes. "
					"These values are first estimates.",
					[this] { return car_index() ? cars[size_t(car_index() - 1)] : std::string("F-1"); },
					[this](int d) {
						// (the project owner, 2026-11-30: a cup keeps the car that it started with, to its end or to its stop)
						if (cup_race_next()) {
							if (ctx->toast) ctx->toast("A championship runs: your car stays the same to its end.");
							return;
						}
						const int count = int(cars.size()) + 1;
						const int next = ((car_index() + d) % count + count) % count;
						car_name = next ? cars[size_t(next - 1)] : std::string();
						apply_car(true);
						ctx->settings_changed();
					} });
			if (!cars.empty())
				items.push_back({ "Other cars",
					"The cars of the other drivers. F-1: the arcade cars. Mixed: the PS2 cars, the Saturn cars and the arcade car in turn, "
					"with the speed of the arcade cars. Your car: each driver has your car, and drives at the top speed of your car.",
					[this] { return std::string(rival_cars == 1 ? "Mixed" : rival_cars == 2 ? "Your car" : "F-1"); },
					[this](int d) {
						rival_cars = ((rival_cars + (d < 0 ? -1 : 1)) % 3 + 3) % 3;
						apply_car(true);
						ctx->settings_changed();
					} });
			if (has_room_for_cars(ctx->machine)) {
				menu_item count{ "Cars",
					"How many cars race, with yours: 16 as in the arcade game, up to 40. A linked race always has 16 cars. "
					"A cup keeps the count that it started with. A first version: the cars after the 16th do not have correct "
					"models, lines and start places yet. With Time trial On you race alone.",
					[this] { return std::to_string(car_count); },
					[this](int d) {
						// (as the car: a cup keeps the count that it started with)
						if (cup_race_next()) {
							if (ctx->toast) ctx->toast("A championship runs: the count of cars stays the same to its end.");
							return;
						}
						car_count = std::clamp(car_count + (d < 0 ? -4 : 4), ARCADE_CARS, MOST_CARS);
						ctx->settings_changed();
						if (in_race() && ctx->toast) ctx->toast("The count of cars changes at the next race.");
					} };
				count.below = [this]() -> std::string {
					return time_trial && !cup_race_next() ? "Time trial is On: you race alone." : "";
				};
				items.push_back(std::move(count));
			}
			if (has_room_for_cars(ctx->machine))
				items.push_back({ "Best times", "Your best times of the time trial in this course set: for each course, direction, "
					"weather and car, the best lap and the best race for each count of laps.",
					{}, {}, [this] { ctx->push_page(best_times_page()); } });
			items.push_back({ "Transmission",
				"The gears of your car when the program answers the course screen for you: a course from this menu, or a race of a "
				"cup. Manual has 7 gears, and you change them with Shift Up and Shift Down. When you answer the course screen "
				"yourself, hold Start and press the accelerator for Manual, as in the arcade game.",
				[this] { return std::string(manual_gears ? "Manual" : "Automatic"); },
				[this](int) {
					manual_gears = !manual_gears;
					ctx->settings_changed();
				} });
			items.push_back({ "Race clock",
				"The time limit of your own race. For your car: the clock is slower for a car that is slower than the arcade F-1, "
				"by the share of its top speed. Arcade: the clock of the arcade game for each car. No time limit: the clock stands "
				"still, and the race ends at its last lap.",
				[this] { return std::string(race_clock == 1 ? "Arcade" : race_clock == 2 ? "No time limit" : "For your car"); },
				[this](int d) {
					race_clock = ((race_clock + d) % 3 + 3) % 3;
					ctx->settings_changed();
				} });
			items.push_back({ "Race length",
				"The laps of your own race. 5 is the length of the arcade game. A longer or shorter race has no time limit, "
				"because the time tables of the game are for 5 laps. A new length starts with the next race.",
				[this] { return std::to_string(race_laps) + (race_laps == 1 ? " lap" : " laps"); },
				[this](int d) {
					const auto at = std::find(LAP_CHOICES.begin(), LAP_CHOICES.end(), race_laps);
					const int n = int(LAP_CHOICES.size()), i = at == LAP_CHOICES.end() ? 1 : int(at - LAP_CHOICES.begin());
					race_laps = LAP_CHOICES[size_t(((i + d) % n + n) % n)];
					ctx->settings_changed();
				} });
			items.push_back({ "Standings",
				"In a race of one cabinet, five lines in place of the lap times: the leader with the race time, the car in front "
				"of you, you, the car behind and the last car, each with the gap to the leader. Your line also shows the gap to "
				"the car in front. The names come from the ranking table of the game the first time (and a list of the program for "
				"the drivers after it), and then stay in settings.ini "
				"(driver_names = ABC,DEF,...), where you can change them. The RELODY and Championship pages use the same names.",
				[this] { return std::string(standings_on ? "On" : "Off"); },
				[this](int) {
					standings_on = !standings_on;
					ctx->settings_changed();
				} });
			items.push_back({ "Weather",
				"Dry or Rain for your next race. A race in the rain saves no best time. Ask: you choose on the COURSE WEATHER screen.",
				[this] { return std::string(course_weather == 0 ? "Dry" : course_weather == 1 ? "Rain" : "Ask"); },
				[this](int d) {
					course_weather = ((course_weather + 1 + d) % 3 + 3) % 3 - 1;
					apply_course_choice();
					ctx->settings_changed();
				} });
			items.push_back({ "Time of day",
				"The light of your next race: Day (the game's own colours), Dawn, Morning, Afternoon, Twilight or Night. It changes the "
				"colours of the sky and the 3D, not the HUD, and not the race. A cup race takes the time of the cup. At Night the "
				"lamps light the road only with Display > Quality > Ray tracing at Half or Full.",
				[this] { return std::string(time_of_day_name(course_time)); },
				[this](int d) {
					course_time = ((course_time + d) % TIMES_OF_DAY + TIMES_OF_DAY) % TIMES_OF_DAY;
					apply_time_of_day();
					ctx->settings_changed();
				} });
			// The championship (docs/ROADMAP.md, M8), in each course set (modes_open).
			if (modes_open() && !cups(courses).empty())
				items.push_back({ "Championship", "A cup is a list of courses. Each race gives points to the drivers by their places. "
					"The cup continues when you start the program again.",
					[this] { return cup_summary(); }, {}, [this] { ctx->push_page(championship_page()); } });
			// RELODY (docs/ROADMAP.md, M9), in each course set too.
			if (modes_open())
				items.push_back({ "RELODY", "Racers Like Or Dislike You. The other drivers get an opinion of you from how you race them: a clean "
					"pass and a fair fight make friends, a hit makes enemies. A hostile driver defends and attacks harder. A friendly driver lets you pass. "
					"The top 7 of a race always defend hard. After each race, each driver goes part of the way back to its own temper.",
					[this] { return std::string(relody_on ? "On" : "Off"); }, {}, [this] { ctx->push_page(relody_page()); } });
		}
		if (shared) items.push_back({ "Language", "The game's own text for all players and the Live Monitor: Japanese or English. Changing it restarts the game when the menu closes.",
			[this] {
				return std::string(language_choice < 0 ? "-" : language_choice ? "English" : "Japanese");
			},
			[this](int d) {
				if (language_choice < 0) {
					fprintf(stderr, "VR: cannot change language before the game initializes its EEPROM settings\n");
					return;
				}
				language_choice = ((language_choice + d) % 2 + 2) % 2;
			} });
		if (!machine_before) {
			std::array<int, 4> values;
			for (size_t i = 0; i < values.size(); i++)
				values[i] = machine_setting_value(ctx->machine, machine_setting(i));
			machine_before = values;
			machine_choices = values;
		}
		static const std::array<const char *, 4> names{ "Car color", "Race type", "Course select", "Difficulty" };
		static const std::array<const char *, 4> help{
			"Your car's color in a race, including standalone play. Demo cars keep their arcade colors. Changing it restarts the game when the menu closes.",
			"The arcade's Normal race or 20-lap Grand Prix for all players, including solo play. "
			"Changing it restarts the game when the menu closes.",
			"Majority vote: you choose the course before each race (linked cabinets take the most votes). A course here is raced every time, "
			"skipping the course choice for the gears only. Changing it restarts the game when the menu closes.",
			"How fast the arcade's automatic difficulty rises: the more the game is played, the less starting time races get, from 65 seconds down to "
			"55 (Easy) or 50, sooner on harder settings. Changing it restarts the game when the menu closes."
		};
		static const std::array<std::vector<const char *>, 4> choices{ {
			{ "Red", "Blue", "Yellow", "Green", "Black", "Pink", "Sky blue", "Orange" },
			{ "Normal", "Grand Prix" },
			{ "Majority vote", "Beginner", "Medium", "Expert" },
			{ "Easy", "Normal", "Hard", "Hardest" }
		} };
		for (size_t i = 0; i < names.size(); i++)
			if ((i == size_t(machine_setting::course_select) || i == size_t(machine_setting::race_type)) ? shared : cabinet)
				items.push_back({ names[i], help[i],
				[this, i] {
					const int value = machine_choices[i];
					return std::string(value < 0 ? "-" : choices[i][value]);
				},
				[this, i](int d) {
					auto &value = machine_choices[i];
					if (value < 0) {
						fprintf(stderr, "VR: cannot change %s before valid EEPROM settings are available\n", names[i]);
						return;
					}
					const int count = int(choices[i].size());
					value = ((value + d) % count + count) % count;
				} });
		return items;
	}

public:
	void keep_arcade_settings() override
	{
		apply_settings();
		const int now = coin_setting(ctx->machine);
		if (!ctx->pc_mode && now >= 0 && now != arcade_coin) {
			arcade_coin = now;
			ctx->settings_changed();
		}
	}

	bool has_play_style() const override { return true; }
	bool has_reset_game_menu() const override { return false; }

	const char *picture_shape_help() const override
	{
		return "Wide shapes widen the view without stretching the HUD; off-center HUD elements follow the screen edges. ";
	}

	void before_frame() override
	{
		championship_frame();
		level_screen.frame(ctx->machine);
		keep_inside_walls(ctx->machine);
		// after a change of pack from the Course row: Start, once, when the game shows its demo
		if (autostart_pending && ctx->pc_mode && !ctx->link_player && game::vr::in_attract_mode(ctx->machine) && ctx->machine.frame_number() > 240) {
			autostart_pending = false;
			autostart_press = 8;
			ctx->settings_changed();   // (the one-time key leaves settings.ini with the next save)
		}
		if (manual_gears && !ctx->link_player && chooser.current() == course_chooser::screen::course && chooser.accelerator() >= 0)
			ctx->machine.m_inputs[0] &= uint8_t(~0x10);   // Start, held while the program answers the course screen
		if (autostart_press > 0) {
			ctx->machine.m_inputs[0] &= uint8_t(~0x10);   // Start
			autostart_press--;
		}
		bool pressed = false, rear = false;
		for (int port : { 1, 2 }) {
			pressed |= !(ctx->machine.m_inputs[port] & CAMERA_CYCLE_INPUT);
			rear |= !(ctx->machine.m_inputs[port] & CAMERA_REAR_INPUT);
			ctx->machine.m_inputs[port] |= CAMERA_CYCLE_INPUT | CAMERA_REAR_INPUT;
		}
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		// (testing: VR_TEST_CAMERA_PRESSES=N presses the camera button N times at the start of a race)
		static const int test_presses = getenv("VR_TEST_CAMERA_PRESSES") ? atoi(getenv("VR_TEST_CAMERA_PRESSES")) : 0;
		if (test_presses > 0) {
			static int race_frames = 0;
			race_frames = phase == 0x14 ? race_frames + 1 : 0;
			for (int k = 0; k < test_presses; k++) pressed |= race_frames >= 30 + 40 * k && race_frames < 34 + 40 * k;
		}
		ctx->machine.set_rear_view(rear && (phase == 0x12 || phase == 0x14) && ctx->link_player != 3);
		cameras.update(ctx->machine, pressed);
		capture_race_start();
	}

	void after_frame() override
	{
		if (ctx && !ctx->replay && ctx->machine.past_boot()) {
			if (ctx->machine.nvram()[0xdf00] == 0xff) ranking_data.forget_shared();
			prepare_rankings();
			ranking_data.capture(ctx->machine.nvram());
		}
		finish_recorded_frame();
		// 0x13 is a brief transition between the grid countdown and racing.
		const uint8_t phase = ctx ? ctx->machine.work_ram()[0x1138] : 0;
		if (!ctx || ctx->link_player != 0 || phase < 0x12 || phase > 0x14) {
			race_snapshot.reset();
			race_gameplay.reset();
		}
	}

	void capture_race_start()
	{
		const uint8_t phase = ctx ? ctx->machine.work_ram()[0x1138] : 0;
		if (!ctx || ctx->link_player != 0 || phase < 0x12 || phase > 0x14) {
			race_snapshot.reset();
			race_gameplay.reset();
			return;
		}
		if (phase != 0x12 || race_snapshot) return;
		auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
		model1::simulation_state snapshot;
		if (state && ctx->machine.save_simulation_state(snapshot, true)) {
			race_snapshot.emplace(std::move(snapshot));
			race_gameplay = *state;
		}
	}

	bool supports_quick_restart_race() const override { return true; }

	bool quick_restart_race() override
	{
		if (!ctx || ctx->link_player != 0 || !race_snapshot || !race_gameplay)
			return false;
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		if (phase < 0x12 || phase > 0x14) return false;
		auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
		if (!state || !ctx->machine.load_simulation_state(*race_snapshot, true)) return false;
		clear_recording();
		const bool current_extended = state->extended_draw_distance;
		const bool current_lod = state->lod;
		const bool current_rivals = state->player_model_rivals;
		const bool current_standalone_color = state->standalone_car_color;
		*state = *race_gameplay;
		state->extended_draw_distance = current_extended;
		state->lod = current_lod;
		state->player_model_rivals = current_rivals;
		state->standalone_car_color = current_standalone_color;
		menu_wheel = {};
		steering_frame.reset();
		cameras = {};
		ctx->machine.set_rear_view(false);
		if (ctx->restart_cpu_runtime) ctx->restart_cpu_runtime();
		ctx->machine.smooth_cut();
		return true;
	}

	bool can_join_local_cabinet() const override
	{
		return game::vr::in_attract_mode(ctx->machine) || in_course_selection(ctx->machine);
	}

	void before_boot() override
	{
		apply_cabinet_role();
		prepare_rankings();
	}

	bool before_restart() override
	{
		prepare_rankings();
		return false;
	}

	bool booted() override
	{
		prepare_rankings();
		if (ctx && !ctx->replay && ctx->machine.past_boot())
			ranking_data.capture(ctx->machine.nvram());
		if (!recording_complete) clear_recording();
		race_snapshot.reset();
		race_gameplay.reset();
		menu_wheel = {};
		steering_frame.reset();
		language_before.reset();
		machine_before.reset();
		const bool monitor_changed = set_monitor_type(ctx->machine, 0);
		const bool link_changed = apply_cabinet_role();
		bool color_changed = false;
		if (default_blue_pending && machine_setting_value(ctx->machine, machine_setting::car_color) >= 0) {
			color_changed = set_machine_setting(ctx->machine, machine_setting::car_color, 1);
			default_blue_pending = false;
			if (color_changed) ctx->settings_changed();
		}
		const bool machine_changed = monitor_changed || link_changed || color_changed ||
			(!ctx->replay && ctx->machine.past_boot() && ranking_data.pending());
		const int now = coin_setting(ctx->machine);
		if (now < 0) return machine_changed;
		if (ctx->pc_mode) {
			if (now != FREE_PLAY && now != arcade_coin) {
				arcade_coin = now;
				ctx->settings_changed();
			}
			return set_coin_setting(ctx->machine, FREE_PLAY) || machine_changed;
		}
		return set_coin_setting(ctx->machine, arcade_coin >= 0 ? arcade_coin : now == FREE_PLAY ? 0 : now) || machine_changed;
	}

	restart menu_closed() override
	{
		// a course of another pack: the program saves and starts again with that pack, and the
		// next start presses Start by itself (course_autostart)
		if (!pending_pack.empty() && ctx->switch_variant) {
			const std::string pack = pending_pack;
			pending_pack.clear();
			autostart = true;
			ctx->settings_changed();
			ctx->switch_variant(pack);
			return restart::none;
		}
		const bool settings_restart = apply_settings();
		if (cup_start_pending) {
			// The next race of the cup: Start, when the game shows its demo. A game in another state starts again first.
			cup_start_pending = false;
			autostart_pending = true;
			if (!game::vr::in_attract_mode(ctx->machine)) return restart::game;
		}
		return settings_restart ? restart::game : restart::none;
	}

private:
	void clear_recording()
	{
		recorder.reset();
		recording_complete = false;
		recording_failed = false;
		recording_frozen = false;
		recording_error.clear();
		recording_phase = 0xff;
	}

	void fail_recording(std::string error)
	{
		recorder.reset();
		recording_complete = false;
		recording_failed = true;
		recording_error = std::move(error);
		fprintf(stderr, "VR replay: %s\n", recording_error.c_str());
	}

	std::function<bool(model1 &)> capture_replay_checkpoint()
	{
		auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
		auto snapshot = std::make_shared<model1::simulation_state>();
		if (!state || !ctx->machine.save_simulation_state(*snapshot, true)) return {};
		auto gameplay = std::make_shared<gameplay_state>(*state);
		return [snapshot, gameplay](model1 &machine) {
			auto target = std::dynamic_pointer_cast<gameplay_state>(machine.game_state());
			if (snapshot->link && !machine.link())
				machine.enable_link({}, snapshot->link_external_clock, snapshot->link_single_racer);
			if (!target || !machine.load_simulation_state(*snapshot, true)) return false;
			*target = *gameplay;
			return true;
		};
	}

	void begin_race_record_frame() override
	{
		if (!ctx || !ctx->race_replay_enabled) return;
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		const bool race_start = phase == 0x12 && recording_phase != 0x12;
		recording_phase = phase;
		if (race_start && (!recorder || recording_complete || recording_failed || recording_frozen)) {
			clear_recording();
			recording_phase = phase;
		}
		if (phase == 0x12 && !recorder && !recording_failed) {
			// Phase 12 begins before the first race display list has been submitted.
			if (!ctx->machine.replay_scene_ready()) return;
			try {
				std::function<bool(model1 &)> restore;
				if (ctx->race_replay_verify_simulation) {
					restore = capture_replay_checkpoint();
					if (!restore) {
						fail_recording("Could not capture the race replay checkpoint.");
						return;
					}
				}
				recorder = std::make_unique<race_replay::race_recorder>(
					ctx->machine, race_replay::race_recording::MAX_BYTES,
					ctx->race_replay_verify_simulation ? race_replay::recording_mode::scenes_and_simulation :
						race_replay::recording_mode::scenes);
				recording_error = recorder->start();
				if (recording_error.empty() && restore) recorder->set_restore(std::move(restore));
			} catch (const std::bad_alloc &) {
				fail_recording("Could not allocate the race replay recording.");
				return;
			}
			if (!recording_error.empty()) {
				fail_recording(std::move(recording_error));
				return;
			}
		}
		if (!recorder || recording_complete || recording_failed || recording_frozen) return;
		recording_error = recorder->begin_frame();
		if (!recording_error.empty()) {
			fail_recording(std::move(recording_error));
		}
	}

	void finish_recorded_frame()
	{
		if (!recorder || recording_failed || recording_frozen) return;
		if (recording_complete) {
			if (ctx->machine.work_ram()[0x1138] == 0x12 && recording_phase != 0x12)
				clear_recording();
			return;
		}
		if (ctx->machine.recorded_scene_has_model(0x100ede)) {
			recording_error = recorder->stop_before_frame();
			if (!recording_error.empty()) {
				fail_recording(std::move(recording_error));
				return;
			}
			recording_complete = true;
			return;
		}
		recording_error = recorder->end_frame();
		if (!recording_error.empty()) {
			fail_recording(std::move(recording_error));
			return;
		}
		if (recorder->checkpoint_due()) {
			try {
				auto restore = capture_replay_checkpoint();
				if (!restore) {
					fail_recording("Could not capture the race replay checkpoint.");
					return;
				}
				recorder->add_checkpoint(std::move(restore));
			} catch (const std::bad_alloc &) {
				fail_recording("Could not allocate the race replay checkpoint.");
				return;
			}
		}
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		if (phase == 0x03 || phase == 0x07 || phase == 0x10) {
			clear_recording();
		}
	}

	std::shared_ptr<const race_replay::race_recording> race_recording(bool completed) const override
	{
		if (!recorder || recording_failed || (completed && !recording_complete) ||
			(!completed && recording_complete) || recorder->data().frames.empty()) return {};
		return recorder->share();
	}

	void freeze_race_recording() override
	{
		if (!recorder || recording_complete || recording_failed || recording_frozen) return;
		recorder->stop();
		recording_frozen = true;
	}

	void resume_race_recording() override
	{
		if (!recording_frozen || !recorder || recording_failed || recording_complete) return;
		recording_error = recorder->resume();
		if (!recording_error.empty()) {
			fail_recording(std::move(recording_error));
			return;
		}
		recording_frozen = false;
	}

	bool restore_race_recording(model1 &machine) const override
	{
		return recorder && recorder->data().restore && recorder->data().restore(machine);
	}

	const std::string &race_recording_error() const override { return recording_error; }

	menu_steering menu_wheel;
	int pack_total = 0;   // the menu entries of the pack's set, with its hidden entries (0: the arcade set)
	std::optional<uint64_t> steering_frame;
	bool apply_cabinet_role()
	{
		auto &machine = ctx->machine;
		if (ctx->link_player == 0) {
			const int race = machine_setting_value(machine, machine_setting::race_type);
			if (race < 0) return false;
			if (race == 1) {
				if (!machine.link()) machine.enable_link({}, false, true);
				return set_link_player(machine, 1);
			}
			if (machine.link_single_racer()) machine.disable_link();
			return set_standalone(machine);
		}
		if (machine.link_single_racer()) machine.disable_link();
		return ctx->standalone_cabinet ? set_standalone(machine) :
			ctx->link_player == 3 ? set_live_monitor(machine) :
			set_link_player(machine, ctx->link_player);
	}

	bool apply_settings()
	{
		bool changed = apply_language();
		if (machine_before) {
			for (size_t i = 0; i < machine_choices.size(); i++) {
				if (machine_choices[i] == (*machine_before)[i]) continue;
				if (set_machine_setting(ctx->machine, machine_setting(i), machine_choices[i])) {
					changed = true;
					ctx->settings_changed();
				} else fprintf(stderr, "VR: could not apply machine setting %zu to EEPROM\n", i);
			}
			machine_before.reset();
		}
		if (changed) apply_cabinet_role();
		return changed;
	}

	void prepare_rankings()
	{
		if (!ctx || ctx->replay || !separate_rankings) return;
		const int race = machine_setting_value(ctx->machine, machine_setting::race_type);
		if (race >= 0) ranking_data.prepare(ctx->machine.nvram(), race);
	}

	bool apply_language()
	{
		const bool changed = language_before && *language_before != language_choice;
		language_before.reset();
		if (!changed) return false;
		if (!set_language(ctx->machine, language_choice)) {
			fprintf(stderr, "VR: could not apply language to the game's EEPROM settings\n");
			return false;
		}
		ctx->settings_changed();
		return true;
	}

	void apply_raytrace(model1 &machine) const
	{
		machine.set_raytrace_shadows_half(shadows_half);
		machine.set_raytrace_reflections_half(reflections_half);
		if (rt_shadows) machine.set_raytrace_shadows(*rt_shadows);
		if (rt_reflections) machine.set_raytrace_reflections(*rt_reflections);
	}

	host_context *ctx = nullptr;
	rankings ranking_data;
	// vr-complete: the two tables (Normal and Grand Prix) only with the arcade's courses. A course set keeps one table for
	// each course, as before. Without this, its rankings stayed "pending" and a second player could not join.
	bool separate_rankings = false;
	bool extended = true;
	bool lod = false;
	// The course, direction and weather chosen in the menu (docs/ROADMAP.md, M3). The course is kept
	// by its name: the packs' wheels differ. Empty or -1: asked on the game's own screen.
	std::vector<std::string> courses;      // this set's courses (empty: the arcade's own set)
	std::string course_name;
	int course_direction = -1, course_weather = -1;
	int course_time = DAY;                 // the Time of day row (time_of_day.h)
	std::vector<std::string> cars;   // the pack's cars for the player (pack_cars); the menu's Car row
	std::string car_name;            // the chosen one's name; empty: the arcade car
	int car_index() const
	{
		const auto it = std::find(cars.begin(), cars.end(), car_name);
		return it == cars.end() ? 0 : int(it - cars.begin()) + 1;
	}
	int rival_cars = 0;              // the menu's Other cars row: 0 F-1, 1 mixed, 2 the player's car (gameplay_state::rival_cars)
	// The menu's Transmission row (report 2.1 of the project owner, docs/ROADMAP.md). The arcade game takes the manual
	// transmission when Start is held at the press of the accelerator on the course screen. When the program answers that
	// screen (a course from the menu, a race of a cup), the player has no time for it: the program holds Start for them.
	bool manual_gears = false;
	// The menu's Race clock and Race length rows (reports 5, 9 and 11 of the project owner, docs/ROADMAP.md).
	int race_clock = 0;                     // 0 for the car, 1 the arcade's, 2 no time limit (gameplay_state::race_clock)
	int race_laps = 5;
	int car_count = ARCADE_CARS;     // the menu's Cars row (docs/STUDY-MORE-CARS.md, step 2): the cars of a race of one cabinet
	// The menu's Time trial row (docs/ROADMAP.md, "A time trial"; a value of the Cars row before GitHub issue 5): the player
	// races alone (gameplay_state::time_trial).
	// The best times are in <data folder>/time_trial.txt, a line for each: "lap <key> = <frames>" or "race <laps> <key> =
	// <frames>", with the frames of the game's clock (64 a second). The key is the set, the course, the direction, the weather
	// and the car, with '|' between them.
	bool time_trial = false;
	bool ghost_car = true;           // the menu's Ghost car row (GitHub issue 5): the ghost of the time trial is shown
	std::map<std::string, int> trial_records;
	bool trial_records_read = false;
	std::string trial_key;          // the key of the time trial race now (empty: none)
	race_standings::trial_times trial_saved;   // the times of this race that time_trial.txt has
	static constexpr std::array<int, 6> LAP_CHOICES{ 3, 5, 8, 10, 15, 20 };
	// The menu's Standings row and the setting driver_names (report 7 of the project owner, docs/STUDY-4B.md). The names
	// of three letters of the drivers 1 to 15 (championship.h numbers). The first time, the program takes them from the
	// ranking table of the game and writes them to settings.ini, so each driver keeps its name: the ranking table changes
	// when the player enters a name after a good time. The list in the race, the cup table, the RELODY notes and the menu
	// pages all use these names.
	bool standings_on = true;
	std::vector<std::string> driver_names;
	// (39 names since 2026-12-05, for a race of 40 cars: a list of 15 names from before gets 24 more)
	bool roster_complete() const { return driver_names.size() >= size_t(MOST_CARS - 1); }
	void fill_roster()
	{
		if (roster_complete() || ctx->machine.frame_number() < 600 || ctx->machine.frame_number() % 600) return;
		if (driver_name_list(ctx->machine, driver_names, false).size() < size_t(ARCADE_CARS - 1)) return;   // (the game's ranking table is not ready yet)
		const auto names = short_driver_names(ctx->machine, driver_names);
		driver_names.assign(names.begin() + 1, names.end());
		std::string text;
		for (const auto &name : driver_names) text += (text.empty() ? "" : ",") + name;
		fprintf(stderr, "driver names: %s (kept in settings.ini)\n", text.c_str());
		if (ctx->settings_changed) ctx->settings_changed();   // (a test host has no settings.ini)
	}
	// The name of a driver for the menu pages and the notes: "YOU", or the name of three letters.
	std::string roster_name(int driver) const
	{
		if (driver == 0) return "YOU";
		if (driver >= 1 && size_t(driver - 1) < driver_names.size()) return driver_names[size_t(driver - 1)];
		// (a driver after the roster, before the roster has 39 names: the name of driver_name_list)
		if (ctx && driver < MOST_CARS) {
			const std::string name = short_driver_names(ctx->machine, driver_names)[size_t(driver)];
			if (!name.empty() && name[0] != '#') return name;
		}
		return driver_name(driver);
	}
	// The drivers of the races now: the cup's count while a cup has a race to come, else the Cars row (16 in a set with no
	// room for more).
	int race_drivers() const
	{
		if (cup_race_next()) return cup_state.drivers;
		return ctx && has_room_for_cars(ctx->machine) ? car_count : ARCADE_CARS;
	}
	// A race keeps the cars that it started with (report 1 of the project owner, docs/ROADMAP.md): the game loads the
	// models of a car with the course, and the handling of a new car in the middle of a race is a new car under the
	// player. From the load of the course (phase 11) to the results (phase 1D) a new choice waits for the next race.
	bool car_pending = false;
	bool in_race() const
	{
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		return ctx->machine.past_boot() && !in_test_menu(ctx->machine) && phase >= 0x11 && phase <= 0x1d;
	}
	void apply_car(bool from_menu = false)
	{
		if (!ctx) return;
		if (in_race()) {
			if (from_menu && !car_pending && ctx->toast) ctx->toast("The cars change at the next race.");
			car_pending = true;
			return;
		}
		car_pending = false;
		set_car(ctx->machine, car_index());
		set_rival_cars(ctx->machine, rival_cars);
	}
	course_chooser chooser;
	course_levels level_screen;
	// One course list for every built pack (docs/ROADMAP.md, M6a). A course of another pack makes
	// the program start again with that pack when the menu closes, and then start the race itself.
	std::string current_pack;                                                    // "arcade", or this run's pack
	// The championship and RELODY are open in each course set, the arcade set too (his word of 2026-12-01: "it makes no
	// sense to have it locked behind the user loading the discs"; before, only the pack with all courses had them).
	bool modes_open() const { return true; }
	std::vector<std::pair<std::string, std::vector<std::string>>> catalog;       // every built pack and its courses
	std::string pending_pack;              // the pack the chosen course needs (empty: this run's)
	bool autostart = false;                // saved for the next start: press Start once the game shows its demo
	bool autostart_pending = false;
	int autostart_press = 0;
	// (course, its pack): this run's courses first, then the ones only another pack has
	std::vector<std::pair<std::string, std::string>> all_courses() const
	{
		std::vector<std::pair<std::string, std::string>> list;
		for (const std::string &name : courses) list.push_back({ name, current_pack });
		for (const auto &[pack, names] : catalog) {
			if (pack == current_pack) continue;
			for (const std::string &name : names)
				if (std::none_of(list.begin(), list.end(), [&](const auto &e) { return e.first == name; })) list.push_back({ name, pack });
		}
		return list;
	}
	static const char *pack_words(const std::string &pack)
	{
		return pack == "unified" ? "the Arcade, Saturn, PS2 and 32X set" : pack == "saturn" ? "the Saturn courses" : pack == "ps2" ? "the PS2 courses" :
			pack == "arcade32x" ? "the Arcade and 32X set" : pack == "custom" ? "the custom tracks" :
			pack == "circuits" ? "the real circuits" : "the arcade courses";
	}
	void apply_course_choice()
	{
		course_choice choice;
		const auto at = std::find(courses.begin(), courses.end(), course_name);
		choice.course = at == courses.end() ? -1 : int(at - courses.begin());
		choice.direction = course_direction;
		choice.weather = course_weather;
		if (const auto next = cup_race_next()) {   // a championship: the cup's next course, normal, with the cup's weather
			const auto cup_at = std::find(courses.begin(), courses.end(), *next);
			if (cup_at != courses.end()) choice = { int(cup_at - courses.begin()), 0, cup_state.rain(cup_state.race) ? 1 : 0 };
		}
		chooser.set(choice, int(courses.size()));
		apply_time_of_day();
	}
	// The time of day of the next race (time_of_day.h): the cup's for a cup race, else the Time of day row.
	// VR_TIME_OF_DAY=dawn (and so on) sets it for a test.
	void apply_time_of_day()
	{
		if (!ctx) return;
		int t = course_time;
		if (cup_race_next()) t = cup_state.time_of_day(cup_state.race);
		if (const char *e = std::getenv("VR_TIME_OF_DAY"); e && time_of_day_from(e) >= 0) t = time_of_day_from(e);
		ctx->machine.set_colour_grade(time_of_day_grade(t));
	}

	// The championship (docs/ROADMAP.md, M8; championship.h has the rules).
	championship cup_state;
	race_watcher cup_watcher;
	int cup_choice = 0;                    // the cup that the page offers
	bool cup_start_pending = false;        // the menu's "Start": when the menu closes, the next race starts
	bool cup_random_weather = true;        // the cup page's Weather row, for the next cup that starts
	bool cup_random_time = false;          // the cup page's Time of day row: Random, or each race at Day
	std::optional<cup> running_cup() const
	{
		if (!cup_state.running()) return std::nullopt;
		for (const cup &c : cups(courses))
			if (c.name == cup_state.cup) return c;
		return std::nullopt;
	}
	// The course of the cup's next race; none when no cup runs here or the cup is complete.
	std::optional<std::string> cup_race_next() const
	{
		if (!modes_open()) return std::nullopt;
		const auto c = running_cup();
		if (!c || cup_state.race >= int(c->courses.size())) return std::nullopt;
		return c->courses[size_t(cup_state.race)];
	}
	static std::string place_words(int place)
	{
		const int last = place % 10, tens = place % 100;
		return std::to_string(place) + (tens >= 11 && tens <= 13 ? "th" : last == 1 ? "st" : last == 2 ? "nd" : last == 3 ? "rd" : "th");
	}
	static std::string points_words(int points) { return std::to_string(points) + (points == 1 ? " point" : " points"); }
	std::string cup_summary() const
	{
		const auto c = running_cup();
		if (!c) return "Off";
		if (cup_state.race >= int(c->courses.size())) return c->name + ": complete, you are " + place_words(cup_state.player_rank());
		return c->name + ": race " + std::to_string(cup_state.race + 1) + " of " + std::to_string(c->courses.size());
	}
	// The time trial (docs/ROADMAP.md, "A time trial"): on the grid the race gets the best times of its key, and each new best
	// time goes into time_trial.txt at once.
	std::string trial_file() const { return (std::filesystem::path(ctx->data_dir) / "time_trial.txt").string(); }
	void read_trial_records()
	{
		trial_records_read = true;
		trial_records.clear();
		FILE *f = fopen(trial_file().c_str(), "r");
		if (!f) return;
		char line[512];
		while (fgets(line, sizeof line, f)) {
			std::string text(line);
			while (!text.empty() && (text.back() == '\n' || text.back() == '\r')) text.pop_back();
			const size_t eq = text.rfind(" = ");
			if (eq == std::string::npos || text.empty() || text[0] == '#') continue;
			const int frames = atoi(text.c_str() + eq + 3);
			if (frames > 0) trial_records[text.substr(0, eq)] = frames;
		}
		fclose(f);
	}
	void write_trial_records()
	{
		const std::string path = trial_file(), temporary = path + ".new";
		FILE *f = fopen(temporary.c_str(), "w");
		if (!f) { fprintf(stderr, "time trial: cannot write %s\n", temporary.c_str()); return; }
		fprintf(f, "# The best times of the time trial (vr-complete). Frames of the game's clock: 64 a second.\n");
		for (const auto &[key, frames] : trial_records) fprintf(f, "%s = %d\n", key.c_str(), frames);
		const bool ok = fclose(f) == 0;
		std::error_code ec;
		if (ok) std::filesystem::rename(temporary, path, ec);
		if (!ok || ec) fprintf(stderr, "time trial: cannot write %s\n", path.c_str());
	}
	// The Best times page (time trial part 2): the times of time_trial.txt for the course set now. A heading for each course,
	// in the order of the course list, then a row for each direction, weather and car: the best lap, and the best race for
	// each count of laps.
	static std::string race_time(int frames)   // as race_standings::format_lap, with no limit on the minutes
	{
		const int hundredths = std::max(0, frames) * 100 / race_standings::FRAMES_PER_SECOND;
		char text[24];
		snprintf(text, sizeof text, "%d'%02d.%02d", hundredths / 6000, hundredths / 100 % 60, hundredths % 100);
		return text;
	}
	menu_page best_times_page()
	{
		read_trial_records();   // (each time: another program may have changed the file, and the times of this run are in it)
		menu_page page{ "Best times", "", {} };
		struct times { int lap = -1; std::map<int, int> race; };   // (race: by the count of laps)
		std::map<std::string, std::map<std::string, times>> by_course;   // course -> "direction|weather|car" -> times
		for (const auto &[key, frames] : trial_records) {
			// "lap <set>|<course>|<direction>|<weather>|<car>" or "race <laps> <set>|..."
			const bool lap = key.rfind("lap ", 0) == 0;
			int laps = 0;
			size_t at = 0;
			if (lap) at = 4;
			else if (key.rfind("race ", 0) == 0) {
				const size_t space = key.find(' ', 5);
				if (space == std::string::npos) continue;
				laps = atoi(key.c_str() + 5);
				at = space + 1;
			} else continue;
			std::vector<std::string> part;
			for (size_t from = at;;) {
				const size_t bar = key.find('|', from);
				part.push_back(key.substr(from, bar == std::string::npos ? std::string::npos : bar - from));
				if (bar == std::string::npos) break;
				from = bar + 1;
			}
			if (part.size() != 5 || part[0] != current_pack) continue;
			times &t = by_course[part[1]][part[2] + "|" + part[3] + "|" + part[4]];
			if (lap) t.lap = frames;
			else if (laps > 0) t.race[laps] = frames;
		}
		std::vector<std::string> order(courses.begin(), courses.end());
		for (const auto &[course, rows] : by_course)
			if (std::find(order.begin(), order.end(), course) == order.end()) order.push_back(course);
		for (const std::string &course : order) {
			const auto found = by_course.find(course);
			if (found == by_course.end()) continue;
			menu_item heading{ course, "", {}, {} };
			heading.info = true;
			heading.heading = true;
			page.items.push_back(std::move(heading));
			for (const auto &[what, t] : found->second) {
				const size_t a = what.find('|'), b = what.find('|', a + 1);
				std::string direction = what.substr(0, a), weather = what.substr(a + 1, b - a - 1);
				direction[0] = char(toupper(direction[0]));
				// The row shows the best lap. Its help line gives the best race for each count of laps. A row is selectable (it
				// has no action), so a pad can scroll a long list.
				std::string races;
				for (const auto &[laps, frames] : t.race)
					races += (races.empty() ? "" : ", ") + std::to_string(laps) + (laps == 1 ? " lap: " : " laps: ") + race_time(frames);
				const std::string value = t.lap > 0 ? race_standings::format_lap(t.lap) : "-";
				const std::string help = "Best lap: " + (t.lap > 0 ? race_standings::format_lap(t.lap) : std::string("none")) +
					". Best race: " + (races.empty() ? std::string("none (no race to its end)") : races) + ".";
				menu_item row{ direction + ", " + weather + ", " + what.substr(b + 1), help, [value] { return value; }, {} };
				row.sub = true;
				page.items.push_back(std::move(row));
			}
		}
		if (page.items.empty()) {
			menu_item none{ "No time yet. Set Game > Time trial to On, then race.", "", {}, {} };
			none.info = true;
			page.items.push_back(std::move(none));
		}
		page.items.push_back(ctx->back_item());
		return page;
	}
	void time_trial_frame()
	{
		auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
		if (!state) return;
		model1 &m = ctx->machine;
		const uint8_t phase = m.work_ram()[0x1138];
		if (phase == 0x12 && state->time_trial_race) {   // (the grid: the race's key and its best times)
			if (!trial_records_read) read_trial_records();
			const int entry = m.read8(0x501940);
			const std::string course = entry < int(courses.size()) ? courses[size_t(entry)] : "COURSE " + std::to_string(entry);
			const std::string car = car_name.empty() ? "F-1" : car_name;
			// (the builder's direction flag 502294 and weather byte 502296: extended/vrtools/arcade/course.py, weather/)
			const std::string key = current_pack + "|" + course + "|" + (m.read8(0x502294) ? "reverse" : "normal") + "|" +
				(m.read8(0x502296) == 1 ? "rain" : "dry") + "|" + car;
			if (key != trial_key) {
				trial_key = key;
				set_ghost(m, read_ghost(key));
				const auto lap = trial_records.find("lap " + key);
				const auto race = trial_records.find("race " + std::to_string(race_laps) + " " + key);
				trial_saved.lap = lap != trial_records.end() ? lap->second : -1;
				trial_saved.race = race != trial_records.end() ? race->second : -1;
				fprintf(stderr, "time trial: %s, best lap %d frames, best race of %d laps %d frames\n", key.c_str(), trial_saved.lap,
					race_laps, trial_saved.race);
			}
			state->standings.trial_best = trial_saved;
			return;
		}
		if (!state->time_trial_race) { if (phase != 0x14 && phase != 0x19) trial_key.clear(); return; }
		if (trial_key.empty()) return;
		const auto now = state->standings.trial_now;
		bool changed = false;
		if (now.lap > 0 && (trial_saved.lap < 0 || now.lap < trial_saved.lap)) {
			trial_saved.lap = now.lap;
			trial_records["lap " + trial_key] = now.lap;
			changed = true;
		}
		if (now.race > 0 && (trial_saved.race < 0 || now.race < trial_saved.race)) {
			trial_saved.race = now.race;
			trial_records["race " + std::to_string(race_laps) + " " + trial_key] = now.race;
			changed = true;
		}
		if (changed) write_trial_records();
		if (ghost_lap lap; take_new_ghost(m, lap)) write_ghost(trial_key, lap);
	}
	// The ghost of the time trial (part 2): <data folder>/ghosts/<key>.ghost, one file for each key of time_trial.txt. A line
	// "VR GHOST 1", a line with the key, a line with the lap time and the count of poses, then the poses: the 16-bit words of
	// GHOST_WORDS, low byte first. A file that does not fit gives no ghost.
	std::string ghost_file(const std::string &key) const
	{
		std::string name;
		for (const char c : key) name += std::isalnum(uint8_t(c)) || c == '-' ? c : '_';
		return (std::filesystem::path(ctx->data_dir) / "ghosts" / (name + ".ghost")).string();
	}
	ghost_lap read_ghost(const std::string &key) const
	{
		ghost_lap lap;
		FILE *f = fopen(ghost_file(key).c_str(), "rb");
		if (!f) return lap;
		char line[512];
		int frames = 0;
		size_t count = 0;
		const bool header = fgets(line, sizeof line, f) && !strcmp(line, "VR GHOST 1\n") && fgets(line, sizeof line, f) &&
			std::string(line) == key + "\n" && fgets(line, sizeof line, f) && sscanf(line, "%d %zu", &frames, &count) == 2 &&
			frames > 0 && count > 0 && count < 100000;
		std::vector<uint8_t> bytes(header ? count * GHOST_WORDS.size() * 2 : 0);
		if (header && fread(bytes.data(), 1, bytes.size(), f) == bytes.size()) {
			lap.frames = frames;
			lap.poses.resize(count);
			for (size_t i = 0; i < count; i++)
				for (size_t w = 0; w < GHOST_WORDS.size(); w++) {
					const size_t at = (i * GHOST_WORDS.size() + w) * 2;
					lap.poses[i][w] = uint16_t(bytes[at] | bytes[at + 1] << 8);
				}
			fprintf(stderr, "time trial: the ghost of %s, a lap of %d frames\n", key.c_str(), frames);
		} else fprintf(stderr, "time trial: %s does not fit, no ghost\n", ghost_file(key).c_str());
		fclose(f);
		return lap;
	}
	void write_ghost(const std::string &key, const ghost_lap &lap) const
	{
		const std::string path = ghost_file(key), temporary = path + ".new";
		std::error_code ec;
		std::filesystem::create_directories(std::filesystem::path(path).parent_path(), ec);
		FILE *f = fopen(temporary.c_str(), "wb");
		if (!f) { fprintf(stderr, "time trial: cannot write %s\n", temporary.c_str()); return; }
		fprintf(f, "VR GHOST 1\n%s\n%d %zu\n", key.c_str(), lap.frames, lap.poses.size());
		std::vector<uint8_t> bytes;
		bytes.reserve(lap.poses.size() * GHOST_WORDS.size() * 2);
		for (const ghost_pose &pose : lap.poses)
			for (const uint16_t word : pose) { bytes.push_back(uint8_t(word)); bytes.push_back(uint8_t(word >> 8)); }
		const bool ok = fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size() && fclose(f) == 0;
		if (ok) std::filesystem::rename(temporary, path, ec);
		if (!ok || ec) fprintf(stderr, "time trial: cannot write %s\n", path.c_str());
		else fprintf(stderr, "time trial: the ghost of the lap of %d frames is in %s\n", lap.frames, path.c_str());
	}

	// On each frame: the end of the player's own race gives the cup its result.
	void championship_frame()
	{
		if (car_pending && !in_race()) apply_car();   // (a car that the player chose in a race)
		if (ctx) set_race_rules(ctx->machine, race_clock, race_laps);
		if (ctx) set_car_count(ctx->machine, race_drivers());   // (a cup races the count that it started with)
		if (ctx) set_time_trial(ctx->machine, time_trial && !cup_race_next() && has_room_for_cars(ctx->machine));
		if (ctx) set_ghost_shown(ctx->machine, ghost_car);
		if (ctx) time_trial_frame();
		// RELODY level 2 (docs/STUDY-RELODY2.md): the C++ opponent driver. Only the settings file turns it on for now. On each
		// frame, because the call compares the bytes of the program again (another pack).
		if (ctx && relody_level == 2) set_opponent_routine(ctx->machine, true);
		if (ctx) fill_roster();
		if (auto state = ctx ? std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state()) : nullptr) {
			state->standings.enabled = standings_on;
			state->standings.marks = relody_on && relody_notes != 2;   // (report 3)
			state->standings.opinions = opinions.value;
			if (state->standings.custom_names != driver_names) state->standings.custom_names = driver_names;
		}
		if (!ctx || ctx->link_player) return;
		const uint8_t phase = ctx->machine.work_ram()[0x1138];
		pilot_frames = phase == 0x14 ? pilot_frames + 1 : 0;
		if (phase == 0x12) test_pilot.reset();   // (the grid: a new race)
		relody_frame(phase);
		const auto result = cup_watcher.frame(ctx->machine);
		if (!result) return;
		const auto course = cup_race_next();
		if (!course) return;
		const auto c = running_cup();
		const std::string name = *course;
		const auto standings_before = cup_state.standings();
		cup_state.add(*result);
		const int place = cup_state.player_places.back(), count = int(c->courses.size());
		const bool complete = cup_state.race >= count;
		// (report 2.3: a race that the player did not finish gives them no points)
		const std::string text = c->name + ", race " + std::to_string(cup_state.race) + " of " + std::to_string(count) + " (" + name + "): " +
			(place ? place_words(place) + " place, " + points_words(POINTS[size_t(place - 1)]) : std::string("did not finish, 0 points")) + ". " +
			(complete ? "The cup is complete: you are " : "You are ") + place_words(cup_state.player_rank()) + " with " +
			points_words(cup_state.points[0]) + "." + (complete ? "" : " The next race starts by itself.");
		fprintf(stderr, "championship: %s%s%s\n", text.c_str(), result->finished ? "" : " (the time ended before the finish)",
			cup_state.rain(cup_state.race - 1) ? " (a race in the rain)" : " (a race on a dry road)");
		if (ctx->toast) ctx->toast(text);
		// (report 2.4: the cup table on the RESULT screen of the game, which stays until Start; a test with the program's
		// own driver does not wait)
		if (auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state())) {
			const bool hold = getenv("VR_TEST_AUTOPILOT") == nullptr;
			const auto table = make_cup_lines(c->name, cup_state.race, count, standings_before, cup_state.standings(),
				short_driver_names(ctx->machine, driver_names), relody_on ? &opinions.value : nullptr, hold);
			for (const auto &line : table.lines) fprintf(stderr, "cup table: %s\n", line.c_str());
			state->cup.hold = hold;
			state->cup.show(table.lines, table.player_line);
			// (report 2.5: the end of a cup in the top three gives the podium scene of the game, with the top three of the cup
			// over its staff names)
			if (complete && result->finished && cup_state.player_rank() <= 3) {
				const auto names = short_driver_names(ctx->machine, driver_names);
				const auto standings = cup_state.standings();
				std::string title;
				for (char ch : c->name) title += ch >= 'a' && ch <= 'z' ? char(ch - 'a' + 'A') : ch;
				const int rank = cup_state.player_rank();
				title += rank == 1 ? "  CHAMPION" : rank == 2 ? "  2ND PLACE" : "  3RD PLACE";
				std::vector<std::string> podium{ title, "" };
				for (size_t i = 0; i < standings.size() && i < 3; i++) {
					char line[48];
					snprintf(line, sizeof line, "%s  %-3s  %3d PTS", i == 0 ? "1ST" : i == 1 ? "2ND" : "3RD",
						names[size_t(standings[i].first)].c_str(), standings[i].second);
					podium.push_back(line);
				}
				for (const auto &line : podium) fprintf(stderr, "cup podium: %s\n", line.c_str());
				state->cup.show_podium(podium);
			}
		}
		apply_course_choice();
		ctx->settings_changed();
		// (report 2: the next race of the cup starts by itself, when the game shows its demo again)
		if (!complete) autostart_pending = true;
	}
	// The saved cups on the Championship page when no cup runs: a row for each, to resume it, and a page to delete one.
	void add_saved_cups(menu_page &page, const std::vector<cup> &list)
	{
		if (std::none_of(cup_saves.begin(), cup_saves.end(), [](const cup_save &v) { return v.used(); })) return;
		menu_item heading{ "Saved cups", "", {}, {} };
		heading.info = true;
		heading.heading = true;
		page.items.push_back(std::move(heading));
		for (size_t slot = 0; slot < cup_saves.size(); slot++) {
			const cup_save &save = cup_saves[slot];
			if (!save.used()) continue;
			const auto found = std::find_if(list.begin(), list.end(), [&](const cup &c) { return c.name == save.cup.cup; });
			const int count = found == list.end() ? 0 : int(found->courses.size());
			const std::string summary = (count ? "race " + std::to_string(std::min(save.cup.race + 1, count)) + " of " + std::to_string(count) :
				std::string("needs another course set")) + ", you are " + place_words(save.cup.player_rank()) + ", " +
				(save.car.empty() ? std::string("F-1") : save.car);
			page.items.push_back({ "Resume: " + save.cup.cup, count ? "The cup continues with its points, the opinions of the drivers "
				"at its save, and its car. The opinions of now are replaced." : "This cup has courses that this course set does not have. "
				"Choose its course set on the Courses page first.", [summary] { return summary; }, {},
				[this, slot, count] {
					if (!count) return;
					const cup_save save = cup_saves[slot];
					cup_saves[slot] = cup_save{};
					cup_state = save.cup;
					if (const auto back = relody_opinions::from_text(save.opinions); !save.opinions.empty() && back.text() == save.opinions)
						opinions = back;
					car_name = save.car;
					apply_car(true);
					cup_start_pending = false;
					apply_course_choice();
					ctx->settings_changed();
					ctx->replace_page(championship_page(), 0);
				} });
		}
		page.items.push_back({ "Delete a saved cup", "Choose the cup to delete. A deleted cup cannot come back.", {}, {},
			[this] { ctx->push_page(delete_saved_cup_page()); } });
	}
	menu_page delete_saved_cup_page()
	{
		menu_page page{ "Delete a saved cup", "", {} };
		for (size_t slot = 0; slot < cup_saves.size(); slot++) {
			if (!cup_saves[slot].used()) continue;
			const cup_save &save = cup_saves[slot];
			page.items.push_back({ "Delete: " + save.cup.cup, "Deletes this saved cup.",
				[n = save.cup.player_places.size()] { return std::to_string(n) + " races raced"; }, {},
				[this, slot] {
					cup_saves[slot] = cup_save{};
					ctx->settings_changed();
					ctx->replace_page(delete_saved_cup_page(), 0);
				} });
		}
		page.items.push_back(ctx->back_item());
		return page;
	}
	std::array<cup_save, CUP_SAVES> cup_saves{};
	menu_page championship_page()
	{
		menu_page page{ "Championship", "", {} };
		const auto list = cups(courses);
		cup_choice = std::clamp(cup_choice, 0, std::max(int(list.size()) - 1, 0));
		const auto c = running_cup();
		const auto again = [this](int selected) { ctx->replace_page(championship_page(), selected); };
		if (!c) {
			page.items.push_back({ "Cup", "The list of courses to race. Each race is in the normal direction.",
				[this, list] { return list[size_t(cup_choice)].name + " (" + std::to_string(list[size_t(cup_choice)].courses.size()) + " races)"; },
				[this, list, again](int d) {
					const int n = int(list.size());
					cup_choice = ((cup_choice + d) % n + n) % n;
					again(0);
				} });
			menu_item courses_line{ "Courses", "", {}, {} };
			courses_line.info = true;
			courses_line.value = [this, list] {
				std::string text;
				for (const std::string &name : list[size_t(cup_choice)].courses) text += (text.empty() ? "" : ", ") + name;
				return text;
			};
			page.items.push_back(std::move(courses_line));
			page.items.push_back({ "Weather", "Random: about one race of three is in the rain. The cup decides it for each race at its start. "
				"Dry: each race is on a dry road.",
				[this] { return std::string(cup_random_weather ? "Random" : "Dry"); },
				[this, again](int) {
					cup_random_weather = !cup_random_weather;
					again(2);
				} });
			page.items.push_back({ "Time of day", "Random: the cup decides the time of day of each race at its start (Day, Dawn, "
				"Morning, Afternoon, Twilight or Night). Day: each race in the game's own colours.",
				[this] { return std::string(cup_random_time ? "Random" : "Day"); },
				[this, again](int) {
					cup_random_time = !cup_random_time;
					ctx->settings_changed();
					again(3);
				} });
			page.items.push_back({ "Start the championship", "The first race starts when this menu closes, and each next race starts by itself. "
				"Your car is the one of the Car row, and it stays the same to the end of the cup.", {}, {},
				[this, list] {
					const unsigned seed = cup_random_weather ? unsigned(std::random_device{}() % 1000000000u) + 1u : 0u;
					const unsigned daytime = cup_random_time ? unsigned(std::random_device{}() % 1000000000u) + 1u : 0u;
					cup_state.start(list[size_t(cup_choice)].name, seed, has_room_for_cars(ctx->machine) ? car_count : ARCADE_CARS, daytime);
					cup_start_pending = true;
					apply_course_choice();
					ctx->settings_changed();
					if (ctx->close_menu) ctx->close_menu();
				} });
			add_saved_cups(page, list);
		} else {
			const int count = int(c->courses.size());
			const bool complete = cup_state.race >= count;
			menu_item state{ c->name, "", {}, {} };
			state.info = true;
			state.heading = true;
			page.items.push_back(std::move(state));
			// (a row that can have the selection, so that a complete cup's page does not open on its last button)
			menu_item next{ complete ? "The cup is complete" : "Next race",
				complete ? "The standings are below. Close the championship to start a new cup." : "The standings are below.", {}, {}, [] {} };
			next.value = [this, current = *c, count, complete] {
				return complete || cup_state.race >= count ? "You are " + place_words(cup_state.player_rank()) :
					std::to_string(cup_state.race + 1) + " of " + std::to_string(count) + ": " + current.courses[size_t(cup_state.race)] +
						(cup_state.rain(cup_state.race) ? ", in the rain" : ", on a dry road");
			};
			page.items.push_back(std::move(next));
			if (!complete)
				page.items.push_back({ cup_state.race ? "Start the next race" : "Start the first race",
					"The race starts when this menu closes. A race that you leave before its end does not count: you race it again.", {}, {},
					[this] {
						cup_start_pending = true;
						if (ctx->close_menu) ctx->close_menu();
					} });
			if (!cup_state.player_places.empty()) {
				menu_item places{ "Your places", "", {}, {} };
				places.info = true;
				places.value = [this] {
					std::string text;
					for (int place : cup_state.player_places) text += (text.empty() ? "" : ", ") + (place ? place_words(place) : std::string("DNF"));
					return text;
				};
				page.items.push_back(std::move(places));
			}
			menu_item table{ "Standings", "", {}, {} };
			table.info = true;
			table.heading = true;
			page.items.push_back(std::move(table));
			int rank = 0;
			for (const auto &[driver, points] : cup_state.standings()) {
				menu_item row{ std::to_string(++rank) + ". " + roster_name(driver), "", {}, {} };
				row.info = true;
				// (with RELODY on: what the driver thinks of the player, beside its points)
				const std::string opinion = relody_on && driver ? std::string(relody_opinions::word(opinions.value[size_t(driver)])) + ", " : std::string();
				row.value = [points, opinion] { return opinion + std::to_string(points); };
				page.items.push_back(std::move(row));
			}
			if (!complete) {
				const auto free = std::find_if(cup_saves.begin(), cup_saves.end(), [](const cup_save &v) { return !v.used(); });
				if (free != cup_saves.end())
					page.items.push_back({ "Save and stop", "Keeps this cup with its points, the opinions of the drivers and your car. "
						"Resume it later on this page. Meanwhile you can race freely, or start another cup.", {}, {},
						[this, again, slot = size_t(free - cup_saves.begin())] {
							cup_saves[slot] = { cup_state, opinions.text(), car_name };
							cup_state.stop();
							cup_start_pending = false;
							apply_course_choice();
							ctx->settings_changed();
							if (ctx->toast) ctx->toast("The cup is saved. Resume it on the Championship page.");
							again(0);
						} });
				else {
					menu_item full{ "Save and stop", "Each save place has a cup. Delete a saved cup first: stop this cup with no save, "
						"or resume a saved cup and stop it.", {}, {} };
					full.info = true;
					full.value = [] { return std::string("5 cups saved"); };
					page.items.push_back(std::move(full));
				}
			}
			page.items.push_back({ complete ? "Close the championship" : "Stop the championship",
				complete ? "Removes this cup's result, so that you can start a new cup." : "Ends this cup and removes its points, with no save.", {}, {},
				[this, again] {
					cup_state.stop();
					cup_start_pending = false;
					apply_course_choice();
					ctx->settings_changed();
					again(0);
				} });
		}
		page.items.push_back(ctx->back_item());
		return page;
	}
	// RELODY (docs/ROADMAP.md, M9; relody.h has the rules): in the player's own race the drivers' pace follows their opinions,
	// and what happens in the race changes the opinions. The opinions stay in the settings.
	bool relody_on = false;
	int relody_level = 2;   // 2: the C++ opponent driver, 1: the arcade code (settings.ini: relody_level = 1; docs/STUDY-RELODY2.md)
	// The behaviour changes of level 2 (opponent_behaviour; settings.ini, each "off" to turn it off; the RELODY page has a row
	// for each). All on by default since 2026-12-03.
	bool relody_mistakes = true, relody_defend = true, relody_attack = true, relody_give_room = true;
	relody_opinions relody_race_ops;                // the opinions of this frame of the race (relody_race_opinions)
	std::array<bool, RELODY_DRIVERS> relody_top{};  // the drivers that the top-of-the-race rule changed in this frame
	bool relody2_race = false;           // a race with level 2 runs (for its log line at the end)
	opponent_counts relody2_from{};      // the counts at the start of that race
	std::array<std::pair<const char *, bool *>, 4> relody2_switches()
	{
		return { { { "relody_mistakes", &relody_mistakes }, { "relody_defend", &relody_defend }, { "relody_attack", &relody_attack },
			{ "relody_give_room", &relody_give_room } } };
	}
	int relody_notes = 0;   // report 3: 0 notes and marks in the game screen, 1 marks only, 2 off
	relody_opinions opinions;
	relody_observer relody_watch;
	relody_pacer relody_pace_now;
	bool relody_race = false;   // the last frame was a frame of a race with RELODY
	bool rival_share_told = false;   // (the log line of batch 9, one time in a race)
	int relody_frames = 0, relody_note_frame = -100000;                     // for the notes to the player
	std::array<int, RELODY_DRIVERS> relody_line_note = [] { std::array<int, RELODY_DRIVERS> a; a.fill(-100000); return a; }();
	// A driver's name for a note: the same name as in the standings and the menu pages.
	std::string relody_name(int driver)
	{
		auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
		const std::string name = state ? state->standings.short_name(driver) : "";
		return name.empty() ? roster_name(driver) : name;
	}
	void relody_frame(uint8_t phase)
	{
		const bool race = relody_on && phase == 0x14 && modes_open() && ctx->machine.read8(0x40dc8c) == 0;
		if (phase == 0x12) { relody_watch.reset(); relody_pace_now.reset(); }
		// Batch 9: with Other cars "Your car", each driver races at the top speed share of the player's car, through the
		// pace code of RELODY (one writer of the performance numbers). With RELODY off: neutral opinions, no line changes.
		const float share = rival_cars == 2 ? player_car_speed_share(ctx->machine) : 1.0f;
		relody_pace_now.extra = share;
		relody_pace_now.lines = relody_on;
		if (!race && share != 1.0f && phase == 0x14 && modes_open() && ctx->machine.read8(0x40dc8c) == 0) {
			static const relody_opinions neutral{};
			relody_pace_now.frame(ctx->machine, neutral);
			if (!rival_share_told) fprintf(stderr, "Other cars: your car, at %.2f of the arcade speed\n", share);
			rival_share_told = true;
		}
		if (phase == 0x12) rival_share_told = false;
		// RELODY level 2 (docs/STUDY-RELODY2.md, step 6): in a race with RELODY, the behaviour changes that the settings turn on
		{
			opponent_behaviour b;
			const bool on = race && relody_level == 2;
			b.mistakes = on && relody_mistakes;
			b.defend = on && relody_defend;
			b.attack = on && relody_attack;
			b.give_room = on && relody_give_room;
			// (the top of the race defends hard, whatever its opinion: relody_race_opinions; the mistakes keep the own opinion)
			relody_race_ops = race ? relody_race_opinions(ctx->machine, opinions, &relody_top) : opinions;
			b.opinions = relody_race_ops.value;
			b.mistake_opinions = opinions.value;
			b.frame = relody_frames;
			set_opponent_behaviour(b);
			// At the end of a race with level 2: the count of each change in that race, in the log
			if (on && !relody2_race) {
				relody2_race = true;
				relody2_from = opponent_routine_counts();
			} else if (!on && relody2_race) {
				relody2_race = false;
				const auto c = opponent_routine_counts();
				fprintf(stderr, "RELODY level 2: the race ended: %llu calls in C++, %llu late brakes, %llu wide, %llu defends, "
					"%llu no-lift, %llu room\n", (unsigned long long)(c.cpp - relody2_from.cpp),
					(unsigned long long)(c.late_brakes - relody2_from.late_brakes), (unsigned long long)(c.wide - relody2_from.wide),
					(unsigned long long)(c.defends - relody2_from.defends), (unsigned long long)(c.no_lift - relody2_from.no_lift),
					(unsigned long long)(c.room - relody2_from.room));
			}
		}
		if (race) {
			// The notes to the player (report 3 of the project owner, docs/ROADMAP.md): what a driver thinks now, at each
			// event that changes its opinion much, and when a driver blocks the player or gives room. One note for each
			// 2 seconds at most, and the same driver's line note one time for each 20 seconds.
			relody_frames++;
			std::string note;
			relody_pace_now.frame(ctx->machine, relody_race_ops);
			for (const auto &[driver, way] : relody_pace_now.changed) {
				if (relody_frames - relody_line_note[size_t(driver)] < 1200) continue;
				relody_line_note[size_t(driver)] = relody_frames;
				if (relody_top[size_t(driver)] && way > 0) note = relody_name(driver) + " defends its place";
				else note = relody_name(driver) + " (" + relody_opinions::word(opinions.value[size_t(driver)]) + ") " +
					(way > 0 ? "blocks you" : "gives you room");
			}
			for (const auto &event : relody_watch.frame(ctx->machine)) {
				const int before = opinions.value[size_t(event.driver)];
				opinions.add(event);
				const int now = opinions.value[size_t(event.driver)], step = now - before;
				fprintf(stderr, "RELODY: driver %d (%s), %s: its opinion is now %d\n", event.driver + 1, roster_name(event.driver).c_str(),
					relody_event_name(event.what), now);
				const bool new_word = std::string(relody_opinions::word(before)) != relody_opinions::word(now);
				if (std::abs(step) >= 6 || new_word)   // (a step of 0: the opinion was at its end already)
					if (step != 0)
					note = relody_name(event.driver) + ": " + relody_event_note(event.what) + ", " + (step > 0 ? "+" : "") + std::to_string(step) +
						" (" + relody_opinions::word(now) + ", " + std::to_string(now) + ")";
			}
			if (!note.empty() && relody_frames - relody_note_frame >= 120 && relody_notes == 0) {
				relody_note_frame = relody_frames;
				// (report 3: in the letters of the game when the standings are on, else at the corner of the window)
				auto state = std::dynamic_pointer_cast<gameplay_state>(ctx->machine.game_state());
				if (state && standings_on) state->standings.show_note(note);
				else if (ctx->toast) ctx->toast(note);
				fprintf(stderr, "RELODY note: %s\n", note.c_str());
			}
		} else if (relody_race) {
			// The race's end: each opinion goes part of the way back to the driver's temper, and the opinions go to the settings
			opinions.settle(race_drivers());
			fprintf(stderr, "RELODY: the race ended, the opinions after the move to each temper: %s\n", opinions.text().c_str());
			ctx->settings_changed();
		}
		relody_race = race;
	}
	menu_page relody_page()
	{
		menu_page page{ "RELODY", "", {} };
		const auto again = [this](int selected) { ctx->replace_page(relody_page(), selected); };
		page.items.push_back({ "RELODY", "On: the opinions of the other drivers change their pace near you, and your races change their opinions. "
			"Off: the drivers race as in the arcade game, and the opinions stay as they are.",
			[this] { return std::string(relody_on ? "On" : "Off"); },
			[this](int) {
				relody_on = !relody_on;
				ctx->settings_changed();
			} });
		page.items.push_back({ "In the race", "Notes and marks: a note in the letters of the game above the speed when a driver's "
			"opinion changes much or when a driver blocks you or gives you room, and a mark after each name of the standings: "
			"\"!\" Hostile or Cold, \"+\" Friendly or Ally. Marks only: no notes. Off: no notes and no marks. With Game > "
			"Standings off, the notes show at the corner of the window.",
			[this] { return std::string(relody_notes == 0 ? "Notes and marks" : relody_notes == 1 ? "Marks only" : "Off"); },
			[this](int d) {
				relody_notes = ((relody_notes + d) % 3 + 3) % 3;
				ctx->settings_changed();
			} });
		page.items.push_back({ "Level", "2: the other drivers act on their opinion of you, with the four changes below. "
			"1: only their pace and their line change, as in the first version of RELODY.",
			[this] { return std::to_string(relody_level); },
			[this, again](int) {
				relody_level = relody_level == 2 ? 1 : 2;
				ctx->settings_changed();
				again(2);
			} });
		if (relody_level == 2) {
			const std::array<std::pair<const char *, const char *>, 4> help{ {
				{ "Mistakes", "A cold or hostile driver near you brakes late and goes wide in some turns." },
				{ "Defend", "A cold or hostile driver in front of you moves into your lane." },
				{ "Attack", "A cold or hostile driver behind you does not lift when it tries to pass." },
				{ "Give room", "A friendly driver in front of you moves to its side of the road." } } };
			const auto switches = relody2_switches();
			for (size_t i = 0; i < switches.size(); i++) {
				bool *value = switches[i].second;
				page.items.push_back({ help[i].first, help[i].second, [value] { return std::string(*value ? "On" : "Off"); },
					[this, value](int) {
						*value = !*value;
						ctx->settings_changed();
					} });
			}
		}
		menu_item heading{ "What the drivers think of you", "", {}, {} };
		heading.info = true;
		heading.heading = true;
		page.items.push_back(std::move(heading));
		for (int driver = 1; driver < race_drivers(); driver++) {
			menu_item row{ roster_name(driver), "", {}, {} };
			row.info = true;
			row.value = [this, driver] {
				const int v = opinions.value[size_t(driver)];
				return std::string(relody_opinions::word(v)) + " (" + (v > 0 ? "+" : "") + std::to_string(v) + ")";
			};
			page.items.push_back(std::move(row));
		}
		page.items.push_back({ "Forget all opinions", "Each driver goes back to its own temper.", {}, {},
			[this, again] {
				opinions = {};
				for (int d = 1; d < RELODY_DRIVERS; d++) opinions.value[size_t(d)] = relody_temper(d);
				ctx->settings_changed();
				again(0);
			} });
		page.items.push_back(ctx->back_item());
		return page;
	}
	// (testing: the driver of VR_TEST_AUTOPILOT)
	autopilot test_pilot;
	const bool test_pilot_on = getenv("VR_TEST_AUTOPILOT") != nullptr;
	int pilot_frames = 0;
	uint64_t pilot_frame = 0;
	std::array<int, 3> pilot_values{ 128, 0xff, 0x30 };
	bool rival_player_model = false;
	std::optional<bool> rt_shadows, rt_reflections;
	bool shadows_half = false, reflections_half = false;
	bool default_blue_pending = false;
	camera_cycle cameras;
	int arcade_coin = -1;
	std::optional<int> language_before;
	int language_choice = -1;
	std::optional<std::array<int, 4>> machine_before;
	std::array<int, 4> machine_choices{};
	std::optional<model1::simulation_state> race_snapshot;
	std::optional<gameplay_state> race_gameplay;
	std::unique_ptr<race_replay::race_recorder> recorder;
	bool recording_complete = false, recording_failed = false, recording_frozen = false;
	uint8_t recording_phase = 0xff;
	std::string recording_error;
};

}
}

std::unique_ptr<game_host> make_game_host() { return std::make_unique<game::vr::host>(); }
