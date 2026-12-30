"""H04 ROM: physical contacts, native UI, arithmetic, durability and idle."""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble
from keyboard import KEYS, contact
from machine import Machine, PowerLoss

SRC = (ROOT / "src/atom.asm").read_text()
ROM, LABELS, USED = assemble(SRC, oled=True, desktop=True)


def keys(m, data):
    for key in data:
        m.press([contact(bytes([key]))])


def glyph(ch):
    """Expected native font columns straight from immutable ROM data."""
    off = LABELS["oled_font"] - (0x10000 - len(ROM)) + 2 * (ord(ch) - 32)
    bits = int.from_bytes(ROM[off:off+2], "little")
    return bytes(((bits >> (5*i) & 31) << 1 for i in range(3))) + b"\0"


def pixels(text):
    return b"".join(glyph(ch) for ch in text)


class DesktopTests(unittest.TestCase):
    def boot(self, nvram=None, cut_after=None):
        m = Machine(ROM, nvram, cut_after, desktop=True)
        self.assertEqual(m.run(), b"")
        self.assert_idle(m)
        return m

    def assert_idle(self, m):
        self.assertTrue(m.cpu.waiting)
        self.assertFalse(m.board.irq)
        self.assertIsNone(m.board.keyboard.deadline)
        self.assertEqual(m.board.keyboard.ier, 2)
        self.assertEqual(m.board.keyboard.ora, 0)
        self.assertEqual(m.board.keyboard.pcr, 0)
        self.assertEqual(m.board.tx, b"")

    def note(self, m):
        return bytes(m.board.ram[8:8+m.board.ram[0]])

    def line(self, m, page, expected, col=0):
        start = page * 128 + col * 4
        self.assertEqual(m.board.oled.vram[start:start+len(expected)*4], pixels(expected))

    def test_exact_legacy_images_and_desktop_budget(self):
        for options, sha in (
            ({}, "c462d9c4e289c5dc6a21b366a7c0ef93dc645472e62be2a34eb864a7c69cbfe1"),
            ({"oled": True}, "f9f051d8f1606e42a7d2d8efe68aec6bab738f0e4e62bda7534d47994cbab276"),
            ({"oled": True, "spi": True}, "873a980208f325bade9ea80d553f247756ffcfe9dd1a02b8dd278836f5445f0e"),
        ):
            self.assertEqual(hashlib.sha256(assemble(SRC, **options)[0]).hexdigest(), sha)
        self.assertEqual(len(ROM), 2048)
        self.assertLessEqual(USED, len(ROM))
        self.assertEqual(ROM[-6:], b"\0\xf8"*3)

    def test_home_and_matrix_scanning_no_uart(self):
        m = self.boot()
        self.line(m, 0, "ATOMOS 8BIT / HOME")
        self.line(m, 2, "1  NOTES")
        self.line(m, 3, "2  CALCULATOR")
        self.line(m, 4, "3  PROGRAM")
        keyboard = m.board.keyboard
        self.assertEqual(keyboard.ddra, 255)
        self.assertEqual(keyboard.ddrb, 0)
        m.press([(0, 0)])
        self.line(m, 0, "NOTES")
        m.press([(5, 0)])
        self.assertEqual(self.note(m), b"+")
        self.assertEqual(keyboard.column_writes[-8:], [254, 253, 251, 247, 239, 223, 0, 0])
        with self.assertRaises(ValueError):
            m.run(b"A")
        with self.assertRaisesRegex(RuntimeError, "no ACIA"):
            m.board[0x4000]
        self.assert_idle(m)

    def test_every_printable_contact_and_capacity(self):
        m = self.boot()
        keys(m, b"1")
        for i in range(60):
            m.press([(i//8,i%8)])
        self.assertEqual(self.note(m), KEYS[:60])
        keys(m, b"X")
        self.assertEqual(self.note(m), KEYS[:60])
        keys(m, b"\x08A")
        self.assertEqual(self.note(m), KEYS[:59]+b"A")
        keys(m, b"\x7f")
        self.assertEqual(self.note(m), b"")
        self.assertEqual(m.board.oled.vram[384:640], b"\0"*256)

    def test_short_tap_and_long_press_tickless(self):
        m = self.boot()
        m.press([(0, 0)], hold_cycles=1000)
        self.line(m, 0, "ATOMOS 8BIT / HOME")
        self.assert_idle(m)
        measurements = []
        for hold in (15000, 1000000):
            p = self.boot()
            before = p.instructions, p.cpu.processorCycles, p.elapsed_cycles
            p.press([contact(b"A")], hold_cycles=hold)
            measurements.append((p.instructions-before[0], p.cpu.processorCycles-before[1],
                                 p.elapsed_cycles-before[2]))
            self.assertEqual(p.board.keyboard.timer_fires, 2)
            self.assert_idle(p)
        self.assertEqual(measurements[0][:2], measurements[1][:2])
        self.assertEqual(measurements[1][2]-measurements[0][2], 985000)
        before = m.instructions, m.cpu.processorCycles, bytes(m.board.oled.vram)
        m.idle(10000)
        self.assertEqual(before, (m.instructions, m.cpu.processorCycles, bytes(m.board.oled.vram)))

    def test_multiple_contacts_have_defined_priority(self):
        m = self.boot()
        keys(m, b"1")
        m.press([(7, 0),(3, 5),(3, 1)])
        self.assertEqual(self.note(m), b"P")
        self.assert_idle(m)

    def test_notes_dirty_navigation_save_reload(self):
        m = self.boot()
        keys(m, b"1A")
        self.line(m, 0, "*", 31)
        self.line(m, 3, "A")
        start = len(m.board.oled.data_writes)
        keys(m, b"B")
        self.assertEqual(len(m.board.oled.data_writes)-start, 4)
        keys(m, b"\x1b2\x1b1")
        self.line(m, 3, "AB")
        self.line(m, 0, "*", 31)
        self.assertEqual(self.note(self.boot(m.board.nvram)), b"")
        keys(m, b"\r")
        self.line(m, 0, "+", 31)
        keys(m, b"C")
        r = self.boot(m.board.nvram)
        self.assertEqual(self.note(r), b"AB")
        keys(r, b"1")
        self.line(r, 3, "AB")
        self.line(r, 0, "+", 31)

    def test_program_output_and_bound(self):
        m = self.boot()
        keys(m, b"19+.0-.7.+.\x1b3\r")
        self.line(m, 0, "PROGRAM")
        self.line(m, 6, "0AFF0708")
        self.assertEqual(m.board.oled.vram[800:1024], b"\0"*224)
        keys(m, b"\x1b1\x7f"+b"."*60+b"\x1b3\r")
        self.assertEqual(m.board.oled.vram[768:1024], pixels("0"*64))
        self.assert_idle(m)

    def test_calculator_wrap_division_error_chain(self):
        m = self.boot()
        keys(m, b"2")
        for expression, expected in ((b"FF+02=", "01"), (b"00-01=", "FF"),
                                     (b"FF*02=", "FE"), (b"07/02=", "03"),
                                     (b"FF/01=", "FF"), (b"01/00=", "ERR"),
                                     (b"0A+05=*02=", "1E"), (b"123=", "23")):
            with self.subTest(expression=expression):
                keys(m, b"\x7f"+expression)
                self.line(m, 5, "= "+expected.ljust(3))
                self.assertEqual(m.board.ram[LABELS["C_FLAG"]], 2 if expected == "ERR" else 1)
        keys(m, b"1\r")
        self.line(m, 5, "= 01 ")
        self.assert_idle(m)

    def test_save_cuts_and_memory_bounds(self):
        m = self.boot()
        keys(m, b"1A\r")
        initial = bytes(m.board.nvram)
        for cut in range(7):
            p = self.boot(initial, cut_after=cut)
            keys(p, b"1\x7fB")
            with self.assertRaises(PowerLoss):
                keys(p, b"\r")
            recovered = self.boot(p.board.nvram)
            self.assertEqual(self.note(recovered), b"B" if cut == 6 else b"A")
        keys(m, b"\x1b2FF*FF=\x1b3\r")
        self.assertTrue(all(a <= 0x4e or 0x1e0 <= a < 0x200 for a in m.board.ram_writes))


if __name__ == "__main__":
    unittest.main()
