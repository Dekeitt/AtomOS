"""Strict console/OLED board model; py65 executes every guest instruction.

The model is logical, not electrical or cycle-accurate: legacy serial input
is queued on the host; desktop uses matrix contacts and a one-shot VIA timer.
TX is ready unless `tx_busy` says otherwise; NVRAM byte writes are immediately durable in the model.
"""
from collections import deque
from py65.devices.mpu65c02 import MPU
from oled import OLED
from keyboard import Matrix

RAM_SIZE = 512
NV_SIZE = 128
APPS_NV_SIZE = 1024  # H05: eight records, two copies of 64 B each
SETTLED = 20_000      # cycles; a debounce shot is shorter, an idle shot longer


class PowerLoss(Exception):
    pass


class InstructionLimit(RuntimeError):
    """The host stopped waiting. The machine is intact and can go on."""


class Board:
    def __init__(self, rom, nvram=None, cut_after=None, desktop=False, nv_size=NV_SIZE):
        if len(rom) not in (512, 1024, 2048):
            raise ValueError("expected 512-byte console, 1024-byte parallel OLED or 2048-byte SPI OLED ROM")
        if desktop and len(rom) != 2048:
            raise ValueError("desktop requires 2048-byte ROM")
        self.keyboard = Matrix() if desktop else None
        self.rom_base = 0x10000 - len(rom)
        self.oled = OLED() if len(rom) != 512 else None
        self.spi = len(rom) == 2048 and not desktop
        self.rom = rom
        self.ram = bytearray([0xCC] * RAM_SIZE)  # intentionally dirty on boot
        self.nvram = bytearray([0xFF] * nv_size if nvram is None else nvram)
        if len(self.nvram) != nv_size:
            raise ValueError(f"expected {nv_size}-byte NVRAM")
        self.rx = deque()
        self.tx = bytearray()
        self.control = 0
        self.tx_busy = 0    # status reads that will still find TX full
        self.writes = []
        self.ram_writes = set()
        self.cut_after = cut_after
        self.stuck = set()  # NVRAM offsets that silently ignore writes

    @property
    def irq(self):
        if self.keyboard is not None:
            return self.keyboard.irq
        return bool(self.rx and self.control & 0x80)

    def __getitem__(self, address):
        if 0 <= address < RAM_SIZE:
            return self.ram[address]
        if self.keyboard is not None and 0x7000 <= address < 0x7010:
            return self.keyboard.read(address - 0x7000)
        if self.keyboard is not None and address in (0x4000, 0x4001):
            raise RuntimeError("desktop has no ACIA")
        if address == 0x4000:
            ready = 0 if self.tx_busy else 0x02
            self.tx_busy = max(0, self.tx_busy - 1)
            return ready | int(bool(self.rx)) | (0x80 if self.irq else 0)
        if address == 0x4001:
            if not self.rx:
                raise RuntimeError("RX read without ready")
            return self.rx.popleft()
        if 0x8000 <= address < 0x8000+len(self.nvram):
            return self.nvram[address-0x8000]
        if self.rom_base <= address <= 0xFFFF:
            return self.rom[address-self.rom_base]
        raise RuntimeError(f"unmapped read: {address:#06x}")

    def __setitem__(self, address, value):
        value &= 0xff
        if 0 <= address < RAM_SIZE:
            self.ram[address] = value
            self.ram_writes.add(address)
        elif self.keyboard is not None and 0x7000 <= address < 0x7010:
            self.keyboard.write(address - 0x7000, value)
        elif self.keyboard is not None and address in (0x4000, 0x4001):
            raise RuntimeError("desktop has no ACIA")
        elif address == 0x4000:
            self.control = value
        elif address == 0x4001:
            if self.tx_busy:
                raise RuntimeError("TX write while busy")
            self.tx.append(value)
        elif self.oled is not None and self.spi and address == 0x6000:
            self.oled.write_port(value)
        elif self.oled is not None and self.spi and address == 0x6002:
            self.oled.write_ddr(value)
        elif self.oled is not None and not self.spi and address in (0x6000, 0x6001):
            self.oled.write_parallel(value, address == 0x6001)
        elif 0x8000 <= address < 0x8000+len(self.nvram):
            if self.cut_after == 0:
                raise PowerLoss()
            if address - 0x8000 not in self.stuck:
                self.nvram[address-0x8000] = value
            self.writes.append((address, value))
            if self.cut_after == len(self.writes):
                raise PowerLoss()
        else:
            raise RuntimeError(f"unmapped/ROM write: {address:#06x}")


