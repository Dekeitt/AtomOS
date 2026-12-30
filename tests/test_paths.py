"""Paths of every ROM that no other test took. Found with tools/coverage.py."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble_profile
from keyboard import contact
from machine import APPS_NV_SIZE, NV_SIZE, Machine
import record

IMAGES = {name: assemble_profile(name)[:2] for name in
          ("console", "oled", "oled-spi", "desktop", "apps", "lowpower")}
SERIAL = ("console", "oled", "oled-spi")
MATRIX = ("desktop", "apps", "lowpower")
PROMPT = b"\r\n>"
PRINTABLE = bytes(range(0x20, 0x7F))


def slot(generation, note):
    """One 64-byte copy as the ROM writes it."""
    check = generation ^ len(note)
    for value in note:
        check ^= value
    return (bytes((0xA5, generation, len(note), check)) + note).ljust(64, b"\xff")


def boot(profile, nvram=None):
    rom = IMAGES[profile][0]
    size = APPS_NV_SIZE if profile in ("apps", "lowpower") else NV_SIZE
    if nvram is not None:
        nvram = bytes(nvram).ljust(size, b"\xff")
    m = Machine(rom, nvram, desktop=profile in MATRIX, nv_size=size)
    m.run()
    return m


def keys(m, data):
    for key in data:
        m.press([contact(bytes([key]))])


def cell(profile, code):
    """The four columns `code` must light: lowercase as uppercase, else '?'."""
    code = code - 32 if 0x61 <= code < 0x7B else code
    code = code if 0x20 <= code < 0x60 else 0x3F
    rom, symbols = IMAGES[profile]
    at = symbols["oled_font"] - (0x10000 - len(rom)) + 2 * (code - 32)
    bits = int.from_bytes(rom[at:at + 2], "little")
    return bytes((bits >> 5 * i & 31) << 1 for i in range(3)) + b"\0"


def cells(profile, codes):
    return b"".join(cell(profile, code) for code in codes)


class RecordPathTests(unittest.TestCase):
    def note(self, m, profile):
        symbols = IMAGES[profile][1]
        ram = m.board.ram
        return bytes(ram[symbols["NOTE"]:symbols["NOTE"] + ram[symbols["LEN"]]])

    def test_which_copy_wins_and_which_is_refused(self):
        old, new = slot(4, b"old"), slot(5, b"new")
        def broken(offset, value):
            data = bytearray(new)
            data[offset] = value
            return bytes(data)
        bad = {"marker": broken(0, 0xA4), "length": broken(2, 61),
               "checksum": broken(3, new[3] ^ 1), "data": broken(5, 0x45)}
        for profile in IMAGES:
            for a, b, expected in ((old, new, b"new"), (new, old, b"new"),
                                   (slot(0, b"new"), slot(255, b"old"), b"new"),
                                   (slot(255, b"old"), slot(0, b"new"), b"new"),
                                   (slot(1, b"N" * 60), old, b"old"),
                                   (slot(5, b"new"), slot(5, b"old"), b"new")):
                self.assertEqual(self.note(boot(profile, a + b), profile), expected)
            for name, damaged in bad.items():
                with self.subTest(profile=profile, damaged=name):
                    self.assertEqual(self.note(boot(profile, old + damaged), profile), b"old")
                    self.assertEqual(self.note(boot(profile, damaged + old), profile), b"old")
                    self.assertEqual(self.note(boot(profile, damaged * 2), profile), b"")


class SerialPathTests(unittest.TestCase):
    def test_commands_and_editing(self):
        for profile in SERIAL:
            with self.subTest(profile=profile):
                m = boot(profile)
                self.assertEqual(m.run(b"?"), b"e r s x ?" + PROMPT)
                self.assertEqual(m.run(b"q"), PROMPT)
                # Erase with nothing to erase, control codes and 8-bit bytes: no echo.
                self.assertEqual(m.run(b"e\x08\x7f\x01\x1f\x80\xffA\x08B\x7fC\r"),
                                 b"\r\nA\x08 \x08B\x08 \x08C" + PROMPT)
                self.assertEqual(m.run(b"r"), b"\r\nC" + PROMPT)
                m.run(b"e" + b"Z" * 70 + b"\r")
                self.assertEqual(m.run(b"r"), b"\r\n" + b"Z" * 60 + PROMPT)

    def test_program_ignores_what_it_does_not_know(self):
        for profile in SERIAL:
            m = boot(profile)
            m.run(b"e 9:/A+.z!\r")
            self.assertEqual(m.run(b"x"), b"\r\n0A\n" + PROMPT)

    def test_waits_for_a_busy_transmitter(self):
        for profile in SERIAL:
            m = boot(profile)
            m.board.tx_busy = 50
            self.assertEqual(m.run(b"?"), b"e r s x ?" + PROMPT)
            self.assertEqual(m.board.tx_busy, 0)


class GlyphTests(unittest.TestCase):
    def test_every_character_of_a_note(self):
        for profile in IMAGES:
            if profile == "console":
                continue
            for start in (0, len(PRINTABLE) - 60):
                note = PRINTABLE[start:start + 60]
                m = boot(profile, slot(1, note))
                if profile in MATRIX:
                    keys(m, b"1")
                self.assertEqual(m.board.oled.vram[384:624], cells(profile, note), profile)

    def test_output_of_any_accumulator_value(self):
        for profile in ("oled", "oled-spi", "desktop"):
            program = (b"9" + b"+!" * 29, b"0" + b"-!" * 29, b"0!1!")
            for text, values in zip(program, (range(10, 39), range(255, 226, -1), (0, 1))):
                m = boot(profile, slot(1, text))
                if profile in MATRIX:
                    keys(m, b"3\r")
                else:
                    self.assertEqual(m.run(b"x"), b"\r\n" + bytes(values) + PROMPT)
                self.assertEqual(m.board.oled.vram[768:768 + 4 * len(values)],
                                 cells(profile, values), profile)

    def test_output_stops_at_64_cells(self):
        for profile in ("oled", "oled-spi", "desktop"):
            m = boot(profile, slot(1, b"0" + b"." * 32 + b"9."))
            if profile in MATRIX:
                keys(m, b"3\r")
            else:
                self.assertEqual(m.run(b"x"), b"\r\n" + b"00" * 32 + b"09" + PROMPT)
            self.assertEqual(m.board.oled.vram[768:1024], cells(profile, b"0" * 64))


class MatrixPathTests(unittest.TestCase):
    def test_key_that_opens_during_the_scan(self):
        """Down when the debounce ends, up before its column is read."""
        for profile in MATRIX:
            lost = 0
            for held in range(10_000, 10_400, 5):
                m = boot(profile)
                m.press([contact(b"1")], hold_cycles=held)
                k = m.board.keyboard
                scanned = 0x7F in k.column_writes[-12:]
                opened = bytes(m.board.oled.vram[:4]) == cell(profile, ord("A"))
                lost += scanned and opened          # whole scan, still at home
                self.assertTrue(m.cpu.waiting)
                self.assertEqual((k.ora, k.pcr), (0, 0))
                keys(m, b"1")                       # and the next key works
                if opened:
                    self.assertNotEqual(m.board.oled.vram[:4], cell(profile, ord("A")))
            self.assertGreater(lost, 0, profile)

    def test_contact_that_bounces_on_release(self):
        for profile in MATRIX:
            m = boot(profile)
            keys(m, b"1")
            symbols = IMAGES[profile][1]
            fires = m.board.keyboard.timer_fires
            m.hold([contact(b"Q")], 15_000)
            m.advance(100_000, m.elapsed_cycles + 16_000)       # open: debouncing
            m.board.keyboard.set_contacts([contact(b"Q")])      # closed again
            m.advance(100_000, m.elapsed_cycles + 30_000)
            self.assertEqual(m.board.ram[symbols["LEN"]], 0)    # still the same press
            m.board.keyboard.set_contacts(())
            m.run()
            self.assertEqual(m.board.ram[symbols["LEN"]], 1, profile)
            self.assertEqual(m.board.keyboard.timer_fires - fires, 3)


class DesktopPathTests(unittest.TestCase):
    def test_keys_with_nothing_to_do(self):
        m = boot("desktop")
        keys(m, b"1")
        before = bytes(m.board.oled.vram)
        keys(m, b"\x08\x7f")                        # nothing to erase
        self.assertEqual(bytes(m.board.oled.vram), before)
        keys(m, b"\x1b2")
        before = bytes(m.board.oled.vram)
        keys(m, b" .:?@GZ")                         # not digits, not operators
        self.assertEqual(bytes(m.board.oled.vram), before)


class CalculatorPathTests(unittest.TestCase):
    def test_enter_and_division_of_or_by_zero(self):
        for profile in ("apps", "lowpower"):
            for typed, expected in ((b"6*7\r", b"06 * 07 = 2A"), (b"0/5\r", b"00 / 05 = 00"),
                                    (b"8/0\r", b"08 / 00 = ERR"), (b"0/", b"00 /")):
                m = boot(profile)
                keys(m, b"3" + typed)
                row = m.board.oled.vram[6 * 128:7 * 128]
                self.assertEqual(row[:4 * len(expected)], cells(profile, expected), typed)


if __name__ == "__main__":
    unittest.main()
