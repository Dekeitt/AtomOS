"""Host runner: documented commands, long programs, cancellation, durability."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble_native, assemble_profile
from machine import APPS_NV_SIZE, InstructionLimit
from run_desktop import Session, show
import record

try:
    import tkinter
except ImportError:
    tkinter = None

ROM, LABELS, _ = assemble_profile("apps")
FOREVER = assemble_native("    cld\n    jsr ABI_SAVE\nagain:\n    bra again\n", LABELS)[0]


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "nvram.bin"
        self.rom = Path(self.directory.name) / "apps.rom"
        self.rom.write_bytes(ROM)

    def session(self, **records):
        nvram = bytearray(b"\xff" * APPS_NV_SIZE)
        for name, data in records.items():
            record.put(nvram, "ABCDEFGH".index(name), data)
        self.path.write_bytes(nvram)
        return Session(ROM, self.path, apps=True)

    def type(self, session, data):
        for key in data:
            session.type(bytes([key]))
            session.settle()

    def output(self, session):
        return bytes(session.machine.board.oled.vram[768:])

    def command(self, *args):
        return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, timeout=60,
                              capture_output=True, text=True)

    def headless(self, keys, *args):
        return self.command("tools/run_desktop.py", "--apps", "--rom", self.rom,
                            "--nvram", self.path, "--keys", keys, *args)

    def test_documented_primes_command(self):
        put = self.command("tools/record.py", "put", self.path, "A", "programs/primes.txt")
        self.assertEqual(put.returncode, 0, put.stderr)
        screen = Path(self.directory.name) / "primes.png"
        run = self.headless("A2\r", "--screen", screen)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        # The same pixels as a session whose output is checked in test_apps.
        session = self.session(A=(ROOT / "programs/primes.txt").read_bytes().strip())
        self.type(session, b"A2\r")
        self.assertEqual(screen.read_bytes(), session.machine.board.oled.png(scale=4))
        self.assertGreater(session.machine.instructions, 400_000)

    def test_endless_program_ends_with_a_clear_error_and_keeps_nvram(self):
        self.session(A=FOREVER)
        before = self.path.read_bytes()
        run = self.headless("2\r", "--limit", "200000")
        self.assertEqual(run.returncode, 1)
        self.assertIn("still running after 200000 instructions", run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        after = self.path.read_bytes()
        self.assertNotEqual(before, after)
        self.assertEqual(record.active(after, 0)[1:], (2, FOREVER))

    def test_waiting_for_a_key_is_not_an_exhausted_budget(self):
        self.session(A=b"1[?!1]")
        run = self.headless("2\rHI", "--limit", "20000")
        self.assertEqual((run.returncode, run.stderr), (0, ""))

    def test_slices_do_not_change_the_result(self):
        results = []
        for size in (7, 20_000):
            session = self.session(A=b"9=N[N.-=N]")
            self.type(session, b"2")
            session.type(b"\r")
            while not session.step(size):
                pass
            m = session.machine
            results.append((m.instructions, m.elapsed_cycles, bytes(m.board.ram), self.output(session)))
        self.assertEqual(*results)

    def test_typing_cancels_a_running_program(self):
        for program in (b"1[1]", b"1[1.]", b"1[@A]", b"$FF=A[$FF*A1]"):
            with self.subTest(program=program):
                session = self.session(A=program)
                self.type(session, b"2")
                session.type(b"\r")
                for _ in range(10):
                    self.assertFalse(session.step(10_000))
                session.type(b"X")
                session.settle(1_000_000)
                self.assertTrue(session.machine.cpu.waiting)
                self.assertLess(session.machine.board.ram[LABELS["STEP"]+1], 0xFF)

    def test_limit_keeps_the_machine_usable(self):
        session = self.session(A=b"1[1]")
        self.type(session, b"2")
        session.type(b"\r")
        with self.assertRaises(InstructionLimit):
            session.settle(100_000)
        session.settle()                                  # goes on to its own ERR T
        self.assertTrue(session.machine.cpu.waiting)

    @unittest.skipUnless(tkinter and os.environ.get("DISPLAY"), "needs Tk and a display")
    def test_window(self):
        session = self.session(A=b"1[1]", B=b"5.")
        window = tkinter.Tk()
        seen = {}

        def key(name):
            window.focus_force()
            window.event_generate(name)

        def running():
            m = session.machine
            seen["running"] = not m.cpu.waiting and m.board.ram[LABELS["STEP"]+1] < 0xFF
            key("<KeyPress-x>")

        def stopped():
            seen["stopped"] = session.machine.cpu.waiting
            key("<Escape>")
            window.after(400, lambda: key("<KeyPress-b>"))
            window.after(800, lambda: key("<KeyPress-2>"))
            window.after(1200, lambda: key("<Return>"))
            window.after(1800, window.destroy)

        window.after(300, lambda: key("<KeyPress-2>"))
        window.after(700, lambda: key("<Return>"))
        window.after(1200, running)
        window.after(2200, stopped)
        show(session, window)
        self.assertEqual(seen, {"running": True, "stopped": True})
        expected = self.session(B=b"5.")
        self.type(expected, b"B2\r")
        self.assertEqual(self.output(session), self.output(expected))


if __name__ == "__main__":
    unittest.main()
