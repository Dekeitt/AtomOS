"""The size comparison: method, pinned sources and published figures."""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble_profile  # noqa: E402
from compare import TARGETS, check, occupied  # noqa: E402


def thousands(value):
    return f"{value:,}".replace(",", ".")


class CompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = (ROOT / "docs" / "comparison.md").read_text()

    def row(self, name):
        rows = [line for line in self.doc.splitlines()
                if re.match(rf"\| (\*\*|\[){re.escape(name)}(\*\*|\])", line)]
        self.assertEqual(len(rows), 1, name)
        return rows[0]

    def test_occupied_counts_the_tail_and_only_drops_padding(self):
        self.assertEqual(occupied(b"\x01\x02\0\0\0\x55\xaa", 2, 0), 4)
        self.assertEqual(occupied(b"\x01\0\x4f\x4f\x55\xaa", 2, 0x4F), 4)
        # Data that happens to look like padding stays when there is none.
        self.assertEqual(occupied(b"\x01\0\0"), 3)
        self.assertEqual(occupied(b"\x01\x02\x55\xaa", 2, 0), 4)

    def test_same_rule_gives_the_figures_of_the_atomos_build(self):
        for profile in ("console", "oled", "desktop", "apps"):
            rom, _, used = assemble_profile(profile)
            found = occupied(rom, 6, 0xFF)
            # Deduced from the image alone, so code or data that ends in the
            # padding value is lost; nothing else may be.
            self.assertLessEqual(used - found, 1, profile)
            self.assertEqual(rom[found - 6:used - 6], b"\xff" * (used - found), profile)

    def test_sources_are_pinned(self):
        for target in TARGETS:
            self.assertRegex(target.commit, r"^[0-9a-f]{40}$")
            self.assertRegex(target.sha256, r"^[0-9a-f]{64}$")
            self.assertLessEqual(target.used, target.size)

    def test_a_changed_image_is_reported(self):
        for problem in check(TARGETS[0], bytes(256)):
            self.assertIn("recorded", problem)
        self.assertEqual(len(check(TARGETS[0], bytes(100))), 3)

    def test_document_matches_the_recorded_and_built_sizes(self):
        for target in TARGETS:
            row = self.row(target.name)
            self.assertIn(f"| {thousands(target.size)} B | **{thousands(target.used)} B** |", row)
        for profile, name in (("console", "AtomOS H01"), ("apps", "AtomOS H05")):
            rom, _, used = assemble_profile(profile)
            cells = f"| {thousands(len(rom))} B | **{thousands(used)} B** |"
            self.assertTrue(any(name in line and cells in line
                                for line in self.doc.splitlines()), name)
        rows = [line for line in self.doc.splitlines() if "| Medido |" in line]
        for profile, row in zip(("desktop", "apps"), rows, strict=True):
            rom, _, used = assemble_profile(profile)
            self.assertIn(f"{thousands(used)} B de {thousands(len(rom))} B", row)


if __name__ == "__main__":
    unittest.main()
