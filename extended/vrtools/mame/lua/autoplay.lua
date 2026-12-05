-- Coin up, pick a course with the wheel, floor the gas. Env: VR_COURSE (0/1/2), VR_WHEEL (paddle 0..255 overrides), VR_MANUAL ("1").
-- If VR_DLIST_LOG is set, also runs dlist_log.lua from VR_LUA_DIR.
-- Phase 26 stage 3 (plan D14): on a course with a reverse variant the course lock opens the COURSE DIRECTION screen
-- (dirscreen.py), and this answers it: the course's gas press comes early (DIR_PRESS), the pedal is lifted (DIR_LIFT), the wheel
-- goes to 128 (on the screen's NORMAL side, which also arms the wheel: plan D6) and, with VR_DIRECTION=1, to 200 (REVERSE) from
-- DIR_STEER, and the gas floored at 1400 as before is the second press: its edge at frame 1402 locks the screen on the frame the
-- course select locked on before the screen existed, so the race loads on the same frame; the paddle returns to the course's
-- value at DIR_RETURN, right after that lock, as it was held there before. START is held from DIR_PRESS with VR_MANUAL=1, so the
-- course select latches the manual transmission (0x501936) at the early lock as it did at 1402. The screen is answered only when
-- it will open: at DIR_PRESS the course select's handler (0xfc26c5) runs, the boot ROM's course lock site calls `dirlock`
-- (0xfc2788 holds a `jsr`), the cabinet is not linked ([0x40dc8c] 0) and the chosen entry ([0x501940]) has a word in the reverse
-- table (VR_REVERSE_TABLE, hex: the runner passes directory_layout()["reverse"]). VR_DIR_ANSWER=0: never answered (the gas
-- floored at 1400 and held: the screen waits for its countdown, a held pedal never confirms). VR_DIRECTION_FORCE=1 loads
-- direction.lua, which holds the flag at VR_DIRECTION on every select-screen frame (for a course no screen serves). With
-- VR_DIRECTION=1 on entries 3-9 of a set with the screen and without VR_DIRECTION_FORCE, a screen that will not be answered
-- is an error naming why (it would race in the normal direction). A VR_WHEEL_SWEEP still moving at DIR_PRESS (VR_WHEEL_FROM +
-- its frames > DIR_PRESS) is such a reason: the early press would lock whatever entry the sweep is passing, so on that run the
-- screen is not answered (the gas floored at 1400 locks the course as before the screen existed; a screen that opens is left to
-- its countdown) and one line on stderr says so.
-- Weather stage 1: on a set with the COURSE WEATHER screen (its first routine's word, VR_WEATHER_WORD, at VR_WEATHER_SELECT: the
-- runner passes both from vrtools.arcade.weather) an answered direction screen is followed by a hold and the weather screen, and
-- the answer moves so that the race still loads on the frame it did: the wheel to 200 (REVERSE) from W_STEER, the direction
-- pressed at W_PRESS (its lock two frames later), the pedal lifted and the wheel back to 128 at W_LIFT (on the weather screen's
-- DRY side, which arms it), with VR_RAIN=1 to 200 (RAIN) from W_RAIN, and the gas floored at 1400 as before is the weather's press:
-- the weather locks on 1402, where the direction locked on a set without it. VR_RAIN=1 on a run whose weather screen will not be
-- answered is an error (it would race dry).
-- Cars stage 3a: on a set with the CAR SELECT screen (its first routine's word, VR_CARSEL_WORD, at VR_CARSEL_SELECT: the runner passes
-- both from vrtools.arcade.cars.screen) an answered weather screen is followed by CAR SELECT, and the answer moves again so that the
-- race still loads on the frame it did: COURSE DIRECTION (the wheel at 128 from DIR_LIFT, REVERSE from C_DSTEER) pressed at C_DPRESS;
-- COURSE WEATHER (128 from C_DLIFT: DRY, armed; RAIN from C_RAIN) pressed at C_WPRESS; CAR SELECT (128 from C_WLIFT: the latch freed)
-- with VR_CAR_PATH's pushes ("R" right, "L" left, at most C_PUSHES; each C_PUSH_ON frames full over, then C_PUSH_OFF centred, from
-- C_STEP), and the gas floored at 1400 as before is CAR SELECT's press: it locks on 1402, where the weather locked on a set without it
-- (nothing steered: the F-1). VR_CAR_PATH on a run whose CAR SELECT will not be answered is an error (it would race the F-1).
-- Fix round 1: on a set without the weather (`--no-weather`) CAR SELECT follows COURSE DIRECTION: the direction (REVERSE from C_DSTEER)
-- is pressed at C_WPRESS, the wheel centred from C_WLIFT, the rest as above.
-- Linked play, stage A0: VR_LINK_DRIVER=1 hands everything before the race's start to the linked driver (link_cab.lua, loaded
-- through VR_EXTRA_LUA): nothing is pressed or steered here before the race's start (no coin, no START, no wheel, no screen answered,
-- no pedal floored at 1400), and a course load counts as the race's start only once the driver has coined (_G.vr_link_coined)
-- instead of after frame 800 (a linked cabinet coins some 700 frames after its link-up: an attract load can come after 800). From
-- the race's start on, everything below runs as without the switch. Unset, nothing changes.
local link_driver = os.getenv("VR_LINK_DRIVER") == "1"
local course = tonumber(os.getenv("VR_COURSE") or "0")
local manual = os.getenv("VR_MANUAL") == "1"
local lua_dir = os.getenv("VR_LUA_DIR")
-- The answer's frames. DIR_PRESS: after the course select's countdown has passed 0x180 (frame ~1126: its voice cue at 0x180 fires
-- as before), and early enough that the screen (open from DIR_PRESS + 4) has ~200 frames for the wheel before 1402, its own
-- countdown (575 frames) ending long after. DIR_LIFT: the course press's edge (DIR_PRESS + 2) has been seen; the pedal stays below
-- 128 until 1400, so the press at 1400 is a new edge. DIR_STEER: 128 from DIR_LIFT, 200 from DIR_STEER (~100 frames each for the
-- wheel: measured, the screen saw R10 <= 0x1c 4 frames after the paddle went to 128 and > 0x1c 2 frames after 200). DIR_RETURN: the lock's frame (its logic frame read the wheel before this
-- frame end), so the wheel is back at the course's value from 1402 on as it was before.
local DIR_PRESS, DIR_LIFT, DIR_STEER, DIR_RETURN = 1200, 1210, 1300, 1402
local dir_answer = os.getenv("VR_DIR_ANSWER") ~= "0"
local dir_reverse = os.getenv("VR_DIRECTION") == "1"
local dir_table = tonumber(os.getenv("VR_REVERSE_TABLE") or "", 16)
local dir_force = os.getenv("VR_DIRECTION_FORCE") == "1"
-- VR_DIR_START_OFF=1 (a test switch, with VR_MANUAL=1): START is released from DIR_LIFT while the screen is up, until the race
-- load, so that a re-latch of the transmission on the screen would show (the course select latched it at the early press).
local start_off = os.getenv("VR_DIR_START_OFF") == "1"
local answering = false
local W_STEER, W_PRESS, W_LIFT, W_RAIN = 1260, 1300, 1310, 1360
local weather_at, weather_word = tonumber(os.getenv("VR_WEATHER_SELECT") or "", 16), tonumber(os.getenv("VR_WEATHER_WORD") or "", 16)
local rain = os.getenv("VR_RAIN") == "1"
local weather = false
local C_DSTEER, C_DPRESS, C_DLIFT, C_RAIN, C_WPRESS, C_WLIFT, C_STEP = 1218, 1230, 1236, 1284, 1300, 1306, 1346
local C_PUSH_ON, C_PUSH_OFF, C_PUSHES = 4, 6, 4
local carsel_at, carsel_word = tonumber(os.getenv("VR_CARSEL_SELECT") or "", 16), tonumber(os.getenv("VR_CARSEL_WORD") or "", 16)
local car_path = os.getenv("VR_CAR_PATH") or ""
if not car_path:match("^[LR]*$") or #car_path > C_PUSHES then
  io.stderr:write("autoplay.lua: VR_CAR_PATH is at most " .. C_PUSHES .. " of L and R: " .. car_path .. "\n"); io.stderr:flush(); os.exit(3)
