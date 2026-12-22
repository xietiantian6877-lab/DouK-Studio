"""Build the DouK Studio launcher or a complete Windows x64 offline installer."""

import argparse
import ast
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from pack import allowed, assemble, pack
from stage import copy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE_SUFFIXES = {".py", ".svg", ".mo", ".po", ".pot", ".md"}
CUDA_FILES = ["cublas64_12.dll", "cublasLt64_12.dll", "cudart64_12.dll"]


def checked_copy(src, dst, expected):
    if src.is_symlink() or not src.is_file():
        raise ValueError(f"Missing or linked component: {src}")
    with src.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != expected:
            raise ValueError(f"Component hash mismatch: {src}")
    copy(src, dst)


def stage_app(root, work):
    bundle = work / "bundle"
    for name in ("Launcher.cs", "logo.ico", "启动软件.bat", "使用说明.md", "LICENSE"):
        copy(root / name, bundle / name)
    studio = root / "studio"
    if not (studio / "bootstrap.py").is_file():
        raise FileNotFoundError(studio / "bootstrap.py")
    with ZipFile(work / "studio.zip", "x", compression=ZIP_DEFLATED) as archive:
        for src in sorted(studio.rglob("*")):
            rel = src.relative_to(studio)
            if not allowed(rel):
                continue
            if src.is_symlink() or src.is_junction():
                raise ValueError(f"Linked source: {rel}")
            if src.is_file() and (src.suffix in SOURCE_SUFFIXES or rel.as_posix() == "upstream/license"):
                dst = bundle / "studio" / rel
                copy(src, dst)
                archive.write(dst, rel.as_posix())


def stage_dependencies(args, bundle):
    # Use the file list for the 5.8 x64 release, never a recursive copy of the user's installation.
    for line in (HERE / "douk-5.8.sha256").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        rel = Path(name)
        if rel.anchor or ".." in rel.parts or not allowed(rel):
            raise ValueError(f"Invalid component path: {name}")
        checked_copy(args.douk / rel, bundle / "DouK" / rel, digest)

    # Read the model hashes without importing the application or loading user settings.
    runtime = (bundle / "studio" / "runtime.py").read_text(encoding="utf-8")
    manifest = next(ast.literal_eval(node.value) for node in ast.parse(runtime).body
                    if isinstance(node, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == "MANIFEST" for t in node.targets))
    for name, (size, digest) in manifest.items():
        if name != Path(name).name or (args.model / name).stat().st_size != size:
            raise ValueError(f"Invalid model file: {name}")
        checked_copy(args.model / name, bundle / "models" / "large-v3-turbo" / name, digest)
    for name in CUDA_FILES:
        copy(args.cuda / "bin" / name, bundle / "speech_lib" / "cuda-bin" / name)
    copy(args.cuda / "LICENSE", bundle / "speech_lib" / "cuda-bin" / "LICENSE")
    copy(args.ffmpeg, bundle / "runtime" / "ffmpeg" / "ffmpeg.exe")
    license_path = args.ffmpeg_license or args.ffmpeg.parent.parent / "LICENSE"
    copy(license_path, bundle / "runtime" / "ffmpeg" / "LICENSE")

    for version in ("312", "313", "314"):
        executable = getattr(args, f"python{version}")
        subprocess.run([executable, "-B", "-E", "-X", "utf8", HERE / "stage.py",
                        bundle, version], check=True)


def compile_exe(work, csc, setup=False):
    command = [
        csc, "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64",
        r"/win32icon:bundle\logo.ico", "/reference:System.IO.Compression.dll",
        "/reference:System.Windows.Forms.dll",
    ]
    if setup:
        command += ["/reference:System.Drawing.dll", "/reference:Microsoft.CSharp.dll",
                    "/resource:manifest.txt,package.manifest", "/out:stub.exe", HERE / "Setup.cs"]
    else:
        command += ["/resource:studio.zip,studio.zip", r"/out:bundle\DouK-Studio.exe",
                    r"bundle\Launcher.cs"]
    subprocess.run(command, cwd=work, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="A new output directory")
    parser.add_argument("--launcher-only", action="store_true", help="Skip the offline installer")
    parser.add_argument("--csc", type=Path, default=Path(os.environ.get("WINDIR", "C:/Windows"))
                        / "Microsoft.NET/Framework64/v4.0.30319/csc.exe")
    parser.add_argument("--douk", type=Path, help="DouK-Downloader 5.8 x64 directory")
    parser.add_argument("--model", type=Path, help="Local large-v3-turbo model directory")
    parser.add_argument("--cuda", type=Path, help="CUDA 12 directory containing bin/ and LICENSE")
    parser.add_argument("--ffmpeg", type=Path, help="Path to a static ffmpeg.exe")
    parser.add_argument("--ffmpeg-license", type=Path, help="Default: LICENSE next to bin/")
    for version in ("312", "313", "314"):
        parser.add_argument(f"--python{version}", type=Path, help=f"Path to Python {version} x64")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("The builder requires Windows x64")
    if not args.launcher_only:
        required = ("douk", "model", "cuda", "ffmpeg", "python312", "python313", "python314")
        missing = [f"--{name}" for name in required if not getattr(args, name)]
        if missing:
            parser.error("Missing " + ", ".join(missing))
    work = args.out.resolve()
    csc = args.csc.resolve(strict=True)
    if work.is_relative_to(ROOT / "studio"):
        parser.error("Choose an output path outside studio/")
    work.mkdir(parents=True, exist_ok=False)
    stage_app(ROOT, work)
    compile_exe(work, csc)
    launcher = work / "bundle" / "DouK-Studio.exe"
    subprocess.run([launcher, "--check-files"], cwd=launcher.parent, check=True)
    if args.launcher_only:
        print(launcher)
        return
    stage_dependencies(args, work / "bundle")
    pack(work)
    compile_exe(work, csc, setup=True)
    target = work / "DouK-Studio-Setup.exe"
    assemble(work, target)
    subprocess.run([target, "--verify-package"], check=True)
    print(target)


if __name__ == "__main__":
    main()
