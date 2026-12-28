"""Make the installed Python packages run on both kinds of Mac, so that an Intel machine can build the Apple chip program.

python desktop/both_chips.py delocate-merge     (the path of that tool, which lives in its own environment)
A package whose compiled parts are for Intel only is replaced by its download for both chips, by the two downloads merged,
or, where its makers offer no download for Intel, by one compiled here for both.
On a machine with an Apple chip only the packages that ask for a newer macOS than the program does are replaced."""

import importlib.metadata
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MERGE = sys.argv[1]
PIP = [sys.executable, "-m", "pip", "--disable-pip-version-check", "-q"]
# The Apple half has to run on LSMinimumSystemVersion in program.spec, the Intel half only on the machine that builds
SYSTEM = {"arm64": "13_0", "x86_64": "26_0"}


def intel_only(package: importlib.metadata.Distribution) -> bool:
    compiled = [package.locate_file(f) for f in package.files or () if f.suffix in (".so", ".dylib")]
    return any(b"arm64" not in subprocess.run(["lipo", "-archs", f], capture_output=True, check=True).stdout for f in compiled)


def too_new(package: importlib.metadata.Distribution) -> bool:
    systems = [int(v) for v in re.findall(r"^Tag: .*macosx_(\d+)_", package.read_text("WHEEL") or "", re.MULTILINE)]
    return bool(systems) and min(systems) > int(SYSTEM["arm64"].split("_")[0])


def download(package: str, chip: str, to: Path) -> Path | None:
    subprocess.run(
        [*PIP, "download", "--no-deps", "--only-binary", ":all:", "--platform", f"macosx_{SYSTEM[chip]}_{chip}", "-d", to, package],
        check=False,
    )  # fmt: skip
    return next(to.iterdir()) if to.exists() and any(to.iterdir()) else None


if platform.machine() == "arm64":
    with tempfile.TemporaryDirectory() as place:
        for d in list(filter(too_new, importlib.metadata.distributions())):
            older = download(f"{d.name}=={d.version}", "arm64", Path(place) / d.name)
            assert older, f"{d.name} {d.version} has no download for macOS {SYSTEM['arm64']}"
            print(older.name, flush=True)
            subprocess.run([*PIP, "install", "--force-reinstall", "--no-deps", older], check=True)
    sys.exit()

with tempfile.TemporaryDirectory() as place:
    ready = Path(place) / "ready"
    ready.mkdir()
    for n, d in enumerate(sorted(filter(intel_only, importlib.metadata.distributions()), key=lambda d: d.name)):
        package = f"{d.name}=={d.version}"
        print(package, flush=True)
        apple, intel = (download(package, chip, Path(place) / f"{n}-{chip}") for chip in SYSTEM)
        if apple and "universal2" in apple.name:
            how = "one download for both"
            apple.rename(ready / apple.name)
        elif apple and intel:
            how = "two downloads merged"
            subprocess.run([MERGE, apple, intel, "-w", ready], check=True)
        else:
            how = "compiled for both"
            both = os.environ | {"ARCHFLAGS": "-arch arm64 -arch x86_64", "MACOSX_DEPLOYMENT_TARGET": "13.0"}
            subprocess.run([*PIP, "wheel", "--no-deps", "--no-cache-dir", "--no-binary", d.name, "-w", ready, package], check=True, env=both)
        print("   ", how, flush=True)
    subprocess.run([*PIP, "install", "--force-reinstall", "--no-deps", *ready.iterdir()], check=True)
left = [d.name for d in importlib.metadata.distributions() if intel_only(d)]
assert not left, left
