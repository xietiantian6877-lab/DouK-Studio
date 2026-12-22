"""Stage one Windows Python distribution using that distribution's interpreter."""

import argparse
import importlib.metadata as md
from pathlib import Path
import shutil
import struct
import sys


HERE = Path(__file__).resolve().parent
QT_FILES = set("""
    __init__.py _config.py _git_pyside_version.py QtCore.pyd QtGui.pyd
    QtWidgets.pyd QtSvg.pyd Qt6Core.dll Qt6Gui.dll Qt6Widgets.dll Qt6Svg.dll
    pyside6.abi3.dll pyside6.dll msvcp140.dll msvcp140_1.dll msvcp140_2.dll
    vcruntime140.dll vcruntime140_1.dll qt.conf
""".split())
STD_SKIP = {
    "site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter",
    "ensurepip", "turtledemo", "venv", "config-3.14",
}


def copy(src, dst):
    if src.is_symlink() or not src.is_file():
        raise ValueError(f"Missing or linked input: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def keep_file(path):
    if path.anchor or {"..", "__pycache__", "tests", "test"}.intersection(path.parts):
        return False
    if path.name in {"RECORD", "direct_url.json", "INSTALLER", "REQUESTED"}:
        return False
    if path.suffix.lower() in {".pyc", ".pyi", ".lib", ".h", ".pdb"}:
        return False
    if path.parts[0] != "PySide6":
        return True
    if path.parts[1:2] == ("plugins",):
        return len(path.parts) > 2 and path.parts[2] in {
            "platforms", "styles", "iconengines", "imageformats",
        }
    return (path.name in QT_FILES or path.name.startswith("pyside6.")
            or "licens" in path.name.lower())


def stage(bundle, version):
    actual = f"{sys.version_info.major}{sys.version_info.minor}"
    if version != actual or struct.calcsize("P") != 8 or sys.platform != "win32":
        raise RuntimeError(f"Expected Windows x64 Python {version}, got {sys.executable}")

    base = Path(sys.base_prefix)
    dest = bundle / "runtime" / version
    site = dest / "Lib" / "site-packages"
    dest.mkdir(parents=True, exist_ok=False)
    for name in ("python.exe", "pythonw.exe", "python3.dll", f"python{version}.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        copy(base / name, dest / name)
    for src in (base / "DLLs").iterdir():
        if src.suffix.lower() in {".dll", ".pyd"} and src.name.lower() not in {
            "_tkinter.pyd", "tcl86t.dll", "tk86t.dll",
        }:
            copy(src, dest / "DLLs" / src.name)
    for folder, dirs, files in (base / "Lib").walk():
        dirs[:] = [d for d in dirs if d not in STD_SKIP and not (folder / d).is_junction()]
        for name in files:
            src = folder / name
            if src.suffix in {".py", ".pickle", ".txt", ".pem"} and src.stem not in {
                "sitecustomize", "usercustomize", "turtle",
            }:
                copy(src, dest / "Lib" / src.relative_to(base / "Lib"))
    (dest / f"python{version}._pth").write_text(
        ".\nLib\nDLLs\nLib\\site-packages\n..\\..\\studio\n", encoding="ascii",
    )

    if version != "312":
        pins = HERE / f"requirements-{version}.txt"
        for line in pins.read_text(encoding="ascii").splitlines():
            package, expected = line.split("==")
            dist = md.distribution(package)
            if dist.version != expected or not dist.files:
                raise RuntimeError(f"Expected {line} with wheel metadata, got {dist.version}")
            for file in dist.files:
                if keep_file(file):
                    copy(Path(dist.locate_file(file)), site / file)

    for src in (bundle / "DouK").glob("*.dll"):
        if not src.name.lower().startswith(("python", "vcruntime")):
            copy(src, dest / src.name)
    print(f"Staged Python {sys.version.split()[0]}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("version", choices=("312", "313", "314"))
    args = parser.parse_args()
    stage(args.bundle, args.version)
