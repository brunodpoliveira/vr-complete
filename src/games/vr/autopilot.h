#pragma once

#include "../../machine/model1.h"
#include <utility>
#include <vector>

namespace game::vr {

// A driver for the player's car (docs/ROADMAP.md, M7 and M8): for tests and for measures, not for the player. It follows the
// line that the game's own drivers follow (the car record's +DD: 16-byte points with x and z as floats; docs/OPTION-B.md).
// It brakes before each bend, and it goes to the side of a slower car that is near ahead. It counts the laps: a lap ends
// when the nearest point of the line goes from the line's end to its start.
class autopilot
{
public:
	struct tuning
	{
		float gain = 1.5f;       // the wheel's answer to the heading error (1.0 until 2026-12-04)
		int step_aside = 120;    // on the line, slower than 50 for this many frames with less than 2 points of progress: drive
		                         // 5 units to one side for 90 frames, the next time to the other (0: off). On Beltway at
		                         // point 54 a slow car on the line went 3 units on and back again for 3500 frames.
		float far_gain = 1.0f;   // the same, further than `far` from the line: with 1.5 the GO KART stopped at the barrier
		                         // beside the grid of Big Forest (`join` and `unstick_frames` were made with 1.0)
		int ahead = 4;           // the point of the line to steer at, counted from the nearest one
		float yaw_sign = -1.0f;  // the heading word of a car record (+36) turns against atan2(x, z)
		float caution = 0.35f;   // more is slower in the corners (0.7, then 0.5 on 2026-12-03: docs/ROADMAP.md, the test driver's pace)
		float pass = 3.5f;       // how far to the side of the line the car passes another car
		float brake = 8.0f;      // the speed that the car can lose for each point of road before a bend (5 until 2026-12-03)
		float side = 0.0f;       // drive this far to the right of the line (negative: to the left), to test the road beside it
		float far = 15.0f;       // further than this from the line, the car is far from it: see `join` and `unstick_frames`
		float join = 5.0f;       // far from the line, steer at a point at least this many times the distance to it on (0: off)
		int unstick_frames = 45; // blocked by a barrier far from the line: drive parallel to the line this many frames (0: off)
		float dead = 0.06f;      // a bend that turns less than this (radians over 24 units) does not slow the car
		int lift = 0x80;         // the accelerator when the car is faster than its target (0x30 before: the car lost speed)
		bool by_distance = true; // measure the bends and the braking distance in units, not in road points
		float look = 0.2f;       // more than 0: steer at a point this many units of road ahead for each unit of speed
		                         // (0: steer at the point `ahead` points on, the rule before 2026-12-03)
		float look_min = 24.0f, look_max = 48.0f;   // (look_max 64 until 2026-12-04)
		float follow = 16.0f;    // keep to the speed of a slower car in the way, this many units (+ 0.05 a unit of speed) ahead (0: off)
		float follow_width = 2.5f;   // a car is in the way for `follow` when it is less than this to the side (3.5 until
		                             // 2026-12-05: with `pass_keep`, 2.5 was 1.9% faster on the bench)
		float pass_width = 3.0f;     // a slower car near ahead and less than this to the side makes the car pass it (`pass`)
		float pass_keep = 6.5f;      // keep the side of a pass while that car is near ahead and less than this to the side
		                             // (0: off, until 2026-12-05). Without it the side ended at `pass_width`, and the car went
		                             // back to the line before it passed: on Acropolis it kept 2 to 3.5 units off for 130 points
		float wide = 0.35f;      // a heading error (radians) above this slows the car to `wide_speed`
		float wide_speed = 110.0f;
		float even = 8.0f;       // more than 0: steer and measure the bends on a copy of the line with a point each `even`
		                         // units (0 until 2026-12-04). The points of an arcade line are 3 to 8 units apart: in the
		                         // bend at points 290 to 300 of Acropolis 3, and in points that bend looked 2.4 times gentler.
		float cross = 0.02f;     // steer this many radians more for each unit that the car is off its place beside the line, at
		                         // most `cross_max` (0: off, until 2026-12-04). The point ahead alone gave 0.1 radians at 5
		                         // units off: on Bay Bridge the car swung from 5 units right to 6 left in the bend at point 290.
		float cross_max = 0.3f;
		// Points (x, z) that the car drives through in their order, one time, after `via_lap` laps: for a test of a pit stop
		// (docs/ROADMAP.md, report 12). The car goes to the first point when it is nearer than `via_reach` to it, and at
		// `via_speed` or slower until it passes the last point. Then it drives on the line again.
		std::vector<std::pair<float, float>> via;
		int via_lap = 1;
		float via_reach = 60.0f;
		float via_speed = 140.0f;
	};
	tuning tune;
	bool debug = false;          // print the state to stderr each `debug_period` race frames (VR_PILOT_DEBUG=N, 120 when N is 1)
	int debug_period = 120;

