-- Cars stage 2a: the car index, the sixteen cars' model fields, the slot cells, the player's state, and the car objects each
-- rendered display list draws. Loaded with VR_EXTRA_LUA alongside autoplay.lua. Frames count from 1 at the first frame end.
-- Lines (each written when what it shows changes from the previous frame end's):
--   F <frame> <index> <fields> <speed>     the index (VR_CARS_BYTE) and, for cars 0..15 (entities 0x400d00 + 0x280 k), their
--                                          +0xac, +0x18, +0xa2, +0xa8 (64 hex words, comma-separated); speed: the player's +0x14
--   C <frame> <cells>                      the slot cells (VR_CARS_CELLS "hex:bytes"), hex words comma-separated
--   P <frame> <sub-state +0x191> <flags +0> <mode 0x501138> <damage +0x1ab> <operator course 0x501103> <linked 0x40dc8c>
--                                          the player's state and the two cells that keep the F-1 (fix round 1)
--   D <frame> <caller> <record> <poly>     fix round 1: an object record handed to the game's object drawer 0xff84a2 (its first
--                                          read of 0x5011a0; R0 the record, [SP] the return address `caller`), each caller and
--                                          record once a game (the set seen is emptied at each lock pass and attract load); fix
--                                          round 2: at every frame, once a frame, a draw by a caller in VR_CARS_CALLERS ("lo-hi,...")
--                                          of an object not from polygon RAM, and any draw of an object of VR_CARS_ROM
--   E <frame> <pc> <offset> <data>         a write to the player's +0x18 (a halfword of the 16-bit bus; each pc and data once a game)
--   X <frame> <pc> <offset> <value>        a read of the wheel offsets' cells (VR_CARS_OFFSETS "hex:bytes"), each pc, offset and
--                                          value once a game
--   O <frame> <ram> <rom>                  the car objects the list MAME rendered at that frame's screen update draws: the poly_adr of
--                                          those from polygon RAM (bit 0x800000) and of those named in VR_CARS_ROM (the F-1's car
--                                          objects), each sorted, comma-separated, "-" for none (the list: bit 6 of 0x680000, walked
--                                          as polyram_log.lua walks it)
--   W <frame> <pc> <offset> <data> <mask>  a write into VR_CARS_RAM ("lo-hi") by a pc outside VR_CARS_CODE ("lo-hi") and the boot's
--                                          RAM clear 0xfe1469 (each pc and offset once)
--   S <frame> <n>                          VR_CARS_SET: the index held at its value during the n-th select screen (mode 0x10)
--   G <frame> <window> <on|off>            VR_CARS_DAMAGE: a staged damage window begins or ends
--   END                                    the machine stopped
-- Env: VR_CARS_LOG (path, required), VR_CARS_BYTE, VR_CARS_CELLS, VR_CARS_ROM, VR_CARS_RAM, VR_CARS_CODE; VR_CARS_SET "n:index[,n:index]"
-- (a test's stand-in for CAR SELECT: from the frame end the n-th select screen is entered to its end, the index byte is written
-- with `index` at every frame end, so the game started from that select screen runs that car). VR_CARS_DAMAGE "from-to:flags:b1ab[,...]"
-- (hex flags and byte; a test's staged crash, as putback.lua stages a put-back: no crash of the autopilot's sets the damaged path):
-- at every frame end from `from` to `to`, the player's sub-state +0x191 is 1, `flags` is or-ed into its +0 (bits 4 and 3 choose the
-- damaged chase-view body and with 0x12 the shadow, [M] §5.2), `b1ab` into its +0x1ab (bits 3 and 2 choose the damaged cockpit
-- body) and 0x501934 is 1; at `to` those cells get back what they held at `from`.
local out = assert(io.open(assert(os.getenv("VR_CARS_LOG"), "cars_log.lua: VR_CARS_LOG is not set"), "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local pcst = cpu.state["PC"]
local fmt = string.format
local byte_at = tonumber(assert(os.getenv("VR_CARS_BYTE"), "cars_log.lua: VR_CARS_BYTE is not set"), 16)
local cells_at, cells_len = string.match(os.getenv("VR_CARS_CELLS") or "", "(%x+):(%d+)")
cells_at, cells_len = tonumber(cells_at or "0", 16), tonumber(cells_len or "0")
local rom = {}
for h in string.gmatch(os.getenv("VR_CARS_ROM") or "", "%x+") do rom[tonumber(h, 16)] = true end
local sets = {}
for n, v in string.gmatch(os.getenv("VR_CARS_SET") or "", "(%d+):(%d+)") do sets[tonumber(n)] = tonumber(v) end
local frame, selects, in_select, lua_writing = 0, 0, false, false
local windows, saved = {}, {}
for a, b, f, c in string.gmatch(os.getenv("VR_CARS_DAMAGE") or "", "(%d+)-(%d+):(%x+):(%x+)") do
  windows[#windows + 1] = {tonumber(a), tonumber(b), tonumber(f, 16), tonumber(c, 16)}
end
local last = {F = nil, C = nil, P = nil, O = nil}
local once

local function walk(base)
  local function readi(a) return mem:read_u16(base + 2 * (a & 0x7fff)) | (mem:read_u16(base + 2 * ((a + 1) & 0x7fff)) << 16) end
  local off, rams, roms = 0, {}, {}
  while off <= 0x7fff do
    local k = readi(off)
    if k == 0 then off = off + 2
    elseif k == 1 or k == 0x41 then
      local p = readi(off + 4)
      if (p & 0x800000) ~= 0 then rams[p] = true elseif rom[p] then roms[p] = true end
      off = off + 8
    elseif k == 2 then
      off = off + 18
      while off <= 0x7fff do local r = readi(off + 2) & 3; if r == 0 then break end; off = off + (r == 2 and 12 or 20) end
      off = off + 4
    elseif k == 3 then off = off + 16
    elseif k == 4 then off = off + 6 + 2 * (readi(off + 4) + 1)
    elseif k == 5 then
      local n = readi(off + 4)
      if 6 + 2 * n > 0x8000 then break end
      off = off + 6 + 2 * n
    elseif k == 6 then off = off + 6 + 2 * readi(off + 4)
    elseif k == 7 or k == 8 then off = off + 4
    elseif k == 9 or k == 0xc then off = off + 6
    elseif k == 0xa then off = off + 8
    elseif k == 0xb then off = off + 26
    else break end
  end
  local function sorted(t)
    local s = {}
    for p in pairs(t) do s[#s + 1] = p end
    table.sort(s)
    for i, p in ipairs(s) do s[i] = fmt("%x", p) end
    return #s > 0 and table.concat(s, ",") or "-"
  end
  return sorted(rams), sorted(roms)
end

local function emit(kind, text)
  if last[kind] ~= text then
    out:write(fmt("%s %d %s\n", kind, frame, text))
    last[kind] = text
  end
end

emu.register_frame_done(function()
  frame = frame + 1
  local mode = mem:read_u8(0x501138)
  if mode == 0x10 and not in_select then selects = selects + 1; in_select = true
  elseif mode ~= 0x10 then in_select = false end
  if in_select and sets[selects] then
    lua_writing = true
    mem:write_u8(byte_at, sets[selects])
    lua_writing = false
    if last.S ~= selects then out:write(fmt("S %d %d\n", frame, selects)); last.S = selects end
  end
  for i, w in ipairs(windows) do
    local e = 0x400d00
    if frame == w[1] then
      saved[i] = {mem:read_u16(e + 0x191), mem:read_u32(e), mem:read_u8(e + 0x1ab), mem:read_u8(0x501934)}
      out:write(fmt("G %d %d on\n", frame, i))
    end
    if saved[i] and frame >= w[1] and frame < w[2] then
      lua_writing = true
      mem:write_u16(e + 0x191, 1); mem:write_u32(e, mem:read_u32(e) | w[3])
      mem:write_u8(e + 0x1ab, mem:read_u8(e + 0x1ab) | w[4]); mem:write_u8(0x501934, 1)
      lua_writing = false
    elseif saved[i] and frame == w[2] then
      local v = saved[i]
      mem:write_u16(e + 0x191, v[1]); mem:write_u32(e, (mem:read_u32(e) & ~w[3]) | (v[2] & w[3]))
      mem:write_u8(e + 0x1ab, (mem:read_u8(e + 0x1ab) & ~w[4]) | (v[3] & w[4])); mem:write_u8(0x501934, v[4])
      out:write(fmt("G %d %d off\n", frame, i))
    end
  end
  local f = {}
  for k = 0, 15 do
    local e = 0x400d00 + 0x280 * k
    for _, o in ipairs({0xac, 0x18, 0xa2, 0xa8}) do f[#f + 1] = fmt("%x", mem:read_u32(e + o)) end
  end
  local idx = mem:read_u8(byte_at)
  local key = fmt("%d %s", idx, table.concat(f, ","))
  if last.Fk ~= key then
    out:write(fmt("F %d %s %d\n", frame, key, mem:read_u32(0x400d00 + 0x14)))
    last.Fk = key
  end
  if cells_len > 0 then
    local c = {}
    lua_writing = true                                      -- (this script's own reads: not the game's, for the X tap)
    for a = cells_at, cells_at + cells_len - 4, 4 do c[#c + 1] = fmt("%x", mem:read_u32(a)) end
    lua_writing = false
    emit("C", table.concat(c, ","))
  end
  emit("P", fmt("%x %x %x %x %x %x", mem:read_u16(0x400d00 + 0x191), mem:read_u32(0x400d00), mode, mem:read_u8(0x400d00 + 0x1ab),
                mem:read_u8(0x501103), mem:read_u8(0x40dc8c)))
  local nm = mem:read_u8(0x501139)
  if (nm == 0x11 and last.nm ~= 0x11) or (mode == 0x02 and last.mode ~= 0x02) then once = {} end
  last.nm, last.mode = nm, mode
  local base = (mem:read_u16(0x680000) & 0x40) ~= 0 and 0x610000 or 0x600000
  local rams, roms = walk(base)
  emit("O", rams .. " " .. roms)
  if frame % 60 == 0 then out:flush() end
end)

once = {}
local in_tap = false
local callers = {}
for lo, hi in string.gmatch(os.getenv("VR_CARS_CALLERS") or "", "(%x+)-(%x+)") do callers[#callers + 1] = {tonumber(lo, 16), tonumber(hi, 16)} end
local function car_caller(a)
  for _, r in ipairs(callers) do if a >= r[1] and a < r[2] then return true end end
  return false
end
local function first(key) if once[key] then return false end; once[key] = true; return true end
local spst, r0st = cpu.state["SP"], cpu.state["R0"]
_G.vr_cars_draw_tap = mem:install_read_tap(0x5011a0, 0x5011a3, "vr_cars_draw", function(offset, data, mask)
  if pcst.value ~= 0xff84a2 then return end
  local rec, caller = r0st.value, mem:read_u32(spst.value)
  local poly = mem:read_u32(rec)
  -- fix round 2: a draw the race checks is written at every frame it happens (once a frame): a car-drawing caller's object not
  -- from polygon RAM, and any caller's F-1 car object (VR_CARS_ROM); every other pair once a game
  local every = ((poly & 0x800000) == 0 and car_caller(caller)) or rom[poly]
  if first(every and fmt("D%d %x %x", frame, caller, rec) or fmt("D%x %x", caller, rec)) then
    out:write(fmt("D %d %x %x %x\n", frame, caller, rec, poly))
  end
end)
_G.vr_cars_body_tap = mem:install_write_tap(0x400d18, 0x400d1b, "vr_cars_body", function(offset, data, mask)
  if lua_writing then return end
  local v = mem:read_u32(0x400d18)
  if first(fmt("E%x %x", pcst.value, data)) then out:write(fmt("E %d %x %x %x\n", frame, pcst.value, offset, data)) end
end)
local olo, olen = string.match(os.getenv("VR_CARS_OFFSETS") or "", "(%x+):(%d+)")
if olo then
  _G.vr_cars_offsets_tap = mem:install_read_tap(tonumber(olo, 16), tonumber(olo, 16) + tonumber(olen) - 1, "vr_cars_offsets",
    function(offset, data, mask)
      if lua_writing or in_tap then return end
      in_tap = true                                       -- this read below would call this tap again
      local v = mem:read_u32(offset & ~3)
      in_tap = false
      if first(fmt("X%x %x %x", pcst.value, offset & ~3, v)) then out:write(fmt("X %d %x %x %x\n", frame, pcst.value, offset & ~3, v)) end
    end)
end
local rlo, rhi = string.match(os.getenv("VR_CARS_RAM") or "", "(%x+)-(%x+)")
local clo, chi = string.match(os.getenv("VR_CARS_CODE") or "", "(%x+)-(%x+)")
clo, chi = tonumber(clo or "0", 16), tonumber(chi or "0", 16)
if rlo then
  local seen = {}
  _G.vr_cars_ram_tap = mem:install_write_tap(tonumber(rlo, 16), tonumber(rhi, 16), "vr_cars_ram", function(offset, data, mask)
    local pc = pcst.value
    if lua_writing or pc == 0xfe1469 or (pc >= clo and pc < chi) then return end
    local k = fmt("%x %x", pc, offset)
    if not seen[k] then seen[k] = true; out:write(fmt("W %d %x %x %x %x\n", frame, pc, offset, data, mask)); out:flush() end
  end)
end
_G.vr_cars_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
