"""Deterministic H01 instruction/CPU-cycle baseline on py65, not hardware."""
import hashlib
from pathlib import Path
from build import assemble
from machine import Machine

ROOT = Path(__file__).resolve().parents[1]


def main():
    rom, symbols, used = assemble((ROOT / "src/atom.asm").read_text())
    machine = Machine(rom)
    print(f"ROM {len(rom)} B, occupied {used} B, padding {len(rom)-used} B")
    print(f"SHA256 {hashlib.sha256(rom).hexdigest()}")
    print("action                       instructions      cycles   NVRAM writes")
    for action, data in (
        ("cold boot", b""),
        ("edit 60 B", b"e" + b"A" * 60 + b"\r"),
        ("read 60 B", b"r"),
        ("save 60 B", b"s"),
        ("edit script", b"e9+.0-.\r"),
        ("execute script", b"x"),
    ):
        i, c, w = machine.instructions, machine.cpu.processorCycles, len(machine.board.writes)
        machine.run(data)
        print(f"{action:27} {machine.instructions-i:12} {machine.cpu.processorCycles-c:11} "
              f"{len(machine.board.writes)-w:14}")
    saved = Machine(rom, machine.board.nvram)
    saved.run()
    print(f"warm boot (60 B): {saved.instructions} instructions / {saved.cpu.processorCycles} cycles")
    i, c = machine.instructions, machine.cpu.processorCycles
    machine.idle(10000)
    print(f"idle (logical intervals): {machine.instructions-i} instructions / "
          f"{machine.cpu.processorCycles-c} executed cycles (not elapsed clocks)")
    zp = max(a for a in machine.board.ram_writes if a < 0x100) + 1
    stack = 0x200 - min(a for a in machine.board.ram_writes if a >= 0x100)
    print(f"RAM mapped: 512 B; zero-page span: {zp} B; stack high-water: {stack} B")
    print(f"NVRAM mapped: {len(machine.board.nvram)} B")


if __name__ == "__main__":
    main()