	// The values from the environment, for a study: VR_PILOT_GAIN, VR_PILOT_AHEAD, VR_PILOT_YAW, VR_PILOT_CAUTION,
	// VR_PILOT_PASS, VR_PILOT_BRAKE, VR_PILOT_SIDE, VR_PILOT_JOIN, VR_PILOT_UNSTICK, VR_PILOT_DEAD, VR_PILOT_LIFT, VR_PILOT_LOOK,
	// VR_PILOT_LOOK_MIN, VR_PILOT_LOOK_MAX, VR_PILOT_BY_DISTANCE, VR_PILOT_FOLLOW, VR_PILOT_WIDE, VR_PILOT_WIDE_SPEED, VR_PILOT_EVEN, VR_PILOT_FAR_GAIN,
	// VR_PILOT_STEP_ASIDE, VR_PILOT_CROSS, VR_PILOT_CROSS_MAX, VR_PILOT_FOLLOW_WIDTH, VR_PILOT_PASS_WIDTH, VR_PILOT_PASS_KEEP
	// and VR_PILOT_DEBUG. VR_PILOT_VIA="x z x z ..." gives the points of `via`, VR_PILOT_VIA_LAP, VR_PILOT_VIA_REACH and VR_PILOT_VIA_SPEED its other values.
	void tune_from_environment();
	// A new race: forget the line and the laps.
	void reset() { *this = autopilot{ tune, debug, debug_period }; }
	// The wheel (0 to 255, 128 the centre), the accelerator and the brake for race frame `racing`. False, and no value is
	// changed, when the game has no player's car or no line.
	bool drive(model1 &m, int racing, int &wheel, int &gas, int &brake);
	int laps() const { return m_laps; }
	const std::vector<int> &lap_frames() const { return m_lap_frames; }
	// The hits: the times that the speed fell by more than 4 in one frame (the full brake takes about 1.75 a frame), not
	// counting the next 30 frames. A measure of the traffic rules.
	int hits() const { return m_hits; }

	autopilot() = default;
	autopilot(const tuning &t, bool d, int period = 120) : tune(t), debug(d), debug_period(period) {}

private:
	std::vector<std::pair<float, float>> line;
	float offset = 0.0f;   // the distance to the side of the line, to pass another car
	float spacing = 8.0f;  // the mean distance between two points of the line
	std::vector<std::pair<float, float>> road;   // with `even`: the line with a point each `even` units
	std::vector<int> road_at;                    // with `even`: the point of `road` at each point of the line
	int at = -1, lap_start = 0, m_laps = 0, last_report = 0;
	int back_crossings = 0; // the crossings of the start line backward that a crossing ahead did not undo yet
	bool blocked = false;  // a barrier between the car and the line: see `unstick_frames`
	int blocked_at = 0, mark_frame = 0;  // the frame of `blocked` and of `mark_off`
	float mark_off = 0.0f, last_yaw = 0.0f;  // the distance to the line at `mark_frame`; the heading in the last frame
	int slow_since = -1, slow_point = 0, aside_until = 0;   // see `step_aside`
	float aside = 0.0f;
	float pass_side = 0.0f;   // the side of the pass in the last frame (see `pass_keep`)
	int via_next = -1;     // the point of `via` that the car drives to; -1 before the first, via.size() after the last
	std::vector<int> m_lap_frames;
	int m_hits = 0, last_speed = -1, hit_frame = -100;
};

}
