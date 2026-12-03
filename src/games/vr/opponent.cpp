#include "opponent.h"
#include "car_record.h"
#include "../../machine/model1.h"
#include "../../rt/rec_override.h"
#include <algorithm>
#include <bit>
#include <cmath>

// RELODY, level 2: the opponent driver in C++ (opponent.h; docs/STUDY-RELODY2.md has the study of the routine).
//
// OPTION-B: FEC69D, the opponent driver, the whole routine to its return at FECEC4: part 1 (FEC69D to FEC7A6, the line and
// the pace), the link (FEC7A7 to FEC7AF: the pace to +48 and the car in front to R19, or in a pack with the rain module the
// stub and its code in RAM), part 2 (FEC7B0 to FECDD0, the brake and pass logic against the cars in front and behind) and
// part 3 (FECDD1 to FECEC4, the steer and the move along the line). rec::call runs `drive` in place of the recompiled code
// of FEC69D. The recompiled code does no part of the routine.

namespace game::vr {

namespace {

constexpr uint32_t DRIVE = 0xfec69d;       // the routine's first instruction
constexpr uint32_t LINK = 0xfec7a7;        // the first instruction after part 1 (a pack with the rain module: its jump to the stub)
constexpr uint32_t PART2 = 0xfec7b0;       // the first instruction of part 2
constexpr uint32_t PART3 = 0xfecdd1;       // the first instruction of part 3
constexpr uint32_t RETURN = 0xfecec4;      // the return of the routine (rsr), the last instruction of part 3
// FNV-1a hashes of the arcade bytes, so no byte of the program is in this source
constexpr uint32_t PART1_HASH = 0x4963d3a4;   // DRIVE to LINK
constexpr uint32_t LINK_HASH = 0x4e1e73db;    // LINK to PART2
constexpr uint32_t PART2_HASH = 0xada498e2;   // PART2 to PART3
constexpr uint32_t PART3_HASH = 0xbc29e49f;   // PART3 to RETURN, the return included

// The rain module of a pack (extended/vrtools/arcade/weather/handling.py, the site "opp"). The site LINK is `jmp` to a stub in
// the boot ROM and 3 nops. The stub: `cmp.b #1, WEATHER; bne dry; cmp.b #0, SWITCH; be dry; jmp WET; dry: <the two
// instructions of the site>; jmp PART2`. WET, the code of the storm in RAM: `cmp.b #14, GAME_MODE; be race; jmp dry; race:
// cmp.w PLAYER_RECORD, R25; be player; mulf.s #factor, R0; <the two instructions>; jmp PART2; player: jmp dry`. The hashes are
// of these bytes with the addresses that the layout of a pack sets (and the factor) as 0.
constexpr uint32_t RAIN_SITE_HASH = 0xb7f7cc83;   // the 9 bytes of the site, the stub address (+2, 4 bytes) as 0
constexpr uint32_t RAIN_STUB_BYTES = 41;
constexpr uint32_t RAIN_STUB_HASH = 0x2e7bf0d2;   // the stub, the address of WET (+22) as 0
constexpr uint32_t RAIN_STUB_DRY = 26;            // the dry path of the stub
constexpr uint32_t RAIN_WET_BYTES = 55;
constexpr uint32_t RAIN_WET_HASH = 0x5b516775;    // WET, the two jumps to the dry path (+13, +51) and the factor (+29) as 0
constexpr uint32_t WEATHER = 0x502296;            // byte: 1 in rain
constexpr uint32_t STORM_SWITCH = 0x520000;       // byte: not 0 when the code of the storm is in RAM

model1 *active_machine = nullptr;
bool program_matches = false;   // the routine has the arcade bytes (with the site of the rain module, its stub)
uint32_t rain_stub = 0;         // the address of the stub of the rain module, 0 for the arcade bytes at LINK
uint32_t rain_wet = 0;          // the address of WET (in the work RAM)
opponent_counts counts;
opponent_behaviour behaviour;

// Late braking (opponent_behaviour): the pace of a car in a turn, from the corner pace of the TGP (`corner`) and the
// performance number of the car (`own`), both as float bits. The arcade value is min(corner, own).
uint32_t late_brake(model1 &machine, uint32_t car, uint32_t corner, uint32_t own)
{
	const float c = std::bit_cast<float>(corner), o = std::bit_cast<float>(own);
	const uint32_t player = machine.read32(PLAYER_RECORD);
	const int record = car_record_index(car), own_record = car_record_index(player);
	if (!(c < o) || record < 0 || own_record < 0 || record == own_record) return corner;
	const int driver = record < own_record ? record + 1 : record;   // (the numbers of relody_pacer and the championship)
	const auto at = [&](uint32_t r, uint32_t offset) { return std::bit_cast<float>(machine.read32(r + offset)); };
	const float yaw = -float(int16_t(machine.read16(player + car_field::YAW))) * (3.14159265f / 32768.0f);
	const float fx = std::sin(yaw), fz = std::cos(yaw);
	const float dx = at(car, car_field::X) - at(player, car_field::X), dz = at(car, car_field::Z) - at(player, car_field::Z);
	const float share = late_brake_share(behaviour.mistake_opinions[size_t(driver)], dx * fx + dz * fz, dx * fz - dz * fx);
	if (share <= 0) return corner;
	counts.late_brakes++;
	return std::bit_cast<uint32_t>(c + (o - c) * share);
}

// Where a car is for the player, for the behaviour changes (opponent_behaviour). `on` false: the player's car, another
// machine state (no race, a linked race), or a car that is not one of the records of the race.
struct player_view
{
	bool on = false;
	int record = -1, opinion = 0, mistake_opinion = 0;
	float ahead = 0, lateral = 0;
	float px = 0, pz = 0, fx = 0, fz = 1;   // the player's position and heading (fx, fz)
};
player_view view_from_player(model1 &machine, uint32_t car)
{
	player_view v;
	if (machine.read8(GAME_MODE) != 0x14 || machine.read8(LINKED_RACE) != 0) return v;
	const uint32_t player = machine.read32(PLAYER_RECORD);
	const int record = car_record_index(car), own_record = car_record_index(player);
	if (record < 0 || own_record < 0 || record == own_record || record >= race_car_count(machine)) return v;
	const int driver = record < own_record ? record + 1 : record;   // (the numbers of relody_pacer and the championship)
	const auto at = [&](uint32_t r, uint32_t offset) { return std::bit_cast<float>(machine.read32(r + offset)); };
	const float yaw = -float(int16_t(machine.read16(player + car_field::YAW))) * (3.14159265f / 32768.0f);
	v.fx = std::sin(yaw);
	v.fz = std::cos(yaw);
	v.px = at(player, car_field::X);
	v.pz = at(player, car_field::Z);
	const float dx = at(car, car_field::X) - v.px, dz = at(car, car_field::Z) - v.pz;
	v.ahead = dx * v.fx + dz * v.fz;
	v.lateral = dx * v.fz - dz * v.fx;
	v.record = record;
	v.opinion = behaviour.opinions[size_t(driver)];
	v.mistake_opinion = behaviour.mistake_opinions[size_t(driver)];
	v.on = std::fabs(v.lateral) <= 12.0f && v.ahead > -60.0f && v.ahead < 40.0f;
	return v;
}

// The condition flags of the V60, with the arithmetic of MAME's V60 core (src/core/v60_macros.h, third_party/mame/v60).
// The C++ code keeps the same flags as the arcade code, so the caller and an interrupt see the same machine state.
struct flags { uint8_t cy, ov, s, z; };
bool le(const flags &f) { return (f.s ^ f.ov) | f.z; }
bool gt(const flags &f) { return !le(f); }
bool ge(const flags &f) { return !(f.s ^ f.ov); }
bool lt(const flags &f) { return f.s ^ f.ov; }

// dst - src (SUBB, SUBW, SUBL): the compare and the subtract
void sub8(flags &f, uint8_t &dst, uint8_t src)
{
	const unsigned res = unsigned(dst) - unsigned(src);
	f.cy = (res & 0x100) != 0;
	f.ov = ((dst ^ src) & (dst ^ res) & 0x80) != 0;
	f.s = (res & 0x80) != 0;
	f.z = uint8_t(res) == 0;
	dst = uint8_t(res);
}
void sub16(flags &f, uint16_t &dst, uint16_t src)
{
	const unsigned res = unsigned(dst) - unsigned(src);
	f.cy = (res & 0x10000) != 0;
	f.ov = ((dst ^ src) & (dst ^ res) & 0x8000) != 0;
	f.s = (res & 0x8000) != 0;
	f.z = uint16_t(res) == 0;
	dst = uint16_t(res);
}
void sub32(flags &f, uint32_t &dst, uint32_t src)
{
	const uint64_t res = uint64_t(dst) - uint64_t(src);
	f.cy = (res >> 32) & 1;
	f.ov = ((uint64_t(dst) ^ src) & (uint64_t(dst) ^ res) & 0x80000000u) != 0;
	f.s = (res & 0x80000000u) != 0;
	f.z = uint32_t(res) == 0;
	dst = uint32_t(res);
}
// dst + src (ADDW, ADDL)
void add16(flags &f, uint16_t &dst, uint16_t src)
{
	const unsigned res = unsigned(dst) + unsigned(src);
	f.cy = (res & 0x10000) != 0;
	f.ov = ((res ^ src) & (res ^ dst) & 0x8000) != 0;
	f.s = (res & 0x8000) != 0;
	f.z = uint16_t(res) == 0;
	dst = uint16_t(res);
}
void add32(flags &f, uint32_t &dst, uint32_t src)
{
	const uint64_t res = uint64_t(dst) + uint64_t(src);
	f.cy = (res >> 32) & 1;
	f.ov = ((res ^ src) & (res ^ dst) & 0x80000000u) != 0;
	f.s = (res & 0x80000000u) != 0;
	f.z = uint32_t(res) == 0;
	dst = uint32_t(res);
}
// The low half of a register (an instruction of size .h writes only these 16 bits)
void set_low(uint32_t &reg, uint32_t value) { reg = (reg & 0xffff0000u) | (value & 0xffff); }

// DIVH: the low half of a register divided by the low half of another, signed. The result goes to the low half. OV is
// set for 8000 / FFFF. With a divisor of 0, or on that overflow, the value does not change. CY does not change.
void div16(flags &f, uint32_t &reg, uint32_t divisor)
{
	uint16_t value = uint16_t(reg);
	const uint16_t by = uint16_t(divisor);
	f.ov = value == 0x8000 && by == 0xffff;
	if (by && !f.ov) value = uint16_t(int16_t(value) / int16_t(by));
	f.z = value == 0;
	f.s = (value & 0x8000) != 0;
	set_low(reg, value);
}

// in.w [port]: a result of the TGP. The TGP's own program (model1_tgp_lle.cpp) runs on each write until it waits for more
// input, so its result is there. If the port stalls all the same, the arcade instruction runs again after 8 cycles, until
// the result comes: the instructions so far (`n`) and each try go to the cycle count at that time, as in the native code.
uint32_t tgp_result(v60_device &cpu, uint32_t port, int &n, const flags &f)
{
	for (;;) {
		const uint32_t value = cpu.io_read32(port);
		if (!cpu.take_stall()) { n++; return value; }
		uint8_t *psw = cpu.flags_ptr();   // (an interrupt can start: it sees the flags of the arcade code at this point)
		psw[0] = f.cy; psw[1] = f.ov; psw[2] = f.s; psw[3] = f.z;
		rec::runtime_for_overrides.tick(n + 1);
		n = 0;
	}
}

// The state of a C++ part while it runs: the registers, PC, the flags and the count of the arcade instructions.
struct part_run
{
	v60_device &cpu;
	uint32_t *R;
	uint32_t &pc;
	uint8_t *psw;
	flags f;
	int n = 0;   // the arcade instructions that this call stands for (8 cycles each)
	const uint32_t car;
	player_view view;      // (only with a behaviour change on)
	bool corner = false;   // part 1 took the corner pace (a turn)

