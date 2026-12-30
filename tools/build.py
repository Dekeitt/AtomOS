"""Two-pass ROM linker over py65's instruction assembler (host-only)."""
import argparse
import json
from pathlib import Path
from py65.assembler import Assembler
from py65.devices.mpu65c02 import MPU
from py65.utils.addressing import AddressParser

ROOT = Path(__file__).resolve().parents[1]
BASE, TOP = 0xFE00, 0x10000
BRANCHES = {"BCC", "BCS", "BEQ", "BMI", "BNE", "BPL", "BRA", "BVC", "BVS"}


def preprocess(source, oled=False, spi=False, desktop=False):
    """Compile-time OLED/SPI/DESKTOP flags and local source includes, never guest code."""
    stack = []
    active = True
    for raw in source.splitlines():
        line = raw.split(";")[0].strip()
        if line in (".if OLED", ".if SPI", ".if DESKTOP"):
            enabled = {".if OLED": oled, ".if SPI": spi, ".if DESKTOP": desktop}[line]
            stack.append((active, enabled, False))
            active = active and enabled
        elif line == ".else":
            parent, condition, seen_else = stack[-1]
            if seen_else:
                raise ValueError("duplicate .else")
            stack[-1] = parent, condition, True
            active = parent and not condition
        elif line == ".endif":
            active, _, _ = stack.pop()
        elif active:
            if line in ('.include "oled.asm"', '.include "desktop.asm"'):
                name = line.split('"')[1]
                yield from preprocess((ROOT / "src" / name).read_text(), oled, spi, desktop)
            else:
                yield raw
    if stack:
        raise ValueError("unclosed .if")


def assemble(source, oled=False, spi=False, desktop=False):
    if desktop and (not oled or spi):
        raise ValueError("desktop requires parallel OLED")
    if spi and not oled:
        raise ValueError("SPI requires OLED")
    base = (0xF800 if spi or desktop else 0xFC00) if oled else BASE
    lines = [(i, s.split(";")[0].strip()) for i, s in
             enumerate(preprocess(source, oled, spi, desktop), 1)]
    symbols = {"ROM_BASE": base}
    code = bytearray([0xFF] * (TOP - base))
    used = set()
    for phase in (1, 2):
        pc = base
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
                if not base <= pc <= pc + len(data) <= TOP:
                    raise ValueError("outside ROM")
                if phase == 2:
                    positions = set(range(pc, pc + len(data)))
                    if used & positions:
                        raise ValueError("overlapping sections")
                    used.update(positions)
                    code[pc-base:pc-base+len(data)] = data
                pc += len(data)
            except Exception as exc:
                raise ValueError(f"line {i}: {line}: {exc}") from exc
    if symbols["body_end"] > 0xFFFA or len(used) > len(code):
        raise ValueError("ROM budget exceeded")
    if used != (set(range(base, symbols["body_end"])) | set(range(0xFFFA, TOP))):
        raise ValueError("unexpected hole or missing hardware vectors")
    return bytes(code), symbols, len(used)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "build")
    p.add_argument("--profile", choices=["console", "oled", "oled-spi", "desktop"], default="console")
    args = p.parse_args()
    oled = args.profile != "console"
    spi = args.profile == "oled-spi"
    rom, symbols, used = assemble((ROOT / "src/atom.asm").read_text(), oled, spi, args.profile == "desktop")
    stem = "atom-" + args.profile if oled else "atom"
    symfile = "symbols-" + args.profile + ".json" if oled else "symbols.json"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / (stem + ".rom")).write_bytes(rom)
    (args.out / symfile).write_text(json.dumps(symbols, indent=2) + "\n")
    print(f"ROM: {len(rom)} B; occupied: {used} B; padding: {len(rom)-used} B")


if __name__ == "__main__":
    main()
