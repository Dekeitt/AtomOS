"""H02 board as data: netlist, gate-level bus model and timing budget.

Nothing here has been measured. It answers three questions before soldering:
is every pin accounted for, does the real ROM boot through this wiring, and
do the datasheet limits leave margin? `python3 tools/board.py` prints both.
"""
from functools import lru_cache
from machine import Board, Machine

# One entry per pin, in pin order, as name:net. "-" is left open on purpose.
ABUS = " ".join(f"A{i}:A{i}" for i in range(11)) + " A11:-"
MEMORY = ("{0} A12:{1} A7:A7 A6:A6 A5:A5 A4:A4 A3:A3 A2:A2 A1:A1 A0:A0 D0:D0 D1:D1 D2:D2 GND:GND "
          "D3:D3 D4:D4 D5:D5 D6:D6 D7:D7 CE#:{2} A10:{3} OE#:WRITE A11:{4} A9:{5} A8:A8 {6} WE#:WE# VDD:VDD")
PARTS = {
    "U1": ("W65C02S6TPG-14", "VPB:- RDY:RDY PHI1O:- IRQB:IRQ# MLB:- NMIB:VDD SYNC:- VDD:VDD " + ABUS +
           " VSS:GND A12:A12 A13:A13 A14:A14 A15:A15 D7:D7 D6:D6 D5:D5 D4:D4 D3:D3 D2:D2 D1:D1 D0:D0"
           " RWB:RWB NC:- BE:VDD PHI2:PHI2 SOB:VDD PHI2O:- RESB:RES#"),
    # 32 KiB part with 512 B reachable: A9-A14 are tied, so no hidden RAM.
    "U2": ("AS6C62256-55PCN", MEMORY.format("A14:GND", "GND", "RAM#", "GND", "GND", "GND", "A13:GND")),
    # 8 KiB part with 1 KiB reachable.
    "U3": ("FM16W08-SG", MEMORY.format("NC:-", "GND", "NVRAM#", "GND", "GND", "A9", "NC:-")),
    "U4": ("SST39VF010-70 / SST39SF010A-70", "NC:- A16:GND A15:GND A12:BANK1 A7:A7 A6:A6 A5:A5 A4:A4 A3:A3 "
           "A2:A2 A1:A1 A0:A0 D0:D0 D1:D1 D2:D2 VSS:GND D3:D3 D4:D4 D5:D5 D6:D6 D7:D7 CE#:ROM# A10:A10 "
           "OE#:WRITE A11:BANK0 A9:A9 A8:A8 A13:GND A14:GND NC:- WE#:VDD VDD:VDD"),
    "U5": ("CD74AC139E", "1G#:PHI2# 1A:A14 1B:A15 1Y0:RAM# 1Y1:- 1Y2:NVRAM# 1Y3:ROM# GND:GND "
           "2Y3:VIA# 2Y2:OLED# 2Y1:- 2Y0:ACIA# 2B:A13 2A:A12 2G#:A15 VCC:VDD"),
    "U6": ("SN74HC10N", "1A:QUARTER 1B:PHI2 2A:RWB 2B:RWB 2C:RWB 2Y:WRITE GND:GND "
           "3Y:CA1 3A:ANYKEY 3B:ANYKEY 3C:ANYKEY 1Y:WE# 1C:WRITE VCC:VDD"),
    "U7": ("SN74AC74N", "1CLR#:STOP# 1D:PHI2# 1CLK:CLK 1PRE#:VDD 1Q:QUARTER 1Q#:- GND:GND "
           "2Q#:PHI2# 2Q:PHI2 2PRE#:VDD 2CLK:CLK 2D:QUARTER 2CLR#:STOP# VCC:VDD"),
    "U8": ("CD74HC30E", "A:ROW0 B:ROW1 C:ROW2 D:ROW3 E:ROW4 F:ROW5 GND:GND "
           "Y:ANYKEY NC1:- NC2:- G:ROW6 H:ROW7 NC3:- VCC:VDD"),
    "U9": ("W65C22S6TPG-14", "VSS:GND " + " ".join(f"PA{i}:COL{i}" for i in range(8)) + " " +
           " ".join(f"PB{i}:ROW{i}" for i in range(8)) + " CB1:- CB2:- VDD:VDD IRQB:IRQ# RWB:RWB CS2B:VIA# "
           "CS1:A14 PHI2:PHI2 D7:D7 D6:D6 D5:D5 D4:D4 D3:D3 D2:D2 D1:D1 D0:D0 RESB:RES# "
           "RS3:A3 RS2:A2 RS1:A1 RS0:A0 CA2:- CA1:CA1"),
    "U10": ("MC6850P", "VSS:GND RXD:RXD RXCLK:PHI2 TXCLK:PHI2 RTS#:- TXD:TXD IRQ#:IRQ# CS0:A14 CS2#:ACIA# "
            "CS1:VDD RS:A0 VCC:VDD RW:RWB E:PHI2 D7:D7 D6:D6 D5:D5 D4:D4 D3:D3 D2:D2 D1:D1 D0:D0 "
            "DCD#:GND CTS#:GND"),
    "DS1": ("UG-2864HSWEG01", "NC1:GND C2P:C2P C2N:C2N C1P:C1P C1N:C1N VBAT:VOLED NC2:- VSS:GND VDD:VDD "
            "BS0:GND BS1:VDD BS2:VDD CS#:OLED# RES#:RES# DC:A0 RW#:WE# RD#:VDD " +
            " ".join(f"D{i}:D{i}" for i in range(8)) + " IREF:IREF VCOMH:VCOMH VCC:VPANEL VLSS:GND NC3:GND"),
    "U11": ("MCP130-315DI/TO (-475 at 5 V)", "RST#:RES# VDD:VDD VSS:GND"),
    "U12": ("MCP112-290E/TO (-450 at 5 V)", "RST#:STOP# VDD:VDD VSS:GND"),
    "X1": ("4 MHz CMOS oscillator (2 MHz at 5 V)", "NC:- GND:GND OUT:CLK VDD:VDD"),
}
PINS = {"U1": 40, "U2": 28, "U3": 28, "U4": 32, "U5": 16, "U6": 14, "U7": 14, "U8": 14,
        "U9": 40, "U10": 24, "DS1": 30, "U11": 3, "U12": 3, "X1": 4}
