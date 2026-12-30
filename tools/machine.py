"""Strict H01 board model; py65 executes every guest instruction.

The model is logical, not electrical or cycle-accurate: input is queued on
the host, TX is always ready, NVRAM writes are atomic and immediately durable.
"""
from collections import deque
from py65.devices.mpu65c02 import MPU

RAM_SIZE = 512
NV_SIZE = 128
ROM_BASE = 0xFE00


class PowerLoss(Exception):
    pass


class Board:
    def __init__(self, rom, nvram=None, cut_after=None):
        if len(rom) != 512:
            raise ValueError("expected 512-byte ROM")
        self.rom = rom
        self.ram = bytearray([0xCC] * RAM_SIZE)  # intentionally dirty on boot
        self.nvram = bytearray([0xFF] * NV_SIZE if nvram is None else nvram)
        if len(self.nvram) != NV_SIZE:
            raise ValueError("expected 128-byte NVRAM")
        self.rx = deque()
        self.tx = bytearray()
        self.control = 0
        self.writes = []
        self.ram_writes = set()
        self.cut_after = cut_after

    @property
    def irq(self):
        return bool(self.rx and self.control & 0x80)

    def __getitem__(self, address):
        if 0 <= address < RAM_SIZE:
            return self.ram[address]
        if address == 0x4000:
            return 0x02 | int(bool(self.rx)) | (0x80 if self.irq else 0)
        if address == 0x4001:
            if not self.rx:
                raise RuntimeError("RX read without ready")
            return self.rx.popleft()
        if 0x8000 <= address < 0x8000+NV_SIZE:
            return self.nvram[address-0x8000]
        if ROM_BASE <= address <= 0xFFFF:
            return self.rom[address-ROM_BASE]
        raise RuntimeError(f"unmapped read: {address:#06x}")

    def __setitem__(self, address, value):
        value &= 0xff
        if 0 <= address < RAM_SIZE:
            self.ram[address] = value
            self.ram_writes.add(address)
        elif address == 0x4000:
            self.control = value
        elif address == 0x4001:
            self.tx.append(value)
        elif 0x8000 <= address < 0x8000+NV_SIZE:
            if self.cut_after == 0:
                raise PowerLoss()
            self.nvram[address-0x8000] = value
            self.writes.append((address, value))
            if self.cut_after == len(self.writes):
                raise PowerLoss()
        else:
            raise RuntimeError(f"unmapped/ROM write: {address:#06x}")


class Machine:
    def __init__(self, rom, nvram=None, cut_after=None):
        self.board = Board(rom, nvram, cut_after)
        self.cpu = MPU(memory=self.board, pc=None)
        self.instructions = 0

    def run(self, data=b"", limit=100000):
        """Return new UART output once the CPU enters WAI with no pending RX."""
        board, cpu = self.board, self.cpu
        board.rx.extend(data)
        before = len(board.tx)
        for _ in range(limit):
            if cpu.waiting:
                if not board.irq:
                    return bytes(board.tx[before:])
                if not cpu.p & cpu.INTERRUPT:
                    raise RuntimeError("H01 expects masked IRQ during WAI")
                # py65 1.2.0 models WAI but not wake from a masked level IRQ.
                # Preserve PC and registers, as on W65C02; no interrupt vector.
                cpu.waiting = False
            cpu.step()
            self.instructions += 1
        raise RuntimeError("instruction limit exceeded")

    def idle(self, intervals):
        """Advance logical idle intervals without executing guest instructions."""
        if not self.cpu.waiting or self.board.irq:
            raise RuntimeError("not idle")
        # No timer, no IRQ, no stepping; not a measurement of wall time.
        for _ in range(intervals):
            assert self.cpu.waiting and not self.board.irq
