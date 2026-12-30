"""Every pair of 8-bit operands through ABI_ARITH, on bare memory for speed."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble_profile
from py65.devices.mpu65c02 import MPU

ROM, LABELS, _ = assemble_profile("apps")
OPERATIONS = {"+": lambda a, b: a + b & 255, "-": lambda a, b: a - b & 255,
              "*": lambda a, b: a * b & 255, "/": lambda a, b: a // b if b else None,
              "<": lambda a, b: int(a < b)}


class ArithmeticTests(unittest.TestCase):
    def check(self, symbol):
        memory = [0] * 0x10000
        memory[0x10000-len(ROM):] = ROM
        cpu = MPU(memory=memory)
        left, right = LABELS["ACC"], LABELS["RIGHT"]
        for a in range(256):
            for b in range(256):
                memory[left], memory[right] = a, b
                memory[0x1FE], memory[0x1FF] = 0xFF, 0x7F
                cpu.sp, cpu.a, cpu.pc = 0xFD, ord(symbol), LABELS["ABI_ARITH"]
                while cpu.pc != 0x8000:
                    cpu.step()
                expected = OPERATIONS[symbol](a, b)
                result = (cpu.a, cpu.p & 1, memory[left], memory[right])
                if result != ((ord("Z"), 1, a, b) if expected is None else (expected, 0, a, b)):
                    self.fail(f"{a} {symbol} {b}: {result}")

    def test_add(self):
        self.check("+")

    def test_subtract(self):
        self.check("-")

    def test_multiply(self):
        self.check("*")

    def test_divide(self):
        self.check("/")

    def test_less(self):
        self.check("<")


if __name__ == "__main__":
    unittest.main()
