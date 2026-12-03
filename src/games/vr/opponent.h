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
	uint64_t late_brakes = 0;   // calls in which a driver braked late (opponent_behaviour::late_braking)
};

// The first behaviour change of level 2 (step 6 of the study): late braking. In a turn the arcade code gives each driver
// the same corner pace (2.847 - turn x 6.7E-5), at most its performance number. So RELODY level 1, which changes the
// performance number, can make a driver slower in a turn but never faster. With late braking, a cold or hostile driver near
// the player (the ranges of relody_pace) takes a share of the lift away: its pace in the turn is the corner pace plus that
// share of the difference to its performance number. Only for the other drivers, never for the player's car.
struct opponent_behaviour
{
	bool late_braking = false;
	std::array<int, MOST_CARS> opinions{};   // as relody_opinions::value: driver N is the Nth car record that is not the player's
};
// The host sets it on each frame of a race with RELODY (single race only). The default: no change.
void set_opponent_behaviour(const opponent_behaviour &behaviour);
// The share of the lift that a driver takes away: 0 (none) to LATE_BRAKE. `ahead` and `lateral` as in relody_pace.
constexpr float LATE_BRAKE = 0.6f;
float late_brake_share(int opinion, float ahead, float lateral);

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
