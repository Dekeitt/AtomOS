"""Reproduce H04 native keyboard/desktop measurements and GDDRAM captures."""
import argparse
import hashlib
from pathlib import Path
from build import assemble
from keyboard import contact
from machine import Machine

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    rom, _, used = assemble((ROOT / "src/atom.asm").read_text(), oled=True, desktop=True)
    m = Machine(rom, desktop=True)
    screen = m.board.oled
    print(f"ROM {len(rom)} B, occupied {used} B, padding {len(rom)-used} B")
    print(f"SHA256 {hashlib.sha256(rom).hexdigest()}")
    print("action                       instructions  active clocks  elapsed clocks  sleep clocks  OLED data B  NV writes")
    for action, keys, capture in (
        ("cold boot", b"", "home"),
        ("open notes", b"1", None),
        ("first character", b"9", None),
        ("next character", b"+", None),
        ("complete program", b".0-.7.+.", None),
        ("save note", b"\r", "notes"),
        ("home", b"\x1b", None),
        ("open program", b"3", None),
        ("execute program", b"\r", "program"),
        ("home", b"\x1b", None),
        ("open calculator", b"2", None),
        ("FF*02=", b"FF*02=", "calc"),
    ):
        before = (m.instructions, m.cpu.processorCycles, m.elapsed_cycles, m.sleep_cycles,
                  len(screen.data_writes), len(m.board.writes))
        if keys:
            for key in keys:
                m.press([contact(bytes([key]))])
        else:
            m.run()
        after = (m.instructions, m.cpu.processorCycles, m.elapsed_cycles, m.sleep_cycles,
                 len(screen.data_writes), len(m.board.writes))
        print(f"{action:27} " + " ".join(f"{n-o:13}" for o,n in zip(before, after)))
        if args.captures and capture:
            args.captures.mkdir(parents=True, exist_ok=True)
            (args.captures/f"desktop-{capture}.png").write_bytes(screen.png(scale=4))
    zp = max(a for a in m.board.ram_writes if a < 0x100) + 1
    stack = 0x200 - min(a for a in m.board.ram_writes if a >= 0x100)
    print(f"SRAM 512 B mapped; ZP span {zp} B; stack high-water {stack} B")
    print("NVRAM 128 B; display GDDRAM 1024 B (separate)")
    for hold in (15000, 1000000):
        p = Machine(rom, desktop=True)
        p.run()
        i, c, e = p.instructions, p.cpu.processorCycles, p.elapsed_cycles
        p.press([contact(b"A")], hold_cycles=hold)  # unmapped app key on Home
        print(f"hold {hold}: {p.instructions-i} instructions, "
              f"{p.cpu.processorCycles-c} active clocks, {p.elapsed_cycles-e} elapsed clocks")
    before = m.instructions, m.cpu.processorCycles, len(screen.data_writes)
    m.idle(10000)
    assert before == (m.instructions, m.cpu.processorCycles, len(screen.data_writes))
    print("idle: zero executed instructions, active clocks and display writes; no timer armed")


if __name__ == "__main__":
    main()
