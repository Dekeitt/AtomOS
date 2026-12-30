"""Boot the other small systems of docs/comparison.md in emulation and use them.

    make compare SOURCES=../compare-src         # first: builds build/compare
    python3 tools/boot_others.py

x86 boot sectors run in QEMU: no network, no display, their own scratch disk.
Keys go in through the emulated keyboard and text is read back from video
memory. WozMon runs on this project's CPU model with the Apple 1 registers.
This shows that the measured images do what the comparison says, nothing about
speed or power: QEMU does not model the timing of a real PC.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from build import ROOT
from machine import MPU

QEMU = "qemu-system-i386"
IMAGES = ROOT / "build" / "compare"
DISK = 1_474_560
PATIENCE = 15             # seconds of host time for a text to appear
NAMES = {" ": "spc", "\n": "ret", "-": "minus", "=": "equal", ";": "semicolon", "'": "apostrophe",
         ",": "comma", ".": "dot", "/": "slash", "\x1b": "esc"}
SHIFTED = {":": "semicolon", "+": "equal", "@": "2", "!": "1", "(": "9", ")": "0", "#": "3"}


def key(character):
    if character in SHIFTED:
        return "shift-" + SHIFTED[character]
    if character.isupper():
        return "shift-" + character.lower()
    return NAMES.get(character, character)


class PC:
    """QEMU driven through its monitor, with no other door to the host."""

    def __init__(self, disk, work):
        self.dump = work / "video"
        path = work / "monitor"
        path.unlink(missing_ok=True)
        self.process = subprocess.Popen(
            [QEMU, "-machine", "pc", "-accel", "tcg", "-m", "1", "-nodefaults", "-vga", "std",
             "-display", "none", "-nic", "none", "-no-reboot", "-sandbox", "on",
             "-drive", f"file={disk},format=raw,if=floppy", "-boot", "a",
             "-monitor", f"unix:{path},server=on,wait=off"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.monitor = socket.socket(socket.AF_UNIX)
        self.monitor.settimeout(10)
        for _ in range(100):
            try:
                self.monitor.connect(str(path))
                break
            except OSError:
                if self.process.poll() is not None:
                    raise RuntimeError(self.process.stderr.read().decode().strip())
                time.sleep(0.05)
        self._answer()

    def _answer(self):
        data = b""
        while not data.endswith(b"(qemu) "):
            part = self.monitor.recv(4096)
            if not part:
                raise RuntimeError("QEMU ended")
            data += part

    def command(self, text):
        self.monitor.sendall(text.encode() + b"\n")
        self._answer()

    def screen(self):
        self.command(f'pmemsave 0xb8000 4000 "{self.dump}"')
        text = self.dump.read_bytes()[::2].decode("cp437")
        return [text[i:i + 80].replace("\0", " ").rstrip() for i in range(0, 2000, 80)]

    def wait(self, text):
        end = time.monotonic() + PATIENCE
        while text not in "\n".join(self.screen()):
            if time.monotonic() > end:
                raise RuntimeError(f"no {text!r} on screen:\n" + "\n".join(filter(None, self.screen())))
            time.sleep(0.05)

    def type(self, text):
        for character in text:
            self.command(f"sendkey {key(character)} 20")
            time.sleep(0.045)

    def close(self):
        self.monitor.close()
        self.process.terminate()
        self.process.wait(10)
        self.process.stderr.close()


@dataclass(frozen=True)
class Session:
    image: str
    shows: str                  # what the session demonstrates
    steps: tuple                # (keys, text that must appear); None restarts the PC
    ready: str = "Booting from Floppy"


FORTH = ((": dup sp@ @ ;\n", "@ ;"), (": two key dup + emit ;\n", "emit ;"), ("two\n", "\ntwo"),
         ("!", "B"))
SESSIONS = (
    Session("bootos", "saves a program with a name, runs it, and keeps it after a restart",
            (("", "$"), ("format\n", "$format"),
             ("enter\nb048cd22b069cd22cd20\n\nhi\n", "*hi"), ("hi\n", "$hi\nHi$"),
             None, ("", "$"), ("dir\n", "$dir\nhi"), ("hi\n", "$hi\nHi$"))),
    Session("osle", "starts its shell; without its separate utilities it has no files",
            (("ls\n", ">ls\n"), ("ed\n", ">ed\nERR")), ready=">"),
    Session("sectorforth", "defines two words and runs them: twice '!' is 'B'", FORTH),
    Session("milliforth", "defines two words and runs them: twice '!' is 'B'", FORTH),
    Session("sectorlisp", "evaluates an expression",
            (("(CAR (CONS (QUOTE YES) (QUOTE NO)))\n", "\nYES"),)),
)


def boot_sector(session, image=None):
    """Run a session; return its last screen, or raise with what was there."""
    image = image or (IMAGES / f"{session.image}.bin").read_bytes()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        disk = work / "disk"
        disk.write_bytes(image.ljust(DISK, b"\0"))
        pc = PC(disk, work)
        try:
            pc.wait(session.ready)
            time.sleep(0.5)
            for step in session.steps:
                if step is None:
                    pc.close()
                    pc = PC(disk, work)
                    continue
                pc.type(step[0])
                pc.wait(step[1])
            return [line for line in pc.screen() if line]
        finally:
            pc.close()


def wozmon():
    """Examine, store and run, on the four registers of the Apple 1."""
    ram, rom = bytearray(0x1000), (IMAGES / "wozmon.bin").read_bytes()
    pending, shown, written = [], [], set()

    class Bus:
        def __getitem__(self, address):
            if address < 0x1000:
                return ram[address]
            if address >= 0xFF00:
                return rom[address - 0xFF00]
            if address == 0xD010:
                return ord(pending.pop(0)) | 0x80
            if address == 0xD011:
                return 0x80 if pending else 0
            if address == 0xD012:
                return 0
            raise RuntimeError(f"unmapped read {address:#06x}")

        def __setitem__(self, address, value):
            if address < 0x1000:
                ram[address] = value
                written.add(address)
            elif address == 0xD012:
                shown.append(chr(value & 0x7F).replace("\r", "\n"))
            elif address not in (0xD011, 0xD013):
                raise RuntimeError(f"unmapped write {address:#06x}")

    cpu = MPU(memory=Bus(), pc=0xFF00)
    for _ in range(2000):
        cpu.step()
    # LDA #'!' / JSR ECHO / JMP GETLINE
    pending += "300:A9 A1 20 EF FF 4C 1F FF\r300.307\r300R\r"
    for _ in range(100_000):
        cpu.step()
    text = "".join(shown)
    for expected in ("0300: A9 A1 20 EF FF 4C 1F FF", "300R\n\n0300: A9!"):
        if expected not in text:
            raise RuntimeError(f"no {expected!r} in {text!r}")
    return [line for line in text.splitlines() if line]


def main():
    if not shutil.which(QEMU):
        raise SystemExit(f"{QEMU} is not installed")
    sessions = [("wozmon", "examines memory, stores a program and runs it", wozmon)] + [
        (s.image, s.shows, lambda s=s: boot_sector(s)) for s in SESSIONS]
    failed = False
    with ThreadPoolExecutor(4) as pool:
        started = [(name, shows, pool.submit(start)) for name, shows, start in sessions]
    for name, shows, result in started:
        try:
            lines = result.result()
        except (OSError, RuntimeError) as error:
            failed = True
            print(f"{name}: FAILED: {error}")
            continue
        print(f"{name}: {shows}")
        for line in lines[-12:]:
            print(f"    | {line}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
