"""Compare identical graphical firmware behaviour over parallel and SPI buses."""
import argparse
import hashlib
from pathlib import Path
from build import assemble
from machine import Machine

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="PNG of the parallel run")
    args = parser.parse_args()
    source = (ROOT / "src/atom.asm").read_text()
    frames = []
    for spi in (False, True):
        rom, _, used = assemble(source, oled=True, spi=spi)
        m = Machine(rom)
        screen = m.board.oled
        print(f"\n{'SPI' if spi else 'parallel'}: ROM {len(rom)} B, occupied {used} B")
        print(f"SHA256 {hashlib.sha256(rom).hexdigest()}")
        print("action                       instructions      cycles   commands    data B")
        for action, data in (
            ("cold boot", b""),
            ("begin edit", b"e"),
            ("type one character", b"9"),
            ("backspace", b"\x08"),
            ("enter program", b"9+.0-.7.+.\r"),
            ("execute program", b"x"),
            ("save", b"s"),
        ):
            i, c = m.instructions, m.cpu.processorCycles
            cmd, writes = len(screen.commands), len(screen.data_writes)
            m.run(data)
            print(f"{action:27} {m.instructions-i:12} {m.cpu.processorCycles-c:11} "
                  f"{len(screen.commands)-cmd:10} {len(screen.data_writes)-writes:9}")
        frames.append(bytes(screen.vram))
        if not spi and args.capture:
            args.capture.parent.mkdir(parents=True, exist_ok=True)
            args.capture.write_bytes(screen.png(scale=4))
        idle_before = m.instructions, m.cpu.processorCycles, len(screen.data_writes)
        m.idle(10000)
        assert idle_before == (m.instructions, m.cpu.processorCycles, len(screen.data_writes))
        print("idle: zero executed instructions, cycles and display writes")
        zp = max(a for a in m.board.ram_writes if a < 0x100) + 1
        stack = 0x200 - min(a for a in m.board.ram_writes if a >= 0x100)
        print(f"SRAM: 512 B mapped, ZP span {zp} B, stack high-water {stack} B")
        print("NVRAM 128 B; display GDDRAM 1024 B (separate)")
        reloaded = Machine(rom, m.board.nvram)
        reloaded.run()
        print(f"warm boot (10 B): {reloaded.instructions} instructions / "
              f"{reloaded.cpu.processorCycles} cycles")
    assert frames[0] == frames[1]
    print("\nBoth final 1024-byte GDDRAM images identical.")


if __name__ == "__main__":
    main()
