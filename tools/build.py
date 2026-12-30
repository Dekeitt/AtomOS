"""Two-pass ROM linker over py65's instruction assembler (host-only)."""
import argparse
import json
import re
from pathlib import Path
from py65.assembler import Assembler
from py65.devices.mpu65c02 import MPU
from py65.utils.addressing import AddressParser

ROOT = Path(__file__).resolve().parents[1]
BASE, TOP = 0xFE00, 0x10000
BRANCHES = {"BCC", "BCS", "BEQ", "BMI", "BNE", "BPL", "BRA", "BVC", "BVS"}


def assemble(source):
    lines = [(i, s.split(";")[0].strip()) for i, s in
             enumerate(source.splitlines(), 1)]
    symbols = {}
    code = bytearray([0xFF] * (TOP - BASE))
    used = set()
    for phase in (1, 2):
        pc = BASE
        parser = AddressParser(labels=symbols)
        asm = Assembler(MPU(), parser)
        for i, line in lines:
            if not line:
                continue
            try:
                if "=" in line:
                    name, value = map(str.strip, line.split("=", 1))
                    parser.labels[name] = symbols[name] = parser.number(value)
                    continue
                if line.endswith(":"):
                    name = line[:-1]
                    if phase == 1 and name in symbols:
                        raise ValueError(f"duplicate label {name}")
                    if phase == 2 and symbols[name] != pc:
                        raise ValueError(f"unstable address {name}")
                    parser.labels[name] = symbols[name] = pc
                    continue
                op, _, arg = line.partition(" ")
                if op == ".org":
                    pc = parser.number(arg.strip())
                    continue
                if op in (".byte", ".word"):
                    width = 1 if op == ".byte" else 2
                    data = bytearray()
                    for value in arg.split(","):
                        try:
                            n = parser.number(value.strip())
                        except KeyError:
                            if phase == 2:
                                raise
                            n = 0
                        data.extend(n.to_bytes(width, "little"))
                else:
                    try:
                        data = asm.assemble(line, pc)
                    except KeyError:
                        if phase == 2:
                            raise
                        # Forward labels are always in ROM (absolute or relative).
                        data = asm.assemble(f"{op} $ffff", pc)
                    if phase == 2 and op.upper() in BRANCHES:
                        target = parser.number(arg.strip())
                        if not -128 <= target - pc - 2 <= 127:
                            raise ValueError(f"branch out of range: {line}")
                if not BASE <= pc <= pc + len(data) <= TOP:
                    raise ValueError("outside ROM")
                if phase == 2:
                    positions = set(range(pc, pc + len(data)))
                    if used & positions:
                        raise ValueError("overlapping sections")
                    used.update(positions)
                    code[pc-BASE:pc-BASE+len(data)] = data
                pc += len(data)
            except Exception as exc:
                raise ValueError(f"line {i}: {line}: {exc}") from exc
    if symbols["body_end"] > 0xFFFA or len(used) > len(code):
        raise ValueError("ROM budget exceeded")
    if used != (set(range(BASE, symbols["body_end"])) | set(range(0xFFFA, TOP))):
        raise ValueError("unexpected hole or missing hardware vectors")
    return bytes(code), symbols, len(used)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "build")
    args = p.parse_args()
    rom, symbols, used = assemble((ROOT / "src/atom.asm").read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "atom.rom").write_bytes(rom)
    (args.out / "symbols.json").write_text(json.dumps(symbols, indent=2) + "\n")
    print(f"ROM: {len(rom)} B; occupied: {used} B; padding: {len(rom)-used} B")


if __name__ == "__main__":
    main()
