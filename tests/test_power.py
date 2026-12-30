"""H07 ROM: dark display, waking up, automatic commit and failed writes."""
import copy
import hashlib
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_apps
from test_apps import ROOT, image, keys, text
from build import assemble_native, assemble_profile
from keyboard import contact
from machine import APPS_NV_SIZE, Machine, PowerLoss
import record
import sizemap

ROM, LABELS, USED = assemble_profile("lowpower")
REST = 34_000_000              # cycles: more than the 33.6 s of the ROM
SHOT = 65_535 + 100


class LowPowerMixin:
    """Same helpers as H05 over the H07 ROM."""

    def boot(self, nvram=None, cut_after=None):
        m = Machine(ROM, nvram, cut_after, desktop=True, nv_size=APPS_NV_SIZE)
        self.assertEqual(m.run(), b"")
        self.assert_idle(m)
        return m

    def assert_idle(self, m):
        k = m.board.keyboard
        self.assertTrue(m.cpu.waiting)
        self.assertFalse(m.board.irq)
        self.assertEqual((k.ier, k.ora, k.pcr), (0x42, 0, 0))
        self.assertEqual(m.cpu.sp, m.cpu.sp | 0xE0)
        # A timer runs only to switch off a lit display.
        self.assertEqual(k.deadline is not None, m.board.oled.lit)


class SameAsH05(LowPowerMixin, test_apps.AppsTests):
    """Every H05 behaviour test, unchanged, except the ones about its image."""
    PAGE_ZERO_TOP = 0x71
    test_budget_vectors_and_earlier_images = None
    test_size_map_accounts_for_every_byte = None

    def let_idle(self, m):
        self.assertGreater(m.board.keyboard.deadline, m.elapsed_cycles)


class CommonImageTests(unittest.TestCase):
    def test_size_map_accounts_for_every_byte(self):
        total, rows, free = sizemap.sizes("lowpower")
        self.assertEqual(sum(size for size, _ in rows) + free, total)
        self.assertEqual(total - free, USED)