end
local carsel = false
-- CAR SELECT's wheel at `t` (frames from the coin at 600, as here): a push of `path` or the centre
_G.vr_carsel_wheel = function(path, t)
  local k = math.floor((t - C_STEP) / (C_PUSH_ON + C_PUSH_OFF))
  if t >= C_STEP and k < #path and (t - C_STEP) % (C_PUSH_ON + C_PUSH_OFF) < C_PUSH_ON then
    return path:sub(k + 1, k + 1) == "R" and 255 or 0
  end
  return 128
end

-- One tap on the V60 -> TGP FIFO (0xd80010 low half, 0xd80012 high half). Other scripts register listeners
-- with vr_on_fifo_word(fn) and get (word, frame): a second tap on the same range does not fire.
local frame, race_start = 0, nil
local fifo_lo, fifo_want, fifo_listeners = nil, false, {}
_G.vr_on_fifo_word = function(fn) fifo_listeners[#fifo_listeners + 1] = fn end      -- the autoboot chunk has its own env
_G.vr_race_start = function() return race_start end
local prog = manager.machine.devices[":maincpu"].spaces["program"]
_G.vr_autoplay_taps = {prog:install_write_tap(0xd80010, 0xd80013, "ap_fifo", function(offset, data, mask)
  if offset == 0xd80010 then fifo_lo = data & 0xffff
  elseif offset == 0xd80012 and fifo_lo then
    local w = ((data & 0xffff) << 16) | fifo_lo; fifo_lo = nil
    -- the course load sends 0x0680 <slot>: the race starts there (the attract demo sends it too, before the coin)
    if fifo_want then
      fifo_want = false
      local gate = (link_driver and _G.vr_link_coined == true) or (not link_driver and frame > 800)
      if gate and not race_start then race_start = frame end
    elseif w == 0x06800000 then fifo_want = true end
    for _, fn in ipairs(fifo_listeners) do fn(w, frame) end
  end
end)}

if os.getenv("VR_DLIST_LOG") and lua_dir then dofile(lua_dir .. "/dlist_log.lua") end
if os.getenv("VR_TRACE_LOG") and lua_dir then dofile(lua_dir .. "/memtrace.lua") end
if os.getenv("VR_RATE_LOG") and lua_dir then dofile(lua_dir .. "/renderrate.lua") end
if (os.getenv("VR_FRAME_LOG") or os.getenv("VR_HOLD_CLOCK")) and lua_dir then dofile(lua_dir .. "/frame_rate.lua") end   -- Phase 28
if os.getenv("VR_STALE_LOG") and lua_dir then dofile(lua_dir .. "/stale_list.lua") end   -- Phase 79: the list each pass wrote
if os.getenv("VR_STORM_LOG") and lua_dir then dofile(lua_dir .. "/storm_log.lua") end   -- weather stage 2: the storm, pass by pass
if os.getenv("VR_LIGHT_LOG") and lua_dir then dofile(lua_dir .. "/lightning_log.lua") end   -- weather stage 4: the lightning
if os.getenv("VR_PASS_LOG") and lua_dir then dofile(lua_dir .. "/pass_state.lua") end                                   -- Phase 28
if os.getenv("VR_COLLISION_LOG") and lua_dir then dofile(lua_dir .. "/collision_log.lua") end
if os.getenv("VR_AUTOPILOT") and lua_dir then dofile(lua_dir .. "/autopilot.lua") end
if (os.getenv("VR_INPUT_LOG") or os.getenv("VR_INPUT_REPLAY")) and lua_dir then dofile(lua_dir .. "/input_tape.lua") end   -- Phase 28
if os.getenv("VR_FIELD_LOG") and lua_dir then dofile(lua_dir .. "/fieldtrace.lua") end
if os.getenv("VR_HUDMAP_LOG") and lua_dir then dofile(lua_dir .. "/hudmap_log.lua") end
if os.getenv("VR_WHEELS_LOG") and lua_dir then dofile(lua_dir .. "/wheels_log.lua") end
if os.getenv("VR_ATTITUDE_LOG") and lua_dir then dofile(lua_dir .. "/attitude_log.lua") end
if os.getenv("VR_DIRECTION_FORCE") == "1" and lua_dir then dofile(lua_dir .. "/direction.lua") end
if os.getenv("VR_RACE_LOG") and lua_dir then dofile(lua_dir .. "/race_log.lua") end
if os.getenv("VR_START_LOG") and lua_dir then dofile(lua_dir .. "/start_log.lua") end
if os.getenv("VR_FIGURES_LOG") and lua_dir then dofile(lua_dir .. "/figures_log.lua") end
if os.getenv("VR_EDGES_LOG") and lua_dir then dofile(lua_dir .. "/edges_log.lua") end
if os.getenv("VR_SELECT_DIR") and lua_dir then dofile(lua_dir .. "/select_dump.lua") end
if os.getenv("VR_DIR_LOG") and lua_dir then dofile(lua_dir .. "/dirscreen_log.lua") end
if os.getenv("VR_HUD_LOG") and lua_dir then dofile(lua_dir .. "/hud_log.lua") end         -- stage 3 Task 6: the HUD name's cells
if os.getenv("VR_TILE_DUMP_DIR") and lua_dir then dofile(lua_dir .. "/tile_dump.lua") end   -- Phase 32: the tile RAM at given frames
if os.getenv("VR_HUDROWS_LOG") and lua_dir then dofile(lua_dir .. "/hudrows_log.lua") end   -- Phase 32: the HUD's rows 44-47
if os.getenv("VR_SLOT_LOG") and lua_dir then dofile(lua_dir .. "/slot_log.lua") end       -- stage 3 Task 7: the middle slot on screen
if os.getenv("VR_PIT_LOG") and lua_dir then dofile(lua_dir .. "/pit_log.lua") end         -- stage 4 Task 4: the pit stop and its crew
if os.getenv("VR_CREW_DRAW_LOG") and lua_dir then dofile(lua_dir .. "/crewdraw_log.lua") end   -- stage 4 Task 5: the crew's mirrored pushes
if os.getenv("VR_SOUND_LOG") and lua_dir then dofile(lua_dir .. "/sound_log.lua") end         -- Phase 37: the sound latch and the tunnel flag

local function field(tag, name)
  local port = manager.machine.ioport.ports[tag]
  for fname, f in pairs(port.fields) do
    if fname == name then return f end
  end
  error("no field " .. name .. " on " .. tag)
end

local coin  = field(":IN.0", "Coin 1")
local start = field(":IN.0", "1 Player Start")
local wheel = field(":WHEEL", "Paddle")
local accel = field(":ACCEL", "P1 Pedal 1")
-- select-screen zones (measured): <=150 Big Forest, ~175 Bay Bridge, >=200 Acropolis; centre (128) = Big Forest
local wheel_pos = tonumber(os.getenv("VR_WHEEL")) or ({[0] = 0, [1] = 175, [2] = 255})[course] or 0   -- VR_WHEEL: absolute paddle value
-- VR_WHEEL_FROM: the frame from which the paddle is held. Just after START is released: the game takes the paddle
-- read around coin/START as the steering centre (a hold from boot biased the whole race), and the filtered value
-- needs ~50 frames before the earliest course latch
local wheel_from = tonumber(os.getenv("VR_WHEEL_FROM") or "735")
-- VR_WHEEL_SWEEP="from:to:frames": from VR_WHEEL_FROM the paddle moves linearly from `from` to `to` over `frames`
-- frames, then holds `to` (films the select row scrolling). START is pressed at VR_START_AT (default 720): keep it
-- before the sweep, the game samples the paddle around coin/START as the steering centre and a START with the wheel
-- away from centre biases the whole race. Without a sweep the paddle holds VR_WHEEL as before.
local sweep = nil
do
  local a, b, n = string.match(os.getenv("VR_WHEEL_SWEEP") or "", "(%d+):(%d+):(%d+)")
  if a then sweep = {from = tonumber(a), to = tonumber(b), frames = tonumber(n)}; wheel_pos = sweep.to end
end
local start_at = tonumber(os.getenv("VR_START_AT") or "720")
local sweep_late = sweep ~= nil and wheel_from + sweep.frames > DIR_PRESS   -- the sweep still moving at DIR_PRESS: no early press (top)
local pokes = {}                                                -- VR_POKE="40dca1=2,...": bytes written every frame before the coin (operator settings)
for a, v in string.gmatch(os.getenv("VR_POKE") or "", "(%x+)=(%d+)") do pokes[#pokes + 1] = {tonumber(a, 16), tonumber(v)} end
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local snaps = {}                                              -- VR_SNAPS="1300,2400" (default) : frames to snapshot
for f in string.gmatch(os.getenv("VR_SNAPS") or "1300,2400", "%d+") do snaps[tonumber(f)] = true end
local snaps_after = {}                                        -- VR_SNAPS_AFTER_START="300,600": frames after the detected race start
for f in string.gmatch(os.getenv("VR_SNAPS_AFTER_START") or "", "%d+") do snaps_after[tonumber(f)] = true end
-- VR_SNAP_LOG (fix round 1b): one line per snapshot this script takes, "S <n> <frame> <frames after the race start, -1 before>",
-- n from 1 = the n-th PNG of the snapshot folder. MAME's -str also writes its own snapshot at the run's end (the next number,
-- not in this log): pick the pictures by this log, not by counting files.
local snap_log = os.getenv("VR_SNAP_LOG") and io.open(os.getenv("VR_SNAP_LOG"), "w")
local snap_n = 0

-- The race start is detected, not timed: the frame the course loads at varies between MAME invocations
-- (865..1605 seen). The wheel is held at the select position until then and centred one frame later.
emu.register_frame_done(function()
  frame = frame + 1
  if frame < 600 then for _, p in ipairs(pokes) do mem:write_u8(p[1], p[2]) end end
  if not link_driver then
    if frame == 600 then coin:set_value(1) elseif frame == 610 then coin:set_value(0) end
    if frame == start_at then start:set_value(1) elseif frame == start_at + 10 then start:set_value(0) end
  end
  if not link_driver and frame == DIR_PRESS and dir_answer and mem:read_u8(0xFC2788) == 0xE8 then     -- the set has the screen: will it open (see the top)?
    local entry, e = mem:read_u8(0x501940), mem:read_u32(0x501318)
    local why = nil
    if sweep_late then why = string.format("the wheel sweep (VR_WHEEL_FROM %d + %d frames) is still moving at frame %d", wheel_from, sweep.frames, DIR_PRESS)
    elseif not dir_table then why = "VR_REVERSE_TABLE is not set"
    elseif mem:read_u8(0x501139) ~= 0x10 then why = string.format("the mode is %02x, not the select screen's 10", mem:read_u8(0x501139))
    elseif mem:read_u8(0x40DC8C) ~= 0 then why = "linked play ([0x40dc8c] is not 0)"
    elseif not (e >= 0x400000 and e < 0x600000 and mem:read_u32(e + 0xA) == 0xFC26C5) then
      why = string.format("the select entity's handler is %x, not the course select's fc26c5", (e >= 0x400000 and e < 0x600000) and mem:read_u32(e + 0xA) or 0)
    elseif mem:read_u32(dir_table + 4 * entry) == 0 then why = string.format("entry %d's word in the reverse table (%x) is 0", entry, dir_table)
    end
    answering = why == nil
    weather = answering and weather_at ~= nil and weather_word ~= nil and mem:read_u32(weather_at) == weather_word
    carsel = answering and carsel_at ~= nil and carsel_word ~= nil and mem:read_u32(carsel_at) == carsel_word
    if car_path ~= "" and not carsel then
      io.stderr:write(string.format("autoplay.lua: VR_CAR_PATH=%s but the CAR SELECT screen will not be answered on entry %d at frame %d: %s\n",
        car_path, entry, frame, why or "the set has no CAR SELECT screen (VR_CARSEL_SELECT / VR_CARSEL_WORD)"))
      io.stderr:flush()
      os.exit(3)
    end
    -- VR_DIRECTION=1 asks for a reverse race: on a converted entry of a set with the screen, not answering would race normal
    -- (with a sweep still moving the entry read here is the one it is passing, not the one it will choose: any entry counts)
    if why and dir_reverse and not dir_force and (sweep_late or (entry >= 3 and entry <= 9)) then
      -- an error() inside a frame callback is only logged by MAME ("[LUA ERROR] in execute_function") and the run goes on, so
      -- the message goes to stderr and MAME is ended with a failure status (run_mame raises MameError with the message)
      io.stderr:write(string.format("autoplay.lua: VR_DIRECTION=1 but the COURSE DIRECTION screen will not be answered on entry %d at frame %d: %s\n", entry, frame, why))
      io.stderr:flush()
      os.exit(3)
    end
    if sweep_late then
      io.stderr:write(string.format("autoplay.lua: the COURSE DIRECTION screen is not answered: %s; the gas floored at 1400 locks the course and a screen that opens is left to its countdown\n", why))
      io.stderr:flush()
    end
    if rain and not weather then
      io.stderr:write(string.format("autoplay.lua: VR_RAIN=1 but the COURSE WEATHER screen will not be answered on entry %d at frame %d: %s\n", entry, frame,
        why or "the set has no weather screen (VR_WEATHER_SELECT / VR_WEATHER_WORD)"))
      io.stderr:flush()
      os.exit(3)
    end
  end
  if not link_driver and frame >= wheel_from and not race_start then               -- held from VR_WHEEL_FROM: the filtered wheel value needs ~50 frames, START can then confirm the choice
    local v = wheel_pos
    if sweep then
      local t = math.min(1, (frame - wheel_from) / sweep.frames)
      v = math.floor(sweep.from + (sweep.to - sweep.from) * t + 0.5)
    end
    if answering and frame >= DIR_LIFT and frame < DIR_RETURN then
      if carsel and not weather then                                             -- fix round 1: CAR SELECT after the direction
        if frame < C_WLIFT then v = (dir_reverse and frame >= C_DSTEER) and 200 or 128
        else v = _G.vr_carsel_wheel(car_path, frame) end
      elseif not weather then v = (dir_reverse and frame >= DIR_STEER) and 200 or 128
      elseif carsel then
        if frame < C_DLIFT then v = (dir_reverse and frame >= C_DSTEER) and 200 or 128
        elseif frame < C_WLIFT then v = (rain and frame >= C_RAIN) and 200 or 128
        else v = _G.vr_carsel_wheel(car_path, frame) end
      elseif frame < W_LIFT then v = (dir_reverse and frame >= W_STEER) and 200 or 128
      else v = (rain and frame >= W_RAIN) and 200 or 128 end
    end
    wheel:set_value(v)
  end
  if answering and frame >= DIR_PRESS and frame < 1400 then                        -- the early course press, then the lift
    local pressed = frame < DIR_LIFT
    if carsel then pressed = pressed or (weather and frame >= C_DPRESS and frame < C_DLIFT) or (frame >= C_WPRESS and frame < C_WLIFT)
    else pressed = pressed or (weather and frame >= W_PRESS and frame < W_LIFT) end
    accel:set_value(pressed and 255 or 0)
    if manual then start:set_value((start_off and frame >= DIR_LIFT) and 0 or 1) end
  end
  if race_start and frame == race_start + 1 then wheel:set_value(128) end
  -- VR_RACE_WHEEL: a paddle value held from the race start (an experiment's constant steer; the autopilot overrides it)
  if race_start and frame > race_start + 1 and os.getenv("VR_RACE_WHEEL") then wheel:set_value(tonumber(os.getenv("VR_RACE_WHEEL"))) end
  -- VR_RACE_STEER="from:frames:value": from race_start+from, the paddle holds `value` for `frames` frames, then centres
  if race_start and os.getenv("VR_RACE_STEER") then
    local a, n, v = string.match(os.getenv("VR_RACE_STEER"), "(%d+):(%d+):(%d+)")
    local t = frame - race_start
    if t >= tonumber(a) and t < tonumber(a) + tonumber(n) then wheel:set_value(tonumber(v)) elseif t == tonumber(a) + tonumber(n) then wheel:set_value(128) end
  end
  if race_start and frame > race_start + 1 and type(_G.vr_autopilot_wheel) == "function" then
    local v = _G.vr_autopilot_wheel()
    if v then wheel:set_value(v) end
  end
  if snaps[frame] or (race_start and snaps_after[frame - race_start]) then
    manager.machine.video:snapshot()
    snap_n = snap_n + 1
    if snap_log then snap_log:write(string.format("S %d %d %d\n", snap_n, frame, race_start and frame - race_start or -1)); snap_log:flush() end
  end
  if (not link_driver and frame >= 1400) or (race_start and frame > race_start) then      -- floor the pedal from the race start (or 1400 at the latest)
    local throttle = 255
    if race_start and type(_G.vr_autopilot_throttle) == "function" then throttle = _G.vr_autopilot_throttle() end   -- the autopilot lifts in hairpins
    accel:set_value(throttle)
    if manual then start:set_value((start_off and answering and mem:read_u8(0x501139) == 0x10) and 0 or 1) end
  end
end)
-- VR_EXTRA_LUA: other scripts to run alongside (experiments), separated by ';' (Phase 27b: race_end.lua and ranking_attract.lua)
if os.getenv("VR_EXTRA_LUA") then for path in string.gmatch(os.getenv("VR_EXTRA_LUA"), "[^;]+") do dofile(path) end end
