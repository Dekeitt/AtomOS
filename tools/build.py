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
PROFILES = ["console", "oled", "oled-spi", "desktop", "apps", "lowpower"]


def clean(raw):
    """Drop comments; 'c' becomes the hexadecimal value of that character."""
    return re.sub(r"'(.)'", lambda m: f"${ord(m[1]):02x}", raw).split(";")[0].strip()


def preprocess(source, oled=False, spi=False, desktop=False, power=False):
    """Compile-time OLED/SPI/DESKTOP/POWER flags and local source includes, never guest code."""
    stack = []
    active = True
    for raw in source.splitlines():
        line = raw.split(";")[0].strip()
        flags = {".if OLED": oled, ".if SPI": spi, ".if DESKTOP": desktop, ".if POWER": power}
        if line in flags:
            enabled = flags[line]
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
            if match := re.fullmatch(r'\.include "([a-z0-9_]+\.asm)"', line):
                yield from preprocess((ROOT / "src" / match[1]).read_text(), oled, spi, desktop,
                                      power)
            else:
                yield raw
    if stack:
        raise ValueError("unclosed .if")


def link(source, base, top, symbols, forward="$ffff"):
    """Assemble preprocessed lines into [base, top); return image, symbols, used set.

    `forward` stands for a label not seen yet: ROM labels are absolute, labels
    of a program running in page zero are not.
    """
    lines = [(i, clean(s)) for i, s in enumerate(source, 1)]
    symbols = dict(symbols)
    code = bytearray([0xFF] * (top - base))
    used = set()
    for phase in (1, 2):
        pc = base
        parser = AddressParser(labels=symbols)
        asm = Assembler(MPU(), parser)
        for i, line in lines:
            if not line:
                continue
            try:
                op, _, arg = line.partition(" ")
                if "=" in line and op != ".text":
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
                if op == ".org":
                    pc = parser.number(arg.strip())
                    continue
                if op == ".text":
                    # One display row: ASCII, bit 7 marks the last character.
                    data = bytearray(re.fullmatch(r'"(.{1,31})"', arg.strip())[1], "ascii")
                    data[-1] |= 0x80
                elif op in (".byte", ".word"):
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
                        # Relative branches only need any reachable address here.
                        target = f"${pc:04x}" if op.upper() in BRANCHES else forward
                        data = asm.assemble(f"{op} {target}", pc)
                    if phase == 2 and op.upper() in BRANCHES:
                        target = parser.number(arg.strip())
                        if not -128 <= target - pc - 2 <= 127:
                            raise ValueError(f"branch out of range: {line}")
                if not base <= pc <= pc + len(data) <= top:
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
    return bytes(code), symbols, used


def assemble(source, oled=False, spi=False, desktop=False, base=None, power=False):
    if desktop and (not oled or spi):
        raise ValueError("desktop requires parallel OLED")
    if spi and not oled:
        raise ValueError("SPI requires OLED")
    if base is None:
        base = (0xF800 if spi or desktop else 0xFC00) if oled else BASE
    code, symbols, used = link(preprocess(source, oled, spi, desktop, power),
                               base, TOP, {"ROM_BASE": base})
    # The fixed tail is the ABI jump table, if any, and the hardware vectors.
    tail = symbols.get("ABI", 0xFFFA)
    if symbols["body_end"] > tail:
        raise ValueError("ROM budget exceeded")
    if used != (set(range(base, symbols["body_end"])) | set(range(tail, TOP))):
        raise ValueError("unexpected hole or missing hardware vectors")
    return code, symbols, len(used)


def assemble_profile(profile):
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile}")
    if profile in ("apps", "lowpower"):
        return assemble((ROOT / "src/apps.asm").read_text(), oled=True, base=0xF800,
                        power=profile == "lowpower")
    return assemble((ROOT / "src/atom.asm").read_text(), profile != "console",
                    profile == "oled-spi", profile == "desktop")


def assemble_native(source, symbols):
    """Assemble a loadable H05 program to run inside the 60-byte note buffer."""
    known = {k: v for k, v in symbols.items() if k.startswith("ABI_")}
    known.update({k: symbols[k] for k in ("LEN", "NOTE", "OUTPOS", "ACC", "RIGHT", "VARS")})
    base = known["NOTE"]
    code, local, used = link(source.splitlines(), base, base + symbols["MAX"], known, "$00ff")
    if used != set(range(base, base + len(used))):
        raise ValueError("native program must be contiguous")
    code = code[:len(used)]
    if code[:1] != b"\xd8":
        raise ValueError("native program must start with CLD ($D8)")
    return code, local


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "build")
    p.add_argument("--profile", choices=PROFILES, default="console")
    args = p.parse_args()
    rom, symbols, used = assemble_profile(args.profile)
    suffix = "" if args.profile == "console" else "-" + args.profile
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"atom{suffix}.rom").write_bytes(rom)
    (args.out / f"symbols{suffix}.json").write_text(json.dumps(symbols, indent=2) + "\n")
    print(f"ROM: {len(rom)} B; occupied: {used} B; padding: {len(rom)-used} B")


if __name__ == "__main__":
    main()
