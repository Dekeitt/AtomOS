"""The desktop contract of docs/contract.md, seen from outside.

Only what a person has: keys, pixels and the power switch. No guest address,
label or register is used, so the same checks can be written for any system.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build import assemble_profile
from keyboard import contact
from machine import APPS_NV_SIZE, NV_SIZE, Machine, PowerLoss
from test_apps import GLYPHS

# Keys that lead to each application, and to leave it.
SYSTEMS = {
    "desktop": {"note": b"1", "calculator": b"2", "program": b"3", "run": b"\r", "nv": NV_SIZE},
    "apps": {"note": b"1", "calculator": b"3", "program": b"2", "run": b"\r", "nv": APPS_NV_SIZE},
    "lowpower": {"note": b"1", "calculator": b"3", "program": b"2", "run": b"\r",
                 "nv": APPS_NV_SIZE},
}


class User:
    def __init__(self, name, memory=None, cut_after=None):
        self.system = SYSTEMS[name]
        self.machine = Machine(assemble_profile(name)[0], memory, cut_after, desktop=True,
                               nv_size=self.system["nv"])
        self.machine.run()

    def type(self, text):
        for key in text:
            self.machine.press([contact(bytes([key]))])

    def open(self, application):
        self.type(b"\x1b" + self.system[application])

    def screen(self):
        vram = bytes(self.machine.board.oled.vram)
        return "\n".join("".join(GLYPHS.get(vram[p + i:p + i + 4], "\N{REPLACEMENT CHARACTER}")
                                 for i in range(0, 128, 4)).rstrip()
                         for p in range(0, 1024, 128))

    @property
    def disk(self):
        return bytes(self.machine.board.nvram)


class ContractTests(unittest.TestCase):
    def each(self):
        return [(name, User(name)) for name in SYSTEMS]

    def test_1_starts_alone_within_two_kib(self):
        for name, user in self.each():
            self.assertEqual(len(assemble_profile(name)[0]), 2048)
            self.assertIn("ATOMOS", user.screen())
            self.assertEqual(user.disk, b"\xff" * len(user.disk))   # blank store, untouched

    def test_2_three_applications_and_a_way_back(self):
        for _, user in self.each():
            home, seen = user.screen(), set()
            for application in ("note", "calculator", "program"):
                user.open(application)
                seen.add(user.screen())
                user.type(b"\x1b")
                self.assertEqual(user.screen(), home)
            self.assertEqual(len(seen | {home}), 4)

    def test_3_edits_sixty_characters(self):
        for _, user in self.each():
            user.open("note")
            text = b"THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG 0123456789 (60)!"
            user.type(text[:57] + b"??\x08\x08" + text[57:] + b"!!")
            self.assertEqual(len(text), 60)
            self.assertIn(text[:32].decode() + "\n" + text[32:].decode(), user.screen())

    def test_4_keeps_the_text_without_power_and_through_a_cut(self):
        for name, user in self.each():
            user.open("note")
            user.type(b"OLD\r")
            kept = user.disk
            writes = 0
            while True:
                again = User(name, kept, cut_after=writes)
                again.open("note")
                self.assertIn("\nOLD\n", again.screen())
                again.type(b"\x7fNEW")
                try:
                    again.type(b"\r")
                except PowerLoss:
                    after = User(name, again.disk)
                    after.open("note")
                    self.assertRegex(after.screen(), "\n(OLD|NEW)\n")
                    writes += 1
                    continue
                break
            self.assertGreater(writes, 3)
            after = User(name, again.disk)
            after.open("note")
            self.assertIn("\nNEW\n", after.screen())

    def test_5_calculates(self):
        for _, user in self.each():
            user.open("calculator")
            for typed, result in ((b"1F+22\r", "41"), (b"10-01\r", "0F"), (b"0C*0B\r", "84"),
                                  (b"64/0A\r", "0A"), (b"5/0\r", "ERR")):
                user.type(b"\x7f" + typed)
                self.assertRegex(user.screen(), rf"= {result}(\n|$)")

    def test_6_runs_a_program_the_user_wrote(self):
        for _, user in self.each():
            user.open("note")
            user.type(b"9+.7.\r")
            user.open("program")
            user.type(user.system["run"])
            self.assertIn("0A07", user.screen())

    def test_7_rests_when_nobody_types(self):
        for _, user in self.each():
            m = user.machine
            start, cycles = m.elapsed_cycles, m.cpu.processorCycles
            m.rest(60_000_000)
            self.assertLess((m.cpu.processorCycles - cycles) / (m.elapsed_cycles - start), 0.001)


if __name__ == "__main__":
    unittest.main()
