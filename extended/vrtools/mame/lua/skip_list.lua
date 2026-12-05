-- Linked play, stage A4 (ruling A4-R3): which object list a pass skips. The walker (0xff848a for the lists above the HUD's layer,
-- 0xff84a2 for the others; frame_rate.lua's test) returns without drawing a list when the frame's record count 0x5011a0 is already
-- above the budget 0x5011b0 at its compare; for each such compare one line:
--   S <frame> <caller> <cell position> <cell index> <count> <budget>
-- caller: the return address at [SP], the walker's caller (0xff846f: the scenery cells' loop 0xff8450, which walks the 0x501cc0
-- list: a count byte, then the cells, own cell first, the 8 around, the 16 outer); cell position (0 = the first cell) and cell index
-- (R22) for that loop's lists, else -1 -1. frame: MAME frames from 1 at the first frame end (frame_rate.lua's), so a pass's skips
-- carry frames after the previous F line's frame and up to its own. Env: VR_SKIP_LIST_LOG (path). The last line is "END".
local path = os.getenv("VR_SKIP_LIST_LOG")
if path then
  local out = assert(io.open(path, "w"))
  local cpu = manager.machine.devices[":maincpu"]
  local prog = cpu.spaces["program"]
  local st = cpu.state
  local frame, count = 0, 0
  emu.register_frame_done(function() frame = frame + 1 end)
  _G.vr_skip_list_taps = {
    prog:install_write_tap(0x5011a0, 0x5011a1, "vr_sl_count", function(offset, data, mask) count = data end),
    prog:install_read_tap(0x5011b0, 0x5011b1, "vr_sl_budget", function(offset, data, mask)
      if offset ~= 0x5011b0 or (mask & 0xffff) == 0 or count <= data then return end
      local pc = st["PC"].value
      if (pc >= 0xff848a and pc < 0xff8496) or (pc >= 0xff84a2 and pc < 0xff84ae) then
        local ret = prog:read_u32(st["SP"].value)
        local pos, cell = -1, -1
        if ret == 0xff846f then pos = st["R20"].value - 0x501cc2; cell = st["R22"].value end
        out:write(string.format("S %d %x %d %d %d %d\n", frame, ret, pos, cell, count, data))
        out:flush()
      end
    end),
  }
  _G.vr_skip_list_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
end
