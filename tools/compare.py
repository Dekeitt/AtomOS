"""Assemble other people's small systems at pinned commits and measure them.

    python3 tools/compare.py --clone-commands
    python3 tools/compare.py --sources DIR      # DIR/<owner>/<repo>

Only assemblers and linkers run, on the listed source file: never the project's
own Makefile or scripts. Sources are neither copied into this repository nor
modified, and the output goes to build/compare. Method: docs/comparison.md.
"""
import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from build import ROOT, assemble_profile

FLAT = """MEMORY { MAIN: start = $0000, size = $10000, file = %O; }
SEGMENTS { CODE: load = MAIN, type = rw; }
"""


@dataclass(frozen=True)
class Target:
    name: str
    repo: str
    commit: str
    source: str
    kind: str           # nasm, gas or ca65
    size: int           # complete image as built, B
    used: int           # image without padding, B
    sha256: str
    tail: int = 0       # vectors or boot signature after the padding, B
    fill: int | None = None  # padding value; None if the image has no padding
    args: tuple = ()
    config: str = ""    # the project's own linker configuration


TARGETS = (
    Target("WozMon", "jefftranter/6502", "06f4b53a2d868fcc612febbc873fe2285fd189e5",
           "asm/wozmon/wozmon.s", "ca65", 256, 254,
           "e5af0d1c4057bd8e0ef5cb069c208ff7cc0984a7dff53b12c5cf119de8cb5c25", tail=6, fill=0),
    Target("bootOS", "nanochess/bootos", "e54fffe4243bb77e487798801a3bc4c3e60cb01e",
           "os.asm", "nasm", 512, 500,
           "35e1231cf29f8750566a97dfb628b2bbe2c24a2f7d7518d7a94103f9976d3df8", tail=2, fill=0x4F),
    Target("OSle", "shikaan/osle", "bf69cf2a89cc98dad91f65bd0610c140369dbf4b",
           "osle.s", "nasm", 512, 512,
           "b5b7c3501759018cac60f2eae459a8b495f80cef93522ec91ca2c5d6d3a3e521", tail=2, fill=0),
    Target("milliForth", "fuzzballcat/milliforth", "42d165e70c009fbf4015cb37f885d6c9713a6c22",
           "sector.asm", "nasm", 512, 330,
           "81b2395232a8e7572c0b234fa944bb9898b0f62e368606322b1a530056fbda2e", tail=2, fill=0),
    Target("sectorforth", "cesarblum/sectorforth", "32031ac6e77e30817c2f65ba11b1ccda07d564f9",
           "sectorforth.asm", "nasm", 512, 512,
           "d3eb189451081566f1074db787c4df47e279a93e681d8064be6ba70dadd10332", tail=2, fill=0),
    Target("sectorlisp", "jart/sectorlisp", "162c845c1dc3d0ac445951b6ef5af9f660682143",
           "sectorlisp.S", "gas", 512, 512,
           "0d6ad163e77e89de7d0cc2eaa95136545bb28724165c60f71305a81335ead953",
           tail=2, fill=0, config="sectorlisp.lds"),
    Target("milliForth-6502", "agsb/milliforth-6502", "38a2290591b456c7b7228dd19b21876d9bc20391",
           "6502/sector-6502.s", "ca65", 584, 584,
           "455c205b0a1ef39bbcb31217ef1941ac441aecf986b406665b941f24376c3a62",
           config="6502/sector-6502.cfg"),
    Target("2KSA", "jefftranter/6502", "06f4b53a2d868fcc612febbc873fe2285fd189e5",
           "asm/2ksa/2ksa.s", "ca65", 2048, 2048,
           "fd343344bfd696c2d255fe2e3088cf84a5b3a6d228d9410e441f71609ce8f1d8",
           args=("-D", "KIM1", "-D", "STARTADDRESS=$0200")),
    Target("Tiny BASIC", "jefftranter/6502", "06f4b53a2d868fcc612febbc873fe2285fd189e5",
           "asm/tinybasic/TinyBasic.asm", "ca65", 2489, 2489,
           "d3453ba4a04269acd4b4e9c429a132ded9a00f174ba3b08073413d2e4a0838a8",
           args=("--feature", "labels_without_colons")),
    Target("Apple 1 BASIC", "jefftranter/6502", "06f4b53a2d868fcc612febbc873fe2285fd189e5",
           "asm/a1basic/a1basic.s", "ca65", 4096, 4096,
           "5d8a3fe3c20c42903b226d67430c840ea5119557f88774c069e2e4dd80ad2c67"),
    Target("fig-FORTH", "jefftranter/6502", "06f4b53a2d868fcc612febbc873fe2285fd189e5",
           "asm/fig-forth/fig6502.asm", "ca65", 6111, 6111,
           "2fc01254a83a0db72b767cb2bd952dd678fa5a19f2c4cecfefad7df070d9ee6f"),
)
ATOM = ("console", "oled", "desktop", "apps")
TOOLS = {"nasm": ("nasm",), "gas": ("as", "ld", "objcopy"), "ca65": ("ca65", "ld65")}