class PowerTests(LowPowerMixin, unittest.TestCase):
    row, output, note, execute = (getattr(test_apps.AppsTests, name)
                                  for name in ("row", "output", "note", "execute"))

    def test_budget_and_frozen_h05(self):
        self.assertEqual(len(ROM), 2048)
        self.assertLessEqual(USED, 2039)
        self.assertEqual(ROM[-6:], b"\0\xf8" * 3)
        self.assertEqual(hashlib.sha256(assemble_profile("apps")[0]).hexdigest(),
                         "b364b336489b631f487528198263dba812037b0835b00a02a36b5daea824109b")

    def test_same_abi_and_public_memory_as_h05(self):
        names = [n for n in test_apps.LABELS if n.startswith("ABI")]
        for name in names + ["LEN", "NOTE", "OUTPOS", "ACC", "RIGHT", "VARS"]:
            self.assertEqual(LABELS[name], test_apps.LABELS[name], name)

    def test_display_table_is_the_shared_configuration(self):
        def table(name, label):
            source = (ROOT / "src" / name).read_text().split(label + ":")[1]
            found = []
            for line in source.splitlines():
                line = line.split(";")[0].strip()
                if line.startswith(".byte"):
                    found += [int(b, 16) for b in re.findall(r"\$(\w\w)", line)]
                elif line:
                    break
            return found
        config = table("oled_config.asm", "oled_config")
        self.assertEqual(table("power.asm", "display_table"),
                         [0xAE, 0x8D, 0x10] + config[1:] + [0xAF])
        self.assertEqual((LABELS["CONFIG"], LABELS["WAKE"]), (len(config) + 2, len(config) + 3))

    # ---- going dark ----
    def dark(self, m):
        m.rest(REST)
        self.assertFalse(m.board.oled.lit)
        self.assert_idle(m)
        return m

    def test_time_to_dark_and_commands(self):
        m = self.boot()
        start, commands = m.elapsed_cycles, len(m.board.oled.commands)
        while m.board.oled.lit:
            m.rest(SHOT)
        shots = LABELS["REST"] * 256
        self.assertAlmostEqual(m.elapsed_cycles - start, shots * 65_535, delta=shots * 200)
        self.assertEqual(m.board.oled.commands[commands:], [0xAE, 0x8D, 0x10])

    def test_dark_means_no_instruction_until_a_key(self):
        m = self.dark(self.boot())
        before = m.instructions
        m.idle(10_000)                              # refuses if a timer is armed
        m.rest(3_600_000_000)
        self.assertEqual(m.instructions, before)

    def test_counting_is_cheap(self):
        m = self.boot()
        cycles, start = m.cpu.processorCycles, m.elapsed_cycles
        m.rest(30_000_000)
        self.assertTrue(m.board.oled.lit)
        self.assertLess((m.cpu.processorCycles - cycles) / (m.elapsed_cycles - start), 0.001)

    def test_a_key_starts_the_count_again(self):
        m = self.boot()
        for _ in range(3):
            m.rest(30_000_000)
            self.assertTrue(m.board.oled.lit)
            keys(m, b"A")
        m.rest(30_000_000)
        self.assertTrue(m.board.oled.lit)
        m.rest(4_000_000)
        self.assertFalse(m.board.oled.lit)

    def test_waking_key_only_lights_the_display(self):
        for key in (b"X", b"\r", b"\x08", b"\x7f", b"\x1b"):
            with self.subTest(key=key):
                m = self.boot(image(A=b"KEEP"))
                keys(m, b"1!")
                self.dark(m)
                pixels, commands = bytes(m.board.oled.vram), len(m.board.oled.commands)
                keys(m, key)
                self.assertTrue(m.board.oled.lit)
                self.assertEqual(bytes(m.board.oled.vram), pixels)
                self.assertEqual(len(m.board.oled.commands) - commands, LABELS["WAKE"])
                self.assertEqual(self.note(m), b"KEEP!")
                keys(m, b"Y")
                self.assertEqual(self.note(m), b"KEEP!Y")

    def test_display_lights_on_press_not_on_release(self):
        m = self.dark(self.boot())
        m.hold([contact(b"A")], 5_000_000)
        m.advance(400, m.elapsed_cycles + 100_000)
        self.assertTrue(m.board.oled.lit)
        self.assertIsNotNone(m.release_at)

    def test_waking_repairs_the_display_registers(self):
        m = self.dark(self.boot())
        good = dict(m.board.oled.parameters)
        m.board.oled.parameters.update({0x81: 0, 0xA8: 1, 0xDA: 0})
        m.board.oled.addressing = 0
        keys(m, b"A")
        good[0x8D] = 0x14
        self.assertEqual(m.board.oled.parameters, good)
        keys(m, b"1X")
        self.assertEqual(self.note(m), b"X")

    def test_bounce_and_two_keys_do_not_break_the_count(self):
        m = self.boot()
        for _ in range(50):                         # shorter than the debounce
            m.hold([contact(b"5")], 300)
            m.rest(SHOT)
        for _ in range(LABELS["REST"] * 256):       # a wake-up that is not the timer's
            m.hold([contact(b"5")], 300)            # does not count as idle time
            m.rest(12_000)
        self.assertTrue(m.board.oled.lit)
        self.dark(m)
        m.hold([contact(b"5")], 300)                # a glitch does not light it
        m.rest(SHOT)
        self.assertFalse(m.board.oled.lit)
        self.assert_idle(m)
        m.press([contact(b"A"), contact(b"Z")])
        self.assertTrue(m.board.oled.lit)

    def test_debounce_sleeps_through_the_bounces(self):
        m = self.boot()
        keys(m, b"1")
        cycles = m.cpu.processorCycles
        for closed in (True, False) * 8:            # then it stays down
            m.board.keyboard.set_contacts([contact(b"Q")] if closed else [])
            m.advance(1000, m.elapsed_cycles + 200)
        m.press([contact(b"Q")])
        self.assertEqual(self.note(m), b"Q")
        self.assertLess(m.cpu.processorCycles - cycles, 1700)

    def test_every_phase_of_the_last_shot(self):
        # A key that arrives just before, during or after going dark is never lost:
        # it is either obeyed or lights the display.
        m = self.boot()
        keys(m, b"1")
        while m.board.keyboard.deadline is not None and m.board.ram[LABELS["IDLE"]:LABELS["IDLE"]+2] != b"\1\1":
            m.rest(SHOT)
        last = m.board.keyboard.deadline
        for offset in list(range(-12_000, 600, 997)) + list(range(-40, 1600, 13)):
            r = copy.deepcopy(m)
            r.rest(last + offset - r.elapsed_cycles)
            r.press([contact(b"Q")])
            with self.subTest(offset=offset):
                self.assertTrue(r.board.oled.lit)
                self.assert_idle(r)
                self.assertIn(self.note(r), (b"", b"Q"))
                keys(r, b"R")
                self.assertEqual(self.note(r)[-1:], b"R")

    def test_programs_waiting_for_a_key_also_go_dark(self):
        m = self.execute(text("typewriter.txt"))
        keys(m, b"HI")
        self.dark(m)
        keys(m, b"Z")                               # lights, is not typed
        keys(m, b"!")
        self.assertEqual(self.output(m), "HI!")
        code = assemble_native("    cld\nagain:\n    jsr ABI_KEY\n    jsr ABI_OUT\n    bra again\n", LABELS)[0]
        m = self.execute(code)
        keys(m, b"N")
        self.dark(m)
        keys(m, b"ZO")
        self.assertEqual(self.output(m), "NO")

    # ---- automatic commit ----
    def test_unsaved_note_is_committed_before_going_dark(self):
        m = self.boot()
        keys(m, b"1DRAFT")
        self.assertEqual(m.board.writes, [])
        self.dark(m)
        self.assertEqual(len(m.board.writes), 5 + 5)
        self.assertEqual(self.note(self.boot(m.board.nvram)), b"DRAFT")
        self.assertEqual(self.row(m, 0)[30:], "A+")
        keys(m, b"Z")
        self.dark(m)
        self.assertEqual(len(m.board.writes), 10)   # clean: nothing written

    def test_power_loss_during_the_automatic_commit(self):
        ready = self.boot(image(A=b"OLD", B=b"OTHER"))
        keys(ready, b"1\x7f" + b"NEW")
        for cut in range(5 + 3 + 1):
            m = copy.deepcopy(ready)
            m.board.cut_after = cut
            with self.assertRaises(PowerLoss):
                m.rest(REST)
            with self.subTest(cut=cut):
                self.assertEqual(self.note(self.boot(m.board.nvram)), b"NEW" if cut == 8 else b"OLD")
                self.assertEqual(record.active(m.board.nvram, 1)[2], b"OTHER")

    # ---- writes that do not take ----
    def test_failed_write_is_shown_and_keeps_the_old_copy(self):
        for size in (1, 60):
            for bad in range(1, size + 4):
                nvram = image(A=b"OLD", B=b"OTHER")
                m = self.boot(nvram)
                keys(m, b"1\x7f" + b"N" * size)
                good = m.board.ram[LABELS["ACTIVE"]]
                other = good ^ 0x40
                m.board.stuck = {other + bad}
                m.board.nvram[other + bad] = 0x99   # never what is written
                keys(m, b"\r")
                with self.subTest(size=size, bad=bad):
                    self.assertEqual(self.row(m, 0)[30:], "AX")
                    self.assertEqual(self.note(m), b"N" * size)
                    self.assertEqual(self.note(self.boot(m.board.nvram)), b"OLD")
                    self.assertEqual(m.board.ram[LABELS["ACTIVE"]], good)

    def test_marker_that_does_not_take(self):
        m = self.boot(image(A=b"OLD"))
        keys(m, b"1!")
        other = m.board.ram[LABELS["ACTIVE"]] ^ 0x40
        m.board.stuck = {other}
        keys(m, b"\r")
        self.assertEqual(self.row(m, 0)[30:], "AX")
        self.assertEqual(self.note(self.boot(m.board.nvram)), b"OLD")

    def test_retries_never_touch_the_good_copy_and_then_succeed(self):
        m = self.boot(image(A=b"OLD"))
        keys(m, b"1!")
        m.board.stuck = set(range(APPS_NV_SIZE))
        before = bytes(m.board.nvram)
        generation = m.board.ram[LABELS["GEN"]]
        keys(m, b"\r" * 5)
        self.assertEqual(m.board.ram[LABELS["GEN"]], generation)
        self.assertEqual(bytes(m.board.nvram), before)
        self.dark(m)                                # still goes dark
        keys(m, b"Z")
        self.assertEqual(self.row(m, 0)[30:], "AX")
        m.board.stuck = set()
        keys(m, b"\r")
        self.assertEqual(self.row(m, 0)[30:], "A+")
        self.assertEqual(self.note(self.boot(m.board.nvram)), b"OLD!")

    def test_failed_commit_keeps_the_note_selected(self):
        m = self.boot(image(A=b"OLD", B=b"OTHER"))
        keys(m, b"1!\x1b")
        m.board.stuck = set(range(APPS_NV_SIZE))
        keys(m, b"B")
        self.assertEqual(self.row(m, 0)[30:], "AX")
        self.assertEqual(self.note(m), b"OLD!")
        keys(m, b"1?")                              # editing marks it as changed again
        self.assertEqual(self.row(m, 0)[30:], "A*")
        self.assertEqual(self.note(m), b"OLD!?")
        keys(m, b"\x1b")
        m.board.stuck = set()
        keys(m, b"B")
        self.assertEqual(self.note(m), b"OTHER")
        self.assertEqual(record.active(m.board.nvram, 0)[2], b"OLD!?")

    def test_chaining_from_an_unsaved_note_that_cannot_be_saved_stops(self):
        m = self.boot(image(B=b"9."))
        keys(m, b"1@B\x1b2")
        m.board.stuck = set(range(APPS_NV_SIZE))
        keys(m, b"\r")
        self.assertEqual((self.row(m, 0)[30:], self.output(m)), ("AX", ""))
        self.assertLess(m.instructions, 100_000)
        m.board.stuck = set()
        keys(m, b"\r")
        self.assertEqual((self.row(m, 0)[30:], self.output(m)), ("A+", "09"))

    def test_stack_margin(self):
        m = self.boot()
        keys(m, b"1@A")
        m.board.ram_writes.clear()
        self.dark(m)
        self.assertGreaterEqual(min(a for a in m.board.ram_writes if a > 255), 0x1F0)


if __name__ == "__main__":
    unittest.main()
