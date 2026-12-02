-- Cars stage 3a: the CAR SELECT screen's log (vrtools/arcade/cars/screen.py). One line at every frame end at which a field differs
-- from the last line written:
--   S <frame> <mode 0x501139> <timer 0x50113c> <handler> <phase> <state> <draw> <shown> <latch> <loaded> <yaw> <index> <edge 0x501078>
--     <manual 0x501936> <wheel 0x501060> <previous 0x50106c> <counter 0x501144>
-- mode, handler, draw, loaded and edge hex, the rest decimal; the timer, the wheel and the previous wheel signed; the handler is the
-- select entity's ([0x501318] + 0xa) while the mode byte reads 0x10, else 0; phase is the direction word's DIR_PHASE (VR_DIRECTION_RAM
-- + 1); state, draw, shown, latch, loaded and yaw are the screen's cells (VR_CARSCREEN_CELLS: CS_STATE's address, hex; screen.CELLS),
-- index the car index (VR_CARS_BYTE, hex). Frames count from 1 at the first frame end, as autoplay.lua's. Env: VR_CARSCREEN_LOG (path),
-- VR_CARSCREEN_CELLS, VR_CARS_BYTE, VR_DIRECTION_RAM (missing or not hex: an error). Loaded with VR_EXTRA_LUA. The last line is "END".
-- VR_CARSCREEN_TILES ("frame,frame,..."): at those frame ends layer 0's 48 rows of 64 cells (tile RAM 0x700000, 0x80 bytes a row):
--   T <frame> <the printers' or-word 0x50143c> <the countdown font's base 0x501438> (hex)   then   R <frame> <row> <64 cell words, hex, comma-separated>
local out = assert(io.open(assert(os.getenv("VR_CARSCREEN_LOG"), "carscreen_log.lua: VR_CARSCREEN_LOG is not set"), "w"))
local cells = tonumber(os.getenv("VR_CARSCREEN_CELLS") or "", 16)
local index = tonumber(os.getenv("VR_CARS_BYTE") or "", 16)
local flag = tonumber(os.getenv("VR_DIRECTION_RAM") or "", 16)
if not (cells and index and flag) then error("carscreen_log.lua: VR_CARSCREEN_CELLS, VR_CARS_BYTE and VR_DIRECTION_RAM (hex) are needed") end
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local frame, last = 0, ""
local tiles = {}
for f in string.gmatch(os.getenv("VR_CARSCREEN_TILES") or "", "%d+") do tiles[tonumber(f)] = true end
local function s32(a) local v = mem:read_u32(a); if v >= 0x80000000 then v = v - 0x100000000 end; return v end
emu.register_frame_done(function()
  frame = frame + 1
  local mode = mem:read_u8(0x501139)
  local handler = 0
  if mode == 0x10 then
    local e = mem:read_u32(0x501318)
    if e >= 0x400000 and e < 0x600000 then handler = mem:read_u32(e + 0xA) end
  end
  local s = string.format("%02x %d %x %d %d %x %d %d %x %d %d %x %d %d %d %d", mode, s32(0x50113C), handler, mem:read_u8(flag + 1),
    mem:read_u8(cells), mem:read_u8(cells + 1), mem:read_u8(cells + 2), mem:read_u8(cells + 3), mem:read_u8(cells + 4),
    mem:read_u16(cells + 6), mem:read_u8(index), mem:read_u16(0x501078), mem:read_u8(0x501936), s32(0x501060), s32(0x50106C),
    mem:read_u32(0x501144))
  if s ~= last then out:write(string.format("S %d %s\n", frame, s)); out:flush(); last = s end
  if tiles[frame] then
    out:write(string.format("T %d %x %x\n", frame, mem:read_u32(0x50143C), mem:read_u32(0x501438)))
    for r = 0, 47 do
      local t = {}
      for c = 0, 63 do t[#t + 1] = string.format("%x", mem:read_u16(0x700000 + 0x80 * r + 2 * c)) end
      out:write(string.format("R %d %d %s\n", frame, r, table.concat(t, ",")))
    end
    out:flush()
  end
end)
_G.vr_carscreen_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
