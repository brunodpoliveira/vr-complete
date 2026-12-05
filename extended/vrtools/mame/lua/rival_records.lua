-- Linked play, stage A4 (ruling A4-R5): the records a pass draws for the other players' cars. A linked cabinet's other players are its
-- car entities 1..n-1 (0x400d00 + 0x280 k: its own car is entity 0, node - 1's swapped with it, so the players stay in 0..n-1); the
-- cars' handler draws a computer-driven or another player's car through the walker (0xff848a / 0xff84a2) with R25 = 0x403b80 and the
-- car's entity in R19 (its shadow, body and far or near model), its own car through a copy at 0x40c000 (body, wheels and the effects
-- anchored to it: those are this cabinet's own, not another player's). Each list's records are the record count 0x5011a0 at the next
-- compare less the count at its own; summed per pass for the lists of entities 1..n-1. One line per pass, written when the count is
-- reset for the next pass's drawing:
--   R <frame> <records of the other players' cars> <the pass's peak count>
-- frame: MAME frames from 1 at the first frame end (frame_rate.lua's); the peak is frame_rate.lua's records of that pass (the match).
-- Env: VR_RIVAL_RECORDS_LOG (path), VR_RIVAL_CARS ("1-3": the entities of the other players). The last line is "END".
local path = os.getenv("VR_RIVAL_RECORDS_LOG")
if path then
  local out = assert(io.open(path, "w"))
  local lo, hi = string.match(os.getenv("VR_RIVAL_CARS") or "", "^(%d+)-(%d+)$")
  lo, hi = tonumber(lo), tonumber(hi)
  local cpu = manager.machine.devices[":maincpu"]
  local prog = cpu.spaces["program"]
  local st = cpu.state
  local frame, count, peak, sum, open_at, open_rival, lines = 0, 0, 0, 0, nil, false, 0
  local function rival(e)
    if not lo or e < 0x400d00 then return false end
    local k = (e - 0x400d00) // 0x280
    return (e - 0x400d00) % 0x280 == 0 and k >= lo and k <= hi
  end
  emu.register_frame_done(function() frame = frame + 1 end)
  _G.vr_rival_records_taps = {
    prog:install_write_tap(0x5011a0, 0x5011a1, "vr_rr_count", function(offset, data, mask)
      if data == 0 and peak > 0 then
        if open_rival then sum = sum + (count - open_at) end
        out:write(string.format("R %d %d %d\n", frame, sum, peak))
        lines = lines + 1
        if lines % 50 == 0 then out:flush() end
        peak, sum, open_rival = 0, 0, false
      end
      count = data
      if data > peak then peak = data end
    end),
    prog:install_read_tap(0x5011b0, 0x5011b1, "vr_rr_budget", function(offset, data, mask)
      if offset ~= 0x5011b0 or (mask & 0xffff) == 0 then return end
      local pc = st["PC"].value
      if (pc >= 0xff848a and pc < 0xff8496) or (pc >= 0xff84a2 and pc < 0xff84ae) then
        if open_rival then sum = sum + (count - open_at) end
        open_at = count
        open_rival = st["R25"].value == 0x403b80 and rival(st["R19"].value)
      end
    end),
  }
  _G.vr_rival_records_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
end
