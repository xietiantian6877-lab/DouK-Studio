"""Write the DOUKPKG2 payload and combine it with the compiled installer."""

import hashlib
from pathlib import Path
import shutil
import struct
import zlib


CHUNK = 1024 * 1024
SKIP_DIRS = {"volume", "workspace", "__pycache__", ".git", ".venv", ".cache"}
PRIVATE_FILES = {
    "settings.json", "extractor_config.json", "app.lock", "speech.db",
    "cookie.txt", "cookies.txt", "cookies.json", "cookie.json", "direct_url.json",
}
PRIVATE_EXTENSIONS = {
    ".xlsx", ".xls", ".csv", ".mp4", ".wav", ".mp3", ".flac", ".m4a", ".mkv",
    ".mov", ".webm", ".db", ".db-shm", ".db-wal", ".sqlite", ".sqlite3",
    ".log", ".tmp", ".part", ".lock",
}


def allowed(rel):
    name = rel.name.lower()
    return (not SKIP_DIRS.intersection(part.lower() for part in rel.parts)
            and name not in PRIVATE_FILES and not name.startswith(".env")
            and rel.suffix.lower() not in PRIVATE_EXTENSIONS)


def files(root):
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_symlink() or path.is_junction() or not allowed(rel):
            raise ValueError(f"Unexpected file in staging area: {rel}")
        if path.is_file():
            yield path


def pack(work):
    bundle = work / "bundle"
    manifest = []
    entries = sorted(files(bundle), key=lambda p: (-p.stat().st_size, p.as_posix()))
    if not entries:
        raise ValueError("Empty bundle")
    with (work / "payload.bin").open("xb") as out:
        for src in entries:
            size = src.stat().st_size
            offset = out.tell()
            digest = hashlib.sha256()
            compressor = None
            if size >= 2000 and src.name != "model.bin":
                compressor = zlib.compressobj(1, zlib.DEFLATED, -15)
            with src.open("rb") as stream:
                while data := stream.read(CHUNK):
                    digest.update(data)
                    out.write(compressor.compress(data) if compressor else data)
            if compressor:
                out.write(compressor.flush())
            manifest.append("\t".join((
                digest.hexdigest(), str(size), str(out.tell() - offset),
                str(int(compressor is not None)), src.relative_to(bundle).as_posix(),
            )))
    (work / "manifest.txt").write_bytes(("\n".join(manifest) + "\n").encode("utf-8"))
    print(f"Packed {len(entries)} files", flush=True)


def assemble(work, target):
    manifest = (work / "manifest.txt").read_bytes()
    tmp = work / "setup.tmp"
    with tmp.open("xb") as out:
        with (work / "stub.exe").open("rb") as stub:
            shutil.copyfileobj(stub, out, CHUNK)
        offset = out.tell()
        with (work / "payload.bin").open("rb") as payload:
            shutil.copyfileobj(payload, out, CHUNK)
        out.write(manifest)
        out.write(hashlib.sha256(manifest).digest())
        out.write(struct.pack("<qi8s", offset, len(manifest), b"DOUKPKG2"))
    if target.exists():
        raise FileExistsError(target)
    tmp.rename(target)
