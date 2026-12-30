"""H02 on paper: pin accounting, decoding, and the real ROMs over the netlist."""
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import board
import record
from build import assemble_profile
from keyboard import KEYS, contact
from machine import APPS_NV_SIZE, NV_SIZE, Machine

ROMS = {name: assemble_profile(name)[0] for name in board.BANKS}
FLASH = board.flash_image(ROMS)


class BoardTests(unittest.TestCase):
    def test_every_pin_is_listed_once(self):
        self.assertEqual(set(board.PARTS), set(board.PINS))
        for ref, (_, pins) in board.PARTS.items():
            names = [pin.split(":")[0] for pin in pins.split()]
            with self.subTest(part=ref):
                self.assertEqual(len(names), board.PINS[ref])
                self.assertEqual(sum(n == "NC" for n in names) <= 2, True)
                self.assertEqual([n for n, c in Counter(names).items() if c > 1 and n != "NC"], [])

    def test_nets_have_two_ends_and_one_driver(self):
        for fit, parts in board.FITS.items():
            ends, drivers = defaultdict(list), defaultdict(list)
            for ref in parts:
                for pin, net in board.NETS[ref].items():
                    if net != "-":
                        ends[net].append(ref)
                        if pin in board.OUTPUTS.get(ref, ()):
                            drivers[net].append(ref)
            for ref, (_, *nets) in board.PASSIVES.items():
                for net in nets:
                    ends[net].append(ref)
            absent = {"3V3": {"ACIA#", "RXD", "TXD"},
                      "5V": {"VIA#", "OLED#", "CA1", "VOLED", "VCOMH", "VPANEL", "IREF",
                             "C1P", "C1N", "C2P", "C2N", *(f"COL{i}" for i in range(8))}}[fit]
            with self.subTest(fit=fit):
                self.assertEqual({n for n, e in ends.items() if len(e) < 2} - absent, set())
                self.assertEqual({n: d for n, d in drivers.items()
                                  if len(d) > 1 or n in board.SUPPLIES}, {})

    def test_all_addresses(self):
        """No contention anywhere, and one clean F-RAM cycle per access."""
        expected = {"3V3": {"U2": (0, 0x200), "U9": (0x7000, 0x7010), "DS1": (0x6000, 0x6002)},
                    "5V": {"U2": (0, 0x200), "U10": (0x4000, 0x4002)}}
        for fit, regions in expected.items():
            regions = regions | {"U3": (0x8000, 0x8400), "U4": (0xF800, 0x10000)}
            for address in range(0x10000):
                drivers, _, reading = board.access(address, True, fit)
                _, takers, writing = board.access(address, False, fit)
                if len(drivers) > 1:
                    self.fail(f"{fit} {address:#06x}: {drivers} drive together")
                for quarters in (reading, writing):
                    low = [not q["NVRAM#"] for q in quarters]
                    self.assertEqual(low, [False, False, *[0x8000 <= address < 0xC000]*2])
                # Write pulse only while PHI2 is high, over a quarter before it falls.
                self.assertEqual([not q["WE#"] for q in writing], [False, False, True, False])
                self.assertFalse(any(not q["WE#"] for q in reading))
            for ref, (first, last) in regions.items():
                for address in (first, last - 1):
                    if ref != "DS1":
                        self.assertEqual(board.access(address, True, fit)[0], {ref})
                    if ref != "U4":
                        self.assertEqual(board.access(address, False, fit)[1], {ref})

    def test_only_the_top_address_lines_reach_the_logic(self):
        used = {net for ref in ("U5", "U6", "U7") for net in board.NETS[ref].values()}
        used |= {board.NETS[ref][pin] for ref, pin in (("U2", "CE#"), ("U3", "CE#"), ("U4", "CE#"),
                 ("U9", "CS1"), ("U9", "CS2B"), ("U10", "CS0"), ("U10", "CS2#"), ("DS1", "CS#"))}
        self.assertEqual({net for net in used if net[0] == "A" and net[1:].isdigit()},
                         {"A12", "A13", "A14", "A15"})

    def test_physical_memory_matches_the_claims(self):
        sizes = {ref: len({board.local(ref, a, 0) for a in range(0x10000)}) for ref in ("U2", "U3", "U4")}
        self.assertEqual(sizes, {"U2": 512, "U3": 1024, "U4": 2048})

    def test_roms_boot_through_the_netlist(self):
        sessions = {"desktop": (NV_SIZE, b"1A7=\r\x1b2\r\x1b3F*02="), "apps": (APPS_NV_SIZE, b"B15[.-]\r\x1b2\r\x1b3F/3=")}
        sessions["lowpower"] = sessions["apps"]
        for profile, (size, typed) in sessions.items():
            wired = board.wired_machine(FLASH, profile, b"\xff" * size)
            plain = Machine(ROMS[profile], desktop=True, nv_size=size)
            for m in (wired, plain):
                m.run()
                for key in typed:
                    m.press([contact(bytes([key]))])
                m.rest(34_000_000)
                self.assertEqual(m.board.oled.lit, profile != "lowpower")
            with self.subTest(profile=profile):
                self.assertEqual(wired.board.oled.vram, plain.board.oled.vram)
                self.assertEqual(wired.board.nvram, plain.board.nvram)
                self.assertNotEqual(wired.board.nvram, b"\xff" * size)
                self.assertEqual(wired.elapsed_cycles, plain.elapsed_cycles)

    def test_console_boots_through_the_netlist(self):
        m = board.wired_machine(FLASH, "console", b"\xff" * NV_SIZE)
        self.assertEqual(m.run(), Machine(ROMS["console"]).run())
        m.run(b"eHOLA\rs")
        self.assertEqual(record.active(m.board.nvram + b"\xff" * (APPS_NV_SIZE - NV_SIZE), 0)[2], b"HOLA")

    def test_matrix_wiring_and_wake_signal(self):
        for index in range(64):
            self.assertEqual(board.PASSIVES[f"S{index}"][1:], (f"ROW{index % 8}", f"COL{index // 8}"))
        columns = {net: int(pin[2:]) for pin, net in board.NETS["U9"].items() if net.startswith("COL")}
        rows = {net: int(pin[2:]) for pin, net in board.NETS["U9"].items() if net.startswith("ROW")}
        for index, key in enumerate(KEYS):
            self.assertEqual(contact(bytes([key])),
                             (columns[f"COL{index // 8}"], rows[f"ROW{index % 8}"]))
        gate = board.NETS["U8"]
        self.assertEqual({gate[pin] for pin in "ABCDEFGH"}, set(rows))
        for value in range(256):                    # CA1 is low while any row is low
            anykey = board.nand(*(value >> rows[gate[pin]] & 1 for pin in "ABCDEFGH"))
            self.assertEqual({board.NETS["U6"][f"3{x}"] for x in "ABC"}, {gate["Y"]})
            self.assertEqual(board.nand(anykey), value == 255)

    def test_timing_budget(self):
        for name, have, need in board.timing():
            with self.subTest(limit=name):
                self.assertGreaterEqual(have, need)


if __name__ == "__main__":
    unittest.main()
