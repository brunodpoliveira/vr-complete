-- Cars stage 3a, fix round 1: bytes held at a value over a window of frames (a test forcing a condition the game reads, e.g. the
-- linked-play flag 0x40dc8c across the course lock). Loaded with VR_EXTRA_LUA. Env: VR_POKE_WINDOW "addr=value:from-to[,...]"
-- (hex address, decimal value and frames): at every frame end in [from, to) the byte is written with `value`; at `to` it gets back
-- what it held at `from`. VR_POKE_LOG (path): "P <frame> <addr> <value>" at each window's first write and "Q <frame> <addr> <value>"
-- when it is put back. Frames count from 1 at the first frame end, as autoplay.lua's.
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local wins = {}
for a, v, f, t in string.gmatch(os.getenv("VR_POKE_WINDOW") or "", "(%x+)=(%d+):(%d+)-(%d+)") do
  wins[#wins + 1] = {addr = tonumber(a, 16), value = tonumber(v), from = tonumber(f), to = tonumber(t)}
end
if #wins == 0 then error("poke_window.lua: VR_POKE_WINDOW is not addr=value:from-to[,...]") end
local out = os.getenv("VR_POKE_LOG") and assert(io.open(os.getenv("VR_POKE_LOG"), "w"))
local frame = 0
emu.register_frame_done(function()
  frame = frame + 1
  _G.vr_harness = (_G.vr_harness or 0) + 1                   -- the harness's own accesses (byte_taps.lua leaves them out)
  for _, w in ipairs(wins) do
    if frame == w.from then
      w.saved = mem:read_u8(w.addr)
      if out then out:write(string.format("P %d %x %d\n", frame, w.addr, w.value)); out:flush() end
    end
    if frame >= w.from and frame < w.to then mem:write_u8(w.addr, w.value) end
    if frame == w.to and w.saved then
      mem:write_u8(w.addr, w.saved)
      if out then out:write(string.format("Q %d %x %d\n", frame, w.addr, w.saved)); out:flush() end
    end
  end
  _G.vr_harness = _G.vr_harness - 1
end)