def occupied(image, tail=0, fill=None):
    """Bytes left after dropping the run of `fill` that precedes the tail."""
    if fill is None:
        return len(image)
    body = image[:len(image) - tail]
    return len(body.rstrip(bytes([fill]))) + tail


def run(*command):
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{command[0]}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def pinned(repo, target):
    """Refuse anything but the pinned commit with unmodified files."""
    head = run("git", "-C", repo, "rev-parse", "HEAD")
    if head != target.commit:
        raise RuntimeError(f"{target.repo} is at {head}, expected {target.commit}")
    if run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError(f"{target.repo} has modified files")


def assemble(target, repo, work):
    source, out = repo / target.source, work / "image.bin"
    if target.kind == "nasm":
        run("nasm", "-f", "bin", "-I", f"{repo}/", "-o", out, source)
    elif target.kind == "gas":
        run("as", "-o", work / "image.o", source)
        run("ld", "-T", repo / target.config, "-o", work / "image.elf", work / "image.o")
        run("objcopy", "-S", "-O", "binary", work / "image.elf", out)
    else:
        config = repo / target.config if target.config else work / "flat.cfg"
        if not target.config:
            config.write_text(FLAT)
        run("ca65", *target.args, "-o", work / "image.o", source)
        run("ld65", "-C", config, "-o", out, work / "image.o")
    return out.read_bytes()


def check(target, image):
    """Every difference between an image and the recorded measurement."""
    found = (len(image), occupied(image, target.tail, target.fill),
             hashlib.sha256(image).hexdigest())
    wanted = (target.size, target.used, target.sha256)
    return [f"{label} {got}, recorded {want}"
            for label, got, want in zip(("size", "occupied", "SHA-256"), found, wanted)
            if got != want]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--clone-commands", action="store_true")
    args = parser.parse_args()
    if args.clone_commands:
        for repo, commit in dict((t.repo, t.commit) for t in TARGETS).items():
            print(f"git init -q {repo} && git -C {repo} fetch -q --depth 1 "
                  f"https://github.com/{repo} {commit} && git -C {repo} checkout -q FETCH_HEAD")
        return
    line = "{:18}{:>8}{:>10}{:>9}  {}".format
    print(line("system", "image B", "occupied", "padding", "SHA-256"))
    for profile in ATOM:
        rom, _, used = assemble_profile(profile)
        print(line(f"AtomOS {profile}", len(rom), used, len(rom) - used,
                   hashlib.sha256(rom).hexdigest()))
    if not args.sources:
        print("\nOther systems not measured: pass --sources (see --clone-commands).")
        return
    output, failed = ROOT / "build" / "compare", False
    output.mkdir(parents=True, exist_ok=True)
    for target in TARGETS:
        repo = args.sources.resolve() / target.repo
        try:
            missing = [tool for tool in TOOLS[target.kind] if not shutil.which(tool)]
            if missing:
                raise RuntimeError("not installed: " + ", ".join(missing))
            if not repo.is_dir():
                raise RuntimeError(f"no {repo}")
            pinned(repo, target)
            with tempfile.TemporaryDirectory() as work:
                image = assemble(target, repo, Path(work))
        except RuntimeError as error:
            failed = True
            print(f"{target.name:18}not measured: {error}")
            continue
        (output / f"{target.name.lower().replace(' ', '-')}.bin").write_bytes(image)
        used = occupied(image, target.tail, target.fill)
        print(line(target.name, len(image), used, len(image) - used,
                   hashlib.sha256(image).hexdigest()))
        for problem in check(target, image):
            failed = True
            print(f"{'':18}DIFFERS: {problem}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