# Two-terminal parts: value, net, net. S = switch in series with a Schottky
# diode, cathode towards the column.
PASSIVES = {
    "R1": ("3k3", "RDY", "VDD"), "R2": ("3k3", "IRQ#", "VDD"),
    "R4": ("10k", "NVRAM#", "VDD"), "R5": ("10k", "WE#", "VDD"),
    **{f"R{6+i}": ("10k", f"ROW{i}", "VDD") for i in range(8)},
    "R14": ("390k", "IREF", "GND"), "R15": ("10k", "BANK0", "GND"), "R16": ("10k", "BANK1", "GND"),
    "JP1": ("jumper", "BANK0", "VDD"), "JP2": ("jumper", "BANK1", "VDD"),
    "C1": ("1u", "C1P", "C1N"), "C2": ("1u", "C2P", "C2N"), "C3": ("2u2", "VCOMH", "GND"),
    "C4": ("4u7 16V", "VPANEL", "GND"), "C5": ("1u", "VDD", "GND"), "C6": ("1u", "VOLED", "GND"),
    **{f"R{17+i}": ("3k3, 5 V only", f"D{i}", "VDD") for i in range(8)},
    "J1": ("serial header", "RXD", "TXD"),
    **{f"S{8*c+r}": ("key + BAT85", f"ROW{r}", f"COL{c}") for c in range(8) for r in range(8)},
}
COMMON = ("U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8", "U11", "U12", "X1")
FITS = {"3V3": COMMON + ("U9", "DS1"), "5V": COMMON + ("U10",)}
SUPPLIES = {"VDD", "GND", "VOLED"}
OUTPUTS = {"U1": ["RWB"] + [f"A{i}" for i in range(16)], "U5": ["1Y0", "1Y1", "1Y2", "1Y3", "2Y0", "2Y1", "2Y2", "2Y3"],
           "U6": ["1Y", "2Y", "3Y"], "U7": ["1Q", "1Q#", "2Q", "2Q#"], "U8": ["Y"],
           "U9": ["IRQB"] + [f"PA{i}" for i in range(8)], "U10": ["IRQ#", "TXD"],
           "U11": ["RST#"], "U12": ["RST#"], "X1": ["OUT"]}
