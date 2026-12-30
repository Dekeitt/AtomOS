"""Host-side access to H05 records in an NVRAM image, with AtomOS powered off.

    record.py list IMAGE
    record.py get IMAGE A > note.txt
    record.py put IMAGE B programs/primes.txt      (text, one line)
    record.py put IMAGE C programs/tally.asm       (native, assembled here)

Like the firmware, `put` writes the copy that is not in force.
"""
import argparse
import sys
from pathlib import Path
from build import assemble_native, assemble_profile
from machine import APPS_NV_SIZE, NV_SIZE

COPY, MAX, MARK, MAGIC = 64, 60, 0xA5, 0xD8


def expand(image):
    """An H01/H03/H04 image is record A of an H05 image."""
    if len(image) not in (NV_SIZE, APPS_NV_SIZE):
        raise ValueError(f"expected {NV_SIZE} or {APPS_NV_SIZE} bytes, got {len(image)}")
    return bytearray(image) + bytes([0xFF]) * (APPS_NV_SIZE - len(image))


def checksum(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def active(image, index):
    """(offset, generation, contents) of the copy in force; None if empty."""
    best = None
    for offset in (index * 2 * COPY, index * 2 * COPY + COPY):
        copy = image[offset:offset + COPY]
        if copy[0] != MARK or copy[2] > MAX or checksum(copy[1:4 + copy[2]]):
            continue
        if best is None or 0 < (copy[1] - best[1]) & 0xFF < 0x80:
            best = offset, copy[1], bytes(copy[4:4 + copy[2]])
    return best


def put(image, index, data):
    if len(data) > MAX:
        raise ValueError(f"{len(data)} bytes; a record holds {MAX}")
    current = active(image, index)
    offset, generation = index * 2 * COPY, 1
    if current:
        offset, generation = current[0] ^ COPY, (current[1] + 1) & 0xFF
    body = bytes([generation, len(data)])
    copy = bytes([MARK]) + body + bytes([checksum(body + data)]) + data
    image[offset:offset + len(copy)] = copy


def load_source(path):
    if path.suffix == ".asm":
        return assemble_native(path.read_text(), assemble_profile("apps")[1])[0]
    text = path.read_bytes().rstrip(b"\r\n")
    if any(not 0x20 <= byte < 0x7F for byte in text):
        raise ValueError("a text record is one line of printable ASCII")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("list", "get", "put"))
    parser.add_argument("image", type=Path)
    parser.add_argument("record", nargs="?", choices=list("ABCDEFGH"))
    parser.add_argument("source", nargs="?", type=Path)
    args = parser.parse_args()
    if (args.command != "list") != bool(args.record) or (args.command == "put") != bool(args.source):
        parser.error("usage: list IMAGE | get IMAGE A-H | put IMAGE A-H FILE")
    index = "ABCDEFGH".index(args.record) if args.record else 0
    try:
        image = expand(args.image.read_bytes()
                       if args.command != "put" or args.image.exists() else b"\xff" * NV_SIZE)
        if args.command == "list":
            for i, name in enumerate("ABCDEFGH"):
                found = active(image, i)
                if found is None:
                    print(name, "empty")
                elif found[2][:1] == bytes([MAGIC]):
                    print(name, f"native, {len(found[2])} B")
                else:
                    print(name, f"text, {len(found[2])} B:", found[2].decode("ascii", "replace"))
        elif args.command == "get":
            found = active(image, index)
            sys.stdout.buffer.write(found[2] if found else b"")
        else:
            put(image, index, load_source(args.source))
            args.image.parent.mkdir(parents=True, exist_ok=True)
            temporary = args.image.with_suffix(args.image.suffix + ".tmp")
            temporary.write_bytes(image)
            temporary.replace(args.image)
    except (OSError, ValueError) as error:
        sys.exit(f"record.py: {error}")


if __name__ == "__main__":
    main()
