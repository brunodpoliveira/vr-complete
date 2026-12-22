// Virtua Racing's data the shared video code works from (game::video_traits).
#include "cars.h"
#include "gameplay.h"
#include "../../machine/model1.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <glm/glm.hpp>

namespace game::vr {

namespace {

uint16_t car_group(uint32_t owner)
{
	const int record = car_record_index(owner);   // (up to 40 records: docs/STUDY-MORE-CARS.md)
	return record >= 0 ? uint16_t(record + 1) : 0;
}

}

bool water_surface(uint32_t object, uint16_t pen, const std::array<float, 3> &normal)
{
	return object < 0x80000 && ((pen >= 0x259 && pen <= 0x25b) ||
		pen == 0x275 || pen == 0x277 || pen == 0x278 ||
		(pen >= 0x315 && pen <= 0x317) ||
		(pen >= 0x2bb && pen <= 0x2be)) && normal[1] < 0 &&
		normal[1] * normal[1] >= 0.64f *
			(normal[0] * normal[0] + normal[1] * normal[1] + normal[2] * normal[2]);
}

bool car_paint(uint16_t pen, uint16_t body_paint, bool rival_body)
{
	return pen == 0x1f || pen == 0x02 || pen == 0xee || pen == 0xf6 ||
		(body_paint != 0xffff && pen == body_paint) ||
		(rival_body && (pen == 0x104 || (pen >= 0x106 && pen <= 0x10f) ||
			pen == 0x07 || pen == 0x08 || pen == 0x13 || pen == 0x1f0));
}

object_effects video_effects(model1 &machine, uint32_t owner, uint32_t polygon, const float *data)
{
	// Callbacks receive masked word addresses; RAM must not match ROM model IDs.
	if (data != reinterpret_cast<const float *>(machine.polygon_rom().data())) polygon |= 0x800000;
	object_effects effect;
	const bool shadows = machine.rt_shadows_enabled(), reflections = machine.rt_reflections_enabled();
	effect.raytrace = polygon != 0x100ede && polygon != 0x101777 && !(shadows && polygon == 0x106ec4);
	const bool world = owner < 0x400000 || owner >= 0x410000;
	const bool seating = world && (polygon == 0x8168 || polygon == 0x101c0 ||
		polygon == 0x16210 || polygon == 0x1c2f6);
	const bool banner = (polygon >= 0x180004 && polygon <= 0x18ac17 &&
		(polygon - 0x180004) % 0x58d == 0) ||
		(polygon >= 0x18b1a4 && polygon <= 0x1b45f1 && (polygon - 0x18b1a4) % 0x533 == 0);
	const bool car_owner = car_group(owner) != 0;
	const bool backfire = car_owner && polygon >= 0x241664 && polygon <= 0x24a313 &&
		(polygon - 0x241664) % 0x961 == 0;
	const bool sparks = car_owner && (polygon == 0x280019 || polygon == 0x280402 ||
		(polygon >= 0x2809df && polygon <= 0x28d519 && (polygon - 0x2809df) % 0x7d1 == 0) ||
		polygon == 0x28dbbe || polygon == 0x28e097);
	bool car_body = false;
	bool rival_body = false;
	bool player_livery = false;
	bool cockpit_nose = false;
	bool standalone_nose = false;
	std::vector<uint8_t> player_paint_faces;
	uint16_t body_paint = 0xffff;
	if (reflections && machine.maincpu_rom().size() >= 0xfd4a45 && car_owner) {
		const auto model_at = [&](uint32_t slot) {
			const uint32_t address = machine.read32(slot);
			return address >= 0x200000 && address <= 0x2ffff8 ? machine.read32(address) : UINT32_MAX;
		};
		const auto paint_at = [&](uint32_t body) {
			if (body < 0x200000 || body > 0x2ffff8) return uint16_t(0xffff);
			const uint32_t texture = machine.read32(body + 4);
			return texture >= 0x40000 && texture < 0xfffff
				? uint16_t(machine.texture_word(texture - 0x40000 + 1) & 0x3ff) : uint16_t(0xffff);
		};
		for (int i = 0; i < 8 && !player_livery; i++) {
			const uint32_t livery = 0xfcd195 + i * 32;
			// The cockpit nose and distance-detail bodies use separate descriptors.
			for (int field : {0, 4, 8, 12, 16})
				if (polygon == model_at(livery + field)) {
					car_body = true;
					player_livery = true;
					cockpit_nose = field == 8 && owner == machine.read32(0x501320);
					body_paint = paint_at(machine.read32(livery + 16));
					const uint32_t reference = model_at(0xfcd195 + field);
					const uint32_t descriptor = machine.read32(0xfcd195 + field);
					const auto &rom = machine.polygon_rom();
					const size_t words = rom.size() / sizeof(uint32_t);
					if (reference == UINT32_MAX || size_t(reference) + 16 > words) {
						fprintf(stderr, "VR: invalid reference livery model at table field %d\n", field);
						break;
					}
					uint32_t texture = machine.read32(descriptor + 4);
					// All livery variants have corresponding faces; the red reference
					// separates paint from chassis even when they share a material.
					for (size_t at = size_t(reference) + 6; at + 10 <= words && texture < 0x100000; at += 10) {
						uint32_t flags;
						std::memcpy(&flags, rom.data() + at * sizeof(flags), sizeof(flags));
						if (!(flags & 3)) break;
						if (flags & 0x1000) texture++;
						if (texture < 0x40000 || texture >= 0x100000) break;
						const uint16_t pen = machine.texture_word(texture - 0x40000) & 0x3ff;
						player_paint_faces.push_back(pen == 0x02 || pen == 0x13 || pen == 0x1f || pen == 0x18a);
					}
					break;
				}
		}
		standalone_nose = owner == machine.read32(0x501320) && polygon == model_at(0xfcd395 + 8);
		car_body |= standalone_nose;
		cockpit_nose |= standalone_nose;
		car_body |= polygon == model_at(0xfcd395 + 4);
		for (int i = 0; i < 16; i++)
			car_body |= polygon == model_at(0xfd377a + i * 4);
		for (int i = 0; i < 3; i++)
			car_body |= polygon == model_at(0xfd4a39 + i * 4);
		// Rival liveries have separate near, medium and far body models.
		for (int i = 1; i < 16 && !rival_body; i++)
			for (int field : {0, 4, 12, 16})
				rival_body |= polygon == model_at(0xfcd395 + i * 32 + field);
		if (car_body && owner == machine.read32(0x501320)) {
			const uint8_t selected = machine.read8(0x40dca2);
			if (selected > 0 && selected < 8) {
				const uint32_t body = machine.read32(0xfcd195 + selected * 32 + 16);
				body_paint = paint_at(body);
			}
		}
	}
	const model1 *machine_at = &machine;   // (for the study log below)
	const bool night = machine.night_sky();
	effect.surface = [=](int face, uint32_t flags, const std::array<float, 3> &normal, bool collect, surface_effects &surface) {
		if (collect && shadows && seating && normal[1] < 0) {
			if ((surface.material & 0x3ff) == 0x21b) surface.material = (surface.material & 0xfc00) | 0x21d;
			else if ((surface.material & 0x3ff) == 0x21e) surface.material = (surface.material & 0xfc00) | 0x21c;
		}
		const uint16_t pen = surface.material & 0x3ff;
		const glm::vec3 n(normal[0], normal[1], normal[2]);
		// The lamps of the courses (docs/STUDY-NIGHT.md, part 2), found with M1_PICK and VR_LOG_MODEL_PENS: the tunnel lamps
		// of the Medium course (upstream), the strips of the Island tunnel (a PS2 course: its model has this address in
		// the unified pack), and the glass of the street lamps of the Medium course.
		const bool tunnel_lamp = world && ((pen == 0x363 &&
			(polygon == 0xa41d3 || polygon == 0xa4a12 || polygon == 0xa7be5 || polygon == 0xa9b08)) ||
			(pen == 0x369 && polygon == 0x3f434b));
		const bool street_lamp = world && pen == 0x081 && polygon == 0x1260b6;
		// a lamp is a light of the ray tracer: the tunnels by day and at night, the street lamps only at night. At night the
		// tunnel lamps give half as much light again. A street lamp gives 4 times the light of a tunnel lamp by day: it is
		// higher above the road.
		surface.emissive_cluster = collect && shadows && reflections && (backfire || sparks) && (flags & 3) == 2;
		surface.emissive = surface.emissive_cluster ? (sparks ? 0.125f : 1.0f) :
			!(collect && shadows && reflections) ? 0.0f :
			tunnel_lamp ? (night ? 1.5f : 1.0f) : street_lamp && night ? 4.0f : 0.0f;
		// The glass of a street lamp faces down, so the game shades it dark. At night it is unlit (colour mode 3: full
		// light, and not mode 1, which blinks), so it shines at its own colour.
		if (street_lamp && night) surface.material |= 0xc00;
		// the lamps keep their colour under a time-of-day grade, also with the ray tracer off
		surface.lamp = backfire || sparks || tunnel_lamp || street_lamp;
		// a study aid (docs/STUDY-NIGHT.md, part 2): VR_LOG_MODEL_PENS=a41d3 prints each face of that model once, with its
		// material, its colour, its normal and its lamp flags
		if (static const char *e = getenv("VR_LOG_MODEL_PENS"); e && polygon == uint32_t(strtoul(e, nullptr, 16))) {
			static std::set<int> seen;
			if (seen.insert(face).second)
				fprintf(stderr, "model %06x face %d: flags %08x material %04x pen %03x colour %04x normal %.2f %.2f %.2f world %d lamp %d emissive %.2f\n",
					polygon, face, flags, surface.material, pen, machine_at->palette_word(0x1000 | pen), n.x, n.y, n.z, world, surface.lamp, surface.emissive);
		}
		const bool road_paint = pen == 0x23d || pen == 0x23e || pen == 0x243 || pen == 0x24e || pen == 0x24f ||
			pen == 0x25d || pen == 0x2ad || pen == 0x2ae || pen == 0x2b0 || pen == 0x344 || pen == 0x35b;
		const bool upward = n.y < 0 && n.y * n.y >= 0.64f * glm::dot(n, n);
		const bool road_marking = world &&
			(road_paint || (pen >= 0x28c && pen <= 0x28f) || (pen >= 0x2b2 && pen <= 0x2b3) ||
			 (pen >= 0x361 && pen <= 0x362)) && upward;
		const bool podium_lettering = polygon == 0x120004 &&
			(face < 49 || (face >= 1244 && face < 1418));
		surface.raytrace = (!road_marking || reflections || (road_paint && shadows)) &&
			!(banner && face >= 100) && !podium_lettering;
		surface.reflection_decal = road_marking;
		surface.receive_shadow = !road_marking || road_paint;
		surface.shadow_support = world && polygon < 0x80000 && upward && !road_marking;
		// Authored paint can intersect the track by almost 0.2 model units.
		if (road_marking && road_paint) surface.shadow_support_bias = 0.25f;
		if (road_marking) surface.depth_bias = 0.05f;
		surface.hidden = collect && shadows && (polygon == 0x12a822 || polygon == 0x12a927) && (flags & 0x2000);
		if (reflections && water_surface(polygon, pen, normal)) surface.reflection = reflection_surface::water;
		else if (reflections && car_owner && (car_body || rival_body) &&
			(player_livery ? size_t(face) < player_paint_faces.size() && player_paint_faces[face]
				: car_paint(pen, body_paint, rival_body) || (standalone_nose && pen == 0xf4)))
			surface.reflection = reflection_surface::paint;
		if (surface.reflection == reflection_surface::paint && cockpit_nose &&
			n.y < -0.95f && n.z < -0.15f)
			surface.reflection_normal = std::array<float, 3>{0, -1, 0};
	};
	return effect;
}

constexpr game::matrix_writer animated_scenery_writer(uint32_t caller)
{
	return { 0xff8500, 25, caller, 0, false, false };
}

// The 3D blended between its 30 game frames a second, each part paired by what the game says it
// is (a car's wheels change model as they turn and the trackside reuses its models along the
// track, so pairing parts by place in the list put tyres between wheels). Its routine at FF8500
// writes a matrix command for a car's part (body, livery, wheels) with the car's record in R19,
// FF85D8 the pit crew's with theirs in R25. The animated-scenery callers of FF8500 also use R25:
// R19 still holds the last car checked for a collision, not the palm being drawn. Car records
// lie at 400D00 on, 0x280 apart; non-RAM owners are the still world (the track, R19 pointing in ROM; the SEGA logo too, which is drawn
// without the camera: blend_by_records tells it by its place). The camera it drew with is at 501B00. No scenery split for the shadow fix.
// The arcade's own skies have hi-res pictures (.skies, upstream); a course pack's backdrops have their own (report 20 of docs/ROADMAP.md: the pack's
// pictures, src/host/backgrounds.h, pack_backdrops). The game streams the panorama into tile map 2 from row 6, as Virtua
// Fighter does (extended/docs/spike/2026-11-phase18b-backdrop-recon.md, section 2).
const video_traits VIDEO{ .smooth_frames = true,
	.raytrace = true,
	.pin_hud_edges = true,
	.partial_hud_updates = true,
	.tile_span_clear = true,
	// the screen-space SEGA logo, also in close-up car views; the needle of the rev counter (a face 0.30 in front of the
	// camera). His report of 2026-12-04: the needle went in and out. The roof of a closed car's cockpit goes past the
	// camera, so its nearest corner is nearer than the needle, and the roof drew over it on some frames. 100EDE: the
	// rotating GAME OVER lettering (upstream).
	.foreground_objects = { 0x1031c7, 0x103194, 0x100ede },
	.right_edge_objects = { 0x1031c7 },
	// position pointer; circuit map and its cars; the same map 88 units to the right, where the course kit puts it on a lap
	// with the interior on the left (extended/vrtools/arcade/tencourse.py, MAP_TX_SHIFTED; GitHub issue 8: the map of
	// Highland Reverse moved and went away in a replay, and its cross left it in a wide picture)
	.edge_views = { { -232, 134, -1 }, { 149, 12, 1 }, { 237, 12, 1 } },
	.edge_viewports = { { 405, 59, 1 } },   // Live Monitor's commentator window
	// position gauge, beside the large GO! tiles; the 8 x 8 font of the standings, the battle line and the RELODY notes
	// (reports 7, 7.1 and 3 of docs/ROADMAP.md), so that the EXTEND TIME banner does not pull the standings into the middle,
	// and a note does not pull SPEED and GEAR into the middle
	.hud_tile_groups = { { 0x1180, 0x11bc }, { 0x001e, 0x007f } },   // (1E and 1F: the arrows)
	.wide_tile_slides = { { 0x07, 1, 480 }, { 0x1c, 1, 480 } },   // linked-play notice and results
	// FFE498 streams these ROMO bank records into tile map 2 from 704300.
	.skies = { { "beginner", 0x1118029 }, { "advanced", 0x121dd6e }, { "expert", 0x1315e98 } },
	.sky_replay_only = true,
	.sky_tile_map = 2, .sky_first_row = 6,
	// The backdrop colours of each course go to palette RAM 900C00, up to 512 of them (rain.py, SKY_DST).
	.grade_pen_first = 0x600, .grade_pen_count = 0x200,
	// FFE3C6/FFE444 average these whole-pixel scrolls on even video frames; odd frames
	// use the current pair directly. Keep the half-pixels lost by the tile-register writes.
	.sky_scroll = sky_camera{ 0x501408, 0x50140a, 0x501418, 0x50141a, 0x500501, sky_camera::format::tile_pair, 0x501420 },
	.records = draw_records{ {
		// FFB607: the 7 Seas billboard of Acropolis (report 18 of docs/ROADMAP.md, fixed by this upstream line)
		animated_scenery_writer(0xffab97), animated_scenery_writer(0xffacb3),
		animated_scenery_writer(0xffb607), animated_scenery_writer(0xffb72c),
		animated_scenery_writer(0xffb254),
		animated_scenery_writer(0xffc0a1),
		animated_scenery_writer(0xffaead),
		animated_scenery_writer(0xffd19c),
		animated_scenery_writer(0xffcec9),
		animated_scenery_writer(0xffd5d3), animated_scenery_writer(0xffd603),
		animated_scenery_writer(0xffb81c), animated_scenery_writer(0xffb859),
		animated_scenery_writer(0xffc235), animated_scenery_writer(0xffc251),
		animated_scenery_writer(0xffc831), animated_scenery_writer(0xffc8e6),
		animated_scenery_writer(0xffc9b1), animated_scenery_writer(0xffca7c),
		animated_scenery_writer(0xffd72b), animated_scenery_writer(0xffd809), animated_scenery_writer(0xffd85a),
		animated_scenery_writer(0xffd9e8), animated_scenery_writer(0xffda21), animated_scenery_writer(0xffda67),
		animated_scenery_writer(0xffdb49), animated_scenery_writer(0xffdb9a), animated_scenery_writer(0xffdbd5),
		animated_scenery_writer(0xffddd4), animated_scenery_writer(0xffddeb),
		animated_scenery_writer(0xffde6e), animated_scenery_writer(0xffdedc), animated_scenery_writer(0xffdf42),
		{ 0xff8500, 19 }, { 0xff85d8, 25, 0, 0, false, false }
	}, 0x400000, 0x410000, 0x501b00 },
	.occlusion_group = car_group };

}