	explicit part_run(v60_device &c)
		: cpu(c), R(c.reg_ptr()), pc(c.pc_ref()), psw(c.flags_ptr()), f{ psw[0], psw[1], psw[2], psw[3] }, car(R[25]) {}
	// The next arcade instruction: PC first (the host's hooks read it), then the count
	void at(uint32_t address) { pc = address; n++; }
	// in.w [R23] at `address`: a result of the TGP
	uint32_t tgp(uint32_t address) { pc = address; return tgp_result(cpu, R[23], n, f); }
	// mov.w value, [R24] at `address` (an input of the TGP)
	void feed(uint32_t address, uint32_t value) { at(address); cpu.data_write32(R[24], value); }
	// mov.w d[Rn], [R24] at `address`: the read, then the write
	void feed_from(uint32_t address, uint32_t from) { at(address); cpu.data_write32(R[24], cpu.data_read32(from)); }
	uint32_t read32(uint32_t a) { return cpu.data_read32(a); }
	uint16_t read16(uint32_t a) { return cpu.data_read16(a); }
	uint8_t read8(uint32_t a) { return cpu.data_read8(a); }
	void store_flags() { psw[0] = f.cy; psw[1] = f.ov; psw[2] = f.s; psw[3] = f.z; }
};

// cmp: `value` - `by`, only the flags
void cmp32(flags &f, uint32_t value, uint32_t by) { sub32(f, value, by); }
void cmp16(flags &f, uint32_t value, uint32_t by) { uint16_t v = uint16_t(value); sub16(f, v, uint16_t(by)); }
void cmp8(flags &f, uint8_t value, uint8_t by) { sub8(f, value, by); }
// cmpf.s: the float `value` - `by`
void cmpf(flags &f, uint32_t value, uint32_t by)
{
	const float d = std::bit_cast<float>(value) - std::bit_cast<float>(by);
	f.z = d == 0;
	f.s = d < 0;
	f.ov = 0;
	f.cy = 0;
}
// test.w, test.h, test.b
void test32(flags &f, uint32_t v) { f.z = v == 0; f.s = (v & 0x80000000u) != 0; f.cy = 0; f.ov = 0; }
void test16(flags &f, uint32_t v) { f.z = uint16_t(v) == 0; f.s = (v & 0x8000) != 0; f.cy = 0; f.ov = 0; }
void test8(flags &f, uint8_t v) { f.z = v == 0; f.s = (v & 0x80) != 0; f.cy = 0; f.ov = 0; }
// The low half of `reg` op= `value` (sub.h, add.h, and.h): the result in the low half
void sub_low(flags &f, uint32_t &reg, uint32_t value) { uint16_t v = uint16_t(reg); sub16(f, v, uint16_t(value)); set_low(reg, v); }
void add_low(flags &f, uint32_t &reg, uint32_t value) { uint16_t v = uint16_t(reg); add16(f, v, uint16_t(value)); set_low(reg, v); }
void and_low(flags &f, uint32_t &reg, uint32_t value)
{
	const uint16_t v = uint16_t(reg) & uint16_t(value);
	f.ov = 0;
	f.s = (v & 0x8000) != 0;
	f.z = v == 0;
	set_low(reg, v);
}
// cvt.sw: the float to a whole number, with the rounding mode of TKCW (register 44). CY does not change.
uint32_t to_whole(flags &f, uint32_t bits, uint32_t tkcw)
{
	float value = std::bit_cast<float>(bits);
	switch (tkcw & 7) {
	case 0: value = std::round(value); break;
	case 1: value = std::floor(value); break;
	case 2: value = std::ceil(value); break;
	default: value = std::trunc(value); break;
	}
	const uint32_t whole = uint32_t(int64_t(value));
	f.s = (whole & 0x80000000u) != 0;
	f.ov = (f.s && value >= 0.0f) || (!f.s && value <= -1.0f);
	f.z = whole == 0;
	return whole;
}
// cvt.ws: the whole number to a float
uint32_t to_float(flags &f, uint32_t whole)
{
	const float value = float(int32_t(whole));
	const uint32_t bits = std::bit_cast<uint32_t>(value);
	f.ov = 0;
	f.cy = value < 0.0f;
	f.s = (bits & 0x80000000u) != 0;
	f.z = value == 0.0f;
	return bits;
}
// clr1 #1F: CY = bit 31, Z = not CY, then bit 31 is 0 (the size of a float)
void clear_sign(flags &f, uint32_t &reg)
{
	f.cy = (reg >> 31) & 1;
	f.z = !f.cy;
	reg &= 0x7fffffffu;
}

// Part 1 of the opponent driver. R25 is the car record, R24 the TGP's input port, R23 its output port (in the I/O space).
//
// What it does, in the order of the arcade code:
// 1. +1B1 := the car's place in its line + 20 hex (the point two ahead). In linked play this only happens when the byte of
//    the link board (B00002) is the cabinet's own (40D827).
// 2. When the car's road point (+A6) is at or past the road point of its line point, the car goes to the next line point
//    (+E1 adds 10 hex), and after the last point to the first (+E3 is the count of points).
// 3. The pace (R0, which the link at FEC7A7 writes to +48): 0 when bit 8 of the car's flags is set. Else the full pace of
//    the arcade car (2.847) when +1B1 is more than 30 hex ahead of +E1 (one frame after the line goes back to its first
//    point). Else, from the turn of the line at the point two ahead (the change of its heading word +A between this
//    point and the next one, times 4, less 1000 hex), a corner pace from the TGP: 2.847 - turn x 6.7E-5, at most the car's
//    own performance number (+3C). On a straight (a turn of 1000 hex or less) the pace is the performance number.
// The other outputs are registers that the rest of the routine reads: R10 and R11 (x and z of the point two ahead), R12
// and R13 (the same), R20 (the address of that point), R21 and R22 (its road point).
void part1(part_run &s)
{
	v60_device &cpu = s.cpu;
	uint32_t *R = s.R;
	uint32_t &pc = s.pc;
	flags &f = s.f;
	int &n = s.n;
	const uint32_t car = s.car;

	// 1. The point two ahead
	pc = 0xfec69d; R[20] = cpu.data_read16(car + car_field::LINE_PLACE);
	pc = 0xfec6a2;
	uint8_t link = cpu.data_read8(LINK_MODE);
	sub8(f, link, 1);
	n += 3;
	bool mark = true;
	if (!le(f)) {   // (40D826 is 2 or more: linked play)
		pc = 0xfec6ad; R[27] = LINK_BOARD;
		pc = 0xfec6b4;
		const uint8_t own = cpu.data_read8(CABINET);
		uint8_t board = cpu.data_read8(R[27] + 2);
		sub8(f, board, own);
		n += 3;
		if (!f.z) { mark = false; n++; }
	}
	if (mark) {
		pc = 0xfec6c1; set_low(R[1], R[20]);
		pc = 0xfec6c4;
		uint16_t ahead = uint16_t(R[1]);
		add16(f, ahead, 0x20);
		set_low(R[1], ahead);
		pc = 0xfec6c9; cpu.data_write16(car + car_field::TWO_AHEAD, uint16_t(R[1]));
		n += 3;
	}

	// 2. The line point and the road point
	pc = 0xfec6ce; add32(f, R[20], cpu.data_read32(car + car_field::LINE));
	pc = 0xfec6d3; R[0] = cpu.data_read16(R[20] + line::ROAD_POINT);
	pc = 0xfec6d7;
	{
		const uint64_t product = uint64_t(int64_t(int32_t(R[0])) * 8);
		R[0] = uint32_t(product);
		f.z = R[0] == 0;
		f.s = (R[0] & 0x80000000u) != 0;
		f.ov = (product >> 32) != 0;
	}
	pc = 0xfec6da; add32(f, R[0], cpu.data_read32(ROAD_POINT_TABLE));
	pc = 0xfec6e1;
	{
		const uint16_t car_point = cpu.data_read16(car + car_field::ROAD_POINT);
		uint16_t line_point = cpu.data_read16(R[0] + road_point::NUMBER);
		sub16(f, line_point, car_point);
	}
	n += 6;
	if (!gt(f)) {   // (the car is at or past the line point)
		pc = 0xfec6eb;
		uint16_t place = cpu.data_read16(car + car_field::LINE_PLACE);
		add16(f, place, 0x10);
		cpu.data_write16(car + car_field::LINE_PLACE, place);
		pc = 0xfec6f3; set_low(R[1], cpu.data_read16(car + car_field::LINE_POINTS));
		pc = 0xfec6f8;
		{
			const uint16_t points = uint16_t(R[1]);
			f.ov = 0;
			f.cy = ((uint32_t(points) << 4) & 0x10000) != 0;
			const uint16_t bytes = uint16_t(points << 4);
			f.s = (bytes & 0x8000) != 0;
			f.z = bytes == 0;
			set_low(R[1], bytes);
		}
		pc = 0xfec6fb;
		uint16_t past = cpu.data_read16(car + car_field::LINE_PLACE);
		sub16(f, past, uint16_t(R[1]));
		n += 5;
		if (!lt(f)) {   // (past the last point: back to the first)
			pc = 0xfec703;
			uint16_t wrapped = cpu.data_read16(car + car_field::LINE_PLACE);
			sub16(f, wrapped, uint16_t(R[1]));
			cpu.data_write16(car + car_field::LINE_PLACE, wrapped);
			n++;
		}
	}

	// 3. The pace
	pc = 0xfec708; R[0] = 0; f.ov = 0; f.s = 0; f.z = 1;
	pc = 0xfec70b;
	f.cy = (cpu.data_read32(car + car_field::FLAGS) >> 8) & 1;
	f.z = !f.cy;
	n += 3;
	if (f.z) {
		pc = 0xfec713; add32(f, R[20], 0x20);
		pc = 0xfec71a; R[10] = cpu.data_read32(R[20] + line::X);
		pc = 0xfec71e; R[11] = cpu.data_read32(R[20] + line::Z);
		pc = 0xfec722; R[21] = cpu.data_read16(R[20] + line::ROAD_POINT);
		pc = 0xfec726; R[22] = cpu.data_read16(R[20] + line::ROAD_POINT);
		R[12] = R[10];
		R[13] = R[11];
		pc = 0xfec730; set_low(R[2], cpu.data_read16(car + car_field::TWO_AHEAD));
		pc = 0xfec735;
		{
			uint16_t lead = uint16_t(R[2]);
			sub16(f, lead, cpu.data_read16(car + car_field::LINE_PLACE));
			set_low(R[2], lead);
			uint16_t compared = lead;
			sub16(f, compared, 0x30);
		}
		n += 11;
		if (!le(f)) {
			R[0] = 0x403638da;   // (2.847, the performance number of the arcade car)
			n += 2;
		} else {
			pc = 0xfec74c; R[1] = uint32_t(int32_t(int16_t(cpu.data_read16(R[20] + 8 * line::POINT_BYTES + line::HEADING))));
			pc = 0xfec751; R[0] = uint32_t(int32_t(int16_t(cpu.data_read16(R[20] + line::HEADING))));
			sub32(f, R[1], R[0]);
			{   // sha.w #2: the turn times 4
				const uint32_t value = R[1];
				f.ov = (value & 0x80000000u) ? (value & 0xc0000000u) != 0xc0000000u : (value & 0xc0000000u) != 0;
				f.cy = (value >> 30) & 1;
				R[1] = value << 2;
				f.s = (R[1] & 0x80000000u) != 0;
				f.z = R[1] == 0;
			}
			n += 5;
			if (!ge(f)) {   // (neg.w: the size of the turn)
				const int32_t value = int32_t(R[1]);
				const uint64_t res = uint64_t(0) - uint64_t(int64_t(value));
				f.ov = ((uint64_t(int64_t(value)) & res) & 0x80000000u) != 0;
				f.s = (res & 0x80000000u) != 0;
				f.z = uint32_t(res) == 0;
				R[1] = uint32_t(res);
				f.cy = R[1] != 0;
				n++;
			}
			pc = 0xfec761; sub32(f, R[1], 0x1000);
			n += 2;
			if (le(f)) {   // (a straight: the car's own performance number)
				pc = 0xfec7a3; R[0] = cpu.data_read32(car + car_field::PERFORMANCE);
				n++;
			} else {
				pc = 0xfec76b;
				s.corner = true;
				{
					const float turn = float(int32_t(R[1]));
					R[1] = std::bit_cast<uint32_t>(turn);
					f.ov = 0;
					f.cy = turn < 0.0f;
					f.s = (R[1] & 0x80000000u) != 0;
					f.z = turn == 0.0f;
				}
				// The TGP: turn x 6.7E-5 (function 0100), then 2.847 less that (function 0080)
				pc = 0xfec76f; cpu.data_write32(R[24], 0x01000000);
				pc = 0xfec777; cpu.data_write32(R[24], 0x388cccd1);
				pc = 0xfec77f; cpu.data_write32(R[24], R[1]);
				n += 4;
				pc = 0xfec782; R[1] = tgp_result(cpu, R[23], n, f);
				pc = 0xfec785; cpu.data_write32(R[24], 0x00800000);
				pc = 0xfec78d; cpu.data_write32(R[24], 0x403638da);
				pc = 0xfec795; cpu.data_write32(R[24], R[1]);
				n += 3;
				pc = 0xfec798; R[0] = tgp_result(cpu, R[23], n, f);
				pc = 0xfec79b;
				{
					const float difference = std::bit_cast<float>(cpu.data_read32(car + car_field::PERFORMANCE)) - std::bit_cast<float>(R[0]);
					f.z = difference == 0;
					f.s = difference < 0;
					f.ov = 0;
					f.cy = 0;
				}
				n += 2;   // (with the 4, 1, 3 and 1 above: 11 instructions)
				if (!ge(f)) {   // (the corner pace is above the car's own number)
					pc = 0xfec7a3; R[0] = cpu.data_read32(car + car_field::PERFORMANCE);
					n++;
				} else if (behaviour.mistakes) {
					// Level 2, late braking: not the arcade's value. Only R0 changes (the flags after part 1 are not read).
					R[0] = late_brake(*active_machine, car, R[0], active_machine->read32(car + car_field::PERFORMANCE));
				}
			}
		}
	}

}

// Part 3 of the opponent driver: steer and move (FECDD1 to the return at FECEC4). R25 is the car record, R24 and R23 the ports of the TGP, R10
// and R11 the target point (x and z) of part 1 and part 2, R20 the address of the line point two ahead (part 1).
//
// What it does, in the order of the arcade code:
// 1. The TGP gives the distance from the car (+1E, +26) to the target point (function 2180). Then function 0180 with that
//    distance and the speed of the car (+44) gives the count of frames for the turn: a whole number, 1 or more. When bit 0
//    or bit 5 of +140 is set, the count is 2 (a faster turn).
// 2. The TGP gives the heading from the car to the target point (function 0780). The yaw (+36) turns toward it by the
//    difference divided by the count, and +2C gets the new yaw. The pitch (+2A) and the roll (+2E) go toward the values of
//    the line point (+8 and +C of R20) in the same way.
// 3. The movement of this frame along the new yaw and the speed: x (+C1, function 0E80) and z (+C9, function 0F00). The
//    TGP adds each one to the position (function 0000), and the sums go back to +1E and +26.
// 4. The return to the caller (rsr).
void part3(part_run &s)
{
	v60_device &cpu = s.cpu;
	uint32_t *R = s.R;
	uint32_t &pc = s.pc;
	flags &f = s.f;
	int &n = s.n;
	const uint32_t car = s.car;

	// 1. The distance to the target point, and the count of frames for the turn
	pc = 0xfecdd1; cpu.data_write32(R[24], 0x21800000);
	pc = 0xfecdd9; cpu.data_write32(R[24], cpu.data_read32(car + car_field::X));
	pc = 0xfecdde; cpu.data_write32(R[24], cpu.data_read32(car + car_field::Z));
	pc = 0xfecde3; cpu.data_write32(R[24], R[10]);
	pc = 0xfecde6; cpu.data_write32(R[24], R[11]);
	n += 5;
	pc = 0xfecde9; R[0] = tgp_result(cpu, R[23], n, f);
	pc = 0xfecdec; cpu.data_write32(R[24], 0x01800000);
	pc = 0xfecdf4; cpu.data_write32(R[24], R[0]);
	pc = 0xfecdf7; cpu.data_write32(R[24], cpu.data_read32(car + car_field::PHYSICS_SPEED));
	n += 3;
	pc = 0xfecdfc; R[21] = tgp_result(cpu, R[23], n, f);
	pc = 0xfecdff;
	{   // cvt.sw: the float to a whole number, with the rounding mode in TKCW (register 44). CY does not change.
		float value = std::bit_cast<float>(R[21]);
		switch (R[44] & 7) {
		case 0: value = std::round(value); break;
		case 1: value = std::floor(value); break;
		case 2: value = std::ceil(value); break;
		default: value = std::trunc(value); break;
		}
		R[21] = uint32_t(int64_t(value));
		f.s = (R[21] & 0x80000000u) != 0;
		f.ov = (f.s && value >= 0.0f) || (!f.s && value <= -1.0f);
		f.z = R[21] == 0;
	}
	pc = 0xfece03;   // test.h R21
	f.z = uint16_t(R[21]) == 0;
	f.s = (R[21] & 0x8000) != 0;
	f.cy = 0;
	f.ov = 0;
	n += 3;   // (cvt.sw, test.h, bgt)
	if (!gt(f)) { pc = 0xfece08; set_low(R[21], 1); n++; }
	pc = 0xfece0b; set_low(R[0], cpu.data_read16(car + car_field::STATE));
	pc = 0xfece10;
	{   // and.h #21, R0. CY does not change.
		const uint16_t bits = uint16_t(R[0]) & 0x21;
		f.ov = 0;
		f.s = (bits & 0x8000) != 0;
		f.z = bits == 0;
		set_low(R[0], bits);
	}
	n += 3;   // (mov.h, and.h, be)
	if (!f.z) { pc = 0xfece18; set_low(R[21], 2); n++; }
	if (behaviour.mistakes && s.corner && s.view.on && s.view.mistake_opinion <= -12 && wide_window(behaviour.frame, s.view.record)) {
		// Level 2, mistakes: going wide. Not the arcade's value: the turn of the yaw takes 2 times as many frames.
		set_low(R[21], uint16_t(R[21]) * 2u);
		counts.wide++;
	}

	// 2. The heading to the target point, and the turn of the yaw, the pitch and the roll
	pc = 0xfece1b; cpu.data_write32(R[24], 0x07800000);
	pc = 0xfece23; cpu.data_write32(R[24], R[11]);
	pc = 0xfece26; cpu.data_write32(R[24], cpu.data_read32(car + car_field::X));
	pc = 0xfece2b; cpu.data_write32(R[24], cpu.data_read32(car + car_field::Z));
	pc = 0xfece30; cpu.data_write32(R[24], R[10]);
	n += 5;
	pc = 0xfece33; R[4] = tgp_result(cpu, R[23], n, f);
	// div.h R21 at `at`, then add.h of the result to the field at `at` + 3
	const auto toward = [&](uint32_t &difference, uint32_t field, uint32_t at) {
		pc = at; div16(f, difference, R[21]);
		pc = at + 3;
		uint16_t value = cpu.data_read16(car + field);
		add16(f, value, uint16_t(difference));
		cpu.data_write16(car + field, value);
	};
	pc = 0xfece36;
	{
		uint16_t turn = uint16_t(R[4]);
		sub16(f, turn, cpu.data_read16(car + car_field::YAW));
		set_low(R[4], turn);
	}
	toward(R[4], 0x36, 0xfece3a);
	pc = 0xfece41; cpu.data_write16(car + car_field::DRAWN_YAW, cpu.data_read16(car + car_field::YAW));
	pc = 0xfece47; set_low(R[1], cpu.data_read16(car + car_field::PITCH));
	pc = 0xfece4b; set_low(R[2], cpu.data_read16(R[20] + line::PITCH));
	pc = 0xfece4f;
	{
		uint16_t step = uint16_t(R[2]);
		sub16(f, step, uint16_t(R[1]));
		set_low(R[2], step);
	}
	toward(R[2], 0x2a, 0xfece52);
	pc = 0xfece59; set_low(R[1], cpu.data_read16(car + car_field::ROLL));
	pc = 0xfece5d; set_low(R[2], cpu.data_read16(R[20] + line::ROLL));
	pc = 0xfece61;
	{
		uint16_t step = uint16_t(R[2]);
		sub16(f, step, uint16_t(R[1]));
		set_low(R[2], step);
	}
	toward(R[2], 0x2e, 0xfece64);
	n += 14;   // (sub.h, div.h, add.h, mov.h to +2C, then two times: mov.h, mov.h, sub.h, div.h, add.h)

	// 3. The movement along the new yaw, added to the position
	pc = 0xfece6b; R[0] = uint32_t(int32_t(int16_t(cpu.data_read16(car + car_field::YAW))));
	pc = 0xfece6f;
	{   // neg.w R0, R0: SUBL from 0, then CY = the result is not 0
		const int32_t value = int32_t(R[0]);
		const uint64_t res = uint64_t(0) - uint64_t(int64_t(value));
		f.ov = ((uint64_t(int64_t(value)) & res) & 0x80000000u) != 0;
		f.s = (res & 0x80000000u) != 0;
		f.z = uint32_t(res) == 0;
		R[0] = uint32_t(res);
		f.cy = R[0] != 0;
	}
	pc = 0xfece72; R[1] = cpu.data_read32(car + car_field::PHYSICS_SPEED);
	pc = 0xfece76; cpu.data_write32(R[24], 0x0e800000);
	pc = 0xfece7e; cpu.data_write32(R[24], uint32_t(int32_t(int16_t(R[0]))));
	pc = 0xfece81; cpu.data_write32(R[24], R[1]);
	n += 6;
	pc = 0xfece84; R[2] = tgp_result(cpu, R[23], n, f);
	pc = 0xfece87; cpu.data_write32(car + car_field::MOVE_X, R[2]);
	pc = 0xfece8c; cpu.data_write32(R[24], 0);
	pc = 0xfece90; cpu.data_write32(R[24], R[2]);
	pc = 0xfece93; cpu.data_write32(R[24], cpu.data_read32(car + car_field::X));
	n += 4;
	pc = 0xfece98;
	{
		const uint32_t x = tgp_result(cpu, R[23], n, f);
		cpu.data_write32(car + car_field::X, x);
	}
	pc = 0xfece9d; cpu.data_write32(R[24], 0x0f000000);
	pc = 0xfecea5; cpu.data_write32(R[24], uint32_t(int32_t(int16_t(R[0]))));
	pc = 0xfecea8; cpu.data_write32(R[24], R[1]);
	n += 3;
	pc = 0xfeceab; R[2] = tgp_result(cpu, R[23], n, f);
	pc = 0xfeceae; cpu.data_write32(car + car_field::MOVE_Z, R[2]);
	pc = 0xfeceb3; cpu.data_write32(R[24], 0);
	pc = 0xfeceb7; cpu.data_write32(R[24], R[2]);
	pc = 0xfeceba; cpu.data_write32(R[24], cpu.data_read32(car + car_field::Z));
	n += 4;
	pc = 0xfecebf;
	{
		const uint32_t z = tgp_result(cpu, R[23], n, f);
		cpu.data_write32(car + car_field::Z, z);
	}

	// 4. rsr: back to the caller (58 to 60 instructions in all)
	pc = RETURN;
	const uint32_t back = cpu.data_read32(R[31]);
	R[31] += 4;
	n++;
	pc = back;
}

// Part 2, the start of each pass (FEC7CA to FEC8FB; the second pass at +30F): the TGP gives the distance to the neighbour
// R19 (function 2180) as a whole number in R14. When the neighbour is the player and both cars are within 5 of the middle
// of the road (+ED, +F1, function 0080), the lane: the road points after the target point (R20) give a lane number 0 to 7
// (the sum of 7 values modulo the count, `rem.h`). R21 gets the first lane value less that number and R22 that plus 7.
// Then R15 is the side difference to the neighbour (function 0080 with +F5) plus 3 x the difference of the lanes (+30),
// R16 its size and R17 its size as a whole number. Else R15 is only the side difference (+F5).
void pass_start(part_run &s, uint32_t d)
{
	uint32_t *R = s.R;
	flags &f = s.f;
	s.feed(0xfec7ca + d, 0x21800000);
	s.feed_from(0xfec7d2 + d, s.car + car_field::X);
	s.feed_from(0xfec7d7 + d, s.car + car_field::Z);
	s.feed_from(0xfec7dc + d, R[19] + car_field::X);
	s.feed_from(0xfec7e1 + d, R[19] + car_field::Z);
	R[14] = s.tgp(0xfec7e6 + d);
	s.at(0xfec7e9 + d); R[14] = to_whole(f, R[14], R[44]);
	s.at(0xfec7ed + d); R[0] = s.read32(PLAYER_RECORD);
	s.at(0xfec7f4 + d);
	{
		const uint8_t theirs = s.read8(R[19] + car_field::ID);
		cmp8(f, s.read8(R[0] + car_field::ID), theirs);
	}
	s.at(0xfec7fa + d);   // bne
	bool lanes = f.z;
	if (lanes) {
		s.feed(0xfec7fd + d, 0x00800000);
		s.feed_from(0xfec805 + d, R[19] + car_field::MIDDLE_A);
		s.feed_from(0xfec80b + d, R[19] + car_field::MIDDLE_B);
		R[0] = s.tgp(0xfec811 + d);
		s.at(0xfec814 + d); cmpf(f, R[0], 0x40a00000);
		s.at(0xfec81c + d);   // bge
		lanes = lt(f);
	}
	if (lanes) {
		s.feed(0xfec81f + d, 0x00800000);
		s.feed_from(0xfec827 + d, s.car + car_field::MIDDLE_A);
		s.feed_from(0xfec82d + d, s.car + car_field::MIDDLE_B);
		R[0] = s.tgp(0xfec833 + d);
		s.at(0xfec836 + d); cmpf(f, R[0], 0x40a00000);
		s.at(0xfec83e + d);   // bge
		lanes = lt(f);
	}
	if (lanes) {
		s.at(0xfec841 + d); R[1] = s.read16(R[20] + line::ROAD_POINT);
		s.at(0xfec845 + d);
		{   // mul.w #8, R1
			const uint64_t product = uint64_t(int64_t(int32_t(R[1])) * 8);
			R[1] = uint32_t(product);
			f.z = R[1] == 0;
			f.s = (R[1] & 0x80000000u) != 0;
			f.ov = (product >> 32) != 0;
		}
		s.at(0xfec848 + d); add32(f, R[1], s.read32(ROAD_POINT_TABLE));
		s.at(0xfec84f + d); R[0] = 0; f.ov = 0; f.s = 0; f.z = 1;   // xor.w R0, R0
		for (uint32_t k = 0; k < 7; k++) {   // add.h C[R1], R0 to add.h 3C[R1], R0
			s.at(0xfec852 + d + 4 * k);
			add_low(f, R[0], s.read16(R[1] + road_point::BYTES * (k + 1) + road_point::NUMBER));
		}
		s.at(0xfec86e + d);
		{   // rem.h 4[R1], R0
			const uint16_t by = s.read16(R[1] + road_point::NUMBER);
			uint16_t value = uint16_t(R[0]);
			f.ov = 0;
			if (by) value = uint16_t(int16_t(value) % int16_t(by));
			f.z = value == 0;
			f.s = (value & 0x8000) != 0;
			set_low(R[0], value);
		}
		s.at(0xfec872 + d);   // blt
		lanes = !lt(f);
	}
	if (lanes) {
		s.at(0xfec875 + d); cmp16(f, R[0], 7);
		s.at(0xfec878 + d);   // bgt
		lanes = !gt(f);
	}
	if (lanes) {
		s.at(0xfec87b + d); sub_low(f, R[21], R[0]);
		s.at(0xfec87e + d); set_low(R[22], R[21]);
		s.at(0xfec881 + d); add_low(f, R[22], 7);
		s.at(0xfec884 + d); R[0] = s.read16(R[19] + car_field::LANE);
		s.at(0xfec888 + d); R[1] = s.read16(s.car + car_field::LANE);
		s.at(0xfec88c + d); sub_low(f, R[0], R[21]);
		s.at(0xfec88f + d); sub_low(f, R[1], R[21]);
		s.at(0xfec892 + d); and_low(f, R[0], 7);
		s.at(0xfec895 + d); and_low(f, R[1], 7);
		s.at(0xfec898 + d); sub_low(f, R[0], R[1]);
		s.at(0xfec89b + d);
		{   // mul.h #3, R0
			const uint32_t product = uint32_t(int32_t(int16_t(uint16_t(R[0]))) * 3);
			const uint16_t low = uint16_t(product);
			f.z = low == 0;
			f.s = (low & 0x8000) != 0;
			f.ov = (product >> 16) != 0;
			set_low(R[0], low);
		}
		s.at(0xfec89e + d); R[0] = to_float(f, R[0]);
		s.feed(0xfec8a2 + d, 0x00800000);
		s.feed_from(0xfec8aa + d, R[19] + car_field::SIDE);
		s.feed_from(0xfec8b0 + d, s.car + car_field::SIDE);
		R[15] = s.tgp(0xfec8b6 + d);
		s.feed(0xfec8b9 + d, 0);
		s.feed(0xfec8bd + d, R[0]);
		s.feed(0xfec8c0 + d, R[15]);
		R[15] = s.tgp(0xfec8c3 + d);
		s.at(0xfec8c6 + d); R[16] = R[15];
		s.at(0xfec8c9 + d); clear_sign(f, R[16]);
		s.at(0xfec8d0 + d); R[17] = to_whole(f, R[16], R[44]);
		s.at(0xfec8d4 + d);   // br
	} else {
		s.feed(0xfec8d7 + d, 0x00800000);
		s.feed_from(0xfec8df + d, R[19] + car_field::SIDE);
		s.feed_from(0xfec8e5 + d, s.car + car_field::SIDE);
		R[15] = s.tgp(0xfec8eb + d);
		s.at(0xfec8ee + d); R[16] = R[15];
		s.at(0xfec8f1 + d); clear_sign(f, R[16]);
		s.at(0xfec8f8 + d); R[17] = to_whole(f, R[16], R[44]);
	}
}

// Part 2, the new target point (FEC95C to FECA4C; the second pass at +347 and +34C). `side` is the register that chooses
// the side (R15 in the first pass, R18 in the second). The TGP gives the 12 lane values of the road point (function 0C00)
// for the lane R21 (side 0 or more) or R22 (a negative side), and the target point R10, R11 is the point of that lane.
// Then the TGP moves the target point by the side difference R16 with the factor `factor` (function 0180, then the
// functions 1200 to 1480 with R12, R13 and the old target point).
void new_target(part_run &s, uint32_t side, uint32_t factor_at, uint32_t factor, uint32_t d1, uint32_t d2)
{
	uint32_t *R = s.R;
	flags &f = s.f;
	s.at(0xfec95c + d1); test32(f, side);
	s.at(0xfec95e + d1);   // blt
	const bool left = lt(f);
	const uint32_t first = left ? 0xfec999 + d1 : 0xfec961 + d1;
	s.feed(first, 0x0c000000);
	s.feed(first + 8, left ? R[22] : R[21]);
	for (int k = 0; k < 12; k++) R[k] = s.tgp(first + 11 + 3 * uint32_t(k));
	s.at(first + 47); R[10] = left ? R[3] : R[0];
	s.at(first + 50); R[11] = left ? R[5] : R[2];
	if (!left) s.at(0xfec996 + d1);   // br
	s.feed(0xfec9ce + d1, 0x01800000);
	s.feed(0xfec9d6 + d1, R[16]);
	s.feed(factor_at, factor);
	R[0] = s.tgp(0xfec9dc + d2);
	s.feed(0xfec9df + d2, 0x12000000);
	s.feed(0xfec9e7 + d2, R[12]);
	s.feed(0xfec9ea + d2, 0x13800000);
	s.feed(0xfec9f2 + d2, R[10]);
	s.feed(0xfec9f5 + d2, 0x14000000);
	s.feed(0xfec9fd + d2, R[0]);
	s.feed(0xfeca00 + d2, 0x13000000);
	s.feed(0xfeca08 + d2, R[10]);
	s.feed(0xfeca0b + d2, 0x12800000);
	R[10] = s.tgp(0xfeca13 + d2);
	s.feed(0xfeca16 + d2, 0x12000000);
	s.feed(0xfeca1e + d2, R[13]);
	s.feed(0xfeca21 + d2, 0x13800000);
	s.feed(0xfeca29 + d2, R[11]);
	s.feed(0xfeca2c + d2, 0x14000000);
	s.feed(0xfeca34 + d2, R[0]);
	s.feed(0xfeca37 + d2, 0x13000000);
	s.feed(0xfeca3f + d2, R[11]);
	s.feed(0xfeca42 + d2, 0x12800000);
	R[11] = s.tgp(0xfeca4a + d2);
}

// Part 2, the end of each pass (FECA4D to FECA84; the second pass at +34C): when the neighbour is very close (R14 6 or
// less), and the difference of the yaws is on the side of R15 and 1800 hex or less, the yaw turns away by a quarter of it.
void nudge_yaw(part_run &s, uint32_t d)
{
	uint32_t *R = s.R;
	flags &f = s.f;
	s.at(0xfeca4d + d); cmp32(f, R[14], 6);
	s.at(0xfeca50 + d);   // bgt
	if (gt(f)) return;
	s.at(0xfeca53 + d); set_low(R[0], s.read16(R[19] + car_field::YAW));
	s.at(0xfeca57 + d); sub_low(f, R[0], s.read16(s.car + car_field::YAW));
	s.at(0xfeca5b + d); test32(f, R[15]);
	s.at(0xfeca5d + d);   // bgt
	if (!gt(f)) {
		s.at(0xfeca60 + d); cmp16(f, R[0], 0xe800);
		s.at(0xfeca65 + d);   // blt
		if (lt(f)) return;
		s.at(0xfeca68 + d); test16(f, R[0]);
		s.at(0xfeca6a + d);   // bgt
		if (gt(f)) return;
		s.at(0xfeca6d + d);   // br
	} else {
		s.at(0xfeca70 + d); cmp16(f, R[0], 0x1800);
		s.at(0xfeca75 + d);   // bgt
		if (gt(f)) return;
		s.at(0xfeca78 + d); test16(f, R[0]);
		s.at(0xfeca7a + d);   // blt
		if (lt(f)) return;
	}
	s.at(0xfeca7d + d);
	{   // sha.h #FE, R0: an arithmetic shift right by 2
		const uint16_t value = uint16_t(R[0]);
		f.ov = 0;
		f.cy = (value >> 1) & 1;
		const uint16_t shifted = uint16_t(int16_t(value) >> 2);
		f.z = shifted == 0;
		f.s = (shifted & 0x8000) != 0;
		set_low(R[0], shifted);
	}
	s.at(0xfeca81 + d);
	uint16_t yaw = s.read16(s.car + car_field::YAW);
	add16(f, yaw, uint16_t(R[0]));
	s.cpu.data_write16(s.car + car_field::YAW, yaw);
}

// R19 := the record at 40C900 when R19 is the player's record (cmp.w 501320, R19; bne; mov.w 40C900, R19)
void not_the_player(part_run &s, uint32_t at)
{
	s.at(at); cmp32(s.f, s.R[19], s.read32(PLAYER_RECORD));
	s.at(at + 7);   // bne
	if (s.f.z) { s.at(at + 10); s.R[19] = s.read32(PLAYER_STAND_IN); }
}

// One pass of the brake and pass logic against the neighbour in R19: the first pass (`second` false) against the car in
// front (+19C), the second against the car behind (+198). Each pass first tests bit 1 of +140 (test1 #1), and ends
// without a change when it is 0. Returns false when the routine goes to part 3 at once (the second pass: the neighbour of
// the first pass is the player, by the id byte +4).
//
// The first pass, after pass_start: near the neighbour (R14 at most 7, or 20 against a linked player that is on the
// track), when the neighbour is not slower or is near enough to the side (R17 at most R1), it takes a new target point.
// The second pass: near a car behind that is faster and to the side (R14 5 to 23 hex, R17 at most 3, the speed above
// 64 hex), the pace +48 changes by the difference of the two paces, scaled by the distance (function 0080, sclf.s,
// function 0000). Then the same test of a new target point, with other limits.
bool pass(part_run &s, bool second)
{
	uint32_t *R = s.R;
	flags &f = s.f;
	const auto bit1_of_flags = [&](uint32_t at) {   // test1 #1, 140[R25]; be: true when the bit is set
		s.at(at);
		f.cy = (s.read32(s.car + car_field::STATE) >> 1) & 1;
		f.z = !f.cy;
		s.at(at + 6);
		return !f.z;
	};
	if (!second) {
		not_the_player(s, 0xfec7b0);
		if (!bit1_of_flags(0xfec7c1)) return true;
		pass_start(s, 0);
		s.at(0xfec8fc); R[0] = 7;
		s.at(0xfec8ff); R[1] = 2;
		s.at(0xfec902); R[18] = 0x40200000;
		s.at(0xfec909); R[2] = s.read32(PLAYER_RECORD);
		s.at(0xfec910);
		{
			const uint8_t theirs = s.read8(R[19] + car_field::ID);
			cmp8(f, s.read8(R[2] + car_field::ID), theirs);
		}
		s.at(0xfec916);   // bne
		if (f.z) {
			s.at(0xfec919); cmp8(f, s.read8(LINK_MODE), 1);
			s.at(0xfec921);   // ble
			if (!le(f)) {
				counts.linked_checks++;
				s.at(0xfec924); R[0] = 0;
				s.at(0xfec927); test8(f, s.read8(R[19] + car_field::LINK_RACING));
				s.at(0xfec92b);   // be
				if (!f.z) {
					counts.linked_limits++;
					s.at(0xfec92e); R[0] = 0x14;
					s.at(0xfec935); R[1] = 5;
					s.at(0xfec938); R[18] = 0x40b00000;
				}
			}
		}
		s.at(0xfec93f); cmp32(f, R[14], R[0]);
		s.at(0xfec942);   // bgt
		if (gt(f)) return true;
		bool target = true;
		s.at(0xfec945); cmp32(f, R[14], 5);
		s.at(0xfec948);   // ble
		if (!le(f)) {
			s.at(0xfec94b); R[0] = s.read32(R[19] + car_field::SPEED);
			s.at(0xfec94f); sub32(f, R[0], s.read32(s.car + car_field::SPEED));
			s.at(0xfec953);   // ble
			target = !le(f);
		}
		if (target) {
			s.at(0xfec956); cmp32(f, R[17], R[1]);
			s.at(0xfec959);   // bgt
			target = !gt(f);
		}
		if (target) new_target(s, R[15], 0xfec9d9, R[18], 0, 0);
		nudge_yaw(s, 0);
		return true;
	}

	s.at(0xfeca85); R[0] = s.read32(PLAYER_RECORD);
	s.at(0xfeca8c);
	{
		const uint8_t theirs = s.read8(R[19] + car_field::ID);
		cmp8(f, s.read8(R[0] + car_field::ID), theirs);
	}
	s.at(0xfeca92);   // be
	if (f.z) return false;
	s.at(0xfeca95); R[19] = s.read32(s.car + car_field::CAR_BEHIND);
	s.at(0xfeca9a); R[18] = s.read32(R[19] + car_field::CAR_BEHIND);
	s.at(0xfeca9f); cmp32(f, R[18], s.read32(PLAYER_RECORD));
	s.at(0xfecaa6);   // bne
	if (f.z) {   // (the car behind the car behind is the player: take the player when it is at most 4 road points ahead)
		s.at(0xfecaa9); set_low(R[0], s.read16(R[18] + car_field::ROAD_POINT));
		s.at(0xfecaae); sub_low(f, R[0], s.read16(s.car + car_field::ROAD_POINT));
		s.at(0xfecab3);   // blt
		if (!lt(f)) {
			s.at(0xfecab6); cmp16(f, R[0], 4);
			s.at(0xfecab9);   // bgt
			if (!gt(f)) { s.at(0xfecabc); R[19] = R[18]; }
		}
	}
	not_the_player(s, 0xfecabf);
	if (!bit1_of_flags(0xfecad0)) return false;
	pass_start(s, 0x30f);
	bool brake = true;
	s.at(0xfecc0b); cmp32(f, R[14], 0x23);
	s.at(0xfecc12);   // bgt
	brake = !gt(f);
	if (brake) {
		s.at(0xfecc15); cmp32(f, R[14], 4);
		s.at(0xfecc18);   // ble
		brake = !le(f);
	}
	if (brake) {
		s.at(0xfecc1b); R[0] = s.read32(R[19] + car_field::SPEED);
		s.at(0xfecc1f); sub32(f, R[0], s.read32(s.car + car_field::SPEED));
		s.at(0xfecc23);   // bgt
		brake = !gt(f);
	}
	if (brake) {
		s.at(0xfecc26); cmp32(f, R[17], 3);
		s.at(0xfecc29);   // bgt
		brake = !gt(f);
	}
	if (brake) {
		s.at(0xfecc2c); cmp32(f, s.read32(s.car + car_field::SPEED), 0x64);
		s.at(0xfecc35);   // ble
		brake = !le(f);
	}
	if (brake) {
		s.feed(0xfecc38, 0x00800000);
		s.feed_from(0xfecc40, R[19] + car_field::PHYSICS_SPEED);
		s.feed_from(0xfecc45, s.car + car_field::PHYSICS_SPEED);
		R[0] = s.tgp(0xfecc4a);
		s.at(0xfecc4d); set_low(R[1], 0x23);
		s.at(0xfecc52); sub_low(f, R[1], R[14]);
		s.at(0xfecc55);
		{   // shl.h #FE, R1: a logical shift right by 2
			const uint16_t value = uint16_t(R[1]);
			f.cy = (value >> 1) & 1;
			f.ov = 0;
			const uint16_t shifted = uint16_t(value >> 2);
			f.z = shifted == 0;
			f.s = (shifted & 0x8000) != 0;
			set_low(R[1], shifted);
		}
		s.at(0xfecc59);
		{   // sclf.s R1, R0: R0 times 2 to the power R1 (a negative R1 divides)
			const uint16_t by = uint16_t(R[1]);
			float value = std::bit_cast<float>(R[0]);
			if (int16_t(by) < 0) value /= 1 << -int16_t(by);
			else value *= 1 << by;
			R[0] = std::bit_cast<uint32_t>(value);
			f.ov = 0;
			f.cy = 0;
			f.s = (R[0] & 0x80000000u) != 0;
			f.z = R[0] == 0;
		}
		s.feed(0xfecc5d, 0);
		s.at(0xfecc61);
		const uint32_t before = s.read32(s.car + car_field::PACE);
		s.cpu.data_write32(R[24], before);
		s.feed(0xfecc66, R[0]);
		uint32_t pace = s.tgp(0xfecc69);
		if (behaviour.attack && s.view.on && s.view.opinion <= -12 && s.view.ahead <= 0 &&
			std::bit_cast<float>(pace) < std::bit_cast<float>(before)) {
			pace = before;   // (level 2, attack: not the arcade's value; the pace stays)
			counts.no_lift++;
		}
		s.cpu.data_write32(s.car + car_field::PACE, pace);
	}
	s.at(0xfecc6e); R[18] = R[15];
	s.at(0xfecc71); cmp32(f, R[17], 6);
	s.at(0xfecc74);   // bgt
	if (gt(f)) { nudge_yaw(s, 0x34c); return true; }
	s.at(0xfecc77); cmp32(f, R[14], 0xa);
	s.at(0xfecc7a);   // ble
	if (!le(f)) {
		s.at(0xfecc7d); R[0] = s.read32(R[19] + car_field::SPEED);
		s.at(0xfecc81); sub32(f, R[0], s.read32(s.car + car_field::SPEED));
		s.at(0xfecc85);   // bgt
		if (gt(f)) { nudge_yaw(s, 0x34c); return true; }
		s.at(0xfecc88);
		{   // neg.w R0, R0
			const int32_t value = int32_t(R[0]);
			const uint64_t res = uint64_t(0) - uint64_t(int64_t(value));
			f.ov = ((uint64_t(int64_t(value)) & res) & 0x80000000u) != 0;
			f.s = (res & 0x80000000u) != 0;
			f.z = uint32_t(res) == 0;
			R[0] = uint32_t(res);
			f.cy = R[0] != 0;
		}
		s.at(0xfecc8b);
		{   // shl.w #FF, R0: a logical shift right by 1
			f.cy = R[0] & 1;
			f.ov = 0;
			R[0] >>= 1;
			f.z = R[0] == 0;
			f.s = (R[0] & 0x80000000u) != 0;
		}
		s.at(0xfecc8f); add32(f, R[0], 0xa);
		s.at(0xfecc92); cmp32(f, R[14], R[0]);
		s.at(0xfecc95);   // bgt
		if (gt(f)) { nudge_yaw(s, 0x34c); return true; }
		s.at(0xfecc98); cmp32(f, R[22], R[21]);
		s.at(0xfecc9b);   // bne
		if (f.z) { s.at(0xfecc9e); R[18] = s.read32(R[19] + car_field::SIDE); }
	}
	new_target(s, R[18], 0xfecd20, 0x40d00000, 0x347, 0x34c);
	nudge_yaw(s, 0x34c);
	return true;
}

// The code of the storm in RAM for the stub of the rain module (WET), when the stub goes to it: checked before a call starts
struct wet_routine
{
	bool on = false;       // the stub goes to WET (WEATHER 1, STORM_SWITCH not 0)
	uint32_t factor = 0;   // the float of `mulf.s`: the factor of the pace of the opponents in rain
};

// FNV-1a of `len` bytes
uint32_t hash_bytes(const uint8_t *bytes, uint32_t len)
{
	uint32_t hash = 0x811c9dc5;
	for (uint32_t k = 0; k < len; k++) hash = (hash ^ bytes[k]) * 0x01000193;
	return hash;
}
uint32_t le32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24; }

// Before a call: what the stub of the rain module will do. False when WET does not have the bytes of the rain module (then
// the routine declines the call, before it changes a register or the memory). It reads the work RAM directly, not through
// the bus: no hook of the host sees these reads. The stub reads the same cells again through the bus.
bool check_wet(v60_device &cpu, wet_routine &wet)
{
	wet = {};
	if (!rain_stub) return true;
	const uint8_t *weather = cpu.data_direct(WEATHER, 1), *storm = cpu.data_direct(STORM_SWITCH, 1);
	if (!weather || !storm) return false;
	if (*weather != 1 || *storm == 0) return true;   // (the dry path of the stub)
	const uint8_t *code = cpu.data_direct(rain_wet, RAIN_WET_BYTES);
	if (!code) return false;
	uint8_t masked[RAIN_WET_BYTES];
	std::copy(code, code + RAIN_WET_BYTES, masked);
	const uint32_t dry = rain_stub + RAIN_STUB_DRY;
	if (le32(code + 13) != dry || le32(code + 51) != dry) return false;
	std::fill(masked + 13, masked + 17, 0);
	std::fill(masked + 29, masked + 33, 0);
	std::fill(masked + 51, masked + 55, 0);
	if (hash_bytes(masked, RAIN_WET_BYTES) != RAIN_WET_HASH) return false;
	wet.on = true;
	wet.factor = le32(code + 29);
	return true;
}

// The link from part 1 to part 2 (FEC7A7 to FEC7AF): +48 := R0 (the pace of part 1), R19 := +19C (the car in front). In a
// pack with the rain module, the same two instructions in the stub (or in WET), and in the race in rain the pace of each car
// that is not the player's times the factor of the module first (`mulf.s`).
void link_part(part_run &s, const wet_routine &wet)
{
	uint32_t *R = s.R;
	flags &f = s.f;
	uint32_t moves = LINK;   // (the address of `mov.w R0, 48[R25]`)
	if (rain_stub) {
		const uint32_t stub = rain_stub;
		s.at(LINK);   // jmp stub
		s.at(stub); cmp8(f, s.read8(WEATHER), 1);
		s.at(stub + 8);   // bne dry
		bool wet_path = f.z;
		if (wet_path) {
			s.at(stub + 10); cmp8(f, s.read8(STORM_SWITCH), 0);
			s.at(stub + 18);   // be dry
			wet_path = !f.z;
		}
		moves = stub + RAIN_STUB_DRY;
		if (wet_path) {
			const uint32_t code = rain_wet;
			s.at(stub + 20);   // jmp WET
			s.at(code); cmp8(f, s.read8(GAME_MODE), 0x14);
			s.at(code + 9);   // be race
			if (!f.z) s.at(code + 11);   // jmp dry
			else {
				s.at(code + 17); cmp32(f, R[25], s.read32(PLAYER_RECORD));
				s.at(code + 24);   // be player
				if (f.z) s.at(code + 49);   // jmp dry
				else {
					s.at(code + 26);
					{   // mulf.s #factor, R0
						const uint32_t product = std::bit_cast<uint32_t>(std::bit_cast<float>(R[0]) * std::bit_cast<float>(wet.factor));
						R[0] = product;
						f.ov = 0;
						f.cy = 0;
						f.s = (product & 0x80000000u) != 0;
						f.z = product == 0;
					}
					moves = code + 34;
					counts.rain++;
				}
			}
		}
	}
	s.at(moves); s.cpu.data_write32(s.car + car_field::PACE, R[0]);
	s.at(moves + 4); R[19] = s.read32(s.car + car_field::CAR_IN_FRONT);
	if (rain_stub) s.at(moves + 9);   // jmp PART2
}

// Level 2, defend and give room (opponent_behaviour), after part 2: the target point (R10, R11, floats) moves across the
// heading of the player. Defend: toward the lane of the player. Give room: away from it, to the side of the car.
void move_target(part_run &s)
{
	const player_view &v = s.view;
	if (!v.on) return;
	const float strength = std::clamp(float(std::abs(v.opinion)) / 40.0f, 0.0f, 1.0f);
	const float tx = std::bit_cast<float>(s.R[10]), tz = std::bit_cast<float>(s.R[11]);
	const float side = (tx - v.px) * v.fz - (tz - v.pz) * v.fx;   // (the side of the target point from the player)
	float move = 0;
	if (behaviour.defend && v.opinion <= -12 && v.ahead > 0) {
		move = std::clamp(-side * strength, -DEFEND_SHIFT, DEFEND_SHIFT);
		if (move != 0) counts.defends++;
	} else if (behaviour.give_room && v.opinion >= 12 && v.ahead > 0 && v.ahead < 25.0f) {
		const float away = v.lateral < 0 ? -1.0f : 1.0f;
		move = away * ROOM_SHIFT * strength;
		if (move != 0) counts.room++;
	}
	if (move == 0) return;
	s.R[10] = std::bit_cast<uint32_t>(tx + move * v.fz);   // (the lateral axis is (fz, -fx))
	s.R[11] = std::bit_cast<uint32_t>(tz - move * v.fx);
}

// The opponent driver FEC69D, the whole routine (rec::call runs it in place of the recompiled code). The instructions of the
// routine run as one step: the count of the instructions goes to rec::tick after the return, so the slice can end and an
// interrupt can start only in the caller (or at a read of the TGP that stalls).
bool drive(v60_device &cpu)
{
	wet_routine wet;
	if (!active_machine || &cpu != &active_machine->cpu() || !program_matches || !check_wet(cpu, wet)) {
		counts.declined++;
		return false;
	}
	counts.cpp++;
	part_run s(cpu);
	if (behaviour.any()) s.view = view_from_player(*active_machine, s.car);
	part1(s);
	link_part(s, wet);
	if (pass(s, false)) pass(s, true);
	if (behaviour.defend || behaviour.give_room) move_target(s);
	part3(s);
	s.store_flags();
	rec::runtime_for_overrides.tick(s.n);
	return true;
}

// FNV-1a of the bytes from `first` to `end` (not included). 0 when the program is shorter.
uint32_t bytes_hash(const std::vector<uint8_t> &maincpu, uint32_t first, uint32_t end)
{
	if (maincpu.size() < end) return 0;
	uint32_t hash = 0x811c9dc5;
	for (uint32_t a = first; a < end; a++) hash = (hash ^ maincpu[a]) * 0x01000193;
	return hash;
}

// The routine of the program: 0 when it does not have the bytes of the arcade (or of the rain module at LINK), else the
// address of the stub of the rain module, or LINK for the arcade bytes. `wet_at` gets the address of WET.
uint32_t routine_link(const std::vector<uint8_t> &maincpu, uint32_t *wet_at = nullptr)
{
	if (bytes_hash(maincpu, DRIVE, LINK) != PART1_HASH || bytes_hash(maincpu, PART2, PART3) != PART2_HASH ||
		bytes_hash(maincpu, PART3, RETURN + 1) != PART3_HASH)
		return 0;
	if (bytes_hash(maincpu, LINK, PART2) == LINK_HASH) return LINK;
	uint8_t site[PART2 - LINK];
	std::copy(maincpu.begin() + LINK, maincpu.begin() + PART2, site);
	const uint32_t stub = le32(site + 2);
	std::fill(site + 2, site + 6, 0);
	if (hash_bytes(site, sizeof site) != RAIN_SITE_HASH || stub < 0xfc0000 || stub + RAIN_STUB_BYTES > maincpu.size()) return 0;
	uint8_t code[RAIN_STUB_BYTES];
	std::copy(maincpu.begin() + stub, maincpu.begin() + stub + RAIN_STUB_BYTES, code);
	const uint32_t wet = le32(code + 22);
	std::fill(code + 22, code + 26, 0);
	if (hash_bytes(code, sizeof code) != RAIN_STUB_HASH || wet < 0x500000 || wet + RAIN_WET_BYTES > 0x540000) return 0;
	if (wet_at) *wet_at = wet;
	return stub;
}

}

