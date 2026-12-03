#pragma once

#include <cstdint>

namespace game::vr {

// The fields of a car record (0x280 bytes, cars.h has where the records are), with the names of the project. The offsets
// come from the study of the opponent driver FEC69D (docs/STUDY-RELODY2.md) and of the object list
// (docs/STUDY-MORE-CARS.md). Floats are IEEE singles. A name with "word" is 16 bits, else the size is in the comment.
// opponent.cpp uses these names. Other files can move to them later.
namespace car_field {
inline constexpr uint32_t FLAGS = 0x00;          // 32 bits. Bit 31: the main loop calls the handler. Bit 8: no pace (part 1)
inline constexpr uint32_t ID = 0x04;             // byte: the number of the car, 0 for the player
inline constexpr uint32_t NEXT = 0x06;           // the offset to the next record of the object list
inline constexpr uint32_t HANDLER = 0x0a;        // 32 bits: the handler that the main loop calls
inline constexpr uint32_t SPEED = 0x14;          // 32 bits, a whole number (the race handler sets it from PHYSICS_SPEED)
inline constexpr uint32_t X = 0x1e;              // float: the position
inline constexpr uint32_t Z = 0x26;              // float
inline constexpr uint32_t PITCH = 0x2a;          // word
inline constexpr uint32_t DRAWN_YAW = 0x2c;      // word: a copy of YAW (the steer of part 3 writes it)
inline constexpr uint32_t ROLL = 0x2e;           // word
inline constexpr uint32_t LANE = 0x30;           // word: the lane number (part 2 uses the low 3 bits)
inline constexpr uint32_t YAW = 0x36;            // word: the heading, 10000 hex for a full turn
inline constexpr uint32_t PERFORMANCE = 0x3c;    // float: the performance number (RELODY level 1 changes it)
inline constexpr uint32_t PHYSICS_SPEED = 0x44;  // float: the speed in the unit of the physics
inline constexpr uint32_t PACE = 0x48;           // float: the working performance of this frame (part 1, part 2)
inline constexpr uint32_t ROAD_POINT = 0xa6;     // word: the road point under the car
inline constexpr uint32_t MOVE_X = 0xc1;         // float: the movement of this frame (part 3)
inline constexpr uint32_t MOVE_Z = 0xc9;         // float
inline constexpr uint32_t LINE = 0xdd;           // 32 bits: the address of the line table (line:: below)
inline constexpr uint32_t LINE_PLACE = 0xe1;     // word: the place of the car in its line, a byte offset into the table
inline constexpr uint32_t LINE_POINTS = 0xe3;    // word: the count of points in the line
inline constexpr uint32_t MIDDLE_A = 0xed;       // float: with MIDDLE_B, the input of TGP function 0080 (the distance to
inline constexpr uint32_t MIDDLE_B = 0xf1;       // float:   the middle of the road; part 2 compares it with 5)
inline constexpr uint32_t SIDE = 0xf5;           // float: the side position (part 2: the side difference to a neighbour)
inline constexpr uint32_t STATE = 0x140;         // 32 bits. Bit 1: the pass logic. Bits 0 and 5 (word): a faster steer
inline constexpr uint32_t CAR_BEHIND = 0x198;    // 32 bits: the record of the car behind
inline constexpr uint32_t CAR_IN_FRONT = 0x19c;  // 32 bits: the record of the car in front
inline constexpr uint32_t LINK_RACING = 0x1af;   // byte: of a linked player; not 0 gives the first pass larger limits
inline constexpr uint32_t TWO_AHEAD = 0x1b1;     // word: the place of the line point two ahead (part 1)
}

// A point of a line table (car_field::LINE): 16 bytes
namespace line {
inline constexpr uint32_t X = 0x0, Z = 0x4;      // floats
inline constexpr uint32_t PITCH = 0x8;           // word
inline constexpr uint32_t HEADING = 0xa;         // word
inline constexpr uint32_t ROLL = 0xc;            // word
inline constexpr uint32_t ROAD_POINT = 0xe;      // word
inline constexpr uint32_t POINT_BYTES = 0x10;
}

// A road point of the table at ROAD_POINT_TABLE: 8 bytes
namespace road_point {
inline constexpr uint32_t NUMBER = 0x4;          // word
inline constexpr uint32_t BYTES = 0x8;
}

// Cells of the game that the opponent driver reads
inline constexpr uint32_t PLAYER_RECORD = 0x501320;     // 32 bits: the car record of the player
inline constexpr uint32_t PLAYER_STAND_IN = 0x40c900;   // 32 bits: the record that the pass logic takes in place of the player
inline constexpr uint32_t ROAD_POINT_TABLE = 0x501950;  // 32 bits: the address of the table of road points
inline constexpr uint32_t GAME_MODE = 0x501138;         // byte: 14 hex in the race
inline constexpr uint32_t LINK_MODE = 0x40d826;         // byte: 2 or more in linked play
inline constexpr uint32_t LINKED_RACE = 0x40dc8c;       // byte: not 0 in a linked race
inline constexpr uint32_t CABINET = 0x40d827;           // byte: the number of this cabinet in linked play
inline constexpr uint32_t LINK_BOARD = 0xb00000;        // the link board (+2: the cabinet that the board serves now)

}
