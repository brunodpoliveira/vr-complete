-- Cars stage 5 (the lead's ruling T5-R4): the records the rain draws each frame. A write tap on the frame's record count 0x5011a0 (its
-- low half: the count stays under 65 536); a write made from the storm image (0x522000..0x52a000, the rain's code) is the rain's.
-- Loaded with VR_EXTRA_LUA. Env: VR_RAIN_COUNT_LOG (path). Lines, at each frame end that saw a rain write (frames count from 1):
--   K <frame> <the count before the rain> <the count the rain left>      (the count the last write from elsewhere left; the rain's last)
-- The last line is "END".
local out = assert(io.open(assert(os.getenv("VR_RAIN_COUNT_LOG"), "rain_count.lua: VR_RAIN_COUNT_LOG is not set"), "w"))
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local pc = manager.machine.devices[":maincpu"].state["PC"]
local frame, before, after, last_other = 0, nil, nil, 0
_G.vr_rain_count = mem:install_write_tap(0x5011a0, 0x5011a3, "vr_rain_count", function(offset, data, mask)
  if offset ~= 0x5011a0 then return end
  local p, v = pc.value, data & 0xffff
  if p >= 0x522000 and p < 0x52a000 then
    if before == nil then before = last_other end
    after = v
  else
    last_other = v
  end
end)
_G.vr_rain_count_frame = emu.register_frame_done(function()
  frame = frame + 1
  if before ~= nil then out:write(string.format("K %d %d %d\n", frame, before, after)); before, after = nil, nil end
  if frame % 50 == 0 then out:flush() end
end)
_G.vr_rain_count_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
