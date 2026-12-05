-- Linked play, stage A0: one cabinet's driver in a linked group (docs/superpowers/plans/2026-12-02-linked-stage-A0-ground.md, §1-§2).
-- Loaded with VR_EXTRA_LUA beside autoplay.lua run with VR_LINK_DRIVER=1 (which then presses and steers nothing before the race's
-- start): its frame callback runs after autoplay's, so its port writes win on the frames it drives. tests/linked.py writes its
-- environment; every address comes from there (hex) but the share's, the mode bytes and the select entity's, which autoplay names.
--
-- What it does: counts from the link-up (share byte 0 first reads 1; with VR_LINK_ALONE=1, a cabinet whose LINK ID is NO LINK,
-- from the boot); coins VR_LINK_COIN frames after it (unset: never), presses START 100 frames after the coin, holds the wheel at 128
-- from the coin and at the pick's value from 15 frames after START; answers each screen from that screen's own phase and shown
-- cells, never at fixed frames (COURSE SELECT: the handler choosing a course and the entry shown on the pick for 30 frames, the
-- wheel held 50; COURSE DIRECTION and COURSE WEATHER: armed at 128, then the pick's side, the choice shown on the pick for 4 frames;
-- CAR SELECT: drawn and open, pushes towards the pick, centred while latched; each with a gas press unless VR_LINK_PRESS leaves
-- that screen to its countdown); a screen that does not open is not answered. At the load it hands the autopilot the line of the
-- entry and direction loaded (VR_LINK_LINES; a line missing, or autopilot.lua not loaded, ends MAME with status 3 and a message,
-- never a silent fallback) and writes no port until the race's end. VR_LINK_AGAIN drives a second game, its coin
-- counted from the attract's first load after the race; VR_LINK_QUIT ends this MAME at an event.
--
-- Env:
--   VR_LINK_LOG    the log (required)
--   VR_LINK_ADDR   "menu=..,data=..,dir=..,weather=..,car=..,laps=..,cs=..,timeptr=.." (hex): the cells (dir: the direction word,
--                  its flag; DIR_PHASE, DIR_ARMED, DIR_SHOWN the three bytes after it; cs: CAR SELECT's cells, CS_STATE first)
--   VR_LINK_VALUES "dchoose=..,dlocked=..,armed=..,wopen=..,wlocked=..,cars=..,csopen=..,cslocked=..,csdrawn=.." (hex): the
--                  screens' phase values (COURSE DIRECTION's choosing and locked phases, the armed value, COURSE WEATHER's, CAR SELECT's)
--   VR_LINK_REGION "lo-hi" (hex): the frame bytes the B lines log (tests/linked.py's REGION)
--   VR_LINK_COIN, VR_LINK_ENTRY (the menu entry the pick must show; unset with a raw wheel), VR_LINK_WHEEL, VR_LINK_DIRECTION,
--   VR_LINK_WEATHER, VR_LINK_CAR, VR_LINK_PRESS ("1111": the gas on each of the four screens' pick)
--   VR_LINK_AGAIN  "coin:entry:wheel:direction:weather:car:press" (entry "-" for a raw wheel): the second game
--   VR_LINK_QUIT   "event:frames": this MAME exits that many frames after the event (an event of the E lines)
--   VR_LINK_WATCH  "addr:bytes,..." (hex address): read at each of the moments (X lines)
--   VR_LINK_LINES  "entry:direction=path;...": the autopilot's line per entry and direction, handed over at each load
--   VR_LINK_TABLES "lo-hi,..." (hex): write taps on those ranges from the first load (T lines)
--   VR_LINK_WRITES "lo-hi,..." (hex): write taps on those ranges from the boot (W lines; stage A2, fix round 1: the TIMER a joiner's
--                  state 0 writes)
-- Lines (frames counted from 1 at the first frame end, as autoplay.lua counts them; g the game, 1 or 2):
--   F <frame> <next mode> <mode> <sub-state> <select countdown> <shared countdown> <header 16 bytes> <menu> <data> <flag> <weather>
--     <car> <laps> <DIR_PHASE> <DIR_ARMED> <DIR_SHOWN> <CS_STATE> <CS_SHOWN> <handler>          every frame (hex: modes, header,
--     phase cells, handler)
--   B <frame> <region> <hex>        region own (0xb00010) or s1..s4 (slot k): its bytes VR_LINK_REGION (linked.REGION), whenever
--                                   they change
--   E <frame> <g> <event>           link, coin, start, lock:course, lock:direction, lock:weather, lock:car, settled, load, green, end,
--                                   attract (the attract's first load after the race's end), quit
--   R <frame> <g> <entry> <template> <direction> <weather> <car> <laps>          the cells at the load (its last frame end)
--   G <frame> <g> <24 words hex>    the time record the pointer names, at the green
--   X <frame> <g> <moment> <addr> <hex>
--   T <frame> <g> <pc> <addr> <data> <mask>
--   W <frame> <pc> <addr> <data> <mask>
local out = assert(io.open(assert(os.getenv("VR_LINK_LOG"), "link_cab.lua: VR_LINK_LOG is not set"), "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local function field(tag, name)
  local port = manager.machine.ioport.ports[tag]
  for n, f in pairs(port.fields) do if n == name then return f end end
  error("link_cab.lua: no field " .. name .. " on " .. tag)
end
local coin_f, start_f = field(":IN.0", "Coin 1"), field(":IN.0", "1 Player Start")
local wheel_f, accel_f = field(":WHEEL", "Paddle"), field(":ACCEL", "P1 Pedal 1")
local function kv(s)
  local t = {}
  for k, v in string.gmatch(s or "", "(%w+)=(%x+)") do t[k] = tonumber(v, 16) end
  return t
end
local A, V = kv(os.getenv("VR_LINK_ADDR")), kv(os.getenv("VR_LINK_VALUES"))
for _, k in ipairs({"menu", "data", "dir", "weather", "car", "laps", "cs", "timeptr"}) do
  if not A[k] then error("link_cab.lua: VR_LINK_ADDR has no " .. k) end
end
for _, k in ipairs({"dchoose", "dlocked", "armed", "wopen", "wlocked", "cars", "csopen", "cslocked", "csdrawn"}) do
  if not V[k] then error("link_cab.lua: VR_LINK_VALUES has no " .. k) end
end
local SHARE, OWN, SLOT0, FRAME_BYTES = 0xB00000, 0xB00010, 0xB00010, 0x1C4
local LO, HI = string.match(os.getenv("VR_LINK_REGION") or "", "^(%x+)-(%x+)$")
if not LO then error("link_cab.lua: VR_LINK_REGION is not lo-hi (hex)") end
LO, HI = tonumber(LO, 16), tonumber(HI, 16)
local function fail(msg)                   -- an error() in a frame callback is only logged: MAME is ended with a failure status
  io.stderr:write("link_cab.lua: " .. msg .. "\n"); io.stderr:flush(); os.exit(3)
end
local SELECT_ENTITY, CHOOSING = 0x501318, 0xFC26C5
local function game_of(coin, entry, wheel, dir, wx, car, press)
  return {coin = tonumber(coin), entry = tonumber(entry), wheel = tonumber(wheel), dir = tonumber(dir) or 0,
          wx = tonumber(wx) or 0, car = tonumber(car) or 0, press = press or "1111"}
end
local games = {game_of(os.getenv("VR_LINK_COIN"), os.getenv("VR_LINK_ENTRY"), os.getenv("VR_LINK_WHEEL"),
                       os.getenv("VR_LINK_DIRECTION"), os.getenv("VR_LINK_WEATHER"), os.getenv("VR_LINK_CAR"), os.getenv("VR_LINK_PRESS"))}
if os.getenv("VR_LINK_AGAIN") then
  local c, e, w, d, x, k, p = string.match(os.getenv("VR_LINK_AGAIN"), "^(%d+):([-%d]+):(%d+):([01]):([01]):(%d):([01]+)$")
  if not c then error("link_cab.lua: VR_LINK_AGAIN is not coin:entry:wheel:direction:weather:car:press") end
  games[2] = game_of(c, e ~= "-" and e or nil, w, d, x, k, p)
end
local alone = os.getenv("VR_LINK_ALONE") == "1"
local quit_event, quit_after = string.match(os.getenv("VR_LINK_QUIT") or "", "^([%w:]+):(%d+)$")
quit_after = tonumber(quit_after)
local watch = {}
for a, n in string.gmatch(os.getenv("VR_LINK_WATCH") or "", "(%x+):(%d+)") do watch[#watch + 1] = {tonumber(a, 16), tonumber(n)} end
local lines = {}
for e, d, path in string.gmatch(os.getenv("VR_LINK_LINES") or "", "(%d+):([01])=([^;]+)") do lines[e .. ":" .. d] = path end
local tables = {}
for lo, hi in string.gmatch(os.getenv("VR_LINK_TABLES") or "", "(%x+)-(%x+)") do tables[#tables + 1] = {tonumber(lo, 16), tonumber(hi, 16)} end
_G.vr_link_taps = {}

local frame, link_at, quit_at = 0, nil, nil
_G.vr_link_writes = {}
for lo, hi in string.gmatch(os.getenv("VR_LINK_WRITES") or "", "(%x+)-(%x+)") do
  _G.vr_link_writes[#_G.vr_link_writes + 1] = mem:install_write_tap(tonumber(lo, 16), tonumber(hi, 16), "link_writes" .. #_G.vr_link_writes,
    function(offset, data, mask)
      out:write(string.format("W %d %x %x %x %x\n", frame, cpu.state["PC"].value, offset, data, mask))
    end)
end
local g, st = 1, {}                        -- the game driven and its state
local last_regions = {}
local function bytes_hex(a, n)
  local t = {}
  _G.vr_harness = (_G.vr_harness or 0) + 1                   -- the harness's own reads (byte_taps.lua leaves them out)
  for i = 0, n - 1 do t[#t + 1] = string.format("%02x", mem:read_u8(a + i)) end
  _G.vr_harness = _G.vr_harness - 1
  return table.concat(t)
end
local function event(name, at)
  out:write(string.format("E %d %d %s\n", at or frame, g, name))
  if quit_event and quit_event == name and g == 1 and not quit_at then quit_at = (at or frame) + quit_after end
end
local function watched(moment, at)
  for _, w in ipairs(watch) do out:write(string.format("X %d %d %s %x %s\n", at or frame, g, moment, w[1], bytes_hex(w[1], w[2]))) end
end
local function watched_now()
  local t = {}
  for _, w in ipairs(watch) do t[#t + 1] = bytes_hex(w[1], w[2]) end
  return t
end
local function cells()
  return {mem:read_u8(A.menu), mem:read_u8(A.data), mem:read_u8(A.dir), mem:read_u8(A.weather), mem:read_u8(A.car),
          mem:read_u8(A.laps)}
end
local function handler()
  local e = mem:read_u32(SELECT_ENTITY)
  if e >= 0x400000 and e < 0x600000 then return mem:read_u32(e + 0xA) end
  return 0
end
local function start_game(at)
  local G = games[g]
  st = {coin = at + G.coin, pick = nil, stable = 0, last_shown = nil, press_until = nil, pressed = {}, count = 0,
        was_choosing = false, phase = 0, cs_state = 0, settled = false, loading = false, loaded = false, green = false,
        ended = false, attract = nil, prev = nil, prev_watch = nil}
end
local function press(screen)
  if st.pressed[screen] then return end
  st.pressed[screen], st.press_until = true, frame + (screen == "course" and 10 or 6)
end

emu.register_frame_done(function()
  frame = frame + 1
  local status, nmode, mode = mem:read_u8(SHARE), mem:read_u8(0x501139), mem:read_u8(0x501138)
  local sub, h = mem:read_u8(0x501180), handler()
  local c = cells()
  local phase, armed, shown = mem:read_u8(A.dir + 1), mem:read_u8(A.dir + 2), mem:read_u8(A.dir + 3)
  local cs_state, cs_draw, cs_shown, cs_latch = mem:read_u8(A.cs), mem:read_u8(A.cs + 1), mem:read_u8(A.cs + 2), mem:read_u8(A.cs + 3)
  out:write(string.format("F %d %02x %02x %d %d %d %s %d %d %d %d %d %d %02x %02x %02x %02x %02x %x\n", frame, nmode, mode, sub,
    mem:read_i32(0x50113C), mem:read_i32(0x5011AC), bytes_hex(SHARE, 16), c[1], c[2], c[3], c[4], c[5], c[6], phase, armed, shown,
    cs_state, cs_shown, h))
  local regions = {{"own", OWN}}
  for k = 1, 4 do regions[#regions + 1] = {"s" .. k, SLOT0 + k * FRAME_BYTES} end
  for _, r in ipairs(regions) do
    local x = bytes_hex(r[2] + LO, HI - LO + 1)
    if x ~= last_regions[r[1]] then out:write(string.format("B %d %s %s\n", frame, r[1], x)); last_regions[r[1]] = x end
  end
  if not link_at and status == 1 and not alone then link_at = frame; event("link") end
  if g == 1 and not st.coin and games[1].coin and (alone or link_at) then start_game(alone and 0 or link_at) end
  if st.coin and not st.loaded then                                -- driving: from the coin to the load
    local G, t = games[g], frame - st.coin
    local w, gas = 128, 0
    if t >= 0 then
      if t == 0 then event("coin"); if g == 1 then _G.vr_link_coined = true end end
      if t == 100 then event("start") end
      coin_f:set_value((t < 10) and 1 or 0)
      start_f:set_value((t >= 100 and t < 110) and 1 or 0)
      if t >= 115 then w = G.wheel or 128 end
      if nmode == 0x10 and h == CHOOSING then                      -- COURSE SELECT
        st.was_choosing = true
        if c[1] == st.last_shown then st.stable = st.stable + 1 else st.stable, st.last_shown = 0, c[1] end
        if G.press:sub(1, 1) == "1" and t >= 165 and st.stable >= 30 and (G.entry == nil or c[1] == G.entry) then press("course") end
      elseif nmode == 0x10 and st.was_choosing and not st.locked_course then
        st.locked_course = true; event("lock:course")
      end
      if nmode == 0x10 and phase ~= st.phase then                  -- the screens' locks, from their own phase cells
        if phase == V.dlocked then event("lock:direction") elseif phase == V.wlocked then event("lock:weather") end
        st.phase = phase
      end
      if nmode == 0x10 and phase == V.cars and cs_state ~= st.cs_state then
        if cs_state == V.cslocked then event("lock:car") end
        st.cs_state = cs_state
      end
      if nmode == 0x10 and phase == V.dchoose and shown <= 1 then  -- COURSE DIRECTION
        w = (armed == V.armed and G.dir == 1) and 200 or 128
        if armed == V.armed and shown == G.dir then st.count = st.count + 1 else st.count = 0 end
        if G.press:sub(2, 2) == "1" and st.count >= 4 then press("direction") end
      elseif nmode == 0x10 and phase == V.wopen and shown <= 1 then          -- COURSE WEATHER
        w = (armed == V.armed and G.wx == 1) and 200 or 128
        if armed == V.armed and shown == G.wx then st.count = st.count + 1 else st.count = 0 end
        if G.press:sub(3, 3) == "1" and st.count >= 4 then press("weather") end
      elseif nmode == 0x10 and phase == V.cars and cs_state == V.csopen and cs_draw == V.csdrawn then   -- CAR SELECT
        if cs_latch ~= 0 then w = 128
        elseif cs_shown < G.car then w = 255
        elseif cs_shown > G.car then w = 0
        else w = 128 end
        if cs_shown == G.car then st.count = st.count + 1 else st.count = 0 end
        if G.press:sub(4, 4) == "1" and st.count >= 4 then press("car") end
      elseif nmode == 0x10 and (phase == V.dlocked or phase == V.wlocked or (phase == V.cars and cs_state == V.cslocked)) then
        st.count = 0
      end
      if st.press_until and frame < st.press_until then gas = 255 end
      if nmode == 0x10 and sub >= 5 and not st.settled then st.settled = true; event("settled"); watched("settled") end
      wheel_f:set_value(w)
      accel_f:set_value(gas)
    end
    if nmode == 0x11 and not st.loading then                       -- the load: the autopilot's line for what is loaded
      st.loading = true
      local key = c[1] .. ":" .. ((c[3] ~= 0) and 1 or 0)
      if not lines[key] then fail("no autopilot line for entry and direction " .. key .. " (VR_LINK_LINES)") end
      if type(_G.vr_autopilot_load) ~= "function" then fail("VR_LINK_LINES without autopilot.lua (VR_AUTOPILOT)") end
      _G.vr_autopilot_load(lines[key])
      if g == 1 and #_G.vr_link_taps == 0 then
        for k, r in ipairs(tables) do
          _G.vr_link_taps[#_G.vr_link_taps + 1] = mem:install_write_tap(r[1], r[2], "link_tables" .. k, function(offset, data, mask)
            out:write(string.format("T %d %d %x %x %x %x\n", frame, g, cpu.state["PC"].value, offset, data, mask))
          end)
        end
      end
    end
    if st.loading and nmode ~= 0x11 then                           -- the load's last frame end was the frame before
      st.loaded = true
      local p = st.prev
      event("load", frame - 1)
      out:write(string.format("R %d %d %d %d %d %d %d %d\n", frame - 1, g, p[1], p[2], p[3], p[4], p[5], p[6]))
      for k, w in ipairs(watch) do out:write(string.format("X %d %d load %x %s\n", frame - 1, g, w[1], st.prev_watch[k])) end
    end
  end
  if st.loaded and not st.ended then
    if not st.green and nmode == 0x14 then
      st.green = true; event("green"); watched("green")
      local ptr, t = mem:read_u32(A.timeptr), {}
      for k = 0, 23 do t[#t + 1] = string.format("%08x", mem:read_u32(ptr + 4 * k)) end
      out:write(string.format("G %d %d %s\n", frame, g, table.concat(t, ",")))
    elseif st.green and (nmode < 0x11 or nmode > 0x14) then
      st.ended = true; event("end"); watched("end")
    end
  end
  if st.ended and not st.attract and nmode == 0x02 then st.attract = frame; event("attract") end      -- the attract's first load
  if st.attract and g == 1 and games[2] then g = 2; start_game(st.attract) end      -- the second game: its coin counted from there
  st.prev, st.prev_watch = c, (#watch > 0) and watched_now() or nil
  if quit_at and frame >= quit_at then event("quit"); out:flush(); manager.machine:exit() ; quit_at = math.huge end
  out:flush()
end)
