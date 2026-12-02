-- Cars stage 0 (the polygon RAM spike): the polygon-RAM uploads as MAME executes them, and where car objects start being drawn.
-- At every frame end, the display list MAME rendered at that frame's screen update is walked as MAME's tgp_render walks it
-- (vrtools/arcade/dlist.py): the list is the one bit 6 of the list control 0x680000 names (0x610000 when set, else 0x600000), which
-- MAME latches from the game's submit (bit 3) at each update; MAME executes every upload of that list (command 0x05) at the update.
-- Lines (frames count from 1 at the first frame end, as autoplay.lua's):
--   U <frame> <adr hex> <words> <sum hex>   an upload in that list: its polygon-RAM word address, its length, its words' 32-bit sum
--   D <frame>                               that list draws a car object (an object whose poly_adr is one of VR_POLYRAM_CARS, or any
--                                           object from polygon RAM) and the previous frame's list did not
--   R <frame>                               that list draws an object from polygon RAM (poly_adr bit 0x800000) and the previous
--                                           frame's did not
--   M <frame> <poly hex,poly hex,... or ->  the poly_adr of the objects that list draws from polygon RAM, sorted, when they differ
--                                           from the previous frame's list's ("-": none)
--   B <frame> <pc hex> <value hex>          a write to the bank register 0xe00004 (the pc of the writing instruction)
--   END                                     the machine stopped
-- Env: VR_POLYRAM_LOG (path, required), VR_POLYRAM_CARS ("hex,hex,...": the car objects' poly_adr). Loaded with VR_EXTRA_LUA.
local out = assert(io.open(assert(os.getenv("VR_POLYRAM_LOG"), "polyram_log.lua: VR_POLYRAM_LOG is not set"), "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local pcst = cpu.state["PC"]
local cars = {}
for h in string.gmatch(os.getenv("VR_POLYRAM_CARS") or "", "%x+") do cars[tonumber(h, 16)] = true end
local frame, had_car, had_ram, had_set = 0, false, false, "-"
local fmt = string.format

local function walk(base)
  local function readi(a) return mem:read_u16(base + 2 * (a & 0x7fff)) | (mem:read_u16(base + 2 * ((a + 1) & 0x7fff)) << 16) end
  local off, car, ram, ups, rams = 0, false, false, {}, {}
  while off <= 0x7fff do
    local k = readi(off)
    if k == 0 then off = off + 2
    elseif k == 1 or k == 0x41 then
      local p = readi(off + 4)
      if (p & 0x800000) ~= 0 then ram = true; car = true; rams[p] = true elseif cars[p] then car = true end
      off = off + 8
    elseif k == 2 then
      off = off + 18
      while off <= 0x7fff do local r = readi(off + 2) & 3; if r == 0 then break end; off = off + (r == 2 and 12 or 20) end
      off = off + 4
    elseif k == 3 then off = off + 16
    elseif k == 4 then off = off + 6 + 2 * (readi(off + 4) + 1)
    elseif k == 5 then
      local adr, n, sum = readi(off + 2), readi(off + 4), 0
      if 6 + 2 * n > 0x8000 then break end
      for i = 0, n - 1 do sum = (sum + readi(off + 6 + 2 * i)) & 0xffffffff end
      ups[#ups + 1] = fmt("%x %d %x", adr, n, sum)
      off = off + 6 + 2 * n
    elseif k == 6 then off = off + 6 + 2 * readi(off + 4)
    elseif k == 7 or k == 8 then off = off + 4
    elseif k == 9 or k == 0xc then off = off + 6
    elseif k == 0xa then off = off + 8
    elseif k == 0xb then off = off + 26
    else break end
  end
  local set = {}
  for p in pairs(rams) do set[#set + 1] = p end
  table.sort(set)
  for k, p in ipairs(set) do set[k] = fmt("%x", p) end
  return car, ram, ups, #set > 0 and table.concat(set, ",") or "-"
end

emu.register_frame_done(function()
  frame = frame + 1
  local base = (mem:read_u16(0x680000) & 0x40) ~= 0 and 0x610000 or 0x600000
  local car, ram, ups, set = walk(base)
  for _, u in ipairs(ups) do out:write(fmt("U %d %s\n", frame, u)) end
  if car and not had_car then out:write(fmt("D %d\n", frame)) end
  if ram and not had_ram then out:write(fmt("R %d\n", frame)) end
  if set ~= had_set then out:write(fmt("M %d %s\n", frame, set)) end
  if #ups > 0 or (car and not had_car) or (ram and not had_ram) or set ~= had_set then out:flush() end
  had_car, had_ram, had_set = car, ram, set
end)
_G.vr_polyram_bank_tap = mem:install_write_tap(0xe00004, 0xe00005, "vr_polyram_bank", function(offset, data, mask)
  out:write(fmt("B %d %x %x\n", frame, pcst.value, data & 0xff))
end)
_G.vr_polyram_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
