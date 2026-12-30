"""Logical passive 8x8 switch matrix + used W65C22 registers.

The guest must drive column outputs, read row inputs and decode the keymap.
Host convenience functions select a physical contact, never inject ASCII
into guest RAM, jump to a handler or run application operations.
"""
# Column-major wiring, one byte per physical contact.
KEYS = (b"12345678"
        b"90ABCDEF"
        b"GHIJKLMN"
        b"OPQRSTUV"
        b"WXYZ .,?"
        b"+-*/=!:;"
        b"[]()<>#$"
        b"@_\"'\x1b\r\x08\x7f")


def contact(key):
    if len(key) != 1:
        raise ValueError("one key required")
    if key == b"\n":
        key = b"\r"
    if b"a" <= key <= b"z":
        key = key.upper()
    index = KEYS.index(key)
    return index // 8, index % 8


class Matrix:
    def __init__(self):
        self.ora = self.ddra = self.ddrb = self.acr = self.pcr = 0
        self.ier = self.ifr = 0
        self.ca1 = True
        self.clock = 0
        self.timer_low = 0
        self.deadline = None
        self.timer_fires = 0
        self.pressed = set()
        self.row_reads = 0
        self.column_writes = []

    def set_contacts(self, contacts):
        self.pressed = set(contacts)
        for column, row in self.pressed:
            if not (0 <= column < 8 and 0 <= row < 8):
                raise ValueError("contact outside matrix")
        self._update_ca1()

    @property
    def rows(self):
        value = 0xFF
        for column, row in self.pressed:
            if self.ddra & (1 << column) and not self.ora & (1 << column):
                value &= ~(1 << row)
        return value

    def _update_ca1(self):
        new = self.rows == 0xFF  # external AND, high when all row inputs high
        if self.ca1 != new and new == bool(self.pcr & 1):
            self.ifr |= 2        # CA1 edge latch
        self.ca1 = new

    def advance(self, clock):
        if clock < self.clock:
            raise RuntimeError("keyboard time went backwards")
        self.clock = clock
        if self.deadline is not None and clock >= self.deadline:
            self.deadline = None
            self.ifr |= 0x40
            self.timer_fires += 1

    @property
    def irq(self):
        return bool(self.ifr & self.ier & 0x7F)

    def read(self, register):
        if register == 0:
            if self.ddrb:
                raise RuntimeError("keyboard row port must be input")
            self.row_reads += 1
            return self.rows
        if register == 1:
            self.ifr &= ~2
            return self.ora
        if register == 4:
            self.ifr &= ~0x40
            return (max(0, self.deadline - self.clock) & 0xFF
                    if self.deadline is not None else 0xFF)
        if register == 0xD:
            return self.ifr | (0x80 if self.irq else 0)
        if register == 0xE:
            return self.ier | 0x80
        raise RuntimeError(f"unmodeled keyboard VIA read {register:#x}")

    def write(self, register, value):
        if register == 1:          # ORA access clears CA1
            self.ifr &= ~2
            self.ora = value
            self.column_writes.append(value)
            self._update_ca1()
        elif register == 2:
            if value:
                raise RuntimeError("keyboard row port must be input")
            self.ddrb = value
        elif register == 3:
            self.ddra = value
            self._update_ca1()
        elif register == 4:
            self.timer_low = value
        elif register == 5:
            self.ifr &= ~0x40
            self.deadline = self.clock + (value << 8 | self.timer_low) + 2
        elif register == 0xB:
            if value:
                raise RuntimeError("unmodeled keyboard VIA ACR mode")
            self.acr = value
        elif register == 0xC:
            if value not in (0, 1):
                raise RuntimeError("unmodeled keyboard VIA PCR mode")
            self.pcr = value
        elif register == 0xD:
            self.ifr &= ~(value & 0x7F)
        elif register == 0xE:
            if value & 0x80:
                self.ier |= value & 0x7F
            else:
                self.ier &= ~(value & 0x7F)
        else:
            raise RuntimeError(f"unmodeled keyboard VIA write {register:#x}")
