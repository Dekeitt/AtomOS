"""Show the actual guest OLED pixels; translate host keys to matrix contacts."""
import argparse
import base64
from pathlib import Path
from keyboard import contact
from machine import APPS_NV_SIZE, NV_SIZE, Machine
from record import expand

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apps", action="store_true", help="H05 profile: eight records")
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--nvram", type=Path)
    parser.add_argument("--keys", help="headless key sequence (ASCII; LF is Enter)")
    parser.add_argument("--screen", type=Path, help="write final GDDRAM PNG")
    args = parser.parse_args()
    profile = "apps" if args.apps else "desktop"
    args.rom = args.rom or ROOT / f"build/atom-{profile}.rom"
    args.nvram = args.nvram or ROOT / f"build/{profile}-nvram.bin"
    nvram = args.nvram.read_bytes() if args.nvram.exists() else None
    if args.apps and nvram is not None:
        nvram = expand(nvram)
    m = Machine(args.rom.read_bytes(), nvram, desktop=True,
                nv_size=APPS_NV_SIZE if args.apps else NV_SIZE)
    m.run()

    def press(key):
        location = contact(key)
        before = len(m.board.writes)
        m.press([location])
        # Persist only when the firmware itself writes NVRAM.
        if len(m.board.writes) != before:
            args.nvram.parent.mkdir(parents=True, exist_ok=True)
            tmp = args.nvram.with_suffix(args.nvram.suffix + ".tmp")
            tmp.write_bytes(m.board.nvram)
            tmp.replace(args.nvram)

    if args.keys is not None:
        for key in args.keys.encode("ascii"):
            press(bytes([key]))
    else:
        import tkinter as tk
        window = tk.Tk()
        window.title("AtomOS — W65C02 OLED")
        display = tk.Label(window, borderwidth=0)
        display.pack()
        tk.Label(window, text="1/2/3: apps · Esc: home · Enter: action · Del: clear").pack()

        def redraw():
            display.image = tk.PhotoImage(data=base64.b64encode(m.board.oled.png(scale=4)))
            display.configure(image=display.image)

        def keypress(event):
            special = {"Escape": b"\x1b", "Return": b"\r", "KP_Enter": b"\r",
                       "BackSpace": b"\x08", "Delete": b"\x7f"}
            try:
                key = special.get(event.keysym) or event.char.encode("ascii")
                contact(key)
            except (ValueError, UnicodeEncodeError):
                return
            press(key)
            redraw()
            return "break"

        window.bind("<KeyPress>", keypress)
        redraw()
        display.focus_set()
        window.mainloop()
    if args.screen:
        args.screen.parent.mkdir(parents=True, exist_ok=True)
        args.screen.write_bytes(m.board.oled.png(scale=4))


if __name__ == "__main__":
    main()
