#pragma once

#include "../../machine/model1.h"
#include <cstdint>

namespace game::vr {

// The car records of the game (docs/STUDY-MORE-CARS.md). The arcade has 16 records of 0x280 bytes from 400D00. A pack with
// room for 40 cars (extended/vrtools/arcade/morecars.py) has 40 records in one block from the same address. The game keeps
// the count of the race in 501114 (the Cars row of the menu, 16 to 40, in a race of one cabinet; 16 in a linked race).
inline constexpr int ARCADE_CARS = 16, MOST_CARS = 40;
inline constexpr uint32_t CAR_RECORDS = 0x400d00, CAR_RECORD_BYTES = 0x280;
inline constexpr uint32_t CAR_COUNT = 0x501114;

inline uint32_t car_record(int k) { return CAR_RECORDS + CAR_RECORD_BYTES * uint32_t(k); }

// The record number (0 to MOST_CARS - 1) of a pointer to a car record, or -1.
inline int car_record_index(uint32_t pointer)
{
	if (pointer < CAR_RECORDS || pointer >= car_record(MOST_CARS) || (pointer - CAR_RECORDS) % CAR_RECORD_BYTES) return -1;
	return int((pointer - CAR_RECORDS) / CAR_RECORD_BYTES);
}

// The cars of the race now: the game's count, or 16 when the cell does not hold a count (the boot, a test machine).
inline int race_car_count(model1 &machine)
{
	const int count = machine.read8(CAR_COUNT);
	return count >= 1 && count <= MOST_CARS ? count : ARCADE_CARS;   // (1: a test with the player's car alone)
}

}
