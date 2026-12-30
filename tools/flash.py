"""Build the image for the board's flash: one 2 KiB bank per profile.

Programs the start of an SST39VF010 (3.3 V) or SST39SF010A (5 V). JP1 and JP2
choose the bank. The rest of the chip is not read by the board.
"""
import argparse
import hashlib
from pathlib import Path
from board import BANKS, flash_image
from build import assemble_profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/atom-flash.bin"))
    args = parser.parse_args()
    image = flash_image({name: assemble_profile(name)[0] for name in BANKS})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(image)
    for bank, name in enumerate(BANKS):
        print(f"bank {bank}: {name:8} JP1 {'on ' if bank & 1 else 'off'} JP2 {'on' if bank & 2 else 'off'}")
    print(f"{args.output}: {len(image)} B, SHA256 {hashlib.sha256(image).hexdigest()}")


if __name__ == "__main__":
    main()
