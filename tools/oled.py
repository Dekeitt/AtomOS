"""Logical SSD1306 parallel MMIO or W65C22 PB model (guest SPI edges).

No font, widget, text, or drawing logic lives here; all pixel values come
from the actual guest ROM. It models only the used controller commands.
"""
import struct
import zlib

# Argument counts for fixed-argument commands used by the ROM.
PARAMS = {0xD5: 1, 0xA8: 1, 0xD3: 1, 0x8D: 1, 0x20: 1,
          0xDA: 1, 0x81: 1, 0xD9: 1, 0xDB: 1}
SIMPLE = {0xAE, 0xAF, 0xA1, 0xC8, 0xA4, 0xA6, 0x2E, 0x40}


class OLED:
    def __init__(self):
        self.vram = bytearray([0xA5] * 1024)  # intentionally dirty
        self.ddr = self.port = 0
        self.reset = True
        self.commands = []
        self.edges = 0
        self.data_writes = []
        self._reset_registers()

    def _reset_registers(self):
        self.bits = self.word = self.dc = 0
        self.page = self.column = 0
        self.on = False
        self.addressing = None
        self.pending = None
        self.parameters = {}

    @property
    def lit(self):
        """Pixels are visible: display on, with the internal pump supplying it."""
        return self.on and self.parameters.get(0x8D) == 0x14

    def write_ddr(self, value):
        self.ddr = value
        self._pins(self.port & self.ddr)

    def write_port(self, value):
        self.port = value
        self._pins(value & self.ddr)

    def _pins(self, value):
        previous = getattr(self, "pins", 0)
        self.pins = value
        if not value & 8:
            if not self.reset:
                self._reset_registers()
            self.reset = True
            return
        self.reset = False
        if value & 2 and not previous & 2:
            if not (self.ddr & 15) == 15:
                raise RuntimeError("SPI pins not configured as outputs")
            dc = bool(value & 4)
            if self.bits and self.dc != dc:
                raise RuntimeError("D/C changed during a byte")
            self.dc = dc
            self.word = (self.word << 1) | (value & 1)
            self.bits += 1
            self.edges += 1
            if self.bits == 8:
                self._receive(self.word, dc)
                self.word = self.bits = 0

    def write_parallel(self, value, dc):
        # The board's reset circuit has released RES# before the CPU writes.
        self.reset = False
        self._receive(value, dc)

    def _receive(self, value, dc):
        if dc:
            if self.pending is not None or self.addressing != 2:
                raise RuntimeError("OLED data without completed page-mode command")
            if not 0 <= self.page < 8 or not 0 <= self.column < 128:
                raise RuntimeError("OLED address out of range")
            addr = self.page * 128 + self.column
            self.vram[addr] = value
            self.data_writes.append((addr, value))
            self.column = (self.column + 1) & 127
            return
        self.commands.append(value)
        if self.pending is not None:
            self.parameters[self.pending] = value
            if self.pending == 0x20:
                self.addressing = value
            self.pending = None
        elif value in PARAMS:
            self.pending = value
        elif 0xB0 <= value <= 0xB7:
            self.page = value & 7
        elif 0x10 <= value <= 0x1F:
            self.column = (self.column & 15) | ((value & 15) << 4)
        elif 0 <= value <= 0x0F:
            self.column = (self.column & 0xF0) | value
        elif value in SIMPLE:
            if value == 0xAE:
                self.on = False
            elif value == 0xAF:
                self.on = True
        else:
            raise RuntimeError(f"unmodeled SSD1306 command {value:#04x}")

    def png(self, scale=1):
        """Lossless view of logical GDDRAM, nearest neighbour at integer scale."""
        if not isinstance(scale, int) or not 1 <= scale <= 8:
            raise ValueError("scale must be 1..8")
        rows = []
        for y in range(64):
            row = bytearray()
            for x in range(128):
                bit = (self.vram[(y // 8) * 128 + x] >> (y % 8)) & 1
                row.extend([255 if self.lit and bit else 0] * scale)
            rows.extend([b'\x00' + row] * scale)
        def chunk(name, data):
            return (struct.pack(">I", len(data)) + name + data +
                    struct.pack(">I", zlib.crc32(name + data) & 0xFFFFFFFF))
        return (b"\x89PNG\r\n\x1a\n" +
                chunk(b"IHDR", struct.pack(">IIBBBBB", 128*scale, 64*scale,
                                           8, 0, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) +
                chunk(b"IEND", b""))
