#pragma once

#include <array>
#include <cstdint>
#include <vector>
#include "cars.h"

class model1;

namespace game::vr {

// RELODY, level 2 (docs/ROADMAP.md, M12; docs/STUDY-RELODY2.md): the opponent driver of the arcade program in C++. This is
// the first routine of option B (docs/OPTION-B.md).
//
// The game calls the routine FEC69D one time in each frame for each car that the program drives (the other drivers, the
// demo car of the attract mode, and the player's car while the steering fades in). The routine moves the car along its line.
// The whole routine is in C++, to its return at FECEC4. Part 1: FEC69D to FEC7A6, the place of the car in its line and its
// pace for this frame (the working performance, which goes to +48 of the car record). The link: FEC7A7 to FEC7AF, or in a
// pack with the rain module its stub and the code of the storm in RAM (the pace times the factor of the module in rain).
// Part 2: FEC7B0 to FECDD0, the brake and pass logic against the car in front and the car behind. Part 3: FECDD1 to the
// return, the steer and the move.
//
// The C++ code gives the same reads, writes, registers and flags as the arcade code. Only the place of an interrupt can
// change: an interrupt starts in the caller, after the return, not between two instructions of the routine.

struct opponent_counts
{
	uint64_t cpp = 0;        // calls that the C++ code did
	uint64_t declined = 0;   // calls that went to the arcade code (another machine, other bytes in the program)
	uint64_t rain = 0;       // calls in which the code of the rain module multiplied the pace (a race in rain)
	uint64_t late_brakes = 0;   // calls in which a driver braked late (opponent_behaviour::mistakes)
	uint64_t wide = 0;          // calls in which a driver went wide in a turn (opponent_behaviour::mistakes)
	uint64_t defends = 0;       // calls in which a driver moved its target into the lane of the player (defend)
	uint64_t no_lift = 0;       // calls in which a driver did not lift in the pass logic (attack)
	uint64_t room = 0;          // calls in which a driver moved its target away from the lane of the player (give_room)
	// The first pass against the player in a linked race (FEC924 to FEC938, the study's open test): the checks of the link
	// mode, and the limits against a player who races (R0 = 14 hex, R1 = 5, R18 = 5.5)
	uint64_t linked_checks = 0;
	uint64_t linked_limits = 0;
};

// The behaviour changes of level 2 (step 6 of the study). Each one has its own switch, and each one follows the opinion of
// RELODY level 1 of the driver about the player. "Near the player" is the range of relody_pace: from 60 behind the player to
// 40 in front of it, 12 to the side at most (`ahead` and `lateral` along and across the heading of the player). Only for the
// other drivers, never for the player's car, and only in the race (501138 = 14 hex) of one cabinet (40DC8C = 0).
//
// - mistakes: a cold or hostile driver (opinion -12 or less) near the player brakes late in a turn: its pace in the turn is
//   the corner pace plus a share of the difference to its performance number (late_brake_share). In a turn, it also goes
//   wide in 1 of WIDE_ONE_IN windows of WIDE_FRAMES race frames (wide_window: from the race frame and the car record, no
//   random source): the yaw turns to the target point in 2 times as many frames.
// - defend: a hostile driver (-12 or less) in front of the player (0 to 40 ahead) moves its target point to the lane of the
//   player (the side of the player), by the share of its opinion (full at -40), at most DEFEND_SHIFT to the side.
// - attack: a hostile driver (-12 or less) behind the player (0 to 60 behind) does not lift in the pass logic: the second
//   pass of part 2 keeps the pace when its change would make it lower.
// - give_room: a friendly driver (12 or more) in front of the player (0 to 25 ahead, as relody_pace) moves its target point
//   away from the lane of the player, to its own side, by ROOM_SHIFT x the share of its opinion (full at 40).
struct opponent_behaviour
{
	bool mistakes = false;
	bool defend = false;
	bool attack = false;
	bool give_room = false;
	std::array<int, MOST_CARS> opinions{};   // as relody_opinions::value: driver N is the Nth car record that is not the player's
	                                         // (in the race: the top of the race at -100, relody_race_opinions)
	std::array<int, MOST_CARS> mistake_opinions{};   // the drivers' own opinions, for the mistakes (late braking, wide)
	int frame = 0;                           // the race frame (for wide_window)
	bool any() const { return mistakes || defend || attack || give_room; }
};
// The host sets it on each frame of a race with RELODY (single race only). The default: no change.
void set_opponent_behaviour(const opponent_behaviour &behaviour);
// The share of the lift that a driver takes away: 0 (none) to LATE_BRAKE. `ahead` and `lateral` as in relody_pace.
constexpr float LATE_BRAKE = 0.6f;
float late_brake_share(int opinion, float ahead, float lateral);
// Going wide: true in the windows where the driver of car record `record` goes wide (when it is in a turn)
constexpr int WIDE_FRAMES = 60, WIDE_ONE_IN = 4;
bool wide_window(int frame, int record);
// The largest move of the target point to the side (defend), and the move at full opinion (give room)
constexpr float DEFEND_SHIFT = 6.0f, ROOM_SHIFT = 4.0f;

// On: the C++ code takes the place of part 1 for this machine (native mode only). Off: the arcade code, as before.
// One machine of the process at a time. Call it again after the program changes (another pack): it compares the bytes.
void set_opponent_routine(model1 &machine, bool on);
bool opponent_routine_on(const model1 &machine);
// For the lockstep test (step 2 of the study): the interpreter of `machine` runs each part that the C++ code does as one
// step, with no interrupt in it, as the C++ code does. Then the interpreter takes each interrupt at the same place as a
// native machine with the C++ code, and the two machines must have the same RAM on each frame. Only the parts whose bytes
// are the arcade bytes (the C++ code declines the others).
void set_opponent_reference(model1 &machine, bool on);
opponent_counts opponent_routine_counts();
void reset_opponent_routine_counts();
// The program has the arcade bytes of the routine, or the arcade bytes with the site and the stub of the rain module at
// FEC7A7 (hashes, so no byte of the program is in this source). The code of the rain module in RAM is checked on each call.
bool opponent_routine_matches(const std::vector<uint8_t> &maincpu);

}