NETS = {ref: dict(pin.split(":") for pin in pins.split()) for ref, (_, pins) in PARTS.items()}
BANKS = ("console", "desktop", "apps")         # 2 KiB each; the fourth is blank


def nand(*inputs):
    return not all(inputs)


def level(nets, ref, pin):
    net = NETS[ref][pin]
    return True if net == "VDD" else False if net == "GND" else nets[net]


def half139(nets, half):
    at = lambda pin: level(nets, "U5", half + pin)
    chosen = None if at("G#") else at("A") + 2 * at("B")
    for i in range(4):
        nets[NETS["U5"][f"{half}Y{i}"]] = i != chosen


def bus_cycle(nets, read, quarter=False):
    """The four quarters of one CPU cycle, starting at PHI2 fall."""
    a = b = False                                 # flip-flops U7.1 and U7.2
    for _ in range(4):
        nets |= {"QUARTER": a, "PHI2": b, "PHI2#": not b, "RWB": read}
        half139(nets, "1")
        half139(nets, "2")
        for gate, inputs in (("2Y", "ABC"), ("1Y", "ABC")):
            nets[NETS["U6"][gate]] = nand(*(level(nets, "U6", gate[0] + x) for x in inputs))
        yield dict(nets)
        a, b = level(nets, "U7", "1D"), level(nets, "U7", "2D")


def addressed(address):
    """Levels the CPU puts on the nets behind its own address pins."""
    return {NETS["U1"][f"A{i}"]: bool(address >> i & 1) for i in range(16)}


def selected(nets, ref):
    at = lambda pin: level(nets, ref, pin)
    if ref == "U9":
        return at("CS1") and not at("CS2B")
    if ref == "U10":
        return at("CS0") and at("CS1") and not at("CS2#")
    if ref == "DS1":
        return not at("CS#")
    return not at("CE#")


def access(address, read, fit):
    """Which parts drive or take the byte. Only A12-A15 reach the logic."""
    return decode(address & 0xF000, read, fit)


@lru_cache(None)
def decode(address, read, fit):
    chips = [ref for ref in ("U2", "U3", "U4", "U9", "U10", "DS1") if ref in FITS[fit]]
    quarters = list(bus_cycle(addressed(address), read))
    drivers, takers = set(), set()
    for ref in chips:
        clocked = ref in ("U9", "U10")            # these see PHI2 themselves
        last = quarters[-1]
        if selected(last, ref):
            if clocked:
                (drivers if read else takers).add(ref)
            elif ref != "DS1" and read and not level(last, ref, "OE#"):
                drivers.add(ref)
        strobe = {"DS1": "RW#"}.get(ref, "WE#")
        if not clocked and any(selected(q, ref) and not level(q, ref, strobe) for q in quarters):
            takers.add(ref)
    return frozenset(drivers), frozenset(takers), quarters


def local(ref, address, banks):
    """The address the part sees on its own pins, not the one the CPU meant."""
    nets = addressed(address) | {"BANK0": bool(banks & 1), "BANK1": bool(banks & 2)}
    names = {"U9": "RS", "U10": "RS", "DS1": "DC"}.get(ref, "A")
    pins = [pin for pin in NETS[ref] if pin.startswith(names) and pin[len(names):].isdigit() or pin == names]
    return sum(level(nets, ref, pin) << int(pin[len(names):] or 0) for pin in pins)


def lanes(ref, value, inward):
    """Pass a byte through the D0-D7 wiring of a part."""
    result = 0
    for i in range(8):
        net = int(NETS[ref][f"D{i}"][1:])
        source, target = (net, i) if inward else (i, net)
        result |= (value >> source & 1) << target
    return result


