-- Cars stage 2b: the cockpit camera, measured in the running game. Loaded with VR_EXTRA_LUA alongside autoplay.lua. Frames count
-- from 1 at the first frame end. Lines:
--   K <frame> <view byte 0x501d02> <camera mode 0x501a28> <height 0x501a04> <distance 0x501a08>   at every frame end from
--                                          VR_COCKPIT_FROM (the two offsets as the f32 they hold, %.5f)
--   M <frame> <poly> <12 floats>           every VR_COCKPIT_EVERY frames (default 10): for each object of VR_COCKPIT_POLYS ("hex,...":
--                                          poly_adr values) the list MAME rendered at that frame's screen update draws, the matrix
--                                          (list command 0x0b) that precedes it: the rotation's nine values then the translation,
--                                          as the list holds them (%.5f, comma-separated)
--   END                                    the machine stopped
-- Env: VR_COCKPIT_LOG (path, required), VR_COCKPIT_POLYS, VR_COCKPIT_FROM (default 1), VR_COCKPIT_EVERY.
local out = assert(io.open(assert(os.getenv("VR_COCKPIT_LOG"), "cockpit_log.lua: VR_COCKPIT_LOG is not set"), "w"))
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local fmt = string.format
local polys = {}
for h in string.gmatch(os.getenv("VR_COCKPIT_POLYS") or "", "%x+") do polys[tonumber(h, 16)] = true end
local from, every = tonumber(os.getenv("VR_COCKPIT_FROM") or "1"), tonumber(os.getenv("VR_COCKPIT_EVERY") or "10")
local function f32(v) return string.unpack("<f", string.pack("<I4", v)) end
local frame = 0

local function walk(base)                    -- the list's commands as cars_log.lua walks them, keeping the last matrix
  local function readi(a) return mem:read_u16(base + 2 * (a & 0x7fff)) | (mem:read_u16(base + 2 * ((a + 1) & 0x7fff)) << 16) end
  local off, m = 0, nil
  while off <= 0x7fff do
    local k = readi(off)
    if k == 0 then off = off + 2
    elseif k == 1 or k == 0x41 then
      local p = readi(off + 4)
      if polys[p] and m then out:write(fmt("M %d %x %s\n", frame, p, m)) end
      off = off + 8
    elseif k == 2 then
      off = off + 18
      while off <= 0x7fff do local r = readi(off + 2) & 3; if r == 0 then break end; off = off + (r == 2 and 12 or 20) end
      off = off + 4
    elseif k == 3 then off = off + 16
    elseif k == 4 then off = off + 6 + 2 * (readi(off + 4) + 1)
    elseif k == 5 then local n = readi(off + 4); if 6 + 2 * n > 0x8000 then break end; off = off + 6 + 2 * n
    elseif k == 6 then off = off + 6 + 2 * readi(off + 4)
    elseif k == 7 or k == 8 then off = off + 4
    elseif k == 9 or k == 0xc then off = off + 6
    elseif k == 0xa then off = off + 8
    elseif k == 0xb then
      local t = {}
      for i = 0, 11 do t[#t + 1] = fmt("%.5f", f32(readi(off + 2 + 2 * i))) end
      m = table.concat(t, ",")
      off = off + 26
    else break end
  end
end

emu.register_frame_done(function()
  frame = frame + 1
  if frame < from then return end
  out:write(fmt("K %d %d %x %.5f %.5f\n", frame, mem:read_u8(0x501d02), mem:read_u32(0x501a28), f32(mem:read_u32(0x501a04)),
                f32(mem:read_u32(0x501a08))))
  if frame % every == 0 then walk((mem:read_u16(0x680000) & 0x40) ~= 0 and 0x610000 or 0x600000) end
  if frame % 60 == 0 then out:flush() end
end)
_G.vr_cockpit_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
