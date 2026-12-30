"""H07 against H05: work per action, and how long display and CPU stay on.

Logical model at 1 MHz. Times and duty, not current: only the board gives that.
"""
import hashlib
from build import assemble_profile
from bench_apps import measure
from machine import APPS_NV_SIZE, Machine

MHZ = 1_000_000


def session(rom, active_s, idle_s):
    """Type a key per second, then leave it alone. Lit and CPU-active seconds."""
    m = Machine(rom, desktop=True, nv_size=APPS_NV_SIZE)
    m.run()
    measure(m, b"1")
    start, cycles, lit = m.elapsed_cycles, m.cpu.processorCycles, 0
    for second in range(active_s + idle_s):
        if second < active_s:
            measure(m, b"X" if second % 50 else b"\x7f")
        end = start + (second + 1) * MHZ
        while m.elapsed_cycles < end:
            before, on = m.elapsed_cycles, m.board.oled.lit
            m.rest(min(65_000, end - before))
            lit += (m.elapsed_cycles - before) * on
        if second < active_s:                      # the part spent typing the key
            lit = (second + 1) * MHZ
    return lit / MHZ, (m.cpu.processorCycles - cycles) / MHZ


def main():
    roms = {}
    for profile in ("apps", "lowpower"):
        roms[profile], symbols, used = assemble_profile(profile)
        print(f"{profile}: ROM 2048 B, occupied {used} B, free {2048 - used} B\n"
              f"SHA256 {hashlib.sha256(roms[profile]).hexdigest()}")

    print(f"\n{'action':18}{'H05 cycles':>12}{'H07 cycles':>12}")
    machines = {p: Machine(rom, desktop=True, nv_size=APPS_NV_SIZE) for p, rom in roms.items()}
    for action, keys in (("cold boot", None), ("open notes", b"1"), ("first character", b"9"),
                         ("next character", b"+"), ("save 2 B", b"\r"), ("home", b"\x1b")):
        rows = [measure(m, keys)[1] for m in machines.values()]
        print(f"{action:18}{rows[0]:12}{rows[1]:12}")

    m = machines["lowpower"]
    start, cycles, shots = m.elapsed_cycles, m.cpu.processorCycles, m.board.keyboard.timer_fires
    m.rest(30 * MHZ)
    shots = m.board.keyboard.timer_fires - shots
    print(f"\nlit and idle: one wake-up every {(m.elapsed_cycles - start) / shots / 1000:.1f} ms, "
          f"{(m.cpu.processorCycles - cycles) / shots:.0f} cycles each, "
          f"CPU active {100 * (m.cpu.processorCycles - cycles) / (m.elapsed_cycles - start):.3f} %")
    m.press([(0, 0)])
    start = m.elapsed_cycles
    while m.board.oled.lit:
        m.rest(1000)
    print(f"dark after {(m.elapsed_cycles - start) / MHZ:.1f} s")
    before = m.instructions
    m.rest(3600 * MHZ)
    print(f"one hour dark: {m.instructions - before} instructions")
    row = measure(m, b"A")
    print(f"waking key: {row[1]} cycles")

    print(f"\n{'typing / then idle':22}{'profile':10}{'display lit s':>14}{'%':>7}{'CPU active s':>14}")
    for active, idle in ((60, 60), (60, 540), (60, 3540)):
        for profile, rom in roms.items():
            lit, cpu = session(rom, active, idle)
            print(f"{f'{active} s / {idle} s':22}{profile:10}{lit:14.1f}{100 * lit / (active + idle):7.1f}{cpu:14.3f}")


if __name__ == "__main__":
    main()