bool opponent_routine_matches(const std::vector<uint8_t> &maincpu) { return routine_link(maincpu) != 0; }


void set_opponent_routine(model1 &machine, bool on)
{
	const auto &runtime = rec::runtime_for_overrides;
	if (!runtime.set_override) return;   // (a binary with no runtime for the recompiled code)
	if (on) {
		uint32_t wet = 0;
		const uint32_t at = routine_link(machine.maincpu_rom(), &wet);
		if (!at && (program_matches || active_machine != &machine))
			fprintf(stderr, "RELODY level 2: the program has other bytes in FEC69D to FECEC4 (hash %08x, %zu bytes), so the arcade code runs\n",
				bytes_hash(machine.maincpu_rom(), DRIVE, RETURN + 1), machine.maincpu_rom().size());
		active_machine = &machine;
		program_matches = at != 0;
		rain_stub = at == LINK ? 0 : at;
		rain_wet = wet;
		runtime.set_override(DRIVE, drive);
	} else if (active_machine == &machine) {
		active_machine = nullptr;
		runtime.set_override(DRIVE, nullptr);
	}
}

void set_opponent_reference(model1 &machine, bool on)
{
	std::vector<v60_device::atomic_part> parts;
	if (on && opponent_routine_matches(machine.maincpu_rom())) parts.push_back({ DRIVE, ~0u, RETURN });
	machine.cpu().set_atomic_parts(std::move(parts));
}

void set_opponent_behaviour(const opponent_behaviour &value) { behaviour = value; }

bool wide_window(int frame, int record)
{
	uint32_t hash = 0x811c9dc5;   // (FNV-1a of the window number and the record number)
	for (const uint32_t v : { uint32_t(frame / WIDE_FRAMES), uint32_t(record) })
		for (int k = 0; k < 4; k++) hash = (hash ^ ((v >> (8 * k)) & 0xff)) * 0x01000193;
	return hash % WIDE_ONE_IN == 0;
}

float late_brake_share(int opinion, float ahead, float lateral)
{
	// The ranges of relody_pace: a hostile driver defends in front of the player (to 40 behind it) and attacks from behind
	// (to 60), on the same road part (12 to the side at most). The change starts at Cold (-12) and is full at Hostile (-40).
	if (opinion > -12 || std::fabs(lateral) > 12.0f || ahead >= 40.0f || ahead <= -60.0f) return 0.0f;
	return LATE_BRAKE * std::clamp(float(-opinion) / 40.0f, 0.0f, 1.0f);
}

bool opponent_routine_on(const model1 &machine) { return active_machine == &machine; }
opponent_counts opponent_routine_counts() { return counts; }
void reset_opponent_routine_counts() { counts = {}; }

}
