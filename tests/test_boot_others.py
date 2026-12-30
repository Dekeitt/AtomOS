"""The QEMU harness, with a boot sector of our own: no foreign code needed."""
import shutil
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import boot_others
from boot_others import QEMU, SESSIONS, Session, boot_sector, key

# next: xor ax,ax / int 16h / inc ax / mov ah,0Eh / int 10h / jmp next
ECHO_NEXT = (bytes.fromhex("31c0cd1640b40ecd10ebf5").ljust(510, b"\0") + b"\x55\xaa")


class BootOthersTests(unittest.TestCase):
    def test_every_character_of_the_sessions_has_a_key(self):
        self.assertEqual([key(c) for c in "a A:\n"],
                         ["a", "spc", "shift-a", "shift-semicolon", "ret"])
        for session in SESSIONS:
            for step in filter(None, session.steps):
                for character in step[0]:
                    self.assertRegex(key(character), r"^(shift-)?([a-z0-9]|[a-z]{2,})$")

    @unittest.skipUnless(shutil.which(QEMU), "needs QEMU")
    def test_keys_reach_the_guest_and_failures_show(self):
        lines = boot_sector(Session("own", "", (("gdkkn", "hello"), None, ("", "Boot"), ("a", "b"))),
                            ECHO_NEXT)
        self.assertEqual(lines[-1], "b")
        with mock.patch.object(boot_others, "PATIENCE", 1), \
                self.assertRaisesRegex(RuntimeError, "no 'zz' on screen"):
            boot_sector(Session("own", "", (), ready="zz"), ECHO_NEXT)


if __name__ == "__main__":
    unittest.main()
