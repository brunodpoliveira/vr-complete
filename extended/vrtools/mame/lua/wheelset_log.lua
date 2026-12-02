-- Cars stage 3b (deferred item 6a): which frames of the opponents' wheel set the game draws. Loaded with VR_EXTRA_LUA alongside
-- autoplay.lua. Frames count from 1 at the first frame end.
--   R <frame> <entry>             the first read of that entry of the wheel set's table by the draw (VR_WHEELSET_PC: R12 holds the
--                                 entry, `(+0xb4 >> 1) & 7`); the table's span VR_WHEELSET_SPAN "lo-hi" (the ROM's table on v0.5,
--                                 the cells on a cars build)
--   B <frame> <entity> <pc> <data> <mask>   a write of an entity's +0xb4 (entities 0x400d00 + 0x280 k, k 0..15) with bit 1 set
--   N <entry> <reads> <first> <last>        at the end: every entry read, how many reads, first and last frame
--   T <writes> <odd>              at the end: the writes of +0xb4 seen, and those with bit 1 set
--   END                           the machine stopped
local out = assert(io.open(assert(os.getenv("VR_WHEELSET_LOG"), "wheelset_log.lua: VR_WHEELSET_LOG is not set"), "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local pcst, r12 = cpu.state["PC"], cpu.state["R12"]
local fmt = string.format
local lo, hi = string.match(assert(os.getenv("VR_WHEELSET_SPAN"), "wheelset_log.lua: VR_WHEELSET_SPAN is not set"), "(%x+)-(%x+)")
local site = tonumber(assert(os.getenv("VR_WHEELSET_PC"), "wheelset_log.lua: VR_WHEELSET_PC is not set"), 16)
local frame, reads, writes, odd = 0, {}, 0, 0
emu.register_frame_done(function()
  frame = frame + 1
  if frame % 300 == 0 then out:flush() end
end)
_G.vr_wheelset_tap = mem:install_read_tap(tonumber(lo, 16), tonumber(hi, 16), "vr_wheelset", function(offset, data, mask)
  if pcst.value ~= site then return end
  local e = r12.value & 0xff
  local r = reads[e]
  if not r then
    r = {0, frame, frame}
    reads[e] = r
    out:write(fmt("R %d %d\n", frame, e))
  end
  r[1], r[3] = r[1] + 1, frame
end)
_G.vr_wheelset_wtaps = {}
for k = 0, 15 do
  local a = 0x400d00 + 0x280 * k + 0xb4
  _G.vr_wheelset_wtaps[k + 1] = mem:install_write_tap(a, a + 1, "vr_wheelset_b4_" .. k, function(offset, data, mask)
    writes = writes + 1
    -- `a` is 4-aligned, so the access's data holds the halfword's low byte, bit 1 included, at bits 0..7 (little-endian)
    if (data & mask & 2) ~= 0 then
      odd = odd + 1
      out:write(fmt("B %d %d %x %x %x\n", frame, k, pcst.value, data, mask))
    end
  end)
end
_G.vr_wheelset_stop = emu.add_machine_stop_notifier(function()
  for e = 0, 255 do local r = reads[e]; if r then out:write(fmt("N %d %d %d %d\n", e, r[1], r[2], r[3])) end end
  out:write(fmt("T %d %d\n", writes, odd))
  out:write("END\n")
  out:close()
end)
