#include "opponent.h"
#include "../../machine/model1.h"
#include "../../rt/rec_override.h"
#include <algorithm>
#include <bit>
#include <cmath>

// RELODY, level 2: the opponent driver in C++ (opponent.h; docs/STUDY-RELODY2.md has the study of the routine).
//
// OPTION-B: FEC69D, the opponent driver. Part 1 (FEC69D to FEC7A6) is here. The recompiled code does the rest (FEC7A7 to
// the return at FECEC4): the brake and pass logic against the cars in front and behind (FEC7AB to FECDD0), and the steer and
// the move along the line (FECDD1 to FECEC4).

namespace game::vr {

namespace {

constexpr uint32_t DRIVE = 0xfec69d;       // the routine's first instruction
constexpr uint32_t PART1_END = 0xfec7a7;   // the first instruction after part 1 (a pack with the rain module: its jump to the stub)
constexpr uint32_t PART1_HASH = 0x4963d3a4;   // FNV-1a of the arcade bytes from DRIVE to PART1_END

model1 *active_machine = nullptr;
bool program_matches = false;
opponent_counts counts;
opponent_behaviour behaviour;

// Late braking (opponent_behaviour): the pace of a car in a turn, from the corner pace of the TGP (`corner`) and the
// performance number of the car (`own`), both as float bits. The arcade value is min(corner, own).
uint32_t late_brake(model1 &machine, uint32_t car, uint32_t corner, uint32_t own)
{
	const float c = std::bit_cast<float>(corner), o = std::bit_cast<float>(own);
	const uint32_t player = machine.read32(0x501320);
	const int record = car_record_index(car), own_record = car_record_index(player);
	if (!(c < o) || record < 0 || own_record < 0 || record == own_record) return corner;
	const int driver = record < own_record ? record + 1 : record;   // (the numbers of relody_pacer and the championship)
	const auto at = [&](uint32_t r, uint32_t offset) { return std::bit_cast<float>(machine.read32(r + offset)); };
	const float yaw = -float(int16_t(machine.read16(player + 0x36))) * (3.14159265f / 32768.0f);
	const float fx = std::sin(yaw), fz = std::cos(yaw);
	const float dx = at(car, 0x1e) - at(player, 0x1e), dz = at(car, 0x26) - at(player, 0x26);
	const float share = late_brake_share(behaviour.opinions[size_t(driver)], dx * fx + dz * fz, dx * fz - dz * fx);
	if (share <= 0) return corner;
	counts.late_brakes++;
	return std::bit_cast<uint32_t>(c + (o - c) * share);
}

// The condition flags of the V60, with the arithmetic of MAME's V60 core (src/core/v60_macros.h, third_party/mame/v60).
// The C++ code keeps the same flags as the arcade code, so the recompiled code after part 1 sees the same machine state.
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

// Part 1 of the opponent driver. R25 is the car record, R24 the TGP's input port, R23 its output port (in the I/O space).
//
// What it does, in the order of the arcade code:
// 1. +1B1 := the car's place in its line + 20 hex (the point two ahead). In linked play this only happens when the byte of
//    the link board (B00002) is the cabinet's own (40D827).
// 2. When the car's road point (+A6) is at or past the road point of its line point, the car goes to the next line point
//    (+E1 adds 10 hex), and after the last point to the first (+E3 is the count of points).
// 3. The pace (R0, which the code at FEC7A7 writes to +48): 0 when bit 8 of the car's flags is set. Else the full pace of
//    the arcade car (2.847) when +1B1 is more than 30 hex ahead of +E1 (one frame after the line goes back to its first
//    point). Else, from the turn of the line at the point two ahead (the change of its heading word +A between this
//    point and the next one, times 4, less 1000 hex), a corner pace from the TGP: 2.847 - turn x 6.7E-5, at most the car's
//    own performance number (+3C). On a straight (a turn of 1000 hex or less) the pace is the performance number.
// The other outputs are registers that the rest of the routine reads: R10 and R11 (x and z of the point two ahead), R12
// and R13 (the same), R20 (the address of that point), R21 and R22 (its road point).
bool drive_part1(v60_device &cpu)
{
	if (!active_machine || &cpu != &active_machine->cpu() || !program_matches) {
		counts.declined++;
		return false;
	}
	counts.cpp++;
	uint32_t *R = cpu.reg_ptr();
	uint32_t &pc = cpu.pc_ref();   // (each access has the PC of its arcade instruction: the host's hooks read it)
	uint8_t *psw = cpu.flags_ptr();
	flags f{ psw[0], psw[1], psw[2], psw[3] };
	int n = 0;   // the arcade instructions that this call stands for (8 cycles each)
	const uint32_t car = R[25];

	// 1. The point two ahead
	pc = 0xfec69d; R[20] = cpu.data_read16(car + 0xe1);
	pc = 0xfec6a2;
	uint8_t link = cpu.data_read8(0x40d826);
	sub8(f, link, 1);
	n += 3;
	bool mark = true;
	if (!le(f)) {   // (40D826 is 2 or more: linked play)
		pc = 0xfec6ad; R[27] = 0xb00000;
		pc = 0xfec6b4;
		const uint8_t own = cpu.data_read8(0x40d827);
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
		pc = 0xfec6c9; cpu.data_write16(car + 0x1b1, uint16_t(R[1]));
		n += 3;
	}

	// 2. The line point and the road point
	pc = 0xfec6ce; add32(f, R[20], cpu.data_read32(car + 0xdd));
	pc = 0xfec6d3; R[0] = cpu.data_read16(R[20] + 0xe);
	pc = 0xfec6d7;
	{
		const uint64_t product = uint64_t(int64_t(int32_t(R[0])) * 8);
		R[0] = uint32_t(product);
		f.z = R[0] == 0;
		f.s = (R[0] & 0x80000000u) != 0;
		f.ov = (product >> 32) != 0;
	}
	pc = 0xfec6da; add32(f, R[0], cpu.data_read32(0x501950));
	pc = 0xfec6e1;
	{
		const uint16_t car_point = cpu.data_read16(car + 0xa6);
		uint16_t line_point = cpu.data_read16(R[0] + 4);
		sub16(f, line_point, car_point);
	}
	n += 6;
	if (!gt(f)) {   // (the car is at or past the line point)
		pc = 0xfec6eb;
		uint16_t place = cpu.data_read16(car + 0xe1);
		add16(f, place, 0x10);
		cpu.data_write16(car + 0xe1, place);
		pc = 0xfec6f3; set_low(R[1], cpu.data_read16(car + 0xe3));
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
		uint16_t past = cpu.data_read16(car + 0xe1);
		sub16(f, past, uint16_t(R[1]));
		n += 5;
		if (!lt(f)) {   // (past the last point: back to the first)
			pc = 0xfec703;
			uint16_t wrapped = cpu.data_read16(car + 0xe1);
			sub16(f, wrapped, uint16_t(R[1]));
			cpu.data_write16(car + 0xe1, wrapped);
			n++;
		}
	}

	// 3. The pace
	pc = 0xfec708; R[0] = 0; f.ov = 0; f.s = 0; f.z = 1;
	pc = 0xfec70b;
	f.cy = (cpu.data_read32(car) >> 8) & 1;
	f.z = !f.cy;
	n += 3;
	if (f.z) {
		pc = 0xfec713; add32(f, R[20], 0x20);
		pc = 0xfec71a; R[10] = cpu.data_read32(R[20]);
		pc = 0xfec71e; R[11] = cpu.data_read32(R[20] + 4);
		pc = 0xfec722; R[21] = cpu.data_read16(R[20] + 0xe);
		pc = 0xfec726; R[22] = cpu.data_read16(R[20] + 0xe);
		R[12] = R[10];
		R[13] = R[11];
		pc = 0xfec730; set_low(R[2], cpu.data_read16(car + 0x1b1));
		pc = 0xfec735;
		{
			uint16_t lead = uint16_t(R[2]);
			sub16(f, lead, cpu.data_read16(car + 0xe1));
			set_low(R[2], lead);
			uint16_t compared = lead;
			sub16(f, compared, 0x30);
		}
		n += 11;
		if (!le(f)) {
			R[0] = 0x403638da;   // (2.847, the performance number of the arcade car)
			n += 2;
		} else {
			pc = 0xfec74c; R[1] = uint32_t(int32_t(int16_t(cpu.data_read16(R[20] + 0x8a))));
			pc = 0xfec751; R[0] = uint32_t(int32_t(int16_t(cpu.data_read16(R[20] + 0xa))));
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
				pc = 0xfec7a3; R[0] = cpu.data_read32(car + 0x3c);
				n++;
			} else {
				pc = 0xfec76b;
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
					const float difference = std::bit_cast<float>(cpu.data_read32(car + 0x3c)) - std::bit_cast<float>(R[0]);
					f.z = difference == 0;
					f.s = difference < 0;
					f.ov = 0;
					f.cy = 0;
				}
				n += 2;   // (with the 4, 1, 3 and 1 above: 11 instructions)
				if (!ge(f)) {   // (the corner pace is above the car's own number)
					pc = 0xfec7a3; R[0] = cpu.data_read32(car + 0x3c);
					n++;
				} else if (behaviour.late_braking) {
					// Level 2, late braking: not the arcade's value. Only R0 changes (the flags after part 1 are not read).
					R[0] = late_brake(*active_machine, car, R[0], active_machine->read32(car + 0x3c));
				}
			}
		}
	}

