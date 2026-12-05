-- Linked play, stage A2, fix round 1 (the lead's ruling on the markers test): which instructions read or write some bytes. Loaded with
-- VR_EXTRA_LUA. Read and write taps on VR_BYTE_TAPS ("lo-hi,..." hex, inclusive); an access made while the harness's own Lua reads
-- or writes (`_G.vr_harness` above 0: link_cab.lua's frame logging, poke_window.lua's markers) is not the game's and is not logged.
-- Writes VR_BYTE_TAPS_LOG (path), at each frame end, one line per (kind, pc, bus offset, mask) of the frame's accesses:
--   A <frame> <r|w> <pc> <offset> <mask> <count>          (hex but frame and count; offset the bus word's address, mask its bytes:
--                                                          0x00ff the byte at offset, 0xff00 the byte at offset + 1)
-- and "END <frame>" at each flush. Frames count from 1 at the first frame end, as autoplay.lua's.
local path = assert(os.getenv("VR_BYTE_TAPS_LOG"), "byte_taps.lua: VR_BYTE_TAPS_LOG is not set")
local out = assert(io.open(path, "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local frame, seen = 0, {}
_G.vr_byte_taps = {}
local function tap(kind)
  return function(offset, data, mask)
    if (_G.vr_harness or 0) > 0 then return end
    local key = string.format("%s %x %x %x", kind, cpu.state["PC"].value, offset, mask)
    seen[key] = (seen[key] or 0) + 1
  end
end
for lo, hi in string.gmatch(os.getenv("VR_BYTE_TAPS") or "", "(%x+)-(%x+)") do
  lo, hi = tonumber(lo, 16) & ~1, tonumber(hi, 16) | 1          -- the bus's words (a tap takes whole words; the mask tells the bytes)
  _G.vr_byte_taps[#_G.vr_byte_taps + 1] = mem:install_read_tap(lo, hi, "byte_taps_r" .. #_G.vr_byte_taps, tap("r"))
  _G.vr_byte_taps[#_G.vr_byte_taps + 1] = mem:install_write_tap(lo, hi, "byte_taps_w" .. #_G.vr_byte_taps, tap("w"))
end
if #_G.vr_byte_taps == 0 then error("byte_taps.lua: VR_BYTE_TAPS is not lo-hi[,...]") end
emu.register_frame_done(function()
  frame = frame + 1
  for key, n in pairs(seen) do out:write(string.format("A %d %s %d\n", frame, key, n)) end
  seen = {}
  if frame % 60 == 0 then out:write(string.format("END %d\n", frame)); out:flush() end
end)
