-- Linked play, stage A1: a cabinet's cells over time and its result screen (docs/superpowers/plans/2026-12-02-linked-stage-A1-course.md).
-- Loaded with VR_EXTRA_LUA beside autoplay.lua and link_cab.lua (tests/link_votes.py's Cab adds it). Writes nothing to the machine.
-- Env:
--   VR_LW_LOG      the log (a path; relative to MAME's working directory, the cabinet's own; required)
--   VR_LW_CELLS    "addr:bytes,..." (hex address): each range logged at the first frame end and whenever it changes (C lines)
--   VR_LW_SCREEN   "1": at the select's last frame end (the next-mode byte first reads 0x11 after the select's sub-state reached 5),
--                  the tile RAM's layers 0-2 and the palette RAM written to screen_tile.bin and screen_pal.bin beside the log, and a
--                  snapshot taken (S line, with the printers' or-word 0x50143c at that frame end: stage A3, the line's 8 x 16 font)
--   VR_LW_SHOOT    "dir=..,phases=..:..,shown=..,whole=..:..,handlers=..:.." (hex): the screens' opening frames (stage A2, the split
--                  of their first passes): at every frame end of the select (mode 0x10) whose DIR_PHASE (the byte after the direction
--                  word `dir`) is one of `phases` with DIR_SHOWN at or above `shown`, or one of `whole`, or whose select entity's
--                  handler is one of `handlers`, the tile RAM (0x700000-0x70ffff) and the palette RAM written to shoot_<frame>_tile.bin
--                  and shoot_<frame>_pal.bin beside the log, a snapshot snap/shoot_<frame>.png, and a P line
-- Lines (frames counted from 1 at the first frame end, as autoplay.lua counts them):
--   C <frame> <addr> <hex>
--   S <frame> <the or-word>                                                          (hex)
--   P <frame> <DIR_PHASE> <DIR_ARMED> <DIR_SHOWN> <the select entity's handler>       (hex)
local path = assert(os.getenv("VR_LW_LOG"), "link_watch.lua: VR_LW_LOG is not set")
local out = assert(io.open(path, "w"))
local dir = string.match(path, "^(.*)[/\\]") or "."
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local cells = {}
for a, n in string.gmatch(os.getenv("VR_LW_CELLS") or "", "(%x+):(%d+)") do cells[#cells + 1] = {tonumber(a, 16), tonumber(n), nil} end
local screen = os.getenv("VR_LW_SCREEN") == "1"
local shoot = nil
if os.getenv("VR_LW_SHOOT") then
  shoot = {phases = {}, whole = {}, handlers = {}}
  for k, v in string.gmatch(os.getenv("VR_LW_SHOOT"), "(%w+)=([%x:]+)") do
    if shoot[k] then for x in string.gmatch(v, "%x+") do shoot[k][tonumber(x, 16)] = true end
    else shoot[k] = tonumber(v, 16) end
  end
  for _, k in ipairs({"dir", "shown"}) do
    if not shoot[k] then error("link_watch.lua: VR_LW_SHOOT has no " .. k) end
  end
end
local SELECT_ENTITY = 0x501318
local frame, result, shot = 0, false, false
local function hex(a, n)
  local t = {}
  for i = 0, n - 1 do t[#t + 1] = string.format("%02x", mem:read_u8(a + i)) end
  return table.concat(t)
end
local function dump(name, lo, hi)
  local f = assert(io.open(dir .. "/" .. name, "wb")); f:write(mem:read_range(lo, hi, 8)); f:close()
end
emu.register_frame_done(function()
  frame = frame + 1
  for _, c in ipairs(cells) do
    local x = hex(c[1], c[2])
    if x ~= c[3] then out:write(string.format("C %d %x %s\n", frame, c[1], x)); c[3] = x end
  end
  if shoot and mem:read_u8(0x501138) == 0x10 then
    local phase, armed, shown = mem:read_u8(shoot.dir + 1), mem:read_u8(shoot.dir + 2), mem:read_u8(shoot.dir + 3)
    local e, h = mem:read_u32(SELECT_ENTITY), 0
    if e >= 0x400000 and e < 0x600000 then h = mem:read_u32(e + 0xA) end
    if (shoot.phases[phase] and shown >= shoot.shown) or shoot.whole[phase] or shoot.handlers[h] then
      dump(string.format("shoot_%d_tile.bin", frame), 0x700000, 0x70ffff)
      dump(string.format("shoot_%d_pal.bin", frame), 0x900000, 0x903fff)
      local scr = nil
      for _, x in pairs(manager.machine.screens) do scr = scr or x end
      scr:snapshot(string.format("shoot_%d.png", frame))                -- under the snapshot directory (snap/)
      out:write(string.format("P %d %02x %02x %02x %x\n", frame, phase, armed, shown, h))
    end
  end
  if screen and not shot then
    local nmode, sub = mem:read_u8(0x501139), mem:read_u8(0x501180)
    if mem:read_u8(0x501138) == 0x10 and sub >= 5 then result = true end
    if result and nmode == 0x11 then
      dump("screen_tile.bin", 0x700000, 0x705fff)
      dump("screen_pal.bin", 0x900000, 0x903fff)
      manager.machine.video:snapshot()
      out:write(string.format("S %d %x\n", frame, mem:read_u32(0x50143c)))
      shot = true
    end
  end
  out:flush()
end)