	psw[0] = f.cy; psw[1] = f.ov; psw[2] = f.s; psw[3] = f.z;
	pc = PART1_END;
	rec::runtime_for_overrides.tick(n);
	rec::runtime_for_overrides.resume(DRIVE, PART1_END);
	return true;
}

uint32_t part1_hash(const std::vector<uint8_t> &maincpu)
{
	if (maincpu.size() < PART1_END) return 0;
	uint32_t hash = 0x811c9dc5;
	for (uint32_t a = DRIVE; a < PART1_END; a++) hash = (hash ^ maincpu[a]) * 0x01000193;
	return hash;
}

}

bool opponent_routine_matches(const std::vector<uint8_t> &maincpu) { return part1_hash(maincpu) == PART1_HASH; }

void set_opponent_routine(model1 &machine, bool on)
{
	const auto &runtime = rec::runtime_for_overrides;
	if (!runtime.set_override) return;   // (a binary with no runtime for the recompiled code)
	if (on) {
		const bool matches = opponent_routine_matches(machine.maincpu_rom());
		if (!matches && (program_matches || active_machine != &machine))
			fprintf(stderr, "RELODY level 2: the program has other bytes in FEC69D to FEC7A6 (hash %08x, %zu bytes), so the arcade code runs\n",
				part1_hash(machine.maincpu_rom()), machine.maincpu_rom().size());
		active_machine = &machine;
		program_matches = matches;
		runtime.set_override(DRIVE, drive_part1);
	} else if (active_machine == &machine) {
		active_machine = nullptr;
		runtime.set_override(DRIVE, nullptr);
	}
}

void set_opponent_reference(model1 &machine, bool on)
{
	std::vector<v60_device::atomic_part> parts;
	if (on && opponent_routine_matches(machine.maincpu_rom())) parts.push_back({ DRIVE, PART1_END });
	machine.cpu().set_atomic_parts(std::move(parts));
}

void set_opponent_behaviour(const opponent_behaviour &value) { behaviour = value; }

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
