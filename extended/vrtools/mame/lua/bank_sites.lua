-- Linked play, stage A4 (tests/test_link_paths_mame.py): which `jsr 2799F6` (the bank's demo entry: `mov.w #0, 502294` clears the
-- direction word, then the car byte and the bank) ran: at its first instruction's write (pc 0x2799f6) the return address on the stack
-- (the jsr pushed it; the entry pushes nothing before), less the jsr's 6 bytes. Env: VR_BS_LOG (path). Lines:
-- "J <frame> <site hex> <mode 0x501138 hex> <byte 0x501180 hex>"; "END".
local out = assert(io.open(assert(os.getenv("VR_BS_LOG"), "VR_BS_LOG"), "w"))
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local st = cpu.state
local sp = st["SP"] or st["R31"]
local frame = 0
_G.vr_bs_tap = mem:install_write_tap(0x502294, 0x502297, "vr_bs", function(offset, data, mask)
  if st["PC"].value == 0x2799f6 and offset == 0x502294 then
    local ret = mem:read_u32(sp.value)
    out:write(string.format("J %d %x %x %x\n", frame, ret - 6, mem:read_u8(0x501138), mem:read_u8(0x501180)))
    out:flush()
  end
end)
emu.register_frame_done(function() frame = frame + 1 end)
_G.vr_bs_stop = emu.add_machine_stop_notifier(function() out:write("END\n"); out:close() end)
