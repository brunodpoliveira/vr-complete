// A routine of the game in C++ (option B, docs/OPTION-B.md): the entry points of the runtime for the recompiled code
// (rec_rt.h). The game code is in each binary, but the runtime is not, so the game code uses these pointers. rec_rt.cpp
// sets them when the runtime is in the binary. Null: no runtime, so the game code cannot replace a routine.
#pragma once
#include <cstdint>

class v60_device;

namespace rec {

struct override_runtime
{
	void (*set_override)(uint32_t addr, bool (*fn)(v60_device &)) = nullptr;   // rec::set_override
	void (*resume)(uint32_t entry, uint32_t at) = nullptr;                    // rec::resume
	void (*tick)(int n) = nullptr;                                             // rec::tick
};
inline override_runtime runtime_for_overrides;

}
