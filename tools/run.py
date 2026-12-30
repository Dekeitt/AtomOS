"""Run a 65C02 ROM in the serial board model; Ctrl-C or Ctrl-D exits."""
import argparse
import os
import sys
import termios
import tty
from pathlib import Path
from machine import Machine

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/atom.rom")
    parser.add_argument("--nvram", type=Path, default=ROOT / "build/nvram.bin")
    parser.add_argument("--screen", type=Path, help="save OLED capture to PNG on exit")
    args = parser.parse_args()
    machine = Machine(args.rom.read_bytes(),
                      args.nvram.read_bytes() if args.nvram.exists() else None)
    if args.screen and machine.board.oled is None:
        parser.error("--screen requires an OLED ROM")
    inp = sys.stdin.buffer
    out = sys.stdout.buffer
    fd = inp.fileno()
    terminal = os.isatty(fd)
    previous = termios.tcgetattr(fd) if terminal else None
    try:
        if terminal:
            tty.setraw(fd)
        out.write(machine.run())
        out.flush()
        while data := inp.read(1):
            if data in (b"\x03", b"\x04"):
                break
            out.write(machine.run(b"\r" if data == b"\n" else data))
            out.flush()
    finally:
        if terminal:
            termios.tcsetattr(fd, termios.TCSADRAIN, previous)
        args.nvram.parent.mkdir(parents=True, exist_ok=True)
        args.nvram.write_bytes(machine.board.nvram)
        if args.screen:
            args.screen.parent.mkdir(parents=True, exist_ok=True)
            args.screen.write_bytes(machine.board.oled.png(scale=4))


if __name__ == "__main__":
    main()
