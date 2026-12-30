"""Bytes per routine of a ROM profile: where the space goes, largest first.

A routine starts at a label called with JSR, or at a label that heads data.
Code only reached by branches or jumps is counted with what precedes it.
"""
import argparse
from build import PROFILES, ROOT, assemble_profile, clean, preprocess


def sizes(profile):
    rom, symbols, _ = assemble_profile(profile)
    name = "apps.asm" if profile in ("apps", "lowpower") else "atom.asm"
    source = list(map(clean, preprocess((ROOT / "src" / name).read_text(), profile != "console",
                                        profile == "oled-spi", profile == "desktop",
                                        profile == "lowpower")))
    source = [line for line in source if line]
    starts = {"reset"}
    for line, following in zip(source, source[1:] + [""]):
        if line.lower().startswith("jsr "):
            starts.add(line.split()[1])
        if line.endswith(":") and following.startswith((".byte", ".word", ".text")):
            starts.add(line[:-1])
    starts.discard("body_end")
    limit = symbols["body_end"]
    points = sorted((symbols[s], s) for s in starts if 0x10000 - len(rom) <= symbols[s] < limit)
    result = [(end - start, label) for (start, label), (end, _) in
              zip(points, points[1:] + [(limit, "")])]
    tail = symbols.get("ABI", 0xFFFA)
    result.append((0x10000 - tail, "ABI + vectors" if "ABI" in symbols else "vectors"))
    return len(rom), sorted(result, key=lambda item: (-item[0], item[1])), tail - limit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, default="apps")
    total, rows, free = sizes(parser.parse_args().profile)
    for size, label in rows:
        print(f"{size:5}  {label}")
    print(f"{free:5}  (free)\n{sum(size for size, _ in rows) + free:5}  total")
    assert sum(size for size, _ in rows) + free == total


if __name__ == "__main__":
    main()