class Machine:
    def __init__(self, rom, nvram=None, cut_after=None, desktop=False, nv_size=NV_SIZE):
        self.board = Board(rom, nvram, cut_after, desktop, nv_size)
        self.cpu = MPU(memory=self.board, pc=None)
        self.instructions = 0
        self.elapsed_cycles = 0
        self.sleep_cycles = 0
        self.release_at = None  # when the switches held now will open

    def advance(self, budget, until=None):
        """Execute up to `budget` instructions, continuing where it stopped.

        True: the CPU sleeps in WAI and needs a key, or slept until the clock
        reached `until`. A far timer, which only counts idle time, does not
        delay the answer: `rest` lets that time pass.
        False: only the budget ended; CPU, contacts, timer and clock are kept.
        """
        board, cpu = self.board, self.cpu
        while True:
            if self.release_at is not None and self.elapsed_cycles >= self.release_at:
                board.keyboard.set_contacts(())
                self.release_at = None
            if cpu.waiting:
                if not board.irq:
                    # In desktop mode the VIA one-shot and an external key
                    # release can occur while the CPU executes no instructions.
                    pending = [event for event in
                               (self.release_at, board.keyboard.deadline if board.keyboard else None)
                               if event is not None]
                    next_event = min(pending, default=None)
                    if until is None:
                        if next_event is None or (self.release_at is None and
                                                  next_event - self.elapsed_cycles > SETTLED):
                            return True
                    elif next_event is None or next_event > until:
                        if until > self.elapsed_cycles:
                            self.sleep_cycles += until - self.elapsed_cycles
                            self.elapsed_cycles = until
                            if board.keyboard:
                                board.keyboard.advance(until)
                        return True
                    slept = next_event - self.elapsed_cycles
                    if slept < 0:
                        raise RuntimeError("event scheduled in the past")
                    self.sleep_cycles += slept
                    self.elapsed_cycles = next_event
                    if board.keyboard:
                        board.keyboard.advance(self.elapsed_cycles)
                    continue
                if not cpu.p & cpu.INTERRUPT:
                    raise RuntimeError("AtomOS expects masked IRQ during WAI")
                # py65 1.2.0 models WAI but not wake from a masked level IRQ.
                cpu.waiting = False
            if budget <= 0:
                return False
            budget -= 1
            cycles = cpu.processorCycles
            cpu.step()
            self.instructions += 1
            self.elapsed_cycles += cpu.processorCycles - cycles
            if board.keyboard:
                board.keyboard.advance(self.elapsed_cycles)

    def run(self, data=b"", limit=None, release_at=None):
        """Run until WAI and no pending modeled event; return any new UART bytes."""
        board = self.board
        if limit is None:
            limit = 400000 if board.oled is not None else 100000
        if data and board.keyboard is not None:
            raise ValueError("desktop takes matrix contacts, not UART bytes")
        board.rx.extend(data)
        before = len(board.tx)
        if release_at is not None:
            self.release_at = release_at
        if not self.advance(limit):
            raise InstructionLimit(f"instruction limit exceeded ({limit})")
        return bytes(board.tx[before:])

    def rest(self, cycles, limit=400000):
        """Let time pass without touching anything; idle timers do their work."""
        if not self.advance(limit, self.elapsed_cycles + cycles):
            raise InstructionLimit(f"instruction limit exceeded ({limit})")

    def hold(self, contacts, hold_cycles=15000):
        """Close switch(es) now, awake or asleep, and open them later."""
        if self.board.keyboard is None:
            raise RuntimeError("no key matrix in this profile")
        if not contacts or hold_cycles < 1:
            raise ValueError("nonempty contacts and positive hold required")
        self.board.keyboard.set_contacts(contacts)
        self.release_at = self.elapsed_cycles + hold_cycles

    def press(self, contacts, hold_cycles=15000, limit=None):
        """Press physical switch(es), release after simulated elapsed clock cycles.

        This deliberately models a finite-length host key press. It does not
        assert real-time electrical accuracy, and the guest scans/debounces it.
        """
        if self.board.keyboard is None or not self.cpu.waiting:
            raise RuntimeError("desktop must be waiting for input")
        self.hold(contacts, hold_cycles)
        return self.run(limit=limit)

    def idle(self, intervals):
        """Advance logical idle intervals without executing guest instructions."""
        if not self.cpu.waiting or self.board.irq:
            raise RuntimeError("not idle")
        # No timer, no IRQ, no stepping; not a measurement of wall time.
        if self.board.keyboard and self.board.keyboard.deadline is not None:
            raise RuntimeError("a timer is still armed")
        for _ in range(intervals):
            assert self.cpu.waiting and not self.board.irq
