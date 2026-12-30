"""H05 against H04 on the same actions, and bytecode against native code."""
import argparse
import hashlib
from pathlib import Path
from build import ROOT, assemble_native, assemble_profile
from keyboard import contact
from machine import APPS_NV_SIZE, NV_SIZE, Machine
import record

COLUMNS = "instructions  active clocks  elapsed clocks  OLED data B  NV writes"


def measure(m, keys):
    def state():
        return (m.instructions, m.cpu.processorCycles, m.elapsed_cycles,
                len(m.board.oled.data_writes), len(m.board.writes))
    before = state()
    if keys is None:
        m.run()
    for key in keys or b"":
        m.board.keyboard.set_contacts([contact(bytes([key]))])
        m.run(release_at=m.elapsed_cycles + 15000, limit=5_000_000)
    return [new - old for old, new in zip(before, state())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()

    def capture(m, name):
        if args.captures:
            args.captures.mkdir(parents=True, exist_ok=True)
            (args.captures / f"apps-{name}.png").write_bytes(m.board.oled.png(scale=4))

    machines = {}
    for profile, size in (("desktop", NV_SIZE), ("apps", APPS_NV_SIZE)):
        rom, symbols, used = assemble_profile(profile)
        machines[profile] = Machine(rom, desktop=True, nv_size=size)
        print(f"{profile}: ROM {len(rom)} B, occupied {used} B, padding {len(rom)-used} B, "
              f"NVRAM {size} B\nSHA256 {hashlib.sha256(rom).hexdigest()}")
    # Views have different numbers: calculator is 2 in H04, 3 in H05.
    print(f"\n{'action':22} profile  {COLUMNS}")
    for action, h04, h05 in (
        ("cold boot", None, None), ("open notes", b"1", b"1"),
        ("first character", b"9", b"9"), ("next character", b"+", b"+"),
        ("complete program", b".0-.7.+.", b".0-.7.+."), ("save 10 B", b"\r", b"\r"),
        ("home", b"\x1b", b"\x1b"), ("open program", b"3", b"2"),
        ("execute program", b"\r", b"\r"), ("home", b"\x1b", b"\x1b"),
        ("open calculator", b"2", b"3"), ("one digit", b"F", b"F"),
        ("F*02=", b"F*02=", b"F*02="), ("home", b"\x1b", b"\x1b"),
    ):
        for profile, keys in (("desktop", h04), ("apps", h05)):
            row = measure(machines[profile], keys)
            print(f"{action:22} {profile:8}" + " ".join(f"{value:13}" for value in row))
        if action == "save 10 B":
            capture(machines["apps"], "notes")
        if action == "F*02=":
            capture(machines["apps"], "calculator")
    m = machines["apps"]
    capture(m, "home")
    for profile, m in machines.items():
        zp = max(a for a in m.board.ram_writes if a < 0x100) + 1
        stack = 0x200 - min(a for a in m.board.ram_writes if a >= 0x100)
        print(f"{profile}: SRAM 512 B mapped; ZP span {zp} B; stack high-water {stack} B")

    rom, symbols, _ = assemble_profile("apps")
    programs = ROOT / "programs"
    print(f"\n{'primes below 50':22} stored B  {COLUMNS}")
    outputs = []
    for name, data in (
        ("interpreted", (programs / "primes.txt").read_bytes().strip()),
        ("native", assemble_native((programs / "primes.asm").read_text(), symbols)[0]),
    ):
        nvram = record.expand(b"\xff" * NV_SIZE)
        record.put(nvram, 0, data)
        m = Machine(rom, nvram, desktop=True, nv_size=APPS_NV_SIZE)
        m.run()
        measure(m, b"2")
        row = measure(m, b"\r")
        outputs.append(bytes(m.board.oled.vram[768:]))
        print(f"{name:22} {len(data):8} " + " ".join(f"{value:13}" for value in row))
        if name == "interpreted":
            capture(m, "run")
    assert outputs[0] == outputs[1]
    print("Both runs draw identical pixels.")


if __name__ == "__main__":
    main()
