"""Which ROM bytes and branch directions the test suite really exercises.

    python3 tools/coverage.py                   # every profile, whole suite
    python3 tools/coverage.py --profile apps

A byte counts as used when it belongs to an executed instruction or is read as
data. What is left is either dead code or a behaviour no test looks at.
Fails if something is left that KNOWN does not explain. Running an instruction
is not the same as checking what it does.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import io
import os
import sys
import unittest
from build import BRANCHES, PROFILES, ROOT, assemble_profile
import machine

TESTS = ("test_power", "test_paths", "test_apps", "test_desktop", "test_oled", "test_atom", "test_board",
         "test_contract", "test_viewer")

# What no test can reach through the keyboard, the UART or the NVRAM, and why.
VECTORS = {0xFFFA, 0xFFFB, 0xFFFE, 0xFFFF}      # NMI and IRQ, never taken: both restart
KNOWN = {
    "debounce_wait": "only the timer can end this WAI; the loop is a safeguard",
    "notes_not_home": "no key sends a control code other than those handled before",
    "line_next": "no text crosses a page at its present address",
}


def trace(module):
    """Run one test module; {ROM: (pairs of pc and next pc, addresses read)}."""
    sys.path.insert(0, str(ROOT / "tests"))
    seen = {}

    class Traced(machine.MPU):
        def step(self):
            rom = getattr(self.memory, "rom", None)
            if rom is None:
                return super().step()
            steps, reads = seen.setdefault(rom, (set(), set()))
            pc = self.pc
            super().step()
            steps.add((pc, self.pc))
            return self

    plain = machine.Board.__getitem__

    def read(board, address):
        if address >= board.rom_base:
            seen.setdefault(board.rom, (set(), set()))[1].add(address)
        return plain(board, address)

    machine.MPU, machine.Board.__getitem__ = Traced, read
    suite = unittest.defaultTestLoader.loadTestsFromName(module)
    result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    if not result.wasSuccessful() or not result.testsRun:
        raise RuntimeError(f"{module} does not pass: {result}")
    return seen


def nearest(symbols, base, address):
    label, start = max(((name, value) for name, value in symbols.items()
                        if base <= value <= address and name != "ROM_BASE"),
                       key=lambda item: (item[1], item[0]))
    return f"{label}+{address - start}" if address > start else label


def report(profile, traces):
    """Bytes never used and branches that only ever went one way."""
    rom, symbols, _ = assemble_profile(profile)
    base = 0x10000 - len(rom)
    steps, reads = set(), set()
    for seen in traces:
        a, b = seen.get(rom, ((), ()))
        steps.update(a)
        reads.update(b)
    tail = symbols.get("ABI", 0xFFFA)
    occupied = set(range(base, symbols["body_end"])) | set(range(tail, 0x10000))
    unused = sorted(occupied - reads)
    names = machine.MPU.disassemble
    went = {}
    for pc, after in steps:
        if pc >= base and names[rom[pc - base]][0] in BRANCHES - {"BRA"}:
            offset = (rom[pc + 1 - base] ^ 0x80) - 0x80
            went.setdefault(pc, set()).add(after == pc + 2 + offset)
    single = sorted((pc, next(iter(ways))) for pc, ways in went.items() if len(ways) == 1)
    return (len(occupied), [(a, nearest(symbols, base, a), rom[a - base]) for a in unused],
            len(went), [(pc, nearest(symbols, base, pc), names[rom[pc - base]][0], taken)
                        for pc, taken in single])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    failed = False
    only = parser.parse_args().profile
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        traces = list(pool.map(trace, TESTS))
    for profile in [only] if only else PROFILES:
        total, unused, branches, single = report(profile, traces)
        print(f"{profile}: {total - len(unused)} of {total} B used; "
              f"{branches - len(single)} of {branches} branches seen both ways")
        for address, where, text in (
                [(a, where, f"unused {value:02x}") for a, where, value in unused] +
                [(a, where, f"{name} {'always' if taken else 'never'} taken")
                 for a, where, name, taken in single]):
            why = ("NMI/IRQ vector, never taken" if address in VECTORS
                   else KNOWN.get(where.split("+")[0]))
            failed |= why is None
            print(f"  {address:04x}  {where:20} {text:18} {why or 'NOT TESTED'}")
    if failed:
        raise SystemExit("some ROM paths are neither tested nor explained")


if __name__ == "__main__":
    main()