class WiredBoard(Board):
    """The strict device model, reached only through the netlist."""
    BASE = {"U2": 0x0000, "U3": 0x8000, "U9": 0x7000, "U10": 0x4000, "DS1": 0x6000}

    def __init__(self, flash, profile, nvram=None):
        image = flash[BANKS.index(profile)*2048:][:2048]
        super().__init__(image if profile != "console" else image[-512:], nvram,
                         desktop=profile != "console", nv_size=len(nvram))
        self.flash, self.banks = flash, BANKS.index(profile)
        self.fit = "5V" if profile == "console" else "3V3"

    def __getitem__(self, address):
        drivers, _, _ = access(address, True, self.fit)
        if len(drivers) != 1:
            raise RuntimeError(f"read {address:#06x}: {len(drivers)} drivers")
        ref, = drivers
        where = local(ref, address, self.banks)
        value = self.flash[where] if ref == "U4" else super().__getitem__(self.BASE[ref] + where)
        return lanes("U1", lanes(ref, value, inward=False), inward=True)

    def __setitem__(self, address, value):
        _, takers, _ = access(address, False, self.fit)
        if len(takers) != 1:
            raise RuntimeError(f"write {address:#06x}: {len(takers)} takers")
        ref, = takers
        super().__setitem__(self.BASE[ref] + local(ref, address, self.banks), 
                            lanes(ref, lanes("U1", value, inward=False), inward=True))


def wired_machine(flash, profile, nvram):
    machine = Machine(bytes(2048), desktop=True)
    machine.board = machine.cpu.memory = WiredBoard(flash, profile, nvram)
    machine.cpu.reset()                           # fetch the vector over the new wiring
    return machine


def flash_image(roms):
    """Bank n holds BANKS[n]; a short ROM is repeated so its vectors line up."""
    banks = [roms[name] * (2048 // len(roms[name])) for name in BANKS]
    return b"".join(banks).ljust(8192, b"\xff")


def timing(quarter=250.0):
    """Worst case in ns at 3.3 V: (requirement, available, needed).

    HC gates are only specified at 2, 4.5 and 6 V, so their 2 V limit is used.
    """
    gate, dec_min, dec_max = 120.0, 3.9, 13.4      # HC10/HC30 at 2 V; AC139
    address, address_hold, data_out, data_hold = 40.0, 10.0, 40.0, 10.0   # W65C02S
    setup, low = 15.0, 2 * quarter                 # tDSR; PHI2 low = high = 2 quarters
    return [
        ("F-RAM: tiempo de acceso hasta tDSR", low - dec_max - setup, 70),
        ("F-RAM: CE# activo (tCA)", low - (dec_max - dec_min), 70),
        ("F-RAM: precarga (tPC)", low - (dec_max - dec_min), 60),
        ("F-RAM: dato antes de WE# (tDS)", quarter - data_out, 30),
        ("F-RAM: sin pulso falso de CE# al cambiar A", address_hold + dec_min - dec_max, 0),
        ("Flash: tiempo de acceso hasta tDSR", low - dec_max - setup, 70),
        ("OLED: WR# activo (tPWLW)", quarter - gate, 60),
        ("OLED: dato antes de WR# (tDSW)", quarter - data_out, 40),
        ("OLED: dato tras WR# (tDHW)", quarter + data_hold - gate, 7),
        ("OLED: CS# tras WR# (tCSF)", quarter + address_hold + dec_min - gate, 20),
        ("OLED: entre escrituras (tcycle)", 4 * 4 * quarter, 300),
        ("VIA: selección antes de PHI2 (tACR)", low - address - dec_max, 10),
        ("VIA: dato leído hasta tDSR (tCDR)", low - setup, 25),
        ("Bus: memorias sueltas antes de que escriba la CPU", low - address - gate, 15),
        ("Teclado: subida de una fila, 10 kΩ y 100 pF", 4 * 4 * quarter, 1204),
    ]


if __name__ == "__main__":
    for ref, (part, _) in PARTS.items():
        print(f"\n{ref} {part}")
        print("  " + "  ".join(f"{i}:{name}={net}" for i, (name, net) in enumerate(NETS[ref].items(), 1)))
    print()
    for ref, (value, one, other) in PASSIVES.items():
        if ref[0] != "S":
            print(f"{ref:4} {value:14} {one} - {other}")
    print(f"\n{'worst case at 3.3 V, 1 MHz':52} {'have':>7} {'need':>6} ns")
    for name, have, need in timing():
        print(f"{name:52} {have:7.1f} {need:6.0f}")
