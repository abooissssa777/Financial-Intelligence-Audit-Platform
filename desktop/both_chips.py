"""Make the installed Python packages run on both kinds of Mac, so that an Intel machine can build the Apple chip program.

python desktop/both_chips.py delocate-merge     (the path of that tool, which lives in its own environment)
Each package with compiled parts is downloaded for both chips, merged, and installed over the one that is there."""

import importlib.metadata
import subprocess
import sys
import tempfile
from pathlib import Path

MERGE = sys.argv[1]
# The Apple half has to run on LSMinimumSystemVersion in program.spec, the Intel half only on the machine that builds
SYSTEM = {"arm64": "13_0", "x86_64": "26_0"}


def download(package: str, chip: str, to: Path) -> Path:
    subprocess.run(
        [sys.executable, "-m", "pip", "download", "-q", "--no-deps", "--only-binary", ":all:", "--platform", f"macosx_{SYSTEM[chip]}_{chip}",
         "-d", to, package], check=True,
    )  # fmt: skip
    return next(to.iterdir())


compiled = sorted(
    {f"{d.name}=={d.version}" for d in importlib.metadata.distributions() if any(f.suffix in (".so", ".dylib") for f in d.files or ())}
)
with tempfile.TemporaryDirectory() as place:
    merged = Path(place) / "merged"
    merged.mkdir()
    for n, package in enumerate(compiled):
        apple, intel = (download(package, chip, Path(place) / f"{n}-{chip}") for chip in ("arm64", "x86_64"))
        print(package, apple.name, flush=True)
        if apple.name == intel.name:  # one file for both already, but perhaps not the one installed
            apple.rename(merged / apple.name)
        else:
            subprocess.run([MERGE, apple, intel, "-w", merged], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--force-reinstall", "--no-deps", *merged.iterdir()], check=True)
