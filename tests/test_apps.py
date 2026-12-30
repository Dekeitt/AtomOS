"""H05 ROM: records, ABI, native programs, bounded interpreter, partial drawing."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build import assemble_native, assemble_profile
from keyboard import KEYS, contact
from machine import APPS_NV_SIZE, Machine, PowerLoss
import record
import sizemap

ROM, LABELS, USED = assemble_profile("apps")
H04_ROM = assemble_profile("desktop")[0]
NOTE = LABELS["NOTE"]
FONT = LABELS["oled_font"] - 0xF800
GLYPHS = {}
for code in range(0x20, 0x60):
    bits = int.from_bytes(ROM[FONT+2*(code-32):FONT+2*(code-32)+2], "little")
    GLYPHS[bytes((bits >> 5*i & 31) << 1 for i in range(3)) + b"\0"] = chr(code)


def native(name):
    return assemble_native((ROOT / "programs" / name).read_text(), LABELS)[0]


def text(name):
    return (ROOT / "programs" / name).read_bytes().rstrip()


def image(**records):
    nvram = bytearray(b"\xff" * APPS_NV_SIZE)
    for name, data in records.items():
        record.put(nvram, "ABCDEFGH".index(name), data)
    return nvram


def keys(m, data):
    for key in data:
        m.press([contact(bytes([key]))])


class AppsTests(unittest.TestCase):
    PAGE_ZERO_TOP = 0x6F

    def boot(self, nvram=None, cut_after=None):
        m = Machine(ROM, nvram, cut_after, desktop=True, nv_size=APPS_NV_SIZE)
        self.assertEqual(m.run(), b"")
        self.assert_idle(m)
        return m

    def assert_idle(self, m):
        self.assertTrue(m.cpu.waiting)
        self.assertFalse(m.board.irq)
        self.assertIsNone(m.board.keyboard.deadline)
        self.assertEqual((m.board.keyboard.ier, m.board.keyboard.ora, m.board.keyboard.pcr),
                         (2, 0, 0))
        self.assertEqual(m.cpu.sp, m.cpu.sp | 0xE0)

    def row(self, m, page):
        """Text of one display row, read back from the pixels in GDDRAM."""
        data = bytes(m.board.oled.vram[page*128:page*128+128])
        return "".join(GLYPHS.get(data[i:i+4], "\N{REPLACEMENT CHARACTER}")
                       for i in range(0, 128, 4)).rstrip()

    def output(self, m):
        return (self.row(m, 6).ljust(32) + self.row(m, 7)).rstrip()

    def note(self, m):
        return bytes(m.board.ram[NOTE:NOTE+m.board.ram[LABELS["LEN"]]])

    def execute(self, program, nvram=None, limit=5_000_000):
        """Start a program stored in record A from the RUN application."""
        m = self.boot(image(A=program) if nvram is None else nvram)
        keys(m, b"2")
        m.board.keyboard.set_contacts([contact(b"\r")])
        m.run(release_at=m.elapsed_cycles + 15000, limit=limit)
        self.assert_idle(m)
        return m

    def let_idle(self, m):
        m.idle(10000)

    # ---- image, budgets and compatibility ----
    def test_budget_vectors_and_earlier_images(self):
        self.assertEqual(len(ROM), 2048)
        self.assertLessEqual(USED, 1972)
        self.assertEqual(ROM[-6:], b"\0\xf8" * 3)
        self.assertEqual(hashlib.sha256(H04_ROM).hexdigest(),
                         "cfb6606d2b09d3f3d840bb675419016d6e3f5d37fdd18a7a441e6e5fe03015f6")

    def test_size_map_accounts_for_every_byte(self):
        for profile in ("console", "oled", "oled-spi", "desktop", "apps"):
            total, rows, free = sizemap.sizes(profile)
            self.assertEqual(sum(size for size, _ in rows) + free, total)
            self.assertEqual(total - free, assemble_profile(profile)[2])

    def test_h04_image_is_record_a_and_back(self):
        old = Machine(H04_ROM, desktop=True)
        old.run()
        keys(old, b"1HELLO\r")
        m = self.boot(record.expand(old.board.nvram))
        self.assertEqual(self.note(m), b"HELLO")
        keys(m, b"1!\r")
        back = Machine(H04_ROM, m.board.nvram[:128], desktop=True)
        back.run()
        self.assertEqual(back.board.ram[8:14], b"HELLO!")

    # ---- shell and display ----
    def test_home_and_every_view(self):
        m = self.boot()
        self.assertEqual(self.row(m, 0), "ATOMOS 8BIT".ljust(30) + "A+")
        self.assertEqual([self.row(m, p) for p in range(5, 8)],
                         ["1 NOTES", "2 RUN", "3 CALCULATOR HEX"])
        self.assertNotIn(0xA5, m.board.oled.vram)
        home = bytes(m.board.oled.vram)
        for key, title in ((b"1", "1 NOTES"), (b"2", "2 RUN"), (b"3", "3 CALCULATOR HEX")):
            keys(m, key)
            self.assertEqual(self.row(m, 0), title.ljust(30) + "A+")
            keys(m, b"\x1b")
            self.assertEqual(bytes(m.board.oled.vram), home)
        keys(m, b"40IZ \r\x7f\x08")       # not commands on Home
        self.assertEqual(bytes(m.board.oled.vram), home)

    def test_partial_drawing(self):
        m = self.boot(image(A=b"KEEP"))
        screen = m.board.oled
        start = len(screen.data_writes)
        keys(m, b"1")
        written = [address for address, _ in screen.data_writes[start:]]
        self.assertFalse([a for a in written if 3*128 <= a < 5*128])   # note untouched
        self.assertEqual(len(written), 5*128 + 8)
        keys(m, b"A")
        start = len(screen.data_writes)
        keys(m, b"B")
        self.assertEqual(len(screen.data_writes) - start, 4)
        keys(m, b"\x1b3")
        start = len(screen.data_writes)
        keys(m, b"7")
        self.assertEqual(len(screen.data_writes) - start, 8)

    def test_every_printable_key_and_capacity(self):
        m = self.boot()
        keys(m, b"1" + KEYS[:60])
        self.assertEqual(self.note(m), KEYS[:60])
        keys(m, b"X\x08\x08Q")
        self.assertEqual(self.note(m), KEYS[:58] + b"Q")
        keys(m, b"\x7f\x08")
        self.assertEqual(self.note(m), b"")
        self.assertEqual(self.row(m, 3) + self.row(m, 4), "")

    # ---- records ----
    def test_eight_records_survive_reset(self):
        m = self.boot()
        for name in b"ABCDEFGH":
            keys(m, bytes([name]) + b"1NOTE " + bytes([name]) + b"\r\x1b")
        m = self.boot(m.board.nvram)
        for name in b"HGFEDCBA":
            keys(m, bytes([name]))
            self.assertEqual(self.note(m), b"NOTE " + bytes([name]))
            self.assertEqual(self.row(m, 3), "NOTE " + chr(name))
            self.assertEqual(self.row(m, 0)[30:], chr(name) + "+")

    def test_changing_record_commits_pending_work(self):
        m = self.boot()
        keys(m, b"1DRAFT\x1b")
        self.assertEqual(self.row(m, 0)[30:], "A*")
        self.assertEqual(m.board.writes, [])
        keys(m, b"B")
        self.assertEqual(len(m.board.writes), 5 + 5)
        keys(m, b"A")
        self.assertEqual(len(m.board.writes), 10)          # B was clean
        self.assertEqual(self.note(m), b"DRAFT")
        self.assertEqual(self.note(self.boot(m.board.nvram)), b"DRAFT")

    def test_power_loss_at_every_write(self):
        old, new = b"OLD", b"N" * 60
        others = {"A": b"FIRST", "D": b"BEFORE", "F": b"AFTER"}
        for saves in (0, 1, 2):                    # empty, and each copy in force
            nvram = image(**others)
            for _ in range(saves):
                record.put(nvram, 4, old)
            ready = self.boot(nvram)
            keys(ready, b"E1\x7f" + new)
            for trigger in (b"\r", b"\x1bC"):          # Enter, and changing record
                for cut in range(len(new) + 6):
                    with self.subTest(saves=saves, trigger=trigger, cut=cut):
                        m = copy.deepcopy(ready)
                        m.board.cut_after = cut
                        with self.assertRaises(PowerLoss):
                            keys(m, trigger)
                        done = cut == len(new) + 5
                        found = record.active(m.board.nvram, 4)
                        self.assertEqual(found and found[2], new if done else old if saves else None)
                        for name, data in others.items():
                            self.assertEqual(record.active(m.board.nvram, ord(name) - 65)[2], data)
                        if cut in (0, 1, 30, len(new) + 4, len(new) + 5):
                            r = self.boot(m.board.nvram)
                            keys(r, b"E")
                            self.assertEqual(self.note(r), new if done else old if saves else b"")

    def test_power_loss_in_later_saves_of_the_same_session(self):
        m = self.boot()
        keys(m, b"1A\r")
        for old, new in ((b"A", b"AB"), (b"AB", b"ABC"), (b"ABC", b"ABCD")):
            keys(m, new[-1:])
            for cut in range(len(new) + 5):
                r = copy.deepcopy(m)
                r.board.cut_after = len(r.board.writes) + cut if cut else 0
                with self.assertRaises(PowerLoss):
                    keys(r, b"\r")
                self.assertEqual(self.note(self.boot(r.board.nvram)), old)
            keys(m, b"\r")

    def test_generation_wrap_matches_host_tool(self):
        m = self.boot()
        keys(m, b"C1")
        for i in range(260):
            keys(m, b"\x08" + bytes([65 + i % 26]) + b"\r")
            self.assertEqual(record.active(m.board.nvram, 2)[1:], ((i+1) & 255, bytes([65 + i % 26])))
            if i in (0, 1, 127, 128, 254, 255, 256, 259):
                r = self.boot(m.board.nvram)
                keys(r, b"C")
                self.assertEqual(self.note(r), bytes([65 + i % 26]))

    def test_tie_break_is_the_same_everywhere(self):
        for first, second in ((1, 1), (1, 2), (1, 128), (1, 129), (1, 130), (255, 0), (0, 255), (200, 72)):
            nvram = image()
            for offset, generation, letter in ((0, first, 65), (64, second, 66)):
                nvram[offset:offset+5] = bytes([0xA5, generation, 1, generation ^ 1 ^ letter, letter])
            old = Machine(H04_ROM, nvram[:128], desktop=True)
            old.run()
            expected = b"B" if 0 < (second - first) % 256 < 128 else b"A"
            with self.subTest(first=first, second=second):
                self.assertEqual(self.note(self.boot(nvram)), expected)
                self.assertEqual(record.active(nvram, 0)[2], expected)
                self.assertEqual(bytes(old.board.ram[8:9]), expected)

    def test_damaged_copies(self):
        nvram = image(B=b"OLD")
        record.put(nvram, 1, b"NEW")
        for offset, value in ((0, 0), (2, 61), (2, 255), (3, 0x55), (4, 0), (6, 0x41)):
            damaged = bytearray(nvram)
            damaged[128 + 64 + offset] = value
            m = self.boot(damaged)
            keys(m, b"B")
            self.assertEqual(self.note(m), b"OLD")
        damaged[128] = 0
        m = self.boot(damaged)
        keys(m, b"B1OK\r")
        self.assertEqual(record.active(m.board.nvram, 1)[2], b"OK")

    # ---- interpreter ----
    def test_h01_programs_keep_their_meaning(self):
        self.assertEqual(self.output(self.execute(b"9+.0-.7.+.")), "0AFF0708")

    def test_operations(self):
        for program, expected in (
            (b"$FF. $0A. 'A. 'A!", "FF0A41A"),
            (b"7=A$F0+A.-A.", "F7F0"),
            (b"5=A$34*A.", "04"), (b"5=A$34/A.", "0A"),
            (b"5=A4<A.5<A.6<A.", "010000"),
            (b"0<. 7<.", "0100"),                    # '<' alone is logical NOT
            (b"Z.9=Z.Z.", "000909"),                 # variables start at zero
            (b'"A.9[B] $"', "A.9[B] $"),
            (b"0[9.[8.]7.]6.", "06"), (b"3=N[N.-=N]", "030201"),
            (b"2=A[2=B[B.-=B]A-=A]", "02010201"),
            (b"", ""), (b"   ", ""),
        ):
            with self.subTest(program=program):
                self.assertEqual(self.output(self.execute(program)), expected)

    def test_examples(self):
        self.assertEqual(self.output(self.execute(text("primes.txt"))),
                         "02 03 05 07 0B 0D 11 13 17 1D 1F 25 29 2B 2F")
        self.assertEqual(self.output(self.execute(text("fibonacci.txt"))),
                         "01 01 02 03 05 08 0D 15 22")

    def test_errors_name_cause_and_position(self):
        for program, expected in (
            (b"5/A", "ERR Z 02"), (b":", "ERR S 00"), (b"12)", "ERR S 02"),
            (b"1]", "ERR S 01"), (b"1[", "ERR S 02"), (b"0[1", "ERR S 03"),
            (b"1=5", "ERR S 02"), (b"=", "ERR S 01"), (b"$G0", "ERR S 01"),
            (b"$1", "ERR S 02"), (b"$:1", "ERR S 01"), (b'"AB', "ABERR S 03"),
            (b"'", "ERR S 01"), (b"@I", "ERR S 01"), (b"@", "ERR S 01"), (b"@3", "ERR S 01"),
            (b"a", "ERR S 00"),
        ):
            with self.subTest(program=program):
                m = self.execute(program)
                self.assertEqual(self.output(m), expected)
                keys(m, b"\x1b")
                self.assertEqual(self.row(m, 0)[:11], "ATOMOS 8BIT")

    def test_skipping_respects_literals(self):
        for program, expected in (
            (b'0["]"]9.', "09"), (b'0["["]9.', "09"), (b"0['] ]9.", "09"), (b"0['[]9.", "09"),
            (b"0['\"]9.", "09"), (b"0[\"'\"]9.", "09"), (b"0['']9.", "09"),
            (b'0[1["]]"]2]9.', "09"), (b"0[[[']]\"[\"]]9.", "09"),
            (b"0[" + b"'" * 3 + b"]9.", "ERR S 08"),
            (b'0["]', "ERR S 04"), (b"0['", "ERR S 03"), (b"0[']", "ERR S 04"),
            (b'0["A"', "ERR S 05"), (b"0[[]", "ERR S 04"), (b"0[", "ERR S 02"),
        ):
            with self.subTest(program=program):
                self.assertEqual(self.output(self.execute(program)), expected)

    def test_error_message_is_never_split(self):
        for cause, tail in (("S", b":"), ("Z", b"/A")):
            for dots in (0, 1, 15, 16, 27, 28, 29, 31, 32):      # two cells each
                with self.subTest(cause=cause, cells=2*dots):
                    program = b"." * dots + tail
                    where = f"ERR {cause} {len(program) - 1:02X}"
                    shown = "00" * dots if 2*dots + 8 <= 64 else ""
                    self.assertEqual(self.output(self.execute(program)), shown + where)
        # Issue #3; then exactly 56 cells used, and 57.
        self.assertEqual(self.output(self.execute(b'"' + b"A" * 56 + b'".:')), "ERR S 3B")
        self.assertEqual(self.output(self.execute(b'"' + b"A" * 55 + b'"7!:')), "A" * 55 + "?ERR S 3B")
        self.assertEqual(self.output(self.execute(b'"' + b"A" * 56 + b'"!:')), "ERR S 3B")
        output = self.output(self.execute(b'"' + b"A" * 54 + b'"1[1'))
        self.assertEqual(output, "A" * 54 + "ERR S 3B")

    def test_step_budget(self):
        m = self.execute(b"1[1]")
        self.assertEqual(self.output(m)[:5], "ERR T")
        self.assertGreater(m.instructions, 65536)

    def test_key_stops_a_long_run(self):
        # Self-chaining with an open loop each time must not grow the stack either.
        for program in (b"1[1]", b"1[@A]"):
            m = self.boot(image(A=program))
            keys(m, b"2")
            board = m.board.keyboard
            board.set_contacts([contact(b"\r")])
            with self.assertRaisesRegex(RuntimeError, "limit"):
                m.run(release_at=m.elapsed_cycles + 15000, limit=300_000)
            self.assertGreaterEqual(min(a for a in m.board.ram_writes if a > 255), 0x1E0)
            board.set_contacts([contact(b"X")])
            m.run(release_at=m.elapsed_cycles + 2_000_000, limit=600_000)
            self.assertEqual(self.output(m), "")
            self.assert_idle(m)

    def test_keyboard_input_and_escape(self):
        m = self.execute(text("typewriter.txt"))
        keys(m, b"HI 9")
        self.assertEqual(self.output(m), "HI 9")
        keys(m, b"\x1b")                                    # ends the program only
        self.assertEqual(self.row(m, 0)[:5], "2 RUN")
        keys(m, b"\x1b")
        self.assertEqual(self.row(m, 0)[:6], "ATOMOS")

    def test_output_starts_a_new_page_when_full(self):
        m = self.execute(b"." * 32)
        self.assertEqual(self.output(m), "0" * 64)
        m = self.execute(b"." * 33)
        self.assertEqual(self.output(m), "00")

    def test_chained_records(self):
        nvram = image(A=b"7=X@C", C=b"X.@H", H=b"X+.")
        m = self.execute(None, nvram)
        self.assertEqual(self.output(m), "0708")
        self.assertEqual(self.row(m, 0)[30:], "A+")          # back where it started
        self.assertEqual(self.note(m), b"7=X@C")
        self.assertEqual(m.board.writes, [])
        m = self.execute(None, image(A=b"@C", C=b"12:"))
        self.assertEqual(self.output(m), "ERR S 02")
        self.assertEqual(self.row(m, 0)[30:], "C+")          # shows the culprit
        self.assertEqual(self.row(m, 3), "12:")

    def test_chaining_to_itself_draws_nothing(self):
        m = self.boot(image(A=b"?@A"))
        keys(m, b"2\r")
        start = len(m.board.oled.data_writes)
        keys(m, b"XXX")
        self.assertEqual(len(m.board.oled.data_writes), start)
        self.assertEqual(m.board.writes, [])
        keys(m, b"\x1b\x1b1 \x1b2\r")                    # modified: committed once
        keys(m, b"XX")
        self.assertEqual(len(m.board.writes), 4 + 5)
        self.assertEqual(record.active(m.board.nvram, 0)[2], b"?@A ")

    def test_unsaved_program_is_not_lost(self):
        m = self.boot()
        keys(m, b"11.\x1b2\r")
        self.assertEqual(self.output(m), "01")
        self.assertEqual(self.note(m), b"1.")
        self.assertEqual(self.row(m, 0)[30:], "A*")

    # ---- calculator ----
    def test_calculator(self):
        m = self.boot()
        keys(m, b"3")
        for expression, expected in (
            (b"FF+02=", "FF + 02 = 01"), (b"00-01=", "00 - 01 = FF"),
            (b"FF*02=", "FF * 02 = FE"), (b"07/02=", "07 / 02 = 03"),
            (b"FF/01=", "FF / 01 = FF"), (b"01/00=", "01 / 00 = ERR"),
            (b"01/00+", "01 / 00 = ERR"), (b"0A+05=*02=", "0F * 02 = 1E"),
            (b"1+2+3=", "03 + 03 = 06"), (b"123=", "00 + 23 = 23"),
            (b"5<6=", "05 < 06 = 01"), (b"5+6==", "05 + 06 = 0B"), (b"5+6=7", "00 + 07"),
            (b"5,.!?GZ+6=", "05 + 06 = 0B"),
        ):
            with self.subTest(expression=expression):
                keys(m, b"\x7f" + expression)
                self.assertEqual(self.row(m, 6), expected)
        self.assert_idle(m)

    # ---- native programs and ABI ----
    def test_abi_addresses_are_fixed(self):
        names = ("KEY", "OUT", "HEX", "CLEAR", "SAVE", "CHAIN", "ARITH")
        for i, name in enumerate(names):
            self.assertEqual(LABELS["ABI_" + name], 0xFFE5 + 3*i)
            self.assertEqual(ROM[0x7E5 + 3*i], 0x4C)
        self.assertEqual(NOTE, 8)

    def test_independent_application_persists_its_state(self):
        tally = native("tally.asm")
        self.assertLessEqual(len(tally), 60)
        m = self.execute(None, image(A=tally))
        self.assertEqual(self.output(m), "00")
        keys(m, b"X" * 12 + b"\r" + b"X")
        self.assertEqual(self.output(m), "13")
        keys(m, b"\x1b")
        self.assertEqual(self.row(m, 0)[:5], "2 RUN")
        r = self.execute(None, m.board.nvram)
        self.assertEqual(self.output(r), "12")
        keys(r, b"X" * 88)
        self.assertEqual(self.output(r), "00")

    def test_chain_between_text_and_native(self):
        launcher = native("launcher.asm")
        x = LABELS["VARS"] + 23
        adder = assemble_native(f"    cld\n    inc ${x:02x}\n    lda ${x:02x}\n    jsr ABI_HEX\n"
                                "    lda #$04\n    jsr ABI_CHAIN\n    brk\n", LABELS)[0]
        m = self.execute(None, image(A=launcher, B=b"5.", C=b"7=X@D", D=adder, E=b"X.", F=b"[1"))
        self.assertEqual(self.output(m), ">")
        keys(m, b"B")
        self.assertEqual(self.output(m), ">05")
        self.assertEqual(self.row(m, 0), "2 RUN".ljust(30) + "A+")   # back at the start
        self.assertEqual(self.note(m), launcher)
        # Native, text, native, text; entered by JSR, and X travels through all.
        keys(m, b"\rC")
        self.assertEqual(self.output(m), ">0808")
        self.assertEqual(self.row(m, 0)[30:], "A+")
        keys(m, b"\r9")
        self.assertEqual(self.output(m), ">")
        keys(m, b"\rF")
        self.assertEqual(self.output(m), ">ERR S 02")
        self.assertEqual(self.row(m, 0)[30:], "F+")
        self.assertEqual(m.board.writes, [])

    def test_abi_contract(self):
        """Each returning call alone: result, stack use, public memory intact."""
        public = [LABELS["LEN"], *range(NOTE, NOTE+60), LABELS["ACC"], LABELS["RIGHT"],
                  *range(LABELS["VARS"], LABELS["VARS"]+26)]
        for name, a in (("KEY", 0), ("OUT", 0x41), ("HEX", 0x5A), ("CLEAR", 0),
                        ("SAVE", 0), ("ARITH", 0x2A)):
            with self.subTest(call=name):
                m = self.boot(image(A=b"X" * 60))
                for i, address in enumerate(public[61:]):
                    m.board.ram[address] = 3 + i
                m.board.ram[LABELS["OUTPOS"]] = 64        # worst case: starts a page
                before = [m.board.ram[address] for address in public]
                m.board.ram[0x1FE:0x200] = b"\xff\x7f"    # RTS to $8000
                m.board.ram_writes.clear()
                m.cpu.waiting, m.cpu.sp, m.cpu.a, m.cpu.pc = False, 0xFD, a, LABELS["ABI_" + name]
                if name == "KEY":
                    m.hold([contact(b"Q")])
                while m.cpu.pc != 0x8000:
                    m.advance(1)
                self.assertEqual(m.cpu.sp, 0xFF)
                self.assertFalse(m.cpu.p & m.cpu.DECIMAL)
                self.assertTrue(m.cpu.p & m.cpu.INTERRUPT)
                self.assertEqual(before, [m.board.ram[address] for address in public])
                deepest = min([0x1FE] + [x for x in m.board.ram_writes if x > 255])
                self.assertLessEqual(0x1FE - deepest, 12)
                if name == "KEY":
                    self.assertEqual(m.cpu.a, ord("Q"))
                if name == "ARITH":
                    self.assertEqual((m.cpu.a, m.cpu.p & 1), (12, 0))

    def test_native_twin_gives_the_same_result(self):
        a, b = self.execute(text("primes.txt")), self.execute(native("primes.asm"))
        self.assertEqual(self.output(a), self.output(b))
        self.assertLess(b.instructions, a.instructions)

    def test_editor_cannot_break_machine_code(self):
        tally = native("tally.asm")
        m = self.boot(image(A=tally))
        keys(m, b"1AB\x08\x08")
        self.assertEqual(self.note(m), tally)
        keys(m, b"\x7fA")
        self.assertEqual(self.note(m), b"A")
        # A cleared buffer never runs the machine code that was there before.
        m = self.boot(image(A=tally))
        keys(m, b"1\x7f\x1b2\r")
        self.assertEqual(self.output(m), "")

    # ---- resources ----
    def test_memory_bounds_and_idle(self):
        m = self.boot(image(B=native("primes.asm")))
        keys(m, b"1" + b"[" * 58 + b"\x1b")
        keys(m, b"1\x7f1" + b"[" * 59 + b"\x1b2\r\x1bB2\r\x1b3FF*FF=\x1b")
        page0 = [a for a in m.board.ram_writes if a < 0x100]
        stack = [a for a in m.board.ram_writes if a >= 0x100]
        self.assertLessEqual(max(page0), self.PAGE_ZERO_TOP)
        self.assertGreaterEqual(min(stack), 0x1B0)     # 59 open loops
        before = m.instructions, bytes(m.board.oled.vram)
        self.let_idle(m)
        self.assertEqual(before, (m.instructions, bytes(m.board.oled.vram)))


class RecordToolTests(unittest.TestCase):
    def test_limits_and_formats(self):
        nvram = image()
        self.assertIsNone(record.active(nvram, 7))
        with self.assertRaises(ValueError):
            record.put(nvram, 0, b"X" * 61)
        with self.assertRaises(ValueError):
            record.expand(b"\xff" * 100)
        with self.assertRaises(ValueError):
            assemble_native("    rts\n", LABELS)               # no CLD
        with self.assertRaises(ValueError):
            assemble_native("    cld\n" + "    nop\n" * 60, LABELS)

    def test_put_alternates_copies(self):
        nvram = image(H=b"ONE")
        self.assertEqual(record.active(nvram, 7), (896, 1, b"ONE"))
        record.put(nvram, 7, b"TWO")
        self.assertEqual(record.active(nvram, 7), (960, 2, b"TWO"))


if __name__ == "__main__":
    unittest.main()
