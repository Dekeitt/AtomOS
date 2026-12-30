import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble
from machine import Machine, PowerLoss

ROM, LABELS, USED = assemble((ROOT / "src/atom.asm").read_text())
PROMPT = b"\r\n>"


class AtomTests(unittest.TestCase):
    def boot(self, nvram=None, cut_after=None):
        machine = Machine(ROM, nvram, cut_after)
        self.assertEqual(machine.run(), PROMPT)
        return machine

    def read(self, m):
        data = m.run(b"r")
        self.assertTrue(data.startswith(b"\r\n") and data.endswith(PROMPT))
        return data[2:-len(PROMPT)]

    def test_rom_budget_and_vectors(self):
        self.assertEqual(len(ROM), 512)
        self.assertLessEqual(USED, 512)
        self.assertEqual(ROM[-6:], b"\x00\xfe" * 3)
        self.assertLessEqual(LABELS["NOTE"] + LABELS["MAX"], 0x100)

    def test_empty_boot_help_and_no_writes(self):
        m = self.boot()
        self.assertEqual(m.run(b"?"), b"e r s x ?" + PROMPT)
        self.assertEqual(self.read(m), b"")
        self.assertEqual(m.board.writes, [])

    def test_edit_read_and_backspace(self):
        m = self.boot()
        self.assertEqual(m.run(b"eAB\x08C\r"), b"\r\nAB\x08 \x08C" + PROMPT)
        self.assertEqual(self.read(m), b"AC")
        self.assertEqual(m.run(b"e\x08\x01\x80\x7fZ\r"), b"\r\nZ" + PROMPT)
        self.assertEqual(self.read(m), b"Z")

    def test_bound_and_no_unmapped_ram(self):
        m = self.boot()
        m.run(b"e" + b"A" * 100 + b"\r")
        self.assertEqual(self.read(m), b"A" * 60)
        m.run(b"s")
        self.assertTrue(all(a < 68 or 0x100 <= a < 0x200
                            for a in m.board.ram_writes))

    def test_program(self):
        m = self.boot()
        m.run(b"e9+.0-.7.+.\r")
        self.assertEqual(m.run(b"x"), b"\r\n0AFF0708" + PROMPT)
        m.run(b"e0!\r")
        self.assertEqual(m.run(b"x"), b"\r\n\x00" + PROMPT)

    def test_idle_without_guest_instructions(self):
        m = self.boot()
        cycles, instructions = m.cpu.processorCycles, m.instructions
        m.idle(10000)
        self.assertEqual(m.cpu.processorCycles, cycles)
        self.assertEqual(m.instructions, instructions)
        self.assertEqual(m.run(b"?"), b"e r s x ?" + PROMPT)

    def test_reboot_save_and_unsaved_edit(self):
        m = self.boot()
        m.run(b"ehello\r")
        self.assertEqual(m.run(b"s"), b"+" + PROMPT)
        self.assertEqual(len(m.board.writes), 10)
        m.run(b"eunsaved\r")
        self.assertEqual(self.read(self.boot(m.board.nvram)), b"hello")

    def test_power_loss_every_write(self):
        old, new = b"old", b"N" * 60
        # First save, next save to B, and next save back to A.
        for history in ((), (old,), (b"older", old)):
            m = self.boot()
            for note in history:
                m.run(b"e" + note + b"\rs")
            initial = bytes(m.board.nvram)
            for cut in range(len(new) + 6):
                with self.subTest(history=history, cut=cut):
                    interrupted = self.boot(initial, cut_after=cut)
                    interrupted.run(b"e" + new + b"\r")
                    with self.assertRaises(PowerLoss):
                        interrupted.run(b"s")
                    expected = new if cut == len(new) + 5 else (history[-1] if history else b"")
                    self.assertEqual(self.read(self.boot(interrupted.board.nvram)),
                                     expected)

    def test_wrap_and_latest_selection(self):
        m = self.boot()
        for i in range(258):
            note = str(i).encode()
            m.run(b"e" + note + b"\rs")
            if i in (0, 1, 254, 255, 256, 257):
                self.assertEqual(self.read(self.boot(m.board.nvram)), note)

    def test_corruption_and_empty_saved_note(self):
        m = self.boot()
        m.run(b"eold\rse\rs")
        self.assertEqual(self.read(self.boot(m.board.nvram)), b"")
        # Corrupt latest record's checksum or length: fall back to older one.
        for offset, value in ((0x43, 0x99), (0x42, 0xff), (0x40, 0)):
            damaged = bytearray(m.board.nvram)
            damaged[offset] = value
            self.assertEqual(self.read(self.boot(damaged)), b"old")

    def test_stack_footprint_and_state(self):
        m = self.boot()
        m.run(b"e9+.\rsrx?")
        zp = [a for a in m.board.ram_writes if a < 0x100]
        stack = [a for a in m.board.ram_writes if a >= 0x100]
        self.assertLessEqual(max(zp), 67)
        self.assertGreaterEqual(min(stack), 0x1F0)
        self.assertEqual(m.cpu.sp, 0xFD)  # return address of getc, sleeping
        self.assertEqual(m.board.control, 0x95)


if __name__ == "__main__":
    unittest.main()
