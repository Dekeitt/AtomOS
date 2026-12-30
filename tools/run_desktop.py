"""Show the actual guest OLED pixels; translate host keys to matrix contacts."""
import argparse
import base64
import sys
from collections import deque
from pathlib import Path
from keyboard import contact
from machine import APPS_NV_SIZE, NV_SIZE, InstructionLimit, Machine
from record import expand

ROOT = Path(__file__).resolve().parents[1]
SLICE = 20_000                 # instructions between two looks at the host
TOTAL = 50_000_000             # headless: per key; the ROM's own bound is below
FRAME = 20_000                 # idle cycles per look: 20 ms at the board's 1 MHz
BUSY_HOLD = 1_000_000          # cycles; a running program looks every 256 steps


class Session:
    """A machine, its NVRAM file and the keys waiting to be typed."""

    def __init__(self, rom, nvram_path, apps=False):
        nvram = nvram_path.read_bytes() if nvram_path.exists() else None
        if apps and nvram is not None:
            nvram = expand(nvram)
        self.machine = Machine(rom, nvram, desktop=True,
                               nv_size=APPS_NV_SIZE if apps else NV_SIZE)
        self.path = nvram_path
        self.keys = deque()
        self.saved = 0

    def type(self, key):
        self.keys.append(contact(key))

    def step(self, budget=SLICE):
        """Run one slice. True once asleep with nothing left to type."""
        m = self.machine
        if self.keys and m.release_at is None:
            # A sleeping guest sees the key at once; a busy one must find it.
            m.hold([self.keys.popleft()], 15000 if m.cpu.waiting else BUSY_HOLD)
        try:
            return m.advance(budget) and not self.keys
        finally:
            self.persist()

    def rest(self, cycles):
        """Idle time also counts: the low-power profile saves and goes dark."""
        try:
            self.machine.rest(cycles)
        finally:
            self.persist()

    def persist(self):
        """Keep whatever the firmware has written, like the chip would."""
        writes = len(self.machine.board.writes)
        if writes != self.saved:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            temporary.write_bytes(self.machine.board.nvram)
            temporary.replace(self.path)
            self.saved = writes

    def settle(self, total=TOTAL):
        """Run until the guest waits for a key; `total` bounds instructions."""
        end = self.machine.instructions + total
        while not self.step(min(SLICE, end - self.machine.instructions)):
            if self.machine.instructions >= end:
                raise InstructionLimit(f"still running after {total} instructions")


def show(session, window=None):
    import tkinter as tk
    window = window or tk.Tk()
    window.title("AtomOS — W65C02 OLED")
    display = tk.Label(window, borderwidth=0)
    display.pack()
    tk.Label(window, text="1/2/3: apps · Esc: home · Enter: action · Del: clear").pack()
    drawn = None

    def tick():
        nonlocal drawn
        idle = session.step()
        if idle:
            session.rest(FRAME)
        oled = session.machine.board.oled
        if (len(oled.data_writes), oled.lit) != drawn:
            drawn = len(oled.data_writes), oled.lit
            image = oled.png(scale=4)
            display.image = tk.PhotoImage(data=base64.b64encode(image))
            display.configure(image=display.image)
        # Always through the event loop, so typing and closing work while busy.
        window.after(20 if idle else 1, tick)

    def keypress(event):
        special = {"Escape": b"\x1b", "Return": b"\r", "KP_Enter": b"\r",
                   "BackSpace": b"\x08", "Delete": b"\x7f"}
        try:
            session.type(special.get(event.keysym) or event.char.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            return None
        return "break"

    window.bind("<KeyPress>", keypress)
    window.focus_set()
    tick()
    window.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apps", action="store_true", help="H05 profile: eight records")
    parser.add_argument("--low-power", action="store_true", help="H07 profile: H05 that goes dark")
    parser.add_argument("--idle", type=float, default=0, metavar="S",
                        help="headless: seconds at 1 MHz without keys at the end")
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--nvram", type=Path)
    parser.add_argument("--keys", help="headless key sequence (ASCII; LF is Enter); "
                        "each key is typed once the guest waits for one")
    parser.add_argument("--limit", type=int, default=TOTAL,
                        help="headless: instructions allowed per key (default %(default)s)")
    parser.add_argument("--screen", type=Path, help="write final GDDRAM PNG")
    args = parser.parse_args()
    profile = "lowpower" if args.low_power else "apps" if args.apps else "desktop"
    apps = profile != "desktop"
    rom = args.rom or ROOT / f"build/atom-{profile}.rom"
    session = Session(rom.read_bytes(), args.nvram or ROOT / f"build/{profile}-nvram.bin", apps)
    failure = None
    if args.keys is None:
        show(session)
    else:
        try:
            session.settle(args.limit)
            for key in args.keys.encode("ascii"):
                session.type(bytes([key]))
                session.settle(args.limit)
            session.rest(int(args.idle * 1_000_000))
        except InstructionLimit as error:
            failure = f"run_desktop.py: {error}; the program did not end (see --limit)"
    if args.screen:
        args.screen.parent.mkdir(parents=True, exist_ok=True)
        args.screen.write_bytes(session.machine.board.oled.png(scale=4))
    if failure:
        sys.exit(failure)


if __name__ == "__main__":
    main()
