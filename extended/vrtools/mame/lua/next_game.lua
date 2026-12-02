-- Cars stage 5, fix round 1 (Important 2): a second game started from the first game's results (a coin and START there). The game
-- still passes through the attract's opening (mode 0x02, then 0x03, whose load writes the time record pointer again) before the
-- second game's course select, so the second game's start time alone cannot tell the time record pointer's put-back
-- (cars/field.py's emit_restore) from its absence: the M lines log the pointer itself, inside the end modes and at the attract's
-- opening (tests/test_cars_field_mame.py asserts both). Loaded with VR_EXTRA_LUA alongside autoplay.lua (its frame callback runs
-- after autoplay's and sets the inputs over them). The first game's clock is not touched here (clock_out.lua may end it early by
-- time over). Env:
--   VR_NEXT_LOG        the log (required)
--   VR_NEXT_GAME       "wheel:direction:rain:path": the second game, as race_end.lua's VR_END_NEXT item (the paddle on the course
--                      select, REVERSE when direction is 1, RAIN when rain is 1, CAR SELECT's pushes `path` of L and R: "" the F-1)
--   VR_NEXT_AFTER      frames from the first frame end the mode byte reads RESULT (0x16: the results, after a goal or a time over)
--                      to the coin (default 60); START follows 120 frames after the coin, as autoplay.lua's coin at 600 and START
--                      at 720, and the second game's screens are answered on autoplay.lua's frames counted from that coin as from
--                      600 (race_end.lua's VR_END_NEXT schedule), these inputs ending at the second game's load
--   VR_NEXT_LINE       the second race's autopilot line (a centreline CSV, autopilot.lua's `vr_autopilot_load` at its load)
--   VR_CAR_BYTE        the car index's address (hex; required: cars/layout.py's CAR_BYTE), logged
-- Lines (frames from 1 at the first frame end, as autoplay.lua counts them):
--   L <frame>                    a race load (the first frame end the mode byte 0x501139 reads 0x11 after another mode)
--   M <frame> <mode> <car index> <pointer 0x501968> <clock 0x50116c>
--                                every frame end at which the mode, the index or the pointer changes (hex but the frame and clock)
--   C <frame>                    the coin of the second game
--   E <frame>                    the end: the second game's load seen (no input set here after it)
local out = assert(io.open(assert(os.getenv("VR_NEXT_LOG"), "next_game.lua: VR_NEXT_LOG is not set"), "w"))
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local function field(tag, name)
  for n, f in pairs(manager.machine.ioport.ports[tag].fields) do if n == name then return f end end
  error("next_game.lua: no field " .. name .. " on " .. tag)
end
local coin, start = field(":IN.0", "Coin 1"), field(":IN.0", "1 Player Start")
local wheel, accel = field(":WHEEL", "Paddle"), field(":ACCEL", "P1 Pedal 1")
local w, d, r, p = string.match(os.getenv("VR_NEXT_GAME") or "", "^(%d+):([01]):([01]):([LR]*)$")
if not w then error("next_game.lua: VR_NEXT_GAME is not wheel:direction:rain:path: " .. tostring(os.getenv("VR_NEXT_GAME"))) end
local next_wheel, next_reverse, next_rain, next_path = tonumber(w), d == "1", r == "1", p
local after = tonumber(os.getenv("VR_NEXT_AFTER") or "60")
local next_line = os.getenv("VR_NEXT_LINE")
local car_at = tonumber(os.getenv("VR_CAR_BYTE") or "", 16)
if not car_at then error("next_game.lua: VR_CAR_BYTE is missing or not hex") end
local wx_at, wx_word = tonumber(os.getenv("VR_WEATHER_SELECT") or "", 16), tonumber(os.getenv("VR_WEATHER_WORD") or "", 16)
local weather = wx_at ~= nil and wx_word ~= nil and mem:read_u32(wx_at) == wx_word
local cs_at, cs_word = tonumber(os.getenv("VR_CARSEL_SELECT") or "", 16), tonumber(os.getenv("VR_CARSEL_WORD") or "", 16)
local carsel = cs_at ~= nil and cs_word ~= nil and mem:read_u32(cs_at) == cs_word
if next_path ~= "" and not carsel then error("next_game.lua: a CAR SELECT path on a set without CAR SELECT") end
if #next_path > 4 then io.stderr:write("next_game.lua: a CAR SELECT path is at most 4 pushes\n"); io.stderr:flush(); os.exit(3) end
local RESULT = 0x16
local frame, loads, prev_mode, last, results_at, coin_at, done = 0, 0, nil, "", nil, nil, false
emu.register_frame_done(function()
  frame = frame + 1
  local mode = mem:read_u8(0x501139)
  if mode == 0x11 and prev_mode ~= 0x11 then
    loads = loads + 1
    out:write(string.format("L %d\n", frame))
    if loads == 2 then
      done = true
      out:write(string.format("E %d\n", frame))
      if next_line then
        if type(_G.vr_autopilot_load) ~= "function" then error("next_game.lua: VR_NEXT_LINE without autopilot.lua") end
        _G.vr_autopilot_load(next_line)
      end
    end
  end
  prev_mode = mode
  local s = string.format("%02x %x %x", mode, mem:read_u8(car_at), mem:read_u32(0x501968))
  if s ~= last then out:write(string.format("M %d %s %d\n", frame, s, mem:read_i32(0x50116C))); last = s end
  if loads == 1 and not results_at and mode == RESULT then results_at = frame end
  if results_at and not coin_at and frame == results_at + after then coin_at = frame; out:write(string.format("C %d\n", frame)) end
  if coin_at and not done then                     -- the second game up to its load, on autoplay.lua's frames (coin at 600)
    local t = frame - coin_at + 600
    coin:set_value((t < 610) and 1 or 0)
    start:set_value((t >= 720 and t < 730) and 1 or 0)
    local v, gas = (t < 735) and 128 or next_wheel, 0
    if (t >= 1200 and t < 1210) or t >= 1400 then gas = 255 end
    if t >= 1210 and t < 1402 then v = (next_reverse and t >= 1300) and 200 or 128 end
    if carsel and not weather then
      if t >= 1300 and t < 1306 then gas = 255 end
      if t >= 1210 and t < 1306 then v = (next_reverse and t >= 1218) and 200 or 128
      elseif t >= 1306 and t < 1402 then v = _G.vr_carsel_wheel(next_path, t) end
    elseif carsel then
      if (t >= 1230 and t < 1236) or (t >= 1300 and t < 1306) then gas = 255 end
      if t >= 1210 and t < 1236 then v = (next_reverse and t >= 1218) and 200 or 128
      elseif t >= 1236 and t < 1306 then v = (next_rain and t >= 1284) and 200 or 128
      elseif t >= 1306 and t < 1402 then v = _G.vr_carsel_wheel(next_path, t) end
    elseif weather then
      if t >= 1300 and t < 1310 then gas = 255 end
      if t >= 1210 and t < 1402 then v = (next_reverse and t >= 1260 and t < 1310) and 200 or 128 end
      if next_rain and t >= 1360 and t < 1402 then v = 200 end
    end
    wheel:set_value(v); accel:set_value(gas)
  end
  out:flush()
end)
