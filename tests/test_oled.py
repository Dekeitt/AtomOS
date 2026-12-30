"""Run native ROM against strict OLED MMIO and SPI models."""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble
from machine import Machine, PowerLoss

SRC = (ROOT / "src/atom.asm").read_text()
PARALLEL, LABELS, USED = assemble(SRC, oled=True)
SPI, SPI_LABELS, SPI_USED = assemble(SRC, oled=True, spi=True)
PROMPT = b"\r\n>"
A = bytes((0x3C, 0x0A, 0x3C, 0))
NINE = bytes((0x2E, 0x2A, 0x3E, 0))
PLUS = bytes((0x08, 0x1C, 0x08, 0))
ZERO = bytes((0x3E, 0x22, 0x3E, 0))


class OLEDTests(unittest.TestCase):
    def boot(self, rom=PARALLEL, initial=None, cut_after=None):
        m = Machine(rom, initial, cut_after)
        self.assertEqual(m.run(), PROMPT)
        self.assertTrue(m.board.oled.on)
        return m

    def test_h01_bit_identical_and_budgets(self):
        console, _, used = assemble(SRC)
        self.assertEqual(hashlib.sha256(console).hexdigest(),
                         "c462d9c4e289c5dc6a21b366a7c0ef93dc645472e62be2a34eb864a7c69cbfe1")
        self.assertEqual(used, 498)
        self.assertEqual(len(PARALLEL), 1024)
        self.assertLessEqual(USED, 1024)
        self.assertEqual(PARALLEL[-6:], b"\0\xfc" * 3)
        self.assertEqual(len(SPI), 2048)
        self.assertLessEqual(SPI_USED, 2048)
        self.assertEqual(SPI[-6:], b"\0\xf8" * 3)

    def test_boot_clears_dirty_vram_and_configures_display(self):
        for rom in (PARALLEL, SPI):
            with self.subTest(rom=len(rom)):
                screen = self.boot(rom).board.oled
                self.assertEqual(screen.addressing, 2)
                self.assertEqual(screen.parameters[0xA8], 63)
                self.assertEqual(screen.parameters[0x8D], 0x14)
                self.assertEqual(screen.commands[-4], 0xAF)
                self.assertEqual(screen.vram[:4], A)
                self.assertEqual(screen.vram[3*128:5*128], b"\0" * 256)
                self.assertEqual(screen.vram[6*128:], b"\0" * 256)
                self.assertNotIn(0xA5, screen.vram)
                self.assertEqual(len(screen.data_writes), 1216)
                if rom == SPI:
                    self.assertEqual(screen.edges,
                                     8*(len(screen.commands)+len(screen.data_writes)))

    def test_dirty_exactly_four_bytes_and_backspace(self):
        m = self.boot()
        screen = m.board.oled
        m.run(b"e")
        before = bytes(screen.vram)
        i, c = len(screen.data_writes), len(screen.commands)
        m.run(b"a")
        self.assertEqual(screen.data_writes[i:],
                         [(384+k, v) for k, v in enumerate(A)])
        self.assertEqual(len(screen.commands)-c, 3)
        self.assertEqual(screen.vram[384:388], A)
        self.assertEqual(screen.vram[:384], before[:384])
        self.assertEqual(screen.vram[388:], before[388:])
        i = len(screen.data_writes)
        m.run(b"\x08")
        self.assertEqual(screen.data_writes[i:], [(384+k, 0) for k in range(4)])
        self.assertEqual(screen.vram, bytearray(before))

    def test_cross_page_and_length_limit(self):
        m = self.boot()
        m.run(b"e"+b"A"*32)
        screen = m.board.oled
        self.assertEqual(screen.vram[384:512], A*32)
        i = len(screen.data_writes)
        m.run(b"9")
        self.assertEqual(screen.data_writes[i:], [(512+k, v) for k,v in enumerate(NINE)])
        m.run(b"A"*40+b"\r")
        self.assertEqual(m.board.ram[0], 60)
        self.assertEqual(screen.vram[512:516], NINE)
        self.assertEqual(screen.vram[516:624], A*27)
        self.assertEqual(screen.vram[624:640], b"\x00"*16)

    def test_script_uart_and_visual_output(self):
        m = self.boot()
        m.run(b"e9+.0-.7.+.\r")
        self.assertEqual(m.run(b"x"), b"\r\n0AFF0708"+PROMPT)
        self.assertEqual(m.board.oled.vram[768:772], ZERO)
        self.assertEqual(m.board.oled.vram[772:776], A)
        m.run(b"e"+b"."*60+b"\r")
        self.assertEqual(m.run(b"x"), b"\r\n"+b"00"*60+PROMPT)
        self.assertEqual(m.board.oled.vram[768:1024], ZERO*64)

    def test_persistence_round_trip_and_dirty_indicator(self):
        m = self.boot()
        m.run(b"e9\r")
        dirty = bytes(m.board.oled.vram[124:128])
        m.run(b"s")
        self.assertEqual(m.board.oled.vram[124:128], PLUS)
        self.assertNotEqual(dirty, PLUS)
        m.run(b"eA\r")
        saved = self.boot(initial=m.board.nvram)
        self.assertEqual(saved.board.oled.vram[384:388], NINE)
        self.assertEqual(saved.run(b"r"), b"\r\n9"+PROMPT)
        self.assertEqual(saved.board.oled.vram[124:128], PLUS)

    def test_shared_persistence_cuts_in_both_profiles(self):
        for rom in (PARALLEL, SPI):
            m = self.boot(rom)
            m.run(b"e9\rs")
            nvram = bytes(m.board.nvram)
            for cut in (0, 3, 5, 6):
                with self.subTest(rom=len(rom), cut=cut):
                    interrupted = self.boot(rom, nvram, cut_after=cut)
                    interrupted.run(b"eA\r")
                    with self.assertRaises(PowerLoss):
                        interrupted.run(b"s")
                    restored = self.boot(rom, interrupted.board.nvram)
                    expected = A if cut == 6 else NINE
                    self.assertEqual(restored.board.oled.vram[384:388], expected)

    def test_spi_parallel_pixel_equivalence_and_idle(self):
        screens = []
        for rom in (PARALLEL, SPI):
            m = self.boot(rom)
            m.run(b"e9+.0-.7.+.\rxs")
            screen = m.board.oled
            screens.append(bytes(screen.vram))
            i, cycles, n = m.instructions, m.cpu.processorCycles, len(screen.data_writes)
            m.idle(10000)
            self.assertEqual((m.instructions, m.cpu.processorCycles, len(screen.data_writes)),
                             (i, cycles, n))
            self.assertEqual(m.run(b"r"), b"\r\n9+.0-.7.+."+PROMPT)
            self.assertEqual(len(screen.data_writes), n)
        self.assertEqual(*screens)

    def test_sram_bound(self):
        for rom, top in ((PARALLEL, 0x46), (SPI, 0x48)):
            m = self.boot(rom)
            m.run(b"e"+b"9+."*20+b"\rxs")
            self.assertTrue(all(a <= top or 0x1E0 <= a < 0x200
                                for a in m.board.ram_writes))


if __name__ == "__main__":
    unittest.main()
