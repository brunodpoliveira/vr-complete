-- Cars stage 2b: a view button pressed a set number of frames after each race's load, so that a view is held from before the green
-- whatever frame the load falls on (the cockpit view's tests: the view byte 0x501d02 keeps the last press for the race). Loaded with
-- VR_EXTRA_LUA alongside autoplay.lua. Frames count from 1 at the first frame end, as autoplay.lua's.
--   VR_VIEW_PRESS  "<field>:<delay>": the field (its MAME name: "VR1 (Red)" the cockpit, "VR2 (Blue)", "VR3 (Yellow)",
--                  "VR4 (Green)") held for 8 frames from `delay` frames after the frame end at which the game's mode 0x501138
--                  first reads 0x12 (the race, after the load's pass), at every race
--   VR_VIEW_LOG    lines "V <frame> <field>" at each press, "A <frame> <mode word 0x501a28>" at each change of the camera's mode
local field_name, delay = string.match(assert(os.getenv("VR_VIEW_PRESS"), "view_press.lua: VR_VIEW_PRESS is not set"), "^(.+):(%d+)$")
assert(field_name, "view_press.lua: VR_VIEW_PRESS is not <field>:<delay>")
delay = tonumber(delay)
local out = assert(io.open(assert(os.getenv("VR_VIEW_LOG"), "view_press.lua: VR_VIEW_LOG is not set"), "w"))
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local field
for _, tag in ipairs({":IN.0", ":IN.1"}) do
  for n, f in pairs(manager.machine.ioport.ports[tag].fields) do if n == field_name then field = f end end
end
assert(field, "view_press.lua: no field " .. field_name)
local frame, last_mode, press_at, last_cam = 0, nil, nil, nil
emu.register_frame_done(function()
  frame = frame + 1
  local mode = mem:read_u8(0x501138)
  if mode == 0x12 and last_mode ~= 0x12 then press_at = frame + delay end
  last_mode = mode
  if press_at and frame == press_at then field:set_value(1); out:write(string.format("V %d %s\n", frame, field_name)) end
  if press_at and frame == press_at + 8 then field:set_value(0); press_at = nil end
  local cam = mem:read_u32(0x501a28)
  if cam ~= last_cam then out:write(string.format("A %d %x\n", frame, cam)); last_cam = cam end
  if frame % 60 == 0 then out:flush() end
end)
_G.vr_view_press_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
